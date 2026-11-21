"""In-memory, per-Core-instance opaque sessions (E lifecycle only §5.9)."""
from __future__ import annotations

import secrets
import threading


class SessionStore:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._sessions: dict[str, dict] = {}
        self._generation = 0
        self.lifecycle_token = secrets.token_urlsafe(32)

    def create(self, bootstrap_value: str) -> str:
        token = secrets.token_urlsafe(32)
        with self._lock:
            self._sessions[token] = {
                "created": True, "generation": self._generation,
                "bootstrap": bootstrap_value,
            }
        return token

    def valid(self, token: str | None) -> bool:
        if not token:
            return False
        with self._lock:
            session = self._sessions.get(token)
            return bool(session and session["generation"] == self._generation)

    def reset(self) -> int:
        with self._lock:
            count = len(self._sessions)
            self._sessions.clear()
            self._generation += 1
            self.lifecycle_token = secrets.token_urlsafe(32)
        return count

    @property
    def count(self) -> int:
        with self._lock:
            return len(self._sessions)
