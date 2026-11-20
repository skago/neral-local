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


def test_ci_is_read_only_and_arm64_fail_closed() -> None:
    text = (ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8")
    assert "permissions:" in text
    assert "contents: read" in text
    assert "pull_request_target" not in text
    assert 'test "$(uname -m)" = arm64' in text
    assert "make check" in text
