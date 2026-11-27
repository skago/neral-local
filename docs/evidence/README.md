# Evidence Run Reproduction Guide (updated R10)

Every evidence run directory follows the same layout:

- `commands.txt` — the ONLY record of successful final-candidate
  commands. Each entry is directly copy-executable from the repo root.
  Never write summaries like `[pytest] exit=0` — write the actual
  command and its output/exit recording method.
- `diagnostics.txt` — failed attempts and pre-fix issues (never mixed
  into commands.txt).
- `logs/` — per-command stdout/stderr and numeric exit files
  (`<name>.stdout`, `<name>.stderr`, `<name>.exit`).
- Server lifecycle numeric files (ALL required, never omit):
  - `logs/qa_server.pid` — the server PID
  - `logs/qa_server.health` — health probe result (e.g. `200`)
  - `logs/qa_server.kill.exit` — numeric exit from `kill $PID`
  - `logs/qa_server.wait.exit` — numeric exit from `wait $PID`
    (typically `143` for SIGTERM; NEVER replaced with a word)
  - `logs/qa_server.pgrep.exit` — pgrep semantics (1 = no process)
- `screenshots/` + `screenshots_inventory.txt` — visual evidence.
- `sha256.txt` — driver and server SHA-256 hashes.
- `final_candidate_sha.txt` — the candidate commit SHA (independently
  verified with `git rev-parse HEAD`).
- `RUN_RECORD.md` — the narrative record with guarantees classification.
- `DEPENDENCIES.md` — exact tool versions and reproduction steps.

The server MUST be started, probed, used, killed, waited, and pgrep'd
within ONE shell invocation so that `wait $SERVER_PID` returns the
real process exit code.

Evidence reproduction procedure (from the repo root):
1. Commit the final candidate.
2. Run `make check`, full pytest, vitest, typecheck, `npm ci`, build.
3. `cd apps/web && npm ci && npm run build`.
4. Start the QA server (isolated vault, fake provider).
5. Record PID, run health probe.
6. Run the driver (absolute path).
7. Kill; `wait $SERVER_PID`; pgrep probe.
8. Final git status and rev-parse.
9. Write DEPENDENCIES.md, RUN_RECORD.md, commands.txt.
10. Verify the final worktree is clean.

## R11: automated evidence validation (OD-P1-UX-01-R11 clause E)

R8, R9, and R10 each shipped an evidence-record error (R10's RUN_RECORD
omitted commit `f0b395e` — see the ERRATUM below), so the format above
is no longer enforced by manual carelessness alone. Every future run is
mechanically validated with the governance tool added in R11:

```sh
PYTHONPATH=. uv run --frozen python tools/governance/check_evidence.py \
    docs/evidence/runs/<RUN_DIR> <CANDIDATE_SHA>
```

The validator FAILS the run when: commands.txt lacks any actual command
string (`git diff --check`, `make check`, `pytest -q`, `npm test`,
`npm run typecheck`, `npm ci`, `npm run build`, server start, health,
driver, kill, wait, pgrep, git status) or carries them only as
bracketed summaries; any stdout/stderr/exit artifact is missing;
`driver.exit`, `qa_server.kill.exit`, `qa_server.wait.exit`, or
`qa_server.pgrep.exit` is missing; any exit file is not purely numeric;
`qa_server.wait.exit` is not 143 (a real child-process wait of a
SIGTERMed server); the final `git_status_final.*` is non-zero or
non-empty; or the candidate SHA, sha256.txt entries, screenshot
inventory, and qa_result.json disagree with each other. Its rules are
fixed by tests in `tests/runtime/test_evidence_validator.py`.

## ERRATUM (2026-11-26, recorded in R11): R10 commit list

