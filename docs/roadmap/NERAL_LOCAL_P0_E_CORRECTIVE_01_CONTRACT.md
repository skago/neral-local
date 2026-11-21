# Neral Local `LOCAL-P0-E-CORRECTIVE-01` Contract

| Item | Value |
|---|---|
| Task ID | `LOCAL-P0-E-CORRECTIVE-01` |
| Status | `PROPOSED — PENDING DEEPSEEK CONTRACT REVIEW` |
| Authoring / Gate role | Codex |
| Implementation role after review PASS | ZCode only |
| Independent reviewer | DeepSeek |
| Repository | `/Users/user/www.github.com/neral-local` |
| Branch | `poc/e-runtime` |
| D / E branch base | `23ffd00437c1ea62f319363f994fb06b2ab3696d` |
| Failed E engineering candidate | `4eec637771adbe2966813c70e26b6e9f2060ce99` |
| Current governance-only HEAD | `a3bb2e0dee4d0c51539ce1e893013036362968b9` |
| Corrective start | `a3bb2e0dee4d0c51539ce1e893013036362968b9` |
| Corrective budget | Up to 3 append-only commits |
| Corrective subject | `fix: correct LOCAL-P0-E runtime PoC` |

> This contract activates the existing E packet §11.3 post-review corrective
> budget. It is not executable until DeepSeek accepts the contract. It does not
> declare `G-E`, Phase 0 PASS, Owner acceptance, or release authorization.

## 1. Authority and immutable inputs

This contract is subordinate to:

| Input | SHA-256 / identity |
|---|---|
| E task packet | `13435a33662bc832381b235368f8aa3c9e0baab146ea3946d4d2b645a4ef7597` |
| Phase 0 plan | `6db6e3816631499ae34cdb17e5b0e91a2095fc3b1cc1dc6d21112fbe2613511c` |
| Program governance | `c7267d1e10bfd4def55bc3bc8537d57cdbbc8e446981503167b2efde0d76bbaa` |
| Accepted D manifest | `494d9235c58dd9cde8239cd55f7bd0a97e2b4cd5345c4a88ec26606c43332324` |
| Accepted D evidence index | `eab7dfc35b7485c31f39895b7019d6e5fa8d9bc2fcd767ca5c7a35c3a52af577` |
| Failed E manifest | `420088b5864d75a46463a9e4282dfc7459ab258bcd85b034e35f2c39020e91ff` |
| Failed E evidence index | `cd9f8b60f027fa542cbde839d89dc544067ab78e094ed63530b3d18ebefdd3b5` |

The DeepSeek result `LOCAL-P0-E RESULT REVIEW FAIL` is the review authority for
the nine findings below. Old candidate/evidence is diagnostic input only and
must never be relabeled PASS.

## 2. Findings and closure map

| # | Severity | Finding | Required closure |
|---:|---|---|---|
| 1 | HIGH | Packet §7 mandatory subcases are missing and the validator inventory is incomplete | Implement the exact §5 inventory, require every name/status, and delete-one-at-a-time negative tests |
| 2 | HIGH | E-05 used `simulated_exit=8`; actual older/newer CLI calls exited 0 | Use real CLI/control interactions; older/newer/malformed protocol exits 8; no simulated exit may satisfy a check |
| 3 | HIGH | E-11/E-13/E-14 did not exercise active mutation, second signal, or restart recovery | Real synchronized child processes, real signals, D-backed mutation/recovery, and observable ordering |
| 4 | HIGH | E-16/E-17 forced barrier booleans true and had no real content proof | Remove forced truth; derive consistency from real D backup/export artifacts under active mutation |
| 5 | HIGH | E-01/E-24 permission cases were absent | Execute all runtime/descriptor/lock/socket wrong-mode and denial cases |
| 6 | HIGH | `104800Z` was deleted contrary to retention contract | Preserve the canonical disclosure as an irrecoverable process nonconformance; never fabricate or recreate data |
| 7 | HIGH | Core bound a raw TCP socket and never started uvicorn | Run the pinned uvicorn minimal ASGI app in the Core PID and prove real HTTP/lifecycle behavior |
| 8 | MEDIUM | Two finalize commits violated the at-most-one planned subject | Preserve history; record the process deviation; use only the exact corrective subject below |
| 9 | MEDIUM | Many checks had zero mandatory subcases; E-21 collapsed distinct leak sources | Populate every check's assigned inventory and retain source/sink-specific redaction evidence |

