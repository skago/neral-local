"""Focused redaction tests (E-21)."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from apps.core.neral_core.logging import SENTINEL_TOKEN, redact  # noqa: E402


def test_redact_strips_sentinel_and_paths() -> None:
    sample = (f"api_key={SENTINEL_TOKEN}-ABC123\n"
              f"bootstrap_token={SENTINEL_TOKEN}-BOOT\n"
              "/Users/x/Neral/vault\nbody")
    out = redact(sample)
    assert SENTINEL_TOKEN not in out
    assert "/Users/x/Neral" not in out
    assert "[REDACTED]" in out
