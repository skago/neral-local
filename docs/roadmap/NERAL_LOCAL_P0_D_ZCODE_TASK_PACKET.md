# Neral Local `LOCAL-P0-D` ZCode Task Packet

| Item | Value |
|---|---|
| Task ID | `LOCAL-P0-D` |
| Phase | Phase 0 / D Vault reliability |
| Status | `REVIEWED — LOCAL-P0-D TASK PACKET REVIEW PASS — PENDING ZCODE IMPLEMENTATION` |
| Authoring role | Codex |
| Implementation role | ZCode only |
| Independent reviewer | DeepSeek |
| Repository | `/Users/user/www.github.com/neral-local` |
| Bootstrap base | `c1c03292fbdf96ccae68c208bb318e3ff2e4bc09` |
| Required branch | `poc/d-vault` |
| Public remote/release | Forbidden in this task |
| Provider/fees | Fake provider only; no network provider and no cost |

> This packet authorizes one complete Vault PoC, not production release and not
> any other Phase 0 PoC. DeepSeek must pass preflight before ZCode creates the
> branch or changes implementation files. A ZCode self-test is not an
> independent review, `G-D`, Phase 0 PASS, Owner acceptance, or release approval.

## 1. Authority and frozen inputs

The following inputs are authoritative. ZCode must verify them before work:

| Input | SHA-256 / commit |
|---|---|
| Bootstrap HEAD / branch point | `c1c03292fbdf96ccae68c208bb318e3ff2e4bc09` |
| Cloud read-only source SHA | `a710122a2ca8e75c4d1f22e8e9176b7f182785cd` |
| R2 engineering candidate | `d07efe8d56afb0c1a5c5bd4154460d8a85e1a7a4` |
| R2 evidence envelope | `338635baf2fbc9a00db4998f3057d15f38513dc18392911ebd49c9c09315c358` |
| Bootstrap task packet | `848a0fa0081139ed6b178632fa9745bff5ea0d063f120a43fcf123ce558d1f3d` |
| Program governance | `c7267d1e10bfd4def55bc3bc8537d57cdbbc8e446981503167b2efde0d76bbaa` |
| Phase 0 plan | `6db6e3816631499ae34cdb17e5b0e91a2095fc3b1cc1dc6d21112fbe2613511c` |
| Bootstrap `PROGRAM_STATE.md` | `059e0ed4ac900327f6919606c961e2170bbff17acffda24f9c9dbb06ed625165` |
| Bootstrap `OWNER_DECISIONS.md` | `0a8db04743af51a16bba0c3ba60a934f360c2935482912e074f9fd14e63d645d` |

This packet is subordinate to the governance document for repository, role,
version, and release rules, and to Phase 0 plan §§1, 3, 4, 9 and Appendix B for
the D contract. A conflict is a preflight failure; DeepSeek must not silently
choose one text or let ZCode improvise.

## 2. Entry gate

Codex has independently verified the Bootstrap evidence and records:

```text
LOCAL-BOOT-01 ENGINEERING GATE PASS
```

That statement means only that BOOT-01..BOOT-15 have accepted machine evidence
and their corrective governance chain has been independently reviewed. It is
not Owner acceptance, Phase 0 PASS, `G-D`, public release approval, or proof that
Vault behavior exists.

Before implementation, DeepSeek preflight must confirm all of the following:

1. The repository is at the exact Bootstrap base on `poc/bootstrap`, tracked and
   staged clean, with no remote, submodule, or tracked symlink.
2. Cloud remains at `a710122a2ca8e75c4d1f22e8e9176b7f182785cd`
   with tracked/staged diff zero.
3. This file is the only new Codex-authored project file and is uncommitted.
4. The frozen hashes in §1 match.
5. `make check` passes at the Bootstrap base.
6. Every D check below is present and remains `REQUIRED`.
7. No PR-1..PR-5 or OD-3 prerequisite is needed for D. Missing external
   resources cannot be used to skip a D check.

ZCode may start only after a DeepSeek report says
`LOCAL-P0-D TASK PACKET REVIEW PASS` and binds the reviewed packet SHA-256.

## 3. Goal, scope, and exit

### 3.1 Goal

Prove that a database-free, APFS-backed Vault preserves this invariant:

```text
Every event whose canonical append reached the durable commit point is present
exactly once, references existing immutable content, preserves sequence/hash
continuity, and can rebuild all projections after crash or recovery.
```

The PoC must cover normal mutation, every journal/blob/event/projection boundary,
torn-tail activation, ENOSPC, forced detach, external modification, concurrent
writers/idempotent retries, interrupted background work, browser disconnect,
consistent live backup, restore protocol, and the provider-receipt ambiguity.

