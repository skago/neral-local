# Neral Local `LOCAL-P0-E-REMEDIATION-02` Contract

| Item | Value |
|---|---|
| Task ID | `LOCAL-P0-E-REMEDIATION-02` |
| Status | `PROPOSED — PENDING DEEPSEEK PREFLIGHT` |
| Author / Gate controller | Codex |
| Implementation role after preflight PASS | ZCode only |
| Independent reviewer | DeepSeek |
| Repository | `/Users/user/www.github.com/neral-local` |
| Branch | `poc/e-runtime` |
| D / E branch base | `23ffd00437c1ea62f319363f994fb06b2ab3696d` |
| Remediation start / preserved HEAD | `8c96b6078222e1e235b2ceee041ef25a788e52fa` |
| Failed evidence candidate | `5f320a3dcb050809682b80bfed5d7567b87bfd6a` |
| Owner authority | `OD-P0-E-REMEDIATION-02 — APPROVED 2026-11-21` |
| Planned budget | At most 6 append-only commits |
| Review-corrective budget | At most 3 append-only commits after first DeepSeek result review |

> This is one large E remediation task. It is not executable until DeepSeek
> preflight passes. It does not authorize `G-E`, Phase 0 PASS, Owner acceptance,
> release, another Phase 0 PoC, or any history rewrite.

## 1. Authority and fixed inputs

| Input | SHA-256 / identity |
|---|---|
| Parent E task packet | `13435a33662bc832381b235368f8aa3c9e0baab146ea3946d4d2b645a4ef7597` |
| Corrective-01 contract | `619254d116cd0c6a84814e9eb175cc94f2c2d1ae5170c4af777d3972fdb27f48` |
| Phase 0 plan | `6db6e3816631499ae34cdb17e5b0e91a2095fc3b1cc1dc6d21112fbe2613511c` |
| Program governance | `c7267d1e10bfd4def55bc3bc8537d57cdbbc8e446981503167b2efde0d76bbaa` |
| Canonical Owner decisions with OD-P0-E-REMEDIATION-02 | `6821456ee0db40251eed55cba8677cecd4a3c3e91f5a354d4b4cde2b0ef4e59b` |
| Canonical PROGRAM_STATE after preflight state correction | `554aff09f190c8c00066a4652601986107625b1a88fa61e6a8acaa4d135143db` |
| Accepted D manifest | `494d9235c58dd9cde8239cd55f7bd0a97e2b4cd5345c4a88ec26606c43332324` |
| Accepted D evidence index | `eab7dfc35b7485c31f39895b7019d6e5fa8d9bc2fcd767ca5c7a35c3a52af577` |
| Failed E manifest | `f19201ad69d37253a5326b4a1b2ec25a0c57200c9a535cfb4f21758cb503090a` |
| Failed E index | `50a4f50d1e890d7dafcd189223fe1f8385720bec1be4a2fe1fb151cc83c43f19` |
| Dirty patch | `da2aca486b2ff8c900719b74152ad40c09027e009e1aa81f34a81066d4388085` |
| Dirty provenance | `6fd76cc638bab17754746e20182b6e91b40ce699d8e19fb89365dbbdda7a0d36` |

The E packet and Corrective-01 contract remain authoritative except where this
Owner-approved remediation explicitly replaces their exhausted Git budgets and
adds the findings in §2. No check, threshold, mandatory name, or safety boundary
is weakened.

## 2. Triggering review and required closure

DeepSeek reported `LOCAL-P0-E RESULT REVIEW FAIL` for candidate `5f320a3...`
and run `2026-11-21T122327Z`:

| # | Severity | Finding | Closure required here |
|---:|---|---|---|
| 1 | CRITICAL | Four correctives exceeded the three-commit budget; `8c96b60` followed evidence | Preserve history, canonically correct the false Owner claim, use the new budgets, and generate a new candidate/run with no post-evidence planned commit |
| 2 | HIGH | E-09 expected 4 but observed 0 and passed | Two runtime roots, one Vault; actual second start must exit exactly 4; validator rejects any mismatch |
| 3 | HIGH | Lease was per runtime, not Vault-root writer lock | One Vault-root `writer.lock` is authoritative across all runtime roots |
| 4 | HIGH | Primary `start` spawned and returned | Primary start becomes the foreground Core and returns only after signal-driven shutdown; second start reuses and returns |
| 5 | HIGH | PROGRAM_STATE had conflicting old/current values | One authoritative current state plus clearly historical reviewed-FAIL records |
| 6 | HIGH | Five uncommitted fixes were not in candidate/evidence | Preserve original patch, audit each file, and bind adopted/superseded changes to the new candidate |
| 7 | MEDIUM | `8c96b60` falsely claimed prior Owner direction | Canonical Owner record states that claim was inaccurate and the commit is only a preserved process deviation |

