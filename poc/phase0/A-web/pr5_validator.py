#!/usr/bin/env python3
"""LOCAL-P0-A PR-5 clean-Mac evidence validator (POC-only).

Validates the clean-Mac artifact directory required by A-17/A-18. It never
creates evidence; it only fails closed on missing or contradictory artifacts.
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import tempfile
from pathlib import Path

REQUIRED = [
    "machine.txt",
    "path.txt",
    "node-python-absence.txt",
    "process-tree.txt",
    "listeners.txt",
    "hashes.txt",
    "commands.log",
    "stdout-stderr.log",
]
FORBIDDEN_PORTS = {3000, 5173, 5432, 6379}


def read(path: Path) -> str:
    return path.read_text(errors="ignore") if path.is_file() else ""


def validate(root: Path) -> list[str]:
    errors: list[str] = []
    for name in REQUIRED:
        if not (root / name).is_file():
            errors.append(f"missing {name}")
    if not any((root / name).is_file() for name in ("recording.mov", "recording.mp4")):
        errors.append("missing recording.mov or recording.mp4")

    machine = read(root / "machine.txt").lower()
    if "arm64" not in machine and "aarch64" not in machine:
        errors.append("machine is not arm64/aarch64")
    if not any(token in machine for token in ("macos", "darwin", "mac os")):
        errors.append("machine is not macOS")

    absence = read(root / "node-python-absence.txt").lower()
    if "no user-installed node" not in absence:
        errors.append("node-python-absence.txt lacks no user-installed Node")
    if "no user-installed python" not in absence:
        errors.append("node-python-absence.txt lacks no user-installed Python")

    tree = read(root / "process-tree.txt")
    if re.search(r"(^|[/\s])(node|postgres|redis-server)(\s|$)", tree, re.I):
        errors.append("process tree contains Node/Postgres/Redis")

    listeners = read(root / "listeners.txt")
    ports = {int(p) for p in re.findall(r":(\d+)\b", listeners)}
    forbidden = sorted(ports & FORBIDDEN_PORTS)
    if forbidden:
        errors.append(f"forbidden listeners present: {forbidden}")
    if not any(f":{p}" in listeners for p in ports if p not in FORBIDDEN_PORTS):
        errors.append("no non-forbidden Core listener recorded")

    hashes = read(root / "hashes.txt").lower()
    for token in ("core", "dist", "harness"):
        if token not in hashes:
            errors.append(f"hashes.txt lacks {token} hash")

    if not read(root / "commands.log").strip():
        errors.append("commands.log is empty")
    if not read(root / "stdout-stderr.log").strip():
        errors.append("stdout-stderr.log is empty")
    return errors


def make_fixture(root: Path, forbidden: bool = False) -> None:
    (root / "machine.txt").write_text("arm64\nDarwin 25.0.0\n")
    (root / "path.txt").write_text("/usr/bin:/bin\n")
    (root / "node-python-absence.txt").write_text("no user-installed Node\nno user-installed Python\n")
    (root / "process-tree.txt").write_text("123 1 python3 core\n")
    (root / "listeners.txt").write_text("python 127.0.0.1:5000\n" + ("node *:3000\n" if forbidden else ""))
    (root / "hashes.txt").write_text("core abc\ndist def\nharness ghi\n")
    (root / "commands.log").write_text("run harness\n")
    (root / "stdout-stderr.log").write_text("ready\n")
    (root / "recording.mov").write_text("placeholder\n")


def self_test() -> int:
    tmp = Path(tempfile.mkdtemp(prefix="a-pr5-"))
    try:
        good = tmp / "good"; good.mkdir(); make_fixture(good)
        if validate(good):
            print("SELF-TEST FAIL: valid fixture rejected:", validate(good))
            return 1
        bad = tmp / "bad"; bad.mkdir(); make_fixture(bad, forbidden=True)
        if not any("forbidden listeners" in e for e in validate(bad)):
            print("SELF-TEST FAIL: forbidden listener not rejected")
            return 1
        print("SELF-TEST PASS: valid clean-Mac fixture accepted; forbidden listener rejected")
        return 0
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dir", type=Path)
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    if args.self_test:
        return self_test()
    if not args.dir:
        parser.error("--dir is required")
    errors = validate(args.dir)
    if errors:
        for error in errors:
            print(f"FAIL: {error}")
        return 1
    print(json.dumps({"status": "PASS", "dir": str(args.dir)}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
