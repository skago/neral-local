"""POC-only deterministic ENOSPC injection (CD-P0-D-REMEDIATION-02).

Replaces the production io_durable._Wrap context manager IN THE CHILD PROCESS
ONLY with a subclass whose first matching durable-boundary block raises
StorageFull before any write at that boundary runs. No production code
change, no runtime switch — the patch exists only inside a POC child process
and dies with it.

A real APFS exhaustion smoke case (actual errno.ENOSPC through a filled
task-owned image) is kept separately in the matrix runner to prove the
production OSError -> StorageFull mapping.
"""
from __future__ import annotations

import sys
from pathlib import Path


def install(target_phase: str) -> dict:
    root = Path(__file__).resolve().parents[3]
    if str(root) not in sys.path:
        sys.path.insert(0, str(root))
    from storage.filesystem.neral_vault import io_durable
    from storage.filesystem.neral_vault.errors import StorageFull

    state = {"fired": False}
    original_wrap = io_durable._Wrap

    class InjectingWrap(original_wrap):  # type: ignore[misc, valid-type]
        def __enter__(self) -> "InjectingWrap":
            if self.phase == target_phase and not state["fired"]:
                state["fired"] = True
                raise StorageFull(
                    self.phase, "injected ENOSPC before boundary (POC deterministic)")
            return super().__enter__()

    io_durable._Wrap = InjectingWrap  # type: ignore[misc]
    return state
