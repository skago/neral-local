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
    # consistent evidence index derived from the same entries
    import hashlib

    def ref(rel: str) -> dict:
        data = (run_root / rel).read_bytes()
        return {"path": rel, "sha256": hashlib.sha256(data).hexdigest(),
                "size_bytes": len(data)}

    index_commands = [{
        "command_id": "c", "command": "true", "exit_code": 0, "duration_ms": 1,
        "stdout": ref("commands/c.stdout"),
        "stderr": ref("commands/c.stdout"),
    }]
    index_checks = []
    for clone in all_entries:
        cid = clone["id"]
        subs = [{"name": s["name"], "status": s["status"], "expected": s.get("expected", "e"),
                 "observed": s.get("observed", "o")} for s in clone.get("subcases", [])]
        if cid == "D-F18":
            existing = {s["name"] for s in subs}
            for n in MANDATORY_SYMLINK_SUBCASES:
                if n not in existing:
                    subs.append({"name": n, "status": "PASS", "expected": "e",
                                 "observed": "o"})
        recomputed = "PASS" if all(r["status"] == "PASS" for r in clone["repetitions"]) and all(
            s["status"] == "PASS" for s in subs) else "FAIL"
        index_checks.append({
            "id": cid, "class": "REQUIRED", "status": clone.get("status", "PASS"),
            "expected": "e", "observed": "o", "duration_ms": 3,
            "repetitions": [{"rep": i, "status": "PASS", "command_id": "c"} for i in range(1, 4)],
            "command_ids": ["c"],
            "artifacts": [ref("fault-matrix.json")],
            "subcases": subs, "aggregate_result": clone.get("status", "PASS"),
        })
    (run_root / "commands" / "cmd-a.stdout").write_text("out", encoding="utf-8")
    (run_root / "commands" / "cmd-a.stderr").write_text("", encoding="utf-8")
    ledgers = run_root / "provider-ledgers"
    ledgers.mkdir(exist_ok=True)
    windows = {}
    for name in ("before", "after"):
        ledger = ledgers / f"{name}.jsonl"
        ledger.write_text('{"call":1}\n', encoding="utf-8")
        windows[name] = {"ledger": ref(f"provider-ledgers/{name}.jsonl"),
                         "calls": 1, "summary": "s"}
    index = {
        "index_schema_version": 1, "run_id": "run", "candidate_sha": "a" * 40,
        "source_sha": "b" * 40, "commands": index_commands, "checks": index_checks,
        "provider_windows": windows,
        "d_f16_boundaries": {"required": ["b1"], "actual": ["b1"],
                             "real_enospc_mapped": True},
        "d_r_state": {cid: {"crash_time": {
            "classification": "healthy", "canonical_sha256": "h", "canonical_size": 1,
            "canonical_is_original": False, "canonical_is_prefix": True,
            "canonical_not_mixed": True},
            "original_copy_identical": True, "projection_verified": True}
            for cid in ("D-R11", "D-R12", "D-R13", "D-R14")},
    }
    (run_root / "evidence-index.json").write_text(json.dumps(index) + "\n", encoding="utf-8")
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


# --- CD-P0-D-REMEDIATION-02: evidence-index validator negative cases ---------

def _file_ref_of(path: Path, rel: str) -> dict:
    import hashlib

    data = path.read_bytes()
    return {"path": rel, "sha256": hashlib.sha256(data).hexdigest(),
            "size_bytes": len(data)}


def _provider_windows(run_root: Path) -> dict:
    ledgers_dir = run_root / "provider-ledgers"
    ledgers_dir.mkdir(parents=True, exist_ok=True)
    windows = {}
    for name in ("before", "after"):
        ledger = ledgers_dir / f"{name}.jsonl"
        ledger.write_text('{"call": 1}\n', encoding="utf-8")
        windows[name] = {
            "ledger": _file_ref_of(ledger, f"provider-ledgers/{name}.jsonl"),
            "calls": 1, "summary": "s",
        }
    return windows


MANDATORY_SYMLINK_SUBCASES = (
    "backup-symlinked-vault-root-inside-target",
    "backup-target-symlink-to-inside",
    "backup-symlinked-vault-root-legal-sibling",
)


