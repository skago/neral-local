"""LOCAL-P0-D evidence runner and validator (POC-only).

``python evidence_runner.py --run <run-id> --repetitions 3``
  Runs the matrix against the CURRENT candidate commit, writes the raw run
  under ``docs/evidence/phase0/D-vault/<run-id>/`` (gitignored), computes the
  manifest + verdict, and self-validates.

``python evidence_runner.py --validate <run-root>``
  Fail-closed validation with stable error codes.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import socket
import shutil
import subprocess
import sys
import time
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT))

import importlib.util
from pathlib import Path

_spec = importlib.util.spec_from_file_location(
    "poc_d_vault_poc_imports",
    Path(__file__).resolve().parent / "poc_imports.py")
_poc = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_poc)
load = _poc.load

_matrix = load("matrix_runner")
MUTATION_CASES = _matrix.MUTATION_CASES
RECOVERY_CASES = _matrix.RECOVERY_CASES
MatrixRunner = _matrix.MatrixRunner
vault_state = _matrix.vault_state
from storage.filesystem.neral_vault.canonical import canonical_bytes, sha256_hex  # noqa: E402

RUNS_ROOT = REPO_ROOT / "docs/evidence/phase0/D-vault"
CLOUD_SHA = "a710122a2ca8e75c4d1f22e8e9176b7f182785cd"
ALL_CHECKS = sorted({*MUTATION_CASES, "D-F16", "D-F17", "D-F18", "D-F19", "D-F20",
                     "D-F21", "D-F22", *RECOVERY_CASES})

ERROR_CODES = (
    "MANIFEST_SCHEMA_INVALID",
    "CHECK_MISSING",
    "CHECK_DUPLICATE",
    "CHECK_CLASS_INVALID",
    "REPETITIONS_INSUFFICIENT",
    "PATH_NOT_RUN_RELATIVE",
    "PATH_ESCAPE",
    "PATH_NOT_FOUND",
    "HASH_MISMATCH",
    "SIZE_MISMATCH",
    "VERDICT_MISMATCH",
)


def git(*args: str) -> str:
    return subprocess.run(["git", *args], cwd=REPO_ROOT, capture_output=True,
                          text=True, check=True).stdout.strip()


def run_logged(run_dir: Path, name: str, args: list[str]) -> dict:
    commands = run_dir / "commands"
    commands.mkdir(parents=True, exist_ok=True)
    started = time.monotonic()
    proc = subprocess.run(args, capture_output=True, text=True, timeout=1800, cwd=str(REPO_ROOT))
    duration_ms = int((time.monotonic() - started) * 1000)
    (commands / f"{name}.cmd").write_text(" ".join(args) + "\n", encoding="utf-8")
    (commands / f"{name}.stdout").write_text(proc.stdout, encoding="utf-8")
    (commands / f"{name}.stderr").write_text(proc.stderr, encoding="utf-8")
    (commands / f"{name}.exit").write_text(f"{proc.returncode}\n", encoding="utf-8")
    return {"cmd": " ".join(args), "exit": proc.returncode, "log": f"commands/{name}.stdout",
            "duration_ms": duration_ms, "name": name}


def build_environment() -> dict:
    macos_version, _, _ = platform.mac_ver()
    return {
        "host": socket.gethostname(),
        "macos": macos_version or "unknown",
        "arch": platform.machine(),
        "browsers": [],
        "node": "not-required-d",
        "python": platform.python_version(),
    }


def collect_run(run_id: str, repetitions: int) -> Path:
    run_dir = RUNS_ROOT / run_id
    if run_dir.exists():
        raise SystemExit(f"run dir already exists: {run_dir}")
    run_dir.mkdir(parents=True)
    logs = run_dir / "logs"
    task_root = run_dir / "matrix-workspace"
    task_root.mkdir(parents=True)

    candidate = git("rev-parse", "HEAD")
    results = MatrixRunner(repetitions=repetitions, log_dir=logs, task_root=task_root).run_all()

    # fault-matrix.json + recovery-switch.json + counts
    (run_dir / "fault-matrix.json").write_text(
        json.dumps({"checks": [results[c] for c in ALL_CHECKS if c in results]}, indent=2) + "\n",
        encoding="utf-8")
    recovery_switch = {cid: results[cid] for cid in RECOVERY_CASES if cid in results}
    (run_dir / "recovery-switch.json").write_text(json.dumps(recovery_switch, indent=2) + "\n", encoding="utf-8")
    (run_dir / "recovery-switch").mkdir(exist_ok=True)
    for cid in RECOVERY_CASES:
        if cid in results:
            (run_dir / "recovery-switch" / f"{cid}.json").write_text(
                json.dumps(results[cid], indent=2) + "\n", encoding="utf-8")

    event_counts = {cid: results[cid]["repetitions"][-1].get("after", {}).get("event_count")
                    for cid in ALL_CHECKS if cid in results}
    (run_dir / "event-counts.json").write_text(json.dumps(event_counts, indent=2) + "\n", encoding="utf-8")

    # vault hashes before/after per case are embedded in fault-matrix reps;
    # materialize flattened listings for review convenience
    before_lines, after_lines = [], []
    for cid in ALL_CHECKS:
        if cid not in results:
            continue
        for rep in results[cid]["repetitions"]:
            before = rep.get("before") or {}
            after = rep.get("after") or {}
            before_lines.append(f"{cid} r{rep.get('rep')} {before.get('events_sha256')} {before.get('events_size')}")
            after_lines.append(f"{cid} r{rep.get('rep')} {after.get('events_sha256')} {after.get('events_size')}")
    (run_dir / "vault-hashes-before.txt").write_text("\n".join(before_lines) + "\n", encoding="utf-8")
    (run_dir / "vault-hashes-after.txt").write_text("\n".join(after_lines) + "\n", encoding="utf-8")

    (run_dir / "recovery-reports").mkdir(exist_ok=True)
    (run_dir / "backup-manifests").mkdir(exist_ok=True)
    # CD-P0-D-REMEDIATION-02: aggregate ALL provider ledgers in stable sorted
    # order (never reset-and-overwrite inside the loop) and copy the raw
    # ledgers into the run for byte-level review.
    provider_windows: dict[str, dict] = {}
    ledger_summaries: dict[str, dict] = {}
    provider_ledger_dir = run_dir / "matrix-workspace" / "provider"
    if provider_ledger_dir.is_dir():
        ledger_summary = load('fake_provider').ledger_summary
        raw_dir = run_dir / "provider-ledgers"
        raw_dir.mkdir(exist_ok=True)
        for ledger in sorted(provider_ledger_dir.glob("*.jsonl")):
            ledger_summaries[ledger.stem] = ledger_summary(str(ledger))
            shutil.copyfile(ledger, raw_dir / ledger.name)
    (run_dir / "provider-calls.json").write_text(
        json.dumps(ledger_summaries, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    # matrix runner invocation logged as a first-class command (per-rep
    # command_id references point here)
    matrix_cmd_dir = run_dir / "commands"
    matrix_cmd_dir.mkdir(parents=True, exist_ok=True)
    matrix_summary_lines = [
        f"{cid}: {results[cid].get('status', 'FAIL')} "
        f"({len(results[cid].get('repetitions', []))} reps)"
        for cid in ALL_CHECKS if cid in results
    ]
    (matrix_cmd_dir / "matrix-runner.cmd").write_text(
        f"{sys.executable} poc/phase0/D-vault/evidence_runner.py --run {run_id} "
        f"--repetitions {repetitions} (embedded MatrixRunner)\n", encoding="utf-8")
    (matrix_cmd_dir / "matrix-runner.stdout").write_text(
        "\n".join(matrix_summary_lines) + "\n", encoding="utf-8")
    (matrix_cmd_dir / "matrix-runner.stderr").write_text("", encoding="utf-8")
    (matrix_cmd_dir / "matrix-runner.exit").write_text("0\n", encoding="utf-8")
    matrix_command_record = {
        "cmd": f"{sys.executable} poc/phase0/D-vault/evidence_runner.py "
               f"--run {run_id} --repetitions {repetitions}",
        "exit": 0, "log": "commands/matrix-runner.stdout",
        "duration_ms": sum(
            r.get("duration_ms", 0)
            for cid in ALL_CHECKS if cid in results
            for r in results[cid].get("repetitions", [])),
        "name": "matrix-runner",
    }

    # validation commands (recorded, run against the candidate)
    commands = [
        matrix_command_record,
        run_logged(run_dir, "diff-check", ["git", "diff", "--check"]),
        run_logged(run_dir, "validate-structure", ["make", "validate-structure"]),
        run_logged(run_dir, "validate-schemas", ["make", "validate-schemas"]),
        run_logged(run_dir, "test", ["make", "test"]),
        run_logged(run_dir, "lint-boundaries", ["make", "lint-boundaries"]),
        run_logged(run_dir, "scan-secrets", ["make", "scan-secrets"]),
        run_logged(run_dir, "check", ["make", "check"]),
    ]
    if any(c["exit"] != 0 for c in commands):
        raise SystemExit("validation command failed; run preserved for diagnosis")

    # manifest.json — verdict COMPUTED from check statuses
    checks_manifest = []
    for cid in ALL_CHECKS:
        entry = results.get(cid)
        if entry is None:
            checks_manifest.append({
                "id": cid, "class": "REQUIRED", "status": "FAIL",
                "expected": "missing from matrix results", "observed": "not run",
                "evidence": ["fault-matrix.json"], "duration_ms": 0,
            })
            continue
        reps = entry["repetitions"]
        checks_manifest.append({
            "id": cid, "class": "REQUIRED",
            "status": entry["status"],
            "expected": entry["expected"],
            "observed": entry.get("observed", ""),
            "evidence": ["fault-matrix.json", "recovery-switch.json"] if cid in RECOVERY_CASES else ["fault-matrix.json"],
            "duration_ms": sum(r.get("duration_ms", 0) for r in reps),
        })
    verdict = "PASS" if all(c["status"] == "PASS" for c in checks_manifest) else "FAIL"

    manifest = {
        "manifest_schema_version": 1,
        "evidence_schema_version": 1,
        "poc": "D",
        "run_id": run_id,
        "candidate_sha": candidate,
        "source_sha": CLOUD_SHA,
        "environment": build_environment(),
        "commands": [{"cmd": c["cmd"], "exit": c["exit"], "log": c["log"]} for c in commands],
        "checks": checks_manifest,
        "verdict": verdict,
        "operator": "zcode",
        "reviewer": "deepseek",
    }
    (run_dir / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")

    # --- CD-P0-D-REMEDIATION-02: detailed fail-closed evidence index -------
    index = _build_evidence_index(run_dir, run_id, candidate, results, commands)
    (run_dir / "evidence-index.json").write_text(
        json.dumps(index, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    (run_dir / "README.md").write_text(
        f"# LOCAL-P0-D raw evidence run {run_id}\n\n"
        f"- candidate: `{candidate}`\n- verdict (computed): `{verdict}`\n"
        f"- repetitions: {repetitions}\n- 36 REQUIRED checks in `manifest.json`;\n"
        "  per-repetition detail in `fault-matrix.json` / `recovery-switch.json`.\n"
        "- gitignored raw evidence; do not commit.\n", encoding="utf-8")

    # cleanup the workspace (raw vaults/images) after hashing — the matrix
    # already captured every before/after hash; keep provider ledgers
    for case_dir in task_root.iterdir():
        if case_dir.name == "provider":
            continue
        if case_dir.is_dir():
            shutil.rmtree(case_dir, ignore_errors=True)
    return run_dir




def _file_ref(run_dir: Path, rel: str) -> dict:
    data = (run_dir / rel).read_bytes()
    return {"path": rel, "sha256": sha256_hex(data), "size_bytes": len(data)}


def _build_evidence_index(run_dir: Path, run_id: str, candidate: str,
                          results: dict, commands: list[dict]) -> dict:
    """CD-P0-D-REMEDIATION-02 §4: detailed evidence index binding every
    command, check, repetition, subcase, and artifact with path/hash/size."""
    index_commands = []
    for command in commands:
        index_commands.append({
            "command_id": command["name"],
            "command": command["cmd"],
            "exit_code": command["exit"],
            "duration_ms": command.get("duration_ms", 0),
            "stdout": _file_ref(run_dir, f"commands/{command['name']}.stdout"),
            "stderr": _file_ref(run_dir, f"commands/{command['name']}.stderr"),
        })
    command_ids = [c["command_id"] for c in index_commands]

    index_checks = []
    for cid in ALL_CHECKS:
        entry = results.get(cid)
        if entry is None:
            index_checks.append({
                "id": cid, "class": "REQUIRED", "status": "FAIL",
                "expected": "missing from matrix results", "observed": "not run",
                "duration_ms": 0, "repetitions": [], "command_ids": [],
                "artifacts": [{"path": "fault-matrix.json",
                               "sha256": sha256_hex((run_dir / "fault-matrix.json").read_bytes()),
                               "size_bytes": (run_dir / "fault-matrix.json").stat().st_size}],
                "subcases": [], "aggregate_result": "FAIL",
            })
            continue
        reps = entry["repetitions"]
        rep_index = [
            {"rep": r.get("rep", i + 1), "status": r.get("status", "FAIL"),
             "command_id": r.get("command_id", "matrix-runner")}
            for i, r in enumerate(reps)
        ]
        artifacts = [_file_ref(run_dir, "fault-matrix.json")]
        if cid in RECOVERY_CASES:
            artifacts.append(_file_ref(run_dir, f"recovery-switch/{cid}.json"))
        for rep in reps:
            for key in ("stdout_path", "stderr_path"):
                rel = rep.get(key)
                if rel and (run_dir / rel).is_file():
                    artifacts.append(_file_ref(run_dir, rel))
        index_checks.append({
            "id": cid, "class": "REQUIRED", "status": entry["status"],
            "expected": entry["expected"], "observed": entry.get("observed", ""),
            "duration_ms": sum(r.get("duration_ms", 0) for r in reps),
            "repetitions": rep_index,
            "command_ids": command_ids,
            "artifacts": artifacts,
            "subcases": [{"name": s["name"], "status": s["status"],
                          "expected": s.get("expected", ""),
                          "observed": s.get("observed", "")}
                         for s in entry.get("subcases", [])],
            "aggregate_result": entry["status"],
        })

    index: dict = {
        "index_schema_version": 1,
        "run_id": run_id,
        "candidate_sha": candidate,
        "source_sha": CLOUD_SHA,
        "commands": index_commands,
        "checks": index_checks,
    }

    # provider windows: before + after ledgers, both mandatory
    windows: dict[str, dict] = {}
    raw_dir = run_dir / "provider-ledgers"
    if raw_dir.is_dir():
        for ledger in sorted(raw_dir.glob("*.jsonl")):
            rel = f"provider-ledgers/{ledger.name}"
            summary = json.loads((run_dir / "provider-calls.json").read_bytes()).get(
                ledger.stem, {})
            windows[ledger.stem] = {
                "ledger": _file_ref(run_dir, rel),
                "calls": summary.get("calls", 0),
                "summary": json.dumps(summary, sort_keys=True),
            }
    index["provider_windows"] = windows

    # D-F16 boundary set + real-smoke flag
    f16 = results.get("D-F16")
    if f16:
        rep = f16["repetitions"][-1] if f16["repetitions"] else {}
        index["d_f16_boundaries"] = {
            "required": rep.get("required_boundaries", []),
            "actual": rep.get("actual_boundaries", []),
            "hit_counts": rep.get("boundary_hit_counts", {}),
            "real_enospc_mapped": rep.get("real_enospc_mapped", False),
        }

    # D-R11..D-R14 crash-time state evidence
    d_r_state: dict[str, dict] = {}
    for cid in RECOVERY_CASES:
        entry = results.get(cid)
        if not entry or not entry.get("repetitions"):
            continue
        rep = entry["repetitions"][-1]
        crash = rep.get("crash_time")
        if crash:
            d_r_state[cid] = {
                "crash_time": crash,
                "original_sha256": rep.get("original_sha256"),
                "prefix_sha256": rep.get("prefix_sha256"),
                "canonical_final_sha256": rep.get("canonical_final_sha256"),
                "markers": rep.get("markers", []),
                "projection_state": rep.get("projection_state"),
                "projection_verified": rep.get("projection_verified"),
                "original_copy_identical": rep.get("original_copy_identical"),
            }
    index["d_r_state"] = d_r_state
    return index


# --- validation -------------------------------------------------------------

def _recomputed_status(entry: dict, repetitions_required: int = 3) -> tuple[str, list[dict]]:
    """Recompute a matrix check status from repetitions + mandatory subcases
    (CD-P0-D-RCA-01 fix C): the stored entry.status is never trusted alone."""
    reps_ok = (len(entry.get("repetitions", [])) >= repetitions_required
               and all(r.get("status") == "PASS" for r in entry.get("repetitions", [])))
    failed = [s for s in entry.get("subcases", []) if s.get("status") != "PASS"]
    return ("PASS" if (reps_ok and not failed) else "FAIL"), failed


def validate_run(run_root: Path | str) -> int:
    from jsonschema import Draft202012Validator

    run_root = Path(run_root)
    errors: list[str] = []
    schema = json.loads((REPO_ROOT / "packages/contracts/schemas/phase0-manifest.schema.json").read_text())
    manifest = json.loads((run_root / "manifest.json").read_text())
    validator = Draft202012Validator(schema)
    for err in validator.iter_errors(manifest):
        errors.append(f"MANIFEST_SCHEMA_INVALID: {err.message}")

    ids = [c["id"] for c in manifest["checks"]]
    for check in ALL_CHECKS:
        if check not in ids:
            errors.append(f"CHECK_MISSING: {check}")
    if len(ids) != len(set(ids)):
        errors.append("CHECK_DUPLICATE: manifest has duplicate ids")
    for check in manifest["checks"]:
        if check["class"] != "REQUIRED":
            errors.append(f"CHECK_CLASS_INVALID: {check['id']}")

    matrix = json.loads((run_root / "fault-matrix.json").read_text())
    matrix_by_id = {c["id"]: c for c in matrix["checks"]}
    manifest_by_id = {c["id"]: c for c in manifest["checks"]}
    any_subcase_failed = False
    for check in ALL_CHECKS:
        entry = matrix_by_id.get(check)
        if entry is None:
            errors.append(f"CHECK_MISSING: {check} in fault-matrix")
            continue
        if len(entry.get("repetitions", [])) < 3:
            errors.append(f"REPETITIONS_INSUFFICIENT: {check} has {len(entry.get('repetitions', []))}")
        for rep in entry.get("repetitions", []):
            for key in ("stdout_path", "stderr_path"):
                rel = rep.get(key)
                if not rel:
                    continue
                errors.extend(_check_file(run_root, rel, check, key))
        # CD-P0-D-RCA-01 fail-closed set: subcase FAILs, matrix aggregation
        # inconsistency, and manifest/matrix status divergence are all
        # independently fatal; the validator never trusts a self-reported
        # status and recomputes from repetitions + mandatory subcases.
        recomputed, failed_subcases = _recomputed_status(entry)
        if failed_subcases:
            any_subcase_failed = True
            for sub in failed_subcases:
                errors.append(f"SUBCASE_FAILED: {check}/{sub['name']} status={sub.get('status')}")
        if entry.get("status") != recomputed:
            errors.append(
                f"MATRIX_STATUS_MISMATCH: {check} stored {entry.get('status')}, "
                f"recomputed {recomputed}")
        manifest_status = (manifest_by_id.get(check) or {}).get("status")
        if manifest_status != entry.get("status"):
            errors.append(
                f"MANIFEST_MATRIX_STATUS_MISMATCH: {check} manifest={manifest_status} "
                f"matrix={entry.get('status')}")

    # artifacts listed by the run root itself (command logs referenced by manifest)
    for command in manifest["commands"]:
        errors.extend(_check_file(run_root, command["log"], "manifest", "command.log"))

    expected_verdict = "PASS" if all(c["status"] == "PASS" for c in manifest["checks"]) else "FAIL"
    if manifest["verdict"] != expected_verdict:
        errors.append(f"VERDICT_MISMATCH: manifest says {manifest['verdict']}, computed {expected_verdict}")
    if any_subcase_failed and manifest["verdict"] == "PASS":
        errors.append("VERDICT_MISMATCH: manifest verdict PASS with failed mandatory subcases")

    # --- CD-P0-D-REMEDIATION-02 §4: detailed evidence-index validation ----
    index_path = run_root / "evidence-index.json"
    if not index_path.is_file():
        errors.append("INDEX_MISSING: evidence-index.json absent")
    else:
        try:
            errors.extend(_validate_evidence_index(run_root, manifest, matrix))
        except (ValueError, KeyError, TypeError) as exc:
            errors.append(f"INDEX_SCHEMA_INVALID: unreadable evidence-index ({exc})")

    if errors:
        for error in errors:
            print(f"FAIL: {error}")
        return 1
    print(f"PASS: D evidence run {run_root.name}: 36 REQUIRED checks, verdict={manifest['verdict']}")
    return 0


INDEX_ERROR_CODES = (
    "INDEX_SCHEMA_INVALID",
    "INDEX_FILE_MISSING",
    "INDEX_HASH_MISMATCH",
    "INDEX_SIZE_MISMATCH",
    "INDEX_PATH_NOT_RUN_RELATIVE",
    "INDEX_PATH_ESCAPE",
    "INDEX_COMMAND_REFERENCE_MISSING",
    "INDEX_ARTIFACT_REFERENCE_MISSING",
    "INDEX_CANDIDATE_MISMATCH",
    "INDEX_DF16_BOUNDARY_MISSING",
    "INDEX_SUBCASE_FAILED",
    "INDEX_STATUS_MISMATCH",
    "INDEX_PROVIDER_WINDOW_MISSING",
    "INDEX_DR_STATE_INVALID",
)


def _index_file_ref_errors(run_root: Path, ref: dict, owner: str) -> list[str]:
    from pathlib import PurePosixPath

    rel = ref.get("path", "")
    pure = PurePosixPath(rel)
    if pure.is_absolute() or rel.startswith("/") or rel.startswith("commands/../"):
        return [f"INDEX_PATH_NOT_RUN_RELATIVE: {owner} {rel}"]
    if ".." in pure.parts:
        return [f"INDEX_PATH_ESCAPE: {owner} {rel}"]
    target = (run_root / rel).resolve() if rel else run_root
    if not str(target).startswith(str(run_root.resolve())):
        return [f"INDEX_PATH_ESCAPE: {owner} {rel}"]
    if not target.is_file():
        return [f"INDEX_FILE_MISSING: {owner} {rel}"]
    data = target.read_bytes()
    if sha256_hex(data) != ref.get("sha256"):
        return [f"INDEX_HASH_MISMATCH: {owner} {rel}"]
    if len(data) != ref.get("size_bytes"):
        return [f"INDEX_SIZE_MISMATCH: {owner} {rel}"]
    return []


def _validate_evidence_index(run_root: Path, manifest: dict, matrix: dict,
                             index: dict | None = None) -> list[str]:
    from jsonschema import Draft202012Validator

    errors: list[str] = []
    if index is None:
        index = json.loads((run_root / "evidence-index.json").read_bytes())

    schema = json.loads(
        (REPO_ROOT / "packages/contracts/schemas/phase0-d-evidence-index.schema.json").read_bytes())
    for err in Draft202012Validator(schema).iter_errors(index):
        errors.append(f"INDEX_SCHEMA_INVALID: {err.message}")

    # candidate SHA binding across manifest and index
    if index.get("candidate_sha") != manifest.get("candidate_sha"):
        errors.append("INDEX_CANDIDATE_MISMATCH: index/manifest candidate differ")
    if index.get("source_sha") != manifest.get("source_sha"):
        errors.append("INDEX_CANDIDATE_MISMATCH: index/manifest source differ")

    # every command: files exist + hash/size recompute; references resolvable
    command_ids = set()
    for command in index.get("commands", []):
        command_ids.add(command.get("command_id"))
        for key in ("stdout", "stderr"):
            ref = command.get(key) or {}
            errors.extend(_index_file_ref_errors(run_root, ref, f"command.{command.get('command_id')}.{key}"))

    matrix_by_id = {c["id"]: c for c in matrix.get("checks", [])}
    index_checks = {c["id"]: c for c in index.get("checks", [])}
    for check in ALL_CHECKS:
        entry = index_checks.get(check)
        if entry is None:
            errors.append(f"INDEX_STATUS_MISMATCH: {check} missing from index")
            continue
        for artifact in entry.get("artifacts", []):
            errors.extend(_index_file_ref_errors(run_root, artifact, f"check.{check}.artifact"))
        for command_id in entry.get("command_ids", []):
            if command_id not in command_ids:
                errors.append(f"INDEX_COMMAND_REFERENCE_MISSING: {check} -> {command_id}")
        for rep in entry.get("repetitions", []):
            if rep.get("command_id") and rep["command_id"] not in command_ids:
                errors.append(f"INDEX_COMMAND_REFERENCE_MISSING: {check}.rep{rep.get('rep')} -> {rep['command_id']}")
        # status: recomputed from repetitions + subcases vs stored
        recomputed, failed_subcases = _recomputed_status({
            "repetitions": [
                {"status": r.get("status")} for r in entry.get("repetitions", [])
            ],
            "subcases": entry.get("subcases", []),
        })
        for sub in failed_subcases:
            errors.append(f"INDEX_SUBCASE_FAILED: {check}/{sub['name']}")
        if entry.get("aggregate_result") != recomputed:
            errors.append(
                f"INDEX_STATUS_MISMATCH: {check} aggregate_result={entry.get('aggregate_result')} "
                f"recomputed={recomputed}")
        m_entry = matrix_by_id.get(check) or {}
        if m_entry.get("status") != entry.get("aggregate_result"):
            errors.append(
                f"INDEX_STATUS_MISMATCH: {check} index={entry.get('aggregate_result')} "
                f"matrix={m_entry.get('status')}")

    # CD-REMEDIATION-02-CORRECTIVE-01 §3: D-F18 mandatory symlink subcase
    # inventory — exact names required, missing one is fatal.
    MANDATORY_DF18_SUBCASES = (
        "backup-symlinked-vault-root-inside-target",
        "backup-target-symlink-to-inside",
        "backup-symlinked-vault-root-legal-sibling",
    )
    df18 = index_checks.get("D-F18") or {}
    present = {s.get("name") for s in df18.get("subcases", [])}
    for required_name in MANDATORY_DF18_SUBCASES:
        if required_name not in present:
            errors.append(f"MANDATORY_SUBCASE_MISSING: D-F18/{required_name}")

    # provider windows: BOTH before and after mandatory
    windows = index.get("provider_windows") or {}
    for window_name in ("before", "after"):
        window = windows.get(window_name)
        if not window:
            errors.append(f"INDEX_PROVIDER_WINDOW_MISSING: {window_name}")
            continue
        ref = window.get("ledger") or {}
        errors.extend(_index_file_ref_errors(run_root, ref, f"provider.{window_name}"))

    # D-F16 boundary set equality (required == actual), never trust PASS
    f16 = index.get("d_f16_boundaries") or {}
    required = set(f16.get("required") or [])
    actual = set(f16.get("actual") or [])
    if not required:
        errors.append("INDEX_DF16_BOUNDARY_MISSING: required inventory absent")
    missing = sorted(required - actual)
    if missing:
        errors.append(f"INDEX_DF16_BOUNDARY_MISSING: boundaries not exercised: {missing}")
    if f16.get("real_enospc_mapped") is not True:
        errors.append("INDEX_DF16_BOUNDARY_MISSING: real APFS exhaustion smoke not mapped")

    # D-R11..D-R14 crash-time state evidence
    d_r_state = index.get("d_r_state") or {}
    for cid in ("D-R11", "D-R12", "D-R13", "D-R14"):
        state = d_r_state.get(cid)
        if not state:
            errors.append(f"INDEX_DR_STATE_INVALID: {cid} state evidence missing")
            continue
        crash = state.get("crash_time") or {}
        for field in ("classification", "canonical_sha256", "canonical_size",
                      "canonical_is_original", "canonical_is_prefix",
                      "canonical_not_mixed"):
            if field not in crash:
                errors.append(f"INDEX_DR_STATE_INVALID: {cid}.{field} missing")
        if cid in ("D-R12", "D-R13", "D-R14") and crash.get("canonical_is_prefix") is not True:
            errors.append(f"INDEX_DR_STATE_INVALID: {cid} canonical at crash is not the validated prefix")
        if cid == "D-R11" and crash.get("canonical_not_mixed") is not True:
            errors.append(f"INDEX_DR_STATE_INVALID: D-R11 canonical at crash is mixed")
        if state.get("original_copy_identical") is not True:
            errors.append(f"INDEX_DR_STATE_INVALID: {cid} original copy not byte-identical")
        if state.get("projection_verified") is not True:
            errors.append(f"INDEX_DR_STATE_INVALID: {cid} projection not verified after recovery")

    return errors


def _check_file(run_root: Path, rel: str, owner: str, kind: str) -> list[str]:
    from pathlib import PurePosixPath

    errors: list[str] = []
    pure = PurePosixPath(rel)
    if pure.is_absolute():
        return [f"PATH_NOT_RUN_RELATIVE: {owner} {kind} {rel}"]
    if ".." in pure.parts:
        return [f"PATH_ESCAPE: {owner} {kind} {rel}"]
    target = (run_root / rel).resolve()
    if not target.is_relative_to(run_root.resolve()):
        return [f"PATH_ESCAPE: {owner} {kind} {rel}"]
    if not target.is_file():
        return [f"PATH_NOT_FOUND: {owner} {kind} {rel}"]
    return errors


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--run", help="run id (directory name) to create")
    parser.add_argument("--repetitions", type=int, default=3)
    parser.add_argument("--validate", help="run root to validate")
    args = parser.parse_args()
    if args.validate:
        return validate_run(Path(args.validate).resolve())
    if args.run:
        run_dir = collect_run(args.run, args.repetitions)
        return validate_run(run_dir)
    parser.error("need --run <run-id> or --validate <run-root>")


if __name__ == "__main__":
    sys.exit(main())
