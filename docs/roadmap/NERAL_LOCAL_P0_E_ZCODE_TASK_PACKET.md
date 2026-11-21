# Neral Local `LOCAL-P0-E` ZCode Task Packet

| Item | Value |
|---|---|
| Task ID | `LOCAL-P0-E` |
| Phase | Phase 0 / E Core and runtime lifecycle |
| Status | `PROPOSED — PENDING DEEPSEEK PREFLIGHT` |
| Authoring role | Codex |
| Implementation role | ZCode only |
| Independent reviewer | DeepSeek |
| Repository | `/Users/user/www.github.com/neral-local` |
| Fixed D engineering candidate / E branch point | `23ffd00437c1ea62f319363f994fb06b2ab3696d` |
| Required implementation branch | `poc/e-runtime` |
| Public remote/release | Forbidden |
| Provider/fees | No provider call, key, credential, account, or fee |

> This packet authorizes one complete E PoC after DeepSeek preflight passes. It
> is not Owner acceptance, Phase 0 PASS, public release approval, or permission
> to begin A/C/B/CAP/X. Codex writes the contract; ZCode alone implements it;
> DeepSeek independently reviews it.

## 1. Authority and fixed inputs

ZCode and DeepSeek must verify these inputs before any implementation change:

| Input | SHA-256 / commit |
|---|---|
| D engineering candidate / E branch point | `23ffd00437c1ea62f319363f994fb06b2ab3696d` |
| D candidate parent | `207192246108f62d87ee224d87f5cc59fd83580c` |
| D remediation base | `ad99faf4aeb8ea7ab55e3ae10c55d6be17ea8446` |
| Cloud read-only base | `a710122a2ca8e75c4d1f22e8e9176b7f182785cd` |
| Accepted D manifest | `494d9235c58dd9cde8239cd55f7bd0a97e2b4cd5345c4a88ec26606c43332324` |
| Accepted D evidence index | `eab7dfc35b7485c31f39895b7019d6e5fa8d9bc2fcd767ca5c7a35c3a52af577` |
| D task packet | `edadf7d06eeb75bb364338af1c99433dfcc5f954ed4fbb3ad039ff1e1d13ff9f` |
| Phase 0 plan | `6db6e3816631499ae34cdb17e5b0e91a2095fc3b1cc1dc6d21112fbe2613511c` |
| Program governance | `c7267d1e10bfd4def55bc3bc8537d57cdbbc8e446981503167b2efde0d76bbaa` |
| Pre-E `PROGRAM_STATE.md` with canonical OD reference | `ecc8c8dc877ee4607d6da678141aa830f6d0b03fa58e7119442e0a411af51947` |
| `OWNER_DECISIONS.md` with canonical seven-clause decision | `a3d94e2b1472b6c7b0c05e90d769736b2fec8f7af2a6a8deb00db1301f203fb3` |
| Owner decision | `OD-P0-E-INIT-01 — APPROVED 2026-11-21` |

The accepted D run is:

```text
docs/evidence/phase0/D-vault/2026-11-21T080644Z/
```

It is immutable input. E may call D Vault APIs and inspect copies in
task-owned temporary directories, but may not edit the D candidate, D packet,
accepted D evidence, or weaken any D invariant.

The Phase 0 plan §§3.2.1 and 5.1–5.8 are authoritative for E. This packet
specializes execution, evidence, and Git mechanics without changing the 24
REQUIRED checks. `OD-P0-E-INIT-01` is the sole explicit timing deviation: the
production `neral init` contract in Phase 0 §5.3 is deferred to P0-B after P0-C,
because provider configuration, instance-secret persistence, Keychain behavior,
and installation experience must be decided and tested together. The final
product still requires the complete command. Any other conflict is a preflight
failure; neither reviewer nor implementer may silently choose a weaker
interpretation.

## 2. Entry, exit, and stop conditions

### 2.1 Entry conditions

DeepSeek preflight must confirm all of the following before ZCode creates the E
branch or changes implementation files:

1. `poc/d-vault` HEAD is exactly the fixed D candidate, with the accepted D
   evidence hashes above and all retained D runs unchanged.
2. Codex has recorded `LOCAL-P0-D / G-D ENGINEERING GATE PASS` in its final-gate
   report. This is an engineering Gate only, not Owner acceptance or Phase 0
   PASS.
3. The only uncommitted paths are this Codex-authored task packet plus the
   canonical `OWNER_DECISIONS.md` and `PROGRAM_STATE.md` updates that persist
   `OD-P0-E-INIT-01`; staged state is empty, and there is no remote, submodule,
   or tracked symlink. Any other path is a preflight failure.
4. Cloud is at the fixed base and has tracked/staged diff zero.
5. `make validate-structure`, `make validate-schemas`, `make test`,
   `make lint-boundaries`, `make scan-secrets`, and `make check` pass at the D
   candidate.
6. This packet contains E-01..E-24 exactly once as top-level REQUIRED checks.
7. OD-3 and PR-1..PR-5 remain unnecessary for E. Their absence cannot skip or
   downgrade a check.
8. No product choice, Gate threshold, security/data boundary, paid service,
   credential, license, public remote/release, Cloud change, or destructive Git
   action beyond the already approved `OD-P0-E-INIT-01` timing deviation is
   required.

ZCode may start only after DeepSeek reports
`LOCAL-P0-E TASK PACKET PREFLIGHT PASS` and binds this file's reviewed SHA-256.