### 3.2 In scope

- Production-shaped filesystem contracts and services under
  `storage/filesystem/`.
- Contract schemas needed by the Vault and D evidence under
  `packages/contracts/schemas/`.
- Focused tests under `tests/storage/filesystem/`.
- D-only fault injection, fake provider, HTTP/concurrency harnesses, APFS image
  orchestration, evidence runner, and synthetic datasets under
  `poc/phase0/D-vault/`.
- Phase-aware governance validators needed to permit and validate this exact D
  branch while retaining all Bootstrap history and boundary checks.
- `PROGRAM_STATE.md`, evidence documentation, compatibility notes, and the
  reviewed copy of this task packet.

### 3.3 Explicitly not in scope

- `LOCAL-P0-E/A/C/B/CAP/X`, product UI, production Core lifecycle, production
  HTTP server, packaging, signing, notarization, Homebrew, public CI, or release.
- Database, SQLite, PostgreSQL, Redis, Docker, Node server, or Cloud runtime.
- Real Ollama/OpenAI-compatible calls, real API keys, network provider traffic,
  or paid calls.
- A user-facing `restore` command. D freezes and tests its storage protocol only.
- Migration from real user or Cloud data.
- Editing Cloud files, copying Cloud source/history/fixtures, or depending on
  Cloud at runtime.
- Claiming `G-CAP`; D may collect measurements only.

### 3.4 Exit conditions

ZCode implementation is complete only when:

- D-F01..D-F22 and D-R01..D-R14 are present in one machine-generated manifest,
  each classified `REQUIRED`, each run at least three times, and each `PASS`.
- All committed-event loss, duplication, missing-reference, sequence-gap, and
  hash-chain counters are zero.
- Torn-tail recovery preserves the original bytes and converges only to a full
  original or a fully validated prefix.
- Live backup and the frozen restore protocol pass success, failure, and
  interrupted-switch cases.
- Fake-provider window behavior and user-facing disclosure text are evidenced.
- The candidate is a real commit, raw evidence is reproducible, the manifest
  verdict is computed rather than hand-written, and all repository checks pass.
- DeepSeek has not yet reviewed the result. ZCode must report
  `IMPLEMENTED — PENDING DEEPSEEK REVIEW`, never `G-D PASS`.

### 3.5 Stop conditions

Stop, preserve the candidate/evidence, and report `BLOCKED` or `FAIL` if any of
these occurs:

- Any unexplained committed event loss, duplicate, missing referenced blob, or
  mixed original/prefix canonical log.
- APFS `fsync`/rename behavior cannot be made deterministic enough to satisfy
  the contract after three reproducible attempts.
- A consistent backup cannot be obtained within a bounded drain timeout.
- The task would require a database, weakening a REQUIRED assertion, changing
  Phase 0 thresholds, real provider traffic, destructive Git history, elevated
  privileges, Cloud modification, or public remote/release.
- A fixture would need a production-only test bypass or runtime test switch.

## 4. Architecture and ownership

### 4.1 Production-shaped path

The implementation must keep storage behavior independent of CLI/Core/Web:

```text
storage/filesystem/
  neral_vault/
    model + schema validation
    canonical JSON + hash chain
    durable IO primitives
    intent journal + mutation coordinator
    immutable blob store
    projection/index rebuild
    recovery + activation state machine
    backup/restore protocol
    provider receipt persistence boundary
```

Names may differ, but responsibilities and one-way dependencies must remain
clear. Production code must never import from `poc/` or `tests/`.

### 4.2 POC-only path

```text
poc/phase0/D-vault/
  test-plan.md
  fault runner + crash child process
  APFS image/ENOSPC/detach harness
  fake provider + count ledger
  optional stdlib HTTP retry/disconnect harness
  evidence collector + verdict calculator
  synthetic fixtures
```

Fault injection may use an environment variable or fixture configuration only
in the POC harness. It must be off by default and must not create a production
runtime switch. `os._exit(137)` must happen in a child process so the evidence
runner survives and captures the filesystem state.

### 4.3 Data flow

```text
request + idempotency key
  -> validate schema / lock / identity
  -> PREPARE journal + durable sync
  -> immutable content temp + durable sync
  -> atomic rename + parent sync
  -> BLOB_READY journal
  -> canonical event append + durable sync    [commit point]
  -> COMMITTED journal
  -> atomic projection/index rebuild
  -> DONE journal
  -> response
```

### 4.4 Recovery flow

