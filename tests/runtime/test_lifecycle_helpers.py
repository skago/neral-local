"""Shared helpers for E lifecycle tests (tests-only, never production)."""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

_spec = importlib.util.spec_from_file_location(
    "e_fixtures", REPO / "poc/phase0/E-runtime/fixtures.py")
fixtures = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(fixtures)


def fresh_case(case_dir: Path, second_vault: bool = False):
    """Create a synthetic Vault + runtime root under a task-owned dir."""
    vault_root = case_dir / "Neral"
    fixtures.make_synthetic_vault(case_dir)
    runtime_root = case_dir / "runtime"
    runtime_root.mkdir(parents=True, exist_ok=True)
    if second_vault:
        other = case_dir / "Neral-2"
        fixtures.make_synthetic_vault(case_dir / "second")
        return case_dir / "second" / "Neral", runtime_root
    return vault_root, runtime_root