No finding may be closed by changing expected text, weakening a REQUIRED check,
copying a simulated value into evidence, or accepting a summary boolean that is
not recomputed from raw artifacts.

## 3. Authorized scope and prohibitions

### 3.1 Authorized corrective scope

- `apps/core/` and `apps/cli/` only as needed to correct uvicorn lifecycle,
  protocol mismatch, signals, D-backed mutation, backup/export, permissions,
  and observable error behavior.
- `packages/contracts/` for the E evidence index and runtime/control contracts.
- `poc/phase0/E-runtime/` for real process/fault/evidence orchestration.
- `tests/runtime/` and `tests/governance/` for focused, semantic, validator, and
  negative regression tests.
- `tools/governance/` only for phase-aware validation of this exact corrective
  history and evidence contract.
- `PROGRAM_STATE.md` only to record the reviewed FAIL, duplicate-finalize
  deviation, missing-run nonconformance, corrective status, and immutable-run
  retention. No positive Gate/acceptance claim is allowed.

### 3.2 Prohibited

- Any D candidate/evidence modification or D contract weakening.
- A/C/B/CAP/X, Phase 1 product work, static/product Web, or C security claims.
- Provider calls, keys, credentials, fees, database/Redis/Docker/Node runtime,
  public remote, push, deployment, release, or Cloud modification.
- Amend, rebase, reset, force-push, commit deletion, repository rebuild, or
  evidence overwrite/deletion.
- Recreating `104800Z`, inventing its files/hashes/counts, or representing its
  disclosure as retained raw evidence.
- Adding a fourth corrective commit under this contract.

## 4. Git and evidence mechanics

1. Continue from governance-only HEAD
   `a3bb2e0dee4d0c51539ce1e893013036362968b9`; do not detach, reset, or rebuild.
2. Add at most three commits. Every corrective commit subject is exactly:

   ```text
   fix: correct LOCAL-P0-E runtime PoC
   ```

3. Suggested work-surface grouping:
   - corrective 1: production runtime/CLI semantics and focused process tests;
   - corrective 2: mandatory inventory, evidence runner/index/validator, and
     negative fixtures;
   - corrective 3: optional in-scope stabilization plus governance disclosure.
4. The **first corrective commit** must add this DeepSeek-reviewed corrective
   contract at the exact reviewed SHA and update the canonical
   `PROGRAM_STATE.md` record with: the E result-review FAIL, the corrective
   start, the duplicate-finalize process deviation, and the strengthened
   `104800Z` irrecoverable-missing disclosure from §8. It must verify and retain
   `OWNER_DECISIONS.md` byte-identical at SHA-256
   `a3d94e2b1472b6c7b0c05e90d769736b2fec8f7af2a6a8deb00db1301f203fb3`;
   no new Owner decision or `OWNER_DECISIONS.md` content change is authorized.
   These are the required canonical governance records for the corrective.
5. Fewer commits are preferred when coherent. Empty or scope-padding commits
   are forbidden.
6. The final used corrective commit is the new engineering candidate. Generate
   evidence only after it exists. No commit may follow that evidence run in
   this corrective cycle.
7. Every attempted run receives a new UTC directory and is retained even if it
   aborts before manifest/index. Never reuse `104904Z` through `105154Z`.
8. A failed evidence attempt that requires another corrective remains in place;
   the next candidate receives another new run.
9. Manifest and index bind the exact final corrective candidate. ZCode reports
   `CORRECTIVE_IMPLEMENTED — PENDING DEEPSEEK RESULT REVIEW`, never `G-E PASS`.