```text
detect final unterminated invalid JSON only
  -> acquire recovery lock; reject new mutations; freeze writer; hash original
  -> durable byte-identical original copy
  -> build + validate complete prefix
  -> PREPARED activation marker
  -> atomic replace canonical
  -> REPLACED / ACTIVATED marker
  -> projection rebuild
  -> DONE
```

Any middle-line damage, terminated checksum failure, sequence gap, unknown
schema, or conflicting duplicate enters read-only recovery and must not use the
torn-tail activation flow.

### 4.5 Vault v1 layout

```text
Neral/
  vault.json
  decisions/<decision-id>/
    events.jsonl
    current.json
    manifest.json
    analyses/<sha256>.json
    attachments/<sha256>/<name>
    intents/<mutation-id>.json
    recovery/<recovery-id>/
      events.original.jsonl
      events.prefix.jsonl
      activation.json
      recovery-report.json
  indexes/
  migrations/history.jsonl
../Neral Snapshots/<vault-id>-<UTC timestamp>/
```

Backups must exclude the Vault itself, all previous snapshots, temp images, and
evidence output. `vault.json` identity may never be guessed from child files.

## 5. Storage contracts

### 5.1 Durable IO

- Use `fcntl(F_FULLFSYNC)` on supported macOS files; record any fallback to
  `os.fsync` and its semantic limitation.
- Atomic file replacement means: write temp in the same directory, flush,
  `F_FULLFSYNC`/`fsync`, rename/`os.replace`, then `fsync` the parent directory.
- Content-addressed blobs are immutable. An existing path must be byte/hash
  identical or the Vault enters recovery state.
- Do not rewrite all of `events.jsonl` on normal append.
- Lock the Vault/writer before mutation; the second writer fails without writing.

### 5.2 Event

Each event must contain at least:

```text
schema_version, event_id, decision_id, sequence, type, occurred_at,
idempotency_key, payload, payload_length, payload_sha256,
prev_event_sha256, event_sha256
```

`event_sha256` is SHA-256 of canonical UTF-8 JSON excluding that field. Keys are
sorted and no insignificant whitespace is emitted. `payload_length` is UTF-8
byte length. `payload_sha256` is SHA-256 of canonical UTF-8 payload JSON.
`schema_version` is `1` for this PoC. Sequence starts at one;
`prev_event_sha256` is `null` for sequence 1 and the prior event hash otherwise.
Event and idempotency identities are unique within a Decision. Reads and writes
both validate schema and hash chain.

Idempotency behavior:

| Input | Required behavior |
|---|---|
| Same `event_id` + same `sequence` + same payload | Return the original result; append nothing |
| Same `idempotency_key` + same payload | Return the original result; append nothing |
| Same `event_id` or `idempotency_key` with different payload/sequence | Enter read-only corruption state |
| Sequence gap or chain mismatch | Enter read-only corruption state |
| Unknown schema version | Refuse write; remain readable only with upgrade message |

### 5.3 Recovery activation marker

`activation.json` must include schema/recovery/decision identity, state,
original hash/size, prefix hash, prefix last sequence/hash, torn offset/bytes,
tool version, and timestamps. States are exactly `PREPARED`, `REPLACED`,
`ACTIVATED`, and `DONE`.

The original copy remains byte-identical and is not automatically deleted.
Before `DONE`, the validated prefix remains available as the retry source.

### 5.4 Live backup and restore protocol

Live backup must use a mutation barrier owned by the production-shaped storage
service: reject new mutations, drain the active mutation to commit point or
bounded timeout, capture per-Decision sequence/hash, clone/copy to a sibling
snapshot, write and verify a complete manifest, then reopen mutations.

Prefer APFS clone, use a documented copy fallback, and never accept a target
inside the Vault. Before copying, verify the target is on the same APFS volume as
the Vault; reject a cross-volume target. A timeout returns
`backup.drain_timeout` and must not leave a snapshot labeled consistent.

The backup manifest must include at least `manifest_version`, `vault_id`,
`schema_version`, `app_version`, `protocol_version`, `created_at`,
`consistency: "barrier"`, every Decision's `max_sequence`/`chain_hash`, the
relative file list with size/SHA-256, exclusions, and snapshot path. The
snapshot must exclude the Vault itself, all prior snapshots, temp images, and
evidence output.

The restore protocol is tested through a POC-only harness with Core stopped and
no writer:
1. Take a pre-restore sibling snapshot.
2. Validate `vault_id`, `schema_version`, every event chain, every blob and
   attachment checksum, and the backup manifest.