### 2.2 Exit conditions

Implementation is ready for DeepSeek result review only when:

- one production-shaped foreground Core owns the runtime and Vault writer
  leases; no CLI command creates a second long-lived process;
- E-01..E-24 are all `REQUIRED`, all executed, and all `PASS` in one fresh
  candidate-bound run;
- descriptor identity, PID reuse, executable replacement, protocol mismatch,
  stale recovery, double start, signal/drain/recovery, backup/export barrier,
  session lifecycle, log redaction, loopback binding, and socket permissions are
  evidenced end to end;
- every check records expected, observed, duration, command IDs, stdout/stderr,
  and artifact path/SHA-256/size;
- the manifest and detailed E evidence index validate fail-closed, including
  negative fixtures;
- focused tests and all six repository Make targets pass;
- Cloud remains unchanged and no real provider, fee, public remote, push, or
  release occurred;
- ZCode reports `IMPLEMENTED — PENDING DEEPSEEK RESULT REVIEW`, never `G-E PASS`.

### 2.3 Stop conditions

Stop, preserve all commits and runs, and report `BLOCKED` or `FAIL` if:

- process identity cannot be proven strongly enough to avoid signaling or
  cleaning up the wrong process;
- a second long-lived Core appears, a short command leaks a child, or two
  writers can reach one Vault;
- a committed D event is lost, duplicated, or made inconsistent during signal,
  crash, restart, backup, or export;
- the Core opens/listens before D recovery completes;
- a REQUIRED check would need weakening, reclassification, omission, or a
  production-only test bypass;
- implementation requires DB/SQLite/PostgreSQL/Redis/Docker/Node runtime,
  launchd/background daemon, real provider traffic, elevated privilege,
  Cloud modification, public remote/release, or destructive Git history;
- E work requires deciding C security policy rather than preserving a narrow
  lifecycle seam for C.

## 3. Scope and exclusions

### 3.1 In scope

- Production-shaped Core lifecycle and composition under `apps/core/`.
- Production-shaped CLI commands and adapters under `apps/cli/`.
- Runtime descriptor, control protocol, lifecycle/error contracts under
  `packages/contracts/`.
- Reuse of the accepted D Vault implementation under `storage/filesystem/`;
  E may add a narrow runtime adapter only where D exposes no suitable seam.
- E process/fault fixtures, fake browser opener, synthetic requests, clock and
  signal harnesses, and evidence runner under `poc/phase0/E-runtime/`.
- Focused Core/CLI/runtime tests under `tests/`.
- Phase-aware governance schemas, validators, fixtures, evidence docs, and
  `PROGRAM_STATE.md` transition needed for this exact task.
- Measurements useful to later CAP work, clearly marked observational and never
  used to claim `G-CAP`.

### 3.2 Explicitly out of scope

- Static/product Web implementation and `G-A`.
- Host/Origin/CSRF/DNS-rebinding/cross-port/browser-cookie hostile testing and
  `G-C`; E provides lifecycle hooks only.
- BYOK, Ollama, OpenAI-compatible providers, real keys, OD-3, network provider
  traffic, or fees.
- Packaging, Apple signing/notarization, Homebrew, clean-Mac installation,
  PR-1..PR-5, public CI, remote, push, release, or `G-B`.
- Capacity Gate, 10k dataset qualification, or `G-CAP`.
- User, account, quota, billing, monitoring, admin, Cloud API, Cloud database,
  Cloud source reuse, or Cloud deployment.
- SQLite, PostgreSQL, Redis, Docker, Node server/runtime, launchd, daemon mode,
  native GUI, `restore`, `upgrade`, or migration of real user data.
- Phase 1 product endpoints, product orchestration, or product UI.
- Production `neral init`, instance-secret persistence, provider configuration,
  or Keychain writes. These are deferred together to P0-B after P0-C by
  `OD-P0-E-INIT-01`.

### 3.3 CLI contract boundary

E implements `start`, `status`, `doctor`, `backup`, `export`, `logs`, and
`reset-session`. By `OD-P0-E-INIT-01`, production `init` is not implemented in
E and is deferred intact to P0-B after P0-C.

- `start` opens a page through an injected LaunchServices adapter and remains
  the foreground Core.
- `start` against an uninitialized Vault exits `3`; it must not initialize the
  Vault or create an instance secret, provider config, or Keychain entry.
- E tests may create synthetic Vaults only through a POC-ONLY fixture that calls
  the accepted public D Vault API. Production code may not import, expose, or
  install that fixture.
- `init` in E is an unauthorized-command negative contract: it exits `2` and
  starts no Core, writes no Vault data, and creates no secret, provider config,
  or Keychain item.
- A second `start` is the supported way to open the already-running instance.
- `stop` is deliberately unsupported; Ctrl+C/SIGTERM is the stop contract.
- A standalone `open` command is deliberately unsupported in Phase 0. The
  internal `bootstrap.create` control command exists only for second `start`.
- Negative CLI tests must prove `stop`, `open`, `--daemon`, `restore`, and
  `upgrade` cannot kill, spawn, or mutate a Core.

This resolves the generic “start/stop/status/open/doctor” phrase and the
Owner-approved `init` timing deviation without silently adding an unsafe
shutdown command or a partial security contract.

## 4. Existing assets and ownership

### 4.1 What already exists

- D Vault: durable events, recovery, writer coordination, backup, projections,
  receipts, blobs, and filesystem error contracts.