The two existing `chore: finalize LOCAL-P0-E candidate` commits are an accepted
historical process deviation only for preservation purposes. They are not
ratified as contract-conforming and set no precedent.

## 5. Exact mandatory-subcase inventory

The validator owns one canonical mapping from every E check to the exact names
below. Runner, tests, and validator import or mechanically compare against that
single mapping so their inventories cannot drift. Every listed subcase must be
present exactly once and have `status: PASS`; unknown names do not replace a
missing required name.

### E-01 — descriptor/runtime permissions

- `runtime-dir-0700`
- `descriptor-0600`
- `runtime-lock-0600`
- `vault-lock-0600`
- `other-user-descriptor-read-denied`
- `parent-dir-wrong-mode-repair-or-fail-closed`
- `descriptor-wrong-mode-repair-or-fail-closed`

### E-02 — dead/stale descriptor startup

- `missing-descriptor`
- `truncated-descriptor-json`
- `descriptor-extra-field-rejected`
- `dead-pid-no-open`
- `dead-pid-stale-bundle-retained`
- `dead-pid-new-core-started`

### E-03 — PID reuse safety

- `pid-reuse-unrelated-sleeper`
- `wrong-executable-path-rejected`
- `same-basename-different-inode-rejected`
- `unrelated-process-not-signalled`

### E-04 — executable identity

- `executable-bytes-changed-rejected`
- `executable-missing-rejected`
- `executable-hash-permission-error-fail-closed`

### E-05 — protocol validation by actual CLI

- `protocol-older-cli-exit-8`
- `protocol-newer-cli-exit-8`
- `malformed-handshake-cli-exit-8`
- `handshake-timeout-cli-nonzero-no-mutation`

### E-06 — full stale predicate

- `live-pid-failed-handshake-no-cleanup`
- `valid-pid-temporary-socket-timeout-no-cleanup`
- `stale-vault-lease-no-steal`
- `partial-stale-predicate-no-quarantine`
- `all-stale-predicates-failed-quarantine-once`

### E-07 — same-Vault double start

- `sequential-second-start-same-instance`
- `simultaneous-start-barrier-one-core`
- `second-start-opens-same-port`
- `opener-failure-exit-4-no-second-core`

### E-08 — different-Vault double start

- `same-runtime-different-vault-exit-4`
- `different-vault-no-lock-steal`
- `different-vault-no-write`

### E-09 — occupied/uninitialized Vault

- `independent-vault-lease-owner-exit-4`
- `invalid-lease-owner-no-steal`
- `occupied-vault-no-write`
- `uninitialized-vault-exit-3-no-side-effects`

### E-10 — idle/before-listen SIGINT

- `idle-sigint-exit-130-within-5s`
- `idle-sigint-descriptor-and-leases-cleaned`
- `sigint-before-listen-no-published-descriptor`

### E-11 — SIGINT with real in-flight mutation

- `active-mutation-observed-in-flight-before-sigint`
- `sigint-before-d-commit-drains-to-safe-point`
- `sigint-after-d-commit-before-response-no-duplicate`
- `new-mutation-rejected-while-draining`
- `sigint-exit-130-within-10s`

### E-12 — SIGTERM with real in-flight mutation

- `active-mutation-observed-in-flight-before-sigterm`
- `sigterm-drains-to-safe-point`
- `sigterm-exit-0-within-10s`
- `drain-timeout-preserves-recoverable-state`

### E-13 — real double SIGINT

- `first-sigint-enters-draining`
- `second-sigint-delivered-to-same-validated-pid`
- `double-sigint-immediate-exit-130`
- `double-sigint-next-start-recovers-once`

### E-14 — real SIGKILL and next start

- `sigkill-during-d-backed-mutation-exit-137`
- `sigkill-next-start-runs-d-recovery-before-listen`
- `sigkill-next-start-no-committed-loss`
- `sigkill-next-start-no-duplicate-event`

### E-15 — checkpoint restart

- `checkpoint-durable-before-restart`
- `checkpoint-resume-uses-same-idempotency-key`
- `checkpoint-resume-no-duplicate-business-event`

### E-16 — real backup barrier

