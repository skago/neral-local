#!/usr/bin/env python3
"""LOCAL-P1-UX-PARITY-01-R14 canonical evidence runner (governance
tooling).

OD-P1-UX-01-R14: this script is THE CANONICAL from-zero reproduction
entry point for the R14 evidence run. commands.txt in the run
directory is the AUDIT TRAIL of the commands this runner executed —
it alone does NOT regenerate RUN_RECORD.md, DEPENDENCIES.md,
diagnostics.txt, receipts/, or the validator battery; this runner
does, in one continuous pass.

Owner findings repaired here (no product code anywhere):
- PID-BOUND lifecycle: the server is started with `exec` so the pid
  written to logs/qa_server.pid IS the actual managed server process;
  kill and wait target THAT process; there is NO pkill anywhere; the
  no-residue pgrep is scoped to THIS round's unique run-directory
  identity (the server's own argv path).
- VITEST counts: both raw summary lines (`Test Files  N passed (M)`,
  `Tests  X passed (Y)`) are parsed and the RUN_RECORD carries
  "X tests / N files"; the flagged validator cross-checks both.
- IMMUTABLE receipts: every successful from-zero run persists
  receipts/run-<started>-<serverpid>.json (candidate, server PID,
  start/end UTC, exit code at write, per-step exits, validator
  results, artifact summary SHA-256). Receipts are NEVER overwritten
  by a later run; the flagged validator verifies every receipt's
  integrity against disk. Convergence claims cite receipts.
- RED/GREEN raw logs preserved from R13: R11-red EXACTLY 12 failed /
  2 passed exit 1 (committed copy of the R12 test file on a detached
  35e257e worktree — any other result ABORTS), candidate-green
  EXACTLY 14 passed exit 0.

Usage (from the repo root, at the final candidate, clean worktree):
    PYTHONPATH=. uv run --frozen python tools/governance/run_evidence_r14.py \
        docs/evidence/runs/2026-11-27-ui-parity-01-R14

Stdlib only.
"""
from __future__ import annotations

import hashlib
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
WORKTREE = "/tmp/neral-r14-red"
TEST_FILE = "tests/runtime/test_p1_ux_parity_r12.py"

# the full authorized commit range since the R12 candidate, in order:
# the seven R13 commits (five pre-registered + two Owner-authorized
# one-time repairs, ratified by OD-P1-UX-01-R14) then the four R14
# subjects (pre-registered in the R14 governance commit)
AUTHORIZED_COMMITS = (
    # R13 (OD-P1-UX-01-R13 clause 1 + the two ratified one-time repairs)
    "chore: authorize LOCAL-P1-UX-PARITY-01-R13 remediation",
    "chore: mechanize LOCAL-P1-UX-PARITY-01-R13 evidence flow",
    "test: prove LOCAL-P1-UX-PARITY-01-R13 receipt recovery identity",
    "docs: index LOCAL-P1-UX-PARITY-01-R13 evidence format",
    "chore: finalize LOCAL-P1-UX-PARITY-01-R13 evidence candidate",
    "fix: correct LOCAL-P1-UX-PARITY-01-R13 evidence flow lifecycle",
    "fix: correct LOCAL-P1-UX-PARITY-01-R13 evidence flow execution record",
    # R14 (OD-P1-UX-01-R14 clause 1 + the one-time Owner-authorized
    # 5th commit, subject dictated VERBATIM by the Owner)
    "chore: authorize LOCAL-P1-UX-PARITY-01-R14 remediation",
    "chore: mechanize LOCAL-P1-UX-PARITY-01-R14 evidence receipts",
    "docs: correct LOCAL-P1-UX-PARITY-01-R14 evidence claims",
    "chore: finalize LOCAL-P1-UX-PARITY-01-R14 evidence candidate",
    "fix: scope LOCAL-P1-UX-PARITY-01-R14 receipt verification to current run",
)

RED_FAILED, RED_PASSED, RED_EXIT = 12, 2, 1
GREEN_PASSED, GREEN_EXIT = 14, 0

