"""LOCAL-P1-MVP S6: visual onboarding tests (loopback, hermetic).

The onboarding ASGI app is exercised via starlette TestClient bound to
127.0.0.1 semantics (no server, no browser, no network). Zero-leak
(B-27/B-33): the key sentinel must never appear in any response body,
the Vault, provider.json, or this module's output; the key round-trip
is verified through the local key file (provider.key, 0600,
OD-P1-KEYSTORE-01).
"""
from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
from starlette.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from apps.cli.neral_cli import commands
from apps.cli.neral_cli.onboarding import (
    OnboardingState, build_onboarding_app, run_onboarding,
)
from apps.core.neral_core.keychain import delete_key, has_key
from providers.config import config_path, key_account, key_path

FAKE_KEY = "neral-p1-onboard-key-sentinel-9c47de"
ORIGIN = "http://127.0.0.1:51499"


@pytest.fixture()
def onboard(tmp_path):
    state = OnboardingState(tmp_path / "rt", tmp_path / "Neral")
    app = build_onboarding_app(state)
    client = TestClient(app, base_url=ORIGIN)
    # GET / issues the session cookie + embeds the CSRF token
    r = client.get("/")
    assert r.status_code == 200
    assert "neral_session=" in r.headers.get("set-cookie", "")
    assert 'data-csrf="' in r.text and "__CSRF__" not in r.text
    assert "__HOME__" not in r.text
    csrf = r.text.split('data-csrf="')[1].split('"')[0]
    headers = {
        "Origin": ORIGIN,
        "Sec-Fetch-Site": "same-origin",
        "Content-Type": "application/json",
        "X-Neral-CSRF": csrf,
    }
    return state, client, headers


def test_status_reflects_uninitialized(onboard):
    state, client, _ = onboard
    r = client.get("/api/onboard/status")
    body = r.json()
    assert body == {"initialized": False, "provider_ready": False,
                    "vault_root": str(state.vault_root), "ready": False}


def test_init_requires_full_guard(onboard):
    _, client, headers = onboard
    # no CSRF header (all other guards satisfied)
    r = client.post("/api/onboard/init", json={"dir": ""},
                    headers={k: v for k, v in headers.items()
                             if k != "X-Neral-CSRF"})
    assert r.status_code == 403 and r.json()["error"]["code"] == "csrf.invalid"
    # wrong Origin
    r = client.post("/api/onboard/init", json={"dir": ""},
                    headers={**headers, "Origin": "http://evil.test:51499"})
    assert r.status_code == 403 and r.json()["error"]["code"] == "origin.rejected"
    # cross-site Sec-Fetch-Site (an absent header is allowed by the C
    # contract; a cross-site value is not)
    r = client.post("/api/onboard/init", json={"dir": ""},
                    headers={**headers, "Sec-Fetch-Site": "cross-site"})
    assert r.status_code == 403 and r.json()["error"]["code"] == "fetch_site.invalid"
    # wrong content type
    r = client.post("/api/onboard/init",
                    headers={**headers, "Content-Type": "text/plain"})
    assert r.status_code == 415
    # non-loopback Host (DNS-rebinding shape): a separate client whose
    # base host is not 127.0.0.1
    evil = TestClient(client.app, base_url="http://evil.test:51499")
    r = evil.post("/api/onboard/init", json={"dir": ""},
                  headers={k: v for k, v in headers.items()
                           if k != "Origin"})
    assert r.status_code == 421 and r.json()["error"]["code"] == "host.invalid"


def test_init_creates_vault_with_permissions(onboard):
    state, client, headers = onboard
    r = client.post("/api/onboard/init", json={"dir": str(state.vault_root.parent)},
                    headers=headers)
    assert r.status_code == 200 and r.json()["initialized"] is True
    import stat
    root = state.vault_root
    assert stat.S_IMODE(root.stat().st_mode) == 0o700
    assert stat.S_IMODE((root / "vault.json").stat().st_mode) == 0o600
    status = client.get("/api/onboard/status").json()
    assert status["initialized"] is True and status["provider_ready"] is False