The run `122327Z` remains reviewed FAIL even if its raw manifest says PASS.

## 3. Immutable history and old evidence

### 3.1 Git history

Preserve these commits and their order:

```text
9eda940249cab30cab2a0b8da97b74d29b572470
7132743d297718ab1911b6a84e5ae1437639025d
5f320a3dcb050809682b80bfed5d7567b87bfd6a
8c96b6078222e1e235b2ceee041ef25a788e52fa
```

`8c96b60` is not retroactively authorized. Its inaccurate commit prose is
superseded only by `OWNER_DECISIONS.md`; history is not edited.

### 3.2 Evidence

- Preserve all E run directories from `104904Z` through `122327Z` unchanged.
- Preserve the `104800Z` irrecoverable-missing disclosure. Do not recreate or
  invent its path contents, hashes, counts, or sizes.
- Preserve the failed manifest/index hashes in §1.
- Preserve accepted D evidence unchanged; a regression run never rewrites it.
- Every new attempted run is created under a new UTC ID and retained from
  directory creation, even if it aborts before manifest/index.

## 4. Pre-existing dirty-worktree provenance

Before governance/contract authoring, Codex captured:

```text
docs/evidence/phase0/E-runtime/
  2026-11-21T133012Z-remediation02-dirty-provenance/
    dirty-working-tree.patch
    provenance.json
```

The patch is the exact output of `git diff --binary -- <five paths>` at HEAD
`8c96b60`. ZCode preflight must validate both artifact hashes and every file's
HEAD/working SHA and size against `provenance.json` before touching a dirty
file.

| Path | Working SHA-256 | Disposition required |
|---|---|---|
| `apps/cli/neral_cli/commands.py` | `aa3dfb7cd350050c1229e7330f6c05947fb7c423c2700130b4429cba2261d3a2` | audit foreground design; adopt only reviewed portions |
| `apps/core/neral_core/main.py` | `d661a842e8b2d8ff0e922d2f8eeb77a735a2e9c77ad7cc22ee032e9613a5a314` | audit Vault lease/barrier ownership; adopt only safe portions |
| `poc/phase0/E-runtime/evidence_runner.py` | `eddfedc56ef7a7c1a51dd4d5d4e50acfdcd2b1feede6f732a83ddd491650d76d` | audit semantic validation additions |
| `poc/phase0/E-runtime/matrix_runner.py` | `f1a0055a854f9b7721c4b0ef18183003365f3e1d3b103bede280b7d2c9146983` | audit E-09/foreground/barrier cases |
| `storage/filesystem/neral_vault/backup.py` | `836f4d07d51ce991644d8601c905c8dd05d6b58b053aef05f06acf0a705f0f5f` | do not adopt `already_drained` unless ownership is proven safe |

ZCode must produce `disposition.json` in the first remediation evidence area,
with one row per file: `adopted`, `modified`, or `superseded`, rationale, final
candidate path/hash, and tests. No dirty change may be silently discarded or
blindly committed.

## 5. Scope and prohibitions

### 5.1 Authorized

- Core/CLI lifecycle, Vault lease integration, runtime/process fixtures,
  evidence runner/index/validator, tests, boundary validators, and accurate
  governance state required by this contract.
- A narrow backward-compatible change under `storage/filesystem/neral_vault/`
  only to provide safe reentrant ownership of the existing Vault-root
  `writer.lock`. It must preserve all D behavior and pass full D regression.
- The reviewed remediation contract, Owner decision, PROGRAM_STATE, and dirty
  provenance references in the first planned commit.

### 5.2 Forbidden

- A/C/B/CAP/X or Phase 1 implementation.
- Product/Gate/threshold/security/data-boundary expansion.
- Provider traffic, credentials, fees, database/Redis/Docker/Node runtime,
  Cloud tracked/staged changes, public remote, push, deploy, or release.
- Amend/rebase/reset/force-push, old-run deletion/overwrite, or D evidence
  regeneration.
- A production environment variable that disables browser/open/security
  behavior. Tests use explicit injected adapters or the documented test-only
  `--no-open` seam.
- Boolean flags such as `already_drained` that allow a callee to release a
  caller-owned lifetime writer lease without an ownership token/depth check.

## 6. Canonical Vault-root writer lease

### 6.1 Single authority

