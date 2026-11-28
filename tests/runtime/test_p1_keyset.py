"""LOCAL-P1-KEYSET-01/KEYSTORE-01: in-product provider key setup.

LOCAL-P1-KEYSET-01 built the product surfaces (Settings provider form,
guarded POST /api/local/provider, no-prompt presence checks). Under
LOCAL-P1-KEYSTORE-01 (Owner decision 2026-11-28) the key moved from
the macOS Keychain to a protected local key file (provider.key, 0600);
these tests prove the file-backed storage semantics and the retained
product surfaces:

  - providers.config file keystore: 0600 writes, presence without
    reading bytes, KeyMissingError on a vanished file, best-effort
    cleanup of the legacy Keychain item on save;
  - POST /api/local/provider: zero-leak responses, key optional once
    present, typed store failures, fixture-path refusal;
  - doctor hints pointing at the in-product Settings form.

The Keychain round-trip tests exercise the RETAINED keychain module
(the init-time probe seam) with throwaway sentinel accounts deleted
in finally; no provider is ever called.
"""
from __future__ import annotations

import stat
import sys
import uuid
from pathlib import Path
from types import SimpleNamespace

import pytest
from starlette.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from apps.core.neral_core import keychain
from apps.core.neral_core.decision_pipeline import DecisionPipeline
from apps.core.neral_core.keychain import (
    KeychainError, delete_key, get_key, has_key, set_key,
)
from apps.core.neral_core.web_surface import create_app
from providers.config import (
    KeyMissingError, configure_provider, get_stored_key, has_stored_key,
    key_account, key_path, read_provider,
)
from storage.filesystem.neral_vault.vault import Vault

SENTINEL = "neral-keyset-sentinel-7b1c9d"


def _cleanup(account: str) -> None:
    try:
        delete_key(account)
    except KeychainError:
        pass


# -- retained keychain module (init probe seam; LOCAL-P0-B heritage) -----


def test_has_key_reports_presence_without_decryption():
    account = f"keyset-selftest-{uuid.uuid4().hex[:12]}"
    try:
        assert has_key(account) is False
        set_key(account, SENTINEL.encode())
        assert has_key(account) is True
        assert get_key(account) == SENTINEL.encode()
    finally:
        _cleanup(account)
    assert has_key(account) is False


def test_set_key_recreates_item_when_update_cannot_touch_it(monkeypatch):
    # The rebuild case: a duplicate item exists but this binary cannot
    # update it (errSecAuthDenied). set_key must recover by deleting the
    # stale item and re-creating it under the current binary's identity.
    account = f"keyset-selftest-{uuid.uuid4().hex[:12]}"
    try:
        set_key(account, b"first-secret-never-a-real-key")

        def denied_update(_search, _update):
            return -25293  # errSecAuthDenied

        monkeypatch.setattr(keychain._SEC, "SecItemUpdate", denied_update)
        set_key(account, SENTINEL.encode())
        monkeypatch.undo()
        assert get_key(account) == SENTINEL.encode()
        assert has_key(account) is True
    finally:
        monkeypatch.undo()
        _cleanup(account)


def test_set_key_write_failure_raises_typed_error(monkeypatch):
    account = f"keyset-selftest-{uuid.uuid4().hex[:12]}"

    def refusing_add(_attributes, _result):
        return -25299

    monkeypatch.setattr(keychain._SEC, "SecItemAdd", refusing_add)
    with pytest.raises(KeychainError) as excinfo:
        set_key(account, SENTINEL.encode())
    assert excinfo.value.code == "keychain.write_failed"
    assert has_key(account) is False


# -- LOCAL-P1-KEYSTORE-01: file-backed key storage ------------------------


def test_keystore_writes_protected_file_and_reads_roundtrip(tmp_path):
    runtime = tmp_path / "rt"
    key_file = key_path(runtime)
    assert has_stored_key(runtime) is False
    configure_provider(runtime, "keyset-vault",
                       provider_type="openai-compat",
                       base_url="https://api.example.test",
                       model="test-model", api_key=SENTINEL.encode())
    assert key_file.is_file()
    assert stat.S_IMODE(key_file.stat().st_mode) == 0o600
    assert get_stored_key(runtime) == SENTINEL.encode()
    assert has_stored_key(runtime) is True
    # presence never reads the bytes
    assert has_stored_key(runtime) is True
    stored = read_provider(runtime, "keyset-vault")
    assert stored["key_present"] is True and stored["ready"] is True
    assert "key_error" not in stored
    # provider.json never carries the key
    assert SENTINEL.encode() not in (runtime / "provider.json").read_bytes()
    # removing the file degrades presence (read path never raises)
    key_file.unlink()
    stored = read_provider(runtime, "keyset-vault")
    assert stored["key_present"] is False and stored["ready"] is False


