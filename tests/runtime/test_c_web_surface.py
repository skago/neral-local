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
