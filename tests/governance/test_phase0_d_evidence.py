"""CD-P0-D-RCA-01 regressions: matrix aggregation and D-evidence validator
must fail closed on failed subcases and status inconsistencies."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]


def _load_matrix_runner():
    import importlib.util

    spec = importlib.util.spec_from_file_location(
        "poc_d_vault_poc_imports", REPO_ROOT / "poc/phase0/D-vault/poc_imports.py")
    loader = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(loader)
    return loader.load("matrix_runner")


def _load_evidence_runner():
    import importlib.util

    spec = importlib.util.spec_from_file_location(
        "poc_ev", REPO_ROOT / "poc/phase0/D-vault/evidence_runner.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _entry(status_reps: str = "PASS", subcases: list[dict] | None = None) -> dict:
    reps = [{"rep": i, "status": status_reps, "observed": "ok", "duration_ms": 1}
            for i in range(1, 4)]
    return {"id": "ANCHOR", "class": "REQUIRED", "repetitions": reps,
            "expected": "e", "observed": "ok", "subcases": subcases or []}


def test_failed_subcase_fails_parent_check() -> None:
    matrix = _load_matrix_runner()
    runner = matrix.MatrixRunner.__new__(matrix.MatrixRunner)
    runner.repetitions = 3
    runner.results = {
        "D-F03": _entry(subcases=[{"name": "sub-a", "status": "PASS", "observed": "o"},
                                 {"name": "sub-b", "status": "FAIL", "observed": "boom"}]),
    }
    runner._aggregate()
    assert runner.results["D-F03"]["status"] == "FAIL"
    assert "sub-b" in runner.results["D-F03"]["observed"]
    assert "FAIL" in runner.results["D-F03"]["observed"]


def test_all_subcases_pass_keeps_parent_pass() -> None:
    matrix = _load_matrix_runner()
    runner = matrix.MatrixRunner.__new__(matrix.MatrixRunner)
    runner.repetitions = 3
    runner.results = {
        "D-F03": _entry(subcases=[{"name": "sub-a", "status": "PASS", "observed": "o"}]),
    }
    runner._aggregate()
    assert runner.results["D-F03"]["status"] == "PASS"


def test_no_subcases_keeps_existing_behavior() -> None:
    matrix = _load_matrix_runner()
    runner = matrix.MatrixRunner.__new__(matrix.MatrixRunner)
    runner.repetitions = 3
    runner.results = {"D-F03": _entry()}
    runner._aggregate()
    assert runner.results["D-F03"]["status"] == "PASS"
    runner.results["D-F03"]["repetitions"][1]["status"] = "FAIL"
    runner._aggregate()
    assert runner.results["D-F03"]["status"] == "FAIL"


def _write_fake_run(tmp_path: Path, *, matrix_status: str, manifest_status: str,
                    subcases: list[dict] | None, verdict: str) -> Path:
    run_root = tmp_path / "run"
    (run_root / "commands").mkdir(parents=True)
    (run_root / "logs").mkdir(parents=True)
    entry = _entry(subcases=subcases)
    reps = []
    for i in range(1, 4):
        log = run_root / "logs" / f"D-F03-r{i}.stdout"
        log.write_text("out", encoding="utf-8")
        (run_root / "logs" / f"D-F03-r{i}.stderr").write_text("", encoding="utf-8")
        reps.append({"rep": i, "status": "PASS", "observed": "ok", "duration_ms": 1,
                     "stdout_path": f"logs/D-F03-r{i}.stdout",
                     "stderr_path": f"logs/D-F03-r{i}.stderr"})
    entry["repetitions"] = reps
    entry["status"] = matrix_status
    ev = _load_evidence_runner()
    all_entries = []
    for cid in ev.ALL_CHECKS:
        clone = json.loads(json.dumps(entry))
        clone["id"] = cid
        if subcases and cid != "D-F03":
            clone["subcases"] = [{"name": "s", "status": "PASS", "observed": "o"}]
        all_entries.append(clone)
    (run_root / "fault-matrix.json").write_text(
        json.dumps({"checks": all_entries}) + "\n", encoding="utf-8")
    checks = [{"id": c["id"], "class": "REQUIRED", "status": manifest_status,
               "expected": "e", "observed": "o", "evidence": ["fault-matrix.json"],
               "duration_ms": 1} for c in all_entries]
    (run_root / "commands" / "c.stdout").write_text("", encoding="utf-8")
    manifest = {
        "manifest_schema_version": 1, "evidence_schema_version": 1, "poc": "D",
        "run_id": "run", "candidate_sha": "a" * 40, "source_sha": "b" * 40,
        "environment": {"host": "h", "macos": "m", "arch": "arm64", "browsers": [],
                        "node": "n", "python": "p"},
        "commands": [{"cmd": "true", "exit": 0, "log": "commands/c.stdout"}],
        "checks": checks, "verdict": verdict, "operator": "z", "reviewer": "d",
    }
    (run_root / "manifest.json").write_text(json.dumps(manifest) + "\n", encoding="utf-8")
    return run_root


def test_validator_rejects_subcase_fail_with_parent_pass(tmp_path: Path) -> None:
    ev = _load_evidence_runner()
    run_root = _write_fake_run(
        tmp_path, matrix_status="PASS", manifest_status="PASS",
        subcases=[{"name": "provider-crash-before-receipt", "status": "FAIL",
                   "observed": "calls=1 disclosure=False"}],
        verdict="PASS")
    rc = ev.validate_run(run_root)
    assert rc != 0
    output = subprocess.run(
        [sys.executable, "-c",
         f"import importlib.util,sys;spec=importlib.util.spec_from_file_location('ev',{str(REPO_ROOT / 'poc/phase0/D-vault/evidence_runner.py')!r});m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);m.validate_run({str(run_root)!r})"],
        capture_output=True, text=True, cwd=str(REPO_ROOT))
    assert "SUBCASE_FAILED" in output.stdout
    assert "MATRIX_STATUS_MISMATCH" in output.stdout  # parent PASS recomputes FAIL


def test_validator_rejects_matrix_fail_with_manifest_pass(tmp_path: Path) -> None:
    ev = _load_evidence_runner()
    run_root = _write_fake_run(
        tmp_path, matrix_status="FAIL", manifest_status="PASS",
        subcases=None, verdict="FAIL")
    rc = ev.validate_run(run_root)
    assert rc != 0


def test_validator_accepts_fully_consistent_pass(tmp_path: Path) -> None:
    ev = _load_evidence_runner()
    run_root = _write_fake_run(
        tmp_path, matrix_status="PASS", manifest_status="PASS",
        subcases=[{"name": "s", "status": "PASS", "observed": "o"}],
        verdict="PASS")
    rc = ev.validate_run(run_root)
    assert rc == 0
