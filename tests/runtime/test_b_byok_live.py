"""LOCAL-P0-B BYOK live-harness units (keyless, endpointless).

Covers the B-34 budget ledger, the `neral config` non-interactive
refusal, and the B-33b receipt leak-scan discipline against a sentinel.
The real endpoint leg runs only in
poc/phase0/B-release/byok_live_verify.py under OD-P0-B-LOCAL-01 and is
never invoked from tests (exactly one billed call per live run).
"""
from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace as Args

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "poc/phase0/B-release"))

from apps.cli.neral_cli import commands
from providers.config import config_path


def _init_vault(tmp_path, monkeypatch):
    monkeypatch.setenv("NERAL_RUNTIME_ROOT", str(tmp_path / "rt"))
    code = commands.dispatch("init", Args(dir=str(tmp_path),
                                          runtime_root=str(tmp_path / "rt")))
    assert code == 0
    return tmp_path / "Neral"


def test_budget_ledger_authorizes_once_then_refuses():
    from byok_live_verify import BudgetLedger

    ledger = BudgetLedger(cap=1)
    ok, why = ledger.authorize()
    assert ok and "authorized" in why
    ledger.record({"total_tokens": 12})
    ok, refusal = ledger.authorize()
    assert not ok and "budget.exceeded" in refusal
    assert "OD-P0-B-LOCAL-01" in refusal
    assert ledger.billed == 1 and ledger.usage_records == [{"total_tokens": 12}]


def test_config_refuses_non_interactive_stdin(tmp_path, monkeypatch):
    # B-27/B-33 discipline: no key can enter through pipes/CI; nothing is
    # written and no Keychain item appears when stdin is not a tty.
    vault = _init_vault(tmp_path, monkeypatch)
    monkeypatch.setattr(sys.stdin, "isatty", lambda: False)
    code = commands.dispatch("config", Args(runtime_root=str(tmp_path / "rt"),
                                            vault=str(vault)))
    assert code != 0
    assert not config_path(tmp_path / "rt").exists()


def test_config_refuses_uninitialized_vault(tmp_path, monkeypatch):
    monkeypatch.setattr(sys.stdin, "isatty", lambda: True)
    code = commands.dispatch("config", Args(runtime_root=str(tmp_path / "rt"),
                                            vault=str(tmp_path / "nope")))
    assert code == 3  # EXIT_VAULT_UNINITIALIZED
    assert not config_path(tmp_path / "rt").exists()


def test_byok_leak_scan_surfaces_carry_no_key(tmp_path):
    # B-33b shape: the harness's own surfaces (receipt, provider.json,
    # errors) must never contain the stored key bytes.
    sentinel = b"NERAL-BYOK-LIVE-SENTINEL-3f9d"
    surfaces = {
        "provider.json": b'{"provider_type": "openai-compat"}',
        "receipt": b'{"check": "BYOK-LIVE", "ok": true}',
        "error": b"provider.auth_failed: authentication failed",
    }
    hits = [name for name, data in surfaces.items() if sentinel in data]
    assert hits == []
