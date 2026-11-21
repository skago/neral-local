"""POC-internal module loader.

``poc/phase0/D-vault`` contains a hyphen and cannot be a package name, so
POC modules import each other through this file-path loader. POC-only;
production code never touches it.
"""
from __future__ import annotations

import importlib.util
from pathlib import Path
from types import ModuleType

_DIR = Path(__file__).resolve().parent
_CACHE: dict[str, ModuleType] = {}


def load(name: str) -> ModuleType:
    if name in _CACHE:
        return _CACHE[name]
    target = _DIR / f"{name}.py"
    spec = importlib.util.spec_from_file_location(f"poc_d_vault_{name}", target)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    _CACHE[name] = module
    return module
