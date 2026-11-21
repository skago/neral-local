"""Canonical JSON encoding and hashing for the Vault.

Canonical form: UTF-8, sorted object keys, no insignificant whitespace
(``separators=(",", ":")``). Every hash in the event chain, blob store, and
evidence layer is SHA-256 over this exact byte form.
"""
from __future__ import annotations

import hashlib
import json
from typing import Any


def canonical_bytes(obj: Any) -> bytes:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def canonical_line(obj: Any) -> bytes:
    """Canonical bytes plus the trailing newline used by JSONL files."""
    return canonical_bytes(obj) + b"\n"


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()