- Governance: Phase 0 manifest schema, D detailed index pattern, structure and
  boundary validators, secret scanner, and evidence negative-test patterns.
- Skeleton directories: `apps/core`, `apps/cli`, `poc/phase0/E-runtime`, and
  `packages/contracts`.
- No Core server, CLI implementation, runtime descriptor/control socket, or E
  evidence runner exists yet. ZCode must not pretend README skeletons are code.

### 4.2 Dependency direction

```text
apps/cli  ───────> packages/contracts <────── apps/core
    │                                           │
    │ JSONL over AF_UNIX                        │ lifecycle + mutation gate
    └───────────────────────────────────────────┘
                                                │
                                                v
                                      storage/filesystem (D Vault)

poc/phase0/E-runtime ──> public Core/CLI seams only
tests                 ──> public seams or explicit test adapters
production modules    -X-> poc/ or tests/
```

Runtime composition may depend on product-agnostic contracts and D storage.
Storage must not import Core, CLI, PoC, or tests. CLI must not directly mutate a
running Vault; it uses the control socket. No production module imports a fault
injector.

## 5. Canonical E architecture

### 5.1 Production-shaped modules

Names may vary after preflight review, but responsibilities must remain clear:

```text
apps/core/neral_core/
  main.py              foreground composition root
  lifecycle.py         state machine and shutdown coordinator
  runtime_identity.py  descriptor, executable identity, stale quarantine
  control.py           bounded JSONL Unix-socket server
  mutation_gate.py     accepting/in-flight/barrier coordination
  recovery.py          D recovery-before-listen composition
  sessions.py          in-memory lifecycle seam for reset/restart tests
  browser.py           injected bootstrap/open adapter
  logging.py           structured redaction

apps/cli/neral_cli/
  main.py              parser, exit mapping, JSON/text output
  commands.py          start/status/doctor/backup/export/logs/reset-session
  control_client.py    bounded JSONL Unix-socket client

packages/contracts/
  runtime descriptor/control/error schemas or typed contracts

poc/phase0/E-runtime/
  process children, fixtures, signal/crash controller, fake browser,
  mutation-pressure client, evidence runner, negative-evidence fixtures
```

The HTTP server is **uvicorn**, as specified by Phase 0 §5.4. It must be a
direct dependency with an exact version in `pyproject.toml` and `uv.lock`; a
range, transitive-only dependency, alternate server, custom server, or Node
runtime is not authorized. E supplies only a minimal ASGI lifecycle surface.
FastAPI, static assets, product routes, and the A composition remain out of
scope. ZCode must record the pinned uvicorn version and lockfile hash in the
evidence environment and dependency artifact.

### 5.2 Runtime files and permissions

```text
~/Library/Application Support/Neral Local/runtime/   0700
  instance.json                                      0600
  control.sock                                       0600
  runtime.lock                                       0600
  vault.lock                                         0600
  stale/<UTC>-<instance-id>/                         0700
```

`instance.json` contains exactly the plan-required identity fields: PID, port,
128-bit random instance ID, UTC start time, protocol version, Vault ID,
executable path and SHA-256, app version, and control-socket path. It is written
temp -> full sync -> atomic replace -> parent-directory sync. Runtime paths and
logs must not expose the absolute Vault path in user-visible or evidence text.

### 5.3 Descriptor validation and process safety

A descriptor is valid only if all of these agree:

1. the PID is alive;
2. the process executable identity matches the recorded path;
3. current executable SHA-256 matches the recorded value;
4. the control handshake returns the same instance ID, protocol version, and
   Vault ID;
5. the Vault lease is held by that same validated instance.

Never kill, signal, open, clean, or steal based only on PID or descriptor text.
PID reuse, executable replacement, fake descriptor, wrong protocol, and wrong
Vault identity are first-class failures. Stale quarantine is allowed only when
the plan's complete invalidity predicate is proven; quarantine preserves the
old descriptor/lock evidence and is never silent deletion.

### 5.4 Control protocol

- JSON Lines over `AF_UNIX`; no TCP control listener.
- Request: `{cmd, request_id, args?}`.
- Response: `{ok, request_id, data}` or `{ok:false, request_id, error}`.
- Maximum request/response size and one-request timeout are bounded; the plan's
  control timeout is 5 seconds.
- Socket and parent directory permissions are fail-closed.
- Commands are exactly `status`, `doctor`, `backup`, `export`, `reset-session`,
  and `bootstrap.create`.
- There is no `shutdown` command.
- Unknown command, malformed JSON, oversized input, partial line, wrong
  protocol, replayed request ID, and disconnected client must fail without
  crashing or mutating the Core.

### 5.5 Core state machine

```text
ABSENT
  -> STARTING
  -> RUNTIME_LOCKED
  -> VAULT_LOCKED
  -> RECOVERING_D
  -> LISTENING_LOOPBACK
  -> READY
  -> BOOTSTRAP_CREATED
  -> OPENED/RUNNING

RUNNING
  -> BARRIER_BACKUP or BARRIER_EXPORT
  -> RUNNING

RUNNING -- first SIGINT/SIGTERM --> DRAINING
DRAINING -> CHECKPOINTED -> STOPPING -> STOPPED
DRAINING -- second signal -------> FORCED_EXIT
RUNNING  -- SIGKILL/crash -------> process gone; durable intent remains
next STARTING -------------------> RECOVERING_D -> READY
```

