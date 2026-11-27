"""Application version resolution (LOCAL-P1-PACKAGING-01 subject 2).

Frozen (PyInstaller) builds carry the version they were built with in
``neral_version.txt`` next to ``_MEIPASS`` (bundled by
packaging/neral.spec); source runs report the contracts constant.
Purely additive: consumers surface the resolved string; nothing else
changes shape for source runs.
"""
from __future__ import annotations

import sys
from pathlib import Path

from packages.contracts.runtime_contracts import APP_VERSION


def app_version() -> str:
    """The running build's version. Frozen builds read the bundled
    marker written at packaging time; source runs fall back to the
    contracts constant (identical to the --version behavior)."""
    if getattr(sys, "frozen", False):
        marker = Path(getattr(sys, "_MEIPASS", "")) / "neral_version.txt"
        if marker.is_file():
            text = marker.read_text(encoding="utf-8").strip()
            if text:
                return text
    return APP_VERSION