- `backup-active-mutation-drains`
- `backup-new-mutation-rejected`
- `backup-competing-export-rejected`
- `backup-failure-reopens-admission`
- `backup-manifest-max-sequence-and-chain-match-source`
- `backup-snapshot-file-hashes-match-manifest`

### E-17 — real export barrier

- `export-active-mutation-drains`
- `export-new-mutation-rejected`
- `export-competing-backup-rejected`
- `export-failure-reopens-admission`
- `export-max-sequence-and-chain-match-source`
- `export-files-count-and-hashes-match-manifest`

### E-18 — browser/opener lifecycle

- `opener-process-exits-core-survives`
- `browser-close-core-survives`
- `browser-close-background-task-completes`
- `second-start-reopens-same-instance`

### E-19 — reset-session

- `reset-session-while-running-invalidates-old-session`
- `reset-session-while-stopped-exit-0`
- `old-session-after-reset-returns-401`
- `new-bootstrap-after-reset-succeeds`

### E-20 — restart session invalidation

- `core-restart-invalidates-all-old-sessions`
- `old-session-after-restart-returns-401`
- `new-bootstrap-after-restart-succeeds`

### E-21 — source- and sink-specific redaction

- `sentinel-api-key-redacted`
- `sentinel-header-redacted`
- `sentinel-body-redacted`
- `sentinel-vault-path-redacted`
- `sentinel-bootstrap-token-redacted`
- `sentinel-error-envelope-redacted`
- `stdout-stderr-logs-descriptor-manifest-index-evidence-zero-matches`

### E-22 — uvicorn loopback and port behavior

- `requested-test-port-occupied-fallback`
- `os-selected-free-port-recorded`
- `uvicorn-healthz-http-200`
- `listener-127-0-0-1-only`
- `no-0-0-0-0-or-ipv6-wildcard-listener`

### E-23 — no second daemon and unsupported CLI

- `status-success-and-error-no-persistent-child`
- `doctor-success-and-error-no-persistent-child`
- `backup-success-and-error-no-persistent-child`
- `export-success-and-error-no-persistent-child`
- `logs-success-and-error-no-persistent-child`
- `reset-session-success-and-error-no-persistent-child`
- `unauthorized-init-exit-2-no-side-effects`
- `unsupported-stop-open-daemon-restore-upgrade-no-side-effects`
- `all-short-command-process-groups-cleaned`

### E-24 — socket permissions and protocol robustness

- `control-socket-0600`
- `control-socket-parent-0700`
- `other-user-control-connect-denied`
- `socket-wrong-mode-repair-or-fail-closed`
- `socket-parent-wrong-mode-repair-or-fail-closed`
- `unknown-command-rejected-no-core-crash`
- `malformed-json-rejected-no-core-crash`
- `partial-json-rejected-no-core-crash`
- `oversized-json-rejected-no-core-crash`
- `duplicate-request-id-rejected-no-core-crash`
- `client-disconnect-no-core-crash`
- `control-timeout-no-core-crash`

## 6. Validator closure contract

The detailed index schema remains structural; semantic validation must also:

1. Require exactly E-01..E-24, all `REQUIRED`, with no duplicates or extras.
2. Require the complete §5 name set for each check using set equality, not
   count-only or subset logic.
3. Reject duplicate subcase names and any required subcase whose status is
   FAIL/BLOCKED/NOT_RUN/missing.
4. Reject a check PASS if any repetition, subcase, command, raw assertion, or
   derived summary fails.
5. Validate every command/artifact as a regular, non-symlink, run-relative file
   with recomputed path containment, SHA-256, and size.
6. Require at least three real repetitions for E-02..E-18 and E-22..E-24.
7. Cross-check exit/signal summaries against raw process wait status and command
   logs. `simulated_exit`, manually copied exits, or prose-only observations
   cannot satisfy E-05 or E-10..E-14.
8. Cross-check uvicorn version, server startup, `/healthz` response, listener
   socket, Core PID, and lifecycle trace.
