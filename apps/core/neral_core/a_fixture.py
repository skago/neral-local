"""POC-only scripted A fixture.

This state machine is intentionally in-memory and synthetic. It is consumed
through the same production-shaped routes the later Vault-backed API will use.
It must be moved behind a PoC adapter before any promotion; it is not a
persistence or provider implementation.
"""
from __future__ import annotations

import copy
import threading
import time
import uuid
from typing import Any

_LOCK = threading.RLock()
_THREADS: dict[str, dict[str, Any]] = {}


def _now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def reset() -> None:
    with _LOCK:
        _THREADS.clear()


def list_threads() -> list[dict[str, Any]]:
    with _LOCK:
        return [copy.deepcopy(v) for v in sorted(_THREADS.values(), key=lambda x: x["updated_at"], reverse=True)]


def create(title: str, problem: str) -> dict[str, Any]:
    with _LOCK:
        thread_id = uuid.uuid4().hex
        thread = {
            "thread_id": thread_id,
            "title": title.strip() or "Untitled Decision",
            "title_preview": (problem.strip() or title.strip())[:120],
            "problem": problem.strip(),
            "phase": "draft",
            "updated_at": _now(),
            "analysis": None,
            "decision": None,
            "outcome": None,
            "review": None,
        }
        _THREADS[thread_id] = thread
        return copy.deepcopy(thread)


def get(thread_id: str) -> dict[str, Any] | None:
    with _LOCK:
        value = _THREADS.get(thread_id)
        return copy.deepcopy(value) if value else None


def transition(thread_id: str, action: str, payload: dict[str, Any] | None = None) -> dict[str, Any] | None:
    payload = payload or {}
    with _LOCK:
        thread = _THREADS.get(thread_id)
        if thread is None:
            return None
        phase = thread["phase"]
        if action == "submit" and phase == "draft":
            thread["phase"] = "submitted"
        elif action == "analysis" and phase == "submitted":
            thread["phase"] = "analysis_ready"
            thread["analysis"] = {
                "summary": "Clarify the trade-off, choose one reversible next step, and review the result.",
                "recommendation": "Start with the smallest reversible experiment.",
            }
        elif action == "decision" and phase == "analysis_ready":
            thread["phase"] = "decided"
            thread["decision"] = {"choice": str(payload.get("choice") or "")}
        elif action == "outcome" and phase == "decided":
            thread["phase"] = "outcome_recorded"
            thread["outcome"] = {"summary": str(payload.get("summary") or ""), "review_eligible": True}
        elif action == "review" and phase == "outcome_recorded":
            thread["phase"] = "review_ready"
            thread["review"] = {"summary": "Review recorded locally. The next experiment can build on this outcome."}
        else:
            return None
        thread["updated_at"] = _now()
        return copy.deepcopy(thread)
