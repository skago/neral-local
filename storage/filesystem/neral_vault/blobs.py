"""Immutable content-addressed blob store.

Payloads live at ``attachments/<sha256>/payload.json``; analysis results at
``analyses/<sha256>.json``. An existing blob must be byte/hash identical or
the caller escalates to the read-only corruption state (packet §5.1).

Blob write staging (seams in brackets):
  temp half write [D-F04] -> full temp bytes -> sync [D-F05 seam before it]
  -> rename to final path [D-F06 seam after it] -> parent fsync [D-F07 seam
  after it].
"""
from __future__ import annotations

from pathlib import Path

from storage.filesystem.neral_vault import faults, io_durable
from storage.filesystem.neral_vault.canonical import sha256_hex
from storage.filesystem.neral_vault.errors import CorruptionError


def stage_blob(directory: Path, final_name: str, data: bytes) -> Path:
    """Write the blob temp in its FINAL directory, half first [D-F04], then
    the full bytes, then sync [seam D-F05 fires after sync]."""
    directory.mkdir(parents=True, exist_ok=True)
    tmp = io_durable.write_temp_half(directory, final_name, data, "mutation:blob_temp")
    faults.fire("mutation:blob_temp_half")
    io_durable.write_bytes(tmp, data, 'mutation:blob_temp')
    io_durable.sync_temp(tmp, "mutation:blob_sync")
    faults.fire("mutation:after_blob_sync")
    return tmp


def commit_blob(directory: Path, final_name: str) -> Path:
    """Rename the synced temp to the content-addressed final name [D-F06
    seam after rename] and fsync the parent [D-F07 seam after sync]."""
    tmp = directory / f".{final_name}.tmp"
    final = directory / final_name
    io_durable_commit_with_seams(tmp, final)
    return final


def io_durable_commit_with_seams(tmp: Path, final: Path) -> None:
    from storage.filesystem.neral_vault import io_durable

    faults.fire("mutation:after_blob_rename")
    io_durable.commit_temp(tmp, final, "mutation:blob_commit")
    faults.fire("mutation:after_parent_sync")


def store_payload_blob(decision_dir: Path, payload_bytes: bytes) -> tuple[str, Path]:
    """Stage + commit a payload blob; returns (sha256, final path)."""
    digest = sha256_hex(payload_bytes)
    directory = decision_dir / "attachments" / digest
    stage_blob(directory, "payload.json", payload_bytes)
    return digest, commit_blob(directory, "payload.json")


def store_analysis_blob(decision_dir: Path, result_bytes: bytes) -> tuple[str, Path]:
    digest = sha256_hex(result_bytes)
    directory = decision_dir / "analyses"
    stage_blob(directory, f"{digest}.json", result_bytes)
    return digest, commit_blob(directory, f"{digest}.json")


def blob_bytes(path: Path) -> bytes:
    return path.read_bytes()


def verify_or_corrupt(path: Path, expected_digest: str) -> None:
    if path.exists():
        actual = sha256_hex(path.read_bytes())
        if actual != expected_digest:
            raise CorruptionError(
                "blob_conflict",
                f"{path.name}: existing bytes hash {actual} != {expected_digest}",
            )