Every transition emits one structured lifecycle trace event with timestamp,
instance ID, prior/current state, reason, in-flight count, and redacted outcome.
The Core must complete D recovery before listening or opening a browser.

### 5.6 Start and single-instance algorithm

1. Resolve configured Vault and version without creating a second runtime.
2. Try `runtime.lock` non-blocking.
3. If unavailable, validate descriptor/process/handshake/Vault identity.
4. Valid same-Vault instance: request `bootstrap.create`, pass its short-lived
   value to the injected opener through memory/stdin rather than argv, open the
   same instance, return 0, and leave no child.
5. Invalid candidate: quarantine only when every plan-required stale condition
   is met; otherwise return the appropriate conflict/version/security error and
   do not signal or delete anything.
6. Acquire the D Vault writer lease. A valid same-Vault owner may be opened;
   an invalid/different owner returns 4 and is not displaced.
7. Run D recovery, bind only `127.0.0.1` on an OS-selected free port, atomically
   publish the descriptor, register signals, then become READY/open.
8. A test-only explicit port may exercise conflict fallback, but production
   default remains port 0 and never binds LAN or IPv6 wildcard.

### 5.7 Signal, drain, and recovery algorithm

- Signal handlers perform no long I/O; they only increment signal state and
  wake the event loop/coordinator.
- First SIGINT/SIGTERM closes the mutation admission gate. New mutations return
  503/`shutting_down`; existing work reaches a D-safe commit/checkpoint within
  10 seconds.
- Clean idle SIGINT exits within 5 seconds. SIGINT/SIGTERM during mutation leave
  no half event or committed loss.
- Drain writes recovery/checkpoint state, closes HTTP/control listeners,
  removes the descriptor durably, releases Vault/runtime leases, and exits with
  the exact status: first SIGINT after drain exits `130`; first SIGTERM after
  drain exits `0`.
- A second SIGINT forces immediate exit `130`. The next start uses D recovery
  before service and produces no duplicate event.
- SIGKILL is uncatchable and has shell-visible exit `137`; the next start
  follows the same recovery rule.
- Browser close has no lifecycle authority and does not cancel background work.

### 5.8 Mutation, backup, and export barriers

One gate owns mutation admission and both snapshot operations:

```text
mutation request -> admission -> in-flight counter -> D safe point -> release
backup/export    -> close admission -> drain -> snapshot/export -> reopen
```

- Backup and export are mutually exclusive.
- When the Core runs, CLI backup/export must use the control socket; direct
  live-Vault access is forbidden.
- When stopped, CLI may use the accepted D read-only snapshot/export seam and
  must not start a Core.
- During a barrier, mutations fail 503/`backup_in_progress` (the chosen Phase 0
  behavior) rather than queue unbounded work.
- Evidence records barrier start/end, drained in-flight count, rejected count,
  max sequence/hash, snapshot/export hashes, and reopening outcome.

### 5.9 Session and browser seam

E proves lifecycle only:

- sessions are opaque, in-memory, scoped to one Core instance;
- `reset-session` invalidates every current session and rotates the lifecycle
  token/CSRF seam; old cookie receives 401 and a new `bootstrap.create` flow
  succeeds;
- Core restart invalidates all sessions;
- bootstrap material is never placed in argv, descriptor, logs, or evidence;
- the fake opener records only redacted instance/port/result metadata.

Cryptographic cookie attributes, Host/Origin/CSRF enforcement, DNS rebinding,
cross-port/browser-extension hostile tests, and Safari fallback remain C. E
must not claim they passed.

## 6. REQUIRED check matrix

Every top-level row is `REQUIRED`. Each check must have a dedicated test and an
evidence record with expected, observed, duration, command IDs, stdout/stderr,
artifact references, and aggregate status. Repetition is required where
process timing or concurrency can vary; at minimum E-02..E-18 and E-22..E-24
run three independent repetitions.