`<resolved-vault-root>/writer.lock` is the only cross-runtime writer authority.
`runtime.lock` remains one-runtime identity protection. A runtime-local
`vault.lock` may remain an observable compatibility file but never proves or
grants Vault ownership.

```text
runtime A ─┐
           ├──> resolved Vault/writer.lock ──> exactly one owning Core
runtime B ─┘
```

The lock path is derived from the resolved, identity-validated Vault root. A
symlinked spelling of the same Vault must contend on the same resolved lock.

### 6.2 Reentrant ownership model

Use one `Vault` instance inside a Core. Its writer-lock state tracks:

- owning PID;
- open lock FD;
- nonnegative reentrancy depth;
- resolved Vault identity/root.

Rules:

1. Core startup performs the outermost nonblocking acquisition (`depth 0→1`)
   before recovery/listen/open. Busy means exact exit `4` and no Vault write.
2. Calls through the same object/PID may acquire reentrantly (`depth n→n+1`).
3. Each callee releases only its own depth. Only `depth 1→0` unlocks/closes the
   FD. Underflow, foreign PID, different object/root, or inactive token fails
   closed.
4. Mutation coordinator, recovery, backup, and export inside the running Core
   use that same owned Vault object. They may not open a second Vault instance
   and accidentally bypass/release the lifetime lease.
5. Core shutdown releases the final depth exactly once after listeners and
   in-flight work are safe. Crash/SIGKILL relies on OS FD release and next-start
   D recovery.
6. A stopped-Core CLI operation creates its own Vault object, acquires depth 1,
   completes, and releases to 0.
7. Forked/inherited ownership is rejected by PID mismatch.

The implementation may use a validated ownership token instead of a depth
counter only if it proves these identical invariants. A naked
`already_drained=True` bypass is not acceptable.

### 6.3 Required lease tests

- two runtime roots + exact same Vault path;
- two runtime roots + symlink/real spellings of the same Vault;
- second Core actual exit 4 and no descriptor/listener/Vault write;
- original Core PID/descriptor/event hashes unchanged;
- after original clean exit, second runtime can acquire and start;
- mutation nested acquire/release leaves lifetime depth held;
- backup/export success and injected failure leave lifetime depth held;
- SIGINT/SIGTERM release once; SIGKILL permits later acquisition;
- no FD leak, negative depth, deadlock, or premature unlock;
- independent process probe cannot flock `writer.lock` while Core runs.

## 7. Foreground `neral start`

### 7.1 Primary start

When no valid Core exists, the CLI process becomes the Core foreground process
by calling the Core composition directly or replacing itself without spawning a
detached/persistent child. Required behavior:

- terminal command stays running while Core is running;
- descriptor PID identifies that foreground process;
- SIGINT reaches Core, drains, and command exits 130;
- SIGTERM reaches Core, drains, and command exits 0;
- no orphan child, parent waiter, ignored-signal shim, daemon, or shell respawn;
- browser/open is attempted at most once after recovery/listen/bootstrap;
- `--no-open` is a test-only explicit seam, not an ambient production bypass.

### 7.2 Second start

When a valid same-Vault Core exists, a new short-lived CLI process:

1. validates PID/executable/handshake/Vault identity;
2. requests exactly one `bootstrap.create`;
3. performs at most one injected/open action;
4. returns 0 without starting a Core or changing the existing Core PID/port;
5. cannot enter a `/bootstrap` or shell restart loop.

Different Vault or occupied same Vault without a reusable matching descriptor
returns 4 and performs no open/write/kill/steal.

### 7.3 Foreground tests

- primary start remains alive for an observation window and owns descriptor;
- SIGINT and SIGTERM exact exits and cleanup;
- three sequential second starts each return once, keep one Core, and produce
  one bootstrap/open record each;
- opener failure returns the packet-defined outcome without spawning a Core;
- shell harness proves primary start cannot return 0 and immediately respawn;
- process-group scan proves no persistent child after shutdown.

## 8. E-09 fail-closed contract

Use real processes, not a shared runtime or simulated lock:

```text
Core A: runtime-a + Vault V -> acquires V/writer.lock -> READY
CLI B:  runtime-b + Vault V -> attempts new Core -> exits exactly 4
```

All of these must be raw-evidence assertions:

- A is alive and owns the actual Vault-root lock;
- runtime roots are distinct and resolved;
- B process wait status is exactly 4, never `(0, 4)`;
- B creates no READY descriptor/listener and appends no event;
- A PID/instance/port remains unchanged;
- a third independent flock probe fails while A lives;
- after A exits cleanly, B can start and acquire the same lock;
- all three repetitions satisfy the same result.

