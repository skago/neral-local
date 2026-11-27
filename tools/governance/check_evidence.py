#!/usr/bin/env python3
"""LOCAL-P1-UX-PARITY-01-R11 evidence validator (governance tooling).

R8-R10 had three consecutive evidence-record errors (missing commits in
RUN_RECORDs, lifecycle exits recorded only as prose), so this validator
mechanically enforces the evidence format instead of trusting manual
claims. OD-P1-UX-01-R11 clause 6; tests fixing these rules live in
tests/runtime/test_evidence_validator.py.

Usage:
    python tools/governance/check_evidence.py RUN_DIR CANDIDATE_SHA

Exits 0 with PASS lines, or 1 with FAIL lines. Stdlib only.
"""
from __future__ import annotations

import hashlib
import json
import re
import sys
from pathlib import Path

# commands.txt must contain the ACTUAL command string on a REAL command
# line. A summary line like `[pytest] exit=0` is NOT a command and never
# satisfies a requirement (OD-P1-UX-01-R11 clause 6).
REQUIRED_COMMANDS = (
    "git diff --check",
    "make check",
    "pytest -q",
    "npm test",
    "npm run typecheck",
    "npm ci",
    "npm run build",
    "qa_server.py",       # server start
    "healthz",            # health probe
    "qa_driver",          # driver run
    "kill ",              # server kill (trailing space: the pid arg)
    "wait ",              # REAL child-process wait (not `wait` alone)
    "pgrep",
    "git status",
)

# every one of these artifacts needs .stdout/.stderr/.exit in logs/
REQUIRED_ARTIFACTS = (
    "git_diff_check",
    "make_check",
    "pytest",
    "vitest",
    "typecheck",
    "npm_ci",
    "build",
    "driver",
    "qa_server",
    "git_status_final",
)

# mandatory exit files named explicitly by the Owner (R10 recorded
# kill/wait/pgrep only as prose in commands.txt — no longer acceptable)
REQUIRED_EXIT_FILES = (
    "driver.exit",
    "qa_server.kill.exit",
    "qa_server.wait.exit",
    "qa_server.pgrep.exit",
)

SUMMARY_LINE_RE = re.compile(r"^\s*\[[^\]]*\]\s*(exit|status)?\s*=?")
EXIT_FILE_RE = re.compile(r"^\d+$")
SHA256_RE = re.compile(r"^([0-9a-f]{64})\s+\*?(.+)$")


def _is_summary_line(line: str) -> bool:
    """A bracketed result summary (`[pytest] exit=0`) — never a command."""
    return bool(SUMMARY_LINE_RE.match(line))


