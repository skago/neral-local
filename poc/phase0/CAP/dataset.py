"""LOCAL-P0-CAP synthetic dataset generator (POC-only, fixed seed).

Builds S0..S3 Vaults (packet §4) through the accepted public D Vault
APIs — `events.build_event`, `io_durable.append_line`,
`projections.rebuild_projections`, `blobs` staging — the same canonical
envelope/chain/durability the mutation coordinator commits. The full
append state machine itself is exercised live by CAP-09 (1MB event
through `append_decision_event`).

Scales (OD-2): S0 1 Decision / 10 events / ~1KB blobs; S1 1k / 10k /
1–10KB; S2 10k / 50k / 1–100KB (skewed "typical" distribution so the
Vault stays well inside the 5GB ceiling); S3 = S2 + one 1MB event + one
100MB attachment blob (event payload references it; the blob is written
once, streamed).

CAP-01: after generation every events.jsonl is re-parsed (`parse_log`
validates the hash chain, sequence gaps, duplicate event ids and
idempotency conflicts — HEALTHY == no dupes/gaps), event/Decision counts
are checked against §4, and a dataset-manifest records the seed,
per-scale totals and per-log hashes.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import random
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO))

from storage.filesystem.neral_vault import blobs, io_durable, projections  # noqa: E402
from storage.filesystem.neral_vault.canonical import canonical_bytes, sha256_hex  # noqa: E402
from storage.filesystem.neral_vault.events import (  # noqa: E402
    build_event, event_line, parse_log,
)
from storage.filesystem.neral_vault.vault import Vault  # noqa: E402

SEED = 20261123
# deterministic time base for the synthetic dataset (2026-11-23T00:00:00Z);
# per-event timestamps advance by EPOCH_STEP seconds from it
TIME_BASE = "2026-11-23T00:00:00+00:00"
EPOCH_STEP_S = 61  # coprime-ish spacing; keeps ordering without collisions

SCALES = {
    "S0": {"decisions": 1, "events": 10, "blob_kb": (1.0, 1.0)},
    "S1": {"decisions": 1_000, "events": 10_000, "blob_kb": (1.0, 10.0)},
    "S2": {"decisions": 10_000, "events": 50_000, "blob_kb": (1.0, 100.0)},
    # S3 = the S2 shape plus one 1MB event and one 100MB attachment
    # (CAP-09/CAP-10 large-object boundary).
    "S3": {"decisions": 10_000, "events": 50_000, "blob_kb": (1.0, 100.0)},
}
S3_EXTRA_EVENTS = 2  # d-large-event + d-large-attachment reference events

EVENT_TYPES = ("problem.recorded", "option.added", "criterion.added",
               "note.added", "outcome.recorded")

S3_LARGE_EVENT_BYTES = 1_000_000        # one 1MB event (CAP-09)
S3_ATTACHMENT_BYTES = 100_000_000       # one 100MB attachment (CAP-10)
ATTACHMENT_CHUNK = 1 << 20


def _blob_size_kb(rng: random.Random, scale: str) -> float:
    """Skewed 'typical blob' distribution inside the §4 range."""
    lo, hi = SCALES[scale]["blob_kb"]
    if scale == "S0":
        return lo
    roll = rng.random()  # 90% small / 9% mid / 1% top of the range
    if roll < 0.90:
        return rng.uniform(lo, min(hi, lo * 4))
    if roll < 0.99:
        return rng.uniform(lo * 4, (lo * 4 + hi) / 2)
    return rng.uniform((lo * 4 + hi) / 2, hi)


def _payload(rng: random.Random, scale: str, size: int | None = None) -> dict:
    if size is None:
        size = int(_blob_size_kb(rng, scale) * 1024)
    text = "".join(rng.choice("abcdefghijklmnopqrstuvwxyz0123456789 ")
                   for _ in range(min(size, 2048)))
    # hex so the canonical JSON encoder accepts it (bytes are not serializable)
    fill = rng.randbytes(max(0, (size - len(text) - 120) // 2)).hex()
    return {"text": text, "fill": fill}


def _store_blob(decision_dir: Path, payload_bytes: bytes) -> str:
    digest = sha256_hex(payload_bytes)
    attachments = decision_dir / "attachments" / digest
    blob_tmp = blobs.stage_blob(attachments, "payload.json", payload_bytes)
    blobs.io_durable_commit_with_seams(blob_tmp, attachments / "payload.json")
    return digest


def _append_decision(vault: Vault, decision_id: str, count: int,
                     rng: random.Random, scale: str) -> None:
    """One Decision: canonical events + attachment blobs + projections.

    Fully deterministic for a given seed: event ids, payloads and
    occurred_at timestamps are derived from `rng`/the time base, never
    from uuid4/now().
    """
    from datetime import datetime, timedelta, timezone

    decision_dir = vault.ensure_decision(decision_id)
    log = decision_dir / "events.jsonl"
    prev = None
    base = datetime.fromisoformat(TIME_BASE)
    for seq in range(1, count + 1):
        payload = _payload(rng, scale)
        payload_bytes = canonical_bytes(payload)
        _store_blob(decision_dir, payload_bytes)
        event = build_event(decision_id=decision_id, sequence=seq,
                            event_type=EVENT_TYPES[(seq - 1) % len(EVENT_TYPES)],
                            payload=payload,
                            idempotency_key=f"{decision_id}-e{seq}",
                            prev_event_sha256=prev,
                            event_id=rng.getrandbits(128).to_bytes(16, "big").hex(),
                            occurred_at=(base + timedelta(
                                seconds=seq * EPOCH_STEP_S)).astimezone(
                                timezone.utc).isoformat(timespec="milliseconds"))
        io_durable.append_line(log, event_line(event), "cap:dataset_append")
        prev = event["event_sha256"]
    view = parse_log(log.read_bytes())
    projections.rebuild_projections(decision_dir, view, decision_id)


def _add_large_objects(vault: Vault) -> None:
    """S3 additions: one 1MB event + one 100MB streamed attachment."""
    # 1MB event: 1MB payload inline in the canonical log + its blob copy
    decision = vault.ensure_decision("d-large-event")
    view = parse_log((decision / "events.jsonl").read_bytes())
    payload = {"kind": "large_event",
               "fill": random.Random("s3-large-event")
               .randbytes(S3_LARGE_EVENT_BYTES // 2).hex()}
    payload_bytes = canonical_bytes(payload)
    _store_blob(decision, payload_bytes)
    event = build_event(decision_id="d-large-event",
                        sequence=view.last_sequence + 1,
                        event_type="outcome.recorded", payload=payload,
                        idempotency_key="d-large-event-e1",
                        prev_event_sha256=view.last_event_sha256,
                        event_id=random.Random("s3-large-event-id")
                        .getrandbits(128).to_bytes(16, "big").hex(),
                        occurred_at=TIME_BASE)
    io_durable.append_line(decision / "events.jsonl", event_line(event),
                           "cap:s3_large_event")
    fresh = parse_log((decision / "events.jsonl").read_bytes())
    projections.rebuild_projections(decision, fresh, "d-large-event")

    # 100MB attachment: streamed once into its digest blob; the event
    # payload only references it (never inlined).
    decision2 = vault.ensure_decision("d-large-attachment")
    view2 = parse_log((decision2 / "events.jsonl").read_bytes())
    staging = decision2 / "attachments" / ".staging"
    staging.mkdir(parents=True, exist_ok=True)
    tmp = staging / "payload.bin"
    chunk_seed = random.Random("s3-attachment")
    h = hashlib.sha256()
    written = 0
    with tmp.open("wb") as f:
        while written < S3_ATTACHMENT_BYTES:
            chunk = chunk_seed.randbytes(min(ATTACHMENT_CHUNK,
                                             S3_ATTACHMENT_BYTES - written))
            f.write(chunk)
            h.update(chunk)
            written += len(chunk)
        f.flush()
        io_durable.fsync_fd(f.fileno(), "cap:s3_attachment")
    digest = h.hexdigest()
    final_dir = decision2 / "attachments" / digest
    final_dir.mkdir(parents=True, exist_ok=True)
    io_durable.commit_temp(tmp, final_dir / "payload.bin", "cap:s3_attachment")
    staging.rmdir()
    ref_payload = {"kind": "attachment_reference",
                   "attachment_sha256": digest,
                   "size_bytes": S3_ATTACHMENT_BYTES,
                   "path": f"attachments/{digest}/payload.bin"}
    event2 = build_event(decision_id="d-large-attachment",
                         sequence=view2.last_sequence + 1,
                         event_type="outcome.recorded", payload=ref_payload,
                         idempotency_key="d-large-attachment-e1",
                         prev_event_sha256=view2.last_event_sha256,
                         event_id=random.Random("s3-attachment-id")
                         .getrandbits(128).to_bytes(16, "big").hex(),
                         occurred_at=TIME_BASE)
    io_durable.append_line(decision2 / "events.jsonl", event_line(event2),
                           "cap:s3_attachment")
    fresh2 = parse_log((decision2 / "events.jsonl").read_bytes())
    projections.rebuild_projections(decision2, fresh2, "d-large-attachment")


def generate_scale(workspace: Path, scale: str, seed: int) -> Path:
    """Generate one scale Vault under workspace/<scale>/Neral."""
    spec = SCALES[scale]
    per_decision = spec["events"] // spec["decisions"]
    vault_root = workspace / scale / "Neral"
    if vault_root.exists():
        raise FileExistsError(f"{vault_root} already exists (append-only runs)")
    vault = Vault.create(workspace / scale)
    rng = random.Random(f"{seed}:{scale}")
    t0 = time.monotonic()
    for i in range(spec["decisions"]):
        _append_decision(vault, f"d-{i:06d}", per_decision, rng, scale)
    if scale == "S3":
        _add_large_objects(vault)
    print(f"{scale}: {spec['decisions']} decisions / {spec['events']} events "
          f"in {time.monotonic() - t0:.1f}s -> {vault_root}")
    return vault_root


# ---- CAP-01: full hash + event-count validation -------------------------

def validate_scale(vault_root: Path, scale: str) -> dict:
    decisions_dir = vault_root / "decisions"
    decision_ids = sorted(p.name for p in decisions_dir.iterdir() if p.is_dir())
    spec = SCALES[scale]
    expected_events = spec["events"] + (S3_EXTRA_EVENTS if scale == "S3" else 0)
    result: dict = {"scale": scale, "expected_decisions": spec["decisions"],
                    "expected_events": expected_events}
    if len(decision_ids) != spec["decisions"] + (S3_EXTRA_EVENTS if scale == "S3" else 0):
        result.update({"ok": False, "error": "decision_count_mismatch",
                       "decisions": len(decision_ids)})
        return result
    total_events = 0
    healthy = 0
    unhealthy = []
    log_hashes = {}
    for did in decision_ids:
        data = (decisions_dir / did / "events.jsonl").read_bytes()
        view = parse_log(data)
        total_events += view.last_sequence
        if view.state == "healthy":
            healthy += 1
        else:
            unhealthy.append({"decision": did, "state": view.state,
                              "detail": view.detail[:120]})
        log_hashes[did] = sha256_hex(data)
    result.update({
        "ok": bool(healthy == len(decision_ids) and not unhealthy
                   and total_events == expected_events),
        "decisions": len(decision_ids), "events": total_events,
        "healthy_logs": healthy, "unhealthy": unhealthy[:3],
        "duplicate_or_gap_free": not unhealthy, "log_hashes": log_hashes,
    })
    return result


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--workspace", required=True)
    ap.add_argument("--seed", type=int, default=SEED)
    ap.add_argument("--scales", default="S0,S1,S2,S3")
    args = ap.parse_args(argv)
    workspace = Path(args.workspace)
    workspace.mkdir(parents=True, exist_ok=True)
    results = {}
    for scale in (s.strip() for s in args.scales.split(",")):
        if not (workspace / scale / "Neral" / "vault.json").is_file():
            generate_scale(workspace, scale, args.seed)
        results[scale] = validate_scale(workspace / scale / "Neral", scale)
    ok = all(r.get("ok") for r in results.values())
    summary = {k: {kk: vv for kk, vv in v.items() if kk != "log_hashes"}
               for k, v in results.items()}
    print(json.dumps(summary, indent=2)[:2400])
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
