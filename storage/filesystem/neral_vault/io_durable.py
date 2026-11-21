"""Durable IO primitives for the Vault (macOS APFS semantics).

- ``fsync_fd`` uses ``fcntl(F_FULLFSYNC)`` where available and records any
  fallback to ``os.fsync`` together with its semantic limitation (fsync does
  not guarantee the data has left the device's volatile cache).
- Atomic replacement = write a temp file in the SAME directory, flush,
  ``F_FULLFSYNC``/fsync, ``os.replace``, then fsync the parent directory.
- Appends write the full line bytes then sync; the caller stages the
  half/full seam itself (see the mutation coordinator).
"""
from __future__ import annotations

import errno
import fcntl as _fcntl
import os
from pathlib import Path

from storage.filesystem.neral_vault.errors import DeviceGone, StorageFull

F_FULLFSYNC = getattr(_fcntl, "F_FULLFSYNC", 51)

# Records whether the last sync used the weaker fallback. F_FULLFSYNC is the
# required primitive on macOS; os.fsync is only a degraded fallback whose
# limitation (no guarantee against power-loss on volatile device caches) is
# surfaced through this flag for diagnostics.
fell_back_to_fsync: list[str] = []


def fsync_fd(fd: int, path: str = "<unknown>") -> None:
    try:
        os.fcntl(fd, F_FULLFSYNC)
    except (OSError, AttributeError):
        fell_back_to_fsync.append(path)
        os.fsync(fd)


def fsync_dir(path: Path, phase: str = "io:dir_sync") -> None:
    with _Wrap(phase):
        fd = os.open(path, os.O_RDONLY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)


class _Wrap:
    """Translate raw OSError classes into Vault failures carrying the
    durable-boundary name, so ENOSPC/detach are never silent."""

    def __init__(self, phase: str) -> None:
        self.phase = phase

    def __enter__(self) -> "_Wrap":
        return self

    def __exit__(self, exc_type, exc, tb) -> bool:
        if isinstance(exc, OSError):
            if exc.errno in (errno.ENOSPC, errno.EDQUOT):
                raise StorageFull(self.phase, str(exc)) from exc
            if exc.errno in (errno.ENODEV, errno.EIO, errno.ESTALE, errno.ENOENT, errno.ENOTDIR):
                raise DeviceGone(self.phase, str(exc)) from exc
        return False


def write_temp(directory: Path, name: str, data: bytes, phase: str) -> Path:
    """Write ``data`` to ``.<name>.tmp`` without syncing (staging seam)."""
    tmp = directory / f".{name}.tmp"
    with _Wrap(phase):
        with open(tmp, "wb") as handle:
            handle.write(data)
    return tmp


def write_temp_half(directory: Path, name: str, data: bytes, phase: str) -> Path:
    """Write only the first half of ``data`` (torn-write seam)."""
    return write_temp(directory, name, data[: len(data) // 2], phase)


def write_bytes(path: Path, data: bytes, phase: str) -> None:
    """Overwrite ``path`` with ``data`` (no staging), error-wrapped."""
    with _Wrap(phase):
        with open(path, "wb") as handle:
            handle.write(data)


def sync_temp(tmp: Path, phase: str) -> None:
    with _Wrap(phase):
        fd = os.open(tmp, os.O_RDONLY)
        try:
            fsync_fd(fd, str(tmp))
        finally:
            os.close(fd)


def sync_path(path: Path, phase: str) -> None:
    """Sync an existing file by path (missing file is an IO failure here)."""
    sync_temp(path, phase)


def commit_temp(tmp: Path, final: Path, phase: str) -> None:
    """Rename the synced temp onto its final name and fsync the parent."""
    with _Wrap(phase):
        os.replace(tmp, final)
    fsync_dir(final.parent)


def atomic_write(directory: Path, name: str, data: bytes, phase: str) -> Path:
    """Full staged atomic write: temp -> sync -> replace -> parent sync."""
    tmp = write_temp(directory, name, data, phase)
    sync_temp(tmp, phase)
    final = directory / name
    commit_temp(tmp, final, phase)
    return final


def append_line(path: Path, line: bytes, phase: str, half_seam: str | None = None,
                full_seam: str | None = None) -> None:
    """Append one JSONL line durably, exposing the half/full crash seams."""
    from storage.filesystem.neral_vault import faults

    fd = None
    try:
        with _Wrap(phase):
            fd = os.open(path, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o644)
        with _Wrap(phase):
            if half_seam is not None:
                os.write(fd, line[: len(line) // 2])
                faults.fire(half_seam)
                os.write(fd, line[len(line) // 2:])
            else:
                os.write(fd, line)
        if full_seam is not None:
            faults.fire(full_seam)
        with _Wrap(phase):
            fsync_fd(fd, str(path))
    finally:
        if fd is not None:
            os.close(fd)
