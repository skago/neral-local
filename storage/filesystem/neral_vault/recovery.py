"""Torn-tail recovery and activation state machine (packet §4.4, §5.3).

Only a final UNTERMINATED INVALID-JSON tail may use this flow. Any other
damage (middle line, terminated checksum failure, sequence gap, unknown
schema, conflicting duplicate) enters the read-only recovery state instead.

    detect final unterminated invalid JSON only
      -> acquire recovery lock; reject new mutations; freeze writer; hash original
         [R01 freeze_before_original_copy]
      -> durable byte-identical original copy
         (half copy [R02] -> full [R03] -> sync [R04 copy_synced_before_prefix])
      -> build + validate complete prefix
         (half temp [R05] -> synced [R06 before validation] -> validated
          [R07 prefix_valid_before_rename] -> rename [R08 -> dir sync])
      -> PREPARED activation marker (half [R09] -> renamed [R10 -> parent sync])
      -> atomic replace canonical [R11 -> parent sync -> R12]
      -> REPLACED / ACTIVATED marker [R13 before projection rebuild]
      -> projection rebuild [R14 interruption seam]
      -> DONE
"""
from __future__ import annotations

import json
import uuid
from pathlib import Path
from typing import Any

from storage.filesystem.neral_vault import faults, io_durable, projections


def phase_hint(module: str) -> str:
    return 'mutation' if module == 'blobs' else 'mutation'
from storage.filesystem.neral_vault.canonical import canonical_bytes, sha256_hex
from storage.filesystem.neral_vault.errors import CorruptionError, LockError
from storage.filesystem.neral_vault.events import HEALTHY, READ_ONLY, TORN_TAIL, utc_now
from storage.filesystem.neral_vault.vault import Vault

ACTIVATION_STATES = ("PREPARED", "REPLACED", "ACTIVATED", "DONE")


