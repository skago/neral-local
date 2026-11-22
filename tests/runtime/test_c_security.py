import time

from apps.core.neral_core.security import (
    BootstrapNonceStore,
    SessionStore,
    cookie_header,
    json_content_type,
    sec_fetch_ok,
    valid_host,
    valid_origin,
)


def test_nonce_single_use_and_binding():
    store = BootstrapNonceStore()
    nonce = store.issue("inst", 5000, now=100.0)
    assert store.consume(nonce, "inst", 5000, now=101.0) is True
    assert store.consume(nonce, "inst", 5000, now=102.0) is False
    other = store.issue("inst", 5000, now=110.0)
    assert store.consume(other, "other", 5000, now=111.0) is False


def test_nonce_expiry():
    store = BootstrapNonceStore(ttl_s=10)
    nonce = store.issue("inst", 5000, now=100.0)
    assert store.consume(nonce, "inst", 5000, now=111.0) is False


def test_nonce_rate_limit():
    store = BootstrapNonceStore(rate_limit=2, rate_window_s=60)
    assert store.rate_limited("inst", now=100.0) is False
    assert store.rate_limited("inst", now=101.0) is False
    assert store.rate_limited("inst", now=102.0) is True


def test_session_csrf_and_rotation():
    store = SessionStore()
    s = store.create(now=100.0)
    assert store.get(s["session_id"], now=101.0) is not None
    assert store.validate_csrf(s["session_id"], s["csrf"], now=101.0) is True
    assert store.validate_csrf(s["session_id"], "wrong") is False
    rotated = store.rotate(s["session_id"])
    assert store.get(s["session_id"], now=102.0) is None
    assert store.validate_csrf(rotated["session_id"], rotated["csrf"], now=102.0) is True


def test_session_expiry():
    store = SessionStore(ttl_s=10)
    s = store.create(now=100.0)
    assert store.get(s["session_id"], now=111.0) is None


def test_cookie_attributes():
    c = cookie_header("abc", secure=False)
    assert "neral_session=abc" in c and "HttpOnly" in c and "SameSite=Strict" in c
    assert "Secure" not in c
    c2 = cookie_header("abc", secure=True, host_prefix=True)
    assert "__Host-neral_session=abc" in c2 and "Secure" in c2


def test_host_origin_and_headers():
    assert valid_host("i1.localhost:5000", "i1", 5000) is True
    assert valid_host("127.0.0.1:5000", "i1", 5000) is False
    assert valid_origin("http://i1.localhost:5000", "i1", 5000) is True
    assert valid_origin("null", "i1", 5000) is False
    assert sec_fetch_ok("same-origin") is True
    assert sec_fetch_ok("cross-site") is False
    assert json_content_type("application/json; charset=utf-8") is True
    assert json_content_type("text/plain") is False
