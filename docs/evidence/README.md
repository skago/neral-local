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
