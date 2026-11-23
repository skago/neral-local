"""Live backup (consistency barrier) and the frozen restore protocol (§5.4).

Backup: reject new mutations -> drain the active mutation to its commit point
or bounded timeout -> capture per-Decision sequence/hash -> clone/copy to a
sibling snapshot -> write + verify a complete manifest -> reopen mutations.
Prefer APFS clone (``cp -c``), fall back to a documented full copy, never
accept a target inside the Vault, and reject a cross-volume target.

Restore (POC harness only; Core stopped, no writer):
  pre-restore sibling snapshot -> validate everything -> stage beside the
  current Vault -> rename current -> pre-restore -> rename staging -> Vault
  -> fsync parent -> activation marker. On failure preserve both trees; on
  interruption the activation marker + hashes choose old OR new, never a
  half-switch.
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import time
from pathlib import Path
from typing import Any

from storage.filesystem.neral_vault import faults, io_durable
from storage.filesystem.neral_vault.canonical import canonical_bytes, sha256_hex
from storage.filesystem.neral_vault.errors import BackupError, RestoreError
from storage.filesystem.neral_vault.events import parse_log, utc_now
from storage.filesystem.neral_vault.vault import APP_VERSION, PROTOCOL_VERSION, Vault

SNAPSHOT_DIR_NAME = "Neral Snapshots"

_HASH_CHUNK = 1 << 23  # 8 MiB: hash/copy in bounded memory (CAP-07/CAP-10)


def _sha256_file(path: Path) -> str:
    """Stream-hash one file so large blobs are never fully resident."""
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(_HASH_CHUNK), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _default_snapshots_root(vault_root: Path) -> Path:
    return vault_root.parent / SNAPSHOT_DIR_NAME


def _iter_vault_files(root: Path) -> list[str]:
    """Relative-path strings, sorted. Strings (not Path objects) keep an
    80k-file Vault's manifest pass in bounded memory (CAP-07/CAP-10)."""
    names: list[str] = []
    for path in root.rglob("*"):
        if path.is_file() and path.name != "writer.lock":
            names.append(str(path.relative_to(root)))
    return sorted(names)


def backup(vault: Vault, target_root: Path | None = None, drain_timeout_s: float = 10.0) -> dict:
    identity = vault.require_identity()
    vault_root = vault.root
    resolved_vault_root = vault_root.resolve()
    target_root = target_root or _default_snapshots_root(vault_root)
    target_root = Path(target_root).resolve()
    # Never accept a target inside the Vault itself. BOTH sides are resolved:
    # the Vault object may legitimately hold a symlinked path (macOS temp
    # roots, user-chosen symlinked Vault directories), and the guard must
    # still reject a target that resolves into the real Vault — including
    # when only the target (or one of its parents) is such a symlink. This
    # runs before any mkdir/copy/barrier or other target write.
    if target_root == resolved_vault_root or resolved_vault_root in target_root.parents:
        raise BackupError("backup.target_inside_vault")
    target_root.mkdir(parents=True, exist_ok=True)
    if os.stat(target_root).st_dev != os.stat(vault_root).st_dev:
        raise BackupError("backup.cross_volume_target")

    vault.barrier(timeout_s=drain_timeout_s)
    try:
        snapshot_name = f"{identity['vault_id']}-{time.strftime('%Y%m%dT%H%M%SZ', time.gmtime())}"
        snapshot = target_root / snapshot_name
        if snapshot.exists():
            raise BackupError("backup.snapshot_exists")
        method = "apfs_clone"
        try:
            subprocess.run(
                ["cp", "-c", "-R", str(vault_root), str(snapshot)],
                check=True, capture_output=True, timeout=120,
            )
        except (subprocess.CalledProcessError, FileNotFoundError):
            method = "copy_fallback"
            shutil.copytree(vault_root, snapshot)
        (snapshot / "writer.lock").unlink(missing_ok=True)

        decisions: dict[str, dict] = {}
        files: list[dict] = []
        for rel in _iter_vault_files(snapshot):
            path = snapshot / rel
            files.append({"path": rel, "size_bytes": path.stat().st_size,
                          "sha256": _sha256_file(path)})
        for decision_dir in sorted((vault_root / "decisions").iterdir()) if (vault_root / "decisions").is_dir() else []:
            if not decision_dir.is_dir():
                continue
            view = parse_log((decision_dir / "events.jsonl").read_bytes())
            decisions[decision_dir.name] = {
                "max_sequence": view.last_sequence,
                "chain_hash": view.last_event_sha256,
            }

        manifest = {
            "manifest_version": 1,
            "vault_id": identity["vault_id"],
            "schema_version": identity["schema_version"],
            "app_version": APP_VERSION,
            "protocol_version": PROTOCOL_VERSION,
            "created_at": utc_now(),
            "consistency": "barrier",
            "decisions": decisions,
            "files": files,
            "exclusions": ["writer.lock"],
            "snapshot_path": str(snapshot),
            "copy_method": method,
        }
        io_durable.atomic_write(snapshot, "backup-manifest.json", canonical_bytes(manifest), "backup:manifest")
        # verify: every listed file still matches its hash (streamed)
        for entry in files:
            path = snapshot / entry["path"]
            if (_sha256_file(path) != entry["sha256"]
                    or path.stat().st_size != entry["size_bytes"]):
                raise BackupError("backup.checksum_failure")
        return manifest
    finally:
        vault.release_writer()


