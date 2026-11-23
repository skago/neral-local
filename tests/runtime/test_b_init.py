"""LOCAL-P0-B B-09/B-13/B-14: production `neral init`, Keychain probe,
permissions. Fail-closed ordering: core-running refusal, idempotency,
Keychain probe, Vault creation.
"""
from __future__ import annotations

import json
import stat

import pytest

from packages.contracts import runtime_contracts as rc

from apps.cli.neral_cli import commands
from apps.cli.neral_cli.main import main as cli_main


class Args:
    def __init__(self, dir=None, runtime_root=None):
        self.dir = dir
        self.runtime_root = runtime_root


def _run(tmp_path, monkeypatch, **kw):
    printed = []

    def capture(value, *a, **k):
        printed.append(value)

    monkeypatch.setattr("builtins.print", capture)
    code = commands.dispatch("init", Args(dir=str(tmp_path / "docs"),
                                          runtime_root=str(tmp_path / "rt"),
                                          **kw))
    return code, printed


def test_init_creates_vault_permissions_and_receipt(tmp_path, monkeypatch):
    code, printed = _run(tmp_path, monkeypatch)
    assert code == rc.EXIT_OK
    receipt = json.loads(printed[0])
    assert receipt["ok"] is True
    assert receipt["already_initialized"] is False
    assert receipt["vault_id"]
    assert receipt["vault_root"].startswith("~/") or receipt["vault_root"].startswith("/")

    vault = tmp_path / "docs" / "Neral"
    assert (vault / "vault.json").is_file()
    for child in ("decisions", "indexes", "migrations"):
        assert (vault / child).is_dir()
    # B-14: tree 0700, secrets 0600
    assert stat.S_IMODE(vault.stat().st_mode) == 0o700
    assert stat.S_IMODE((vault / "vault.json").stat().st_mode) == 0o600
    for child in ("decisions", "indexes", "migrations"):
        assert stat.S_IMODE((vault / child).stat().st_mode) == 0o700
    # no Core side effects: runtime root untouched by init
    runtime_root = tmp_path / "rt"
    assert not (runtime_root / "descriptor.json").exists()


def test_init_idempotent_rerun_changes_nothing(tmp_path, monkeypatch):
    first_code, first_out = _run(tmp_path, monkeypatch)
    assert first_code == rc.EXIT_OK
    first_receipt = json.loads(first_out[0])
    vault = tmp_path / "docs" / "Neral"
    identity_before = (vault / "vault.json").read_bytes()

    second_code, second_out = _run(tmp_path, monkeypatch)
    assert second_code == rc.EXIT_OK
    second_receipt = json.loads(second_out[0])
    assert second_receipt["ok"] is True
    assert second_receipt["already_initialized"] is True
    assert second_receipt["vault_id"] == first_receipt["vault_id"]
    assert (vault / "vault.json").read_bytes() == identity_before


def test_init_refused_when_core_running(tmp_path, monkeypatch):
    monkeypatch.setattr(commands, "_core_running", lambda root: True)
    printed = []
    monkeypatch.setattr("builtins.print", lambda v, *a, **k: printed.append(v))
    code = commands.dispatch("init", Args(dir=str(tmp_path / "docs"),
                                          runtime_root=str(tmp_path / "rt")))
    assert code == rc.EXIT_VAULT_CONFLICT
    assert json.loads(printed[0])["error"] == "init.core_running"
    assert not (tmp_path / "docs" / "Neral").exists()


def test_init_aborts_before_vault_when_keychain_unavailable(
        tmp_path, monkeypatch):
    from apps.core.neral_core import keychain as kc

    def failing_probe(vault_id):
        return {"keychain_available": False, "error": "keychain.write_failed",
                "osstatus": -50}

    monkeypatch.setattr(kc, "probe_keychain", failing_probe)
    printed = []
    monkeypatch.setattr("builtins.print", lambda v, *a, **k: printed.append(v))
    code = commands.dispatch("init", Args(dir=str(tmp_path / "docs"),
                                          runtime_root=str(tmp_path / "rt")))
    assert code == rc.EXIT_RUNTIME_ERROR
    receipt = json.loads(printed[0])
    assert receipt["error"] == "init.keychain_unavailable"
    # fail-closed: no Vault was created
    assert not (tmp_path / "docs" / "Neral").exists()


def test_default_vault_is_documents_neral(monkeypatch):
    monkeypatch.delenv("NERAL_VAULT_ROOT", raising=False)
    monkeypatch.setenv("HOME", "/fakehome")
    assert commands._default_vault() == commands.Path("/fakehome/Documents/Neral")
    monkeypatch.setenv("NERAL_VAULT_ROOT", "/custom/vault")
    assert commands._default_vault() == commands.Path("/custom/vault")


def test_start_still_exits3_when_uninitialized(tmp_path, monkeypatch, capsys):
    # regression guard after the OD-5 default change: E-09 behavior intact
    monkeypatch.setenv("NERAL_VAULT_ROOT", str(tmp_path / "empty"))
    monkeypatch.setenv("NERAL_RUNTIME_ROOT", str(tmp_path / "rt"))
    code = cli_main(["start"])
    assert code == rc.EXIT_VAULT_UNINITIALIZED
    payload = json.loads(capsys.readouterr().out)
    assert payload["error"] == "runtime.vault_uninitialized"


def test_keychain_roundtrip_and_delete():
    pytest.importorskip("ctypes")
    from apps.core.neral_core import keychain as kc

    account = "pytest-roundtrip-account"
    try:
        kc.delete_key(account)
    except kc.KeychainError:
        pass
    try:
        kc.set_key(account, b"secret-bytes-1")
        assert kc.get_key(account) == b"secret-bytes-1"
        kc.set_key(account, b"secret-bytes-2")
        assert kc.get_key(account) == b"secret-bytes-2"
    finally:
        deleted = kc.delete_key(account)
    assert deleted is True
    with pytest.raises(kc.KeychainError) as excinfo:
        kc.get_key(account)
    assert excinfo.value.code == "keychain.item_not_found"


def test_version_flag_prints_contract_version(capsys):
    from packages.contracts import runtime_contracts as rc

    assert cli_main(["--version"]) == rc.EXIT_OK
    assert capsys.readouterr().out.strip() == rc.APP_VERSION
