"""Runtime descriptor, process identity validation, stale quarantine.

Identity is only proven when ALL of (packet §5.3): PID alive, executable
path matches, executable SHA-256 matches, control handshake agrees, and the
Vault lease is held by that validated instance. No kill/signal/clean ever
happens on PID or descriptor text alone.
"""
from __future__ import annotations

import hashlib
import json
import os
import secrets
import shutil
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from packages.contracts import runtime_contracts as rc

from storage.filesystem.neral_vault import io_durable
from storage.filesystem.neral_vault.canonical import canonical_bytes


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def executable_identity(executable: Path | None = None) -> tuple[str, str]:
    path = Path(executable or os.environ.get("NERAL_CORE_EXECUTABLE") or os.sys.executable)
    return str(path.resolve()), _sha256_file(path)


@dataclass
class Descriptor:
    pid: int
    port: int
    instance_id: str
    started_at_utc: str
    protocol_version: int
    vault_id: str
    executable_path: str
    executable_sha256: str
    app_version: str
    control_socket_path: str


def runtime_dir(root: Path) -> Path:
    return Path(root)


def descriptor_path(root: Path) -> Path:
    return runtime_dir(root) / rc.DESCRIPTOR_NAME


def control_socket_path(root: Path) -> Path:
    return runtime_dir(root) / rc.CONTROL_SOCKET_NAME


def runtime_lock_path(root: Path) -> Path:
    return runtime_dir(root) / rc.RUNTIME_LOCK_NAME


def vault_lock_path(root: Path) -> Path:
    return runtime_dir(root) / rc.VAULT_LOCK_NAME


def ensure_runtime_tree(root: Path) -> Path:
    directory = runtime_dir(root)
    directory.mkdir(parents=True, exist_ok=True)
    os.chmod(directory, 0o700)
    stale = directory / rc.STALE_DIR_NAME
    stale.mkdir(exist_ok=True)
    os.chmod(stale, 0o700)
    return directory


def build_descriptor(pid: int, port: int, vault_id: str, app_version: str,
                     control_sock: str, executable: Path | None = None) -> Descriptor:
    exe_path, exe_sha = executable_identity(executable)
    return Descriptor(
        pid=pid,
        port=port,
        instance_id=secrets.token_hex(16),  # 128-bit random instance ID
        started_at_utc=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        protocol_version=rc.RUNTIME_PROTOCOL_VERSION,
        vault_id=vault_id,
        executable_path=exe_path,
        executable_sha256=exe_sha,
        app_version=app_version,
        control_socket_path=control_sock,
    )


def write_descriptor(root: Path, descriptor: Descriptor) -> None:
    """temp -> F_FULLFSYNC -> atomic replace -> parent-dir sync."""
    payload = {field: getattr(descriptor, field) for field in rc.DESCRIPTOR_FIELDS}
    directory = runtime_dir(root)
    tmp = io_durable.write_temp(directory, rc.DESCRIPTOR_NAME,
                                canonical_bytes(payload), "runtime:descriptor")
    io_durable.sync_temp(tmp, "runtime:descriptor")
    io_durable.commit_temp(tmp, descriptor_path(root), "runtime:descriptor")
    os.chmod(descriptor_path(root), 0o600)


def read_descriptor(root: Path) -> Descriptor | None:
    path = descriptor_path(root)
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_bytes())
    except (ValueError, OSError):
        return None
    if not isinstance(data, dict) or any(k not in data for k in rc.DESCRIPTOR_FIELDS):
        return None
    if data["protocol_version"] != rc.RUNTIME_PROTOCOL_VERSION:
        # torn/fake/foreign descriptor: present but not interpretable
        return None
    try:
        return Descriptor(**{k: data[k] for k in rc.DESCRIPTOR_FIELDS})
    except TypeError:
        return None


def pid_alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True  # alive, owned by someone else


def pid_executable(pid: int) -> str | None:
    try:
        return os.readlink(f"/proc/{pid}/exe")
    except (OSError, AttributeError):
        # macOS: use sysctl ProcInfo is heavy; Activity via ps
        import subprocess

        try:
            out = subprocess.run(["ps", "-p", str(pid), "-o", "comm="],
                                 capture_output=True, text=True, timeout=5)
            return out.stdout.strip() or None
        except Exception:  # noqa: BLE001
            return None


@dataclass
class IdentityReport:
    alive: bool
    executable_matches: bool
    sha_matches: bool
    handshake_matches: bool
    lease_held: bool
    reason: str

    @property
    def fully_valid(self) -> bool:
        return (self.alive and self.executable_matches and self.sha_matches
                and self.handshake_matches and self.lease_held)

    @property
    def fully_stale(self) -> bool:
        """Complete invalidity predicate: PID dead, or every live proof
        fails — the only condition under which quarantine is allowed."""
        return (not self.alive) or (
            not self.executable_matches and not self.sha_matches
            and not self.handshake_matches and not self.lease_held
        )


def validate_identity(root: Path, handshake: Callable[[], dict | None],
                      lease_owner: Callable[[], int | None]) -> IdentityReport:
    descriptor = read_descriptor(root)
    if descriptor is None:
        return IdentityReport(False, False, False, False, False, "descriptor_missing_or_invalid")
    alive = pid_alive(descriptor.pid)
    exe_match = False
    sha_match = False
    if alive:
        current_exe = pid_executable(descriptor.pid)
        exe_match = current_exe is not None and current_exe == descriptor.executable_path
        try:
            recorded = Path(descriptor.executable_path)
            sha_match = (recorded.is_file()
                         and _sha256_file(recorded) == descriptor.executable_sha256)
        except OSError:
            sha_match = False
    handshake_result = handshake() if alive else None
    handshake_match = bool(
        handshake_result
        and handshake_result.get("instance_id") == descriptor.instance_id
        and handshake_result.get("protocol_version") == descriptor.protocol_version
        and handshake_result.get("vault_id") == descriptor.vault_id
    )
    lease_pid = lease_owner() if alive else None
    lease_held = lease_pid == descriptor.pid
    reason = (f"alive={alive} exe={exe_match} sha={sha_match} "
              f"handshake={handshake_match} lease={lease_held}")
    return IdentityReport(alive, exe_match, sha_match, handshake_match, lease_held, reason)


def quarantine_stale(root: Path, reason: str) -> Path | None:
    """Move the stale bundle (descriptor/locks/socket) into stale/. Only the
    caller validates the full stale predicate; this preserves evidence and
    never silently deletes."""
    directory = runtime_dir(root)
    stale_root = directory / rc.STALE_DIR_NAME
    stale_root.mkdir(exist_ok=True)
    stamp = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    target = stale_root / f"{stamp}-{secrets.token_hex(4)}"
    target.mkdir()
    for name in (rc.DESCRIPTOR_NAME, rc.RUNTIME_LOCK_NAME, rc.VAULT_LOCK_NAME):
        source = directory / name
        if source.exists():
            shutil.move(str(source), str(target / name))
    sock = control_socket_path(root)
    if sock.exists():
        shutil.move(str(sock), str(target / rc.CONTROL_SOCKET_NAME))
    (target / "reason.txt").write_text(reason + "\n", encoding="utf-8")
    io_durable.fsync_dir(target)
    return target


def fsync_dir_safe(path: Path) -> None:
    try:
        io_durable.fsync_dir(path)
    except OSError:
        pass
