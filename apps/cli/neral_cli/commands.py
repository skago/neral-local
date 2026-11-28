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
from apps.core.neral_core.app_version import app_version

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
    if command == "init":
        return _init(args, root)
    if command == "config":
        return _config(args, root)
    if command == "setup":
        return _setup(args, root, sock)
    if command in ("status", "doctor", "reset-session"):
        if not _core_running(root):
            print(json.dumps({"ok": False, "error": "runtime.not_running"}))
            return 0  # observability commands report idle, not failure
        data = request(sock, command)
        # LOCAL-P1-PACKAGING-01 subject 2: additive release-identification
        # key — frozen builds report their packaged version, source runs
        # the contracts constant. Existing keys are untouched.
        print(json.dumps({"ok": True, "command": command, "data": data,
                          "app_version": app_version()},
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
        _open_url(bootstrap_open_url(data))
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
    # REMEDIATION-02 §7.1: primary start becomes the Core foreground process
    # DIRECTLY — no spawned child, no parent waiter, no ignored-signal shim.
    # The CLI process IS the Core; SIGINT/SIGTERM reach the Core naturally.
    from apps.core.neral_core.main import main as core_main
    from apps.core.neral_core.browser import make_opener

    core_result = core_main([
        "--vault", str(vault_root), "--runtime-root", str(root,
        ), *(["--no-open"] if _no_open_requested() else []),
    ])
    if core_result == rc.EXIT_OK:
        print(json.dumps({"ok": True, "started": True,
                          "instance_id": _last_instance_id(root)}))
    elif core_result in (rc.EXIT_VAULT_CONFLICT, rc.EXIT_VAULT_UNINITIALIZED):
        print(json.dumps({"ok": False, "error": f"core_exit_{core_result}"}))
    return core_result


def _no_open_requested() -> bool:
    return os.environ.get("NERAL_NO_OPEN") == "1"


def init_vault_at(parent: Path, runtime_root: Path) -> tuple[int, dict]:
    """Shared production init (CLI `neral init` and the S6 onboarding page).

    Creates `<parent>/Neral` (OD-5), probes Keychain availability,
    applies 0700/0600 — without starting a Core or storing any
    credential. Fail-closed ordering: Core-running refusal, idempotency
    check, Keychain probe, Vault creation. Returns (exit_code, receipt);
    the receipt never carries key material.
    """
    from apps.core.neral_core import keychain as kc

    vault_root = Path(parent) / "Neral"
    receipt = {"ok": False, "vault_root": _redact_home(vault_root),
               "vault_root_resolved": str(vault_root)}

    if _core_running(runtime_root):
        receipt["error"] = "init.core_running"
        return rc.EXIT_VAULT_CONFLICT, receipt

    if (vault_root / "vault.json").is_file():
        existing = _vault_id(vault_root)
        if existing is None:
            receipt["error"] = "init.vault_corrupt"
            return rc.EXIT_RUNTIME_ERROR, receipt
        receipt.update({"ok": True, "already_initialized": True,
                        "vault_id": existing})
        return rc.EXIT_OK, receipt

    probe = kc.probe_keychain(f"pending-{os.getpid()}")
    if not probe.get("keychain_available"):
        receipt["error"] = "init.keychain_unavailable"
        receipt["detail"] = probe
        return rc.EXIT_RUNTIME_ERROR, receipt

    from storage.filesystem.neral_vault.vault import Vault

    try:
        vault = Vault.create(parent)
    except OSError as exc:
        receipt["error"] = "init.vault_create_failed"
        receipt["detail"] = str(exc)
        return rc.EXIT_RUNTIME_ERROR, receipt

    _apply_vault_permissions(vault_root)
    receipt.update({"ok": True, "already_initialized": False,
                    "vault_id": vault.identity["vault_id"], **probe})
    return rc.EXIT_OK, receipt


def _init(args, root: Path) -> int:
    """LOCAL-P0-B §B-09: production init per OD-P0-E-INIT-01/OD-5."""
    parent = Path(getattr(args, "dir", None) or Path.home() / "Documents")
    code, receipt = init_vault_at(parent, root)
    print(json.dumps(receipt))
    return code


def _config(args, root: Path) -> int:
    """LOCAL-P0-B §B2 interactive BYOK provider entry; storage per
    OD-P1-KEYSTORE-01.

    Prompts for provider type, base_url, and model; the API key is read
    with a hidden prompt (getpass) and goes straight to the protected
    local key file (provider.key, 0600) under the runtime root — never
    argv, env, or logs. provider.json carries endpoint/model/type only,
    never the key. Refuses non-interactive stdin (fail-closed: no key
    can enter through pipes/CI) and an uninitialized Vault.
    """
    import getpass

    from providers.config import (
        PROVIDER_TYPES, configure_provider, read_provider,
    )

    vault_arg = (getattr(args, "vault", None)
                 or os.environ.get("NERAL_VAULT_ROOT"))
    vault_root = Path(vault_arg) if vault_arg else _default_vault()
    vault_id = _vault_id(vault_root)
    receipt = {"ok": False, "command": "config"}
    if vault_id is None:
        receipt["error"] = "runtime.vault_uninitialized"
        print(json.dumps(receipt))
        return rc.EXIT_VAULT_UNINITIALIZED
    receipt["vault_root"] = _redact_home(vault_root)
    if not sys.stdin.isatty():
        receipt["error"] = "config.interactive_required"
        receipt["detail"] = ("the API key may only be typed at a hidden "
                             "interactive prompt; pipes/CI are refused")
        print(json.dumps(receipt))
        return rc.EXIT_RUNTIME_ERROR

    provider_type = (input("Provider type [openai-compat]: ").strip()
                     or "openai-compat")
    if provider_type not in PROVIDER_TYPES:
        receipt["error"] = "config.provider_type_unsupported"
        receipt["detail"] = provider_type
        print(json.dumps(receipt))
        return rc.EXIT_RUNTIME_ERROR
    base_url = input("Base URL (e.g. https://api.deepseek.com): ").strip()
    model = input("Model (e.g. deepseek-chat): ").strip()
    if not base_url or not model:
        receipt["error"] = "config.fields_required"
        print(json.dumps(receipt))
        return rc.EXIT_RUNTIME_ERROR

    api_key = None
    if provider_type == "openai-compat":
        key = getpass.getpass(
            "API key (input hidden; stored in a protected local file): ")
        if not key:
            receipt["error"] = "config.key_required"
            print(json.dumps(receipt))
            return rc.EXIT_RUNTIME_ERROR
        api_key = key.encode()
        key = None  # drop the only text copy; bytes go to the key file
    try:
        configure_provider(root, vault_id, provider_type=provider_type,
                           base_url=base_url, model=model, api_key=api_key)
    except OSError as exc:
        receipt["error"] = "config.store_failed"
        receipt["detail"] = str(exc)
        print(json.dumps(receipt))
        return rc.EXIT_RUNTIME_ERROR
    finally:
        api_key = None

    view = read_provider(root, vault_id) or {}
    receipt.update({
        "ok": True, "vault_id": vault_id,
        "provider": {"provider_type": provider_type,
                     "base_url": base_url, "model": model},
        "key_present": view.get("key_present", False),
        "key_storage": "local key file provider.key (0600) under the "
                       "runtime root",
        "key_in_provider_json": False,
    })
    print(json.dumps(receipt))
    return rc.EXIT_OK


def _setup(args, root: Path, sock: Path) -> int:
    """LOCAL-P1-MVP S6 (OD-P1-LOCAL-02): single entry point.

    Ready (Vault + provider) → go straight to the foreground Core (the
    main app). Otherwise open the loopback onboarding page; when the
    Owner finishes it (or it is already complete), hand off to `start`.
    The init/config CLI commands stay for advanced/scripted use.
    """
    from providers.config import read_provider

    vault_arg = (getattr(args, "vault", None)
                 or os.environ.get("NERAL_VAULT_ROOT"))
    vault_root = Path(vault_arg) if vault_arg else _default_vault()
    vault_id = _vault_id(vault_root)
    provider_ready = False
    if vault_id is not None:
        stored = read_provider(root, vault_id)
        provider_ready = bool(stored and stored.get("ready"))
    if not (vault_root / "vault.json").is_file() or not provider_ready:
        from apps.cli.neral_cli.onboarding import run_onboarding

        code = run_onboarding(root, vault_root)
        if code != 0:
            return code
        vault_id = _vault_id(vault_root)
        if vault_id is None:
            print(json.dumps({"ok": False, "error": "setup.incomplete"}))
            return rc.EXIT_RUNTIME_ERROR
    return _start(args, root, sock)


def _apply_vault_permissions(vault_root: Path) -> None:
    """B-14: Vault tree 0700; secrets 0600."""
    vault_root.chmod(0o700)
    for child in vault_root.iterdir():
        if child.is_dir():
            child.chmod(0o700)
    identity = vault_root / "vault.json"
    if identity.is_file():
        identity.chmod(0o600)


def _redact_home(path: Path) -> str:
    """Collapse the home prefix to `~` for receipts (C-40 leak discipline)."""
    home = str(Path.home())
    text = str(path)
    return "~" + text[len(home):] if text.startswith(home) else text


def _last_instance_id(root: Path) -> str | None:
    descriptor = rid.read_descriptor(root)
    return descriptor.instance_id if descriptor else None


def _default_vault() -> Path:
    # OD-5: default Vault suggestion is ~/Documents/Neral
    override = os.environ.get("NERAL_VAULT_ROOT")
    return Path(override) if override else Path.home() / "Documents" / "Neral"


def _vault_id(vault_root: Path) -> str | None:
    import json as _json

    try:
        return _json.loads((vault_root / "vault.json").read_bytes()).get("vault_id")
    except (OSError, ValueError):
        return None


def bootstrap_open_url(data: dict) -> str:
    """Second-start opener URL (P1-MVP handoff §6.5 fix).

    bootstrap_exchange validates Host against the C allow-list
    (`<instance_id>.localhost:<port>`), so opening 127.0.0.1 would 421.
    The URL carries the one-time nonce issued by bootstrap.create from
    the SAME store the exchange validates against (mirrors the first
    start's `_open_page`).
    """
    instance_id = str(data.get("instance_id") or "")
    port = data.get("port")
    nonce = str(data.get("nonce") or "")
    if not instance_id or not port:
        return f"http://127.0.0.1:{port or 0}/bootstrap"
    url = f"http://{instance_id}.localhost:{port}/bootstrap"
    return f"{url}#n={nonce}" if nonce else url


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
