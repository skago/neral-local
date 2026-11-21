"""Injected browser/open adapter (§3.3, §5.9). Production default uses
LaunchServices via `open`; tests/POC inject a recording fake. Bootstrap
material travels through stdin/memory, never argv."""
from __future__ import annotations

import subprocess
from typing import Callable, Protocol


class Opener(Protocol):
    def open(self, url: str, bootstrap_value: str) -> dict: ...


class LaunchServicesOpener:
    def open(self, url: str, bootstrap_value: str) -> dict:
        proc = subprocess.run(
            ["open", url],
            capture_output=True, text=True, timeout=10,
            stdin=subprocess.PIPE,
            input=bootstrap_value,  # memory/stdin only, never argv
        )
        return {"opened": proc.returncode == 0, "exit": proc.returncode,
                "url_host": "loopback"}


def make_opener(factory: Callable[[], Opener] | None = None) -> Opener:
    return factory() if factory is not None else LaunchServicesOpener()
