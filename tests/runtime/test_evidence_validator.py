"""LOCAL-P1-UX-PARITY-01-R11 evidence validator rule tests.

OD-P1-UX-01-R11 clause E: three consecutive rounds (R8-R10) shipped
evidence-record errors, so the evidence FORMAT itself is now validated
mechanically. These tests fix the rules of
tools/governance/check_evidence.py: real command strings in commands.txt
(summary-only files FAIL), complete stdout/stderr/exit artifacts,
mandatory driver/kill/wait/pgrep exit files, purely numeric exits,
wait==143, clean final git status, and SHA/inventory/QA-result
agreement. R13 (OD-P1-UX-01-R13 clause C) adds the
--require-red-green mode: the RAW R11-red / candidate-green pytest
logs are REQUIRED (flag-gated), their counts and exits are enforced
from the RAW files (12 failed / 2 passed exit 1; 14 passed exit 0),
and the RUN_RECORD red/green tokens are cross-checked against them —
a narrative-only red/green claim can never validate again. R14
(OD-P1-UX-01-R14) extends the flagged mode: vitest counts are
cross-checked from BOTH raw summary lines (`Test Files` / `Tests`)
against the RUN_RECORD "N tests / M files" token, and the immutable
per-run receipts/ directory is required with every receipt's
candidate and artifact summary hashes verified against disk.
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
from pathlib import Path

import pytest

_TOOLS = (Path(__file__).resolve().parents[2]
          / "tools" / "governance" / "check_evidence.py")
_spec = importlib.util.spec_from_file_location("check_evidence", _TOOLS)
check_evidence = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(check_evidence)

CAND = "a" * 40

COMMANDS_TXT = """\
RUN=/Users/user/www.github.com/neral-local/docs/evidence/runs/R
git diff --check >"$RUN/logs/git_diff_check.stdout" 2>"$RUN/logs/git_diff_check.stderr"; code=$?; printf '%s\\n' "$code" >"$RUN/logs/git_diff_check.exit"; test "$code" -eq 0
make check >"$RUN/logs/make_check.stdout" 2>"$RUN/logs/make_check.stderr"; code=$?; printf '%s\\n' "$code" >"$RUN/logs/make_check.exit"; test "$code" -eq 0
PYTHONPATH=. uv run --frozen pytest -q >"$RUN/logs/pytest.stdout" 2>"$RUN/logs/pytest.stderr"; code=$?; printf '%s\\n' "$code" >"$RUN/logs/pytest.exit"; test "$code" -eq 0
cd apps/web && npm test >"$RUN/logs/vitest.stdout" 2>"$RUN/logs/vitest.stderr"; code=$?; printf '%s\\n' "$code" >"$RUN/logs/vitest.exit"; test "$code" -eq 0; cd ..
cd apps/web && npm run typecheck >"$RUN/logs/typecheck.stdout" 2>"$RUN/logs/typecheck.stderr"; code=$?; printf '%s\\n' "$code" >"$RUN/logs/typecheck.exit"; test "$code" -eq 0; cd ..
cd apps/web && npm ci >"$RUN/logs/npm_ci.stdout" 2>"$RUN/logs/npm_ci.stderr"; code=$?; printf '%s\\n' "$code" >"$RUN/logs/npm_ci.exit"; test "$code" -eq 0; cd ..
cd apps/web && npm run build >"$RUN/logs/build.stdout" 2>"$RUN/logs/build.stderr"; code=$?; printf '%s\\n' "$code" >"$RUN/logs/build.exit"; test "$code" -eq 0; cd ..
git worktree add /tmp/neral-r13-red 35e257eb1fe853326c117b8ff435fdf300059bf4 --detach >"$RUN/logs/worktree_add.stdout" 2>"$RUN/logs/worktree_add.stderr"; code=$?; printf '%s\\n' "$code" >"$RUN/logs/worktree_add.exit"; test "$code" -eq 0
(cd /tmp/neral-r13-red && PYTHONPATH=. uv run --frozen pytest -q tests/runtime/test_p1_ux_parity_r12.py) >"$RUN/logs/pytest_r11_red.stdout" 2>"$RUN/logs/pytest_r11_red.stderr"; code=$?; printf '%s\\n' "$code" >"$RUN/logs/pytest_r11_red.exit"; test "$code" -eq 1
PYTHONPATH=. uv run --frozen pytest -q tests/runtime/test_p1_ux_parity_r12.py >"$RUN/logs/pytest_green.stdout" 2>"$RUN/logs/pytest_green.stderr"; code=$?; printf '%s\\n' "$code" >"$RUN/logs/pytest_green.exit"; test "$code" -eq 0
cd /Users/user/www.github.com/neral-local && PYTHONPATH=docs/evidence/runs/R uv run --frozen python docs/evidence/runs/R/qa_server.py >"$RUN/logs/qa_server.stdout" 2>"$RUN/logs/qa_server.stderr" & SERVER_PID=$!; echo "$SERVER_PID" >"$RUN/logs/qa_server.pid"
sleep 6; curl -s -o "$RUN/logs/qa_server.health" -w "%{http_code}\\n" http://127.0.0.1:51555/healthz -H "Host: uxqa1.localhost:51555"
cd /tmp/neral-ux-qa && node "$RUN/qa_driver_r11.mjs" >"$RUN/logs/driver.stdout" 2>"$RUN/logs/driver.stderr"; code=$?; printf '%s\\n' "$code" >"$RUN/logs/driver.exit"; test "$code" -eq 0
kill "$SERVER_PID"; printf '%s\\n' "$?" >"$RUN/logs/qa_server.kill.exit"
wait "$SERVER_PID"; printf '%s\\n' "$?" >"$RUN/logs/qa_server.wait.exit"
pgrep -f qa_server.py >"$RUN/logs/qa_server.pgrep.stdout"; printf '%s\\n' "$?" >"$RUN/logs/qa_server.pgrep.exit"
git status --short >"$RUN/logs/git_status_final.stdout" 2>"$RUN/logs/git_status_final.stderr"; code=$?; printf '%s\\n' "$code" >"$RUN/logs/git_status_final.exit"; test "$code" -eq 0
"""


@pytest.fixture()
def run_dir(tmp_path):
    """A fully VALID evidence run directory (the R11 format)."""
    run = tmp_path / "run"
    (run / "logs").mkdir(parents=True)
    (run / "screenshots").mkdir()
    (run / "commands.txt").write_text(COMMANDS_TXT)
    for name in check_evidence.REQUIRED_ARTIFACTS:
        body = "" if name == "git_status_final" else "out\n"
        err = "" if name == "git_status_final" else "err\n"
        (run / "logs" / f"{name}.stdout").write_text(body)
        (run / "logs" / f"{name}.stderr").write_text(err)
        (run / "logs" / f"{name}.exit").write_text("0\n")
    (run / "logs" / "qa_server.pid").write_text("42424\n")
    (run / "logs" / "qa_server.health").write_text("200\n")
    (run / "logs" / "qa_server.health.code").write_text("200\n")
    (run / "logs" / "qa_server.kill.exit").write_text("0\n")
    # real child-process wait of a SIGTERMed server: 143
    (run / "logs" / "qa_server.wait.exit").write_text("143\n")
    # pgrep exit 1 = no server process remained (expected)
    (run / "logs" / "qa_server.pgrep.exit").write_text("1\n")
    # R13: the RAW red/green pytest logs (exact counts, exact exits)
    (run / "logs" / "pytest_r11_red.stdout").write_text(
        "12 failed, 2 passed, 1 warning in 0.60s\n")
    (run / "logs" / "pytest_r11_red.stderr").write_text("")
    (run / "logs" / "pytest_r11_red.exit").write_text("1\n")
    (run / "logs" / "pytest_green.stdout").write_text(
        "14 passed, 1 warning in 0.32s\n")
    (run / "logs" / "pytest_green.stderr").write_text("")
    (run / "logs" / "pytest_green.exit").write_text("0\n")
    # R14: the RAW vitest summary carries BOTH lines
    (run / "logs" / "vitest.stdout").write_text(
        " Test Files  10 passed (10)\n"
        "      Tests  101 passed (101)\n")
    # R14: receipts/ (immutable per-run receipts; empty is valid)
    (run / "receipts").mkdir()
    (run / "screenshots" / "qa-home-1280.png").write_bytes(b"PNG")
    (run / "screenshots_inventory.txt").write_text("qa-home-1280.png\n")
    (run / "qa_result.json").write_text(json.dumps({
        "steps": [{"name": "step", "pass": True}],
        "errors": [],
        "screenshots": 1,
    }))
    driver = run / "qa_driver_r11.mjs"
    driver.write_text("// driver\n")
    server = run / "qa_server.py"
    server.write_text("# server\n")
    lines = []
    for f in (driver, server):
        digest = hashlib.sha256(f.read_bytes()).hexdigest()
        lines.append(f"{digest}  {f}")
    (run / "sha256.txt").write_text("\n".join(lines) + "\n")
    (run / "final_candidate_sha.txt").write_text(CAND + "\n")
    # R12: the RUN_RECORD narrative must carry the exact values the raw
    # files record — candidate SHA, PID, health, kill, wait, pgrep
    # R13: the red/green tokens must carry the raw red/green values too
    (run / "RUN_RECORD.md").write_text(
        f"# run record\n\n- candidate: `{CAND}`\n"
        "- R11-red pytest: 12 failed / 2 passed (exit 1) — detached "
        "worktree of the R11 candidate\n"
        "- candidate-green pytest: 14/14 passed (exit 0)\n"
        "- vitest: 101 tests / 10 files\n"
        "| server lifecycle | — | PID 42424; health 200; kill 0; "
        "**wait 143** (real child wait, SIGTERM); pgrep 1 |\n")
    return run


def test_valid_run_passes(run_dir):
    assert check_evidence.check_run(run_dir, CAND) == []


def test_pid_narrative_mismatch_fails(run_dir):
    # OD-P1-UX-01-R12 clause C: the R11 RUN_RECORD said PID 74189 while
    # the raw pid file recorded 74167 — the validator must fail on it
    (run_dir / "RUN_RECORD.md").write_text(
        f"# run record\n\n- candidate: `{CAND}`\n"
        "| server lifecycle | — | PID 99999; health 200; kill 0; "
        "**wait 143** (real child wait, SIGTERM); pgrep 1 |\n")
    fails = check_evidence.check_run(run_dir, CAND)
    assert any("PID mismatch" in f and "99999" in f and "42424" in f
               for f in fails)


def test_wait_narrative_mismatch_fails(run_dir):
    (run_dir / "RUN_RECORD.md").write_text(
        f"# run record\n\n- candidate: `{CAND}`\n"
        "| server lifecycle | — | PID 42424; health 200; kill 0; "
        "**wait 0** (real child wait, SIGTERM); pgrep 1 |\n")
    fails = check_evidence.check_run(run_dir, CAND)
    assert any("wait mismatch" in f for f in fails)


def test_candidate_narrative_mismatch_fails(run_dir):
    (run_dir / "RUN_RECORD.md").write_text(
        "# run record\n\n- candidate: `" + "b" * 40 + "`\n"
        "| server lifecycle | — | PID 42424; health 200; kill 0; "
        "**wait 143** (real child wait, SIGTERM); pgrep 1 |\n")
    fails = check_evidence.check_run(run_dir, CAND)
    assert any("candidate mismatch" in f for f in fails)


def test_missing_narrative_token_fails(run_dir):
    (run_dir / "RUN_RECORD.md").write_text(
        f"# run record\n\n- candidate: `{CAND}`\n"
        "| server lifecycle | — | PID 42424; health 200; kill 0; "
        "**wait 143** |\n")  # no pgrep value
    fails = check_evidence.check_run(run_dir, CAND)
    assert any("missing pgrep value" in f for f in fails)


def test_missing_run_record_fails(run_dir):
    (run_dir / "RUN_RECORD.md").unlink()
    fails = check_evidence.check_run(run_dir, CAND)
    assert any("RUN_RECORD.md missing" in f for f in fails)


def test_summary_only_commands_txt_fails(run_dir):
    # a result summary can never stand in for the actual command
    (run_dir / "commands.txt").write_text(
        "[pytest] exit=0\n[make check] exit=0\n[npm test] exit=0\n"
        "[git diff --check] clean\n[vitest] exit=0\n[typecheck] exit=0\n"
        "[npm ci] exit=0\n[build] exit=0\n[server] pid=1\n[health] 200\n"
        "[driver] exit=0\n[kill] 0\n[wait] 143\n[pgrep] 1\n"
        "[git status] clean\n")
    fails = check_evidence.check_run(run_dir, CAND)
    assert any("summary" in f or "missing actual command" in f
               for f in fails)


def test_missing_actual_command_line_fails(run_dir):
    text = (run_dir / "commands.txt").read_text()
    (run_dir / "commands.txt").write_text(
        text.replace("npm run typecheck", "tsc --noEmit"))
    fails = check_evidence.check_run(run_dir, CAND)
    assert any("npm run typecheck" in f for f in fails)


def test_missing_stderr_file_fails(run_dir):
    (run_dir / "logs" / "pytest.stderr").unlink()
    fails = check_evidence.check_run(run_dir, CAND)
    assert any("pytest.stderr missing" in f for f in fails)


def test_missing_mandatory_exit_files_fail(run_dir):
    for name in ("driver.exit", "qa_server.kill.exit",
                 "qa_server.wait.exit", "qa_server.pgrep.exit"):
        (run_dir / "logs" / name).unlink()
        fails = check_evidence.check_run(run_dir, CAND)
        assert any(name in f for f in fails), name


def test_non_numeric_exit_file_fails(run_dir):
    (run_dir / "logs" / "pytest.exit").write_text("exit=0\n")
    fails = check_evidence.check_run(run_dir, CAND)
    assert any("not purely numeric" in f for f in fails)


def test_wait_not_143_fails(run_dir):
    (run_dir / "logs" / "qa_server.wait.exit").write_text("0\n")
    fails = check_evidence.check_run(run_dir, CAND)
    assert any("143" in f for f in fails)


def test_dirty_final_git_status_fails(run_dir):
    (run_dir / "logs" / "git_status_final.stdout").write_text("M x\n")
    fails = check_evidence.check_run(run_dir, CAND)
    assert any("git_status_final.stdout must be empty" in f for f in fails)


def test_git_status_nonzero_exit_fails(run_dir):
    (run_dir / "logs" / "git_status_final.exit").write_text("1\n")
    fails = check_evidence.check_run(run_dir, CAND)
    assert any("git_status_final.exit must be 0" in f for f in fails)


def test_candidate_sha_mismatch_fails(run_dir):
    (run_dir / "final_candidate_sha.txt").write_text("b" * 40 + "\n")
    fails = check_evidence.check_run(run_dir, CAND)
    assert any("final_candidate_sha.txt" in f for f in fails)


def test_sha256_mismatch_fails(run_dir):
    text = (run_dir / "sha256.txt").read_text()
    (run_dir / "sha256.txt").write_text(
        text.replace("  ", "  ", 1).replace(
            text.splitlines()[0][:64], "c" * 64, 1))
    fails = check_evidence.check_run(run_dir, CAND)
    assert any("digest mismatch" in f for f in fails)


def test_screenshot_inventory_mismatch_fails(run_dir):
    (run_dir / "screenshots" / "qa-extra-1280.png").write_bytes(b"PNG")
    fails = check_evidence.check_run(run_dir, CAND)
    assert any("inventory disagrees" in f for f in fails)


def test_failing_qa_step_fails(run_dir):
    data = json.loads((run_dir / "qa_result.json").read_text())
    data["steps"].append({"name": "bad", "pass": False})
    (run_dir / "qa_result.json").write_text(json.dumps(data))
    fails = check_evidence.check_run(run_dir, CAND)
    assert any("failing/invalid steps" in f for f in fails)


def test_qa_console_error_fails(run_dir):
    data = json.loads((run_dir / "qa_result.json").read_text())
    data["errors"].append("console: boom")
    (run_dir / "qa_result.json").write_text(json.dumps(data))
    fails = check_evidence.check_run(run_dir, CAND)
    assert any("console/page errors" in f for f in fails)


def test_qa_screenshot_count_mismatch_fails(run_dir):
    data = json.loads((run_dir / "qa_result.json").read_text())
    data["screenshots"] = 5
    (run_dir / "qa_result.json").write_text(json.dumps(data))
    fails = check_evidence.check_run(run_dir, CAND)
    assert any("screenshots" in f for f in fails)


def test_driver_nonzero_exit_fails(run_dir):
    (run_dir / "logs" / "driver.exit").write_text("1\n")
    fails = check_evidence.check_run(run_dir, CAND)
    assert any("driver.exit must be 0" in f for f in fails)


# ---- R13: the --require-red-green mode (OD-P1-UX-01-R13 clause C) ------

RED_RECORD = ("# run record\n\n- candidate: `{cand}`\n"
              "- R11-red pytest: 12 failed / 2 passed (exit 1) — "
              "detached worktree of the R11 candidate\n"
              "- candidate-green pytest: 14/14 passed (exit 0)\n"
              "- vitest: 101 tests / 10 files\n"
              "| server lifecycle | — | PID 42424; health 200; kill 0; "
              "**wait 143** (real child wait, SIGTERM); pgrep 1 |\n")


def test_red_green_mode_passes(run_dir):
    assert check_evidence.check_run(run_dir, CAND,
                                    require_red_green=True) == []


def test_flagged_requires_raw_artifacts_unflagged_does_not(run_dir):
    # flag-gating: without the flag the R11/R12 format still validates;
    # with it, the missing raw red artifacts are a hard failure
    for ext in ("stdout", "stderr", "exit"):
        (run_dir / "logs" / f"pytest_r11_red.{ext}").unlink()
        (run_dir / "logs" / f"pytest_green.{ext}").unlink()
    assert check_evidence.check_run(run_dir, CAND) == []
    fails = check_evidence.check_run(run_dir, CAND, require_red_green=True)
    assert any("pytest_r11_red.stdout missing" in f for f in fails)
    assert any("pytest_green.exit missing" in f for f in fails)


def test_red_wrong_count_fails(run_dir):
    (run_dir / "logs" / "pytest_r11_red.stdout").write_text(
        "11 failed, 3 passed, 1 warning in 0.60s\n")
    fails = check_evidence.check_run(run_dir, CAND, require_red_green=True)
    assert any("12 failed, 2 passed" in f for f in fails)


def test_red_exit_zero_fails(run_dir):
    (run_dir / "logs" / "pytest_r11_red.exit").write_text("0\n")
    fails = check_evidence.check_run(run_dir, CAND, require_red_green=True)
    assert any("pytest_r11_red.exit must be 1" in f for f in fails)


def test_green_wrong_count_fails(run_dir):
    (run_dir / "logs" / "pytest_green.stdout").write_text(
        "13 passed, 1 warning in 0.32s\n")
    fails = check_evidence.check_run(run_dir, CAND, require_red_green=True)
    assert any("14 passed" in f for f in fails)


def test_green_with_failures_fails(run_dir):
    (run_dir / "logs" / "pytest_green.stdout").write_text(
        "12 failed, 2 passed, 1 warning in 0.32s\n")
    (run_dir / "logs" / "pytest_green.exit").write_text("1\n")
    fails = check_evidence.check_run(run_dir, CAND, require_red_green=True)
    assert any("pytest_green.exit must be 0" in f for f in fails)
    assert any("clean '14 passed'" in f for f in fails)


def test_red_narrative_mismatch_fails(run_dir):
    (run_dir / "RUN_RECORD.md").write_text(
        RED_RECORD.replace("12 failed / 2 passed (exit 1)",
                           "13 failed / 1 passed (exit 1)")
        .replace("{cand}", CAND))
    fails = check_evidence.check_run(run_dir, CAND, require_red_green=True)
    assert any("R11-red narrative mismatch" in f for f in fails)


def test_green_narrative_mismatch_fails(run_dir):
    (run_dir / "RUN_RECORD.md").write_text(
        RED_RECORD.replace("candidate-green pytest: 14/14 passed (exit 0)",
                           "candidate-green pytest: 14/14 passed (exit 1)")
        .replace("{cand}", CAND))
    fails = check_evidence.check_run(run_dir, CAND, require_red_green=True)
    assert any("candidate-green narrative mismatch" in f for f in fails)


def test_missing_red_token_fails(run_dir):
    lines = RED_RECORD.replace("{cand}", CAND).splitlines(keepends=True)
    kept = [ln for ln in lines if not ln.startswith("- R11-red pytest:")]
    (run_dir / "RUN_RECORD.md").write_text("".join(kept))
    fails = check_evidence.check_run(run_dir, CAND, require_red_green=True)
    assert any("missing R11-red pytest token" in f for f in fails)


def test_missing_green_token_fails(run_dir):
    text = RED_RECORD.replace("{cand}", CAND)
    (run_dir / "RUN_RECORD.md").write_text(
        text.replace("candidate-green pytest: 14/14 passed (exit 0)\n", ""))
    fails = check_evidence.check_run(run_dir, CAND, require_red_green=True)
    assert any("missing candidate-green pytest token" in f for f in fails)


def test_flagged_requires_worktree_command(run_dir):
    text = (run_dir / "commands.txt").read_text()
    kept = [ln for ln in text.splitlines()
            if "git worktree add" not in ln]
    (run_dir / "commands.txt").write_text("\n".join(kept) + "\n")
    assert check_evidence.check_run(run_dir, CAND) == []
    fails = check_evidence.check_run(run_dir, CAND, require_red_green=True)
    assert any("git worktree add" in f for f in fails)


def test_flagged_requires_r11_sha_literal(run_dir):
    text = (run_dir / "commands.txt").read_text()
    (run_dir / "commands.txt").write_text(
        text.replace("35e257eb1fe853326c117b8ff435fdf300059bf4",
                     "b" * 40))
    fails = check_evidence.check_run(run_dir, CAND, require_red_green=True)
    assert any(check_evidence.R11_CANDIDATE in f for f in fails)


# ---- R14: vitest tests/files cross-check (OD-P1-UX-01-R14 clause B) ----

def test_flagged_vitest_token_mismatch_fails(run_dir):
    (run_dir / "RUN_RECORD.md").write_text(
        RED_RECORD.replace("{cand}", CAND)
        .replace("- vitest: 101 tests / 10 files",
                 "- vitest: 100 tests / 10 files"))
    fails = check_evidence.check_run(run_dir, CAND, require_red_green=True)
    assert any("vitest token mismatch" in f and "100 tests" in f for f in fails)


def test_flagged_vitest_token_missing_fails(run_dir):
    text = RED_RECORD.replace("{cand}", CAND)
    (run_dir / "RUN_RECORD.md").write_text(
        text.replace("- vitest: 101 tests / 10 files\n", ""))
    fails = check_evidence.check_run(run_dir, CAND, require_red_green=True)
    assert any("missing vitest 'N tests / M files' token" in f
               for f in fails)


def test_flagged_vitest_raw_files_line_missing_fails(run_dir):
    text = (run_dir / "logs" / "vitest.stdout").read_text()
    (run_dir / "logs" / "vitest.stdout").write_text(
        "\n".join(ln for ln in text.splitlines()
                  if not ln.startswith(" Test Files")) + "\n")
    fails = check_evidence.check_run(run_dir, CAND, require_red_green=True)
    assert any("'Test Files  N passed (N)'" in f for f in fails)


def test_flagged_vitest_raw_tests_line_missing_fails(run_dir):
    text = (run_dir / "logs" / "vitest.stdout").read_text()
    (run_dir / "logs" / "vitest.stdout").write_text(
        "\n".join(ln for ln in text.splitlines()
                  if "Tests" not in ln) + "\n")
    fails = check_evidence.check_run(run_dir, CAND, require_red_green=True)
    assert any("'Tests  N passed (N)'" in f for f in fails)


# ---- R14: immutable receipts (OD-P1-UX-01-R14 clause D) ----------------

def _write_receipt(run_dir, candidate=None, hashes=None):
    import hashlib as _h
    record = (run_dir / "RUN_RECORD.md").read_bytes()
    real = {name: _h.sha256((run_dir / name).read_bytes()).hexdigest()
            for name in ("RUN_RECORD.md", "commands.txt")}
    receipt = {
        "candidate": candidate or CAND,
        "started_utc": "20261127T000000Z",
        "ended_utc": "20261127T000500Z",
        "server_pid": 4242,
        "runner_pid": 4243,
        "total_exit_code": 0,
        "steps": {},
        "validators": {"check_evidence": 0},
        "artifact_sha256": hashes if hashes is not None else real,
    }
    (run_dir / "receipts" / "run-20261127T000000Z-4242.json").write_text(
        __import__("json").dumps(receipt, indent=2) + "\n")


def test_flagged_empty_receipts_dir_passes(run_dir):
    assert check_evidence.check_run(run_dir, CAND,
                                    require_red_green=True) == []


def test_flagged_missing_receipts_dir_fails(run_dir):
    (run_dir / "receipts").rmdir()
    fails = check_evidence.check_run(run_dir, CAND, require_red_green=True)
    assert any("receipts/ directory missing" in f for f in fails)


def test_flagged_receipt_candidate_mismatch_fails(run_dir):
    _write_receipt(run_dir, candidate="c" * 40)
    fails = check_evidence.check_run(run_dir, CAND, require_red_green=True)
    assert any("candidate" in f and "'cccc" in f for f in fails)


def test_flagged_receipt_hash_mismatch_fails(run_dir):
    real = (run_dir / "RUN_RECORD.md").read_bytes()
    _write_receipt(run_dir, hashes={
        "RUN_RECORD.md": "d" * 64,
        "commands.txt": __import__("hashlib").sha256(
            (run_dir / "commands.txt").read_bytes()).hexdigest(),
    })
    assert (run_dir / "RUN_RECORD.md").read_bytes() == real
    fails = check_evidence.check_run(run_dir, CAND, require_red_green=True)
    assert any("digest mismatch for RUN_RECORD.md" in f for f in fails)


def test_flagged_receipt_missing_artifact_fails(run_dir):
    _write_receipt(run_dir, hashes={"logs/pytest.stdout": "e" * 64})
    (run_dir / "logs" / "pytest.stdout").unlink()
    fails = check_evidence.check_run(run_dir, CAND, require_red_green=True)
    assert any("names a missing artifact" in f for f in fails)
