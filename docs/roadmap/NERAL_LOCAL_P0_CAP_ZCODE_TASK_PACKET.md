# Neral Local `LOCAL-P0-CAP` ZCode Task Packet

| Item | Value |
|---|---|
| Task ID | `LOCAL-P0-CAP` |
| Status | `READY FOR IMPLEMENTATION` |
| Role | Capacity/performance measurement (G-CAP evidence); ZCode implementation |
| Branch to use | `poc/cap-capacity` (created from the B local self-use candidate below) |
| Base | `1c9a616` (B local self-use candidate `f3766bd` + governance seal; see §2) |
| Predecessor gates | G-D / G-E / G-A / G-C: PASS; G-B: `LOCAL_SELF_USE_PASS` (OD-P0-B-LOCAL-01 deferrals outstanding) |
| OD-2 | `APPROVED` (10,000 Decisions / 50,000 events / 5GB Vault; CAP-A1..A6 thresholds apply) |
| G-CAP | `NOT_PASSED` |
| G-X | `NOT_PASSED` |
| Phase 0 | `NOT_PASSED` |

## 1. Objective

Prove that the pure-filesystem Neral Local stack meets the OD-2 capacity
assumptions at real personal-data scale, producing machine-checked evidence
for G-CAP. CAP-01..CAP-11 are all `REQUIRED`; a single failure is Phase 0 FAIL
(the plan §9.4 — G-CAP is a blocking Gate and may not be downgraded to
`OBSERVATIONAL` or signed off as an exception).

## 2. Entry conditions

1. G-D / G-E / G-A / G-C: PASS (recorded in `PROGRAM_STATE.md`).
2. G-B: `LOCAL_SELF_USE_PASS` under `OD-P0-B-LOCAL-01`. The four deferred
   groups (signing PR-1, clean-Mac PR-5, CI PR-3, formula style B-25) are
   release-only and do not block capacity measurement; they remain for the
   later milestone node. The B candidate `f3766bd` and its evidence are
   immutable input.
3. OD-2 approved: 10,000 Decisions / 50,000 events / 5GB attachments;
   CAP-A1..A6 thresholds below are authoritative (the plan's "待 OD-2 确认"
   wording is superseded by the APPROVED OD-2).
4. Synthetic dataset generator with a fixed seed is required; generated data
   must be hash- and count-verified (CAP-01).
5. No SQLite/DB/Redis/Docker/Node runtime may be introduced (CAP-A6 hard
   boundary; also asserted by G-X).

## 3. Exit conditions

- CAP-01..CAP-11 all PASS against the S0..S3 datasets on the reference
  machine (Apple Silicon M1 / 16GB / local APFS).
- Metrics recorded in `manifest.capacity` and `gate.json.capacity` from the
  same source; raw timing (p50/p95/max), memory, disk, reference spec, and
  failure samples retained under `docs/evidence/phase0/CAP/<run-id>/capacity/`.
- `evidence_runner` (fail-closed) PASS; verdict derived from checks, never
  hand-written.
- G-CAP PASS is a prerequisite for G-X, not Phase 0 PASS; G-X and Phase 0
  remain NOT_PASSED here.

## 4. Dataset (synthetic, fixed seed)

| Scale | Decisions | Events | Typical blob | Purpose |
|---|---:|---:|---|---|
| S0 | 1 | 10 | 1 KB | minimal / first start |
| S1 | 1,000 | 10,000 | 1–10 KB | early real use |
| S2 | 10,000 | 50,000 | 1–100 KB | design ceiling (V2 baseline) |
| S3 | S2 + large objects | 50,000 | 1 × 1 MB event + 1 × 100 MB attachment | large event/blob boundary |

## 5. CAP check matrix (all `REQUIRED`)

| ID | Metric | Method | Threshold (OD-2 / CAP-A) |
|---|---|---|---|
| CAP-01 | dataset generation/validation | fixed seed; full hash + event-count verify | generation succeeds; no dupes/gaps |
| CAP-02 | cold start → interactive | Core start → `/api/local/health` ready → first Home API 200; 10 runs median/P95 | S0 ≤1s; S1 ≤2s; S2 ≤3s; S3 ≤5s |
| CAP-03 | index rebuild | delete `indexes/` then full rebuild | S1 ≤10s; S2 ≤60s; S3 ≤90s |
| CAP-04 | Decision list query | `GET /api/v1/decision-threads`; 100 × p50/p95 | S1/S2 ≤200ms P95 |
| CAP-05 | Decision detail query | `GET /api/v1/decision-threads/{id}`; 100 × | S1/S2 ≤200ms P95 |
| CAP-06 | running backup | `neral backup` barrier + snapshot + manifest | S2 ≤120s; S3 recorded separately; not blocking beyond bounded timeout |
| CAP-07 | peak memory | `/usr/bin/time -l` or psutil sampling | S2 ≤500MB; S3 attachment not fully resident |
| CAP-08 | disk usage | `du` Vault total vs canonical event/blob bytes | index/projection ≤2× event bytes; no duplicate blob copies |
| CAP-09 | large event (1MB) | append / read / rebuild | write/read ≤500ms; append does not rewrite the whole file |
| CAP-10 | large blob (100MB) | write / read / backup | streaming / APFS clone; backup not fully resident |
| CAP-11 | capacity degradation | S2+ low disk, index corruption, oversized Vault | explicit degrade / refuse writes; never fabricate "no history" |