| ID | Scenario | Required expected result | Minimum evidence |
|---|---|---|---|
| E-01 | Descriptor permissions | Runtime dir `0700`; descriptor/locks/socket `0600`; other-user probe denied or platform-safe permission assertion proves denial | mode/owner report, denied probe |
| E-02 | Dead PID | No page opens; stale bundle retained; one new Core starts | old/new identity, quarantine tree, opener ledger |
| E-03 | PID reuse | Executable/handshake mismatch is rejected; unrelated process remains alive and unsignaled | process fixture, before/after PID identity |
| E-04 | Executable replaced | SHA mismatch rejects connection and requests reinstall; no cleanup/kill | recorded/current hashes, process survival |
| E-05 | Protocol mismatch | CLI exits 8 and does not connect/mutate/open | handshake transcript, exit JSON |
| E-06 | Stale lock recovery | Recovery occurs only when PID, identity, handshake, and Vault lease all fail; each partial-failure combination refuses cleanup | predicate matrix and stale bundle |
| E-07 | Double start, same Vault | Second returns 0, opens same instance, and only one long-lived Core/PID/port exists | concurrent start ledger, process tree |
| E-08 | Double start, different Vault | Second returns 4 and neither steals lease nor writes either Vault | two-Vault hashes, locks, process tree |
| E-09 | Vault lease occupied | Returns 4 and writes nothing | before/after Vault hashes, lease owner |
| E-10 | Idle SIGINT | Clean exit `130` within 5s; descriptor removed; leases released | expected/observed signal and exit, duration, termination timeline, filesystem state |
| E-11 | SIGINT during mutation | Admission closes; in-flight commit reaches safe point within 10s; exit `130`; no half/duplicate event | expected/observed signal and exit, duration, event/hash counts, drain report |
| E-12 | SIGTERM during mutation | Same integrity/drain result as E-11, but clean exit is `0` | expected/observed signal and exit, duration, termination report |
| E-13 | Double SIGINT | Second causes immediate exit `130`; next start recovers exactly once | both signals, expected/observed exit, duration, recovery report, event diff |
| E-14 | SIGKILL | Shell-visible exit `137`; next start recovers before listen/open; no committed loss | expected/observed signal and exit, duration, crash/restart trace, D validation |
| E-15 | Task checkpoint restart | Checkpoint resumes safely and creates no duplicate business event | checkpoint and idempotency ledger |
| E-16 | Backup barrier | New mutation rejected; snapshot manifest max sequence/hash is consistent under write pressure | barrier ledger, D backup manifest/hash |
| E-17 | Export barrier | Export represents one consistent max sequence and file set | export manifest, source/export hashes |
| E-18 | Browser closes | Core remains alive; background task completes; second start reopens same instance | fake-browser close/open ledger and task result |
| E-19 | Reset session | Old cookie/token gets 401; fresh bootstrap creates a working session | redacted session-reset ledger |
| E-20 | Core restart session | Every prior session is invalid after restart | pre/post instance/session result |
| E-21 | Log redaction | Sentinel API key, request/body text, bootstrap/session material, and absolute Vault path have zero matches | sentinel inventory and scan output |
| E-22 | Port conflict | Core selects another loopback port; no LAN/wildcard listener | socket table, descriptor port, conflict fixture |
| E-23 | No second daemon | status/doctor/backup/export/logs/reset-session exit without a new persistent Core or leaked child; `init` is not counted as implemented | before/after process tree and PIDs |
| E-24 | Control socket permissions | Socket is `0600`; other-user/permission probe cannot connect | mode/owner report and denied connection |

No check may be marked PASS from a unit test alone when its contract is
process-, signal-, permission-, or filesystem-observable.

## 7. Mandatory subcases and failure paths

These subcases attach to the listed checks and do not increase the authoritative
total of 24. The E evidence validator must require their names and PASS status:

| Check | Mandatory subcases |
|---|---|
| E-01/E-24 | parent dir wrong mode; descriptor wrong mode; socket wrong mode; permission repair or fail-closed behavior |
| E-02/E-06 | missing descriptor; truncated JSON; extra field; dead PID; live PID with failed handshake; valid PID with temporary socket timeout; stale Vault lease; partial stale quarantine |
| E-03 | PID reuse with unrelated sleeping process; wrong executable path; same basename/different inode; prove no signal sent |
| E-04 | executable bytes changed after descriptor; missing executable; hash read permission error |
| E-05 | older and newer protocol versions; malformed handshake; request timeout |
| E-07 | sequential second start; simultaneous starts behind a barrier; opener failure returns 4 without second Core |
| E-08/E-09 | same runtime/different Vault; independent fake lease; invalid owner; no lock steal and no write |
| E-10..E-15 | signal before listen; idle; before D commit; after D commit/before response; drain timeout; second signal; SIGKILL; restart recovery; every E-10..E-14 record asserts expected/observed signal, exact exit code, duration, and recovery outcome |
| E-16/E-17 | active mutation drains; new mutation rejected; competing backup/export is rejected; operation failure reopens admission; consistent max sequence/hash |
| E-18 | opener exits; browser closes; task continues; second start reopens |
| E-19/E-20 | reset while running; reset while stopped returns success; old session 401; new bootstrap works; restart invalidates all |
| E-21 | sentinel in key/header/body/Vault path/bootstrap token/error; stdout, stderr, logs, descriptor, manifest, index, and evidence scan clean |
| E-22 | requested test port occupied; OS-selected fallback; only `127.0.0.1`; no `0.0.0.0`/`::` listener |
| E-23 | each authorized short command (`status/doctor/backup/export/logs/reset-session`), success and representative error; child/process-group cleanup; mandatory `unauthorized-init` negative subcase proves exit `2` and no Core/write/secret/provider/Keychain side effect without treating `init` as implemented |
| control protocol | unknown command; malformed/partial/oversized JSONL; duplicate request ID; client disconnect; five-second timeout; no Core crash |
| E-09 | `start` on an uninitialized Vault exits `3`; no implicit init, Core, secret, provider config, or Keychain write |
| E-23 | `init` exits `2` and creates no Core/Vault/secret/provider config/Keychain item; `stop`, `open`, `--daemon`, `restore`, and `upgrade` also fail without spawn, signal, or mutation |

## 8. Test and fault design

### 8.1 Test layers

```text
contract tests
  descriptor/control/error schemas and exact CLI exit mapping
        |
unit tests
  identity predicate, lifecycle transitions, gate, redaction, session store
        |
process integration tests
  real child processes, AF_UNIX, locks, loopback listener, concurrent start
        |
fault tests
  signals, SIGKILL, stale files, PID/executable mismatch, socket failures
        |
D-backed tests
  mutation drain, recovery, backup/export consistency, idempotent checkpoint
        |
evidence runner
  E-01..E-24 + mandatory subcases + repository gates
```