RED_SUMMARY_RE = re.compile(r"(\d+) failed, (\d+) passed")
PASSED_RE = re.compile(r"(\d+) passed")
VITEST_FILES_RE = re.compile(r"Test Files\s+(\d+) passed \((\d+)\)")
VITEST_TESTS_RE = re.compile(r"Tests\s+(\d+) passed \((\d+)\)")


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
        print("usage: run_evidence_r14.py RUN_DIR", file=sys.stderr)
        return 2
    run_dir = Path(sys.argv[1]).resolve()
    start_utc = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())

    # ---- phase 0: preflight (refuses a dirty HEAD; from-zero state,
    # ---- receipts/ preserved — never overwritten) ----------------------
    cand = git("rev-parse", "HEAD").strip()
    if not re.fullmatch(r"[0-9a-f]{40}", cand):
        raise FlowError(f"HEAD is not a 40-hex commit: {cand!r}")
    if git("status", "--short").strip():
        raise FlowError("worktree is dirty — commit the final candidate "
                        "BEFORE running the evidence flow")
    if cand == R11_CAND:
        raise FlowError("HEAD must be the R14 candidate, not the R11 base")
    commits = [ln for ln in
               git("log", "--format=%H %s", f"{R12_CAND}..HEAD")
               .strip().splitlines() if ln]
    commits.reverse()  # oldest first
    if [ln.split(" ", 1)[1] for ln in commits] != list(AUTHORIZED_COMMITS):
        raise FlowError(
            "the commit range since the R12 candidate is not exactly the "
            "authorized R13+R14 subjects in order:\n  "
            + "\n  ".join(commits))

    # from-zero: remove every artifact this flow owns (never other
    # runs, never receipts/ — they are immutable per-run records)
    run_dir.mkdir(parents=True, exist_ok=True)
    for sub in ("logs", "screenshots"):
        shutil.rmtree(run_dir / sub, ignore_errors=True)
    (run_dir / "logs").mkdir(parents=True)
    (run_dir / "screenshots").mkdir()
    (run_dir / "receipts").mkdir(exist_ok=True)
    for name in ("qa_result.json", "RUN_RECORD.md", "sha256.txt",
                 "screenshots_inventory.txt", "final_candidate_sha.txt",
                 "DEPENDENCIES.md", "diagnostics.txt",
                 "qa_server.py", "qa_driver_r12.mjs", "qa_bootstrap_url.txt"):
        (run_dir / name).unlink(missing_ok=True)

    recorded: list[str] = []
    step_exits: dict[str, str] = {}

    def capline(name: str, expected: int, body: str) -> str:
        """The recorded audit-trail form: body + redirects + numeric
        exit capture. `body` must be redirect-free."""
        return (f"{body} >\"$RUN/logs/{name}.stdout\" "
                f"2>\"$RUN/logs/{name}.stderr\"; code=$?; "
                f"printf '%s\\n' \"$code\" "
                f">\"$RUN/logs/{name}.exit\"; test \"$code\" -eq {expected}")

    # ---- phase 1: static battery --------------------------------------
    step_exits["git_diff_check"] = step(
        "git_diff_check", 0, capline("git_diff_check", 0, "git diff --check"),
        run_dir, recorded)
    step_exits["make_check"] = step(
        "make_check", 0, capline("make_check", 0, "make check"),
        run_dir, recorded)
    step_exits["pytest"] = step(
        "pytest", 0,
        capline("pytest", 0, "PYTHONPATH=. uv run --frozen pytest -q"),
        run_dir, recorded)
    step_exits["vitest"] = step(
        "vitest", 0, capline("vitest", 0, "(cd apps/web && npm test)"),
        run_dir, recorded)
    step_exits["typecheck"] = step(
        "typecheck", 0,
        capline("typecheck", 0, "(cd apps/web && npm run typecheck)"),
        run_dir, recorded)
    step_exits["npm_ci"] = step(
        "npm_ci", 0, capline("npm_ci", 0, "(cd apps/web && npm ci)"),
        run_dir, recorded)
    step_exits["build"] = step(
        "build", 0, capline("build", 0, "(cd apps/web && npm run build)"),
        run_dir, recorded)

    # ---- phase 2: the R11 RED run (exact 12F/2P exit 1) ----------------
    step_exits["worktree_add"] = step(
        "worktree_add", 0,
        capline("worktree_add", 0,
                f"rm -rf {WORKTREE}; git worktree prune; "
                f"git worktree add {WORKTREE} {R11_CAND} --detach"),
        run_dir, recorded)
    step_exits["red_copy"] = step(
        "red_copy", 0,
        capline("red_copy", 0, f"cp {TEST_FILE} {WORKTREE}/{TEST_FILE}"),
        run_dir, recorded)
    step_exits["pytest_r11_red"] = step(
        "pytest_r11_red", RED_EXIT,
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
                        f"ABORT (nothing may be massaged)")
    step_exits["worktree_remove"] = step(
        "worktree_remove", 0,
        capline("worktree_remove", 0,
                f"git worktree remove --force {WORKTREE}"),
        run_dir, recorded)
    _run("git worktree prune", run_dir)

    # ---- phase 3: the candidate GREEN run (exact 14P exit 0) -----------
    step_exits["pytest_green"] = step(
        "pytest_green", GREEN_EXIT,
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
    step_exits["toolchain_copy"] = step(
        "toolchain_copy", 0,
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
    want = {ln.split(None, 1)[1].strip(): ln.split(None, 1)[0].strip()
            for ln in (RUN12 / "sha256.txt").read_text().splitlines()
            if ln.strip()}
    got = {ln.split(None, 1)[1].strip(): ln.split(None, 1)[0].strip()
           for ln in (run_dir / "sha256.txt").read_text().splitlines()
           if ln.strip()}
    for fname, digest in want.items():
        if got.get(fname) != digest:
            raise FlowError(f"QA toolchain drifted from R12: {fname} "
                            f"digest {got.get(fname)!r} != {digest!r}")

    # ---- phase 5: PID-BOUND server lifecycle (OD-P1-UX-01-R14 clause A)
    # The subshell `exec`s the venv python so $! IS the actual server
    # process; the pid file binds THAT process; kill and wait target
    # THAT process (re-proven: SIGTERM → wait 143, process reaped, no
    # orphan). NO pkill exists in this flow. The no-residue pgrep is
    # scoped to THIS run's identity: the server argv contains this
    # run's unique directory path. The block runs from a TEMP FILE so
    # no process argv carries the literal server text.
    run_id = f"{run_dir.name}/qa_server.py"
    lifecycle = f"""\
# --- fake-provider browser QA, PID-BOUND (OD-P1-UX-01-R14 clause A):
# --- the subshell execs the server so qa_server.pid IS the actual
# --- managed process; kill/wait target it; NO pkill exists; the
# --- no-residue pgrep is scoped to THIS run's unique identity
# --- ({run_id}); the block is executed by the runner from a temp
# --- FILE so no process argv carries the literal server text
( cd {REPO} && exec {REPO}/.venv/bin/python "$RUN/qa_server.py" ) >"$RUN/logs/qa_server.stdout" 2>"$RUN/logs/qa_server.stderr" & SERVER_PID=$!
echo "$SERVER_PID" >"$RUN/logs/qa_server.pid"
[ "$(cat "$RUN/logs/qa_server.pid")" = "$SERVER_PID" ] || exit 2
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
# no-residue proof, scoped to THIS run's identity — never a global
# server pattern; any hit here is an HONEST failure
pgrep -f "{run_id}" >"$RUN/logs/qa_server.pgrep.stdout" 2>"$RUN/logs/qa_server.pgrep.stderr"
printf '%s\\n' "$?" >"$RUN/logs/qa_server.pgrep.exit"
[ "$(cat "$RUN/logs/qa_server.pgrep.exit")" -eq 1 ] || exit 6"""
    lifecycle_file = Path("/tmp/neral-r14-lifecycle.sh")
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

    pytest_txt = (logs / "pytest.stdout").read_text(encoding="utf-8",
                                                    errors="replace")
    pytest_n = last_passed(pytest_txt)
    if pytest_n < 0 or "failed" in last_line(pytest_txt):
        raise FlowError(f"full pytest summary unparsable: {pytest_n!r}")
    vitest_txt = (logs / "vitest.stdout").read_text(encoding="utf-8",
                                                    errors="replace")
    mfiles = VITEST_FILES_RE.search(vitest_txt)
    mtests = VITEST_TESTS_RE.search(vitest_txt)
    if mfiles is None or mtests is None:
        raise FlowError("vitest Test Files / Tests summary lines not "
                        "found in stdout (both are required)")
    vitest_files = int(mfiles.group(1))
    vitest_tests = int(mtests.group(1))
    if int(mfiles.group(2)) != vitest_files \
            or int(mtests.group(2)) != vitest_tests:
        raise FlowError("vitest summary lines are not of the form "
                        "'N passed (N)'")

    # ---- phase 7: RUN_RECORD REGENERATED from the raw files ------------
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
            ("@VITEST_TESTS@", str(vitest_tests)),
            ("@VITEST_FILES@", str(vitest_files)),
            ("@QA_PASSED@", str(qa_passed)),
            ("@QA_TOTAL@", str(qa_total)),
            ("@QA_SHOTS@", str(qa_shots)),
            ("@PID@", pid),
            ("@HEALTH@", health),
            ("@KILL@", kill_v),
            ("@WAIT@", wait_v),
            ("@PGREP@", pgrep_v),
            ("@RUN_ID@", run_id),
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
        "# LOCAL-P1-UX-PARITY-01-R14 QA toolchain dependencies\n\n"
        "| Component | Version |\n|---|---|\n"
        f"| playwright | 1.49.1 (npm, at /tmp/neral-ux-qa) |\n"
        f"| Chromium | bundled with playwright 1.49.1 |\n"
        f"| Node | {node_v} |\n"
        f"| npm | {npm_v} |\n"
        f"| Python | {sys.version.split()[0]} (uv-managed venv: "
        f"starlette 0.41.3, uvicorn 0.32.1, pytest 8.3.4) |\n"
        "| evidence validator | tools/governance/check_evidence.py "
        "(repo, stdlib only; --require-red-green extended in R14 with "
        "vitest files/tests cross-check and receipt integrity) |\n"
        "| CANONICAL reproduction entry point | "
        "tools/governance/run_evidence_r14.py (repo, stdlib only) |\n\n"
        "The QA toolchain is the R12 toolchain UNCHANGED — the "
        "sha256.txt digests are asserted equal to the R12 directory's "
        "at flow time. commands.txt in this directory is the AUDIT "
        "TRAIL of the commands the runner executed; it alone does NOT "
        "regenerate this evidence — the runner above does, from zero.\n",
        encoding="utf-8")
    (run_dir / "diagnostics.txt").write_text(
        "# LOCAL-P1-UX-PARITY-01-R14 diagnostic notes\n\n"
        "- WHY R14 EXISTS: the Owner independently re-reviewed the R13\n"
        "  candidate 9161c5f as NEEDS_REPAIR (OD-P1-UX-01-R14): the R13\n"
        "  lifecycle killed a bash subshell while the real server\n"
        "  survived as an orphan and the residue proof used a GLOBAL\n"
        "  pkill; vitest counts were ambiguous prose; commands.txt was\n"
        "  overclaimed as independently from-zero executable; the R13\n"
        "  convergence claim rested on chat PIDs only.\n"
        "- PID-BOUND LIFECYCLE (repaired): the subshell execs the venv\n"
        "  python so qa_server.pid IS the actual managed server\n"
        "  process; kill and wait target it; SIGTERM to that process\n"
        "  yields wait 143 with the process reaped and NO orphan\n"
        "  (empirically re-proven before this round was authorized);\n"
        "  NO pkill exists anywhere in this flow; the no-residue pgrep\n"
        "  pattern is scoped to THIS run's identity (" + run_id + ").\n"
        "- RECEIPTS (as amended by the one-time 5th commit): every run\n"
        "  writes receipts/run-<started>-<serverpid>.json and the\n"
        "  ATOMIC receipts/CURRENT pointer is renamed onto it; only\n"
        "  the CURRENT receipt is disk-hash verified — by the\n"
        "  --authoritative-convergence validator that runs AFTER the\n"
        "  receipt exists, never against a stale predecessor (the\n"
        "  pre-repair second execution failed on exactly that:\n"
        "  preserved d098cc0 receipt hashes vs regenerated artifacts;\n"
        "  its partially regenerated RUN_RECORD's flagged/final PASS\n"
        "  narrative contradicted the actual logs — recorded in the\n"
        "  OD amendment). The authoritative mode requires >=2\n"
        "  distinct-PID/time same-candidate receipts: the FIRST\n"
        "  post-repair run of a new candidate is an expected\n"
        "  structural primer (its authoritative step fails with the\n"
        "  convergence reason; its receipt is kept unattested); the\n"
        "  two consecutive successful runs follow it. The immutable\n"
        "  attestation binds the receipt file hash to the\n"
        "  authoritative exit 0.\n"
        "- The negative validator runs are EXPECTED failures: flagged\n"
        "  on the R12 directory (missing red/green artifacts, receipts\n"
        "  dir, vitest token) and unflagged on the R11 directory (the\n"
        "  PID mismatch).\n"
        "- The red run copies the candidate's committed copy of\n"
        f"  {TEST_FILE} onto a detached worktree of {R11_CAND[:7]}; the\n"
        "  exact 12 failed / 2 passed / exit 1 is asserted by the flow\n"
        "  and enforced by the flagged validator.\n", encoding="utf-8")

    # ---- phase 8: clean-tree proof BEFORE validation --------------------
    step_exits["git_status_final"] = step(
        "git_status_final", 0,
        capline("git_status_final", 0, "git status --short"),
        run_dir, recorded)
    for ext in ("stdout", "stderr"):
        if (logs / f"git_status_final.{ext}").read_text().strip():
            raise FlowError(f"final git status {ext} is not empty")

    # ---- phase 9: validator battery; commands.txt (the AUDIT TRAIL)
    # ---- is written COMPLETE — including the battery lines below —
    # ---- BEFORE any validator executes (the R13 ordering lesson)
    header = (
        "# LOCAL-P1-UX-PARITY-01-R14 — AUDIT TRAIL of the commands\n"
        "# tools/governance/run_evidence_r14.py executed, in order.\n"
        "# This file is NOT the reproduction entry point and does NOT\n"
        "# regenerate RUN_RECORD.md / DEPENDENCIES.md / diagnostics.txt\n"
        "# / receipts/ by itself — the CANONICAL from-zero reproduction\n"
        "# is the runner above. Recorded values: RUN=..., web commands\n"
        "# in SUBSHELLS; the server lifecycle block runs from a temp\n"
        "# FILE (bash FILE, not bash -c) and is PID-BOUND (exec: the\n"
        "# pid file IS the managed server process; kill/wait target it;\n"
        "# no pkill; the no-residue pgrep is scoped to this run's\n"
        "# identity). The receipt + ATOMIC receipts/CURRENT pointer and\n"
        "# the immutable attestation are runner file operations (not\n"
        "# shell commands); the --authoritative-convergence line below\n"
        "# is written BEFORE it executes, after CURRENT points at this\n"
        "# run's receipt.\n\n"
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
    # the AUTHORITATIVE convergence validator runs LAST — after the
    # receipt is written and CURRENT atomically updated — so its
    # disk-hash verification covers THIS run's receipt only, never a
    # stale predecessor's (the pre-repair second execution failed on
    # exactly that; OD-P1-UX-01-R14 amendment). Its audit-trail line
    # is written up-front so commands.txt is complete before any
    # validator reads it.
    authoritative_line = capline(
        "check_evidence_authoritative", 0,
        'PYTHONPATH=. uv run --frozen python '
        'tools/governance/check_evidence.py "$RUN" '
        '"$(git rev-parse HEAD)" --authoritative-convergence')
    for _name, _expected, script in validator_steps:
        recorded.append(script)
    (run_dir / "commands.txt").write_text(
        header + "\n\n".join(recorded + [authoritative_line]) + "\n",
        encoding="utf-8")
    validator_results: dict[str, int] = {}
    for name, expected, script in validator_steps:
        validator_results[name] = int(run_step(name, expected, script,
                                               run_dir))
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

    # ---- phase 10: the immutable per-run receipt + atomic CURRENT -----
    # (clause D as amended). The receipt records
    # exit_code_at_receipt_write (never an unconditional total-0
    # claim); CURRENT is updated by ATOMIC rename to name THIS run's
    # receipt; the authoritative validator then disk-hash-verifies
    # the CURRENT receipt; an immutable attestation finally binds
    # this receipt's file hash to the authoritative exit 0.
    receipt_name = f"run-{start_utc}-{pid}.json"
    receipt_path = run_dir / "receipts" / receipt_name
    if receipt_path.exists():
        raise FlowError(f"receipt {receipt_name} already exists — "
                        f"receipts are immutable; aborting")
    artifact_names = (
        "RUN_RECORD.md", "commands.txt", "final_candidate_sha.txt",
        "sha256.txt", "qa_result.json",
        "logs/pytest.stdout", "logs/vitest.stdout",
        "logs/typecheck.stdout", "logs/build.stdout",
        "logs/pytest_r11_red.stdout", "logs/pytest_green.stdout",
        "logs/qa_server.pid", "logs/qa_server.wait.exit",
    )
    artifacts: dict[str, str] = {}
    for name in artifact_names:
        target = run_dir / name
        if not target.is_file():
            raise FlowError(f"receipt artifact missing: {name}")
        artifacts[name] = hashlib.sha256(target.read_bytes()).hexdigest()
    receipt = {
        "candidate": cand,
        "run_dir": str(run_dir),
        "started_utc": start_utc,
        "ended_utc": time.strftime("%Y%m%dT%H%M%SZ", time.gmtime()),
        "server_pid": int(pid),
        "runner_pid": os.getpid(),
        "exit_code_at_receipt_write": 0,
        "note": "exit code as of receipt write — NOT an unconditional "
                "total-exit-0 claim; the authoritative convergence "
                "validator runs AFTER this receipt and the immutable "
                "attestation binds this receipt's file hash to its "
                "final exit 0",
        "steps": step_exits,
        "validators": validator_results,
        "artifact_sha256": artifacts,
    }
    receipt_path.write_text(json.dumps(receipt, indent=2,
                                       ensure_ascii=False) + "\n",
                            encoding="utf-8")
    # ATOMIC pointer update: temp file + os.replace rename
    current_tmp = run_dir / "receipts" / f".CURRENT.tmp.{os.getpid()}"
    current_tmp.write_text(receipt_name + "\n", encoding="utf-8")
    os.replace(current_tmp, run_dir / "receipts" / "CURRENT")

    # ---- phase 11: the AUTHORITATIVE convergence validator -------------
    # Disk-hash verification NOW applies to THIS run's receipt (CURRENT
    # points here); >=2 distinct-PID/time same-candidate receipts are
    # required — structurally impossible on a NEW candidate's first
    # post-repair execution (the disclosed primer), satisfied from the
    # second onward. Exit must be 0 for overall PASS.
    run_step("check_evidence_authoritative", 0, authoritative_line,
             run_dir)

    # ---- phase 12: the immutable final attestation (two-phase proof) --
    # Binds THIS receipt's file hash to the authoritative exit 0.
    # Written only after the authoritative PASS; never overwritten.
    attestation_name = f"attestation-{start_utc}-{pid}.json"
    attestation_path = run_dir / "receipts" / attestation_name
    if attestation_path.exists():
        raise FlowError(f"attestation {attestation_name} already exists "
                        f"— attestations are immutable; aborting")
    attestation = {
        "receipt": receipt_name,
        "receipt_sha256": hashlib.sha256(
            receipt_path.read_bytes()).hexdigest(),
        "final_validator": "check_evidence_authoritative",
        "final_exit_code": 0,
        "written_utc": time.strftime("%Y%m%dT%H%M%SZ", time.gmtime()),
    }
    attestation_path.write_text(json.dumps(attestation, indent=2,
                                           ensure_ascii=False) + "\n",
                                encoding="utf-8")

    print(f"PASS: R14 evidence flow complete at {cand}")
    print(f"  red {RED_FAILED}F/{RED_PASSED}P exit {RED_EXIT} @ {R11_CAND[:7]}"
          f" | green {GREEN_PASSED}P exit {GREEN_EXIT}"
          f" | pytest {pytest_n} | vitest {vitest_tests} tests / "
          f"{vitest_files} files | QA {qa_passed}/{qa_total}"
          f" | PID-bound server {pid} wait {wait_v}"
          f" | receipt {receipt_name} (CURRENT; attested by "
          f"{attestation_name})")
    return 0


RECORD_TEMPLATE = """\
# LOCAL-P1-UX-PARITY-01-R14 evidence run record

- Date: @DATE@ (flow @START@ → @END@, one continuous run)
- R14 candidate: `@CAND@`
- Append-only on the R13 tip
  `9161c5f39abe3db0ba711a60f3e35956cbb10121`
- Commits, in authorized order (the four OD-P1-UX-01-R14 subjects,
  each exactly once, allowlisted in the R14 governance commit BEFORE
  any use — true pre-registration; NO product code; the preceding
  seven R13 commits — five pre-registered subjects plus the two
  ratified Owner-authorized one-time repairs — are ratified by
  OD-P1-UX-01-R14 and listed verbatim for the complete audit trail):
@COMMITS@
- Candidate committed BEFORE verification; evidence generated after;
  no commit after evidence; final worktree clean.
- RED/GREEN raw logs (carried from OD-P1-UX-01-R13 clause A;
  GENERATED from logs/pytest_r11_red.* and logs/pytest_green.*,
  never hand-written):
  - R11-red pytest: @RED_FAILED@ failed / @RED_PASSED@ passed (exit @RED_EXIT@) — the candidate's committed copy of the file on a detached worktree of @R11@
  - candidate-green pytest: @GREEN_PASSED@/@GREEN_PASSED@ passed (exit @GREEN_EXIT@)

## Verification results (all at @CAND7@; raw files in logs/)

| Check | Exit | Result |
|---|---|---|
| `git diff --check` | 0 | clean |
| `make check` | 0 | all governance validators PASS |
| `pytest -q` | 0 | **@PYTEST_N@ passed** |
| `npm test` (vitest) | 0 | **@VITEST_TESTS@ tests / @VITEST_FILES@ files** (both raw summary lines cross-checked by the flagged validator) |
| `npm run typecheck` | 0 | 0 errors |
| `npm ci` | 0 | clean reinstall |
| `npm run build` | 0 | success |
| browser QA (fake provider) | 0 | **@QA_PASSED@/@QA_TOTAL@ assertions, 0 errors, @QA_SHOTS@ screenshots** |
| server lifecycle (PID-BOUND) | — | server PID @PID@ — qa_server.pid IS the managed process and kill/wait targeted it (verified equal in-flow); health @HEALTH@; kill @KILL@; **wait @WAIT@** (real wait of THIS round's server, SIGTERM); pgrep @PGREP@ scoped to this run's identity (@RUN_ID@); NO pkill exists in this flow |
| evidence validator (unflagged) | 0 | PASS |
| evidence validator (flagged) | 0 | PASS (`--require-red-green`; receipts internal-integrity layer) |
| evidence validator (flagged, R12 negative) | 1 | fails: the R12 directory has NO red/green raw artifacts / receipts / vitest token (expected) |
| evidence validator (unflagged, R11 negative) | 1 | fails with the PID mismatch (expected; see below) |
| evidence validator (authoritative) | see `logs/check_evidence_authoritative.exit` | runs AFTER this record and the receipt; `--authoritative-convergence` disk-verifies the CURRENT receipt, requires ≥2 distinct-PID/time same-candidate receipts, and verifies attestations — this record deliberately does NOT pre-claim its verdict; the exit-0 result is bound to the receipt hash by the immutable attestation |
| final `git rev-parse HEAD` | — | `@CAND@` == final_candidate_sha.txt |

## Per-run receipts, scoped by candidate (OD-P1-UX-01-R14 clause D as amended)

- receipts/ holds ONE immutable JSON receipt per run (candidate,
  server PID, start/end UTC, exit_code_at_receipt_write, per-step
  exits, validator results, artifact summary SHA-256). Receipts are
  NEVER overwritten. The ATOMIC `receipts/CURRENT` pointer names
  THIS run's receipt; only the CURRENT receipt is disk-hash
  verified (by the authoritative validator, after this record).
- Receipts of EARLIER candidates (e.g. the pre-repair d098cc0
  receipt) are preserved superseded history and never count toward
  this candidate's convergence.
- `--authoritative-convergence` requires ≥2 successful receipts for
  THIS candidate with distinct server_pid and started_utc — on the
  FIRST post-repair execution of a new candidate that cannot pass
  yet (the disclosed structural primer); the two consecutive
  successful runs cited for convergence follow it.
- The immutable attestation (`attestation-<started>-<pid>.json`)
  binds this receipt's file hash to the authoritative validator's
  exit 0 — written only after that PASS. An unattested receipt is a
  visible draft, never cited as a converged success.

## What R14 changed, per OD clause

1. **PID-bound lifecycle (A)** — the R13 flow killed a bash subshell
   while the real server survived as an orphan and needed a GLOBAL
   pkill. R14 execs the server so the pid file binds the ACTUAL
   managed process; kill/wait target it; there is NO pkill; the
   no-residue proof is scoped to this run's identity.
2. **Vitest counts (B)** — the RUN_RECORD states "@VITEST_TESTS@ tests /
   @VITEST_FILES@ files" and the flagged validator cross-checks BOTH
   raw summary lines (`Test Files` and `Tests`) from vitest.stdout;
   failing-capable rule tests pin this.
3. **commands.txt reclassified (C)** — it is the AUDIT TRAIL of
   actually-executed commands, NOT the reproduction entry point; the
   canonical from-zero reproduction is
   tools/governance/run_evidence_r14.py.
4. **Immutable receipts (D)** — every successful run persists a
   receipt; convergence claims cite receipts.
5. **Governance truth (ratification)** — OD-P1-UX-01-R14 ratifies the
   R13 6th/7th Owner-authorized one-time commits and corrects the
   PROGRAM_STATE "five commits" statement (R13 has SEVEN commits; its
   candidate is the tip 9161c5f).
6. **Receipt verification scoped to the current run (one-time
   Owner-authorized 5th commit)** — the pre-repair second execution
   honestly failed because full disk-hash verification applied to the
   PRESERVED pre-repair receipt's stale artifact hashes; the fix:
   candidate-scoped receipts, atomic CURRENT pointer, layered
   validator, --authoritative-convergence with ≥2 distinct-PID/time
   same-candidate receipts, and the two-phase attestation binding
   receipt hash to final exit 0. Failure facts ratified in the
   OD-P1-UX-01-R14 amendment (including the then-inconsistent
   RUN_RECORD flagged/final PASS narrative of the interrupted
   execution).
7. **NO product code changed** — all product guarantees of R0-R13
   hold.

## The negative validator runs (OD-P1-UX-01-R14)

- Flagged validator on the R12 directory exits 1: no red/green raw
  artifacts, no receipts/, no vitest token — narrative-only claims
  can no longer pass a flagged validation.
- Unflagged validator on the R11 directory exits 1 with exactly the
  PID mismatch (`RUN_RECORD says 74189, qa_server.pid records
  74167`) — unchanged R12 behavior, re-proven at R14.

## Hard guarantees (test-proven)

- RED at 35e257e: exactly @RED_FAILED@ failed / @RED_PASSED@ passed,
  exit @RED_EXIT@ — the R11 identity defect, backed by raw logs.
- GREEN at this candidate: exactly @GREEN_PASSED@ passed, exit
  @GREEN_EXIT@ — same file, byte-unmodified.
- All R13 guarantees hold unchanged (@PYTEST_N@ tests total, zero
  product changes this round): the receipt-recovery identity carries
  the SAME event's envelope key; wrong/null receipt ids form NO
  identity with the typed zero-call gate held; the production
  identity carries the REAL provider_call_id; the RUN_RECORD
  narrative cannot disagree with the raw lifecycle files or the raw
  red/green logs without failing the validator.

## Soft constraints (prompt-only, disclosed)

- Arabic-numeral precision patterns only; Chinese-numeral quantities
  and unpatterned phrasing are not deterministically rejected.

## Not implemented

- About Me / long-term understanding — LOCAL-P1-UX-PARITY-02.

## Owner pending

- Real-Provider acceptance (fake only, zero real calls, zero cost).
- Product-experience acceptance of the recovery surfaces (machine QA
  is not Owner acceptance).
- THIS R14 evidence run's Owner review (an engineering pass is NOT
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