def test_configure_provider_without_key_keeps_stored_key(tmp_path):
    runtime = tmp_path / "rt"
    configure_provider(runtime, "keyset-vault",
                       provider_type="openai-compat",
                       base_url="https://api.example.test",
                       model="test-model", api_key=SENTINEL.encode())
    # endpoint/model-only update: api_key=None leaves the key file alone
    configure_provider(runtime, "keyset-vault",
                       provider_type="openai-compat",
                       base_url="https://other.example.test",
                       model="other-model", api_key=None)
    assert get_stored_key(runtime) == SENTINEL.encode()


def test_configure_provider_cleans_legacy_keychain_entry(tmp_path):
    runtime = tmp_path / "rt"
    account = key_account("keyset-vault")
    try:
        set_key(account, b"legacy-keychain-secret-NOT-REAL")
        assert has_key(account) is True
        configure_provider(runtime, "keyset-vault",
                           provider_type="openai-compat",
                           base_url="https://api.example.test",
                           model="test-model", api_key=SENTINEL.encode())
        assert has_key(account) is False
        assert get_stored_key(runtime) == SENTINEL.encode()
    finally:
        _cleanup(account)


def test_missing_key_file_raises_typed_error(tmp_path):
    runtime = tmp_path / "rt"
    runtime.mkdir()
    with pytest.raises(KeyMissingError):
        get_stored_key(runtime)


# -- product surfaces (LOCAL-P1-KEYSET-01, now on the file store) --------


def _boot(tmp_path, monkeypatch, *, create_vault: bool = True):
    monkeypatch.delenv("NERAL_A_FIXTURE_PATH", raising=False)
    if create_vault:
        Vault.create(tmp_path)
    core = SimpleNamespace(
        descriptor=SimpleNamespace(instance_id="keyset"), port=51477,
        vault_root=tmp_path / "Neral", runtime_root=tmp_path / "rt")
    asgi = create_app(core)
    app = asgi
    while not hasattr(app, "state"):
        app = app.app
    client = TestClient(asgi, base_url="http://keyset.localhost:51477")
    nonce = app.state.nonces.issue("keyset", 51477)
    r = client.post("/api/local/bootstrap", json={"nonce": nonce},
                    headers={"Origin": "http://keyset.localhost:51477",
                             "Sec-Fetch-Site": "same-origin"})
    assert r.status_code == 200
    csrf = r.json()["csrf"]
    headers = {"Origin": "http://keyset.localhost:51477",
               "Sec-Fetch-Site": "same-origin",
               "Content-Type": "application/json",
               "X-Neral-CSRF": csrf}
    return client, headers, app.state


def test_provider_endpoint_stores_key_zero_leak(tmp_path, monkeypatch):
    client, headers, state = _boot(tmp_path, monkeypatch)
    assert state.pipeline is not None
    account = key_account(state.pipeline.vault_id)
    try:
        r = client.post("/api/local/provider", headers=headers, json={
            "base_url": "https://api.example.test",
            "model": "test-model", "key": SENTINEL})
        assert r.status_code == 200
        body = r.json()
        assert body["ok"] is True
        assert body["provider"]["key_present"] is True
        assert body["provider"]["ready"] is True
        assert body["provider"]["base_url"] == "https://api.example.test"
        assert body["provider"]["model"] == "test-model"
        # zero-leak: the key crosses back in NO response and never enters
        # the Vault or provider.json — it lives ONLY in the 0600 key file
        assert SENTINEL not in r.text
        for path in (tmp_path / "Neral").rglob("*"):
            if path.is_file():
                assert SENTINEL.encode() not in path.read_bytes()
        assert SENTINEL.encode() not in (tmp_path / "rt" / "provider.json") \
            .read_bytes()
        assert get_stored_key(tmp_path / "rt") == SENTINEL.encode()
        key_file = key_path(tmp_path / "rt")
        assert stat.S_IMODE(key_file.stat().st_mode) == 0o600
        # the legacy Keychain entry was cleaned up on save
        assert has_key(account) is False
    finally:
        _cleanup(account)