def check_run(run_dir: Path, candidate_sha: str) -> list[str]:
    fails: list[str] = []

    def need(cond: bool, msg: str) -> None:
        if not cond:
            fails.append(msg)

    run = Path(run_dir)
    need(run.is_dir(), f"run dir missing: {run}")
    if fails:
        return fails

    # --- commands.txt: real command strings, never summaries ----------
    commands = run / "commands.txt"
    need(commands.is_file(), "commands.txt missing")
    if commands.is_file():
        lines = commands.read_text(encoding="utf-8", errors="replace").splitlines()
        summary_only = [ln for ln in lines if _is_summary_line(ln)]
        real = [ln for ln in lines if not _is_summary_line(ln)]
        for req in REQUIRED_COMMANDS:
            # the literal must appear on a REAL command line; summary
            # lines never count — summary-only files FAIL here
            if not any(req in ln for ln in real):
                if any(req in ln for ln in summary_only):
                    fails.append(
                        f"commands.txt: '{req}' appears ONLY as a result "
                        f"summary; the actual command line is missing")
                else:
                    fails.append(f"commands.txt: missing actual command '{req}'")

    # --- logs/: every artifact's stdout/stderr/exit --------------------
    logs = run / "logs"
    need(logs.is_dir(), "logs/ missing")
    if logs.is_dir():
        for name in REQUIRED_ARTIFACTS:
            for ext in ("stdout", "stderr", "exit"):
                p = logs / f"{name}.{ext}"
                need(p.is_file(), f"logs/{name}.{ext} missing")
        for name in REQUIRED_EXIT_FILES:
            p = logs / name
            need(p.is_file(), f"logs/{name} missing")
        # every exit file must be purely numeric
        for p in sorted(logs.glob("*.exit")):
            text = p.read_text(encoding="utf-8", errors="replace").strip()
            need(bool(EXIT_FILE_RE.match(text)),
                 f"logs/{p.name} is not purely numeric: {text!r}")
        # wait must be a REAL child-process wait: SIGTERM → 143
        wait_p = logs / "qa_server.wait.exit"
        if wait_p.is_file():
            text = wait_p.read_text().strip()
            need(text == "143",
                 f"qa_server.wait.exit must be 143 (real wait of a "
                 f"SIGTERMed child), got {text!r}")
        # the final git status: exit 0, empty stdout AND stderr
        gs_exit = logs / "git_status_final.exit"
        if gs_exit.is_file():
            need(gs_exit.read_text().strip() == "0",
                 "git_status_final.exit must be 0")
            for ext in ("stdout", "stderr"):
                p = logs / f"git_status_final.{ext}"
                if p.is_file() and p.read_text().strip():
                    fails.append(f"logs/git_status_final.{ext} must be empty")

    # --- final candidate SHA agreement ---------------------------------
    sha_file = run / "final_candidate_sha.txt"
    need(sha_file.is_file(), "final_candidate_sha.txt missing")
    if sha_file.is_file():
        recorded = sha_file.read_text().strip()
        need(recorded == candidate_sha,
             f"final_candidate_sha.txt {recorded!r} != candidate {candidate_sha!r}")
        need(bool(re.fullmatch(r"[0-9a-f]{40}", candidate_sha)),
             "candidate SHA is not a 40-hex commit id")

    # --- RUN_RECORD narrative must agree with the raw artifacts --------
    # (R12, OD-P1-UX-01-R12 clause C: the R11 RUN_RECORD claimed PID
    # 74189 while logs/qa_server.pid recorded 74167 — the narrative was
    # never cross-checked. Now it is, item by item.)
    record = run / "RUN_RECORD.md"
    need(record.is_file(), "RUN_RECORD.md missing")
    if record.is_file():
        text = record.read_text(encoding="utf-8", errors="replace")
        if not re.search(rf"(?<![0-9a-f]){re.escape(candidate_sha)}(?![0-9a-f])",
                         text):
            fails.append(
                "candidate mismatch: RUN_RECORD.md does not contain the "
                "candidate SHA")
        narrative_pairs = (
            ("PID", r"PID\s+(\d+)", run / "logs" / "qa_server.pid"),
            ("health", r"health\s+(\d+)",
             run / "logs" / "qa_server.health.code"),
            ("kill", r"kill\s+(\d+)", run / "logs" / "qa_server.kill.exit"),
            ("wait", r"wait\s+(\d+)", run / "logs" / "qa_server.wait.exit"),
            ("pgrep", r"pgrep\s+(\d+)",
             run / "logs" / "qa_server.pgrep.exit"),
        )
        for label, pattern, raw_path in narrative_pairs:
            m = re.search(pattern, text)
            if m is None:
                fails.append(f"RUN_RECORD.md missing {label} value")
                continue
            if not raw_path.is_file():
                fails.append(f"narrative {label}: raw file "
                             f"{raw_path.name} missing")
                continue
            actual = raw_path.read_text(encoding="utf-8",
                                        errors="replace").strip()
            if m.group(1) != actual:
                fails.append(f"{label} mismatch: RUN_RECORD says "
                             f"{m.group(1)}, {raw_path.name} records "
                             f"{actual}")

    # --- sha256.txt entries must match the files they name -------------
    sha_txt = run / "sha256.txt"
    need(sha_txt.is_file(), "sha256.txt missing")
    if sha_txt.is_file():
        entries = 0
        for line in sha_txt.read_text().splitlines():
            m = SHA256_RE.match(line.strip())
            if not m:
                continue  # comment/blank lines are allowed
            entries += 1
            digest, path = m.group(1), m.group(2)
            target = Path(path)
            if not target.is_absolute():
                target = run / path
            if not target.is_file():
                fails.append(f"sha256.txt names a missing file: {path}")
                continue
            actual = hashlib.sha256(target.read_bytes()).hexdigest()
            need(actual == digest,
                 f"sha256.txt digest mismatch for {path}: "
                 f"recorded {digest}, actual {actual}")
        need(entries >= 2, "sha256.txt must cover at least driver and server")

    # --- screenshots inventory agrees with disk and qa_result ----------
    shots = run / "screenshots"
    inventory = run / "screenshots_inventory.txt"
    need(shots.is_dir(), "screenshots/ missing")
    need(inventory.is_file(), "screenshots_inventory.txt missing")
    on_disk: set[str] = set()
    listed: set[str] = set()
    if shots.is_dir():
        on_disk = {p.name for p in shots.glob("*.png")}
    if inventory.is_file():
        listed = {ln.strip() for ln in inventory.read_text().splitlines()
                  if ln.strip().endswith(".png")}
    need(on_disk == listed,
         f"screenshot inventory disagrees with disk: missing-from-inventory="
         f"{sorted(on_disk - listed)}, missing-on-disk={sorted(listed - on_disk)}")

    qa_result = run / "qa_result.json"
    need(qa_result.is_file(), "qa_result.json missing")
    if qa_result.is_file():
        try:
            data = json.loads(qa_result.read_text())
        except ValueError as exc:
            fails.append(f"qa_result.json not JSON: {exc}")
            data = None
        if isinstance(data, dict):
            steps = data.get("steps")
            if isinstance(steps, list):
                bad_steps = [s.get("name") for s in steps
                             if not isinstance(s, dict) or s.get("pass") is not True]
                need(bad_steps == [],
                     f"qa_result.json has failing/invalid steps: {bad_steps}")
            else:
                passed = data.get("passed")
                failed = data.get("failed")
                need(isinstance(passed, int) and isinstance(failed, int),
                     "qa_result.json needs a steps array or int passed/failed")
                need(failed == 0,
                     f"qa_result.json reports failures: {failed}")
            need(data.get("errors") == [],
                 "qa_result.json reports console/page errors")
            shots_n = data.get("screenshots")
            # screenshots may be an int count or a name→file map
            if isinstance(shots_n, dict):
                shots_n = len(shots_n)
            need(isinstance(shots_n, int) and shots_n == len(on_disk),
                 f"qa_result.json screenshots {shots_n!r} != on-disk {len(on_disk)}")
            driver_exit = logs / "driver.exit"
            if driver_exit.is_file():
                need(driver_exit.read_text().strip() == "0",
                     "driver.exit must be 0 when qa_result.json exists")

    return fails


def main(argv: list[str]) -> int:
    if len(argv) != 3:
        print("usage: check_evidence.py RUN_DIR CANDIDATE_SHA", file=sys.stderr)
        return 2
    fails = check_run(Path(argv[1]), argv[2].strip())
    if fails:
        for f in fails:
            print(f"FAIL: {f}")
        print(f"evidence validation: {len(fails)} problem(s)")
        return 1
    print("PASS: evidence structure, command truth, exits, "
          "SHAs, inventory, and QA result all agree")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
