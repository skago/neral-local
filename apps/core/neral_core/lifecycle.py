"""Core lifecycle state machine and drain coordinator (packet §5.5/§5.7).

    ABSENT -> STARTING -> RUNTIME_LOCKED -> VAULT_LOCKED -> RECOVERING_D
           -> LISTENING_LOOPBACK -> READY -> BOOTSTRAP_CREATED -> OPENED/RUNNING
    RUNNING -> BARRIER_BACKUP/BARRIER_EXPORT -> RUNNING
    RUNNING/OPENED/READY -- first SIGINT/SIGTERM --> DRAINING
    DRAINING -> CHECKPOINTED -> STOPPING -> STOPPED
    DRAINING -- second signal --> FORCED_EXIT
    RUNNING -- SIGKILL/crash --> process gone; next STARTING -> RECOVERING_D
"""
from __future__ import annotations

import time
from typing import Callable

from packages.contracts import runtime_contracts as rc


class LifecycleError(RuntimeError):
    pass


class Lifecycle:
    def __init__(self, instance_id: str, trace_sink: Callable[[dict], None]) -> None:
        self.instance_id = instance_id
        self.state = "ABSENT"
        self._sink = trace_sink
        self.in_flight = 0
        self.signal_count = 0
        self.last_signal: str | None = None

    def transition(self, new_state: str, reason: str) -> None:
        pair = (self.state, new_state)
        if new_state not in rc.CORE_STATES:
            raise LifecycleError(f"unknown state {new_state}")
        if pair not in rc.ALLOWED_TRANSITIONS:
            raise LifecycleError(f"illegal transition {self.state} -> {new_state}")
        prior = self.state
        self.state = new_state
        self._sink({
            "ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "instance_id": self.instance_id,
            "prior": prior,
            "current": new_state,
            "reason": reason,
            "in_flight": self.in_flight,
        })

    def note_signal(self, name: str) -> None:
        self.signal_count += 1
        self.last_signal = name
