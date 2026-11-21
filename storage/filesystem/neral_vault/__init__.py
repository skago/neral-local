"""Neral Local filesystem Vault (production-shaped storage services).

This package is the production-shaped storage layer for the database-free
Vault. It depends only on the Python standard library and never imports from
``poc/`` or ``tests/`` (governance-checked in ``check_boundaries.py``).
"""
from storage.filesystem.neral_vault.canonical import canonical_bytes, sha256_hex
from storage.filesystem.neral_vault.errors import (
    BackupError,
    CorruptionError,
    LockError,
    RestoreError,
    SchemaVersionError,
    StorageFull,
    VaultError,
)
from storage.filesystem.neral_vault.events import build_event, parse_log
from storage.filesystem.neral_vault.vault import Vault

__all__ = [
    "BackupError",
    "CorruptionError",
    "LockError",
    "RestoreError",
    "SchemaVersionError",
    "StorageFull",
    "Vault",
    "VaultError",
    "build_event",
    "canonical_bytes",
    "parse_log",
    "sha256_hex",
]