class ActivationLock:
    """Decision-scoped recovery lock: while held, new mutations for this
    decision are refused (read-only window)."""

    def __init__(self, decision_dir: Path) -> None:
        self.path = decision_dir / "recovery" / "activation.lock"
        self._fd = None

    def __enter__(self) -> "ActivationLock":
        import fcntl
        import os

        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._fd = os.open(self.path, os.O_RDWR | os.O_CREAT, 0o644)
        try:
            fcntl.flock(self._fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            import os as _os

            _os.close(self._fd)
            self._fd = None
            raise LockError("recovery already in progress")
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        if self._fd is not None:
            import fcntl
            import os

            fcntl.flock(self._fd, fcntl.LOCK_UN)
            os.close(self._fd)
            self._fd = None


def _write_marker(recovery_dir: Path, marker: dict) -> Path:
    """PREPARED/REPLACED/ACTIVATED/DONE marker with the R09/R10 seams."""
    import os

    data = canonical_bytes(marker)
    tmp = io_durable.write_temp_half(recovery_dir, "activation.json", data, "recovery:marker")
    faults.fire("recovery:marker_half")
    io_durable.write_bytes(tmp, data, 'recovery:marker')
    io_durable.sync_temp(tmp, "recovery:marker")
    final = recovery_dir / "activation.json"
    os.replace(tmp, final)
    faults.fire("recovery:marker_rename_before_parent_sync")
    io_durable.fsync_dir(recovery_dir)
    return final


def _read_marker(recovery_dir: Path) -> dict | None:
    path = recovery_dir / "activation.json"
    if not path.exists():
        return None
    try:
        marker = json.loads(path.read_bytes())
    except (OSError, ValueError):
        return None
    return marker if marker.get("state") in ACTIVATION_STATES else None


def classify_or_recover(vault: Vault, decision_id: str) -> dict[str, Any]:
    """Classify the canonical log; run torn-tail activation when applicable.

    Returns the recovery report. Non-tail damage raises/records read-only
    corruption instead of touching the canonical log.
    """
    decision_dir = vault.decision_dir(decision_id)
    view = vault.read_log(decision_id)
    if view.state == HEALTHY:
        return {"decision_id": decision_id, "state": "healthy", "action": "none"}
    if view.state == READ_ONLY:
        vault.mark_read_only(decision_id, view.corruption_class or "read_only", view.detail)
        return {
            "decision_id": decision_id,
            "state": "read_only",
            "corruption_class": view.corruption_class,
            "detail": view.detail,
            "action": "refuse_writes",
        }
    return _activate(vault, decision_id, decision_dir, view)


def _activate(vault: Vault, decision_id: str, decision_dir: Path, view) -> dict[str, Any]:
    report: dict[str, Any] = {
        "schema_version": 1,
        "decision_id": decision_id,
        "recovery_id": None,
        "transitions": [],
        "original_sha256": None,
        "original_size": None,
        "prefix_sha256": None,
        "prefix_last_sequence": view.last_sequence,
        "prefix_last_event_sha256": view.last_event_sha256,
        "torn_offset": view.torn_offset,
        "torn_bytes": len(view.torn_bytes),
        "tool_version": "neral-vault-recovery/1",
    }

    with ActivationLock(decision_dir):
        events_path = decision_dir / "events.jsonl"
        original = events_path.read_bytes()
        original_hash = sha256_hex(original)
        report["original_sha256"] = original_hash
        report["original_size"] = len(original)

        recovery_id = f"rec-{uuid.uuid4().hex[:12]}"
        report["recovery_id"] = recovery_id
        recovery_dir = decision_dir / "recovery" / recovery_id
        recovery_dir.mkdir(parents=True, exist_ok=True)

        # -- durable byte-identical original copy -----------------------
        faults.fire("recovery:freeze_before_original_copy")
        original_final = recovery_dir / "events.original.jsonl"
        tmp = io_durable.write_temp_half(recovery_dir, "events.original.jsonl", original,
                                         "recovery:original_copy")
        faults.fire("recovery:during_original_copy")
        io_durable.write_bytes(tmp, original, 'recovery:original_copy')
        faults.fire("recovery:copy_complete_before_sync")
        io_durable.sync_temp(tmp, "recovery:original_copy")
        faults.fire("recovery:copy_synced_before_prefix")
        io_durable.commit_temp(tmp, original_final, "recovery:original_copy")
        copied_hash = sha256_hex(original_final.read_bytes())
        if copied_hash != original_hash:
            raise CorruptionError("recovery_copy_mismatch", "original copy is not byte-identical")

        # -- validated prefix ---------------------------------------------
        prefix_bytes = view.raw_complete_bytes
        prefix_final = recovery_dir / "events.prefix.jsonl"
        tmp = io_durable.write_temp_half(recovery_dir, "events.prefix.jsonl", prefix_bytes,
                                         "recovery:prefix")
        faults.fire("recovery:prefix_half_temp")
        io_durable.write_bytes(tmp, prefix_bytes, 'recovery:prefix')
        io_durable.sync_temp(tmp, "recovery:prefix")
        faults.fire("recovery:prefix_synced_before_validation")
        # validate the prefix bytes NOW: a failed validation must never rename
        from storage.filesystem.neral_vault.events import parse_log

        prefix_view = parse_log(prefix_bytes)
        if prefix_view.state != HEALTHY:
            vault.mark_read_only(decision_id, prefix_view.corruption_class or "prefix_invalid",
                                 prefix_view.detail)
            report["state"] = "read_only"
            report["action"] = "prefix_validation_failed"
            _write_report(recovery_dir, report)
            return report
        faults.fire("recovery:prefix_valid_before_rename")
        import os

        os.replace(tmp, prefix_final)
        faults.fire("recovery:prefix_rename_before_dir_sync")
        io_durable.fsync_dir(recovery_dir)
        report["prefix_sha256"] = sha256_hex(prefix_bytes)

        # -- PREPARED marker ------------------------------------------------
        marker = {
            "schema_version": 1,
            "recovery_id": recovery_id,
            "decision_id": decision_id,
            "state": "PREPARED",
            "original_sha256": original_hash,
            "original_size": len(original),
            "prefix_sha256": report["prefix_sha256"],
            "prefix_last_sequence": view.last_sequence,
            "prefix_last_event_sha256": view.last_event_sha256,
            "torn_offset": view.torn_offset,
            "torn_bytes": len(view.torn_bytes),
            "tool_version": report["tool_version"],
            "created_at": utc_now(),
        }
        _write_marker(recovery_dir, marker)
        report["transitions"].append("PREPARED")

        # -- atomic canonical replacement ------------------------------------
        import os

        os.replace(prefix_final, events_path)
        faults.fire("recovery:canonical_replace_before_parent_sync")
        io_durable.fsync_dir(decision_dir)
        faults.fire("recovery:canonical_parent_sync_before_replaced")

        marker["state"] = "REPLACED"
        _write_marker(recovery_dir, marker)
        report["transitions"].append("REPLACED")

        marker["state"] = "ACTIVATED"
        _write_marker(recovery_dir, marker)
        report["transitions"].append("ACTIVATED")

        faults.fire("recovery:activated_before_projection_rebuild")
        fresh = vault.read_log(decision_id)
        projections.rebuild_projections(decision_dir, fresh, decision_id, recovery_mode=True)
        report["projection"] = "rebuilt"

        marker["state"] = "DONE"
        marker["completed_at"] = utc_now()
        _write_marker(recovery_dir, marker)
        report["transitions"].append("DONE")
        report["state"] = "activated"
        report["action"] = "canonical_replaced_with_validated_prefix"
        _write_report(recovery_dir, report)
        return report


def _write_report(recovery_dir: Path, report: dict) -> None:
    io_durable.atomic_write(recovery_dir, "recovery-report.json", canonical_bytes(report),
                            "recovery:report")