3. Stage on the same parent and validate again.
4. Rename `current` -> `pre-restore`, then `staging` -> `Vault`, fsync the parent,
   and write the activation marker.
5. On failure, preserve the current Vault and staging for diagnosis; never
   overwrite in place.
6. On interruption, choose the old Vault or the verified new Vault by activation
   marker and file hashes; a half-switch is forbidden.
Do not expose `neral restore` in this task.

### 5.5 Fake provider receipt boundary

The fake provider counts calls and supports controlled delay/failure. The
storage sequence is:

```text
PREPARE -> fake call -> result blob at final content-addressed path
        + parent fsync -> durable receipt -> event commit
```

The result blob must be at its final content-addressed path with its parent
directory fsynced before the receipt is durable; otherwise the post-receipt
recovery window is not valid.

- Crash before receipt: one provider call, zero events, explicit “possibly
  charged and result not saved” disclosure, no silent retry.
- Crash after receipt and before event: one provider call, recovery commits one
  event from receipt/blob, no second provider call.
- Stable idempotency key is reused for explicit retries.

No real URL, key, SDK, network call, or provider account is allowed.

## 6. Required check matrix

Every case below is `REQUIRED`, runs at least three times with the same runner,
and stores before/after file hashes, event counts, journal/marker state, command,
exit code, duration, stdout/stderr, and recovery output.

### 6.1 Mutation/fault checks

| ID | Injection | Required result |
|---|---|---|
| D-F01 | Before PREPARE | No event/journal fragment; restart writable |
| D-F02 | After PREPARE write, before sync | Incomplete journal is uncommitted and cleaned |
| D-F03 | After PREPARE sync, before blob temp | Journal without blob is recovered/cleaned |
| D-F04 | Half blob temp | No event; temp recovered |
| D-F05 | Blob sync, before rename | No event; complete temp recovered |
| D-F06 | Blob rename, before parent sync | Orphan allowed; no event reference |
| D-F07 | Parent sync, before BLOB_READY | Orphan allowed; no event |
| D-F08 | BLOB_READY, before event append | Blob/journal cleaned as uncommitted; no auto-commit |
| D-F09 | Half event line then exit | Only final torn tail; original preserved; no valid half event |
| D-F10 | Event append, before sync | Recovery converges with continuous sequence |
| D-F11 | Event sync, before COMMITTED | Event remains committed; projection rolls forward |
| D-F12 | COMMITTED, before projection temp | Projection rebuilds from event |
| D-F13 | Half projection temp | Canonical event unchanged; projection rebuilds |
| D-F14 | Projection rename, before parent sync | Canonical event unchanged; projection verifies/rebuilds |
| D-F15 | Before DONE | Event committed; journal can finish/clean |
| D-F16 | ENOSPC at every mutation boundary on the task-owned APFS image | No partial committed event; readable error; clean recovery |
| D-F17 | Forced detach of the exact task-owned APFS device during write | Writer stops; remount recovers unchanged/whole Vault; no broad device glob or sudo |
| D-F18 | External `events.jsonl` byte change | Identity/hash change detected before write; refuse overwrite |
| D-F19 | Two writers | Second lock fails and writes nothing |
| D-F20 | Concurrent same idempotency key | One event; equivalent responses |
| D-F21 | Restart during background task | No duplicate business event; durable checkpoint keyed to idempotency resumes safely |
| D-F22 | Client/browser disconnect | Task does not depend on client; no duplicate write |

### 6.2 Torn-tail activation checks

| ID | Injection | Required canonical result |
|---|---|---|
| D-R01 | Freeze before original copy | Recovery lock held; new mutations refused; original unchanged; no partial marker/prefix |
| D-R02 | During original copy | Canonical original; incomplete temp cleaned; read-only |
| D-R03 | Copy complete before sync | Canonical original; copy untrusted |
| D-R04 | Original copy synced before prefix | Copy hash equals original; retry/read-only |
| D-R05 | Half prefix temp | Canonical original; temp clean/retry |
| D-R06 | Prefix synced before validation | Canonical original; failed validation cannot rename |
| D-R07 | Prefix valid before rename | Canonical original; retry allowed |
| D-R08 | Prefix rename before recovery-dir sync | Canonical remains original |
| D-R09 | Half PREPARED marker | Marker untrusted; canonical original |
| D-R10 | Marker rename before parent sync | Decide by hashes, not marker alone |
| D-R11 | Canonical replace before parent sync | Recover to complete prefix or verified original read-only; never mixed bytes |
| D-R12 | Canonical parent sync before REPLACED marker | Complete prefix; advance marker; original retained |
| D-R13 | ACTIVATED before projection rebuild | Complete prefix; rebuild; no duplicate event |
| D-R14 | Projection rebuild interruption | Complete prefix; atomic/idempotent projection retry |

