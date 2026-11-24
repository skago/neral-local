"""Neral Local CLI (E scope §3.3; B adds production init per
OD-P0-E-INIT-01 and interactive BYOK config per OD-P0-B-LOCAL-01; S6 adds
the single entry point per OD-P1-LOCAL-02):
setup (also bare `neral`) / start / init / config / status / doctor /
backup / export / logs / reset-session.
The bare entry runs visual onboarding to the main app when the Vault or
provider is unready, then start; stop/open/--daemon/restore/upgrade remain
unauthorized negatives (exit 2). start exits 3 on an uninitialized Vault
and 4 on Vault conflict; protocol mismatch exits 8.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from packages.contracts import runtime_contracts as rc

from apps.cli.neral_cli import commands
from apps.cli.neral_cli.control_client import ControlError, request


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="neral")
    parser.add_argument("--version", action="store_true",
                        help="print the application version and exit")
    sub = parser.add_subparsers(dest="command")
    for name in ("start", "config", "setup", "status", "doctor", "backup",
                 "export", "logs", "reset-session"):
        child = sub.add_parser(name)
        child.add_argument("--runtime-root", default=None)
        child.add_argument("--vault", default=None)
        if name == "start":
            child.add_argument("--daemon", action="store_true",
                               help=argparse.SUPPRESS)
        if name == "setup":
            child.add_argument("--dir", default=None,
                               help="parent directory for the Vault "
                                    "(default ~/Documents; OD-5)")
    for name in ("stop", "open", "restore", "upgrade"):
        sub.add_parser(name)
    init = sub.add_parser("init")
    init.add_argument("--runtime-root", default=None)
    init.add_argument("--dir", default=None,
                      help="parent directory for the Vault (default ~/Documents; OD-5)")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args, extra = parser.parse_known_args(argv)
    if getattr(args, "version", False):
        # read-only; used by the Homebrew formula test (B-25). Frozen
        # builds carry the version they were built with; source runs use
        # the contracts constant.
        import sys
        from pathlib import Path as _P

        if getattr(sys, "frozen", False):
            marker = _P(getattr(sys, "_MEIPASS", "")) / "neral_version.txt"
            if marker.is_file():
                print(marker.read_text(encoding="utf-8").strip())
                return rc.EXIT_OK
        print(rc.APP_VERSION)
        return rc.EXIT_OK
    if getattr(args, "daemon", False) or "--daemon" in (argv or []):
        print(json.dumps({"ok": False, "error": "runtime.unauthorized_command",
                          "command": "--daemon"}))
        return rc.EXIT_UNAUTHORIZED_COMMAND
    if args.command is None:
        # S6 (OD-P1-LOCAL-02): the bare `neral` entry point is the visual
        # onboarding — open the loopback setup page when the Vault is
        # uninitialized or the provider is unconfigured, otherwise start
        # the main app. (start itself keeps the E exit-3 contract.)
        args.__dict__.setdefault("dir", None)
        return commands.dispatch("setup", args)
    if args.command in rc.UNAUTHORIZED_COMMANDS:
        # E §3.3/OD-P0-E-INIT-01: unauthorized negatives — exit 2, no Core,
        # no Vault write, no secret/provider/Keychain side effect.
        print(json.dumps({"ok": False, "error": "runtime.unauthorized_command",
                          "command": args.command,
                          "note": "not implemented in Phase 0 E"}))
        return rc.EXIT_UNAUTHORIZED_COMMAND
    try:
        return commands.dispatch(args.command, args)
    except ControlError as exc:
        if exc.code == "control.protocol_mismatch":
            return rc.EXIT_PROTOCOL_MISMATCH
        print(json.dumps({"ok": False, "error": exc.code}))
        return rc.EXIT_RUNTIME_ERROR


if __name__ == "__main__":
    sys.exit(main())
