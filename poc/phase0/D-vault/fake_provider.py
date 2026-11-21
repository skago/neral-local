"""POC-only fake provider with a durable call ledger.

No URL, key, SDK, or network traffic — ZERO real provider calls, ZERO cost.
Controlled failure/delay for the receipt-window scenarios (packet §5.5).
"""
from __future__ import annotations

import json
import threading
import uuid
from pathlib import Path


class FakeProvider:
    def __init__(self, ledger_path: str) -> None:
        self.ledger_path = Path(ledger_path)
        self.ledger_path.parent.mkdir(parents=True, exist_ok=True)
        self._fail_next = False
        self._delay_ms = 0
        self._lock = threading.Lock()

    def fail_next(self) -> None:
        self._fail_next = True

    def delay_next(self, ms: int) -> None:
        self._delay_ms = ms

    def __call__(self, request: dict) -> dict:
        with self._lock:
            if self._delay_ms:
                import time

                time.sleep(self._delay_ms / 1000)
                self._delay_ms = 0
            call_id = f"fake-{uuid.uuid4().hex[:10]}"
            record = {
                "provider_call_id": call_id,
                "request": request,
                "ok": not self._fail_next,
            }
            if self._fail_next:
                self._fail_next = False
                self._record(record)
                raise RuntimeError("provider_unavailable (fake, controlled failure)")
            result = {
                "analysis": "fake-analysis",
                "request_key": request.get("key"),
                "deterministic": True,
            }
            record["result_sha256_preview"] = json.dumps(result, sort_keys=True)[:48]
            self._record(record)
            return {"provider_call_id": call_id, "result": result}

    def _record(self, record: dict) -> None:
        with open(self.ledger_path, "a", encoding="utf-8") as handle:
            handle.write(json.dumps(record, sort_keys=True, ensure_ascii=False) + "\n")


def ledger_summary(ledger_path: str) -> dict:
    path = Path(ledger_path)
    if not path.exists():
        return {"calls": 0, "ok": 0, "failed": 0}
    calls = [json.loads(line) for line in path.read_text().splitlines() if line.strip()]
    return {
        "calls": len(calls),
        "ok": sum(1 for c in calls if c.get("ok")),
        "failed": sum(1 for c in calls if not c.get("ok")),
    }