For D-R evidence, record original/prefix/canonical SHA-256 and size, last complete
offset, event count, sequence/hash result, every marker transition, projection
result, and a post-run byte comparison proving the original copy did not change.

### 6.3 Additional protocol scenarios

The following do not add IDs or alter the authoritative total of 36 REQUIRED
checks. They are mandatory subcases attached to the most relevant check and
must be visible in `test-plan.md` and evidence:

- Final line with newline but bad checksum, middle-line JSON/checksum failure,
  sequence gap, conflicting duplicate, missing/corrupt `vault.json`, corrupt
  projection/index, and unknown schema all enter the required read-only state.
- Backup under write pressure, backup timeout, invalid target inside Vault,
  checksum failure, and snapshot self-exclusion.
- Restore success, invalid backup, and interruption at each rename/marker step.
- Both fake-provider crash windows and disclosure text.
- APFS clone supported and copy fallback behavior, recording which ran.

## 7. Safe macOS fault harness

APFS tests must never target a user Vault, home directory, repository, `/`, or an
unresolved environment variable. The runner must:

1. Create a task-specific temporary root with `mktemp -d` or equivalent.
2. Create a small explicit APFS image beneath that root with
   `hdiutil create -fs APFS`.
3. Attach it with an explicit `-mountpoint` under the task root; never accept an
   automatic `/Volumes/...` mount or a mount outside the task root.
4. Capture and validate the exact attached device and mount path.
5. Refuse detach/fill operations unless both resolve beneath the task root and
   match the runner-owned device manifest.
6. Detach only that exact device; never use a broad device glob.
7. On failure, preserve the image, mount metadata, and logs for diagnosis.
8. On success, detach then remove only the validated task root.

No `sudo`, Disk Utility GUI automation, global mount changes, or destructive
cleanup command is allowed. Every child process has a bounded timeout.

## 8. Evidence contract

### 8.1 Canonical raw run

Raw D evidence lives only at:

```text
docs/evidence/phase0/D-vault/<run-id>/
```

The per-run directory is gitignored but remains on disk for DeepSeek review.
Do not duplicate it under `docs/evidence/runs/`, use symlinks, or commit raw
Vaults/images/logs. A small tracked README/index may document accepted run path,
candidate and hashes later, but it cannot replace raw evidence.

Required run contents:

```text
manifest.json
fault-matrix.json
recovery-switch.json
recovery-switch/<case>/...
vault-hashes-before.txt
vault-hashes-after.txt
recovery-reports/
backup-manifests/
provider-calls.json
event-counts.json
commands/
logs/
README.md
```

### 8.2 Manifest and check evidence

`manifest.json` must validate against the reviewed Phase 0 schema and contain
the authoritative candidate/source SHA, environment, commands, all 36 checks,
operator, intended reviewer, and computed verdict. D capacity is optional; if
present it must use the full capacity schema and is measurement only.

For every check, the evidence index must resolve from the run root and bind:

- expected, observed, duration, and status;
- command ID and exact command text;
- exit code, stdout path/hash/size, stderr path/hash/size;
- every artifact relative path/hash/size;
- the three-or-more repetitions and aggregate result.

All paths must be run-relative, remain inside the run after resolution, exist,
and match hash/size. The validator must fail closed with stable error codes for
missing/outside/hash/size mismatches. Secrets, host-private paths, Vault payload
text, and user data must not appear in logs.

### 8.3 Verdict and review

- The runner calculates verdict from check classes/statuses. A hand-edited PASS
  is invalid.
- Any D REQUIRED status other than PASS makes the D verdict FAIL/BLOCKED/NOT_RUN.
- DeepSeek randomly reruns at least 10% of cases. Any mismatch fails the round.
- `G-D` remains open until DeepSeek result review passes and Codex separately
  closes it.
- Do not create or update the Phase 0 aggregate `gate.json` to PASS in this task.

## 9. Governance transition from Bootstrap to D

The current validators intentionally enforce a Bootstrap-only repository. D
cannot weaken them ad hoc. ZCode must make an explicit phase-aware transition:

1. `validate_structure.py` accepts exactly `poc/d-vault`, requires the reviewed
   D packet/test plan, and preserves canonical paths, frozen upstream roadmap
   hashes, no-remote, no-submodule, no-symlink, and evidence-ignore checks.