Process tests must use task-owned temporary runtime and Vault directories. They
must validate resolved paths before signal, cleanup, chmod, unlink, or kill.
Every child PID must be recorded at spawn and revalidated immediately before a
signal. Broad `pkill`, process-name matching, `/tmp` globs, user home cleanup,
sudo, and signals to unresolved PIDs are forbidden.

### 8.2 Deterministic adapters

Production code may accept narrow injected seams for clock, executable
identity, browser opener, and shutdown wakeup. Defaults are real production
behavior. Fake clocks/openers/process fixtures live only in `poc/` or `tests/`.
No environment variable may make production identity validation, permission
checks, lock ownership, or durability weaker.

### 8.3 Performance capture

Record, without claiming G-CAP:

- cold Core start through READY and open request;
- second-start handshake/open latency;
- idle shutdown and mutation drain duration;
- backup/export barrier duration under the E synthetic dataset;
- peak Core RSS and number of persistent processes/file descriptors.

Only the frozen E limits (idle exit <=5s, drain <=10s, control timeout 5s) are
Gate assertions. Other measurements are observational inputs for CAP.

## 9. Evidence contract

### 9.1 Run layout

Raw evidence is gitignored and append-only:

```text
docs/evidence/phase0/E-runtime/<UTC-run-id>/
  manifest.json
  evidence-index.json
  lifecycle-trace.jsonl
  single-instance.json
  termination-report.json
  backup-consistency.json
  export-consistency.json
  session-reset.json
  process-fixtures/
  commands/<command-id>.stdout
  commands/<command-id>.stderr
  artifacts/...
```

Every attempted evidence run receives a unique directory. Failed, aborted, and
review-failed runs are retained. If generation stops before manifest/index,
record the run ID, candidate, known failure, and `manifest/index: NOT_CREATED`
in `PROGRAM_STATE.md`; never delete, overwrite, backfill guessed values, or
rename it into a passing run.

### 9.2 Manifest and detailed index

`manifest.json` must validate against the existing Phase 0 manifest schema with
`poc: "E"`, the full 40-character candidate/source SHA, nonempty environment,
commands, 24 checks, operator, reviewer placeholder, and computed verdict.
Capacity is omitted or exactly `{"status":"NOT_APPLICABLE"}`.

Add a phase-specific `phase0-e-evidence-index.schema.json` and fail-closed
validator. The index must require:

- run/candidate/source identity;
- every command's literal command, exit code, duration, stdout and stderr
  file references;
- exactly E-01..E-24, all REQUIRED;
- expected, observed, duration, repetition records, command IDs, artifact refs,
  mandatory subcases, and aggregate result;
- file refs with run-relative path, SHA-256, and byte size;
- lifecycle, process, signal, barrier, session, redaction, listener, and process
  count summaries sufficient to recompute every aggregate.

Paths resolve from the run root, may not be absolute or contain `..`, and may
not be symlinks. The validator recomputes existence, regular-file type,
run-root containment, hash, and size. It rejects missing command logs,
duplicate IDs/paths, unknown/extra/missing checks, failed/blocked/not-run
repetitions or mandatory subcases, candidate mismatch, and a PASS verdict with
any non-PASS REQUIRED result.

### 9.3 Required negative fixtures

At minimum, fixtures prove rejection of:

1. missing E check;
2. extra/duplicate E check;
3. non-REQUIRED class;
4. REQUIRED FAIL/BLOCKED/NOT_RUN with PASS verdict;
5. missing mandatory subcase;
6. missing stdout or stderr;
7. missing artifact;
8. absolute, parent-traversal, or symlink path;
9. wrong hash or size;
10. candidate/source mismatch;
11. lifecycle transition not allowed by the state machine;
12. two persistent Core PIDs or a leaked short-command child;
13. listener on LAN/wildcard;
14. sentinel secret/body/Vault path leak;
15. D recovery/listen ordering violation;
16. session reset/restart result missing;
17. backup/export sequence/hash inconsistency.

### 9.4 Candidate binding and verdict

Generate evidence only after the evidence-bearing candidate commit exists.
Both manifest and index bind its exact 40-character SHA. Their verdict is
computed from checks/subcases and never edited by hand. Any implementation
change requires a new commit and entirely new run. Old candidates/runs remain
unchanged.

No E run may generate or mark the Phase 0 aggregate `gate.json` PASS.

## 10. Governance and repository validation

ZCode must make a narrow, explicit transition from D to E:

- `validate_structure.py` permits exactly `poc/e-runtime`, requires the reviewed
  E packet/test plan and E schema, preserves no-remote/submodule/symlink and
  evidence-ignore requirements, and verifies frozen D inputs.
- `check_boundaries.py` permits only §11 subjects after the fixed D candidate;
  retains DB/Redis/Docker/Node-runtime/Cloud/provider/public-remote and
  dependency-direction prohibitions; and rejects production imports from PoC.
- `validate_schemas.py` validates positive and negative E fixtures and the
  actual run, including every referenced file's hash/size/path.
- `scan_secrets.py` includes E source, logs, descriptors, command output, and
  evidence without treating explanatory documentation as a credential.
- `PROGRAM_STATE.md` has one authoritative current E value. It may retain D
  history, but no historical line may be readable as a second current state.
- `OWNER_DECISIONS.md` and `PROGRAM_STATE.md` preserve the canonical
  `OD-P0-E-INIT-01` record and hashes fixed in §1.