def validate_backup(snapshot: Path) -> dict:
    """Full §5.4 validation of a snapshot; raises RestoreError on any gap."""
    manifest_path = snapshot / "backup-manifest.json"
    if not manifest_path.is_file():
        raise RestoreError("restore.manifest_missing")
    try:
        manifest = json.loads(manifest_path.read_bytes())
    except ValueError as exc:
        raise RestoreError("restore.manifest_invalid", str(exc)) from exc
    for key in ("manifest_version", "vault_id", "schema_version", "consistency", "files", "decisions"):
        if key not in manifest:
            raise RestoreError("restore.manifest_field_missing", key)
    if manifest["consistency"] != "barrier":
        raise RestoreError("restore.not_barrier_consistent")
    for entry in manifest["files"]:
        path = snapshot / entry["path"]
        if not path.is_file():
            raise RestoreError("restore.file_missing", entry["path"])
        if (_sha256_file(path) != entry["sha256"]
                or path.stat().st_size != entry["size_bytes"]):
            raise RestoreError("restore.checksum_failure", entry["path"])
    for decision_dir in (snapshot / "decisions").glob("*") if (snapshot / "decisions").is_dir() else []:
        if not decision_dir.is_dir():
            continue
        view = parse_log((decision_dir / "events.jsonl").read_bytes())
        if view.state != "healthy":
            raise RestoreError("restore.event_chain_invalid", decision_dir.name)
        expected = (manifest["decisions"] or {}).get(decision_dir.name)
        if expected and (expected.get("max_sequence") != view.last_sequence
                         or expected.get("chain_hash") != view.last_event_sha256):
            raise RestoreError("restore.sequence_hash_mismatch", decision_dir.name)
    return manifest


def restore(snapshot: Path, vault_root: Path) -> dict:
    """The frozen restore protocol. POC harness entry only (no writer)."""
    snapshot = Path(snapshot).resolve()
    manifest = validate_backup(snapshot)
    parent = vault_root.parent
    vault_name = vault_root.name

    stamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())

    def _unique(base: Path) -> Path:
        candidate = base
        counter = 1
        while candidate.exists():
            candidate = parent / f"{base.name}-{counter}"
            counter += 1
        return candidate

    # 1. pre-restore sibling snapshot of the current Vault (diagnostic copy)
    pre_restore = _unique(parent / f"{vault_name}.pre-restore-copy-{stamp}")
    if vault_root.exists():
        shutil.copytree(vault_root, pre_restore)

    # 2/3. stage beside the current Vault and validate again
    staging = _unique(parent / f"{vault_name}.staging-{stamp}")
    shutil.copytree(snapshot, staging)
    (staging / "restore-activation.json").unlink(missing_ok=True)
    validate_backup(staging)
    faults.fire("restore:staging_validated")

    # 4. switch by renames with the parent fsync between them
    renamed_old = None
    if vault_root.exists():
        renamed_old = _unique(parent / f"{vault_name}.pre-restore-{stamp}")
        faults.fire("restore:before_pre_restore_rename")
        os.replace(vault_root, renamed_old)
        io_durable.fsync_dir(parent)
    faults.fire("restore:before_final_rename")
    os.replace(staging, vault_root)
    io_durable.fsync_dir(parent)
    faults.fire("restore:before_marker")

    marker = {
        "schema_version": 1,
        "restored_from": str(snapshot),
        "vault_id": manifest["vault_id"],
        "restored_at": utc_now(),
    }
    io_durable.atomic_write(vault_root, "restore-activation.json", canonical_bytes(marker), "restore:marker")
    return {"restored": True, "pre_restore": str(pre_restore), "renamed_old": str(renamed_old), "manifest": manifest}


def choose_after_interruption(vault_root: Path, pre_restore: Path, staging: Path) -> dict:
    """Interruption rule (§5.4.6): choose the OLD Vault or the VERIFIED new
    Vault by activation marker and file hashes — never a half-switch."""
    if (vault_root / "restore-activation.json").is_file() and validate_backup(vault_root):
        return {"choice": "new", "reason": "activation marker present and vault verified"}
    if vault_root.exists():
        # no activation marker: the tree standing at the Vault path IS the old
        # Vault (final rename never completed); keep it, preserve diagnosis
        return {"choice": "old", "reason": "no activation marker; current vault stands"}
    if pre_restore.exists():
        os.replace(pre_restore, vault_root)
        io_durable.fsync_dir(vault_root.parent)
        return {"choice": "old", "reason": "vault missing; pre-restore reinstated"}
    if staging.exists():
        validate_backup(staging)
        os.replace(staging, vault_root)
        io_durable.fsync_dir(vault_root.parent)
        return {"choice": "new", "reason": "staging validated and promoted"}
    raise RestoreError("restore.interruption_unresolvable")
