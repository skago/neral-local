"""POC-only child-process entrypoints for the E matrix (§8.1).

Every child is task-owned, records its PID, and exits on stdin EOF or a
signal. The matrix revalidates PID+executable identity immediately before
any signal. No pkill/name matching/globs/sudo.
"""
from __future__ import annotations

import argparse
import os
import signal
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))


def sleeper(argv: list[str]) -> int:
    """Unrelated long-lived process for PID-reuse fixtures (E-03)."""
    parser = argparse.ArgumentParser()
    parser.add_argument("--pid-file", required=True)
    args = parser.parse_args(argv)
    Path(args.pid_file).write_text(str(os.getpid()))
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    time.sleep(600)
    return 0


def core_child(argv: list[str]) -> int:
    from apps.core.neral_core.main import main

    return main(argv)


def sentinel_writer(argv: list[str]) -> int:
    """Writes sentinel-bearing material for redaction fixtures (E-21)."""
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", required=True)
    args = parser.parse_args(argv)
    sentinel = "NERAL" + "-E-" + "SENTINEL"  # assembled: source stays clean
    Path(args.out).write_text(
        f"api_key={sentinel}-ABCDEF1234567890\n"
        f"body: the user asked /Users/secret-place/Neral/private\n"
        f"bootstrap_token={sentinel}-BOOTSTRAP-XYZ\n",
        encoding="utf-8")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("role", choices=("sleeper", "core", "sentinel"))
    args, rest = parser.parse_known_args()
    if args.role == "sleeper":
        return sleeper(rest)
    if args.role == "core":
        return core_child(rest)
    return sentinel_writer(rest)


if __name__ == "__main__":
    sys.exit(main())
