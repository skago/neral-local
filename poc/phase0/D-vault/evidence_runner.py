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
    provider_ledger = run_dir / "matrix-workspace" / "provider"
    if provider_ledger.is_dir():
        for ledger in provider_ledger.glob("*.jsonl"):
            target = run_dir / "provider-calls.json"
            summary = {}
            ledger_summary = load('fake_provider').ledger_summary

            summary[ledger.stem] = ledger_summary(str(ledger))
            target.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    if not (run_dir / "provider-calls.json").exists():
        (run_dir / "provider-calls.json").write_text("{}\n", encoding="utf-8")

    # validation commands (recorded, run against the candidate)
    commands = [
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

    (run_dir / "README.md").write_text(
        f"# LOCAL-P0-D raw evidence run {run_id}\n\n"
        f"- candidate: `{candidate}`\n- verdict (computed): `{verdict}`\n"
        f"- repetitions: {repetitions}\n- 36 REQUIRED checks in `manifest.json`;\n"
        "  per-repetition detail in `fault-matrix.json` / `recovery-switch.json`.\n"
        "- gitignored raw evidence; do not commit.\n", encoding="utf-8")

    # cleanup the workspace (raw vaults/images) after hashing — the matrix
    # already captured every before/after hash; keep provider ledgers
    import shutil

    for case_dir in task_root.iterdir():
        if case_dir.name == "provider":
            continue
        if case_dir.is_dir():
            shutil.rmtree(case_dir, ignore_errors=True)
    return run_dir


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

    if errors:
        for error in errors:
            print(f"FAIL: {error}")
        return 1
    print(f"PASS: D evidence run {run_root.name}: 36 REQUIRED checks, verdict={manifest['verdict']}")
    return 0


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