Validator requirements:

- E-09 PASS requires each mandatory subcase and repetition;
- observed exit must equal expected exit 4;
- prose saying exit 4 cannot override raw exit 0;
- any `(0, 4)`, `simulated_exit`, absent process status, same runtime root, or
  missing lock-owner artifact is a deterministic FAIL.

## 9. Barrier, backup/export, and D preservation

The Core mutation gate and Vault writer lease are different layers:

```text
admission gate -> drain in-flight Core mutations -> reentrant Vault operation
               -> verify snapshot/export -> reopen admission
```

- Backup/export are mutually exclusive through a Core-owned barrier mutex.
- New mutation and competing snapshot operation are actually rejected while
  closed; no forced boolean or PASS-derived summary.
- Backup uses the same Core-owned Vault object and reentrant lease. A callee may
  not release the outer Core depth.
- Failure at drain/copy/manifest/export verification reopens admission but
  leaves the lifetime writer lease held.
- Source sequence/hash, manifest, output files, byte sizes, and hashes are
  independently compared.
- Any storage change runs all D storage/governance tests, D fault/recovery
  focused suites, and the accepted D evidence validator. Accepted D evidence
  itself remains byte-identical.

## 10. Existing 119-subcase and semantic contract

Corrective-01's exact E-01..E-24 inventory of 119 mandatory names remains
fully required. Remediation-02 adds no substitute names and removes none.

The new candidate must also retain and re-prove:

- actual uvicorn minimal ASGI `/healthz` 200 in the one foreground Core PID;
- D recovery before listen/open;
- E-05 actual old/new/malformed protocol exits;
- E-11 real in-flight mutation before SIGINT;
- E-13 two real SIGINT deliveries;
- E-14 SIGKILL/137 and recovery-before-listen;
- E-16/E-17 real content-consistent barrier evidence;
- E-01/E-24 modes/denial/protocol robustness;
- E-21 distinct redaction sources and all sinks;
- E-23 authorized/unsupported CLI and no persistent child;
- exact set-equality validator, delete-each-name and non-PASS negative loops;
- run-relative regular-file path/hash/size integrity and candidate binding.

## 11. Governance state contract

`PROGRAM_STATE.md` must have one current E status only. Historical records may
name old candidates but must begin with explicit `Historical reviewed-FAIL` or
`Superseded`; they may not look like a second current status.

Before implementation, that one authoritative status is
`LOCAL-P0-E: REMEDIATION_02_AUTHORIZED_PENDING_CONTRACT_REVIEW — ZCode blocked
pending contract review`. The legacy `LOCAL-P0-E: IMPLEMENTING` text may appear
only as an explicitly non-status validator-compatibility literal outside the
Status block until a later authorized validator update; it is not a second
current or historical state.

The first planned commit records:

- `OD-P0-E-REMEDIATION-02` and this reviewed contract;
- candidate `5f320a3...` / run `122327Z` RESULT REVIEW FAIL;
- `8c96b60` over-budget/post-evidence deviation and inaccurate Owner prose;
- dirty provenance path and hashes;
- current state `REMEDIATION_02_IMPLEMENTING`;
- G-E/Phase 0 NOT_PASSED and A/C/B/CAP/X NOT_STARTED.

Before the final planned candidate, set current state to
`REMEDIATION_02_IMPLEMENTED_PENDING_RESULT_REVIEW`, record the preallocated new
run ID, and state that the engineering candidate is the final used planned
commit whose exact SHA is bound by the later manifest/index. Do not attempt an
impossible self-referential commit SHA.

No planned commit follows evidence. Exact candidate/run/hash values are given
in the ZCode handoff and evidence. A later reviewed governance seal, if needed,
requires separate Codex authorization and is never the evidence candidate.

## 12. Git budget and sequencing

### 12.1 Planned remediation

From `8c96b60`, use at most six append-only commits. Every subject is exactly:

```text
fix: complete LOCAL-P0-E remediation
```

Recommended work surfaces:

1. reviewed contract + Owner/state governance; dirty files remain untouched;
2. Vault-root reentrant lease and full D regression;
3. foreground CLI/Core and second-start semantics;
4. E-09 plus barrier/process semantic matrix;
5. evidence validator/negative fixtures/provenance disposition;
6. optional final stabilization and pre-evidence candidate.

The first commit must revalidate the dirty provenance before staging docs and
must not accidentally stage the five dirty code files. Subsequent commits must
record each dirty file's disposition.

