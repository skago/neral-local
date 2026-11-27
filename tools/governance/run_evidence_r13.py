#!/usr/bin/env python3
"""LOCAL-P1-UX-PARITY-01-R13 evidence flow runner (governance tooling).

OD-P1-UX-01-R13 clauses B/C/E: executes the WHOLE R13 evidence flow
from zero, in ONE continuous run, and ends with the evidence validator
PASS. RUN_RECORD.md is REGENERATED from this run's raw files BEFORE
validation (candidate SHA, PID, health, kill, wait, pgrep, red/green
counts, suite counts), and kill/wait/pgrep read THIS run's PID from
logs/qa_server.pid — re-running from zero converges to PASS with the
new run's own PID. The R12 hand-written-narrative dependency (and the
R11 PID mismatch it produced) is abolished by construction.

Boundaries: no product behavior, fake-provider QA only, localhost
only, no real provider/Ollama calls, no network beyond npm/uv caches.

Usage (from the repo root, at the final candidate, clean worktree):
    PYTHONPATH=. uv run --frozen python tools/governance/run_evidence_r13.py \
        docs/evidence/runs/2026-11-27-ui-parity-01-R13

Stdlib only.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
RUN12 = REPO / "docs" / "evidence" / "runs" / "2026-11-27-ui-parity-01-R12"
RUN11 = REPO / "docs" / "evidence" / "runs" / "2026-11-26-ui-parity-01-R11"
R11_CAND = "35e257eb1fe853326c117b8ff435fdf300059bf4"
R12_CAND = "9e854248141012b93040495883c740b2dbf7ab1a"
WORKTREE = "/tmp/neral-r13-red"
TEST_FILE = "tests/runtime/test_p1_ux_parity_r12.py"

# the five pre-registered subjects (OD-P1-UX-01-R13 clause 1), in
# order, PLUS the ONE-TIME Owner-authorized 6th commit (2026-11-27,
# asked live and answered: authorize a one-time 6th commit; NON-
# PRECEDENT — its allowlist entry lands in the same commit, a
# landing-time allowlisting exactly like R11's 7th commit)
R13_SUBJECTS = (
    "chore: authorize LOCAL-P1-UX-PARITY-01-R13 remediation",
    "chore: mechanize LOCAL-P1-UX-PARITY-01-R13 evidence flow",
    "test: prove LOCAL-P1-UX-PARITY-01-R13 receipt recovery identity",
    "docs: index LOCAL-P1-UX-PARITY-01-R13 evidence format",
    "chore: finalize LOCAL-P1-UX-PARITY-01-R13 evidence candidate",
    "fix: correct LOCAL-P1-UX-PARITY-01-R13 evidence flow lifecycle",
    # second ONE-TIME Owner-authorized commit (2026-11-27, asked live
    # and answered; NON-PRECEDENT; same landing-time pattern): repairs
    # the runner's commands.txt ordering (it froze before the
    # git_status_final and validator lines existed)
    "fix: correct LOCAL-P1-UX-PARITY-01-R13 evidence flow execution record",
)

RED_FAILED, RED_PASSED, RED_EXIT = 12, 2, 1
GREEN_PASSED, GREEN_EXIT = 14, 0

RED_SUMMARY_RE = re.compile(r"(\d+) failed, (\d+) passed")
PASSED_RE = re.compile(r"(\d+) passed")
VITEST_RE = re.compile(r"Tests\s+(\d+) passed \((\d+)\)")


class FlowError(RuntimeError):
    """Any deviation from the Owner-fixed expectations ABORTS the flow."""


def git(*args: str) -> str:
    proc = subprocess.run(["git", *args], cwd=REPO, text=True,
                          capture_output=True)
    if proc.returncode != 0:
        raise FlowError(f"git {' '.join(args)} failed: {proc.stderr.strip()}")
    return proc.stdout


def _run(script: str, run_dir: Path) -> subprocess.CompletedProcess:
    return subprocess.run(["bash", "-c", script], cwd=REPO, text=True,
                          capture_output=True,
                          env={**os.environ, "RUN": str(run_dir)})


def run_step(name: str, expected_exit: int, script: str,
             run_dir: Path) -> str:
    """Execute ONE command line; the .exit file must equal the
    expectation or the flow ABORTS."""
    proc = _run(script, run_dir)
    if proc.returncode != 0:
        raise FlowError(
            f"step {name}: bash exit {proc.returncode}\n"
            f"stderr tail: {proc.stderr[-800:]}")
    exit_val = (run_dir / "logs" / f"{name}.exit").read_text().strip()
    if exit_val != str(expected_exit):
        raise FlowError(f"step {name}: exit file records {exit_val!r}, "
                        f"expected {expected_exit}")
    return exit_val


def step(name: str, expected_exit: int, script: str, run_dir: Path,
         recorded: list[str]) -> str:
    """Record the line verbatim, then execute it."""
    recorded.append(script)
    return run_step(name, expected_exit, script, run_dir)


def last_passed(text: str) -> int:
    matches = PASSED_RE.findall(text)
    return int(matches[-1]) if matches else -1


def last_line(text: str) -> str:
    lines = [ln for ln in text.splitlines() if ln.strip()]
    return lines[-1] if lines else ""


def main() -> int:
    if len(sys.argv) != 2:
        print("usage: run_evidence_r13.py RUN_DIR", file=sys.stderr)
        return 2
    run_dir = Path(sys.argv[1]).resolve()
    start_utc = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())

    # ---- phase 0: preflight (refuses a dirty HEAD; from-zero state) ---
    cand = git("rev-parse", "HEAD").strip()
    if not re.fullmatch(r"[0-9a-f]{40}", cand):
        raise FlowError(f"HEAD is not a 40-hex commit: {cand!r}")
    if git("status", "--short").strip():
        raise FlowError("worktree is dirty — commit the final candidate "
                        "BEFORE running the evidence flow")
    if cand == R11_CAND:
        raise FlowError("HEAD must be the R13 candidate, not the R11 base")
    commits = [ln for ln in
               git("log", "--format=%H %s", f"{R12_CAND}..HEAD")
               .strip().splitlines() if ln]
    commits.reverse()  # oldest first
    if len(commits) != len(R13_SUBJECTS) \
            or [ln.split(" ", 1)[1] for ln in commits] \
            != list(R13_SUBJECTS):
        raise FlowError(
            "the commit range since the R12 candidate is not exactly the "
            "five pre-registered R13 subjects in order:\n  "
            + "\n  ".join(commits))

    # from-zero: remove every artifact this flow owns (never other runs)
    run_dir.mkdir(parents=True, exist_ok=True)
    for sub in ("logs", "screenshots"):
        shutil.rmtree(run_dir / sub, ignore_errors=True)
    (run_dir / "logs").mkdir(parents=True)
    (run_dir / "screenshots").mkdir()
    for name in ("qa_result.json", "RUN_RECORD.md", "sha256.txt",
                 "screenshots_inventory.txt", "final_candidate_sha.txt",
                 "DEPENDENCIES.md", "diagnostics.txt",
                 "qa_server.py", "qa_driver_r12.mjs", "qa_bootstrap_url.txt"):
        (run_dir / name).unlink(missing_ok=True)

    recorded: list[str] = []

    def capline(name: str, expected: int, body: str) -> str:
        """The recorded form: body + redirects + numeric exit capture.
        `body` must be redirect-free — the redirects bind here."""
        return (f"{body} >\"$RUN/logs/{name}.stdout\" "
                f"2>\"$RUN/logs/{name}.stderr\"; code=$?; "
                f"printf '%s\\n' \"$code\" "
                f">\"$RUN/logs/{name}.exit\"; test \"$code\" -eq {expected}")

    # ---- phase 1: static battery --------------------------------------
    step("git_diff_check", 0, capline("git_diff_check", 0, "git diff --check"),
         run_dir, recorded)
    step("make_check", 0, capline("make_check", 0, "make check"),
         run_dir, recorded)
    step("pytest", 0,
         capline("pytest", 0, "PYTHONPATH=. uv run --frozen pytest -q"),
         run_dir, recorded)
    step("vitest", 0,
         capline("vitest", 0, "(cd apps/web && npm test)"), run_dir, recorded)
    step("typecheck", 0,
         capline("typecheck", 0, "(cd apps/web && npm run typecheck)"),
         run_dir, recorded)
    step("npm_ci", 0,
         capline("npm_ci", 0, "(cd apps/web && npm ci)"), run_dir, recorded)
    step("build", 0,
         capline("build", 0, "(cd apps/web && npm run build)"),
         run_dir, recorded)

    # ---- phase 2: the R11 RED run (clause A; exact 12F/2P exit 1) ------
    step("worktree_add", 0,
         capline("worktree_add", 0,
                 f"rm -rf {WORKTREE}; git worktree prune; "
                 f"git worktree add {WORKTREE} {R11_CAND} --detach"),
         run_dir, recorded)
    step("red_copy", 0,
         capline("red_copy", 0,
                 f"cp {TEST_FILE} {WORKTREE}/{TEST_FILE}"),
         run_dir, recorded)
    step("pytest_r11_red", RED_EXIT,
         capline("pytest_r11_red", RED_EXIT,
                 f"(cd {WORKTREE} && PYTHONPATH=. uv run --frozen "
                 f"pytest -q {TEST_FILE})"),
         run_dir, recorded)
    red_exit_v = (run_dir / "logs" / "pytest_r11_red.exit").read_text().strip()
    red_matches = RED_SUMMARY_RE.findall(
        (run_dir / "logs" / "pytest_r11_red.stdout").read_text(
            encoding="utf-8", errors="replace"))
    red_counts = tuple(int(v) for v in red_matches[-1]) if red_matches else None
    if red_exit_v != str(RED_EXIT) or red_counts != (RED_FAILED, RED_PASSED):
        raise FlowError(f"RED run is not exactly {RED_FAILED} failed / "
                        f"{RED_PASSED} passed exit {RED_EXIT}: "
                        f"exit={red_exit_v!r} summary={red_counts!r} — "
                        f"the R11 defect is not what this round repairs; "
                        f"ABORT (nothing may be massaged)")
    step("worktree_remove", 0,
         capline("worktree_remove", 0,
                 f"git worktree remove --force {WORKTREE}"),
         run_dir, recorded)
    _run("git worktree prune", run_dir)

    # ---- phase 3: the candidate GREEN run (clause A; exact 14P exit 0) -
    step("pytest_green", GREEN_EXIT,
         capline("pytest_green", GREEN_EXIT,
                 f"PYTHONPATH=. uv run --frozen pytest -q {TEST_FILE}"),
         run_dir, recorded)
    green_exit_v = (run_dir / "logs" / "pytest_green.exit").read_text().strip()
    green_stdout = (run_dir / "logs" / "pytest_green.stdout").read_text(
        encoding="utf-8", errors="replace")
    green_count = last_passed(green_stdout)
    green_last = last_line(green_stdout)
    if green_exit_v != str(GREEN_EXIT) or green_count != GREEN_PASSED \
            or "failed" in green_last or "error" in green_last:
        raise FlowError(f"GREEN run is not exactly {GREEN_PASSED} passed "
                        f"exit {GREEN_EXIT}: exit={green_exit_v!r} "
                        f"summary={green_count!r} last={green_last!r} — ABORT")

    # ---- phase 4: QA toolchain (proven identical to R12's) -------------
    step("toolchain_copy", 0,
         capline("toolchain_copy", 0,
                 f"cp {RUN12.relative_to(REPO)}/qa_server.py "
                 f"{RUN12.relative_to(REPO)}/qa_driver_r12.mjs \"$RUN/\""),
         run_dir, recorded)
    proc = _run(f'(cd "$RUN" && shasum -a 256 qa_driver_r12.mjs qa_server.py) '
                f'> "$RUN/sha256.txt"', run_dir)
    if proc.returncode != 0:
        raise FlowError(f"sha256 step failed: {proc.stderr[-400:]}")
    recorded.append('(cd "$RUN" && shasum -a 256 qa_driver_r12.mjs '
                    'qa_server.py) > "$RUN/sha256.txt"')
    want = {ln.split(None, 1)[1].strip():
            ln.split(None, 1)[0].strip()
            for ln in (RUN12 / "sha256.txt").read_text().splitlines()
            if ln.strip()}
    got = {ln.split(None, 1)[1].strip(): ln.split(None, 1)[0].strip()
           for ln in (run_dir / "sha256.txt").read_text().splitlines()
           if ln.strip()}
    for fname, digest in want.items():
        if got.get(fname) != digest:
            raise FlowError(f"QA toolchain drifted from R12: {fname} "
                            f"digest {got.get(fname)!r} != {digest!r}")

    # ---- phase 5: server lifecycle in ONE shell (clause B) -------------
    # start/health/driver/kill/wait/pgrep in one shell so wait is a
    # REAL child-process wait (SIGTERM → 143); kill/wait/pgrep read
    # THIS run's PID from logs/qa_server.pid — never a stale PID.
    # The block is executed from a TEMP FILE (not `bash -c`): a bash -c
    # argv would itself carry the literal qa_server.py text and poison
    # the pgrep proof (first R13 flow attempt failed exit 6 on exactly
    # that). After the subshell kill/wait, `uv run` and its python
    # child may survive as orphans (they did on the first attempt), so
    # an explicit assembled-pattern reap runs BEFORE the pgrep proof;
    # the pgrep line certifies none remain.
    lifecycle = f"""\
