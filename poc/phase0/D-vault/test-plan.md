# LOCAL-P0-D Test Plan (Vault reliability PoC)

Task packet: `docs/roadmap/NERAL_LOCAL_P0_D_ZCODE_TASK_PACKET.md`
(SHA-256 `edadf7d06eeb75bb364338af1c99433dfcc5f954ed4fbb3ad039ff1e1d13ff9f`,
DeepSeek preflight `LOCAL-P0-D TASK PACKET REVIEW PASS`).

## 1. What runs where

- Focused deterministic unit/integration tests: `tests/storage/filesystem/`
  (`make test`). These cover canonical JSON, event envelopes/hash chain,
  durable IO staging, journal states, idempotency, corruption classification,
  torn-tail activation, backup/restore protocol, and the receipt boundary
  without crash children.
- Crash/fault matrix (authoritative 36 REQUIRED checks): run by
  `poc/phase0/D-vault/matrix_runner.py` with `--repetitions 3`. Each case
  builds a fresh synthetic Vault, launches a child process that installs the
  named fault hook (child dies with `os._exit(137)` at the exact durable
  boundary, or sleeps/pauses for detach and concurrency cases), then the
  parent captures exit code, stdout/stderr, duration, before/after Vault
  hashes, event counts, journal/marker state, and recovery output.
- APFS cases (D-F16/D-F17) run only against a task-owned image created with
  `hdiutil create -fs APFS`, attached with an explicit `-mountpoint` under the
  task `mktemp -d` root, with exact device/mount validation, no sudo, no
  broad device glob, and detached plus removed only after validation
  (packet §7). On failure the image/mount metadata/logs are preserved.
- Evidence: `poc/phase0/D-vault/evidence_runner.py` orchestrates the matrix,
  writes the raw run under `docs/evidence/phase0/D-vault/<run-id>/`
  (gitignored), computes the manifest verdict from check classes/statuses,
  and validates the run (`--validate <run-root>`) with stable error codes
  for missing/outside/hash/size violations (packet §8).

## 2. Check-to-injection mapping (authoritative 36)

`D-F01..D-F22` map 1:1 to mutation-coordinator fault points:

| Check | Fault point (coordinator seam) |
|---|---|
| D-F01 | `mutation:before_prepare` |
| D-F02 | `mutation:after_prepare_write` |
| D-F03 | `mutation:after_prepare_sync` |
| D-F04 | `mutation:blob_temp_half` |
| D-F05 | `mutation:after_blob_sync` |
| D-F06 | `mutation:after_blob_rename` |
| D-F07 | `mutation:after_parent_sync` |
| D-F08 | `mutation:after_blob_ready` |
| D-F09 | `mutation:event_line_half` |
| D-F10 | `mutation:after_event_write` |
| D-F11 | `mutation:after_event_sync` |
| D-F12 | `mutation:after_committed` |
| D-F13 | `mutation:projection_temp_half` |
| D-F14 | `mutation:after_projection_rename` |
| D-F15 | `mutation:before_done` |

`D-F16` fills the task-owned APFS image to exhaustion and runs repeated
mutation attempts at decreasing headroom so ENOSPC strikes at different
durable boundaries; every attempt must show a readable `StorageFull` error,
no partial committed event, and clean recovery. `D-F17` forces a detach of
the exact validated device while a child writer pauses mid-mutation.
`D-F18` rewrites a byte of `events.jsonl` externally. `D-F19` starts a second
writer while the first holds the writer lock (second fails, writes nothing).
`D-F20` runs concurrent children with the same idempotency key; the loser
retries explicitly with the same key and must receive the original event.
`D-F21` crashes during projection rebuild and restarts with the same
idempotency key (durable checkpoint resumes; no duplicate event).
`D-F22` disconnects an HTTP client mid-request behind the POC stdlib server;
the append completes exactly once.

`D-R01..D-R14` map 1:1 to recovery-activation seams:

| Check | Fault point (recovery seam) |
|---|---|
| D-R01 | `recovery:freeze_before_original_copy` |
| D-R02 | `recovery:during_original_copy` |
| D-R03 | `recovery:copy_complete_before_sync` |
| D-R04 | `recovery:copy_synced_before_prefix` |
| D-R05 | `recovery:prefix_half_temp` |
| D-R06 | `recovery:prefix_synced_before_validation` |
| D-R07 | `recovery:prefix_valid_before_rename` |
| D-R08 | `recovery:prefix_rename_before_dir_sync` |
| D-R09 | `recovery:marker_half` |
| D-R10 | `recovery:marker_rename_before_parent_sync` |
| D-R11 | `recovery:canonical_replace_before_parent_sync` |
| D-R12 | `recovery:canonical_parent_sync_before_replaced` |
| D-R13 | `recovery:activated_before_projection_rebuild` |
| D-R14 | `recovery:projection_rebuild_interruption` |

## 3. Mandatory subcases and their anchors (packet §6.3)

These do NOT add IDs; each is attached to the most relevant authoritative
check and is visible in `fault-matrix.json` as a subcase entry:

| Subcase | Anchor | Notes |
|---|---|---|
| Final line newline + bad checksum → read-only | D-R06 | validation-failure class |
| Middle-line JSON/checksum damage → read-only | D-R06 | validation-failure class |
| Sequence gap → read-only | D-R06 | chain validation |
| Conflicting duplicate idempotency/event id → read-only | D-R06 | duplicate conflict |
| Missing/corrupt `vault.json` → recovery state | D-R01 | recovery lock/read-only class |
| Corrupt projection/index → rebuild, log untouched | D-R14 | rebuild semantics |
| Unknown schema version → refuse write, upgrade message | D-R06 | readable-only |
| Backup under write pressure | D-F20 | concurrency/barrier |
| Backup drain timeout (`backup.drain_timeout`) | D-F16 | resource-bound failure class |
| Backup target inside Vault → reject | D-F18 | external-modification refusal |
| Backup checksum failure → no consistent label | D-F18 | integrity refusal |
| Snapshot self-exclusion | D-F20 | barrier/clone semantics |
| APFS clone vs copy fallback (record which ran) | D-F20 | backup mechanics |
| Restore success | D-R12 | switch-complete semantics |
| Restore invalid backup → refuse | D-R06 | validation refusal |
| Restore interruption at each rename/marker step | D-R11 | half-switch forbidden |
| Provider crash before receipt + disclosure | D-F03 | PREPARE-without-result window |
| Provider crash after receipt before event | D-F08 | receipt recovery window |

## 4. Repetition and aggregation

Every authoritative check runs at least three times with the same runner in
the same run directory. A check PASSes only when every repetition matches
the required canonical outcome (zero committed-event loss/duplication,
sequence/hash continuity, correct marker transitions, original-copy bytes
unchanged after recovery). Any repetition mismatch makes the check FAIL and
the run verdict FAIL. The verdict is computed by the evidence runner from
check classes/statuses — never hand-written.

## 5. Safety

No user Vault, home directory, repository root, `/`, or unresolved
environment variable is ever an APFS target. All child processes have
bounded timeouts. Fault hooks exist only as named seams that the POC harness
installs; production defaults to no-op and contains no runtime switch. The
fake provider has no URL, key, SDK, or network traffic; ZERO CALLS to real
providers and ZERO COST. No sudo, no Disk Utility GUI automation, no broad
device glob, no destructive cleanup.