def _index_stub(run_root: Path) -> dict:
    import hashlib

    commands = []
    for name in ("cmd-a", "cmd-b"):
        for suffix in ("stdout", "stderr"):
            f = run_root / "commands" / f"{name}.{suffix}"
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text(f"{suffix}-content", encoding="utf-8")
    commands.append({
        "command_id": "cmd-a", "command": "true", "exit_code": 0, "duration_ms": 1,
        "stdout": _file_ref_of(run_root / "commands/cmd-a.stdout", "commands/cmd-a.stdout"),
        "stderr": _file_ref_of(run_root / "commands/cmd-a.stderr", "commands/cmd-a.stderr"),
    })
    checks = []
    for cid in ev_ALL_CHECKS():
        reps = [{"rep": i, "status": "PASS", "command_id": "cmd-a"} for i in range(1, 4)]
        subs = []
        if cid == "D-F18":
            subs = [{"name": n, "status": "PASS", "expected": "e", "observed": "o"}
                    for n in MANDATORY_SYMLINK_SUBCASES]
        checks.append({
            "id": cid, "class": "REQUIRED", "status": "PASS",
            "expected": "e", "observed": "o", "duration_ms": 3,
            "repetitions": reps, "command_ids": ["cmd-a"],
            "artifacts": [], "subcases": subs, "aggregate_result": "PASS",
        })
    index = {
        "index_schema_version": 1, "run_id": "r", "candidate_sha": "a" * 40,
        "source_sha": "b" * 40, "commands": commands, "checks": checks,
        "provider_windows": _provider_windows(run_root),
        "d_f16_boundaries": {"required": ["b1"], "actual": ["b1"],
                             "real_enospc_mapped": True},
        "d_r_state": {cid: {"crash_time": {
            "classification": "healthy", "canonical_sha256": "h",
            "canonical_size": 1, "canonical_is_original": False,
            "canonical_is_prefix": True, "canonical_not_mixed": True},
            "original_copy_identical": True, "projection_verified": True}
            for cid in ("D-R11", "D-R12", "D-R13", "D-R14")},
    }
    return index


def ev_ALL_CHECKS():
    ev = _load_evidence_runner()
    return ev.ALL_CHECKS


def _validate_index(index: dict, run_root: Path, manifest: dict, matrix: dict) -> list[str]:
    ev = _load_evidence_runner()
    return ev._validate_evidence_index(run_root, manifest, matrix, index=index)


def _base_ctx(tmp_path: Path):
    ev = _load_evidence_runner()
    run_root = tmp_path / "run"
    run_root.mkdir()
    manifest = {"candidate_sha": "a" * 40, "source_sha": "b" * 40}
    matrix = {"checks": [{"id": cid, "status": "PASS"} for cid in ev.ALL_CHECKS]}
    return run_root, manifest, matrix


def test_index_rejects_missing_stdout(tmp_path: Path) -> None:
    run_root, manifest, matrix = _base_ctx(tmp_path)
    index = _index_stub(run_root)
    (run_root / "commands" / "cmd-a.stdout").unlink()
    errs = _validate_index(index, run_root, manifest, matrix)
    assert any("INDEX_FILE_MISSING" in e and "stdout" in e for e in errs), errs


def test_index_rejects_missing_stderr(tmp_path: Path) -> None:
    run_root, manifest, matrix = _base_ctx(tmp_path)
    index = _index_stub(run_root)
    (run_root / "commands" / "cmd-a.stderr").unlink()
    errs = _validate_index(index, run_root, manifest, matrix)
    assert any("INDEX_FILE_MISSING" in e and "stderr" in e for e in errs), errs


def test_index_rejects_hash_mismatch(tmp_path: Path) -> None:
    run_root, manifest, matrix = _base_ctx(tmp_path)
    index = _index_stub(run_root)
    (run_root / "commands" / "cmd-a.stdout").write_text("tampered", encoding="utf-8")
    errs = _validate_index(index, run_root, manifest, matrix)
    assert any("INDEX_HASH_MISMATCH" in e for e in errs), errs


def test_index_rejects_size_mismatch(tmp_path: Path) -> None:
    run_root, manifest, matrix = _base_ctx(tmp_path)
    index = _index_stub(run_root)
    index["commands"][0]["stdout"]["size_bytes"] = 999
    errs = _validate_index(index, run_root, manifest, matrix)
    assert any("INDEX_SIZE_MISMATCH" in e for e in errs), errs


def test_index_rejects_path_escape(tmp_path: Path) -> None:
    run_root, manifest, matrix = _base_ctx(tmp_path)
    index = _index_stub(run_root)
    index["commands"][0]["stdout"]["path"] = "../outside.txt"
    errs = _validate_index(index, run_root, manifest, matrix)
    assert any("INDEX_PATH_ESCAPE" in e for e in errs), errs


def test_index_rejects_command_reference_missing(tmp_path: Path) -> None:
    run_root, manifest, matrix = _base_ctx(tmp_path)
    index = _index_stub(run_root)
    index["checks"][0]["command_ids"] = ["nope"]
    errs = _validate_index(index, run_root, manifest, matrix)
    assert any("INDEX_COMMAND_REFERENCE_MISSING" in e for e in errs), errs


