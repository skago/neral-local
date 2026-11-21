"""CLI command implementations (E §3.3). Short commands never spawn a
second Core; when one runs they use the control socket; when stopped,
backup/export use the accepted D read-only seam without starting anything.
"""
from __future__ import annotations

import json
import os
import signal
import subprocess
import sys
import time
from pathlib import Path

from packages.contracts import runtime_contracts as rc

from apps.cli.neral_cli.control_client import ControlError, handshake, request
from apps.core.neral_core import runtime_identity as rid

DEFAULT_RUNTIME_ROOT = Path.home() / "Library/Application Support/Neral Local/runtime"


def _runtime_root(args) -> Path:
    root = getattr(args, "runtime_root", None)
    return Path(root) if root else _env_root()


def _env_root() -> Path:
    override = os.environ.get("NERAL_RUNTIME_ROOT")
    return Path(override) if override else DEFAULT_RUNTIME_ROOT


def _core_running(root: Path) -> bool:
    descriptor = rid.read_descriptor(root)
    if descriptor is None:
        return False
    if descriptor.protocol_version != rc.RUNTIME_PROTOCOL_VERSION:
        return False
    if not rid.pid_alive(descriptor.pid):
        return False
    return handshake(rid.control_socket_path(root)) is not None


def dispatch(command: str, args) -> int:
    root = _runtime_root(args)
    sock = rid.control_socket_path(root)
    if command == "start":
        return _start(args, root, sock)
    if command in ("status", "doctor", "reset-session"):
        if not _core_running(root):
            print(json.dumps({"ok": False, "error": "runtime.not_running"}))
            return 0  # observability commands report idle, not failure
        data = request(sock, command)
        print(json.dumps({"ok": True, "command": command, "data": data},
                         ensure_ascii=False))
        return rc.EXIT_OK
    if command == "backup":
        return _backup(args, root, sock)
    if command == "export":
        return _export(args, root, sock)
    if command == "logs":
        return _logs(root)
    raise ValueError(command)


def _start(args, root: Path, sock: Path) -> int:
    vault_arg = getattr(args, "vault", None) or os.environ.get("NERAL_VAULT_ROOT")
    vault_root = Path(vault_arg) if vault_arg else _default_vault()
    if not (vault_root / "vault.json").is_file():
        # E-09: uninitialized Vault -> exit 3, no implicit init, no Core,
        # no secret/provider/Keychain side effect
        print(json.dumps({"ok": False, "error": "runtime.vault_uninitialized"}))
        return rc.EXIT_VAULT_UNINITIALIZED
    rid.ensure_runtime_tree(root)
    descriptor = rid.read_descriptor(root)
    if descriptor is not None and rid.pid_alive(descriptor.pid):
        identity = handshake(sock)
        if identity is None:
            # protocol/handshake mismatch (E-05): refuse to connect/mutate
            print(json.dumps({"ok": False, "error": "control.protocol_mismatch"}))
            return rc.EXIT_PROTOCOL_MISMATCH
        identity_fields = identity.get("identity") or identity
        # protocol version mismatch: recorded vs handshake agreement (E-05)
        handshake_version = identity_fields.get("protocol_version")
        if (handshake_version is not None
                and handshake_version != descriptor.protocol_version):
            print(json.dumps({"ok": False, "error": "control.protocol_mismatch"}))
            return rc.EXIT_PROTOCOL_MISMATCH
        if identity_fields.get("vault_id") != _vault_id(vault_root):
            print(json.dumps({"ok": False, "error": "runtime.conflict"}))
            return rc.EXIT_VAULT_CONFLICT
        # second start: bootstrap.create + open same instance
        data = request(sock, "bootstrap.create")
        _open_url(f"http://127.0.0.1:{data.get('port')}/bootstrap")
        print(json.dumps({"ok": True, "reused_instance": True,
                          "instance_id": identity_fields.get("instance_id")}))
        return rc.EXIT_OK
    # stale candidate handling: only quarantine when the FULL stale predicate
    # holds (dead PID, or every live proof fails)
    if descriptor is not None:
        report = rid.validate_identity(
            root, lambda: handshake(sock),
            lambda: None)
        if report.fully_stale:
            rid.quarantine_stale(root, f"stale: {report.reason}")
        # else: fall through to start attempt; lock decides
    # spawn the foreground Core as a child of this start command
    core = subprocess.Popen(
        [sys.executable, "-m", "apps.core.neral_core.main",
         "--vault", str(vault_root), "--runtime-root", str(root), "--no-open"],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        start_new_session=False)
    deadline = time.monotonic() + 15
    while time.monotonic() < deadline:
        if rid.descriptor_path(root).exists():
            fresh = rid.read_descriptor(root)
            if fresh and rid.pid_alive(fresh.pid):
                data = request(sock, "bootstrap.create")
                _open_url(f"http://127.0.0.1:{data.get('port')}/bootstrap")
                print(json.dumps({"ok": True, "started": True,
                                  "instance_id": fresh.instance_id}))
                return rc.EXIT_OK
        if core.poll() is not None:
            break
        time.sleep(0.05)
    code = core.poll()
    if code == rc.EXIT_VAULT_CONFLICT or code == rc.EXIT_VAULT_UNINITIALIZED:
        print(json.dumps({"ok": False, "error": f"core_exit_{code}"}))
        return code
    print(json.dumps({"ok": False, "error": "runtime.start_failed"}))
    return rc.EXIT_RUNTIME_ERROR


