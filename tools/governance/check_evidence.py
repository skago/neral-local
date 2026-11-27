#!/usr/bin/env python3
"""LOCAL-P1-UX-PARITY-01-R11 evidence validator (governance tooling).

R8-R10 had three consecutive evidence-record errors (missing commits in
RUN_RECORDs, lifecycle exits recorded only as prose), so this validator
mechanically enforces the evidence format instead of trusting manual
claims. OD-P1-UX-01-R11 clause 6; tests fixing these rules live in
tests/runtime/test_evidence_validator.py.

R13 (OD-P1-UX-01-R13 clause C) adds --require-red-green: the mode that
REQUIRES the raw R11-red / candidate-green pytest logs (the R12
RUN_RECORD's fail-on-R11 proof was narrative-only — no raw artifacts
existed), enforces their exact counts and exits from the RAW files
(12 failed / 2 passed exit 1 on 35e257e; 14 passed exit 0 on the
candidate), and cross-checks the RUN_RECORD red/green tokens against
those raw logs. Flag-gated: without it the R11/R12 directories keep
validating unchanged.

R14 (OD-P1-UX-01-R14) extends the flagged mode: vitest counts are
cross-checked from BOTH raw summary lines against the RUN_RECORD
"N tests / M files" token, and receipts/ is required with LAYERED
validation (amended by the one-time 5th R14 commit): every receipt
is internal-integrity-checked; only the receipt named by the atomic
`receipts/CURRENT` pointer gets disk-hash verification, and only in
the --authoritative-convergence mode, which also requires >=2
successful receipts for the current candidate (distinct server_pid
and started_utc) and verifies every attestation's receipt-hash
binding.

Usage:
    python tools/governance/check_evidence.py RUN_DIR CANDIDATE_SHA \
        [--require-red-green]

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

# --- R13 --require-red-green mode (OD-P1-UX-01-R13 clauses A/C) -------

# the R11 candidate the red run must be bound to
R11_CANDIDATE = "35e257eb1fe853326c117b8ff435fdf300059bf4"

# the red run MUST be traceable: a detached worktree OF the R11
# candidate running the candidate's committed copy of the R12 test file
RED_GREEN_COMMANDS = (
    "git worktree add",
    R11_CANDIDATE,
    "tests/runtime/test_p1_ux_parity_r12.py",
)

# raw red/green artifacts (stdout/stderr/exit each)
RED_GREEN_ARTIFACTS = (
    "pytest_r11_red",
    "pytest_green",
)

# exact results the raw logs must carry (Owner-fixed: any other result
# is not the R11 defect being repaired and must abort the flow)
RED_FAILED, RED_PASSED, RED_EXIT = 12, 2, 1
GREEN_PASSED, GREEN_EXIT = 14, 0

RED_SUMMARY_RE = re.compile(r"(\d+) failed, (\d+) passed")
GREEN_SUMMARY_RE = re.compile(r"(\d+) passed")
RED_TOKEN_RE = re.compile(
    r"R11-red pytest:\s*(\d+) failed / (\d+) passed \(exit (\d+)\)")
GREEN_TOKEN_RE = re.compile(
    r"candidate-green pytest:\s*(\d+)/(\d+) passed \(exit (\d+)\)")

# R14 (OD-P1-UX-01-R14 clause B): vitest counts are AMBIGUOUS as prose —
# the raw stdout carries TWO summary lines and the RUN_RECORD must
# carry both values ("N tests / M files"); the validator parses both
# from the raw vitest.stdout and cross-checks the token.
VITEST_FILES_RE = re.compile(r"Test Files\s+(\d+) passed \((\d+)\)")
VITEST_TESTS_RE = re.compile(r"Tests\s+(\d+) passed \((\d+)\)")
VITEST_TOKEN_RE = re.compile(r"(\d+) tests / (\d+) files")

# R14 (OD-P1-UX-01-R14 clause D, amended by the one-time 5th commit):
# immutable per-run receipts, SCOPED BY CANDIDATE. Layered validation:
# every receipt gets internal-integrity checks; ONLY the receipt
# named by the ATOMIC `receipts/CURRENT` pointer gets item-by-item
# disk-hash verification. --authoritative-convergence (implies
# --require-red-green) additionally requires >=2 successful receipts
# for the CURRENT candidate with distinct server_pid/started_utc and
# verifies every attestation's receipt-hash binding. Receipts of
# earlier candidates are superseded/pre-repair history and never
# counted toward a newer candidate's convergence.
RECEIPTS_DIR = "receipts"
RECEIPT_NAME_RE = re.compile(r"^run-([0-9]{8}T[0-9]{6}Z)-(\d+)\.json$")
SHA256_FORMAT_RE = re.compile(r"^[0-9a-f]{64}$")
RECEIPT_EXIT_KEY_NEW = "exit_code_at_receipt_write"
RECEIPT_EXIT_KEY_OLD = "total_exit_code"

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


def check_run(run_dir: Path, candidate_sha: str,
              require_red_green: bool = False,
              authoritative: bool = False) -> list[str]:
    fails: list[str] = []

    def need(cond: bool, msg: str) -> None:
        if not cond:
            fails.append(msg)

    run = Path(run_dir)
    need(run.is_dir(), f"run dir missing: {run}")
    if fails:
        return fails

    # authoritative convergence mode implies the flagged requirements
    if authoritative:
        require_red_green = True

    required_commands = REQUIRED_COMMANDS \
        + (RED_GREEN_COMMANDS if require_red_green else ())
    required_artifacts = REQUIRED_ARTIFACTS \
        + (RED_GREEN_ARTIFACTS if require_red_green else ())

    # --- commands.txt: real command strings, never summaries ----------
    commands = run / "commands.txt"
    need(commands.is_file(), "commands.txt missing")
    if commands.is_file():
        lines = commands.read_text(encoding="utf-8", errors="replace").splitlines()
        summary_only = [ln for ln in lines if _is_summary_line(ln)]
        real = [ln for ln in lines if not _is_summary_line(ln)]
        for req in required_commands:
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
        for name in required_artifacts:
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

        # --- R13 --require-red-green: the RAW red/green logs must carry
        # --- the exact Owner-fixed counts and exits (clause A/C); the
        # --- parsed values feed the RUN_RECORD token cross-check below
        red_counts = green_count = None
        red_exit_v = green_exit_v = None
        if require_red_green:
            red_exit_p = logs / "pytest_r11_red.exit"
            if red_exit_p.is_file():
                red_exit_v = red_exit_p.read_text(
                    encoding="utf-8", errors="replace").strip()
                need(red_exit_v == str(RED_EXIT),
                     f"pytest_r11_red.exit must be {RED_EXIT} (red on the "
                     f"R11 candidate), got {red_exit_v!r}")
            red_out_p = logs / "pytest_r11_red.stdout"
            if red_out_p.is_file():
                text = red_out_p.read_text(
                    encoding="utf-8", errors="replace")
                matches = RED_SUMMARY_RE.findall(text)
                if matches:
                    red_counts = tuple(int(v) for v in matches[-1])
                need(red_counts == (RED_FAILED, RED_PASSED),
                     f"pytest_r11_red.stdout must end with the EXACT "
                     f"summary '{RED_FAILED} failed, {RED_PASSED} passed', "
                     f"got {matches[-1] if matches else 'no summary'!r}")
            green_exit_p = logs / "pytest_green.exit"
            if green_exit_p.is_file():
                green_exit_v = green_exit_p.read_text(
                    encoding="utf-8", errors="replace").strip()
                need(green_exit_v == str(GREEN_EXIT),
                     f"pytest_green.exit must be {GREEN_EXIT} (green on "
                     f"the candidate), got {green_exit_v!r}")
            green_out_p = logs / "pytest_green.stdout"
            if green_out_p.is_file():
                text = green_out_p.read_text(
                    encoding="utf-8", errors="replace")
                matches = GREEN_SUMMARY_RE.findall(text)
                if matches:
                    green_count = int(matches[-1])
                lines = [ln for ln in text.splitlines() if ln.strip()]
                last_line = lines[-1] if lines else ""
                need(green_count == GREEN_PASSED
                     and "failed" not in last_line
                     and "error" not in last_line,
                     f"pytest_green.stdout must end with a clean "
                     f"'{GREEN_PASSED} passed' summary, got {last_line!r}")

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

        # --- R13 --require-red-green: the RUN_RECORD red/green tokens
        # --- must agree with the RAW logs (a narrative-only red/green
        # --- claim can never validate again — OD-P1-UX-01-R13 clause C)
        if require_red_green:
            m = RED_TOKEN_RE.search(text)
            if m is None:
                fails.append("RUN_RECORD.md missing R11-red pytest token")
            else:
                got = tuple(int(v) for v in m.groups())
                raw = (red_counts or (RED_FAILED, RED_PASSED)) \
                    + (int(red_exit_v) if red_exit_v else RED_EXIT,)
                need(got == (RED_FAILED, RED_PASSED, RED_EXIT)
                     and got[2] == (int(red_exit_v) if red_exit_v
                                    else RED_EXIT),
                     f"R11-red narrative mismatch: RUN_RECORD says "
                     f"{got[0]} failed / {got[1]} passed (exit {got[2]}), "
                     f"raw logs record "
                     f"{(red_counts or ('?', '?'))[0]} failed / "
                     f"{(red_counts or ('?', '?'))[1]} passed "
                     f"(exit {red_exit_v if red_exit_v is not None else '?'})")
            m = GREEN_TOKEN_RE.search(text)
            if m is None:
                fails.append(
                    "RUN_RECORD.md missing candidate-green pytest token")
            else:
                got = tuple(int(v) for v in m.groups())
                need(got[0] == GREEN_PASSED and got[1] == GREEN_PASSED
                     and got[2] == (int(green_exit_v) if green_exit_v
                                    else GREEN_EXIT)
                     and green_count == GREEN_PASSED,
                     f"candidate-green narrative mismatch: RUN_RECORD says "
                     f"{got[0]}/{got[1]} passed (exit {got[2]}), raw logs "
                     f"record {green_count if green_count is not None else '?'} "
                     f"passed (exit "
                     f"{green_exit_v if green_exit_v is not None else '?'})")

        # --- R14 --require-red-green: vitest counts are ambiguous as
        # --- prose; BOTH raw lines are parsed and the RUN_RECORD
        # --- "N tests / M files" token is cross-checked (clause B)
        if require_red_green:
            vout = logs / "vitest.stdout"
            files_v = tests_v = None
            if vout.is_file():
                vtext = vout.read_text(encoding="utf-8", errors="replace")
                m = VITEST_FILES_RE.search(vtext)
                if m is not None:
                    files_v = int(m.group(1))
                    need(int(m.group(2)) == files_v,
                         "vitest stdout 'Test Files' line is not of the "
                         "form 'N passed (N)'")
                m = VITEST_TESTS_RE.search(vtext)
                if m is not None:
                    tests_v = int(m.group(1))
                    need(int(m.group(2)) == tests_v,
                         "vitest stdout 'Tests' line is not of the form "
                         "'N passed (N)'")
            need(files_v is not None,
                 "vitest.stdout missing a parseable 'Test Files  N "
                 "passed (N)' line")
            need(tests_v is not None,
                 "vitest.stdout missing a parseable 'Tests  N passed "
                 "(N)' line")
            m = VITEST_TOKEN_RE.search(text)
            if m is None:
                fails.append(
                    "RUN_RECORD.md missing vitest 'N tests / M files' "
                    "token")
            elif files_v is None or tests_v is None:
                fails.append(
                    "vitest token unverifiable: raw vitest summary "
                    "lines unparsable")
            else:
                got = (int(m.group(1)), int(m.group(2)))
                need(got == (tests_v, files_v),
                     f"vitest token mismatch: RUN_RECORD says "
                     f"{got[0]} tests / {got[1]} files, vitest.stdout "
                     f"records {tests_v} tests / {files_v} files")

        # --- R14 receipts (amended by the one-time 5th commit): --------
        # --- LAYERED. Internal integrity for EVERY receipt (schema,
        # --- candidate FORMAT, filename↔started/PID, time ordering,
        # --- exit-code field, steps/validators, hash FORMAT); disk-hash
        # --- verification ONLY for the CURRENT-pointed receipt, and
        # --- only in --authoritative-convergence mode (which also
        # --- requires >=2 distinct-PID/time same-candidate receipts
        # --- and verifies attestations). An empty receipts dir cannot
        # --- pass authoritative mode.
        if require_red_green:
            receipts = run / RECEIPTS_DIR
            need(receipts.is_dir(), f"{RECEIPTS_DIR}/ directory missing")
            entries: list[tuple[str, dict]] = []
            if receipts.is_dir():
                for receipt_path in sorted(receipts.glob("run-*.json")):
                    try:
                        receipt = json.loads(
                            receipt_path.read_text(encoding="utf-8",
                                                   errors="replace"))
                    except ValueError as exc:
                        fails.append(f"receipt {receipt_path.name} is not "
                                     f"valid JSON: {exc}")
                        continue
                    if not isinstance(receipt, dict):
                        fails.append(f"receipt {receipt_path.name} is not "
                                     f"a JSON object")
                        continue
                    rc = receipt.get("candidate")
                    need(isinstance(rc, str)
                         and bool(re.fullmatch(r"[0-9a-f]{40}", rc)),
                         f"receipt {receipt_path.name} candidate field is "
                         f"not a 40-hex commit id: {rc!r}")
                    m = RECEIPT_NAME_RE.match(receipt_path.name)
                    need(m is not None,
                         f"receipt {receipt_path.name} filename is not "
                         f"run-<UTC>-<pid>.json")
                    if m is not None:
                        need(m.group(1) == str(receipt.get("started_utc")),
                             f"receipt {receipt_path.name} filename "
                             f"started_utc != recorded started_utc")
                        need(m.group(2) == str(receipt.get("server_pid")),
                             f"receipt {receipt_path.name} filename pid "
                             f"!= recorded server_pid")
                    started = receipt.get("started_utc")
                    ended = receipt.get("ended_utc")
                    need(isinstance(started, str) and isinstance(ended, str)
                         and bool(started) and ended >= started
                         and len(started) == 16 and len(ended) == 16,
                         f"receipt {receipt_path.name} time fields "
                         f"missing or not ordered (ended >= started)")
                    exit_key = (RECEIPT_EXIT_KEY_NEW
                                if RECEIPT_EXIT_KEY_NEW in receipt
                                else RECEIPT_EXIT_KEY_OLD)
                    need(isinstance(receipt.get(exit_key), int),
                         f"receipt {receipt_path.name} missing numeric "
                         f"{exit_key}")
                    steps = receipt.get("steps")
                    need(isinstance(steps, dict) and len(steps) > 0,
                         f"receipt {receipt_path.name} has no steps map")
                    rvals = receipt.get("validators")
                    need(isinstance(rvals, dict) and len(rvals) > 0,
                         f"receipt {receipt_path.name} has no validators "
                         f"map")
                    hashes = receipt.get("artifact_sha256")
                    if not isinstance(hashes, dict) or not hashes:
                        fails.append(f"receipt {receipt_path.name} has no "
                                     f"artifact_sha256 summary")
                        continue
                    for name, digest in hashes.items():
                        need(isinstance(digest, str)
                             and bool(SHA256_FORMAT_RE.match(digest)),
                             f"receipt {receipt_path.name} artifact hash "
                             f"for {name} is not 64-hex")
                    entries.append((receipt_path.name, receipt))
                starts = [r.get("started_utc") for _, r in entries]
                need(len(starts) == len(set(starts)),
                     "receipts share a duplicate started_utc")
                need(starts == sorted(starts),
                     "receipts are not in started_utc order")

            # --- attestations: verify EVERY binding, whenever present
            if receipts.is_dir():
                for att_path in sorted(receipts.glob("attestation-*.json")):
                    try:
                        att = json.loads(
                            att_path.read_text(encoding="utf-8",
                                               errors="replace"))
                    except ValueError as exc:
                        fails.append(f"attestation {att_path.name} is not "
                                     f"valid JSON: {exc}")
                        continue
                    if not isinstance(att, dict):
                        fails.append(f"attestation {att_path.name} is not "
                                     f"a JSON object")
                        continue
                    for key in ("receipt", "receipt_sha256",
                                "final_exit_code"):
                        need(key in att,
                             f"attestation {att_path.name} missing {key}")
                    rname = att.get("receipt")
                    rfile = receipts / str(rname) if rname else None
                    if not rname or not isinstance(rfile, Path) \
                            or not rfile.is_file():
                        fails.append(f"attestation {att_path.name} names "
                                     f"a missing receipt: {rname!r}")
                        continue
                    actual = hashlib.sha256(
                        rfile.read_bytes()).hexdigest()
                    need(actual == att.get("receipt_sha256"),
                         f"attestation {att_path.name} receipt-hash "
                         f"binding mismatch for {rname}: attested "
                         f"{att.get('receipt_sha256')!r}, actual {actual}")
                    need(att.get("final_exit_code") == 0,
                         f"attestation {att_path.name} final_exit_code "
                         f"!= 0")

            # --- authoritative convergence mode ---------------------------
            if authoritative:
                same = [r for _, r in entries
                        if r.get("candidate") == candidate_sha
                        and r.get(RECEIPT_EXIT_KEY_NEW,
                                  r.get(RECEIPT_EXIT_KEY_OLD)) == 0]
                need(len(same) >= 2,
                     f"authoritative convergence needs >=2 successful "
                     f"receipts for candidate {candidate_sha[:7]}, found "
                     f"{len(same)} (an empty or single-receipt directory "
                     f"cannot pass authoritative mode)")
                if len(same) >= 2:
                    pids = {str(r.get("server_pid")) for r in same}
                    suts = {r.get("started_utc") for r in same}
                    need(len(pids) == len(same),
                         "convergence receipts share a server_pid")
                    need(len(suts) == len(same),
                         "convergence receipts share a started_utc")
                pointer = receipts / "CURRENT"
                need(pointer.is_file() and not pointer.is_symlink(),
                     "receipts/CURRENT pointer missing (must be a plain "
                     "file, no .json extension)")
                if pointer.is_file():
                    cname = pointer.read_text(
                        encoding="utf-8", errors="replace").strip()
                    need(bool(cname) and cname.endswith(".json"),
                         "CURRENT pointer does not name a receipt")
                    cur = receipts / cname if cname else None
                    need(cur is not None and cur.is_file(),
                         f"CURRENT points to a missing receipt: {cname!r}")
                    crec = None
                    for pname, r in entries:
                        if pname == cname:
                            crec = r
                            break
                    if cur is not None and cur.is_file() and crec is None \
                            and cname:
                        try:
                            crec = json.loads(cur.read_text(
                                encoding="utf-8", errors="replace"))
                        except ValueError:
                            crec = None
                    if cur is not None and cur.is_file():
                        need(isinstance(crec, dict),
                             f"CURRENT receipt {cname!r} is not a JSON "
                             f"object")
                        if isinstance(crec, dict):
                            need(crec.get("candidate") == candidate_sha,
                                 f"CURRENT receipt candidate "
                                 f"{crec.get('candidate')!r} != current "
                                 f"candidate {candidate_sha[:7]}")
                            cexit = (crec.get(RECEIPT_EXIT_KEY_NEW)
                                     if RECEIPT_EXIT_KEY_NEW in crec
                                     else crec.get(RECEIPT_EXIT_KEY_OLD))
                            need(cexit == 0,
                                 f"CURRENT receipt exit code is "
                                 f"{cexit!r}, must be 0")
                            chashes = crec.get("artifact_sha256")
                            if not isinstance(chashes, dict) or not chashes:
                                fails.append("CURRENT receipt has no "
                                             "artifact_sha256 summary")
                            else:
                                for name, digest in chashes.items():
                                    target = run / name
                                    if not target.is_file():
                                        fails.append(f"CURRENT receipt "
                                                     f"names a missing "
                                                     f"artifact: {name}")
                                        continue
                                    actual = hashlib.sha256(
                                        target.read_bytes()).hexdigest()
                                    need(actual == digest,
                                         f"CURRENT receipt digest mismatch "
                                         f"for {name}: recorded {digest}, "
                                         f"actual {actual}")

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
    require_red_green = "--require-red-green" in argv
    authoritative = "--authoritative-convergence" in argv
    args = [a for a in argv[1:]
            if a not in ("--require-red-green",
                         "--authoritative-convergence")]
    if len(args) != 2:
        print("usage: check_evidence.py RUN_DIR CANDIDATE_SHA "
              "[--require-red-green] [--authoritative-convergence]",
              file=sys.stderr)
        return 2
    fails = check_run(Path(args[0]), args[1].strip(),
                      require_red_green=require_red_green,
                      authoritative=authoritative)
    if fails:
        for f in fails:
            print(f"FAIL: {f}")
        print(f"evidence validation: {len(fails)} problem(s)")
        return 1
    print("PASS: evidence structure, command truth, exits, "
          "SHAs, inventory, and QA result all agree"
          + (" (red/green raw logs included)" if require_red_green
             and not authoritative else "")
          + (" (authoritative convergence: receipts layered-verified)"
             if authoritative else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
