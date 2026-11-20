from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

from tools.governance.scan_secrets import SENTINEL, scan_text

ROOT = Path(__file__).resolve().parents[2]


def run_tool(name: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, f"tools/governance/{name}"],
        cwd=ROOT,
        text=True,
        capture_output=True,
    )


def test_structure() -> None:
    result = run_tool("validate_structure.py")
    assert result.returncode == 0, result.stdout + result.stderr


def test_schemas_and_fixtures() -> None:
    result = run_tool("validate_schemas.py")
    assert result.returncode == 0, result.stdout + result.stderr


def test_boundaries() -> None:
    result = run_tool("check_boundaries.py")
    assert result.returncode == 0, result.stdout + result.stderr


def test_secret_scanner_detects_fake_token() -> None:
    fake = "ghp_" + ("A" * 30)
    assert scan_text(fake)
    assert not scan_text(SENTINEL)


def test_boot_checks_are_unique_and_count_15() -> None:
    text = (ROOT / "docs/roadmap/NERAL_LOCAL_BOOT_01_ZCODE_TASK_PACKET.md").read_text(
        encoding="utf-8"
    )
    ids = re.findall(r"\| (BOOT-\d{2}) \|", text)
    assert len(ids) == 15
    assert len(set(ids)) == 15


# LOCAL-BOOT-01-R1 regressions: the plan-like Phase 0 §9.1/§9.2 contracts must
# validate, and the per-field negatives must fail. Running through errors_for
# keeps these assertions inside `make test`, so any schema regression that
# re-tightens against the plan shape (or re-loosens the negatives) fails
# `make check`.


def test_plan_like_manifest_and_gate_fixtures_validate() -> None:
    from tools.governance.validate_schemas import errors_for

    assert errors_for("phase0-manifest.schema.json", "valid-manifest-plan-like.json") == []
    assert errors_for("phase0-gate.schema.json", "valid-gate-plan-like-string-dataset.json") == []


def test_manifest_contract_negatives_are_rejected() -> None:
    from tools.governance.validate_schemas import errors_for

    assert errors_for("phase0-manifest.schema.json", "invalid-manifest-empty-environment.json")
    assert errors_for("phase0-manifest.schema.json", "invalid-manifest-empty-checks.json")


def test_gate_missing_summary_objects_are_rejected() -> None:
    from tools.governance.validate_schemas import errors_for

    for fixture in (
        "invalid-gate-missing-observational.json",
        "invalid-gate-missing-out-of-scope.json",
        "invalid-gate-missing-exception-eligible.json",
    ):
        assert errors_for("phase0-gate.schema.json", fixture), fixture