def test_config_key_straight_to_local_keystore_never_echoed(onboard):
    state, client, headers = onboard
    client.post("/api/onboard/init", json={"dir": str(state.vault_root.parent)},
                headers=headers)
    r = client.post("/api/onboard/config", json={
        "base_url": "https://api.example.test", "model": "test-model",
        "key": FAKE_KEY}, headers=headers)
    assert r.status_code == 200
    body = r.json()
    assert body == {"ok": True, "key_present": True, "ready": True}
    # never echoed: the key appears nowhere in any response byte
    assert FAKE_KEY.encode() not in r.content
    # straight to the local keystore: the 0600 key file round-trips;
    # provider.json, the Vault, and every OTHER runtime-tree byte carry
    # no key material
    vault_id = state.vault_id()
    key_file = key_path(state.runtime_root)
    assert key_file.is_file()
    assert key_file.read_bytes() == FAKE_KEY.encode()
    assert FAKE_KEY.encode() not in config_path(state.runtime_root).read_bytes()
    for path in state.runtime_root.rglob("*"):
        if path.is_file() and path != key_file:
            assert FAKE_KEY.encode() not in path.read_bytes(), path
    # the legacy Keychain entry (pre-KEYSTORE builds) was cleaned up
    assert has_key(key_account(vault_id)) is False
    # status is now fully ready
    status = client.get("/api/onboard/status").json()
    assert status == {"initialized": True, "provider_ready": True,
                      "vault_root": str(state.vault_root), "ready": True}
    # config before init -> 409
    state2 = OnboardingState(state.runtime_root, state.vault_root.parent / "other")
    app2 = build_onboarding_app(state2)
    client2 = TestClient(app2, base_url=ORIGIN)
    page = client2.get("/")
    csrf2 = page.text.split('data-csrf="')[1].split('"')[0]
    r = client2.post("/api/onboard/config", json={"key": "x", "base_url": "b",
                                                  "model": "m"},
                     headers={"Origin": ORIGIN, "Sec-Fetch-Site": "same-origin",
                              "Content-Type": "application/json",
                              "X-Neral-CSRF": csrf2})
    assert r.status_code == 409


def test_start_handoff_requires_ready(onboard):
    state, client, headers = onboard
    r = client.post("/api/onboard/start", json={}, headers=headers)
    assert r.status_code == 409 and not state.start_requested.is_set()
    client.post("/api/onboard/init", json={"dir": str(state.vault_root.parent)},
                headers=headers)
    client.post("/api/onboard/config", json={
        "base_url": "https://api.example.test", "model": "test-model",
        "key": FAKE_KEY}, headers=headers)
    r = client.post("/api/onboard/start", json={}, headers=headers)
    assert r.status_code == 200 and r.json()["starting"] is True
    assert state.start_requested.is_set()


def test_run_onboarding_ready_is_immediate(tmp_path):
    # ready Vault+provider -> no server, immediate 0 handoff
    code, _ = commands.init_vault_at(tmp_path, tmp_path / "rt")
    assert code == 0
    from providers.config import configure_provider
    vault_root = tmp_path / "Neral"
    vid = _json_load(vault_root / "vault.json")["vault_id"]
    configure_provider(tmp_path / "rt", vid, provider_type="openai-compat",
                       base_url="https://api.example.test", model="m",
                       api_key=FAKE_KEY.encode())
    assert run_onboarding(tmp_path / "rt", vault_root,
                          open_browser=False) == 0
    assert delete_key(key_account(vid)) in (True, False)


def test_cli_setup_wiring(tmp_path, monkeypatch):
    # not ready -> dispatch hands off to the onboarding server entry
    monkeypatch.setenv("NERAL_RUNTIME_ROOT", str(tmp_path / "rt"))
    called = {"onboard": 0, "start": 0}

    def fake_run(runtime_root, vault_root, open_browser=True):
        called["onboard"] += 1
        # the onboarding completion path leaves a real Vault behind
        commands.init_vault_at(vault_root.parent, runtime_root)
        return 0

    monkeypatch.setattr("apps.cli.neral_cli.onboarding.run_onboarding", fake_run)
    monkeypatch.setattr(commands, "_start", lambda a, r, s: called.__setitem__(
        "start", called["start"] + 1) or 0)
    code = commands.dispatch("setup", SimpleNamespace(
        runtime_root=str(tmp_path / "rt"), vault=str(tmp_path / "Neral"),
        dir=None))
    assert code == 0 and called["onboard"] == 1 and called["start"] == 1

    # ready -> straight to start, no onboarding server
    from providers.config import configure_provider
    vid = _json_load(tmp_path / "Neral" / "vault.json")["vault_id"]
    configure_provider(tmp_path / "rt", vid, provider_type="openai-compat",
                       base_url="https://api.example.test", model="m",
                       api_key=FAKE_KEY.encode())
    called["onboard"] = 0
    code = commands.dispatch("setup", SimpleNamespace(
        runtime_root=str(tmp_path / "rt"), vault=str(tmp_path / "Neral"),
        dir=None))
    assert code == 0 and called["onboard"] == 0 and called["start"] == 2
    assert delete_key(key_account(vid)) in (True, False)


def _json_load(path: Path) -> dict:
    import json

    return json.loads(path.read_bytes())


def test_bare_neral_entry_runs_setup(tmp_path, monkeypatch):
    # `neral` with no subcommand routes to setup (OD-P1-LOCAL-02)
    import apps.cli.neral_cli.main as cli_main

    seen = {"cmd": None}
    monkeypatch.setattr(commands, "dispatch",
                        lambda cmd, args: seen.__setitem__("cmd", cmd) or 0)
    assert cli_main.main([]) == 0
    assert seen["cmd"] == "setup"
