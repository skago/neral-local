from types import SimpleNamespace

from starlette.testclient import TestClient

from apps.core.neral_core.web_surface import create_app


def make_client():
    core = SimpleNamespace(descriptor=SimpleNamespace(instance_id="c-test"), port=51234)
    app = create_app(core)
    base = "http://c-test.localhost:51234"
    return core, TestClient(app, base_url=base)


def test_bootstrap_session_and_replay():
    core, client = make_client()
    nonce = core._c_nonces.issue("c-test", 51234)
    r = client.post("/api/local/bootstrap", json={"nonce": nonce},
                    headers={"origin": "http://c-test.localhost:51234"})
    assert r.status_code == 200
    assert "neral_session=" in r.headers.get("set-cookie", "")
    csrf = r.json()["csrf"]
    assert csrf
    # replay must fail and not create a second session
    r2 = client.post("/api/local/bootstrap", json={"nonce": nonce},
                     headers={"origin": "http://c-test.localhost:51234"})
    assert r2.status_code == 401
    # session cookie from the first response is still valid
    r3 = client.get("/api/local/session")
    assert r3.status_code == 200 and r3.json()["csrf"] == csrf


def test_session_without_cookie_401():
    _, client = make_client()
    assert client.get("/api/local/session").status_code == 401


def test_host_origin_and_content_type_guards():
    core, client = make_client()
    nonce = core._c_nonces.issue("c-test", 51234)
    assert client.post("/api/local/bootstrap", json={"nonce": nonce},
                       headers={"host": "evil.test:51234"}).status_code == 421
    nonce = core._c_nonces.issue("c-test", 51234)
    assert client.post("/api/local/bootstrap", json={"nonce": nonce},
                       headers={"origin": "http://evil.test"}).status_code == 403
    nonce = core._c_nonces.issue("c-test", 51234)
    assert client.post("/api/local/bootstrap", content="x",
                       headers={"content-type": "text/plain"}).status_code == 415


def _bootstrap_session(client, core):
    nonce = core._c_nonces.issue("c-test", 51234)
    r = client.post("/api/local/bootstrap", json={"nonce": nonce},
                    headers={"origin": "http://c-test.localhost:51234"})
    assert r.status_code == 200
    return r.json()["csrf"]


def test_mutation_requires_origin_csrf_and_json():
    core, client = make_client()
    csrf = _bootstrap_session(client, core)
    base_headers = {"origin": "http://c-test.localhost:51234"}
    # no CSRF
    assert client.post("/api/nope", json={}, headers=base_headers).status_code == 403
    # no Origin
    assert client.post("/api/nope", json={}, headers={"x-neral-csrf": csrf}).status_code == 403
    # wrong content type
    assert client.post("/api/nope", content="x",
                       headers={**base_headers, "x-neral-csrf": csrf,
                                "content-type": "text/plain"}).status_code == 415
    # valid guard -> reaches route and returns JSON 404
    r = client.post("/api/nope", json={},
                    headers={**base_headers, "x-neral-csrf": csrf})
    assert r.status_code in {404, 405}


def test_host_guard_and_loopback_fallback():
    core, client = make_client()
    assert client.get("/healthz").status_code == 200
    assert client.get("/healthz", headers={"host": "evil.test:51234"}).status_code == 421
    assert client.get("/healthz", headers={"host": "c-test.localhost:9999"}).status_code == 421
    loop = TestClient(create_app(core), base_url="http://127.0.0.1:51234")
    assert loop.get("/healthz").status_code == 200


def test_websocket_upgrade_rejected_and_headers():
    _, client = make_client()
    r = client.get("/api/local/stream", headers={"upgrade": "websocket", "connection": "upgrade"})
    assert r.status_code == 426
    h = client.get("/healthz").headers
    assert h.get("x-frame-options") == "DENY"
    assert h.get("cross-origin-opener-policy") == "same-origin"
    assert h.get("cross-origin-resource-policy") == "same-origin"


def test_core_restart_invalidates_old_session():
    core1, client1 = make_client()
    r = client1.post("/api/local/bootstrap", json={"nonce": core1._c_nonces.issue("c-test", 51234)},
                     headers={"origin": "http://c-test.localhost:51234"})
    assert r.status_code == 200
    cookie = r.headers["set-cookie"].split(";", 1)[0]
    core2, client2 = make_client()
    fresh = client2.get("/api/local/session", headers={"cookie": cookie})
    assert fresh.status_code == 401
