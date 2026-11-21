"""Event envelope model, canonical hash chain, and log classification.

Envelope fields are exactly the packet §5.2 set. ``event_sha256`` is SHA-256
of the canonical JSON of the event WITHOUT that field. Sequence starts at 1;
``prev_event_sha256`` is ``None`` for sequence 1 and the previous event hash
otherwise. Event and idempotency identities are unique per Decision; reads
and writes both validate schema and chain.
"""
from __future__ import annotations

import json
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

from storage.filesystem.neral_vault.canonical import canonical_bytes, sha256_hex

EVENT_SCHEMA_VERSION = 1

ENVELOPE_FIELDS = (
    "schema_version", "event_id", "decision_id", "sequence", "type",
    "occurred_at", "idempotency_key", "payload", "payload_length",
    "payload_sha256", "prev_event_sha256", "event_sha256",
)


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


def build_event(decision_id: str, sequence: int, event_type: str, payload: Any,
                idempotency_key: str, prev_event_sha256: str | None,
                event_id: str | None = None, occurred_at: str | None = None) -> dict:
    if sequence < 1:
        raise ValueError("sequence starts at 1")
    payload_bytes = canonical_bytes(payload)
    event: dict[str, Any] = {
        "schema_version": EVENT_SCHEMA_VERSION,
        "event_id": event_id or uuid.uuid4().hex,
        "decision_id": decision_id,
        "sequence": sequence,
        "type": event_type,
        "occurred_at": occurred_at or utc_now(),
        "idempotency_key": idempotency_key,
        "payload": payload,
        "payload_length": len(payload_bytes),
        "payload_sha256": sha256_hex(payload_bytes),
        "prev_event_sha256": prev_event_sha256,
    }
    event["event_sha256"] = sha256_hex(canonical_bytes(event))
    return event


def event_hash(event: dict) -> str:
    body = {k: v for k, v in event.items() if k != "event_sha256"}
    return sha256_hex(canonical_bytes(body))


def event_line(event: dict) -> bytes:
    from storage.filesystem.neral_vault.canonical import canonical_line

    return canonical_line(event)


# --- log classification -------------------------------------------------

HEALTHY = "healthy"
TORN_TAIL = "torn_tail"
READ_ONLY = "read_only"

READ_ONLY_CLASSES = (
    "middle_line_invalid_json",
    "checksum_mismatch",
    "final_line_checksum_mismatch",
    "sequence_gap",
    "chain_mismatch",
    "duplicate_conflict",
    "unterminated_valid_json",
    "envelope_invalid",
    "unknown_schema_version",
)


@dataclass
class LogView:
    state: str = HEALTHY
    corruption_class: str | None = None
    detail: str = ""
    events: list[dict] = field(default_factory=list)
    raw_complete_bytes: bytes = b""
    torn_offset: int | None = None
    torn_bytes: bytes = b""

    @property
    def last_sequence(self) -> int:
        return self.events[-1]["sequence"] if self.events else 0

    @property
    def last_event_sha256(self) -> str | None:
        return self.events[-1]["event_sha256"] if self.events else None

    def find_by_key(self, idempotency_key: str | None = None, event_id: str | None = None) -> dict | None:
        for event in self.events:
            if idempotency_key is not None and event.get("idempotency_key") == idempotency_key:
                return event
            if event_id is not None and event.get("event_id") == event_id:
                return event
        return None


def _validate_complete_lines(complete: list[bytes]) -> tuple[list[dict], str | None, str]:
    events: list[dict] = []
    prev_hash: str | None = None
    expected_seq = 1
    seen_event_ids: set[str] = set()
    seen_keys: dict[str, str] = {}
    for index, raw in enumerate(complete):
        line_number = index + 1
        try:
            event = json.loads(raw.decode("utf-8"))
        except (ValueError, UnicodeDecodeError) as exc:
            return events, "middle_line_invalid_json", f"line {line_number}: {exc}"
        if not isinstance(event, dict) or any(k not in event for k in ENVELOPE_FIELDS):
            return events, "envelope_invalid", f"line {line_number}: missing envelope fields"
        if event.get("schema_version") != EVENT_SCHEMA_VERSION:
            return events, "unknown_schema_version", f"line {line_number}: schema {event.get('schema_version')}"
        if event_hash(event) != event["event_sha256"]:
            klass = "final_line_checksum_mismatch" if line_number == len(complete) else "checksum_mismatch"
            return events, klass, f"line {line_number}: event_sha256 mismatch"
        if event["sequence"] != expected_seq:
            return events, "sequence_gap", f"line {line_number}: expected sequence {expected_seq}"
        if event["prev_event_sha256"] != prev_hash:
            return events, "chain_mismatch", f"line {line_number}: prev hash mismatch"
        if event["event_id"] in seen_event_ids:
            return events, "duplicate_conflict", f"line {line_number}: duplicate event_id"
        prior_payload = seen_keys.get(event["idempotency_key"])
        if prior_payload is not None and prior_payload != event["payload_sha256"]:
            return events, "duplicate_conflict", f"line {line_number}: idempotency key conflict"
        seen_event_ids.add(event["event_id"])
        seen_keys[event["idempotency_key"]] = event["payload_sha256"]
        expected_seq += 1
        prev_hash = event["event_sha256"]
        events.append(event)
    return events, None, ""


def parse_log(data: bytes) -> LogView:
    view = LogView()
    if not data:
        return view
    segments = data.split(b"\n")
    trailing = segments[-1]
    complete = segments[:-1]
    if trailing == b"":
        # healthy end: the complete region is the whole log, final "\n" included
        complete_bytes_end = len(data)
    else:
        # torn tail: everything before the tail, INCLUDING the last complete
        # line's terminating "\n" (the separator before the torn bytes)
        complete_bytes_end = len(data) - len(trailing)
    events, corruption_class, detail = _validate_complete_lines(complete)
    view.events = events
    view.raw_complete_bytes = data[:complete_bytes_end]
    if corruption_class:
        view.state = READ_ONLY
        view.corruption_class = corruption_class
        view.detail = detail
        return view
    if trailing != b"":
        try:
            json.loads(trailing.decode("utf-8"))
            view.state = READ_ONLY
            view.corruption_class = "unterminated_valid_json"
            view.detail = "final line parses but is not newline-terminated"
        except (ValueError, UnicodeDecodeError):
            view.state = TORN_TAIL
            view.torn_offset = complete_bytes_end
            view.torn_bytes = trailing
    return view