Generate evidence only after the final used planned commit. If a pre-review run
fails and a planned slot remains, retain the run, append the next planned fix,
and generate a new run. Once a run is submitted for DeepSeek result review, the
planned phase is closed.

### 12.2 Post-review mechanical corrections

After the first DeepSeek Remediation-02 result review, at most three corrections
are preauthorized, each subject exactly:

```text
fix: correct LOCAL-P0-E remediation
```

Each behavior/evidence change receives a new candidate and run; old ones remain.
These commits cannot change product scope, Gates, thresholds, security/data
boundaries, provider/cost/license/Cloud/release rules, or Git history.

## 13. Evidence contract

The final new run must include:

- manifest/index bound to the exact final planned candidate;
- 24 REQUIRED checks and all 119 mandatory names PASS;
- dirty-provenance `disposition.json` and preserved patch hashes;
- foreground PID/process tree, start duration, signal exits, bootstrap count;
- Vault-root lock path/owner/probe, runtime-a/runtime-b, exact E-09 exit 4;
- lock-depth/token transitions across mutation/backup/export/shutdown/crash;
- D regression command logs and accepted D evidence hash verification;
- uvicorn/listener/HTTP, signal, barrier, permission, protocol, redaction,
  session, and process artifacts required by parent contracts;
- every command's exit/duration/stdout/stderr and artifact path/hash/size;
- computed verdict with no simulated or forced truth.

Every attempted run directory is retained. Evidence generation must refuse a
dirty tracked/staged worktree other than the gitignored run it is creating.

## 14. Validation commands

At minimum record:

```text
git diff --check
make validate-structure
make validate-schemas
make test
make lint-boundaries
make scan-secrets
make check
focused CLI/Core foreground process tests
focused E-09 two-runtime/one-Vault tests
focused Vault writer lease/reentrancy tests
full D storage regression and D evidence validator
full E process/fault matrix
full E evidence validator and negative fixtures
old-run/provenance hash verification
Cloud HEAD and tracked/staged zero-diff verification
```

Expected-failure tests assert exact nonzero codes; no command is hidden with
`|| true`.

## 15. DeepSeek reviews

### 15.1 Contract preflight

Before ZCode, DeepSeek verifies Owner authority, dirty provenance, Git budgets,
lease/foreground/E-09 design, D preservation, state/evidence contracts, and
that no existing dirty file was changed after provenance capture.

### 15.2 Result review

DeepSeek independently verifies:

- append-only subjects/budgets and no post-evidence commit;
- provenance and per-file disposition;
- fresh candidate/run binding and all old runs unchanged;
- real cross-runtime lock contention and exact E-09 exit 4;
- foreground start and exact SIGINT/SIGTERM behavior;
- lock reentrancy without deadlock/premature release;
- all 119 mandatory subcases and semantic negative fixtures;
- full D regression, six Make targets, and Cloud zero diff.

Random reruns include E-09 in all three repetitions, one foreground SIGINT, one
foreground SIGTERM, backup, export, SIGKILL recovery, one permission case, and
one protocol mismatch.

DeepSeek reports PASS/FAIL only. Codex separately decides `G-E`.

## 16. Stop conditions

Stop and return to Codex if:

- six planned commits are exhausted before first result review;
- three post-review corrections are exhausted;
- the only solution weakens D, E, a mandatory name, or a security/data boundary;
- writer ownership cannot be made safe without a broader storage redesign;
- any old run/evidence/provenance artifact changes;
- provider, cost, credential, Cloud, public release, or destructive Git is
  required.

Do not ask Owner for routine in-scope implementation, test, validator, fixture,
evidence, or governance repairs within these budgets.

## 17. Handoff format

ZCode and DeepSeek reports use the standard fields: Task ID, Role, Status,
repository, branch, base/start, candidate/HEAD, applicable contract hashes,
scope/context, findings/completed work, modified files, commit chain/subjects,
commands/results, evidence paths/hashes, dirty disposition, Owner decisions,
deviations, blockers/incomplete items, risks/rollback, and one next-role prompt.

ZCode status is only:

```text
REMEDIATION_02_IMPLEMENTED — PENDING DEEPSEEK RESULT REVIEW
```

It must not claim `G-E`, Phase 0 PASS, Owner acceptance, or release.

## 18. Completion boundary

Until a later Codex final Gate:

```text
G-E: NOT_PASSED
Phase 0: NOT_PASSED
Owner acceptance: NOT_GRANTED
LOCAL-P0-A/C/B/CAP/X: NOT_STARTED
public release: NOT_AUTHORIZED
```