2. `check_boundaries.py` keeps the complete approved Bootstrap subject/history
   chain, then permits only the D subjects in §10. It must keep database,
   Docker, Cloud-path, service-launcher, dependency-direction, and production
   import checks. It may not use a blanket “any subject after Bootstrap” rule.
3. Replace the Bootstrap `apps/* must contain only README` assertion only where
   needed. D should not add app code, so the assertion may remain for apps.
4. Permit standard-library production code under `storage/filesystem/` and
   D fixtures under `poc/phase0/D-vault/`; reject production imports from
   `poc`/`tests` and reject runtime fault switches.
5. Extend `.gitignore` and evidence validators for the canonical D raw-run path
   without changing or deleting the three Bootstrap evidence runs.
6. Extend schema fixtures with plan-like D positives and negative cases for
   missing checks, duplicate IDs, non-PASS REQUIRED with PASS verdict, missing
   command output, run-relative escape, missing artifact, bad hash, and bad size.

The governance transition is implementation work by ZCode, not permission for
Codex or DeepSeek to modify code.

## 10. Git and corrective-loop contract

### 10.1 Branch and initial commits

After DeepSeek preflight PASS, ZCode must:

1. Reconfirm clean `poc/bootstrap` at
   `c1c03292fbdf96ccae68c208bb318e3ff2e4bc09`.
2. Create `poc/d-vault` from that exact commit without remote operations.
3. Preserve the reviewed packet bytes/SHA.
4. Use focused, append-only commits. Approved subjects are exactly:

```text
chore: start LOCAL-P0-D vault PoC
feat: implement LOCAL-P0-D filesystem vault
test: add LOCAL-P0-D fault and recovery matrix
test: add LOCAL-P0-D evidence runner
```

The first commit records the reviewed packet, `test-plan.md`, phase-aware
governance transition, and `PROGRAM_STATE` transition to
`LOCAL-P0-D: IMPLEMENTING`. The same state-only edit records
`LOCAL-BOOT-01: GATE_PASS — CODEX ENGINEERING GATE` and must retain the explicit
disclaimer that this is not Owner acceptance, Phase 0 PASS, or release. Because
the Bootstrap `validate_structure.py` requires the
`LOCAL-BOOT-01: IMPLEMENTED_PENDING_REVIEW` substring, the first commit must
update that check to the phase-aware D status in the same commit; otherwise
`make check` cannot pass. Do not widen the check to accept arbitrary states.
Later commits implement production storage, tests, fault harness, and evidence
tooling. If fewer commits are sufficient, omit an unused later subject; do not
invent a replacement subject.

The first evidence-bearing candidate is the last applicable approved commit
after all code/tests are committed. Generate evidence only after recording its
full SHA. Evidence must not be staged or committed.

### 10.2 Corrective budget

After DeepSeek result review, ZCode may add at most three corrective commits
without new Owner approval, each using exactly:

```text
fix: correct LOCAL-P0-D vault PoC
```

Each corrective candidate gets a new run ID and complete new evidence. Old
commits and evidence remain unchanged. No amend, rebase, force-push, deletion,
repo rebuild, or evidence overwrite is allowed.

The corrective budget covers only defects in D implementation, D tests,
fixtures, validators, evidence paths/hashes, and D documentation already
authorized here. It may not add, remove, relabel, or waive a D check, change a
Phase 0 threshold, or expand D scope. It does not cover
product/architecture/Gate/threshold changes, real provider use,
secrets/credentials, license, public remote/release, Cloud changes, or
destructive Git operations. Those return to Codex; Owner is asked only when the
decision falls within the Owner contract.

After three corrective commits, stop and ask Codex for root-cause reassessment.
Do not request another mechanical Owner commit-count waiver.

## 11. Implementation and validation order

```text
DeepSeek preflight PASS
  -> create poc/d-vault from frozen base
  -> commit execution contract/test-plan/phase-aware validators
  -> implement durable primitives + event/blob/journal/projection
  -> implement recovery/activation + backup/restore + receipt boundary
  -> implement fault/APFS/fake-provider harnesses
  -> run focused deterministic tests
  -> commit candidate
  -> run full 3x fault/recovery matrix against candidate
  -> generate and validate raw evidence
  -> confirm Cloud zero modification and Local clean tracked state
  -> ZCode handoff
  -> DeepSeek independent result review + 10% rerun
  -> Codex later decides G-D
```

Minimum validation commands, discovered/adjusted to the final Makefile without
weakening their meaning:

```text
git diff --check
make validate-structure
make validate-schemas
make test
make lint-boundaries
make scan-secrets
make check
focused Vault unit/integration tests
D fault matrix runner --repetitions 3
D evidence validator <run-root>
```

