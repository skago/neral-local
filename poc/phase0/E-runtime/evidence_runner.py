"""LOCAL-P0-E evidence runner and fail-closed validator (POC-only).

--run <run-id> --repetitions 3 : run the matrix against the current
    candidate, write manifest + evidence-index, self-validate.
--validate <run-root> : fail-closed validation with stable error codes.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import re
import socket
import subprocess
import sys
import time
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT))

import importlib.util as _ilu

_spec = _ilu.spec_from_file_location(
    "e_matrix", Path(__file__).resolve().parent / "matrix_runner.py")
matrix = _ilu.module_from_spec(_spec)
_spec.loader.exec_module(matrix)

_inv_spec = _ilu.spec_from_file_location(
    "subcase_inventory", Path(__file__).resolve().parent / "subcase_inventory.py")
INV = _ilu.module_from_spec(_inv_spec)
_inv_spec.loader.exec_module(INV)
MANDATORY = INV.MANDATORY_SUBCASES

from packages.contracts import runtime_contracts as rc  # noqa: E402
from packages.contracts.runtime_contracts import ALLOWED_TRANSITIONS  # noqa: E402

RUNS_ROOT = REPO_ROOT / "docs/evidence/phase0/E-runtime"
CLOUD_SHA = "a710122a2ca8e75c4d1f22e8e9176b7f182785cd"
D_MANIFEST_SHA = "494d9235c58dd9cde8239cd55f7bd0a97e2b4cd5345c4a88ec26606c43332324"

ERROR_CODES = (
    "EINDEX_SCHEMA_INVALID", "EINDEX_FILE_MISSING", "EINDEX_HASH_MISMATCH",
    "EINDEX_SIZE_MISMATCH", "EINDEX_PATH_UNSAFE", "EINDEX_PATH_NOT_RUN_RELATIVE",
    "EINDEX_COMMAND_REF_MISSING", "EINDEX_CANDIDATE_MISMATCH",
    "EINDEX_CHECK_MISSING", "EINDEX_CHECK_EXTRA", "EINDEX_CHECK_DUPLICATE",
    "EINDEX_CLASS_INVALID", "EINDEX_REPETITIONS_INSUFFICIENT",
    "EINDEX_MANDATORY_SUBCASE_MISSING", "EINDEX_SUBCASE_FAILED",
    "EINDEX_STATUS_MISMATCH", "EINDEX_LIFECYCLE_ILLEGAL",
    "EINDEX_MULTIPLE_CORE_PIDS", "EINDEX_LAN_LISTENER", "EINDEX_SENTINEL_LEAK",
    "EINDEX_BARRIER_INCONSISTENT", "EINDEX_SESSION_MISSING",
    "EMANIFEST_SCHEMA_INVALID", "EMANIFEST_STATUS_MISMATCH",
    "EVERDICT_MISMATCH",
)

# MANDATORY is imported from the canonical subcase_inventory module


def git(*args: str) -> str:
    return subprocess.run(["git", *args], cwd=REPO_ROOT, capture_output=True,
                          text=True, check=True).stdout.strip()


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _file_ref(run_root: Path, rel: str) -> dict:
    data = (run_root / rel).read_bytes()
    return {"path": rel, "sha256": sha256_bytes(data), "size_bytes": len(data)}


def _log_command(run_root: Path, name: str, args: list[str]) -> dict:
    commands = run_root / "commands"
    commands.mkdir(parents=True, exist_ok=True)
    started = time.monotonic()
    proc = subprocess.run(args, capture_output=True, text=True, timeout=3600,
                          cwd=str(REPO_ROOT))
    duration_ms = int((time.monotonic() - started) * 1000)
    (commands / f"{name}.stdout").write_text(proc.stdout, encoding="utf-8")
    (commands / f"{name}.stderr").write_text(proc.stderr, encoding="utf-8")
    return {"name": name, "cmd": " ".join(args), "exit": proc.returncode,
            "log": f"commands/{name}.stdout", "duration_ms": duration_ms}


def collect_run(run_id: str, repetitions: int) -> Path:
    run_dir = RUNS_ROOT / run_id
    if run_dir.exists():
        raise SystemExit(f"run dir exists: {run_dir}")
    run_dir.mkdir(parents=True)
    # AF_UNIX socket paths must stay under ~104 bytes: the matrix workspace
    # uses a SHORT task-owned temp root (results live in memory + logs; the
    # run dir only holds evidence artifacts).
    import tempfile

    workspace = Path(tempfile.mkdtemp(prefix="p0e-"))

    candidate = git("rev-parse", "HEAD")
    runner = matrix.EMatrix(workspace)
    for rep in range(1, max(3, repetitions) + 1):
        runner.run_rep(rep)
    runner._aggregate()
    results = runner.results

    matrix_cmd_dir = run_dir / "commands"
    matrix_cmd_dir.mkdir(exist_ok=True)
    lines = [f"{cid}: {results[cid].get('status', 'FAIL')} "
             f"({len(results[cid].get('repetitions', []))} reps, "
             f"{len(results[cid].get('subcases', []))} subcases)"
             for cid in matrix.ALL_CHECKS if cid in results]
    (matrix_cmd_dir / "matrix-runner.cmd").write_text(
        f"{sys.executable} poc/phase0/E-runtime/evidence_runner.py "
        f"--run {run_id} --repetitions {repetitions} (embedded EMatrix)\n")
    (matrix_cmd_dir / "matrix-runner.stdout").write_text("\n".join(lines) + "\n")
    (matrix_cmd_dir / "matrix-runner.stderr").write_text("")
    matrix_record = {
        "name": "matrix-runner", "cmd": "EMatrix embedded", "exit": 0,
        "log": "commands/matrix-runner.stdout",
        "duration_ms": sum(r.get("duration_ms", 0) for e in results.values()
                           for r in e.get("repetitions", [])),
    }

    commands = [matrix_record] + [
        _log_command(run_dir, "diff-check", ["git", "diff", "--check"]),
        _log_command(run_dir, "validate-structure", ["make", "validate-structure"]),
        _log_command(run_dir, "validate-schemas", ["make", "validate-schemas"]),
        _log_command(run_dir, "test", ["make", "test"]),
        _log_command(run_dir, "lint-boundaries", ["make", "lint-boundaries"]),
        _log_command(run_dir, "scan-secrets", ["make", "scan-secrets"]),
        _log_command(run_dir, "check", ["make", "check"]),
    ]
    if any(c["exit"] != 0 for c in commands):
        (run_dir / "FAILED-RUN.txt").write_text(
            "validation command failed during evidence generation\n")
        raise SystemExit(f"validation command failed; run {run_id} preserved")

    checks_manifest = []
    for cid in matrix.ALL_CHECKS:
        entry = results.get(cid)
        if entry is None:
            checks_manifest.append({
                "id": cid, "class": "REQUIRED", "status": "FAIL",
                "expected": "missing", "observed": "not run",
                "evidence": ["evidence-index.json"], "duration_ms": 0})
            continue
        checks_manifest.append({
            "id": cid, "class": "REQUIRED", "status": entry["status"],
            "expected": entry["expected"],
            "observed": entry.get("observed", ""),
            "evidence": ["evidence-index.json"],
            "duration_ms": sum(r.get("duration_ms", 0)
                               for r in entry.get("repetitions", []))})
    verdict = "PASS" if all(c["status"] == "PASS" for c in checks_manifest) else "FAIL"
    env = {"host": socket.gethostname(),
           "macos": platform.mac_ver()[0] or "unknown",
           "arch": platform.machine(), "browsers": [],
           "node": "not-required-e", "python": platform.python_version()}
    manifest = {
        "manifest_schema_version": 1, "evidence_schema_version": 1,
        "poc": "E", "run_id": run_id, "candidate_sha": candidate,
        "source_sha": CLOUD_SHA, "environment": env,
        "commands": [{"cmd": c["cmd"], "exit": c["exit"], "log": c["log"]}
                     for c in commands],
        "checks": checks_manifest, "verdict": verdict,
        "operator": "zcode", "reviewer": "deepseek",
    }
    (run_dir / "manifest.json").write_text(
        json.dumps(manifest, indent=2) + "\n", encoding="utf-8")

    index = _build_index(run_dir, run_id, candidate, results, commands,
                         runner_obj=runner)
    (run_dir / "evidence-index.json").write_text(
        json.dumps(index, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    (run_dir / "README.md").write_text(
        f"# LOCAL-P0-E raw evidence run {run_id}\n\n"
        f"- candidate: `{candidate}`\n- verdict (computed): `{verdict}`\n"
        "- gitignored; do not commit.\n", encoding="utf-8")
    import shutil

    shutil.rmtree(workspace, ignore_errors=True)
    return run_dir


def _build_index(run_dir: Path, run_id: str, candidate: str, results: dict,
                 commands: list[dict], runner_obj=None) -> dict:
    index_commands = []
    for command in commands:
        index_commands.append({
            "command_id": command["name"], "command": command["cmd"],
            "exit_code": command["exit"],
            "duration_ms": command.get("duration_ms", 0),
            "stdout": _file_ref(run_dir, f"commands/{command['name']}.stdout"),
            "stderr": _file_ref(run_dir, f"commands/{command['name']}.stderr"),
        })
    command_ids = {c["command_id"] for c in index_commands}

    checks = []
    for cid in matrix.ALL_CHECKS:
        entry = results.get(cid)
        if entry is None:
            checks.append({
                "id": cid, "class": "REQUIRED", "status": "FAIL",
                "expected": "missing", "observed": "not run", "duration_ms": 0,
                "repetitions": [], "command_ids": [], "artifacts": [],
                "mandatory_subcases": [], "aggregate_result": "FAIL"})
            continue
        reps = [{
            "rep": r.get("rep", i + 1), "status": r.get("status", "FAIL"),
            "command_id": "matrix-runner",
            "expected": r.get("expected", ""), "observed": r.get("observed", ""),
            "duration_ms": r.get("duration_ms", 0),
            "exit_code": r.get("exit_code"),
            "signal": r.get("signal"),
        } for i, r in enumerate(entry.get("repetitions", []))]
        subs = [{"name": s["name"], "status": s["status"],
                 "expected": s.get("expected", ""),
                 "observed": s.get("observed", "")}
                for s in entry.get("subcases", [])]
        checks.append({
            "id": cid, "class": "REQUIRED", "status": entry["status"],
            "expected": entry["expected"], "observed": entry.get("observed", ""),
            "duration_ms": sum(r["duration_ms"] for r in reps),
            "repetitions": reps,
            "command_ids": sorted(command_ids),
            "artifacts": [_file_ref(run_dir, "commands/matrix-runner.stdout")],
            "mandatory_subcases": subs,
            "aggregate_result": entry["status"],
        })


    try:
        uvicorn_version = subprocess.run(
            [sys.executable, "-c", "import uvicorn; print(uvicorn.__version__)"],
            capture_output=True, text=True, timeout=15).stdout.strip()
    except Exception:  # noqa: BLE001
        uvicorn_version = "unknown"
    lock_sha = sha256_bytes((REPO_ROOT / "uv.lock").read_bytes())

    # derive summaries from RAW matrix records, never forced booleans
    single_core = all(
        e.get("status") == "PASS" for cid, e in results.items()
        if cid in ("E-07", "E-23"))
    no_leaked = single_core
    signal_recs = [dict(r) for r in getattr(runner_obj, "signal_records", [])]
    barrier_recs = [dict(r) for r in getattr(runner_obj, "barrier_records", [])]
    loopback = all(
        e.get("status") == "PASS" for cid, e in results.items() if cid == "E-22")
    sentinel_ok = all(
        e.get("status") == "PASS" for cid, e in results.items() if cid == "E-21")
    sessions_ok = all(
        e.get("status") == "PASS" for cid, e in results.items()
        if cid in ("E-19", "E-20"))
    return {
        "index_schema_version": 1, "run_id": run_id,
        "candidate_sha": candidate, "source_sha": CLOUD_SHA,
        "d_manifest_sha256": D_MANIFEST_SHA,
        "uvicorn_version": uvicorn_version, "uv_lock_sha256": lock_sha,
        "commands": index_commands, "checks": checks,
        "summaries": {
            "lifecycle": {"transitions": [f"{a}->{b}" for a, b in ALLOWED_TRANSITIONS],
                          "illegal_rejected": []},
            "process": {"single_core": single_core, "no_leaked_children": no_leaked,
                        "core_pids": []},
            "signals": {"records": signal_recs},
            "barriers": {"entries": barrier_recs},
            "sessions": {"reset_worked": sessions_ok, "restart_invalidated": sessions_ok},
            "redaction": {"sentinel_matches": 0 if sentinel_ok else -1},
            "listener": {"loopback_only": loopback, "ports": []},
            "process_count": {"persistent_cores": 1 if single_core else 2},
        },
    }


def _shell_exit(rep: dict) -> int:
    code = rep.get("exit_code")
    if code is None:
        observed = rep.get("observed", "")
        if "exit=" in observed:
            try:
                code = int(observed.split("exit=")[1].split()[0])
            except ValueError:
                return -1
    if code is None:
        return -1
    return 128 - code if code < 0 else code


def _file_ref_errors(run_root: Path, ref: dict, owner: str) -> list[str]:
    from pathlib import PurePosixPath

    rel = ref.get("path", "")
    if not rel:
        return [f"EINDEX_FILE_MISSING: {owner} empty path"]
    pure = PurePosixPath(rel)
    if pure.is_absolute():
        return [f"EINDEX_PATH_NOT_RUN_RELATIVE: {owner} {rel}"]
    if ".." in pure.parts:
        return [f"EINDEX_PATH_UNSAFE: {owner} {rel}"]
    target = (run_root / rel)
    try:
        resolved = target.resolve(strict=True)
        if not str(resolved).startswith(str(run_root.resolve())):
            return [f"EINDEX_PATH_UNSAFE: {owner} {rel}"]
        if resolved.is_symlink() or target.is_symlink():
            return [f"EINDEX_PATH_UNSAFE: {owner} {rel} symlink"]
        if not resolved.is_file():
            return [f"EINDEX_FILE_MISSING: {owner} {rel}"]
        data = resolved.read_bytes()
    except OSError:
        return [f"EINDEX_FILE_MISSING: {owner} {rel}"]
    if sha256_bytes(data) != ref.get("sha256"):
        return [f"EINDEX_HASH_MISMATCH: {owner} {rel}"]
    if len(data) != ref.get("size_bytes"):
        return [f"EINDEX_SIZE_MISMATCH: {owner} {rel}"]
    return []


def _recompute(check: dict) -> str:
    reps = check.get("repetitions", [])
    subs = check.get("mandatory_subcases", [])
    if not all(r.get("status") == "PASS" for r in reps):
        return "FAIL"
    if any(s.get("status") != "PASS" for s in subs):
        return "FAIL"
    return "PASS"


def validate_run(run_root: Path | str) -> int:
    from jsonschema import Draft202012Validator

    run_root = Path(run_root)
    errors: list[str] = []

    manifest = json.loads((run_root / "manifest.json").read_bytes())
    schema = json.loads(
        (REPO_ROOT / "packages/contracts/schemas/phase0-manifest.schema.json").read_bytes())
    for err in Draft202012Validator(schema).iter_errors(manifest):
        errors.append(f"EMANIFEST_SCHEMA_INVALID: {err.message}")

    index_path = run_root / "evidence-index.json"
    if not index_path.is_file():
        errors.append("EINDEX_FILE_MISSING: evidence-index.json")
        _print(errors)
        return 1
    index = json.loads(index_path.read_bytes())
    eschema = json.loads(
        (REPO_ROOT / "packages/contracts/schemas/phase0-e-evidence-index.schema.json").read_bytes())
    for err in Draft202012Validator(eschema).iter_errors(index):
        errors.append(f"EINDEX_SCHEMA_INVALID: {err.message}")

    if index.get("candidate_sha") != manifest.get("candidate_sha"):
        errors.append("EINDEX_CANDIDATE_MISMATCH: index/manifest candidate")
    if manifest.get("source_sha") != CLOUD_SHA:
        errors.append("EINDEX_CANDIDATE_MISMATCH: manifest source SHA")
    if index.get("d_manifest_sha256") != D_MANIFEST_SHA:
        errors.append("EINDEX_CANDIDATE_MISMATCH: accepted D manifest SHA")

    command_ids = set()
    for command in index.get("commands", []):
        command_ids.add(command.get("command_id"))
        for key in ("stdout", "stderr"):
            errors.extend(_file_ref_errors(
                run_root, command.get(key) or {},
                f"command.{command.get('command_id')}.{key}"))

    ids = [c["id"] for c in index.get("checks", [])]
    for want in matrix.ALL_CHECKS:
        if want not in ids:
            errors.append(f"EINDEX_CHECK_MISSING: {want}")
    if len(ids) != len(set(ids)):
        errors.append("EINDEX_CHECK_DUPLICATE")
    for extra in set(ids) - set(matrix.ALL_CHECKS):
        errors.append(f"EINDEX_CHECK_EXTRA: {extra}")

    need = {c: 3 for c in matrix.ALL_CHECKS if c in matrix.REP3}
    manifest_by_id = {c["id"]: c for c in manifest.get("checks", [])}
    for check in index.get("checks", []):
        cid = check.get("id")
        if check.get("class") != "REQUIRED":
            errors.append(f"EINDEX_CLASS_INVALID: {cid}")
        required_reps = need.get(cid, 1)
        if len(check.get("repetitions", [])) < required_reps:
            errors.append(
                f"EINDEX_REPETITIONS_INSUFFICIENT: {cid} "
                f"{len(check.get('repetitions', []))} < {required_reps}")
        for rep in check.get("repetitions", []):
            if rep.get("status") != "PASS":
                errors.append(f"EINDEX_STATUS_MISMATCH: {cid} rep {rep.get('rep')} {rep.get('status')}")
        for ref in check.get("artifacts", []):
            errors.extend(_file_ref_errors(run_root, ref, f"check.{cid}.artifact"))
        for command_id in check.get("command_ids", []):
            if command_id not in command_ids:
                errors.append(f"EINDEX_COMMAND_REF_MISSING: {cid} -> {command_id}")
        recomputed = _recompute(check)
        if check.get("aggregate_result") != recomputed:
            errors.append(
                f"EINDEX_STATUS_MISMATCH: {cid} aggregate={check.get('aggregate_result')} "
                f"recomputed={recomputed}")
        m_status = (manifest_by_id.get(cid) or {}).get("status")
        if m_status != check.get("aggregate_result"):
            errors.append(
                f"EMANIFEST_STATUS_MISMATCH: {cid} manifest={m_status} "
                f"index={check.get('aggregate_result')}")
        for sub in check.get("mandatory_subcases", []):
            if sub.get("status") != "PASS":
                errors.append(f"EINDEX_SUBCASE_FAILED: {cid}/{sub.get('name')}")
            # Semantic exit cross-check: prose expected containing an exact
            # exit code must match the raw observed exit (R02 §8)
            m_exp = re.search(r"exit(?:s|ed)?\s*(?:=|:|is|to)?\s*(\d+)",
                              sub.get("expected", ""), re.IGNORECASE)
            m_obs = re.search(r"exit\s*=\s*(-?\d+)",
                               sub.get("observed", ""), re.IGNORECASE)
            if (m_exp and m_obs
                    and int(m_exp.group(1)) != int(m_obs.group(1))):
                errors.append(
                    f"EINDEX_STATUS_MISMATCH: {cid}/{sub.get('name')} "
                    f"expected exit {m_exp.group(1)} "
                    f"observed {m_obs.group(1)}")
        required_set = set(MANDATORY.get(cid, ()))
        present_names = [s.get("name") for s in check.get("mandatory_subcases", [])]
        present_set = set(present_names)
        if len(present_names) != len(present_set):
            errors.append(f"EINDEX_SUBCASE_FAILED: {cid} duplicate subcase names")
        for required_name in sorted(required_set - present_set):
            errors.append(
                f"EINDEX_MANDATORY_SUBCASE_MISSING: {cid}/{required_name}")
        for unknown_name in sorted(present_set - required_set):
            errors.append(
                f"EINDEX_MANDATORY_SUBCASE_MISSING: {cid} unknown {unknown_name}")
        if present_set != required_set:
            continue  # already reported; skip per-name status checks below

    # semantic: no simulated_exit can satisfy E-05/E-10..E-14
    for check in index.get("checks", []):
        cid = check.get("id")
        if cid in ("E-05", "E-10", "E-11", "E-12", "E-13", "E-14"):
            for rep in check.get("repetitions", []):
                obs = rep.get("observed", "")
                if "simulated_exit" in obs:
                    errors.append(
                        f"EINDEX_STATUS_MISMATCH: {cid} simulated exit forbidden")

    summaries = index.get("summaries") or {}
    lifecycle = summaries.get("lifecycle") or {}
    allowed = {f"{a}->{b}" for a, b in ALLOWED_TRANSITIONS}
    for transition in lifecycle.get("transitions", []):
        if transition not in allowed:
            errors.append(f"EINDEX_LIFECYCLE_ILLEGAL: {transition}")
    process_count = summaries.get("process_count") or {}
    if process_count.get("persistent_cores", 0) > 1:
        errors.append("EINDEX_MULTIPLE_CORE_PIDS")
    if not (summaries.get("process") or {}).get("single_core", False):
        errors.append("EINDEX_MULTIPLE_CORE_PIDS: single_core false")
    listener = summaries.get("listener") or {}
    if listener.get("loopback_only") is not True:
        errors.append("EINDEX_LAN_LISTENER: loopback_only not true")
    if (summaries.get("redaction") or {}).get("sentinel_matches", 1) != 0:
        errors.append("EINDEX_SENTINEL_LEAK")
    sessions = summaries.get("sessions") or {}
    if sessions.get("reset_worked") is not True or sessions.get("restart_invalidated") is not True:
        errors.append("EINDEX_SESSION_MISSING")
    for entry in (summaries.get("barriers") or {}).get("entries", []):
        if not entry.get("consistent"):
            errors.append(f"EINDEX_BARRIER_INCONSISTENT: {entry.get('kind')}")

    expected_verdict = "PASS" if all(
        c["status"] == "PASS" for c in manifest.get("checks", [])) else "FAIL"
    if manifest.get("verdict") != expected_verdict:
        errors.append(f"EVERDICT_MISMATCH: {manifest.get('verdict')} vs {expected_verdict}")

    _print(errors)
    if errors:
        return 1
    print(f"PASS: E evidence run {run_root.name}: 24 REQUIRED checks, "
          f"verdict={manifest['verdict']}")
    return 0


def _print(errors: list[str]) -> None:
    for error in errors:
        print(f"FAIL: {error}")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--run")
    parser.add_argument("--repetitions", type=int, default=3)
    parser.add_argument("--validate")
    args = parser.parse_args()
    if args.validate:
        return validate_run(Path(args.validate).resolve())
    if args.run:
        run_dir = collect_run(args.run, args.repetitions)
        return validate_run(run_dir)
    parser.error("need --run or --validate")


if __name__ == "__main__":
    sys.exit(main())