9. Cross-check barrier summaries against source Vault sequence/hash, snapshot or
   export manifest, actual output files, gate timestamps, in-flight counts, and
   rejected/competing operations.
10. Compute PASS/verdict from raw results. Code patterns equivalent to
    `condition or True`, `consistent = status == PASS`, hard-coded
    `single_core=True`, or unconditional zero leak counts are forbidden.

Negative tests must start from one fully valid synthetic E index and, one
mutation at a time, prove rejection for:

- each individual mandatory name removed;
- duplicate and unknown subcase names;
- every non-PASS subcase status;
- missing/failed repetition;
- wrong actual exit or signal;
- missing stdout/stderr/artifact;
- unsafe/symlink/missing path and wrong hash/size;
- false uvicorn/listener/process count;
- barrier sequence/hash/file mismatch;
- redaction source or sink match;
- candidate/source/D-evidence mismatch;
- PASS manifest/index with any semantic failure.

## 7. Semantic implementation requirements

### 7.1 Actual uvicorn minimal ASGI lifecycle

- Replace the raw TCP listening socket with pinned `uvicorn==0.32.1` serving
  `AsgiLifecycleApp` on `127.0.0.1`.
- Uvicorn runs inside the one Core process; it must not create a second daemon.
- Core owns signal handling and coordinates uvicorn graceful shutdown without
  letting uvicorn install a competing signal policy.
- Port 0/default and occupied test-port fallback must publish the actual bound
  socket port into the descriptor.
- Recovery completes before uvicorn starts accepting HTTP. Evidence performs a
  real HTTP GET `/healthz` and receives 200 from the same Core PID.
- No raw AF_INET listener outside uvicorn is permitted. AF_UNIX control socket
  remains separate.

### 7.2 E-05 actual protocol mismatch

- Start controlled old/new/malformed handshake servers on task-owned AF_UNIX
  sockets and invoke the real CLI executable/module.
- Old and new protocol versions and malformed protocol identity each produce
  actual CLI exit `8`, captured from process wait status.
- Timeout produces the packet-defined nonzero unavailable/conflict result and
  no mutation/open/cleanup.
- Remove `simulated_exit` from pass criteria and reject it if present as the
  sole evidence.

### 7.3 E-11/E-13/E-14 real process semantics

- E-11 synchronizes on an actual D-backed mutation after the mutation gate's
  in-flight counter becomes at least one, then sends SIGINT to the revalidated
  Core PID. It proves drain/admission/event integrity from raw state.
- E-13 holds the first-signal drain at a deterministic barrier, verifies the
  DRAINING transition, sends the second SIGINT to the same revalidated PID,
  observes exit 130, then starts a new Core and proves one recovery.
- E-14 sends SIGKILL during a D-backed mutation, observes shell-visible 137,
  starts a new Core process, and proves D recovery completes before uvicorn
  listen/health/open. Event count/hash/idempotency prove no committed loss or
  duplicate.
- Arbitrary sleep is not proof. Use explicit ready/in-flight/draining/recovery
  barriers with bounded timeouts.

### 7.4 E-16/E-17 real barriers and content

- Use a real D Vault with known pre-barrier sequence/hash and an actual active
  mutation synchronized through the mutation gate.
- Backup/export begins through the running Core control socket, drains the
  active mutation, rejects a new mutation, and rejects the competing snapshot
  operation.
- E-16 verifies the actual D backup manifest, every snapshot file hash/size,
  and max sequence/chain against the source safe point.
- E-17 writes actual export files plus a manifest and verifies file count,
  hashes, max sequence, and chain against the same safe-point rules.
- Injected backup/export failure must reopen admission and must not label a
  partial output consistent.
- `drained` and `consistent` are derived from these artifacts; no forced boolean
  or PASS-derived consistency is allowed.

### 7.5 E-01/E-24 real permissions

- Create wrong-mode runtime parent, descriptor, locks, socket parent, and socket
  under a task-owned directory; verify repair to exact modes or fail closed.
- Use a safe platform permission probe for other-user read/connect denial. If
  the environment cannot create a second OS user, the probe must demonstrate
  mode/ownership denial without sudo and record that method; it may not silently
  mark PASS.
