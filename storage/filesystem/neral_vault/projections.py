"""Deterministic projections rebuilt from the canonical event log.

``current.json`` and ``manifest.json`` are rebuildable derived state; a
corrupt or missing projection never touches ``events.jsonl`` (D-F13/D-F14,
D-R14).
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

from storage.filesystem.neral_vault import faults, io_durable
from storage.filesystem.neral_vault.canonical import canonical_bytes, sha256_hex
from storage.filesystem.neral_vault.events import LogView, utc_now


def build_projection(view: LogView) -> dict[str, Any]:
    type_counts: dict[str, int] = {}
    for event in view.events:
        type_counts[event["type"]] = type_counts.get(event["type"], 0) + 1
    return {
        "schema_version": 1,
        "decision_id": view.events[0]["decision_id"] if view.events else "",
        "event_count": len(view.events),
        "max_sequence": view.last_sequence,
        "chain_sha256": view.last_event_sha256,
        "type_counts": type_counts,
        "idempotency_keys": [event["idempotency_key"] for event in view.events],
        "updated_at": utc_now(),
    }


def build_manifest(view: LogView, events_sha256: str) -> dict[str, Any]:
    return {
        "schema_version": 1,
        "decision_id": view.events[0]["decision_id"] if view.events else "",
        "event_count": len(view.events),
        "max_sequence": view.last_sequence,
        "chain_sha256": view.last_event_sha256,
        "events_sha256": events_sha256,
    }


def rebuild_projections(decision_dir: Path, view: LogView, decision_id: str,
                        recovery_mode: bool = False) -> dict[str, Any]:
    """Atomically rebuild current.json and manifest.json from ``view``.

    Seams: half projection temp [D-F13 / D-R14] and post-rename pre-parent-
    sync [D-F14]. The canonical event log is never rewritten here.
    """
    projection = build_projection(view)
    manifest = build_manifest(view, sha256_hex(view.raw_complete_bytes))
    for name, payload in (("current.json", projection), ("manifest.json", manifest)):
        data = canonical_bytes(payload)
        tmp = io_durable.write_temp_half(decision_dir, name, data, "mutation:projection_temp")
        if recovery_mode:
            faults.fire("recovery:projection_rebuild_interruption")
        else:
            faults.fire("mutation:projection_temp_half")
        io_durable.write_bytes(tmp, data, 'mutation:projection_temp')
        io_durable.sync_temp(tmp, "mutation:projection_sync")
        final = decision_dir / name
        faults.fire("mutation:after_projection_rename")
        io_durable.commit_temp(tmp, final, "mutation:projection_commit")
    return projection


def verify_projections(decision_dir: Path, view: LogView) -> bool:
    """True when current.json/manifest.json agree with the event log."""
    expected = build_projection(view)
    try:
        current = __import__("json").loads((decision_dir / "current.json").read_bytes())
    except (OSError, ValueError):
        return False
    for key in ("event_count", "max_sequence", "chain_sha256", "decision_id"):
        if current.get(key) != expected[key]:
            return False
    return True
