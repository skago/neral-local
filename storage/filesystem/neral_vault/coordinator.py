"""The single mutation coordinator (packet §4.3).

State machine — every arrow is a durable boundary; the bracketed seams are
the D-F01..D-F15 fault points (no-ops in production, only installed by the
POC harness child process):

    acquire writer lock (non-blocking; second writer fails: D-F19)
    validate health / schema / idempotency (D-F18 refusals live here)
    [F01 before_prepare]
    PREPARE journal: temp write [F02 after write] -> sync -> rename -> dirsync
        [F03 after_prepare_sync]
    (provider flow: call provider; result blob; RECEIPT journal state)
    payload blob: temp half [F04] -> full -> sync [F05] -> rename [F06]
        -> parent sync [F07] -> journal BLOB_READY/RECEIPT_READY [F08]
    canonical event append: half line [F09] -> full line [F10] -> fsync
        [F11 after sync]                       <<<< COMMIT POINT
    journal COMMITTED [F12 after committed]
    projection rebuild: temp half [F13] -> rename [F14] -> parent sync
    journal DONE [F15 before done]
    release lock -> response
"""
from __future__ import annotations

import json
import os
import shutil
import uuid
from pathlib import Path
from typing import Any, Callable

from storage.filesystem.neral_vault import blobs, events as events_mod, faults, io_durable, projections
from storage.filesystem.neral_vault.canonical import canonical_bytes, sha256_hex
from storage.filesystem.neral_vault.errors import CorruptionError, IdempotencyConflict, SchemaVersionError
from storage.filesystem.neral_vault.events import HEALTHY, TORN_TAIL, build_event, event_line
from storage.filesystem.neral_vault.vault import Vault

JOURNAL_STATES = ("PREPARE", "BLOB_READY", "RECEIPT_READY", "COMMITTED", "DONE")

UNCOMMITTED_CLEAN_STATES = ("PREPARE", "BLOB_READY", "RECEIPT_READY")


class MutationResult(dict):
    """Append outcome: the event plus journal/projection bookkeeping."""


def _journal_write(decision_dir: Path, mutation_id: str, state: dict) -> None:
    intents = decision_dir / "intents"
    io_durable.atomic_write(intents, f"{mutation_id}.json", canonical_bytes(state), "mutation:journal")


def _journal_path(decision_dir: Path, mutation_id: str) -> Path:
    return decision_dir / "intents" / f"{mutation_id}.json"


def _clean_uncommitted(decision_dir: Path, journal: dict | None) -> None:
    """Remove journal temps, final journals, and orphan blobs for mutations
    that never reached the commit point (D-F02/03/08 cleanup semantics)."""
    intents = decision_dir / "intents"
    for tmp in intents.glob(".*.tmp"):
        tmp.unlink(missing_ok=True)
    if journal is not None:
        _journal_path(decision_dir, journal.get("mutation_id", "")).unlink(missing_ok=True)
    # garbage-collect blobs no event references
    referenced: set[str] = set()
    events_path = decision_dir / "events.jsonl"
    if events_path.exists():
        for line in events_path.read_bytes().splitlines():
            try:
                event = json.loads(line)
            except ValueError:
                continue
            referenced.add(event.get("payload_sha256", ""))
            blob_ref = (event.get("payload") or {})
            if isinstance(blob_ref, dict):
                for key in ("result_sha256", "payload_sha256"):
                    if blob_ref.get(key):
                        referenced.add(blob_ref[key])
    for blob_dir in (decision_dir / "attachments").glob("*"):
        if blob_dir.is_dir() and blob_dir.name not in referenced:
            shutil.rmtree(blob_dir, ignore_errors=True)
    for blob in (decision_dir / "analyses").glob("*.json"):
        if blob.stem not in referenced:
            blob.unlink(missing_ok=True)