- Protocol robustness cases use the real control server and prove the Core
  remains alive after each malformed client.

## 8. Evidence retention and immutable old runs

The following existing run directories remain byte-for-byte unchanged. The
tree digest is defined only by this canonical algorithm:

1. The fixed run list is processed in the listed order; future runs are not
   included in these old-run digests.
2. Recursively inspect every descendant. Any symlink or non-directory,
   non-regular-file entry is an error.
3. For each regular file, build an object with its run-root-relative POSIX path,
   SHA-256 of the exact file bytes, and byte length.
4. Sort objects by the UTF-8 bytes of `path`, ascending.
5. Serialize each object as one UTF-8 JSON line using `ensure_ascii=False`,
   `sort_keys=True`, and separators `(',', ':')`, followed by exactly one LF.
6. Concatenate the lines with no header or footer. The tree digest is SHA-256
   of those bytes. An empty run therefore hashes the empty byte string.

The independently runnable canonical implementation is:

```python
from pathlib import Path
import hashlib
import json

ROOT = Path("docs/evidence/phase0/E-runtime")
RUNS = (
    "2026-11-21T104904Z",
    "2026-11-21T104936Z",
    "2026-11-21T105007Z",
    "2026-11-21T105053Z",
    "2026-11-21T105154Z",
)

for run in RUNS:
    run_dir = ROOT / run
    if not run_dir.is_dir():
        raise SystemExit(f"missing run directory: {run_dir}")
    records = []
    for path in run_dir.rglob("*"):
        if path.is_symlink():
            raise SystemExit(f"symlink forbidden: {path}")
        if path.is_dir():
            continue
        if not path.is_file():
            raise SystemExit(f"non-regular entry forbidden: {path}")
        data = path.read_bytes()
        records.append({
            "path": path.relative_to(run_dir).as_posix(),
            "sha256": hashlib.sha256(data).hexdigest(),
            "size_bytes": len(data),
        })
    records.sort(key=lambda item: item["path"].encode("utf-8"))
    payload = b"".join(
        (json.dumps(
            item,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        ) + "\n").encode("utf-8")
        for item in records
    )
    print(
        run,
        hashlib.sha256(payload).hexdigest(),
        len(records),
        sum(item["size_bytes"] for item in records),
    )
```

Canonical output from that exact implementation is:

| Run | Tree digest | Files | Bytes |
|---|---|---:|---:|
| `2026-11-21T104904Z` | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` | 0 | 0 |
| `2026-11-21T104936Z` | `0dba7181e5ca37ba16b90bb24ed0431f234f03026b36f85baa549a04342c8cf5` | 20 | 85698 |
| `2026-11-21T105007Z` | `92aa6337c240905efeca407e514d94b1ea8f06262cdc7242760f5f60fb7b0e75` | 20 | 86058 |
| `2026-11-21T105053Z` | `f58a11e11dcc70cecb43d237b214aacd1a7bef26868568770bdc2ae58a2a741a` | 20 | 86058 |
| `2026-11-21T105154Z` | `eaa0db5723010f8c8a46bf6c7a1be803079b9df39bfc3d6a2aea16a578c505dc` | 20 | 86058 |

`2026-11-21T104800Z` is irrecoverably missing. The existing PROGRAM_STATE
disclosure must remain and must be strengthened to state:

- deletion was a process nonconformance;
- raw files, manifest/index, hashes, file count, and byte count are UNKNOWN and
  must not be guessed;
- the directory must not be recreated;
- the disclosure is not evidence of any PASS and cannot satisfy retention;
- all new attempted runs are retained from creation onward.

The failed E manifest/index and all D evidence hashes remain unchanged.

## 9. Required tests and commands

### 9.1 Focused tests

At minimum add or strengthen tests for:

- each §5 mandatory subcase using real behavior appropriate to its check;
- delete-each-name and non-PASS-each-name validator loops;
- actual CLI protocol old/new/malformed/timeout exits;
- real uvicorn `/healthz`, loopback listener, actual descriptor port, and clean
  shutdown in the Core PID;
- E-11 active mutation signal synchronization;
- E-13 two-signal delivery and next-start recovery;
- E-14 SIGKILL and recovery-before-listen ordering;
- E-16 D backup manifest/source/file consistency under write pressure;
- E-17 export manifest/source/file consistency under write pressure;
- wrong-mode permission and malformed control-client survival;
- no hard-coded/forced semantic summary values;
- immutable old-run tree digests and `104800Z` non-fabrication disclosure.

### 9.2 Required command set

Record command, exit, duration, stdout, and stderr for:

```text
git diff --check
make validate-structure
make validate-schemas
make test
make lint-boundaries
make scan-secrets
make check
focused runtime tests
focused governance/evidence tests
full E process/fault matrix
actual E evidence validator
old-run tree-digest verification
Cloud HEAD and tracked/staged zero-diff verification
```

No command may be hidden behind `|| true`. Expected-failure fixtures must
assert their exact nonzero exit/error code.

## 10. Fresh evidence acceptance

The new run must contain:

- exactly 24 REQUIRED checks, E-01..E-24, all PASS;
- every §5 mandatory name exactly once and PASS;
- raw command logs and per-check artifacts with path/hash/size;
- actual uvicorn version/lock hash, same-PID server proof, listener and HTTP
  response evidence;
- actual signal process wait status, lifecycle ordering, D event/hash state;
- real backup/export manifests and content hashes;
- permission and protocol raw probes;
- derived summaries traceable to raw artifacts;
- exact final corrective candidate binding;
- computed verdict, never hand-edited.

Any REQUIRED check/repetition/subcase/artifact that is missing, simulated,
forced, FAIL, BLOCKED, or NOT_RUN makes the run FAIL. A self-reported PASS is
not a review result.

## 11. DeepSeek result review requirements

After implementation, DeepSeek must independently:

1. Verify the append-only chain, exact subjects, budget <=3, candidate/HEAD,
   clean tracked/staged state, no remote/submodule/tracked symlink, and Cloud
   zero diff.
2. Recompute old-run tree digests and verify `104800Z` remains absent but
   canonically disclosed without invented fields.
3. Inspect that uvicorn, protocol, signals, barriers, permissions, and validator
   fixes are real and no forced truth/simulation remains.
4. Delete every mandatory name one at a time in temporary run copies and obtain
   deterministic validator rejection; change representative statuses/hashes/
   sizes/paths/exits/signals/barrier values and obtain rejection.
5. Run all six Make targets and focused runtime/governance suites.
6. Randomly rerun at least eight semantic cases, including mandatory E-05,
   E-11, E-13, E-14, E-16, E-17, one of E-01/E-24, and one additional check.
7. Confirm the new manifest/index binds the corrective candidate and all old
   candidate/evidence remains unchanged.

DeepSeek reports PASS/FAIL only. Codex closes `G-E` separately after a PASS.

## 12. Stop and escalation conditions

Stop and return to Codex if:

- three corrective commits are consumed without closing every finding;
- real uvicorn and Core signal ownership cannot coexist without changing the
  frozen lifecycle contract;
- a real D mutation/backup/export cannot satisfy the evidence contract;
- the implementation would require weakening a check, changing a threshold,
  changing security/data boundaries, using provider credentials/fees, modifying
  Cloud, public release, or destructive Git.

Owner is not needed for ordinary in-scope runtime, fixture, validator, evidence,
test, or governance corrections authorized here.

## 13. Completion boundary

Until DeepSeek accepts this contract, ZCode must not start. After contract PASS,
DeepSeek provides the one executable ZCode prompt binding the reviewed contract
SHA. After ZCode completes, the result returns to DeepSeek, then Codex.

At all times before a separate Codex final Gate:

```text
G-E: NOT_PASSED
Phase 0: NOT_PASSED
Owner acceptance: NOT_GRANTED
LOCAL-P0-A/C/B/CAP/X: NOT_STARTED
public release: NOT_AUTHORIZED
```