Every command must preserve stdout, stderr, exit code, duration, and the exact
candidate. A command hidden behind `|| true` cannot support PASS.

## 12. Failure modes and required coverage

| Failure | Test | Handling | User-visible result |
|---|---|---|---|
| Crash before commit | D-F01..D-F10 | Clean orphan/temp; no event | Recoverable diagnostic |
| Crash after commit | D-F11..D-F15 | Roll forward projection/journal | Event remains visible |
| Disk full/detach | D-F16/D-F17 | Stop mutation; preserve whole Vault | Explicit filesystem error |
| External writer | D-F18/D-F19 | Identity/lock refusal | Locked/corruption message |
| Retry/disconnect | D-F20..D-F22 | Idempotency/checkpoint | One result/event |
| Torn tail | D-R01..D-R14 | Original/prefix activation | Recovery report, no silent edit |
| Non-tail corruption | Required subcases | Read-only recovery | Explicit repair/upgrade message |
| Backup drain timeout | Backup subcase | No consistent label/artifact | `backup.drain_timeout` |
| Restore interruption | Restore subcases | Whole old or verified new Vault | Recovery report |
| Provider receipt gap | Provider subcases | No silent retry | Possible-charge disclosure |

No listed failure may be silent. Any path with neither a machine test nor
explicit handling is a preflight/result-review defect.

## 13. Parallelization

This PoC shares the storage contract and evidence semantics, so separate
worktrees would create more merge risk than speed. ZCode should execute it in
one worktree, but may parallelize read-only test processes after the durable
primitives are frozen:

| Lane | Work | Depends on |
|---|---|---|
| A | Durable IO, event/blob/journal, projections | Governance transition |
| B | Recovery activation and corruption classification | Lane A contracts |
| C | Backup/restore and fake-provider receipt | Lane A contracts |
| D | Fault runners and evidence validator | Lanes A-C stable interfaces |

Execution is A, then B and C may proceed concurrently within the same ZCode
task, then D and the full matrix. Do not use multiple Git worktrees or merge
partially compatible storage implementations.

The mutation coordinator and recovery activation implementation must each carry
a compact inline ASCII state diagram matching §§4.3 and 4.4. These comments are
part of the safety contract: reviewers must be able to map every durable write,
rename, sync, and recovery transition to code without reconstructing it from
tests alone.

## 14. ZCode handoff contract

ZCode must report all fields, writing `None` where applicable:

```text
Task ID:
Role:
Status: IMPLEMENTED — PENDING DEEPSEEK REVIEW | BLOCKED | FAILED
Repository / worktree:
Branch:
Base commit:
Candidate commit:
Applicable plan/contract SHA-256:

Scope and context:
Completed work:
Files changed:
Commit chain and subjects:
Commands and exact results:
Raw evidence path and SHA-256:
Manifest totals and verdict:
D-F01..D-F22 result table:
D-R01..D-R14 result table:
Backup/restore/provider-window results:
Capacity measurements collected (not G-CAP):
Cloud zero-modification evidence:
Owner decisions used:
Plan deviations:
Known failures/blockers:
Explicitly not completed:
Risks and rollback:

Next role: DeepSeek
Next objective:
Complete next-role prompt:
```

The report must explicitly state: no real provider, no fees, no public remote,
no push/release, no Cloud change, no `G-D`, no Phase 0 PASS, no Owner acceptance,
and no later PoC started.

## 15. DeepSeek preflight contract

DeepSeek reviews this packet only. It may repair plan/contract defects in this
file, but must not write implementation, create the branch, or start ZCode.

Preflight must verify:

- Frozen base and input hashes; Bootstrap Gate basis; Cloud zero modification.
- All 36 IDs/classes and at-least-three-run rule.
- State machine, commit point, sync semantics, activation recovery, backup,
  restore, and receipt-window assertions.
- Safe APFS harness and explicit destructive-target guards.
- Production-shaped versus POC-only dependency direction.
- Phase-aware validator transition without weakening Bootstrap constraints.
- Evidence paths/schema/integrity/verdict/10% rerun contract.
- Exact Git subjects, candidate binding, three-commit corrective budget, and
  Owner escalation boundary.
- No accidental E/A/C/B/CAP/X, Cloud, provider, remote, or release scope.

PASS authorizes ZCode to execute this whole packet; it does not pass D.

## 16. DeepSeek result-review contract

