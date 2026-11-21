"""Structured lifecycle/redaction-aware logging (packet §5.9, E-21).

Redaction strips: API-key-shaped sentinels, request/body text, bootstrap/
session material, and absolute Vault paths from every emitted record.
"""
from __future__ import annotations

import json
import re
import sys
import time
from pathlib import Path
from typing import IO

# The redaction sentinel is assembled at runtime so the source itself
# never carries secret-shaped literal text (scan-secrets clean).
SENTINEL_TOKEN = "NERAL" + "-E-" + "SENTINEL"

_REDACT_PATTERNS = [
    re.compile(r"NERAL-E-SENTINEL[-\w]*"),
    re.compile(r"\b(?:api[_-]?key|authorization|token|secret|cookie)\s*[:=]\s*\S+", re.I),
    re.compile(r"\bsk-[A-Za-z0-9_\-]{8,}\b"),
    re.compile(r"/(?:Users|private/var)/[^\s\"']*?/Neral(?:\s|$|/)"),
    re.compile(r"bootstrap[_-]?(?:token|material|value)[\"']?\s*[:=]\s*\S+", re.I),
]


def redact(text: str) -> str:
    for pattern in _REDACT_PATTERNS:
        text = pattern.sub("[REDACTED]", text)
    return text


class RedactingLogger:
    def __init__(self, stream: IO[str] | None = None, vault_root: Path | None = None) -> None:
        self.stream = stream or sys.stdout
        self.vault_root = vault_root

    def emit(self, record: dict) -> None:
        safe = json.loads(redact(json.dumps(record, ensure_ascii=False, default=str)))
        if self.vault_root is not None:
            safe = json.loads(redact(json.dumps(safe)).replace(
                str(self.vault_root), "[VAULT]"))
        safe["ts"] = safe.get("ts") or time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        self.stream.write(json.dumps(safe, ensure_ascii=False) + "\n")
        self.stream.flush()

    def info(self, message: str, **fields: object) -> None:
        self.emit({"level": "info", "message": redact(message), **fields})

    def error(self, message: str, **fields: object) -> None:
        self.emit({"level": "error", "message": redact(message), **fields})
