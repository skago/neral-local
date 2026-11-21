# LOCAL-P0-E Test Plan (Core runtime lifecycle PoC)

Task packet: `docs/roadmap/NERAL_LOCAL_P0_E_ZCODE_TASK_PACKET.md`
(SHA-256 `13435a33662bc832381b235368f8aa3c9e0baab146ea3946d4d2b645a4ef7597`,
DeepSeek preflight `LOCAL-P0-E TASK PACKET PREFLIGHT PASS`).

## 1. What runs where

- Contract/unit tests: `tests/runtime/` — descriptor schema, identity
  predicate, state-machine transitions, gate admission/barrier, redaction,
  session store, CLI exit mapping (`make test`).
- Process integration + fault matrix: `poc/phase0/E-runtime/matrix_runner.py`
  runs the authoritative 24 REQUIRED checks (E-01..E-24) with ≥3 repetitions
  for E-02..E-18 and E-22..E-24 plus every mandatory subcase, using real
  child processes, AF_UNIX sockets, loopback listeners, locks, and synthetic
  Vaults built ONLY through the POC fixture that calls accepted public D
  Vault APIs (`poc/phase0/E-runtime/fixtures.py`).
- Evidence: `poc/phase0/E-runtime/evidence_runner.py` writes the raw run
  under `docs/evidence/phase0/E-runtime/<run-id>/` (gitignored), builds
  manifest.json + evidence-index.json, computes the verdict, and validates
  fail-closed (`--validate <run-root>`).

## 2. Check-to-harness mapping (authoritative 24)

| ID | Harness |
|---|---|
| E-01 | runtime dir + descriptor/locks/socket mode probes and wrong-mode subcases |
| E-02 | dead-PID descriptor fixture: new Core starts, stale quarantined, opener untouched |
| E-03 | PID-reuse fixture (unrelated sleeper): identity mismatch refused, no signal |
| E-04 | executable replaced/missing/unreadable: SHA mismatch refused, no kill |
| E-05 | protocol version older/newer/malformed/timeout: CLI exit 8, no connect |
| E-06 | stale predicate matrix: every partial failure refuses cleanup |
| E-07 | sequential + simultaneous second start; opener failure path |
| E-08 | two-Vault start: second exit 4, no steal, no writes |
| E-09 | lease occupied + uninitialized Vault (start exit 3, unauthorized-init) |
| E-10..E-14 | real signal delivery: SIGINT/SIGTERM/double/SIGKILL, exit codes 130/0/130/137, drain timeline |
| E-15 | checkpoint restart: idempotent resume, no duplicate event |
| E-16/E-17 | backup/export barriers under write pressure |
| E-18 | fake browser close: Core alive, task completes, reopen |
| E-19/E-20 | reset-session + restart invalidation |
| E-21 | sentinel redaction scan across logs/descriptor/manifests/evidence |
| E-22 | port conflict fallback, loopback-only binding assertion |
| E-23 | no-second-daemon per short command + unauthorized negatives |
| E-24 | socket permission probes (mode + denied connect) |

## 3. Safety

All processes are task-owned children with recorded PIDs revalidated before
any signal. No pkill/name matching/sudo/globs. Runtime roots are injected
task-owned temp dirs. Fake browser opener is POC-only. No provider, no
network beyond loopback, ZERO CALLS / ZERO COST.