S3 relaxation (CAP-A3) requires Owner confirmation and is recorded; it may not
turn a FAIL into a PASS silently.

## 6. Capacity assumptions (OD-2, CAP-A1..A6)

| ID | Assumption | Default |
|---|---|---|
| CAP-A1 | target ceiling | 10,000 Decisions / 50,000 events / 5GB attachments |
| CAP-A2 | reference machine | Apple Silicon M1 / 16GB / local APFS |
| CAP-A3 | cold start / rebuild | ≤3s / ≤60s; S3 relaxable with Owner confirmation |
| CAP-A4 | query thresholds | list/detail P95 ≤200ms (MVP has no search/relevant-history) |
| CAP-A5 | memory / disk | peak ≤500MB; index/projection ≤2× event bytes |
| CAP-A6 | over-limit strategy | pagination / lazy index / archive; no SQLite/DB (hard boundary) |

## 7. Evidence contract

```text
docs/evidence/phase0/CAP/<run-id>/
  manifest.json             # poc == "CAP"; capacity section present
  evidence-index.json
  capacity/
    dataset-manifest.json   # seed, hashes, event/blob counts per scale
    timings/                # per-check raw p50/p95/max, 10-run samples
    memory.json / disk.json
    reference-machine.json  # Apple Silicon M1 / 16GB / APFS
    failure-samples/        # CAP-11 degradation samples
  gate.json.capacity        # same source as manifest.capacity
```

- Fail-closed validator enforces: exact CAP-01..CAP-11 inventory; PASS only
  with real observed evidence; `manifest.capacity` and `gate.json.capacity`
  must agree and be present (any missing metric → `NOT_RUN` → G-CAP FAIL);
  verdict derived by script.
- Raw runs are gitignored (repo policy); every attempted run retained.

## 8. Tasks and milestones

- C1 — Dataset + validator: S0..S3 generator (fixed seed), CAP-01 hash/count
  validation, `evidence_runner` with the CAP schema.
- C2 — Measurement harness: CAP-02..CAP-11 probes against the packaged
  (or POC-shaped) stack; reference-machine spec recorded.
- C3 — Evidence run: full S0..S3 run bound to the final CAP candidate;
  validator PASS; capacity report.
- C4 — Capacity report: `capacity/` summary; no Phase 0 / release claim.

## 9. Git and commit budget

- Branch `poc/cap-capacity` from `1c9a616`; append-only, never
  amend/rebase/reset/delete; no public remote/push/release.
- `tools/governance/validate_structure.py` branch allowlist and the
  branch-specific `PROGRAM_STATE.md` state check are added in the first CAP
  commit.
- Every new commit subject is added to
  `tools/governance/check_boundaries.py` allowlist in the same commit.
- Planned subjects (each at most once; corrective at most 3 per review round):
  1. `chore: add LOCAL-P0-CAP task packet`
  2. `feat: add LOCAL-P0-CAP dataset and validator`
  3. `feat: add LOCAL-P0-CAP measurement harness`
  4. `test: finalize LOCAL-P0-CAP evidence candidate`
  5. (reserved corrective) `fix: correct LOCAL-P0-CAP capacity PoC`

## 10. Stop conditions

Stop and report, without faking evidence or weakening boundaries:

- any CAP `REQUIRED` FAIL that is not Owner-confirmed S3 relaxation;
- a threshold is unreachable for a structural reason (not tuning);
- a database/Redis/Docker/Node runtime is introduced to pass a check;
- a metric is fabricated or missing (→ `NOT_RUN`, G-CAP FAIL).

## 11. Completion boundary

G-CAP PASS is not Phase 0 PASS (G-X still required), not Owner product
acceptance, and not release authorization. G-B, Phase 0, and the four
OD-P0-B-LOCAL-01 deferred groups remain for the later milestone node.
