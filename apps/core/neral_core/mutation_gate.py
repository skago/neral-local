"""Single mutation-admission gate owning backup/export barriers (§5.8)."""
from __future__ import annotations

import threading
import time
from typing import Callable


class AdmissionClosed(RuntimeError):
    def __init__(self, reason: str) -> None:
        self.reason = reason
        super().__init__(reason)


class MutationGate:
    def __init__(self, trace: Callable[[str, dict], None]) -> None:
        self._lock = threading.Lock()
        self._admission_open = True
        self._in_flight = 0
        self._barrier: str | None = None
        self._rejected = 0
        self._trace = trace

    def admit(self) -> "Admission":
        with self._lock:
            if not self._admission_open:
                self._rejected += 1
                reason = self._barrier or "shutting_down"
                raise AdmissionClosed(reason)
            self._in_flight += 1
        return Admission(self)

    @property
    def in_flight(self) -> int:
        with self._lock:
            return self._in_flight

    @property
    def rejected(self) -> int:
        with self._lock:
            return self._rejected

    def close_admission(self, reason: str) -> None:
        with self._lock:
            self._admission_open = False
            self._barrier = reason

    def open_admission(self) -> None:
        with self._lock:
            self._admission_open = True
            self._barrier = None

    def drain(self, timeout_s: float) -> bool:
        deadline = time.monotonic() + timeout_s
        while time.monotonic() < deadline:
            with self._lock:
                if self._in_flight == 0:
                    return True
            time.sleep(0.02)
        with self._lock:
            return self._in_flight == 0

    def _release(self) -> None:
        with self._lock:
            self._in_flight = max(0, self._in_flight - 1)


class Admission:
    def __init__(self, gate: MutationGate) -> None:
        self._gate = gate
        self._released = False

    def release(self) -> None:
        if not self._released:
            self._released = True
            self._gate._release()

    def __enter__(self) -> "Admission":
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        self.release()