After implementation, DeepSeek must independently verify candidate ancestry,
diff scope, old evidence immutability, raw evidence integrity, all 36 check
results, command/artifact resolution, computed verdict, test results, boundary
scans, Cloud zero modification, and a random rerun of at least four D cases
(at least 10%, including one D-R and one ENOSPC/detach case).

Any discrepancy is REVIEW FAIL. DeepSeek supplies one complete corrective ZCode
prompt within the remaining corrective budget. DeepSeek cannot announce `G-D`.

## 17. Prompt for the next role

```text
You are DeepSeek, the independent plan/contract reviewer for Neral Local.

Task ID: LOCAL-P0-D
Review type: implementation preflight only
Workspace: /Users/user/www.github.com/neral-local
Branch: poc/bootstrap
Base HEAD: c1c03292fbdf96ccae68c208bb318e3ff2e4bc09

Review this uncommitted task packet:
docs/roadmap/NERAL_LOCAL_P0_D_ZCODE_TASK_PACKET.md

First compute and report its SHA-256 and line count. Verify the repository and
all frozen input hashes in §1. Confirm tracked/staged state is clean apart from
the untracked task packet, remote/submodule/symlink counts are zero, Bootstrap
machine checks still pass, and Cloud tracked/staged diff is zero.

Audit the packet against the governance document and Phase 0 plan §§1, 3, 4, 9
and Appendix B. In particular verify all D-F01..D-F22 and D-R01..D-R14 IDs,
classes, repetitions, pass criteria, durable commit point, APFS sync/rename
semantics, torn-tail activation states, corruption classification, backup and
restore protocol, fake-provider receipt windows, safe fault harness, evidence
integrity, phase-aware governance transition, Git/candidate rules, corrective
budget, and prohibited scope.

You may modify only the task-packet document to repair plan/contract defects.
Do not modify implementation, schemas, validators, evidence, governance state,
Git history, or Cloud. Do not create poc/d-vault and do not start ZCode.

If any material ambiguity or conflict remains, Status=REVIEW FAIL and provide
exact findings plus a complete Codex correction prompt. If all issues are
closed, Status=LOCAL-P0-D TASK PACKET REVIEW PASS and provide the final packet
SHA-256, line count, modification summary, commands/results, risks, and one
complete ZCode execution prompt bound to that SHA.

PASS means only that the packet is executable. It is not implementation,
G-D, Phase 0 PASS, Owner acceptance, or release authorization.
```

## 18. Review completeness notes

### What already exists

- Bootstrap supplies schema validation, evidence fixtures, boundary/secret
  scans, and canonical repository structure. D extends these rather than
  creating a second governance stack.
- The authoritative Phase 0 document already freezes the Vault state machine,
  36 checks, recovery protocol, evidence fields, and stop conditions. This
  packet operationalizes them without changing the product contract.
- No product Vault implementation exists yet; `storage/filesystem/` is a README
  placeholder, so this task is not duplicating an existing runtime.

### NOT in scope

- UI/UX and product interaction: deferred to A/Phase 1.
- Production Core lifecycle/control socket: deferred to E; D uses a POC-only
  harness around production-shaped storage services.
- Security browser threat suite: deferred to C.
- Packaging, real BYOK, signing, notarization, Homebrew: deferred to B.
- Formal capacity Gate and promotion: deferred to CAP and X.

### Plan review summary

- Scope: one complete D PoC, accepted as specified.
- Architecture issues resolved: Bootstrap-only validators, Core-dependent test
  cases, raw evidence path, APFS destructive-target safety, and candidate/evidence
  ordering are explicitly contracted.
- Critical silent failure gaps: zero by contract; result review must verify.
- Parallelization: one worktree; B/C internal lanes only after A contracts.
- Owner decisions required now: none.

## GSTACK REVIEW REPORT

| Review | Trigger | Why | Runs | Status | Findings |
|---|---|---|---:|---|---|
| CEO Review | `/plan-ceo-review` | Scope & strategy | 0 | Not run | Existing Owner-approved Phase 0 scope retained |
| Codex Review | `/codex review` | Independent second opinion | 0 | Not run | DeepSeek preflight is the required outside review |
| Eng Review | `/plan-eng-review` | Architecture & tests | 1 | CLEAR | 5 plan issues resolved; 0 critical gaps; 0 unresolved decisions |
| Design Review | `/plan-design-review` | UI/UX gaps | 0 | Not applicable | D has no product UI scope |
| DX Review | `/plan-devex-review` | Developer experience | 0 | Not required | D is an internal reliability PoC |

- **UNRESOLVED:** 0
- **VERDICT:** Codex engineering plan review is clear; DeepSeek preflight remains mandatory before implementation.