def test_index_rejects_candidate_mismatch(tmp_path: Path) -> None:
    run_root, manifest, matrix = _base_ctx(tmp_path)
    index = _index_stub(run_root)
    index["candidate_sha"] = "c" * 40
    errs = _validate_index(index, run_root, manifest, matrix)
    assert any("INDEX_CANDIDATE_MISMATCH" in e for e in errs), errs


def test_index_rejects_df16_missing_boundary(tmp_path: Path) -> None:
    run_root, manifest, matrix = _base_ctx(tmp_path)
    index = _index_stub(run_root)
    index["d_f16_boundaries"] = {"required": ["b1", "b2"], "actual": ["b1"],
                                 "real_enospc_mapped": True}
    errs = _validate_index(index, run_root, manifest, matrix)
    assert any("INDEX_DF16_BOUNDARY_MISSING" in e for e in errs), errs


def test_index_rejects_failed_mandatory_subcase(tmp_path: Path) -> None:
    run_root, manifest, matrix = _base_ctx(tmp_path)
    index = _index_stub(run_root)
    for check in index["checks"]:
        if check["id"] == "D-F03":
            check["subcases"] = [{"name": "s", "status": "FAIL",
                                  "expected": "e", "observed": "o"}]
    errs = _validate_index(index, run_root, manifest, matrix)
    assert any("INDEX_SUBCASE_FAILED" in e for e in errs), errs


def test_index_rejects_status_mismatch_vs_matrix(tmp_path: Path) -> None:
    run_root, manifest, matrix = _base_ctx(tmp_path)
    index = _index_stub(run_root)
    for check in matrix["checks"]:
        if check["id"] == "D-F05":
            check["status"] = "FAIL"
    errs = _validate_index(index, run_root, manifest, matrix)
    assert any("INDEX_STATUS_MISMATCH" in e and "D-F05" in e for e in errs), errs


def test_index_rejects_missing_provider_window(tmp_path: Path) -> None:
    run_root, manifest, matrix = _base_ctx(tmp_path)
    index = _index_stub(run_root)
    index["provider_windows"].pop("after")
    errs = _validate_index(index, run_root, manifest, matrix)
    assert any("INDEX_PROVIDER_WINDOW_MISSING" in e for e in errs), errs


def test_index_rejects_dr_state_mixed_canonical(tmp_path: Path) -> None:
    run_root, manifest, matrix = _base_ctx(tmp_path)
    index = _index_stub(run_root)
    index["d_r_state"]["D-R11"]["crash_time"]["canonical_not_mixed"] = False
    errs = _validate_index(index, run_root, manifest, matrix)
    assert any("INDEX_DR_STATE_INVALID" in e and "D-R11" in e for e in errs), errs


def test_index_accepts_consistent_pass(tmp_path: Path) -> None:
    run_root, manifest, matrix = _base_ctx(tmp_path)
    index = _index_stub(run_root)
    errs = _validate_index(index, run_root, manifest, matrix)
    assert errs == [], errs[:5]


# --- REMEDIATION-02-CORRECTIVE-01: mandatory D-F18 symlink subcases ----------

def test_index_rejects_each_missing_mandatory_symlink_subcase(tmp_path: Path) -> None:
    run_root, manifest, matrix = _base_ctx(tmp_path)
    index = _index_stub(run_root)
    df18 = next(c for c in index["checks"] if c["id"] == "D-F18")
    df18["subcases"] = [
        {"name": n, "status": "PASS", "expected": "e", "observed": "o"}
        for n in MANDATORY_SYMLINK_SUBCASES
    ]
    # baseline: full trio passes
    errs = _validate_index(index, run_root, manifest, matrix)
    assert not any("MANDATORY_SUBCASE_MISSING" in e for e in errs)
    # removing ANY one of the trio must be rejected
    for i, drop in enumerate(MANDATORY_SYMLINK_SUBCASES):
        fresh = tmp_path / f"run-drop-{i}"
        fresh.mkdir()
        idx2 = _index_stub(fresh)
        d2 = next(c for c in idx2["checks"] if c["id"] == "D-F18")
        d2["subcases"] = [
            {"name": n, "status": "PASS", "expected": "e", "observed": "o"}
            for n in MANDATORY_SYMLINK_SUBCASES if n != drop
        ]
        errs2 = _validate_index(idx2, fresh, manifest, matrix)
        assert any(f"MANDATORY_SUBCASE_MISSING: D-F18/{drop}" in e for e in errs2), drop