The R10 RUN_RECORD and delivery report listed SIX commits for the range
`9bd1e9715c1c11085ab2bff1c0040f4d33399023..75c8404217f3f62ee7af02dc8277cf71fc21554c`.
The true list has SEVEN — `f0b395e39f42267e26df7baaf22f161308c8e90d`
(`fix: bind LOCAL-P1-UX-PARITY-01-R10 committed identity`) was omitted.
`d90c5cd` and `f0b395e` both carried that same subject, exceeding the
six-subject budget; the Owner accepted this as a ONE-TIME,
non-precedent deviation (OD-P1-UX-01-R11) and history is preserved
unchanged. The durable correction lives in OD-P1-UX-01-R11, the R11
RUN_RECORD, and this file. Run
`git log --format='%H %s' 9bd1e9715c1c11085ab2bff1c0040f4d33399023..75c8404217f3f62ee7af02dc8277cf71fc21554c`
for the verbatim truth.

## R12: the RUN_RECORD narrative is cross-checked (OD-P1-UX-01-R12)

Since R12, `check_evidence.py` no longer validates only structure and
raw artifacts: it parses the candidate SHA and the server-lifecycle
values (PID, health, kill, wait, pgrep) OUT of `RUN_RECORD.md` and
compares each against the corresponding raw file
(`logs/qa_server.pid`, `logs/qa_server.health.code`, `logs/
qa_server.kill.exit`, `logs/qa_server.wait.exit`,
`logs/qa_server.pgrep.exit`). A missing token or ANY disagreement is a
validator failure — because R11 shipped a RUN_RECORD whose narrative
did not match its own recorded evidence.

## ERRATUM (2026-11-27, recorded in R12): the R11 narrative

Two corrections to the R11 evidence narrative, recorded here and in
OD-P1-UX-01-R12:

1. The R11 commit message and RUN_RECORD described the 7th subject as
   "its own allowlist pre-add". That was inaccurate: the allowlist
   entry for the 7th subject was added IN the same commit as the fix it
   authorizes — a landing-time allowlisting, NOT a pre-registration.
   The Owner accepted the 7th commit as a one-time, non-precedent
   deviation and directed this correction.
2. The R11 RUN_RECORD's verification table states server `PID 74189`;
   the raw artifact `logs/qa_server.pid` in the same run directory
   records `74167`. The narrative value was wrong. The extended
   validator now fails the R11 evidence directory with exactly that
   mismatch, and the R12 format cannot reproduce it.

## R13: the red/green raw logs and the from-zero flow (OD-P1-UX-01-R13)

R12's fail-on-R11 proof (the R12 test file failing on `35e257e`)
existed ONLY as RUN_RECORD narrative — no raw artifacts of either the
red or the green run were recorded, and the recorded flow could not
be re-executed from zero (a fresh run records a NEW server PID while
the hand-written narrative froze the old one). Two R13 mechanisms
close both holes:

1. RED/GREEN RAW LOGS. Every run in the R13 format and later records
   `logs/pytest_r11_red.{stdout,stderr,exit}` — the R12 test file
   (the candidate's committed copy) executed on a DETACHED WORKTREE
   of the R11 candidate `35e257e`, EXACTLY `12 failed, 2 passed`,
   exit 1 — and `logs/pytest_green.{stdout,stderr,exit}` — the same
   file on the candidate, EXACTLY `14 passed`, exit 0. The validator
   mode `--require-red-green` REQUIRES these artifacts and command
   lines (the worktree add, the R11 SHA literal, the test path),
   enforces the exact counts and exits from the RAW files, and
   cross-checks the RUN_RECORD red/green tokens against them. The
   mode is flag-gated: unflagged, the R11/R12 directories keep
   validating unchanged.

2. THE FROM-ZERO FLOW RUNNER. `tools/governance/run_evidence_r13.py`
   executes the whole evidence battery in ONE continuous pass —
   static checks, the red/green runs, fake-provider browser QA (the
   server lifecycle in one shell whose kill/wait/pgrep consume THIS
   run's `logs/qa_server.pid`), packaging — and REGENERATES
   `RUN_RECORD.md` from the raw files BEFORE running the validator.
   Re-running it from zero converges to a validator PASS with the
   new run's own PID; no narrative hand-updates, ever. commands.txt
   in R13-format run directories is generated and executed by the
   runner, verbatim.

An engineering pass of this battery is NOT product acceptance; the
Owner-pending items (Real-Provider acceptance, product-experience
acceptance) carry forward unchanged.

## R14: audit-trail honesty, PID-bound lifecycle, receipts (OD-P1-UX-01-R14)

The Owner's independent re-review of R13 found four evidence-truth
defects; R14 repairs them (no product code):

1. COMMANDS.TXT IS AN AUDIT TRAIL, NOT A RUNBOOK. R13 claimed
   commands.txt was "executable as ONE continuous script" — it is
   not, and never was: it cannot regenerate RUN_RECORD.md,
   DEPENDENCIES.md, diagnostics.txt, or receipts/, nor run the
   validator battery. From R14 on, commands.txt is documented as the
   AUDIT TRAIL of the commands the canonical runner executed, in
   order. The CANONICAL from-zero reproduction entry point is
   `tools/governance/run_evidence_r14.py` (one continuous pass;
   re-running it from zero is the only supported reproduction path).

2. PID-BOUND SERVER LIFECYCLE. The R13 lifecycle killed a bash
   SUBSHELL while the real server (`uv run` + python) survived as an
   orphan — and its residue proof used a GLOBAL
   `pkill -f qa_server.py`, a pattern that could kill other tasks'
   servers. From R14 on, the lifecycle subshell `exec`s the venv
   python, so `logs/qa_server.pid` IS the actual managed server
   process; kill and wait target THAT process; there is NO pkill
   anywhere; the no-residue pgrep is scoped to THIS run's unique
   identity (the run directory path in the server's own argv).
   SIGTERM to the exec'd real server empirically yields wait 143
   with the process reaped and no orphan, so the `wait.exit == 143`
   rule stands and its meaning is now literal.

3. VITEST COUNTS ARE TWO NUMBERS. The RUN_RECORD states
   "N tests / M files" (e.g. "101 tests / 10 files"). The flagged
   validator parses BOTH raw summary lines —
   `Test Files  N passed (M)` and `Tests  X passed (Y)` — from
   vitest.stdout and cross-checks the token against both.

4. IMMUTABLE PER-RUN RECEIPTS, SCOPED BY CANDIDATE (amended by the
   one-time 5th R14 commit, OD-P1-UX-01-R14 amendment). Every run
   writes `receipts/run-<started>-<serverpid>.json` — candidate,
   server PID, start/end UTC, exit_code_at_receipt_write, per-step
   exits, validator results, and artifact summary SHA-256. Receipts
   are NEVER overwritten by a later run. Validator layering:
   EVERY receipt is checked for internal integrity (schema keys,
   candidate format, filename↔started/PID consistency, time
   ordering, numeric exit-code field, non-empty steps/validators,
   64-hex hash format); ONLY the receipt named by the ATOMIC
   `receipts/CURRENT` pointer gets item-by-item disk-hash
   verification. The `--authoritative-convergence` mode (implies
   --require-red-green) additionally requires: CURRENT pointing at
   a current-candidate receipt with exit code 0 whose hashes match
   disk, and AT LEAST TWO successful receipts for the current
   candidate with distinct server_pid AND started_utc — an empty
   receipts directory cannot pass it. After the authoritative
   validator passes, the runner writes an immutable attestation
   binding the receipt's file hash to the final validator exit 0
   (two-phase proof). Receipts of EARLIER candidates stay as
   superseded/pre-repair history and never count toward a newer
   candidate's convergence. A from-zero convergence claim cites
   receipts and attestations, never chat output. Structural note:
   the first execution of a NEW candidate cannot satisfy ≥2
   same-candidate receipts — that primer run's authoritative step
   fails by design (disclosed, receipt kept, no attestation); the
   two consecutive successful runs follow it.