def test_provider_endpoint_validation(tmp_path, monkeypatch):
    client, headers, _ = _boot(tmp_path, monkeypatch)
    # missing base_url/model
    r = client.post("/api/local/provider", headers=headers,
                    json={"key": SENTINEL})
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "config.fields_required"
    # key required until one is stored
    r = client.post("/api/local/provider", headers=headers, json={
        "base_url": "https://api.example.test", "model": "test-model"})
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "config.key_required"
    # unsupported provider type
    r = client.post("/api/local/provider", headers=headers, json={
        "base_url": "https://api.example.test", "model": "m",
        "provider_type": "bogus", "key": SENTINEL})
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "config.provider_type_unsupported"
    # the mutation guard applies: no CSRF token -> 403
    r = client.post("/api/local/provider", json={"key": SENTINEL},
                    headers={"Origin": "http://keyset.localhost:51477",
                             "Sec-Fetch-Site": "same-origin"})
    assert r.status_code == 403
    assert r.json()["error"]["code"] == "csrf.invalid"


def test_provider_endpoint_key_optional_once_present(tmp_path, monkeypatch):
    client, headers, state = _boot(tmp_path, monkeypatch)
    try:
        r = client.post("/api/local/provider", headers=headers, json={
            "base_url": "https://api.example.test",
            "model": "test-model", "key": SENTINEL})
        assert r.status_code == 200
        # endpoint/model-only update: no key sent, stored key untouched
        r = client.post("/api/local/provider", headers=headers, json={
            "base_url": "https://other.example.test", "model": "other-model"})
        assert r.status_code == 200
        body = r.json()
        assert body["provider"]["base_url"] == "https://other.example.test"
        assert body["provider"]["key_present"] is True
        assert body["provider"]["ready"] is True
        assert get_stored_key(tmp_path / "rt") == SENTINEL.encode()
    finally:
        _cleanup(key_account(state.pipeline.vault_id))


def test_provider_endpoint_maps_store_failure(tmp_path, monkeypatch):
    client, headers, _ = _boot(tmp_path, monkeypatch)

    def failing_set_stored_key(*_args, **_kwargs):
        raise OSError("disk refused the write")

    monkeypatch.setattr("providers.config.set_stored_key",
                        failing_set_stored_key)
    r = client.post("/api/local/provider", headers=headers, json={
        "base_url": "https://api.example.test",
        "model": "test-model", "key": SENTINEL})
    assert r.status_code == 500
    body = r.json()
    assert body["error"]["code"] == "config.store_failed"
    assert SENTINEL not in r.text


def test_provider_endpoint_refused_on_fixture_path(tmp_path, monkeypatch):
    # POC/fixture runs (no real Vault) must never touch real key storage
    client, headers, state = _boot(tmp_path, monkeypatch,
                                   create_vault=False)
    assert state.pipeline is None
    r = client.post("/api/local/provider", headers=headers, json={
        "base_url": "https://api.example.test",
        "model": "test-model", "key": SENTINEL})
    assert r.status_code == 503
    assert r.json()["error"]["code"] == "provider.surface_unavailable"


def test_doctor_hint_points_at_settings_when_key_missing(tmp_path,
                                                         monkeypatch):
    Vault.create(tmp_path)
    pipeline = DecisionPipeline(tmp_path / "Neral", tmp_path / "rt")

    def missing(_runtime_root, _vault_id):
        return {"provider_type": "openai-compat",
                "base_url": "https://api.example.test",
                "model": "test-model", "key_present": False,
                "ready": False}

    monkeypatch.setattr(
        "apps.core.neral_core.decision_pipeline.read_provider", missing)
    report = pipeline.doctor()
    assert report["provider"]["configured"] is True
    assert report["provider"]["key_present"] is False
    assert "app Settings" in report["hint"]
    assert "key_error" not in report["provider"]
    # zero-leak: the provider key sentinel never appears in doctor output
    assert SENTINEL not in str(report)
