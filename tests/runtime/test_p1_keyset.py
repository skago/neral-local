"""LOCAL-P1-KEYSET-01: in-product provider key setup.

Covers the three seams that end the recurring macOS Keychain
authorization prompt after ad-hoc-signed rebuilds:

  - has_key: attribute-only presence check (no decryption -> no ACL
    authorization -> no password dialog on Settings/doctor loads);
  - set_key: delete+add recovery when SecItemUpdate cannot touch an
    item whose access trust belongs to an earlier binary, so saving
    the key from the product always restores silent access;
  - POST /api/local/provider: the product-side configuration endpoint
    (zero-leak responses, key optional once present, typed keychain
    failures, fixture-path refusal).

Keychain round-trips use real entries under throwaway sentinel
accounts deleted in finally; no provider is ever called.
"""
from __future__ import annotations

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
from providers.config import configure_provider, key_account, read_provider
from storage.filesystem.neral_vault.vault import Vault

SENTINEL = "neral-keyset-sentinel-7b1c9d"


def _cleanup(account: str) -> None:
    try:
        delete_key(account)
    except KeychainError:
        pass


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


def test_read_provider_degrades_on_keychain_error(tmp_path, monkeypatch):
    runtime = tmp_path / "rt"
    vault_id = "keyset-vault"
    try:
        configure_provider(runtime, vault_id, provider_type="openai-compat",
                           base_url="https://api.example.test",
                           model="test-model", api_key=SENTINEL.encode())

        def unreadable(_account):
            raise KeychainError("keychain.read_failed", -25308)

        monkeypatch.setattr("providers.config.has_key", unreadable)
        stored = read_provider(runtime, vault_id)
        assert stored is not None
        assert stored["key_present"] is False
        assert stored["key_error"] == "keychain.read_failed"
        assert stored["ready"] is False
    finally:
        _cleanup(key_account(vault_id))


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
        # zero-leak: the key never crosses back in any response, log, or
        # runtime-tree byte (it exists only in the macOS Keychain)
        assert SENTINEL not in r.text
        for path in (tmp_path / "rt").rglob("*"):
            if path.is_file():
                assert SENTINEL.encode() not in path.read_bytes()
        assert get_key(account) == SENTINEL.encode()
        assert has_key(account) is True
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
    account = key_account(state.pipeline.vault_id)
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
        assert get_key(account) == SENTINEL.encode()
    finally:
        _cleanup(account)


def test_provider_endpoint_maps_keychain_failure(tmp_path, monkeypatch):
    client, headers, state = _boot(tmp_path, monkeypatch)

    def failing_set_key(*_args, **_kwargs):
        raise KeychainError("keychain.write_failed", -25299)

    monkeypatch.setattr("providers.config.set_key", failing_set_key)
    r = client.post("/api/local/provider", headers=headers, json={
        "base_url": "https://api.example.test",
        "model": "test-model", "key": SENTINEL})
    assert r.status_code == 503
    body = r.json()
    assert body["error"]["code"] == "keychain.write_failed"
    assert SENTINEL not in r.text


def test_provider_endpoint_refused_on_fixture_path(tmp_path, monkeypatch):
    # POC/fixture runs (no real Vault) must never touch the real Keychain
    client, headers, state = _boot(tmp_path, monkeypatch,
                                   create_vault=False)
    assert state.pipeline is None
    r = client.post("/api/local/provider", headers=headers, json={
        "base_url": "https://api.example.test",
        "model": "test-model", "key": SENTINEL})
    assert r.status_code == 503
    assert r.json()["error"]["code"] == "provider.surface_unavailable"


def test_doctor_surfaces_key_error_and_settings_hint(tmp_path, monkeypatch):
    Vault.create(tmp_path)
    pipeline = DecisionPipeline(tmp_path / "Neral", tmp_path / "rt")

    def degraded(_runtime_root, _vault_id):
        return {"provider_type": "openai-compat",
                "base_url": "https://api.example.test",
                "model": "test-model", "key_present": False,
                "key_error": "keychain.read_failed", "ready": False}

    monkeypatch.setattr(
        "apps.core.neral_core.decision_pipeline.read_provider", degraded)
    report = pipeline.doctor()
    assert report["provider"]["configured"] is True
    assert report["provider"]["key_present"] is False
    assert report["provider"]["key_error"] == "keychain.read_failed"
    assert "app Settings" in report["hint"]
    assert "keychain.read_failed" in report["hint"]
    # zero-leak: the provider key sentinel never appears in doctor output
    assert SENTINEL not in str(report)
