"""LOCAL-P0-C security primitives: nonce bootstrap, sessions, CSRF, host/origin."""
from __future__ import annotations

import hashlib
import hmac
import secrets
import time
from collections import deque


def _token(nbytes: int = 32) -> str:
    return secrets.token_urlsafe(nbytes)


def _digest(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


class BootstrapNonceStore:
    """Single-use, TTL-bound nonce store; only hashes are retained."""

    def __init__(self, ttl_s: int = 120, rate_limit: int = 5, rate_window_s: int = 60) -> None:
        self.ttl_s = ttl_s
        self.rate_limit = rate_limit
        self.rate_window_s = rate_window_s
        self._nonces: dict[str, dict] = {}
        self._attempts: dict[str, deque[float]] = {}

    def issue(self, instance_id: str, port: int, now: float | None = None) -> str:
        now = time.time() if now is None else now
        nonce = _token(32)
        self._nonces[_digest(nonce)] = {
            "instance_id": instance_id,
            "port": port,
            "created_at": now,
            "used": False,
        }
        return nonce

    def rate_limited(self, instance_id: str, now: float | None = None) -> bool:
        now = time.time() if now is None else now
        q = self._attempts.setdefault(instance_id, deque())
        while q and now - q[0] > self.rate_window_s:
            q.popleft()
        q.append(now)
        return len(q) > self.rate_limit

    def consume(self, nonce: str, instance_id: str, port: int, now: float | None = None) -> bool:
        now = time.time() if now is None else now
        key = _digest(nonce)
        record = self._nonces.get(key)
        if record is None:
            return False
        if record["used"] or now - record["created_at"] > self.ttl_s:
            record["used"] = True
            return False
        if record["instance_id"] != instance_id or record["port"] != port:
            record["used"] = True
            return False
        record["used"] = True
        return True


class SessionStore:
    """In-memory sessions and session-bound CSRF tokens."""

    def __init__(self, ttl_s: int = 12 * 3600) -> None:
        self.ttl_s = ttl_s
        self._sessions: dict[str, dict] = {}

    def create(self, now: float | None = None) -> dict:
        now = time.time() if now is None else now
        sid, csrf = _token(32), _token(32)
        self._sessions[sid] = {"csrf": csrf, "created_at": now, "last_seen": now}
        return {"session_id": sid, "csrf": csrf}

    def get(self, sid: str, now: float | None = None) -> dict | None:
        now = time.time() if now is None else now
        rec = self._sessions.get(sid)
        if rec is None:
            return None
        if now - rec["created_at"] > self.ttl_s:
            del self._sessions[sid]
            return None
        rec["last_seen"] = now
        return rec

    def validate_csrf(self, sid: str, token: str, now: float | None = None) -> bool:
        rec = self.get(sid, now=now)
        if rec is None:
            return False
        return hmac.compare_digest(rec["csrf"], token)

    def rotate(self, sid: str) -> dict | None:
        if sid in self._sessions:
            del self._sessions[sid]
        return self.create()

    def invalidate(self, sid: str) -> None:
        self._sessions.pop(sid, None)


def cookie_header(session_id: str, secure: bool = False, host_prefix: bool = False) -> str:
    name = "__Host-neral_session" if (secure and host_prefix) else "neral_session"
    parts = [f"{name}={session_id}", "Path=/", "HttpOnly", "SameSite=Strict"]
    if secure:
        parts.append("Secure")
    return "; ".join(parts)


def valid_host(host: str | None, instance_id: str, port: int, use_localhost: bool = True) -> bool:
    if not host:
        return False
    expected = f"{instance_id}.localhost:{port}" if use_localhost else f"127.0.0.1:{port}"
    return hmac.compare_digest(host, expected)


def valid_origin(origin: str | None, instance_id: str, port: int, use_localhost: bool = True) -> bool:
    if origin is None:
        return False
    expected = f"http://{instance_id}.localhost:{port}" if use_localhost else f"http://127.0.0.1:{port}"
    return hmac.compare_digest(origin, expected)


def sec_fetch_ok(value: str | None) -> bool:
    return value is None or value in {"same-origin", "none"}


def json_content_type(value: str | None) -> bool:
    if not value:
        return False
    return value.split(";", 1)[0].strip().lower() == "application/json"


def valid_host_any(host: str | None, instance_id: str, port: int) -> bool:
    return valid_host(host, instance_id, port, True) or valid_host(host, instance_id, port, False)


def valid_origin_any(origin: str | None, instance_id: str, port: int) -> bool:
    return valid_origin(origin, instance_id, port, True) or valid_origin(origin, instance_id, port, False)