def test_ci_is_read_only_and_arm64_fail_closed() -> None:
    text = (ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8")
    assert "permissions:" in text
    assert "contents: read" in text
    assert "pull_request_target" not in text
    assert 'test "$(uname -m)" = arm64' in text
    assert "make check" in text


# LOCAL-BOOT-01-R2: tests/README hygiene — the R1 shell-status epilogue
# (__zcode_status / host /var/folders path / bare exit) must never come back.
def test_tests_readme_has_no_shell_pollution_and_ends_with_newline() -> None:
    text = (ROOT / "tests/README.md").read_text(encoding="utf-8")
    assert "__zcode_status" not in text
    assert "/var/folders/" not in text
    assert "\nexit " not in text
    assert text.endswith("\n")


# LOCAL-BOOT-01-R2: actual-run integrity validator coverage. Synthetic runs
# are built in pytest tmp_path so the repository stays clean.
def _make_run(tmp_path, *, artifact_rel="artifacts/copy.txt", artifact_bytes=b"payload",
              artifact_sha=None, artifact_size=None, stdout=True, stderr=True,
              chain_shas=(), boot02_candidate=None) -> tuple:
    from pathlib import PurePosixPath

    from tools.governance.validate_schemas import BOOT02_CHAIN_REQUIRED_SHAS

    run_root = tmp_path / "run"
    run_root.mkdir()
    pure = PurePosixPath(artifact_rel)
    if not pure.is_absolute() and ".." not in pure.parts:
        target = run_root / artifact_rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(artifact_bytes)
    envelope: dict = {
        "candidate_sha": boot02_candidate or "f" * 40,
        "artifacts": [{
            "path": artifact_rel,
            "sha256": artifact_sha if artifact_sha is not None else __import__("hashlib").sha256(artifact_bytes).hexdigest(),
            "size_bytes": artifact_size if artifact_size is not None else len(artifact_bytes),
        }],
        "commands": [],
        "checks": [],
    }
    if stdout or stderr:
        (run_root / "commands").mkdir(exist_ok=True)
        if stdout:
            (run_root / "commands" / "c.stdout").write_bytes(b"out")
        if stderr:
            (run_root / "commands" / "c.stderr").write_bytes(b"err")
        command: dict = {"command": "true"}
        if stdout:
            command["stdout_path"] = "commands/c.stdout"
        if stderr:
            command["stderr_path"] = "commands/c.stderr"
        envelope["commands"].append(command)
    if chain_shas or boot02_candidate:
        chain = run_root / "checks"
        chain.mkdir(exist_ok=True)
        shas = list(chain_shas) + [envelope["candidate_sha"]]
        (chain / "BOOT-02-od-chain.txt").write_text("\n".join(shas) + "\n")
        envelope["checks"].append({
            "id": "BOOT-02", "class": "REQUIRED", "status": "PASS",
            "evidence": ["checks/BOOT-02-od-chain.txt"],
        })
    return run_root, envelope


def test_integrity_valid_run_is_clean(tmp_path) -> None:
    from tools.governance.validate_schemas import run_integrity_errors

    run_root, envelope = _make_run(tmp_path, chain_shas=(
        "1351503941b0f087650073229a30a5cb36a296db",
        "5022666a5ae94827d7621ef0b5d1c3485d7b409e",
        "c70f10dbbf85d985d4e5f03a5a66340dcc0de7f8",
        "0df9e6459ec063f994ecbb593a6aea1a190ec547",
    ), boot02_candidate="e5" * 20)
    assert run_integrity_errors(run_root, envelope) == []


def test_integrity_artifact_missing(tmp_path) -> None:
    from tools.governance.validate_schemas import run_integrity_errors

    run_root, envelope = _make_run(tmp_path)
    (run_root / "artifacts" / "copy.txt").unlink()
    assert "ARTIFACT_NOT_FOUND" in run_integrity_errors(run_root, envelope)


def test_integrity_artifact_sha_mismatch(tmp_path) -> None:
    from tools.governance.validate_schemas import run_integrity_errors

    run_root, envelope = _make_run(tmp_path, artifact_sha="0" * 64)
    assert "ARTIFACT_HASH_MISMATCH" in run_integrity_errors(run_root, envelope)


def test_integrity_artifact_size_mismatch(tmp_path) -> None:
    from tools.governance.validate_schemas import run_integrity_errors

    run_root, envelope = _make_run(tmp_path, artifact_size=999)
    assert "ARTIFACT_SIZE_MISMATCH" in run_integrity_errors(run_root, envelope)


def test_integrity_artifact_absolute_path(tmp_path) -> None:
    from tools.governance.validate_schemas import run_integrity_errors

    run_root, envelope = _make_run(tmp_path, artifact_rel="/etc/hosts")
    assert "ARTIFACT_NOT_RUN_RELATIVE" in run_integrity_errors(run_root, envelope)


def test_integrity_artifact_dotdot_escape(tmp_path) -> None:
    from tools.governance.validate_schemas import run_integrity_errors

    run_root, envelope = _make_run(tmp_path, artifact_rel="../outside.txt")
    (tmp_path / "outside.txt").write_bytes(b"payload")
    assert "PATH_ESCAPE" in run_integrity_errors(run_root, envelope)


def test_integrity_command_stdout_missing(tmp_path) -> None:
    from tools.governance.validate_schemas import run_integrity_errors

    run_root, envelope = _make_run(tmp_path)
    (run_root / "commands" / "c.stdout").unlink()
    assert "COMMAND_STDOUT_NOT_FOUND" in run_integrity_errors(run_root, envelope)


def test_integrity_command_stderr_missing(tmp_path) -> None:
    from tools.governance.validate_schemas import run_integrity_errors

    run_root, envelope = _make_run(tmp_path)
    (run_root / "commands" / "c.stderr").unlink()
    assert "COMMAND_STDERR_NOT_FOUND" in run_integrity_errors(run_root, envelope)


def test_integrity_boot02_sha_mismatch_on_typo(tmp_path) -> None:
    from tools.governance.validate_schemas import run_integrity_errors

    # the exact R1 defect: c70f10d missing its "5a" segment
    run_root, envelope = _make_run(tmp_path, chain_shas=(
        "1351503941b0f087650073229a30a5cb36a296db",
        "5022666a5ae94827d7621ef0b5d1c3485d7b409e",
        "c70f10dbbf85d985d4e5f03a66340dcc0de7f8",
        "0df9e6459ec063f994ecbb593a6aea1a190ec547",
    ))
    assert "BOOT02_SHA_MISMATCH" in run_integrity_errors(run_root, envelope)


def test_registry_exact_path_and_sha_yields_expected_review_fail() -> None:
    from tools.governance.validate_schemas import classify_actual_run

    entry = {
        "envelope_sha256": "a" * 64,
        "expected_error_codes": ["ARTIFACT_NOT_FOUND", "COMMAND_STDERR_NOT_FOUND"],
    }
    codes = ["ARTIFACT_NOT_FOUND", "ARTIFACT_NOT_RUN_RELATIVE", "COMMAND_STDERR_NOT_FOUND"]
    assert classify_actual_run(entry, "a" * 64, codes, []) == "EXPECTED_REVIEW_FAIL"


def test_registry_sha_mismatch_fails() -> None:
    from tools.governance.validate_schemas import classify_actual_run

    entry = {"envelope_sha256": "a" * 64, "expected_error_codes": ["ARTIFACT_NOT_FOUND"]}
    assert classify_actual_run(entry, "b" * 64, ["ARTIFACT_NOT_FOUND"], []) == "FAIL"


def test_registry_uncovered_codes_fail() -> None:
    from tools.governance.validate_schemas import classify_actual_run

    entry = {"envelope_sha256": "a" * 64, "expected_error_codes": ["BOOT02_SHA_MISMATCH"]}
    assert classify_actual_run(entry, "a" * 64, ["ARTIFACT_NOT_FOUND"], []) == "FAIL"


def test_unregistered_bad_run_fails_and_registry_does_not_skip_others(tmp_path) -> None:
    from tools.governance.validate_schemas import classify_actual_run, run_integrity_errors

    run_root, envelope = _make_run(tmp_path, artifact_sha="0" * 64)
    codes = run_integrity_errors(run_root, envelope)
    assert codes
    # an unrelated registered entry elsewhere must not excuse this run
    assert classify_actual_run(None, "a" * 64, codes, []) == "FAIL"


def test_real_r1_run_reports_expected_review_fail_when_present() -> None:
    from tools.governance.validate_schemas import (
        classify_actual_run, load_failed_evidence_registry, run_integrity_errors,
        sha256_bytes,
    )

    registry = load_failed_evidence_registry()
    entry = registry.get(
        "docs/evidence/runs/LOCAL-BOOT-01-R1/2026-11-21T163011Z/evidence-envelope.json"
    )
    assert entry is not None
    run = ROOT / entry["envelope_path"]
    if not run.is_file():
        # gitignored evidence may be absent in a clean checkout — the tool
        # reports NOT_PRESENT for exactly this case.
        import pytest
        pytest.skip("registered R1 evidence not present in this checkout")
    obj = json.loads(run.read_text(encoding="utf-8"))
    codes = run_integrity_errors(run.parent, obj)
    verdict = classify_actual_run(entry, sha256_bytes(run.read_bytes()), codes, [])
    assert verdict == "EXPECTED_REVIEW_FAIL"