- The E first governance commit includes the reviewed packet and these two
  canonical Owner/governance records, and may also record the Codex D
  engineering Gate and E start, explicitly separating them from Owner
  acceptance and Phase 0 PASS.

Required final commands:

```text
git diff --check
make validate-structure
make validate-schemas
make test
make lint-boundaries
make scan-secrets
make check
```

Also run focused Core/CLI/process/fault/evidence tests and record every command's
stdout, stderr, exit, and duration. Cloud HEAD and tracked/staged zero-diff are
mandatory evidence.

## 11. Git and efficiency contract

### 11.1 Branch and immutable base

After DeepSeek preflight PASS, ZCode creates `poc/e-runtime` from exactly
`23ffd00437c1ea62f319363f994fb06b2ab3696d`. The reviewed task packet may be
added in the first planned commit together with the exact preflight-reviewed
`OWNER_DECISIONS.md` and `PROGRAM_STATE.md` records for `OD-P0-E-INIT-01`. Do
not modify `poc/d-vault`, rewrite the D candidate, or regenerate D evidence.

All E commits are append-only. No amend, rebase, reset, force-push, history
deletion, repository move/rebuild, or evidence overwrite is allowed.

### 11.2 Planned implementation budget

The complete E PoC is one large task. ZCode is preauthorized up to **10 planned
commits**, counted across these work surfaces rather than micro-defects:

1. `chore: start LOCAL-P0-E runtime PoC`
2. `feat: add LOCAL-P0-E runtime identity and control contracts`
3. `feat: add LOCAL-P0-E single-core lifecycle`
4. `feat: add LOCAL-P0-E CLI lifecycle commands`
5. `feat: add LOCAL-P0-E signal drain and recovery`
6. `feat: add LOCAL-P0-E barriers sessions and redaction`
7. `test: add LOCAL-P0-E process and fault matrix`
8. `test: add LOCAL-P0-E evidence contracts and runner`
9. `fix: stabilize LOCAL-P0-E pre-review` (optional, at most once)
10. `chore: finalize LOCAL-P0-E candidate` (optional, at most once)

Use fewer commits when natural. Do not create empty commits or split one logical
change merely to consume the budget. The first evidence run is generated only
after the last implementation candidate commit. Pre-review self-audit repairs
use remaining planned slots; they are not called post-review corrective work.

### 11.3 Post-review corrective budget

After the first DeepSeek result review, up to **3 additional corrective
commits** are preauthorized for in-scope E implementation, tests, fixtures,
validators, evidence paths/contracts, or governance-state defects. Each subject
is exactly:

```text
fix: correct LOCAL-P0-E runtime PoC
```

Each corrective is append-only and any evidence-bearing corrective candidate
gets a new retained run. No Owner request is needed for these mechanical,
in-scope corrections.

After three correctives, return to Codex for root-cause reassessment. Do not ask
Owner merely for another commit count. Owner is required only for a product
choice, Gate/threshold change, security/data-boundary tradeoff, real
fee/credential, license, public remote/release, Cloud modification, destructive
Git action, or another material expansion of authority.

## 12. Execution strategy

Implementation is sequential because runtime identity, lifecycle, CLI, D Vault,
and evidence validation share contracts and one Git chain. Parallel worktrees
or independent code branches are not authorized. ZCode may run independent
read-only tests concurrently after their shared candidate exists, but must
produce one deterministic manifest/index.

Recommended critical path:

```text
contracts + state machine
  -> identity/locks/control
  -> foreground Core + CLI
  -> signal/drain/recovery
  -> barriers/session/redaction
  -> process/fault matrix
  -> evidence validator + negative fixtures
  -> candidate commit
  -> fresh evidence run
  -> self-audit
  -> DeepSeek result review
```

## 13. Failure-mode register

| Failure mode | Detection | Required response |
|---|---|---|
| PID reused or executable changed | identity/handshake/hash mismatch | refuse; never signal/clean; retain fixture evidence |
| Descriptor torn or fake | schema/atomicity/handshake mismatch | fail closed or quarantine only under full stale predicate |
| Concurrent start race | real process barrier and process tree | one owner; second opens same or exits 4 |
| Core dies during mutation | D intent/recovery validation | recover before listen; no duplicate/loss |
| First signal during commit | admission/in-flight trace | drain to safe point <=10s |
| Second signal/SIGKILL | restart trace | forced exit then D recovery |
| Backup/export overlap | shared barrier ownership | reject second operation; reopen gate safely |
| Opener/browser exits | fake opener ledger/process tree | Core remains; no child leak |
| Socket malformed/oversized input | protocol fixture | bounded error; no crash/mutation |
| Session reset/restart | redacted HTTP/session ledger | old 401; fresh bootstrap only |
| Secret/body/path leak | sentinel scan | REQUIRED FAIL; preserve evidence |
| Evidence path/hash mismatch | fail-closed validator | run cannot PASS |
| Failed run lacks manifest | retained run + governance disclosure | record NOT_CREATED; never fabricate or delete |

## 14. ZCode implementation report contract

ZCode must report:

```text
Task ID: LOCAL-P0-E
Role: ZCode
Status: IMPLEMENTED — PENDING DEEPSEEK RESULT REVIEW | BLOCKED | FAILED
Repository / worktree:
Branch:
Fixed base:
Candidate commit:
Complete append-only commit chain and subjects:
Reviewed task-packet path and SHA-256:
Applicable Phase 0 plan SHA-256:

Scope and starting context:
Completed work:
Production-shaped files:
POC-ONLY/test files:
Governance/schema files:
Commands and exact results:
E-01..E-24 summary:
Mandatory-subcase summary:
Evidence run path:
Manifest SHA-256:
Evidence-index SHA-256:
Artifact/command/check integrity result:
Focused and Make-target results:
D candidate/evidence preservation:
Cloud zero-modification evidence:
Provider/network/fee/public-remote assertions:
Failed/aborted runs retained and disclosed:
Owner decisions used:
Deviations:
Known failures/blockers:
Explicitly not completed:
Risks and rollback:
Next role: DeepSeek
Next objective: independent LOCAL-P0-E result review
Complete next-role prompt:
```

Do not report `G-E PASS`, Phase 0 PASS, Owner acceptance, or release approval.

## 15. DeepSeek review contracts

### 15.1 Preflight review

DeepSeek reviews the packet before implementation and may repair only this
uncommitted task-packet document. It must verify authority/hashes, all 24 checks,
state/process/CLI contracts, D immutability, evidence fail-closed behavior,
commit budgets, handoffs, and forbidden scope. Output is PASS or FAIL with
findings, changed packet hash/line count, and one complete ZCode prompt. A FAIL
does not authorize ZCode.

### 15.2 Result review

DeepSeek independently verifies the candidate and raw run. At minimum it must:

- verify base/branch/append-only subjects, candidate binding, cleanliness,
  remote/submodule/symlink state, retained failed runs, and Cloud zero diff;
- inspect production-vs-PoC dependencies and ensure no test bypass;
- recompute manifest/index path, hash, and size integrity;
- independently reproduce identity/stale/PID safety, single Core, signal/drain,
  D recovery ordering, barrier consistency, session invalidation, listener
  binding, redaction, and no-second-daemon properties;
- rerun all schema negative fixtures and all six Make targets;
- randomly rerun at least 6 E checks, including one of E-03/E-04/E-06, one of
  E-11..E-15, one of E-16/E-17, E-21, and one of E-23/E-24;
- treat any REQUIRED FAIL/BLOCKED/NOT_RUN, missing subcase/log/artifact,
  candidate mismatch, or non-reproducible observation as review FAIL.

DeepSeek reports result-review PASS/FAIL only. It cannot declare `G-E`, Phase 0,
Owner acceptance, or release.

## 16. Corrective loop

1. First DeepSeek result review PASS -> return to Codex for final G-E Gate.
2. FAIL within §11.3 -> ZCode appends one corrective commit, generates a fresh
   run if candidate behavior/evidence changed, and returns to DeepSeek.
3. Every older candidate and run remains immutable and is named in governance
   history as superseded or reviewed FAIL; it is never relabeled PASS.
4. Three used correctives -> return to Codex for root-cause reassessment.
5. Expansion conditions in §11.3 -> stop and request the correct authority.

## 17. Risk and rollback

- Process tests can signal the wrong PID if identity is weak. Mitigation:
  task-owned children, PID plus start/executable identity, immediate pre-signal
  validation, and no broad process matching.
- Signal/concurrency tests can flake. Mitigation: explicit synchronization
  barriers and state observations, not arbitrary sleeps.
- Runtime files can pollute the real user directory. Mitigation: tests use an
  injected task-owned runtime root and assert containment before mutation.
- E can accidentally weaken D. Mitigation: fixed D candidate/evidence, focused
  D regression tests, immutable accepted run, and Cloud/D hash checks.
- Lifecycle session seams can be mistaken for C security proof. Mitigation:
  explicit E-only assertions and C deferral.
- Evidence may self-certify defects. Mitigation: negative fixtures, integrity
  recomputation, raw command logs, and independent random reruns.

Rollback is Git append-only: disable or revert E through a new reviewed commit.
Never rewrite history or remove evidence. Because no public remote/release is
authorized, rollback has no deployment side effect.

## 18. Completion boundary

ZCode completion and DeepSeek result-review PASS are inputs to a later Codex
final G-E decision. Until that separate decision:

```text
G-E: NOT_PASSED
Phase 0: NOT_PASSED
LOCAL-P0-A/C/B/CAP/X: NOT_STARTED
Owner acceptance: NOT_GRANTED
public release: NOT_AUTHORIZED
```

## 19. Engineering review summary

The plan-engineering review resolved these design risks in this packet:

- one foreground Core, no shutdown control command, no daemon;
- complete identity validation before cleanup/signal;
- explicit state, signal, barrier, and recovery ordering;
- frozen distinction between E lifecycle sessions and C security;
- fail-closed evidence with retained failed runs;
- larger planned work-surface budget plus bounded post-review corrective loop;
- unsupported `stop/open` made explicit rather than silently expanding CLI.

No unresolved architecture issue remains at packet-authoring time. DeepSeek
preflight is still mandatory and may reject this conclusion.

## 20. Complete next-role prompts

### 20.1 Immediate next role — DeepSeek preflight

Use the exact prompt supplied by Codex with the final task-packet SHA-256. Do
not start ZCode during preflight.

### 20.2 After preflight PASS — ZCode

DeepSeek must provide a complete prompt binding the reviewed packet SHA, fixed
D candidate, accepted D evidence, branch/base, scope, commit budget, evidence
contract, stop conditions, and report format. ZCode must execute the whole E
PoC as one task and must not ask Owner for in-scope mechanical corrections.
