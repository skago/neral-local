"""Focused deterministic Vault tests (LOCAL-P0-D).

Crash-child/ENOSPC/detach coverage lives in the POC matrix runner; these
tests pin the storage contracts themselves.
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from storage.filesystem.neral_vault import blobs, io_durable, projections
from storage.filesystem.neral_vault.canonical import canonical_bytes, sha256_hex
from storage.filesystem.neral_vault.coordinator import append_decision_event, resume
from storage.filesystem.neral_vault.errors import (
    BackupDrainTimeout,
    CorruptionError,
    IdempotencyConflict,
    LockError,
    SchemaVersionError,
)
from storage.filesystem.neral_vault.events import (
    HEALTHY,
    READ_ONLY,
    TORN_TAIL,
    build_event,
    event_hash,
    parse_log,
)
from storage.filesystem.neral_vault.recovery import classify_or_recover
from storage.filesystem.neral_vault.backup import backup, restore, validate_backup, choose_after_interruption
from storage.filesystem.neral_vault.vault import Vault


@pytest.fixture()
def vault(tmp_path: Path) -> Vault:
    return Vault.create(tmp_path)


def test_canonical_json_is_sorted_and_compact() -> None:
    data = canonical_bytes({"b": 1, "a": {"z": 2, "y": 3}})
    assert data == b'{"a":{"y":3,"z":2},"b":1}'


def test_event_envelope_fields_and_hash_chain() -> None:
    e1 = build_event("d1", 1, "note", {"x": 1}, "k1", None, event_id="e1")
    e2 = build_event("d1", 2, "note", {"x": 2}, "k2", e1["event_sha256"], event_id="e2")
    assert e1["prev_event_sha256"] is None
    assert e2["prev_event_sha256"] == e1["event_sha256"]
    assert e1["payload_length"] == len(canonical_bytes({"x": 1}))
    assert event_hash(e1) == e1["event_sha256"]
    assert sha256_hex(canonical_bytes({"x": 1})) == e1["payload_sha256"]


def test_parse_log_healthy_and_line_counts(vault: Vault) -> None:
    append_decision_event(vault, "d", "t", {"n": 1}, idempotency_key="a")
    append_decision_event(vault, "d", "t", {"n": 2}, idempotency_key="b")
    view = vault.read_log("d")
    assert view.state == HEALTHY and len(view.events) == 2
    assert view.raw_complete_bytes.endswith(b"\n")


def test_parse_log_torn_tail_only_when_final_line_invalid(vault: Vault) -> None:
    append_decision_event(vault, "d", "t", {}, idempotency_key="a")
    data = vault.events_path("d").read_bytes()
    torn = parse_log(data + b'{"partial": tru')
    assert torn.state == TORN_TAIL and torn.events and torn.torn_bytes == b'{"partial": tru'
    unterminated_valid = parse_log(data + b'{"orphan": true}')
    assert unterminated_valid.state == READ_ONLY
    assert unterminated_valid.corruption_class == "unterminated_valid_json"


def test_middle_line_damage_is_read_only(vault: Vault) -> None:
    append_decision_event(vault, "d", "t", {}, idempotency_key="a")
    append_decision_event(vault, "d", "t", {}, idempotency_key="b")
    data = vault.events_path("d").read_bytes().splitlines()
    data[0] = data[0][:5] + b"x" + data[0][6:]
    view = parse_log(b"\n".join(data) + b"\n")
    assert view.state == READ_ONLY and view.corruption_class in (
        "checksum_mismatch", "middle_line_invalid_json", "envelope_invalid",
    )


def test_final_line_with_newline_bad_checksum_is_read_only(vault: Vault) -> None:
    append_decision_event(vault, "d", "t", {}, idempotency_key="a")
    lines = vault.events_path("d").read_bytes().splitlines()
    event = json.loads(lines[0])
    event["event_sha256"] = "0" * 64
    lines[0] = json.dumps(event, sort_keys=True, separators=(",", ":")).encode()
    view = parse_log(b"\n".join(lines) + b"\n")
    assert view.state == READ_ONLY and view.corruption_class == "final_line_checksum_mismatch"


def test_sequence_gap_is_read_only(vault: Vault) -> None:
    e1 = build_event("d", 1, "t", {}, "a", None)
    e3 = build_event("d", 3, "t", {}, "c", e1["event_sha256"])
    from storage.filesystem.neral_vault.canonical import canonical_line

    view = parse_log(canonical_line(e1) + canonical_line(e3))
    assert view.state == READ_ONLY and view.corruption_class == "sequence_gap"


def test_conflicting_duplicate_is_read_only() -> None:
    e1 = build_event("d", 1, "t", {"v": 1}, "same-key", None)
    e2 = build_event("d", 2, "t", {"v": 2}, "same-key", e1["event_sha256"])
    from storage.filesystem.neral_vault.canonical import canonical_line

    view = parse_log(canonical_line(e1) + canonical_line(e2))
    assert view.state == READ_ONLY and view.corruption_class == "duplicate_conflict"


def test_unknown_schema_version_refuses_write(vault: Vault) -> None:
    vault.identity["schema_version"] = 99
    with pytest.raises(SchemaVersionError):
        append_decision_event(vault, "d", "t", {}, idempotency_key="a")


def test_missing_vault_json_is_corruption(tmp_path: Path) -> None:
    vault = Vault.create(tmp_path)
    (vault.root / "vault.json").unlink()
    reopened = Vault.open(vault.root)
    with pytest.raises(CorruptionError):
        reopened.require_identity()


def test_external_byte_change_refuses_write(vault: Vault) -> None:
    append_decision_event(vault, "d", "t", {}, idempotency_key="a")
    data = vault.events_path("d").read_bytes()
    corrupted = data.replace(b'"sequence":1', b'"sequence":7', 1)
    vault.events_path("d").write_bytes(corrupted if corrupted != data else data[:-2])
    with pytest.raises(CorruptionError):
        append_decision_event(vault, "d", "t", {}, idempotency_key="b")


def test_second_writer_fails_without_writing(vault: Vault) -> None:
    """REMEDIATION-02 §6.2: the same Vault object reacquires reentrantly
    (depth n→n+1). A DIFFERENT Vault object for the same root is blocked by
    the process-wide registry (the same-process stand-in for D-F19's
    cross-process flock semantics)."""
    append_decision_event(vault, "d", "t", {}, idempotency_key="a")
    vault.acquire_writer(blocking=False)  # depth 0→1
    vault.acquire_writer(blocking=False)  # depth 1→2 (reentrant)
    assert vault.writer_depth == 2
    try:
        other = Vault.open(vault.root)
        with pytest.raises(LockError):
            other.acquire_writer(blocking=False)
        append_decision_event(vault, "d", "t", {}, idempotency_key="b")
        assert vault.read_log("d").last_sequence == 2
    finally:
        vault.release_writer()  # 2→1
        vault.release_writer()  # 1→0


def test_idempotent_replay_returns_original(vault: Vault) -> None:
    first = append_decision_event(vault, "d", "t", {"n": 1}, idempotency_key="k")
    replay = append_decision_event(vault, "d", "t", {"n": 1}, idempotency_key="k")
    assert replay["idempotent_replay"] and not replay["appended"]
    assert replay["event"]["event_sha256"] == first["event"]["event_sha256"]
    assert vault.read_log("d").last_sequence == 1


def test_same_key_different_payload_is_conflict(vault: Vault) -> None:
    append_decision_event(vault, "d", "t", {"n": 1}, idempotency_key="k")
    with pytest.raises(IdempotencyConflict):
        append_decision_event(vault, "d", "t", {"n": 2}, idempotency_key="k")


def test_payload_blob_exists_and_is_content_addressed(vault: Vault) -> None:
    append_decision_event(vault, "d", "t", {"hello": "世界"}, idempotency_key="k")
    event = vault.read_log("d").events[0]
    blob = vault.decision_dir("d") / "attachments" / event["payload_sha256"] / "payload.json"
    assert blob.is_file()
    assert sha256_hex(blob.read_bytes()) == event["payload_sha256"]


def test_blob_conflict_raises_corruption(vault: Vault, tmp_path: Path) -> None:
    directory = tmp_path / "attachments" / ("a" * 64)
    directory.mkdir(parents=True)
    (directory / "payload.json").write_bytes(b"existing")
    with pytest.raises(CorruptionError):
        blobs.verify_or_corrupt(directory / "payload.json", "b" * 64)


def test_projection_rebuild_is_deterministic_and_atomic(vault: Vault) -> None:
    append_decision_event(vault, "d", "t", {"n": 1}, idempotency_key="a")
    append_decision_event(vault, "d", "t", {"n": 2}, idempotency_key="b")
    decision_dir = vault.decision_dir("d")
    (decision_dir / "current.json").write_bytes(b"garbage")
    view = vault.read_log("d")
    projections.rebuild_projections(decision_dir, view, "d")
    assert projections.verify_projections(decision_dir, view)
    current = json.loads((decision_dir / "current.json").read_bytes())
    assert current["event_count"] == 2 and current["max_sequence"] == 2


def test_corrupt_projection_does_not_touch_events(vault: Vault) -> None:
    append_decision_event(vault, "d", "t", {}, idempotency_key="a")
    events_before = vault.events_path("d").read_bytes()
    (vault.decision_dir("d") / "current.json").write_bytes(b"{}")
    view = vault.read_log("d")
    assert view.state == HEALTHY
    projections.rebuild_projections(vault.decision_dir("d"), view, "d")
    assert vault.events_path("d").read_bytes() == events_before


def test_torn_tail_activation_converges_and_preserves_original(vault: Vault) -> None:
    append_decision_event(vault, "d", "t", {"n": 1}, idempotency_key="a")
    append_decision_event(vault, "d", "t", {"n": 2}, idempotency_key="b")
    torn = b'{"torn": tru'
    with open(vault.events_path("d"), "ab") as handle:
        handle.write(torn)
    before = vault.events_path("d").read_bytes()
    report = classify_or_recover(vault, d := "d")
    assert report["state"] == "activated"
    view = vault.read_log("d")
    assert view.state == HEALTHY and len(view.events) == 2
    original = (vault.decision_dir("d") / "recovery" / report["recovery_id"] / "events.original.jsonl").read_bytes()
    assert original == before  # byte-identical, not auto-deleted
    marker = json.loads((vault.decision_dir("d") / "recovery" / report["recovery_id"] / "activation.json").read_bytes())
    assert marker["state"] == "DONE" and marker["original_sha256"] == report["original_sha256"]


def test_recovery_lock_rejects_new_mutations(vault: Vault) -> None:
    from storage.filesystem.neral_vault.recovery import ActivationLock

    append_decision_event(vault, "d", "t", {}, idempotency_key="a")
    with ActivationLock(vault.decision_dir("d")):
        with pytest.raises(LockError):
            ActivationLock(vault.decision_dir("d")).__enter__()


def test_resume_rolls_forward_committed_journal(vault: Vault) -> None:
    append_decision_event(vault, "d", "t", {"n": 1}, idempotency_key="a")
    # simulate crash after COMMITTED before projection/DONE: all journals are
    # removed on success, so recreate one manually from the committed event
    event = vault.read_log("d").events[0]
    journal = {
        "schema_version": 1, "mutation_id": "m1", "decision_id": "d",
        "event_id": event["event_id"], "idempotency_key": "a", "event_type": "t",
        "state": "COMMITTED", "event_sha256": event["event_sha256"],
    }
    (vault.decision_dir("d") / "intents" / "m1.json").write_bytes(canonical_bytes(journal))
    report = resume(vault, "d")
    assert len(report["rolled_forward"]) == 1
    assert not list((vault.decision_dir("d") / "intents").glob("*.json"))
    assert projections.verify_projections(vault.decision_dir("d"), vault.read_log("d"))


def test_resume_cleans_uncommitted_journal_and_orphan_blob(vault: Vault) -> None:
    journal = {
        "schema_version": 1, "mutation_id": "m2", "decision_id": "d",
        "event_id": "e2", "idempotency_key": "k2", "event_type": "t",
        "state": "BLOB_READY", "event_sha256": None,
        "blob": {"sha256": "f" * 64, "path": f"attachments/{'f' * 64}/payload.json"},
    }
    (vault.decision_dir("d") / "intents").mkdir(parents=True, exist_ok=True)
    orphan = vault.decision_dir("d") / "attachments" / ("f" * 64)
    orphan.mkdir(parents=True)
    (orphan / "payload.json").write_bytes(b"orphan")
    (vault.decision_dir("d") / "intents" / "m2.json").write_bytes(canonical_bytes(journal))
    report = resume(vault, "d")
    assert len(report["cleaned"]) == 1
    assert not orphan.exists()
    assert not (vault.decision_dir("d") / "intents" / "m2.json").exists()


def test_resume_reports_provider_disclosure_without_retry(vault: Vault) -> None:
    journal = {
        "schema_version": 1, "mutation_id": "m3", "decision_id": "d",
        "event_id": "e3", "idempotency_key": "k3", "event_type": "analysis_completed",
        "state": "PREPARE", "event_sha256": None, "provider_called": True,
    }
    (vault.decision_dir("d") / "intents").mkdir(parents=True, exist_ok=True)
    (vault.decision_dir("d") / "intents" / "m3.json").write_bytes(canonical_bytes(journal))
    report = resume(vault, "d")
    assert report["disclosures"] and report["disclosures"][0]["code"] == "provider.possibly_charged_result_not_saved"
    assert report["cleaned"] or report["rolled_forward"] == []


def test_journal_records_provider_called_before_entering_provider(vault: Vault) -> None:
    """CD-P0-D-RCA-01 fix A: the possibly-chargeable boundary must be durable
    BEFORE the provider callback runs — read from DISK inside the callback."""
    seen_on_disk: list[bool] = []

    def probing_provider(request: dict) -> dict:
        journals = list((vault.decision_dir("d") / "intents").glob("*.json"))
        assert journals, "no durable journal existed when the provider ran"
        on_disk = json.loads(journals[0].read_bytes())
        seen_on_disk.append(bool(on_disk.get("provider_called")))
        return {"provider_call_id": "call-probe", "result": {"analysis": "x"}}

    append_decision_event(vault, "d", "analysis_completed",
                          {"kind": "analysis_request", "request": {}},
                          idempotency_key="probe-k", provider_call=probing_provider)
    assert seen_on_disk == [True], (
        "provider callback ran before provider_called=True was durable on disk")


def test_real_path_crash_after_provider_call_before_receipt(vault: Vault) -> None:
    """CD-P0-D-RCA-01 regression: crash (fault seam) after the provider call
    and before the receipt is durable — driven through the REAL coordinator
    path, not a hand-written journal. resume() must: not call the provider
    again, leave the event count at the seeded baseline, and emit the
    possibly-charged disclosure."""
    import subprocess
    import sys as _sys

    append_decision_event(vault, "d", "note_added", {"seed": 1}, idempotency_key="seed")

    repo_root = _find_repo_root()
    script = (
        "import sys, os; sys.path.insert(0, %r); "
        "from pathlib import Path; "
        "from storage.filesystem.neral_vault import faults; "
        "from storage.filesystem.neral_vault.coordinator import append_decision_event; "
        "from storage.filesystem.neral_vault.vault import Vault; "
        "faults.install(lambda n: os._exit(137) if n == 'mutation:blob_temp_half' else None); "
        "append_decision_event(Vault.open(Path(%r)), 'd', 'analysis_completed', "
        "{'kind': 'analysis_request', 'request': {}}, idempotency_key='real-k', "
        "provider_call=lambda req: {'provider_call_id': 'call-real', 'result': {'analysis': 'z'}})"
        % (str(repo_root), str(vault.root))
    )
    proc = subprocess.run([_sys.executable, "-c", script], capture_output=True, text=True,
                          cwd=str(repo_root))
    assert proc.returncode == 137, f"child did not die at the seam: {proc.returncode} {proc.stderr[-300:]}"

    view_before = vault.read_log("d")
    assert len(view_before.events) == 1  # event count remains at seeded baseline
    report = resume(vault, "d")
    view_after = vault.read_log("d")
    assert len(view_after.events) == 1, "resume must not commit an event from a call without receipt"
    assert report["disclosures"] and report["disclosures"][0]["code"] == (
        "provider.possibly_charged_result_not_saved")
    assert vault.read_log("d").state == "healthy"


def _find_repo_root() -> Path:
    return Path(__file__).resolve().parents[3]


def test_provider_receipt_recovery_commits_one_event(vault: Vault) -> None:
    result = {"analysis": "ok"}
    result_bytes = canonical_bytes(result)
    digest = sha256_hex(result_bytes)
    analyses = vault.decision_dir("d") / "analyses"
    analyses.mkdir(parents=True, exist_ok=True)
    (analyses / f"{digest}.json").write_bytes(result_bytes)
    (vault.decision_dir("d") / "intents").mkdir(parents=True, exist_ok=True)
    journal = {
        "schema_version": 1, "mutation_id": "m4", "decision_id": "d",
        "event_id": "e4", "idempotency_key": "k4", "event_type": "analysis_completed",
        "state": "RECEIPT_READY",
        "receipt": {"provider_call_id": "call-1", "result_sha256": digest,
                    "result_path": f"analyses/{digest}.json"},
    }
    (vault.decision_dir("d") / "intents" / "m4.json").write_bytes(canonical_bytes(journal))
    report = resume(vault, "d")
    assert report["rolled_forward"] and report["rolled_forward"][0]["via"] == "receipt"
    view = vault.read_log("d")
    assert len(view.events) == 1 and view.events[0]["type"] == "analysis_completed"
    assert view.events[0]["payload"]["recovered_from_receipt"] is True


def test_full_provider_flow_commits_with_receipt(vault: Vault) -> None:
    calls: list[dict] = []

    def fake_provider(request: dict) -> dict:
        calls.append(request)
        return {"provider_call_id": f"call-{len(calls)}", "result": {"analysis": "done"}}

    result = append_decision_event(
        vault, "d", "analysis_completed", {"kind": "analysis_request", "request": {}},
        idempotency_key="k", provider_call=fake_provider,
    )
    assert result["appended"] and len(calls) == 1
    event = vault.read_log("d").events[0]
    assert event["payload"]["provider_call_id"] == "call-1"
    blob = vault.decision_dir("d") / "analyses" / f"{event['payload']['result_sha256']}.json"
    assert blob.is_file()


def test_backup_manifest_and_verify(vault: Vault, tmp_path: Path) -> None:
    append_decision_event(vault, "d1", "t", {"n": 1}, idempotency_key="a")
    append_decision_event(vault, "d2", "t", {"n": 2}, idempotency_key="b")
    manifest = backup(vault)
    snapshot = Path(manifest["snapshot_path"])
    assert manifest["consistency"] == "barrier"
    assert manifest["decisions"]["d1"]["max_sequence"] == 1
    assert snapshot.parent.name == "Neral Snapshots"
    assert snapshot.is_dir() and (snapshot / "backup-manifest.json").is_file()
    validate_backup(snapshot)


def test_backup_rejects_target_inside_vault(vault: Vault) -> None:
    append_decision_event(vault, "d", "t", {}, idempotency_key="a")
    with pytest.raises(Exception):
        backup(vault, target_root=vault.root / "inside")


def test_backup_drain_timeout(vault: Vault) -> None:
    """REMEDIATION-02 §9: barrier is reentrant when the same object holds
    the lock. The timeout path requires a DIFFERENT holder: use a child
    process to hold the lock while backup times out."""
    import subprocess
    import sys as _sys
    import time as _time

    append_decision_event(vault, "d", "t", {}, idempotency_key="a")
    lock_path = str(vault.root.resolve() / "writer.lock")
    script = (
        "import time, fcntl, os; "
        f"fd = os.open({lock_path!r}, os.O_RDWR | os.O_CREAT); "
        "fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB); "
        "time.sleep(2)"
    )
    holder = subprocess.Popen([_sys.executable, "-c", script])
    _time.sleep(0.3)
    try:
        with pytest.raises(BackupDrainTimeout):
            backup(vault, drain_timeout_s=0.3)
    finally:
        holder.wait(timeout=5)
    # same-object reentrant barrier: no timeout
    vault.acquire_writer()
    try:
        vault.barrier(timeout_s=0.1)  # no-op at held depth
    finally:
        vault.release_writer()


def test_restore_round_trip(vault: Vault, tmp_path: Path) -> None:
    append_decision_event(vault, "d", "t", {"n": 1}, idempotency_key="a")
    manifest = backup(vault)
    snapshot = Path(manifest["snapshot_path"])
    append_decision_event(vault, "d", "t", {"n": 2}, idempotency_key="b")
    result = restore(snapshot, vault.root)
    assert result["restored"]
    view = vault.read_log("d")
    assert len(view.events) == 1  # restored to backup point
    assert (vault.root / "restore-activation.json").is_file()


def test_restore_invalid_backup_refused(vault: Vault) -> None:
    append_decision_event(vault, "d", "t", {}, idempotency_key="a")
    manifest = backup(vault)
    snapshot = Path(manifest["snapshot_path"])
    entry = snapshot / "vault.json"
    entry.write_bytes(b"corrupted")
    with pytest.raises(Exception):
        validate_backup(snapshot)


def test_interruption_choice_rules(vault: Vault, tmp_path: Path) -> None:
    append_decision_event(vault, "d", "t", {"n": 1}, idempotency_key="a")
    manifest = backup(vault)
    snapshot = Path(manifest["snapshot_path"])
    parent = vault.root.parent
    pre = parent / "pre-restore-x"
    staging = parent / "staging-x"
    import shutil

    shutil.copytree(snapshot, staging)
    # vault missing + staging validated -> promote new
    shutil.rmtree(vault.root)
    decision = choose_after_interruption(vault.root, pre, staging)
    assert decision["choice"] == "new" and vault.root.is_dir()
    # vault present without marker -> keep old
    append_decision_event(vault, "d", "t", {"n": 9}, idempotency_key="z")
    decision2 = choose_after_interruption(vault.root, pre, staging)
    assert decision2["choice"] == "old"


def test_enospc_raises_storage_full_with_phase(tmp_path: Path) -> None:
    from storage.filesystem.neral_vault.errors import StorageFull
    import storage.filesystem.neral_vault.io_durable as io_mod

    target = tmp_path / "events.jsonl"
    target.write_bytes(b"")
    original = io_mod.os.write

    def full_write(fd, data):
        raise OSError(28, "No space left on device")

    io_mod.os.write = full_write
    try:
        with pytest.raises(StorageFull) as excinfo:
            io_mod.append_line(target, b"x\n", "mutation:event_append")
        assert excinfo.value.phase == "mutation:event_append"
    finally:
        io_mod.os.write = original


def test_fault_seams_are_noop_by_default(vault: Vault) -> None:
    from storage.filesystem.neral_vault import faults

    assert faults.installed() is None
    faults.fire("mutation:before_prepare")  # must not raise
    append_decision_event(vault, "d", "t", {}, idempotency_key="a")
    assert vault.read_log("d").last_sequence == 1


# --- CD-P0-D-REMEDIATION-02: backup symlink containment (non-masking) ------

def _symlinked_vault(tmp_path: Path) -> tuple[Vault, Path]:
    """Create a real Vault, then expose it through a symlinked parent.

    The returned Vault object KEEPS the symlinked path (production callers
    hold whatever path they opened); tests must NOT resolve it before
    calling backup()."""
    real_parent = tmp_path / "real-root"
    real_parent.mkdir()
    vault = Vault.create(real_parent)
    append_decision_event(vault, "d", "t", {"n": 1}, idempotency_key="a")
    link_parent = tmp_path / "link-root"
    link_parent.symlink_to(real_parent, target_is_directory=True)
    return Vault.open(link_parent / "Neral"), real_parent


def test_backup_rejects_target_inside_vault_through_symlinked_root(tmp_path: Path) -> None:
    """Vault root itself is a symlink path; target resolves into the real
    Vault. The production guard must refuse — the caller does NOT resolve."""
    vault, _ = _symlinked_vault(tmp_path)
    assert vault.root != vault.root.resolve()
    with pytest.raises(Exception) as excinfo:
        backup(vault, target_root=vault.root / "inside")
    assert "target_inside_vault" in str(excinfo.value) or excinfo.value.code == "backup.target_inside_vault"
    assert not (vault.root / "inside").exists()


def test_backup_rejects_target_symlink_pointing_inside_vault(tmp_path: Path) -> None:
    """Target (or a parent) is itself a symlink that resolves into the
    Vault — still refused."""
    vault, real_parent = _symlinked_vault(tmp_path)
    inside_real = real_parent / "Neral" / "snap-link"
    target_link = tmp_path / "outside-link"
    target_link.symlink_to(inside_real, target_is_directory=False)
    with pytest.raises(Exception):
        backup(vault, target_root=target_link)


def test_backup_symlinked_root_allows_legal_sibling(tmp_path: Path) -> None:
    """A legal sibling snapshot target still passes with a symlinked Vault
    root (and cross-volume behavior is unchanged by this guard)."""
    vault, _ = _symlinked_vault(tmp_path)
    sibling = tmp_path / "snapshots-here"
    manifest = backup(vault, target_root=sibling)
    assert manifest["consistency"] == "barrier"
    assert Path(manifest["snapshot_path"]).is_dir()