# --- fake-provider browser QA: start/health/driver/kill/wait/pgrep in
# --- ONE shell so wait is a REAL child-process wait (SIGTERM → 143);
# --- kill/wait/pgrep consume THIS run's PID from logs/qa_server.pid.
# --- The runner executes this block from a temp FILE (bash FILE, not
# --- bash -c) so no process argv carries the qa_server.py literal.
(cd {REPO} && uv run --frozen python "$RUN/qa_server.py") >"$RUN/logs/qa_server.stdout" 2>"$RUN/logs/qa_server.stderr" & SERVER_PID=$!
echo "$SERVER_PID" >"$RUN/logs/qa_server.pid"
code=000
for i in $(seq 1 60); do code=$(curl -s -o "$RUN/logs/qa_server.health" -w "%{{http_code}}" http://127.0.0.1:51555/healthz -H "Host: uxqa1.localhost:51555"); [ "$code" = "200" ] && break; sleep 0.5; done
printf '%s\\n' "$code" >"$RUN/logs/qa_server.health.code"
if [ "$code" != "200" ]; then kill "$SERVER_PID" 2>/dev/null; wait "$SERVER_PID" 2>/dev/null; exit 3; fi
(cd /tmp/neral-ux-qa && node "$RUN/qa_driver_r12.mjs") >"$RUN/logs/driver.stdout" 2>"$RUN/logs/driver.stderr"; code=$?
printf '%s\\n' "$code" >"$RUN/logs/driver.exit"
if [ "$code" -ne 0 ]; then kill "$SERVER_PID" 2>/dev/null; exit 4; fi
kill "$(cat "$RUN/logs/qa_server.pid")"; printf '%s\\n' "$?" >"$RUN/logs/qa_server.kill.exit"
wait "$SERVER_PID"; code=$?
printf '%s\\n' "$code" >"$RUN/logs/qa_server.wait.exit"
printf '%s\\n' "$code" >"$RUN/logs/qa_server.exit"
[ "$code" -eq 143 ] || exit 5
# reap any uv/python orphans the subshell death left behind, then
# PROVE nothing remains (assembled pattern: this file's text never
# contains the expanded literal)
P="qa_serve"; pkill -TERM -f "${{P}}r.py" 2>/dev/null; sleep 1
pgrep -f "${{P}}r.py" >"$RUN/logs/qa_server.pgrep.stdout" 2>"$RUN/logs/qa_server.pgrep.stderr"
printf '%s\\n' "$?" >"$RUN/logs/qa_server.pgrep.exit"
[ "$(cat "$RUN/logs/qa_server.pgrep.exit")" -eq 1 ] || exit 6"""
    lifecycle_file = Path("/tmp/neral-r13-lifecycle.sh")
    lifecycle_file.write_text(lifecycle, encoding="utf-8")
    proc = subprocess.run(["bash", str(lifecycle_file)], cwd=REPO, text=True,
                          capture_output=True,
                          env={**os.environ, "RUN": str(run_dir)})
    lifecycle_file.unlink(missing_ok=True)
    if proc.returncode != 0:
        raise FlowError(f"server lifecycle block failed "
                        f"(bash exit {proc.returncode}); stderr tail: "
                        f"{proc.stderr[-800:]}")
    recorded.append(lifecycle)
    logs = run_dir / "logs"

    def raw(name: str) -> str:
        return (logs / name).read_text(encoding="utf-8",
                                       errors="replace").strip()

    pid, health = raw("qa_server.pid"), raw("qa_server.health.code")
    kill_v, wait_v, pgrep_v = (raw("qa_server.kill.exit"),
                               raw("qa_server.wait.exit"),
                               raw("qa_server.pgrep.exit"))
    if health != "200" or kill_v != "0" or wait_v != "143" or pgrep_v != "1":
        raise FlowError(f"lifecycle raws unexpected: health={health!r} "
                        f"kill={kill_v!r} wait={wait_v!r} pgrep={pgrep_v!r}")

    # ---- phase 6: packaging --------------------------------------------
    proc = _run('ls "$RUN/screenshots" | sort > "$RUN/screenshots_inventory.txt"',
                run_dir)
    if proc.returncode != 0:
        raise FlowError("inventory step failed")
    recorded.append('ls "$RUN/screenshots" | sort > '
                    '"$RUN/screenshots_inventory.txt"')
    (run_dir / "final_candidate_sha.txt").write_text(cand + "\n")
    recorded.append('git rev-parse HEAD > "$RUN/final_candidate_sha.txt"')

    qa = json.loads((run_dir / "qa_result.json").read_text())
    steps_all = qa.get("steps") or []
    qa_passed = sum(1 for s in steps_all if s.get("pass") is True)
    qa_total = len(steps_all)
    qa_shots = qa.get("screenshots")
    if isinstance(qa_shots, dict):
        qa_shots = len(qa_shots)
    if qa_passed != qa_total or qa.get("errors") != [] \
            or not isinstance(qa_shots, int) or qa_shots < 1:
        raise FlowError(f"browser QA not clean: {qa_passed}/{qa_total} "
                        f"steps, errors={qa.get('errors')!r}, "
                        f"screenshots={qa_shots!r}")

    pytest_n = last_passed((logs / "pytest.stdout").read_text(
        encoding="utf-8", errors="replace"))
    if pytest_n < 0 or "failed" in last_line(
            (logs / "pytest.stdout").read_text(encoding="utf-8",
                                               errors="replace")):
        raise FlowError(f"full pytest summary unparsable: {pytest_n!r}")
    vitest_txt = (logs / "vitest.stdout").read_text(encoding="utf-8",
                                                    errors="replace")
    m = VITEST_RE.search(vitest_txt)
    if m is None:
        raise FlowError("vitest Tests summary not found in stdout")
    vitest_n, vitest_files = m.group(1), m.group(2)

    # ---- phase 7: RUN_RECORD REGENERATED from the raw files (clause B) -
    commits_md = "\n".join(
        f"  {i}. `{sha[:7]}` {subject}"
        for i, (sha, subject) in
        enumerate((ln.split(" ", 1) for ln in commits), 1))
    record = RECORD_TEMPLATE
    for token, value in (
            ("@DATE@", time.strftime("%Y-%m-%d")),
            ("@START@", start_utc),
            ("@END@", time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())),
            ("@CAND@", cand),
            ("@CAND7@", cand[:7]),
            ("@COMMITS@", commits_md),
            ("@RED_FAILED@", str(RED_FAILED)),
            ("@RED_PASSED@", str(RED_PASSED)),
            ("@RED_EXIT@", str(RED_EXIT)),
            ("@GREEN_PASSED@", str(GREEN_PASSED)),
            ("@GREEN_EXIT@", str(GREEN_EXIT)),
            ("@PYTEST_N@", str(pytest_n)),
            ("@VITEST_N@", vitest_n),
            ("@VITEST_FILES@", vitest_files),
            ("@QA_PASSED@", str(qa_passed)),
            ("@QA_TOTAL@", str(qa_total)),
            ("@QA_SHOTS@", str(qa_shots)),
            ("@PID@", pid),
            ("@HEALTH@", health),
            ("@KILL@", kill_v),
            ("@WAIT@", wait_v),
            ("@PGREP@", pgrep_v),
            ("@R11@", R11_CAND),
    ):
        record = record.replace(token, value)
    (run_dir / "RUN_RECORD.md").write_text(record, encoding="utf-8")

    # ---- phase 7b: DEPENDENCIES.md + diagnostics.txt --------------------
    node_v = subprocess.run(["node", "-v"], text=True,
                            capture_output=True).stdout.strip()
    npm_v = subprocess.run(["npm", "-v"], text=True,
                           capture_output=True).stdout.strip()
    (run_dir / "DEPENDENCIES.md").write_text(
        "# LOCAL-P1-UX-PARITY-01-R13 QA toolchain dependencies\n\n"
        "| Component | Version |\n|---|---|\n"
        f"| playwright | 1.49.1 (npm, at /tmp/neral-ux-qa) |\n"
        f"| Chromium | bundled with playwright 1.49.1 |\n"
        f"| Node | {node_v} |\n"
        f"| npm | {npm_v} |\n"
        f"| Python | {sys.version.split()[0]} (uv-managed venv: "
        f"starlette 0.41.3, uvicorn 0.32.1, pytest 8.3.4) |\n"
        "| evidence validator | tools/governance/check_evidence.py "
        "(repo, stdlib only, --require-red-green added in R13) |\n"
        "| evidence flow runner | tools/governance/run_evidence_r13.py "
        "(repo, stdlib only, NEW in R13) |\n\n"
        "The QA toolchain is the R12 toolchain UNCHANGED — the sha256.txt\n"
        "digests are asserted equal to the R12 directory's at flow time.\n"
        "Reproduce: run the runner above; it regenerates every artifact,\n"
        "including RUN_RECORD.md, from its own raw files (no stale-PID\n"
        "dependency).\n", encoding="utf-8")
    (run_dir / "diagnostics.txt").write_text(
        "# LOCAL-P1-UX-PARITY-01-R13 diagnostic notes\n\n"
        "- FIRST flow attempt (same candidate, pre-repair runner) FAILED\n"
        "  at the server lifecycle block with bash exit 6: the block was\n"
        "  invoked as `bash -c <text>`, so the bash process's own argv\n"
        "  carried the literal qa_server.py text AND the subshell kill\n"
        "  orphaned the `uv run` + python pair — pgrep honestly found\n"
        "  processes and the flow aborted (no artifacts were massaged;\n"
        "  this is the recorded failure). Repair: the block now runs\n"
        "  from a temp FILE (no argv carries the literal) and an\n"
        "  explicit assembled-pattern reap runs after the subshell\n"
        "  kill/wait, before the pgrep proof. The orphaned processes\n"
        "  from the failed attempt were reaped with the same assembled\n"
        "  pattern before the re-run. The repair lands as the ONE-TIME\n"
        "  Owner-authorized 6th commit (2026-11-27, asked live and\n"
        "  answered; NON-PRECEDENT; landing-time allowlisting per the\n"
        "  R11-7th-commit pattern).\n"
        "- SECOND real-flow attempt (candidate 1dc3329, post-repair\n"
        "  lifecycle) got PAST the lifecycle block but FAILED at the\n"
        "  first validator step with exactly one reason: commands.txt\n"
        "  missing the actual command 'git status' — the committed\n"
        "  runner wrote commands.txt BEFORE the git_status_final and\n"
        "  validator battery lines existed (an ordering defect; nothing\n"
        "  was massaged). Repair: the battery lines are appended and\n"
        "  commands.txt is written COMPLETE before any validator\n"
        "  executes. That repair lands as the ONE-TIME Owner-authorized\n"
        "  7th commit (2026-11-27, asked live and answered;\n"
        "  NON-PRECEDENT; the same landing-time pattern).\n"
        "- This run was produced by tools/governance/run_evidence_r13.py\n"
        f"  in one continuous pass ({start_utc} → "
        f"{time.strftime('%Y%m%dT%H%M%SZ', time.gmtime())}); RUN_RECORD.md\n"
        "  is generated from THIS run's raw files, so re-runs need no\n"
        "  narrative hand-updates (the R12 caveat is gone).\n"
        "- The two negative validator runs are EXPECTED failures and are\n"
        "  required by OD-P1-UX-01-R13 clause E: flagged on the R12\n"
        "  directory (missing red/green raw artifacts) and unflagged on\n"
        "  the R11 directory (the PID mismatch).\n"
        "- The red run copies the candidate's committed copy of\n"
        f"  {TEST_FILE} onto a detached worktree of {R11_CAND[:7]}; the\n"
        "  exact 12 failed / 2 passed / exit 1 is asserted by the flow\n"
        "  and enforced by the flagged validator.\n", encoding="utf-8")

    # ---- phase 8: final clean-tree proof (BEFORE validation: the ------
    # ---- validator requires the git_status_final raw artifacts) -------
    step("git_status_final", 0,
         capline("git_status_final", 0, "git status --short"),
         run_dir, recorded)
    for ext in ("stdout", "stderr"):
        if (logs / f"git_status_final.{ext}").read_text().strip():
            raise FlowError(f"final git status {ext} is not empty")

    # ---- phase 9: validator battery (clauses C/E) -----------------------
    # The battery lines are APPENDED first and commands.txt is written
    # COMPLETE (every executed or about-to-be-executed line, verbatim)
    # BEFORE any validator runs. The second real run exposed the
    # committed runner's ordering defect — commands.txt froze before
    # the git_status_final and validator lines existed, and the
    # unflagged validator rejected it with exactly one reason
    # (missing 'git status'); repaired by the ONE-TIME Owner-
    # authorized 7th commit (2026-11-27; landing-time allowlisting,
    # the same non-precedent pattern as the 6th).
    header = (
        "# LOCAL-P1-UX-PARITY-01-R13 — actual commands, generated and\n"
        "# executed by tools/governance/run_evidence_r13.py as ONE\n"
        "# continuous run from the repo root (OD-P1-UX-01-R13 clause B).\n"
        "# Web commands run in SUBSHELLS; the server lifecycle is ONE\n"
        "# shell whose kill/wait/pgrep consume logs/qa_server.pid; the\n"
        "# runner executes that block from a temp FILE (bash FILE, not\n"
        "# bash -c) so no process argv carries the server literal, and\n"
        "# an explicit assembled-pattern reap precedes the pgrep proof.\n"
        "# The validator battery lines below are written BEFORE the\n"
        "# validators execute, so the file is complete and copy-\n"
        "# executable as one continuous script. Re-runnable from zero:\n"
        "# every value in RUN_RECORD.md comes from THIS run's raw\n"
        "# files.\n\n"
        f"RUN={run_dir}\n\n")
    validator_steps = (
        ("check_evidence", 0,
         capline("check_evidence", 0,
                 'PYTHONPATH=. uv run --frozen python '
                 'tools/governance/check_evidence.py "$RUN" '
                 '"$(git rev-parse HEAD)"')),
        ("check_evidence_flagged", 0,
         capline("check_evidence_flagged", 0,
                 'PYTHONPATH=. uv run --frozen python '
                 'tools/governance/check_evidence.py "$RUN" '
                 '"$(git rev-parse HEAD)" --require-red-green')),
        ("check_evidence_r12_flagged_negative", 1,
         capline("check_evidence_r12_flagged_negative", 1,
                 f"PYTHONPATH=. uv run --frozen python "
                 f"tools/governance/check_evidence.py "
                 f"{RUN12.relative_to(REPO)} {R12_CAND} "
                 f"--require-red-green")),
        ("check_evidence_r11_negative", 1,
         capline("check_evidence_r11_negative", 1,
                 f"PYTHONPATH=. uv run --frozen python "
                 f"tools/governance/check_evidence.py "
                 f"{RUN11.relative_to(REPO)} {R11_CAND}")),
    )
    for _name, _expected, script in validator_steps:
        recorded.append(script)
    (run_dir / "commands.txt").write_text(
        header + "\n\n".join(recorded) + "\n", encoding="utf-8")
    for name, expected, script in validator_steps:
        run_step(name, expected, script, run_dir)
    neg12 = (logs / "check_evidence_r12_flagged_negative.stdout").read_text(
        encoding="utf-8", errors="replace")
    if "pytest_r11_red" not in neg12:
        raise FlowError("the R12 flagged-negative run did not fail on the "
                        "missing red artifacts: " + neg12[:400])
    neg11 = (logs / "check_evidence_r11_negative.stdout").read_text(
        encoding="utf-8", errors="replace")
    if "PID mismatch" not in neg11:
        raise FlowError("the R11 negative run did not fail on the PID "
                        "mismatch: " + neg11[:400])

    print(f"PASS: R13 evidence flow complete at {cand}")
    print(f"  red {RED_FAILED}F/{RED_PASSED}P exit {RED_EXIT} @ {R11_CAND[:7]}"
          f" | green {GREEN_PASSED}P exit {GREEN_EXIT}"
          f" | pytest {pytest_n} | vitest {vitest_n}"
          f" | QA {qa_passed}/{qa_total} | PID {pid} wait {wait_v}")
    return 0


RECORD_TEMPLATE = """\
# LOCAL-P1-UX-PARITY-01-R13 evidence run record

- Date: @DATE@ (flow @START@ → @END@, one continuous run)
- R13 candidate: `@CAND@`
- Append-only on the R12 candidate
  `9e854248141012b93040495883c740b2dbf7ab1a`
- Commits, in authorized order (OD-P1-UX-01-R13's five subjects, each
  exactly once, allowlisted in commit 1 BEFORE any use — true
  pre-registration; NO production code) PLUS the ONE-TIME
  Owner-authorized 6th and 7th commits (2026-11-27, each asked live
  and answered; NON-PRECEDENT; each allowlist entry lands IN its own
  commit — landing-time allowlisting, NOT pre-registration, the
  R11-7th-commit pattern; they repair governance tooling defects of
  the subject-2 runner found on its first real executions — the
  lifecycle pgrep/orphan defect and the commands.txt ordering
  defect; every real failure was honest and is disclosed in
  diagnostics.txt):
@COMMITS@
- Candidate committed BEFORE verification; evidence generated after;
  no commit after evidence; final worktree clean.
- RED/GREEN raw logs (OD-P1-UX-01-R13 clause A) — this block is
  GENERATED from logs/pytest_r11_red.* and logs/pytest_green.*, never
  hand-written:
  - R11-red pytest: @RED_FAILED@ failed / @RED_PASSED@ passed (exit @RED_EXIT@) — the candidate's committed copy of the file on a detached worktree of @R11@
  - candidate-green pytest: @GREEN_PASSED@/@GREEN_PASSED@ passed (exit @GREEN_EXIT@)

## Verification results (all at @CAND7@; raw files in logs/)

| Check | Exit | Result |
|---|---|---|
| `git diff --check` | 0 | clean |
| `make check` | 0 | all governance validators PASS |
| `pytest -q` | 0 | **@PYTEST_N@ passed** |
| `npm test` | 0 | **@VITEST_N@ passed** (@VITEST_FILES@ files) |
| `npm run typecheck` | 0 | 0 errors |
| `npm ci` | 0 | clean reinstall |
| `npm run build` | 0 | success |
| browser QA (fake provider) | 0 | **@QA_PASSED@/@QA_TOTAL@ assertions, 0 errors, @QA_SHOTS@ screenshots** |
| server lifecycle | — | PID @PID@; health @HEALTH@; kill @KILL@; **wait @WAIT@** (real child wait, SIGTERM); pgrep @PGREP@ (assembled pattern, no process remained) |
| evidence validator (flagged, R13) | 0 | PASS (`--require-red-green`) |
| evidence validator (flagged, R12 negative) | 1 | fails: the R12 directory has NO red/green raw artifacts (expected) |
| evidence validator (unflagged, R11 negative) | 1 | fails with the PID mismatch (expected; see below) |
| final `git rev-parse HEAD` | — | `@CAND@` == final_candidate_sha.txt |

## What R13 changed, per OD clause

1. **Red/green raw logs (A)** — the fail-on-R11 and pass-on-candidate
   proofs are now RAW artifacts (command/stdout/stderr/exit) produced
   by this flow; the exact counts are asserted by the flow and
   enforced by the flagged validator.
2. **Flow refactor (B)** — RUN_RECORD.md is REGENERATED from this
   run's raw files BEFORE validation (candidate SHA, PID, health,
   kill, wait, pgrep, red/green and suite counts), and kill/wait/
   pgrep consume THIS run's PID from logs/qa_server.pid. Re-running
   the flow from zero converges to PASS with the new run's own PID —
   the R12 re-run caveat (and the R11 PID mismatch it bred) is
   abolished by construction.
