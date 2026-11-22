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
        return [_summary(v) for v in sorted(_THREADS.values(), key=lambda x: x["updated_at"], reverse=True)]


def _summary(thread: dict[str, Any]) -> dict[str, Any]:
    view = copy.deepcopy(thread)
    view["lifecycle_stage"] = thread["phase"]
    view["outcome_state"] = "recorded" if thread["phase"] in {"outcome_recorded", "review_ready"} else (
        "waiting" if thread["phase"] == "decided" else "none"
    )
    view["analysis_status"] = "ready" if thread.get("analysis") else "idle"
    view["ai_usage_policy"] = "DEFAULT"
    view["archived"] = False
    view["consumer_status"] = thread["phase"]
    view["title"] = thread["title"]
    view["title_preview"] = thread.get("title_preview") or ""
    if thread.get("decision"):
        view["final_decision"] = thread["decision"].get("final_decision") or thread["decision"].get("choice")
        view["decision_note"] = thread["decision"].get("note")
    return view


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
        return _summary(thread)


def get(thread_id: str) -> dict[str, Any] | None:
    with _LOCK:
        value = _THREADS.get(thread_id)
        return _summary(value) if value else None


def transition(thread_id: str, action: str, payload: dict[str, Any] | None = None) -> dict[str, Any] | None:
    payload = payload or {}
    with _LOCK:
        thread = _THREADS.get(thread_id)
        if thread is None:
            return None
        phase = thread["phase"]
        if action == "submit" and phase == "draft":
            thread["phase"] = "submitted"
        elif action in {"analysis", "analysis/run"} and phase == "submitted":
            thread["phase"] = "analysis_ready"
            thread["analysis"] = {
                "summary": "Clarify the trade-off, choose one reversible next step, and review the result.",
                "recommendation": "Start with the smallest reversible experiment.",
            }
        elif action == "decision" and phase == "analysis_ready":
            thread["phase"] = "decided"
            choice = payload.get("final_decision") or payload.get("choice") or payload.get("decision_text") or payload.get("chosen_option") or payload.get("decision") or ""
            thread["decision"] = {"choice": str(choice), "final_decision": str(choice), "note": payload.get("decision_note")}
        elif action == "outcome" and phase == "decided":
            thread["phase"] = "decided"
            summary = payload.get("summary") or payload.get("actual_outcome") or payload.get("fact") or payload.get("outcome_fact") or payload.get("outcome") or ""
            thread["outcome"] = {"summary": str(summary), "fact": str(summary), "review_eligible": True}
        elif action in {"review", "outcome/review"} and phase == "decided":
            thread["phase"] = "decided"
            review = {
                "summary": "Review recorded locally. The next experiment can build on this outcome.",
                "verified": [], "differed": [], "new_information": [], "new_choices": [],
                "new_outcomes": [], "future": [], "review_available": True,
            }
            thread["review"] = review
            if thread.get("outcome") is not None:
                thread["outcome"]["review"] = review
                thread["outcome"]["review_available"] = True
                thread["outcome"]["review_eligible"] = True
        else:
            return None
        thread["updated_at"] = _now()
        return _summary(thread)

def resume(thread_id: str) -> dict[str, Any] | None:
    t = get(thread_id)
    if not t:
        return None
    return {
        "thread_id": t["thread_id"],
        "lifecycle_stage": t["lifecycle_stage"],
        "analysis": {"status": t.get("analysis_status", "idle"), "stale": False, "retry_available": False},
        "clarification_remaining": 0,
        "has_decision": bool(t.get("decision")),
        "has_outcome": bool(t.get("outcome")),
        "outcome_state": t.get("outcome_state", "none"),
        "is_paused": False,
        "next_required_action": "record_decision" if t["phase"] == "analysis_ready" else "review_outcome",
    }
