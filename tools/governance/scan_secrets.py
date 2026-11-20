"""Scan non-documentation files for secret-shaped material."""
from __future__ import annotations

import os
import re
from pathlib import Path

from tools.governance.common import ROOT

EXCLUDED = {".git", ".venv", "node_modules", "__pycache__", ".pytest_cache", ".ruff_cache"}
DOC_PREFIXES = ("docs/",)
DOC_SUFFIXES = {".md"}
SENTINEL = "TEST_ONLY_NOT_A_REAL_KEY"
PATTERNS = [
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    re.compile(r"\bghp_[A-Za-z0-9]{20,}\b"),
    re.compile(r"\bgithub_pat_[A-Za-z0-9_]{20,}\b"),
    re.compile(r"\bsk-[A-Za-z0-9]{20,}\b"),
    re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    re.compile(r"(?i)(api[_-]?key|secret|token|authorization|cookie)\s*[:=]\s*[\"']?[A-Za-z0-9_\-]{16,}"),
    re.compile(r"[?&](key|token|nonce)=[^&\s]+"),
]
BANNED_FILES = {".env", ".pem", "id_rsa", "credentials", "keychain"}


def classify(rel: str) -> str:
    if rel.startswith(DOC_PREFIXES) or Path(rel).suffix in DOC_SUFFIXES:
        return "documentation"
    return "code"


def scan_text(text: str) -> list[str]:
    hits: list[str] = []
    for pattern in PATTERNS:
        for match in pattern.finditer(text):
            if SENTINEL in match.group(0):
                continue
            hits.append(match.group(0)[:80])
    return hits


def main() -> int:
    errors: list[str] = []
    scanned = 0
    allowlisted = 0
    for base, dirs, names in os.walk(ROOT):
        dirs[:] = [d for d in dirs if d not in EXCLUDED]
        for name in names:
            path = Path(base) / name
            rel = str(path.relative_to(ROOT))
            if rel.startswith("docs/evidence/runs/"):
                continue
            try:
                if path.is_symlink() or path.stat().st_size > 2_000_000:
                    continue
                text = path.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                continue
            if classify(rel) == "documentation":
                allowlisted += 1
                continue
            scanned += 1
            if path.name in BANNED_FILES:
                errors.append(f"secret-like filename: {rel}")
            for hit in scan_text(text):
                errors.append(f"secret-shaped content in {rel}: {hit}")

    if errors:
        for error in errors:
            print(f"FAIL: {error}")
        return 1
    print(f"PASS: scanned {scanned} non-doc files; allowlisted {allowlisted} documentation files")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