3. **Validator extension (C)** — `check_evidence.py
   --require-red-green` REQUIRES the raw red/green artifacts and
   command lines (the worktree add, the R11 candidate SHA literal,
   the test file path), enforces the exact counts/exits from the RAW
   logs, and cross-checks the RUN_RECORD red/green tokens against
   those raw logs. Flag-gated: without it the R11/R12 directories
   keep validating unchanged.
4. **Receipt-recovery identity tests (D)** — the §5.5 recovered
   blob-reference event's committed identity carries provider_call_id
   EXACTLY equal to that same event's envelope key; a wrong or null
   receipt provider_call_id commits its recovered event but forms NO
   committed identity; the follow-up plain analyze stays typed-gated
   with zero provider calls.
5. **NO production code changed** — this round repairs evidence
   auditability only; all product guarantees of R0-R12 hold.

## The negative validator runs (OD clauses C/E)

- Flagged validator on the R12 directory exits 1 because the R12
  format has no pytest_r11_red./pytest_green. raw artifacts — a
  narrative-only red/green claim can no longer pass a flagged
  validation.
- Unflagged validator on the R11 directory exits 1 with exactly the
  PID mismatch (`RUN_RECORD says 74189, qa_server.pid records
  74167`) — the R12 behavior, re-proven at R13.

