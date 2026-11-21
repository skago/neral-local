"""Vault open/create, layout, identity, locks, and mutation barrier.

Vault v1 layout (packet §4.5) under ``<root>/Neral``::

    vault.json  decisions/<id>/events.jsonl|current.json|manifest.json|
    analyses/<sha>.json  attachments/<sha>/<name>  intents/<mutation-id>.json
    recovery/<recovery-id>/…  indexes/  migrations/history.jsonl
    ../Neral Snapshots/<vault-id>-<UTC timestamp>/   (sibling, never inside)
"""
from __future__ import annotations

import fcntl
import json
import os
import time
import uuid
from pathlib import Path

from storage.filesystem.neral_vault import events as events_mod
from storage.filesystem.neral_vault import io_durable
from storage.filesystem.neral_vault.canonical import canonical_bytes
from storage.filesystem.neral_vault.errors import BackupDrainTimeout, CorruptionError, LockError
from storage.filesystem.neral_vault.events import LogView, parse_log

VAULT_SCHEMA_VERSION = 1
APP_VERSION = "0.1.0-poc"
PROTOCOL_VERSION = 1


class Vault:
    def __init__(self, root: Path) -> None:
        self.root = Path(root)
        self.identity: dict | None = None
        self._lock_fd: int | None = None

    # -- lifecycle --------------------------------------------------------

    @classmethod
    def create(cls, parent: Path) -> "Vault":
        root = parent / "Neral"
        (root / "decisions").mkdir(parents=True, exist_ok=True)
        (root / "indexes").mkdir(parents=True, exist_ok=True)
        (root / "migrations").mkdir(parents=True, exist_ok=True)
        vault = cls(root)
        vault.identity = {
            "schema_version": VAULT_SCHEMA_VERSION,
            "vault_id": uuid.uuid4().hex,
            "app_version": APP_VERSION,
            "protocol_version": PROTOCOL_VERSION,
            "created_at": events_mod.utc_now(),
        }
        io_durable.atomic_write(root, "vault.json", canonical_bytes(vault.identity), "vault:identity")
        return vault

    @classmethod
    def open(cls, root: Path) -> "Vault":
        vault = cls(root)
        vault.identity = vault._load_identity()
        return vault

    def _load_identity(self) -> dict | None:
        path = self.root / "vault.json"
        if not path.exists():
            return None
        try:
            data = json.loads(path.read_bytes().decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            return None
        if not isinstance(data, dict) or "vault_id" not in data:
            return None
        return data

    def require_identity(self) -> dict:
        if self.identity is None:
            raise CorruptionError("vault_identity_missing", "vault.json missing or unreadable")
        return self.identity

    # -- layout -----------------------------------------------------------

    def decision_dir(self, decision_id: str) -> Path:
        return self.root / "decisions" / decision_id

    def events_path(self, decision_id: str) -> Path:
        return self.decision_dir(decision_id) / "events.jsonl"

    def ensure_decision(self, decision_id: str) -> Path:
        directory = self.decision_dir(decision_id)
        for sub in ("analyses", "attachments", "intents", "recovery"):
            (directory / sub).mkdir(parents=True, exist_ok=True)
        io_durable.fsync_dir(directory)
        return directory

    # -- reads ------------------------------------------------------------

    def read_log(self, decision_id: str) -> LogView:
        path = self.events_path(decision_id)
        if not path.exists():
            return LogView()
        return parse_log(path.read_bytes())

    # -- writer lock / mutation barrier ------------------------------------

    def acquire_writer(self, blocking: bool = False, timeout_s: float = 10.0) -> None:
        """Hold the single Vault writer lock. Non-blocking by default: a busy
        lock raises LockError and nothing is written (D-F19)."""
        self.root.mkdir(parents=True, exist_ok=True)
        path = self.root / "writer.lock"
        fd = os.open(path, os.O_RDWR | os.O_CREAT, 0o644)
        deadline = time.monotonic() + timeout_s
        while True:
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                self._lock_fd = fd
                return
            except OSError:
                if not blocking or time.monotonic() >= deadline:
                    os.close(fd)
                    raise LockError("writer lock held by another process")
                time.sleep(0.05)

    def release_writer(self) -> None:
        if self._lock_fd is not None:
            fcntl.flock(self._lock_fd, fcntl.LOCK_UN)
            os.close(self._lock_fd)
            self._lock_fd = None

    def barrier(self, timeout_s: float = 10.0) -> None:
        """Backup mutation barrier: wait for the active mutation to reach its
        commit point or fail with ``backup.drain_timeout`` (§5.4)."""
        deadline = time.monotonic() + timeout_s
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise BackupDrainTimeout("mutation did not drain within the bounded timeout")
            try:
                self.acquire_writer(blocking=False)
                return
            except LockError:
                time.sleep(min(0.05, remaining))

    # -- corruption state ---------------------------------------------------

    def corruption_marker(self, decision_id: str) -> Path:
        return self.decision_dir(decision_id) / "corruption.json"

    def mark_read_only(self, decision_id: str, corruption_class: str, detail: str) -> None:
        directory = self.decision_dir(decision_id)
        directory.mkdir(parents=True, exist_ok=True)
        payload = {"schema_version": 1, "decision_id": decision_id,
                   "class": corruption_class, "detail": detail,
                   "marked_at": events_mod.utc_now()}
        io_durable.atomic_write(directory, "corruption.json", canonical_bytes(payload), "vault:corruption")
