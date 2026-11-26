# Evidence Run Reproduction Guide (updated R8)

Every evidence run directory follows the same layout:

- `commands.txt` — the ONLY record of successful final-candidate commands.
  Each entry is directly copy-executable from the repo root.
- `diagnostics.txt` — failed attempts and pre-fix issues (never mixed
  into commands.txt).
- `logs/` — per-command stdout/stderr and numeric exit files
  (`<name>.stdout`, `<name>.stderr`, `<name>.exit`).
- `qa_server.pid`, `qa_server.health`, `qa_server.kill.exit`,
  `qa_server.wait.exit`, `qa_server.pgrep.exit` — server lifecycle
  numeric evidence. `wait` exit is ALWAYS the numeric process exit
  (typically 143 = SIGTERM), never a word. `pgrep` exit uses pgrep
  semantics (1 = no matching process), never labeled as the server
  process exit code.
- `screenshots/` + `screenshots_inventory.txt` — visual evidence.
- `sha256.txt` — driver and server SHA-256 hashes.
- `final_candidate_sha.txt` — the candidate commit that the evidence
  binds to (independently verified with `git rev-parse HEAD`).
- `RUN_RECORD.md` — the narrative record with guarantees classification.
- `DEPENDENCIES.md` — exact tool versions and reproduction steps.

Evidence reproduction procedure (from the repo root):

1. Commit the final candidate.
2. Run `make check`, full pytest, vitest, typecheck, `npm ci`, build.
3. `cd apps/web && npm ci && npm run build`.
4. Start the QA server (isolated throwaway vault, fake provider).
5. Record PID, run the health probe.
6. Run the driver (absolute path).
7. Kill the server; `wait $SERVER_PID`; pgrep probe.
8. Final git status and rev-parse.
9. Write DEPENDENCIES.md, RUN_RECORD.md, commands.txt.
10. Verify the final worktree is clean.

## R9 evidence lifecycle corrections

- `commands.txt` must contain actual, copy-executable commands from the
  repo root — never summaries like `[pytest] exit=0`.
- The QA server lifecycle is recorded in ONE shell: start → PID file →
  health probe → driver invocation → driver exit → kill → numeric
  `wait $SERVER_PID` → final pgrep. The wait exit is the REAL process
  exit code (typically 143 for SIGTERM), never a word like "exited".
- `pgrep` exit uses pgrep semantics (1 = no matching process) and is
  NEVER labeled as the server process exit code.
- Diagnostics (failed attempts, pre-fix issues) go ONLY in
  `diagnostics.txt`, never in `commands.txt`.
- `logs/` carries per-command stdout, stderr, and numeric exit files.
- `git_status_final.stdout`, `git_status_final.stderr`, and
  `git_status_final.exit` record the final worktree check.
- `final_candidate_sha.txt` and `sha256.txt` carry the candidate and
  artifact hashes.
- `screenshots_inventory.txt` matches the actual on-disk PNG count.
