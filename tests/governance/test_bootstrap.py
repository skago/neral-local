from __future__ import annotations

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