def _default_vault() -> Path:
    override = os.environ.get("NERAL_VAULT_ROOT")
    return Path(override) if override else Path.home() / "Neral"


def _vault_id(vault_root: Path) -> str | None:
    import json as _json

    try:
        return _json.loads((vault_root / "vault.json").read_bytes()).get("vault_id")
    except (OSError, ValueError):
        return None


def _open_url(url: str) -> None:
    # POC/test seam: suppress the real LaunchServices call during automated
    # matrix runs (identity/permission/lock/durability checks unaffected).
    if os.environ.get("NERAL_NO_OPEN") == "1":
        return
    try:
        subprocess.run(["open", url], capture_output=True, timeout=10)
    except Exception:  # noqa: BLE001 — opener failure is non-fatal for start
        pass


def _backup(args, root: Path, sock: Path) -> int:
    if _core_running(root):
        data = request(sock, "backup")
        print(json.dumps({"ok": True, "via": "control", "data": data}))
        return rc.EXIT_OK
    # stopped: accepted D read-only snapshot seam; never start a Core
    from storage.filesystem.neral_vault import backup as backup_mod
    from storage.filesystem.neral_vault.vault import Vault

    vault_root = _vault_arg(args)
    if vault_root is None:
        print(json.dumps({"ok": False, "error": "runtime.vault_uninitialized"}))
        return rc.EXIT_VAULT_UNINITIALIZED
    manifest = backup_mod.backup(Vault.open(vault_root))
    print(json.dumps({"ok": True, "via": "d-readonly",
                      "consistency": manifest.get("consistency")}))
    return rc.EXIT_OK


def _export(args, root: Path, sock: Path) -> int:
    if _core_running(root):
        data = request(sock, "export")
        print(json.dumps({"ok": True, "via": "control", "data": data}))
        return rc.EXIT_OK
    vault_root = _vault_arg(args)
    if vault_root is None:
        print(json.dumps({"ok": False, "error": "runtime.vault_uninitialized"}))
        return rc.EXIT_VAULT_UNINITIALIZED
    count = sum(1 for _ in sorted(vault_root.rglob("*.jsonl")))
    print(json.dumps({"ok": True, "via": "d-readonly", "entries": count}))
    return rc.EXIT_OK


def _vault_arg(args) -> Path | None:
    vault = getattr(args, "vault", None) or os.environ.get("NERAL_VAULT_ROOT")
    if vault and (Path(vault) / "vault.json").is_file():
        return Path(vault)
    return None


def _logs(root: Path) -> int:
    # E scope: tail runtime-side lifecycle log file if present
    log = root / "core.log"
    if log.is_file():
        text = log.read_text(encoding="utf-8", errors="replace")
        print(text[-8000:])
    else:
        print(json.dumps({"ok": True, "logs": "none"}))
    return rc.EXIT_OK
