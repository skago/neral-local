"""LOCAL-P0-A thin harness (POC-only, unsigned, local-only).

Starts the reviewed E Core with a fresh synthetic vault/runtime and serves the
packaged A static bundle from `apps/web/dist`. It never starts a Node server,
DB, Redis, or any provider. Clean-Mac PR-5 evidence is intentionally out of
scope here.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))

from tests.runtime.test_lifecycle_helpers import fresh_case  # noqa: E402


def start(base: Path) -> dict:
    base.mkdir(parents=True, exist_ok=True)
    vault, runtime = fresh_case(base / "case")
    env = {
        **os.environ,
        "PYTHONPATH": str(ROOT),
        "NERAL_NO_OPEN": "1",
        "PYTHONDONTWRITEBYTECODE": "1",
        "NERAL_A_FIXTURE_PATH": str(ROOT / "poc" / "phase0" / "A-web" / "fixture.py"),
    }
    proc = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "apps.core.neral_core.main",
            "--vault",
            str(vault),
            "--runtime-root",
            str(runtime),
            "--no-open",
        ],
        cwd=str(ROOT),
        env=env,
        stdout=open(base / "core.stdout.log", "wb"),
        stderr=open(base / "core.stderr.log", "wb"),
    )
    descriptor = runtime / "instance.json"
    for _ in range(600):
        if descriptor.exists():
            data = json.loads(descriptor.read_text())
            return {"proc": proc, "vault": vault, "runtime": runtime, "port": data["port"], "pid": data["pid"]}
        if proc.poll() is not None:
            raise RuntimeError(f"core exited early: {proc.returncode}")
        time.sleep(0.05)
    proc.kill()
    raise RuntimeError("core did not publish instance.json")


def stop(state: dict) -> None:
    proc = state["proc"]
    if proc.poll() is None:
        proc.terminate()
        try:
            proc.wait(timeout=15)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()
