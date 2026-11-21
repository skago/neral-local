"""POC-only fake browser opener: records redacted metadata only (§5.9)."""
from __future__ import annotations

import json
from pathlib import Path


class FakeOpener:
    def __init__(self, ledger_path: Path) -> None:
        self.ledger_path = Path(ledger_path)
        self.closed = False
        self.exited = False

    def open(self, url: str, bootstrap_value: str) -> dict:
        record = {
            "opened": not self.closed and not self.exited,
            "url_host": url.split("//")[-1].split(":")[0] if "//" in url else "",
            "bootstrap_len": len(bootstrap_value),
            "bootstrap_in_argv": False,
        }
        with open(self.ledger_path, "a", encoding="utf-8") as handle:
            handle.write(json.dumps(record, sort_keys=True) + "\n")
        return record