## Hard guarantees (test-proven)

- RED at 35e257e: exactly @RED_FAILED@ failed / @RED_PASSED@ passed,
  exit @RED_EXIT@ — the R11 identity defect, now backed by raw logs.
- GREEN at this candidate: exactly @GREEN_PASSED@ passed, exit
  @GREEN_EXIT@ — same file, byte-unmodified.
- All R12 guarantees hold unchanged (@PYTEST_N@ tests total, zero
  product changes this round): the production identity carries the
  REAL provider_call_id; wrong/missing/malformed outer ids form NO
  identity; markers stay active/visible/gated; confirm follows the
  original contract; legacy inline compatibility explicit; blob
  digest mismatch keeps the typed integrity error.
- NEW (subject 3): the receipt-recovery blob-reference identity
  carries the SAME event's envelope key; tampered (wrong) or null
  receipt provider_call_id forms NO committed identity; the
  follow-up plain analyze is typed-gated with zero provider calls.
- The RUN_RECORD narrative can no longer disagree with the raw
  lifecycle files OR with the raw red/green logs without failing the
  validator.

## Soft constraints (prompt-only, disclosed)

- Arabic-numeral precision patterns only; Chinese-numeral quantities
  and unpatterned phrasing are not deterministically rejected.

## Not implemented

- About Me / long-term understanding — LOCAL-P1-UX-PARITY-02.

## Owner pending

- Real-Provider acceptance (fake only, zero real calls, zero cost).
- Product-experience acceptance of the recovery surfaces (machine QA
  is not Owner acceptance).
- THIS R13 evidence run's Owner review (an engineering pass is NOT
  product acceptance).

## Not claimed

- Complete SaaS parity; any Gate change; any product behavior change.
"""


if __name__ == "__main__":
    try:
        sys.exit(main())
    except FlowError as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        sys.exit(1)
