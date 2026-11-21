"""Vault exception hierarchy.

Every error carries a stable, machine-readable code plus human context. No
failure in the packet's §12 table may be silent: each maps to one of these.
"""
from __future__ import annotations


class VaultError(Exception):
    code = "vault.error"

    def __init__(self, detail: str = "", extra: str = "", **fields: object) -> None:
        self.detail = f"{detail}: {extra}" if extra else detail
        self.fields = fields
        super().__init__(f"{self.code}: {self.detail}" if self.detail else self.code)


class LockError(VaultError):
    """Writer lock held by another process (retryable with the same key)."""
    code = "vault.lock_busy"


class CorruptionError(VaultError):
    """Read-only corruption state; writes are refused until repaired."""

    code = "vault.read_only"

    def __init__(self, corruption_class: str, detail: str = "") -> None:
        self.corruption_class = corruption_class
        super().__init__(detail=detail or corruption_class, corruption_class=corruption_class)


class SchemaVersionError(VaultError):
    """Unknown schema version: readable-only with an upgrade message."""
    code = "vault.schema_version"


class StorageFull(VaultError):
    """ENOSPC-class failure at a named durable boundary."""

    code = "vault.storage_full"

    def __init__(self, phase: str, detail: str = "") -> None:
        self.phase = phase
        super().__init__(detail=detail or f"no space left at {phase}", phase=phase)


class DeviceGone(VaultError):
    """The storage device disappeared mid-write (forced detach)."""

    code = "vault.device_gone"

    def __init__(self, phase: str, detail: str = "") -> None:
        self.phase = phase
        super().__init__(detail=detail or f"device vanished at {phase}", phase=phase)


class BackupError(VaultError):
    code = "backup.error"


class BackupDrainTimeout(BackupError):
    code = "backup.drain_timeout"


class RestoreError(VaultError):
    code = "restore.error"


class IdempotencyConflict(CorruptionError):
    """Same event/idempotency identity with a different payload/sequence."""
    code = "vault.idempotency_conflict"