def resume(vault: Vault, decision_id: str) -> dict:
    """Roll forward / clean up journals left by a crash.

    - journal whose event hash is present in the canonical log: finish
      projection + DONE (roll forward; no second event, no provider call);
    - uncommitted journal (no event): clean journal + orphan blob
      (D-F02/03/04/05/08), recording the provider-receipt disclosure when
      the provider ledger shows a call without a receipt.
    """
    decision_dir = vault.decision_dir(decision_id)
    report: dict[str, Any] = {"rolled_forward": [], "cleaned": [], "disclosures": []}
    if not decision_dir.exists():
        return report
    view = vault.read_log(decision_id)
    for journal_file in sorted((decision_dir / "intents").glob("*.json")):
        try:
            journal = json.loads(journal_file.read_bytes())
        except (OSError, ValueError):
            journal_file.unlink(missing_ok=True)
            report["cleaned"].append({"mutation_id": journal_file.stem, "reason": "unreadable journal"})
            continue
        event_hash = journal.get("event_sha256")
        committed = any(e.get("event_sha256") == event_hash for e in view.events) if event_hash else False
        if journal.get("state") == "COMMITTED" or committed:
            if view.state == HEALTHY or view.state == TORN_TAIL:
                projections.rebuild_projections(decision_dir, view, decision_id)
            journal["state"] = "DONE"
            _journal_write(decision_dir, journal["mutation_id"], journal)
            journal_file.unlink(missing_ok=True)
            report["rolled_forward"].append({"mutation_id": journal["mutation_id"]})
        else:
            if journal.get("state") == "RECEIPT_READY" and journal.get("receipt"):
                # crash after receipt, before event: commit ONE event from the
                # receipt/blob, no second provider call (§5.5)
                receipt = journal["receipt"]
                blob_path = decision_dir / "analyses" / f"{receipt['result_sha256']}.json"
                if blob_path.exists() and view.state in (HEALTHY, TORN_TAIL):
                    payload = {
                        "kind": "analysis_result",
                        "result_sha256": receipt["result_sha256"],
                        "provider_call_id": receipt["provider_call_id"],
                        "recovered_from_receipt": True,
                    }
                    result = _append_committed_from_recovery(vault, decision_dir, view, journal, payload)
                    report["rolled_forward"].append({
                        "mutation_id": journal["mutation_id"],
                        "via": "receipt", "event_sha256": result.get("event_sha256"),
                    })
                    continue
            if journal.get("provider_called") and not journal.get("receipt"):
                report["disclosures"].append({
                    "mutation_id": journal["mutation_id"],
                    "code": "provider.possibly_charged_result_not_saved",
                    "message": "The provider call may have been charged, but its "
                               "result was not saved. No automatic retry was made.",
                })
            _clean_uncommitted(decision_dir, journal)
            report["cleaned"].append({"mutation_id": journal["mutation_id"]})
    for tmp in (decision_dir / "intents").glob(".*.tmp"):
        tmp.unlink(missing_ok=True)
    return report


def _append_committed_from_recovery(vault: Vault, decision_dir: Path, view, journal: dict, payload: dict) -> dict:
    event = build_event(
        decision_id=journal["decision_id"],
        sequence=view.last_sequence + 1,
        event_type=journal["event_type"],
        payload=payload,
        idempotency_key=journal["idempotency_key"],
        prev_event_sha256=view.last_event_sha256,
        event_id=journal["event_id"],
    )
    io_durable.append_line(decision_dir / "events.jsonl", event_line(event), "mutation:event_append")
    fresh = vault.read_log(journal["decision_id"])
    projections.rebuild_projections(decision_dir, fresh, journal["decision_id"])
    _journal_path(decision_dir, journal["mutation_id"]).unlink(missing_ok=True)
    return event


def append_decision_event(
    vault: Vault,
    decision_id: str,
    event_type: str,
    payload: Any,
    idempotency_key: str | None = None,
    provider_call: Callable[[dict], dict] | None = None,
    hold_lock: float | None = None,
) -> MutationResult:
    """Run the full §4.3 state machine for one mutation.

    ``provider_call`` is the injected provider boundary (fake in the PoC;
    production supplies its own adapter — never a network call inside this
    package). ``hold_lock`` pauses while holding the writer lock (POC
    concurrency scenarios only).
    """
    faults.fire("mutation:before_prepare")
    vault.require_identity()
    if vault.identity["schema_version"] != 1:
        raise SchemaVersionError(
            f"vault schema {vault.identity['schema_version']} requires an upgrade"
        )
    vault.acquire_writer(blocking=False)
    try:
        if hold_lock is not None:
            import time as _time

            _time.sleep(hold_lock)
        decision_dir = vault.ensure_decision(decision_id)
        view = vault.read_log(decision_id)
        if view.state != HEALTHY:
            vault.mark_read_only(decision_id, view.corruption_class or view.state, view.detail)
            raise CorruptionError(view.corruption_class or view.state, view.detail)

        key = idempotency_key or uuid.uuid4().hex
        existing = view.find_by_key(idempotency_key=key)
        if existing is not None:
            if existing["payload_sha256"] == sha256_hex(canonical_bytes(payload)):
                return MutationResult(event=existing, idempotent_replay=True, appended=False)
            raise IdempotencyConflict(
                "duplicate_conflict",
                f"idempotency key {key} already bound to a different payload",
            )

        mutation_id = uuid.uuid4().hex
        event_id = uuid.uuid4().hex
        journal: dict[str, Any] = {
            "schema_version": 1,
            "mutation_id": mutation_id,
            "decision_id": decision_id,
            "event_id": event_id,
            "idempotency_key": key,
            "event_type": event_type,
            "state": "PREPARE",
            "provider_called": False,
        }

        # --- PREPARE journal (staged: write [F02] -> sync -> rename) -----
        intents = decision_dir / "intents"
        tmp = io_durable.write_temp(intents, f"{mutation_id}.json", canonical_bytes(journal),
                                    "mutation:journal_prepare")
        faults.fire("mutation:after_prepare_write")
        io_durable.sync_temp(tmp, "mutation:journal_prepare")
        io_durable.commit_temp(tmp, _journal_path(decision_dir, mutation_id), "mutation:journal_prepare")
        faults.fire("mutation:after_prepare_sync")

        # --- provider boundary (§5.5): durable entry, call, blob, receipt ---
        if provider_call is not None:
            # CD-P0-D-RCA-01 root-cause fix: persist the possibly-chargeable
            # boundary BEFORE entering the provider call, so any crash after
            # the call (and before the receipt is durable) still leaves a
            # journal from which resume() can emit the conservative
            # "possibly charged and result not saved" disclosure. provider_called
            # here means: "the possibly-chargeable provider boundary has been
            # entered; recovery must disclose conservatively."
            journal["provider_called"] = True
            _journal_write(decision_dir, mutation_id, journal)
            receipt_raw = provider_call({"decision_id": decision_id, "type": event_type, "key": key})
            journal["provider_call_id"] = receipt_raw.get("provider_call_id")
            result_bytes = canonical_bytes(receipt_raw["result"])
            digest = sha256_hex(result_bytes)
            analyses = decision_dir / "analyses"
            blob_tmp = blobs.stage_blob(analyses, f"{digest}.json", result_bytes)
            blobs.io_durable_commit_with_seams(blob_tmp, analyses / f"{digest}.json")
            journal["receipt"] = {
                "provider_call_id": receipt_raw.get("provider_call_id"),
                "result_sha256": digest,
                "result_path": f"analyses/{digest}.json",
            }
            journal["state"] = "RECEIPT_READY"
            _journal_write(decision_dir, mutation_id, journal)
            payload = {
                "kind": "analysis_result",
                "result_sha256": digest,
                "provider_call_id": receipt_raw.get("provider_call_id"),
            }
        else:
            payload_bytes = canonical_bytes(payload)
            digest = sha256_hex(payload_bytes)
            attachments = decision_dir / "attachments" / digest
            blob_tmp = blobs.stage_blob(attachments, "payload.json", payload_bytes)
            blobs.io_durable_commit_with_seams(blob_tmp, attachments / "payload.json")
            journal["blob"] = {"sha256": digest, "path": f"attachments/{digest}/payload.json"}
            journal["state"] = "BLOB_READY"
            _journal_write(decision_dir, mutation_id, journal)
        faults.fire("mutation:after_blob_ready")

        # --- canonical append (COMMIT POINT) ------------------------------
        event = build_event(
            decision_id=decision_id,
            sequence=view.last_sequence + 1,
            event_type=event_type,
            payload=payload,
            idempotency_key=key,
            prev_event_sha256=view.last_event_sha256,
            event_id=event_id,
        )
        journal["event_sha256"] = event["event_sha256"]
        io_durable.append_line(
            decision_dir / "events.jsonl", event_line(event), "mutation:event_append",
            half_seam="mutation:event_line_half", full_seam="mutation:after_event_write",
        )
        faults.fire("mutation:after_event_sync")

        journal["state"] = "COMMITTED"
        _journal_write(decision_dir, mutation_id, journal)
        faults.fire("mutation:after_committed")

        fresh = vault.read_log(decision_id)
        projections.rebuild_projections(decision_dir, fresh, decision_id)

        faults.fire("mutation:before_done")
        journal["state"] = "DONE"
        _journal_write(decision_dir, mutation_id, journal)
        _journal_path(decision_dir, mutation_id).unlink(missing_ok=True)

        return MutationResult(event=event, idempotent_replay=False, appended=True)
    finally:
        vault.release_writer()
