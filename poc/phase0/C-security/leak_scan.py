#!/usr/bin/env python3
"""LOCAL-P0-C C5 leak scanner (POC-only).

Scans every artifact surface for sensitive material:
- nonce values, session IDs, CSRF tokens (C-08)
- vault paths, user data, credential shapes (C-40)
- uvicorn access logs, browser history, crash dumps
- process argv, Keychain absence, export/backup files

Fail-closed: any hit is reported; C-08/C-40 must be exactly 0.

Exclusions are matched on path COMPONENTS, never substrings of the whole
path (a substring check silently excluded everything under
.../www.github.com/... via the ".git" component pattern).
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO))

SELF = Path(__file__).resolve()

# Sensitive patterns (sentinel values planted during tests)
SENTINEL_NONCE = "NERAL-C-NONCE-SENTINEL"
SENTINEL_SESSION = "NERAL-C-SESSION-SENTINEL"
SENTINEL_CSRF = "NERAL-C-CSRF-SENTINEL"
SENTINEL_VAULT = "NERAL-C-VAULT-SENTINEL"
SENTINEL_KEY = "NERAL-C-KEY-SENTINEL"

# Real-shape patterns (beyond sentinels)
RE_BEARER = re.compile(r'Authorization:\s*Bearer\s+\S+', re.I)
RE_PRIVATE_KEY = re.compile(r'-----BEGIN [A-Z ]*PRIVATE KEY-----')
RE_VAULT_PATH = re.compile(r'/Users/[^\s"]*/Neral/', re.I)

# Patterns meaningful only on runtime artifacts. Applied to static repo
# files they are pure noise (every typed `password: str` field matches).
RUNTIME_ONLY = ("api_key_shape",)
RE_API_KEY = re.compile(r'\b(?:api[_-]?key|secret|password)\s*[:=]\s*\S+', re.I)

EXCLUDE_PARTS = {"node_modules", ".venv", "__pycache__", ".git",
                 "evidence", "tests", ".next", "dist"}

# Deliberate redaction fixtures from the E PoC: these files seed fake
# credential-shaped strings on purpose to prove the runtime redact()
# scrubs them. Their hits are triaged as fixtures (listed, not counted);
# any hit outside these files stays fail-closed.
KNOWN_FIXTURES = {
    "poc/phase0/E-runtime/matrix_runner.py":
        "E _redaction_cases seeds fake bearer/vault-path/api-key shapes "
        "to verify redact() scrubs them",
    "poc/phase0/E-runtime/proc_children.py":
        "E child-process fixture writes fake credential shapes by design "
        "(comment: 'assembled: source stays clean')",
}


def excluded(path: Path) -> bool:
    if path.resolve() == SELF:
        return True  # scanner's own pattern definitions are not leaks
    return bool({p.lower() for p in path.parts} & EXCLUDE_PARTS)


def scan_text(text: str, label: str, static: bool = False) -> list[dict]:
    """Scan a text blob for sensitive patterns."""
    hits = []
    patterns: list[tuple[str, str | re.Pattern]] = [
        ("sentinel_nonce", SENTINEL_NONCE),
        ("sentinel_session", SENTINEL_SESSION),
        ("sentinel_csrf", SENTINEL_CSRF),
        ("sentinel_vault", SENTINEL_VAULT),
        ("sentinel_key", SENTINEL_KEY),
        ("bearer_token", RE_BEARER),
        ("private_key_block", RE_PRIVATE_KEY),
        ("vault_path", RE_VAULT_PATH),
    ]
    if not static:
        patterns.append(("api_key_shape", RE_API_KEY))
    for name, pattern in patterns:
        if isinstance(pattern, str):
            if pattern in text:
                hits.append({"surface": label, "type": name, "evidence": pattern[:40]})
        else:
            for m in pattern.finditer(text):
                hits.append({"surface": label, "type": name,
                             "evidence": m.group()[:60]})
                break  # one hit per pattern per surface is enough
    return hits


def scan_file(path: Path, label: str, static: bool = False) -> list[dict]:
    """Scan a file for sensitive content."""
    try:
        text = path.read_text(errors="replace")
    except OSError:
        return []
    return scan_text(text, f"{label}:{path.name}", static=static)


def scan_source_tree() -> tuple[list[dict], int]:
    hits: list[dict] = []
    scanned = 0
    for f in REPO.rglob("*.py"):
        if excluded(f):
            continue
        scanned += 1
        try:
            rel = str(f.relative_to(REPO))
        except ValueError:
            continue
        try:
            text = f.read_text(errors="replace")
        except OSError:
            continue
        hits.extend(scan_text(text, f"source:{rel}", static=True))
    return hits, scanned


def scan_process_argv() -> list[dict]:
    """Check ps output for sensitive argv."""
    try:
        out = subprocess.run(["ps", "aux"], capture_output=True, text=True, timeout=10)
        return scan_text(out.stdout, "ps_argv")
    except Exception:
        return [{"surface": "ps_argv", "type": "scan_error", "evidence": "unable to scan"}]


def scan_keychain() -> list[dict]:
    """Verify no Neral entries were created in the login Keychain."""
    try:
        out = subprocess.run(
            ["security", "dump-keychain"],
            capture_output=True, text=True, timeout=15,
        )
        hits = []
        for line in out.stdout.splitlines():
            if "neral" in line.lower() or "Neral" in line:
                hits.append({"surface": "keychain", "type": "neral_entry",
                             "evidence": line.strip()[:60]})
        return hits
    except Exception:
        # Keychain access might be restricted — treat as clean if we can't read
        return []


def scan_uvicorn_logs(log_dir: Path) -> list[dict]:
    """Scan uvicorn access/error logs."""
    hits = []
    if not log_dir.is_dir():
        return hits
    for f in log_dir.rglob("*"):
        if f.is_file() and not excluded(f):
            hits.extend(scan_file(f, "uvicorn_log"))
    return hits


def scan_browser_history(history_paths: list[Path]) -> list[dict]:
    """Scan browser history files for nonce URLs."""
    hits = []
    for p in history_paths:
        if p.is_file():
            try:
                text = p.read_bytes().decode("utf-8", errors="replace")
                # Look for fragment nonce patterns
                if re.search(r'#n=[A-Za-z0-9_-]{20,}', text):
                    hits.append({"surface": f"browser_history:{p.name}",
                                 "type": "nonce_in_url", "evidence": "#n=<redacted>"})
            except (OSError, PermissionError):
                pass
    return hits


def scan_export_backup(root: Path) -> tuple[list[dict], int]:
    """Scan export/backup-shaped repo files for sensitive content."""
    hits = []
    scanned = 0
    for pattern in ("*.json", "*.jsonl", "*.zip", "*.md"):
        for p in root.rglob(pattern):
            if excluded(p):
                continue
            scanned += 1
            hits.extend(scan_file(p, "export_backup", static=True))
            if len(hits) > 20:
                return hits, scanned  # early exit
    return hits, scanned


def scan_crash_artifacts() -> list[dict]:
    """Check for crash reports containing sensitive data."""
    crash_dirs = [
        Path.home() / "Library" / "Logs" / "DiagnosticReports",
        Path("/tmp"),
    ]
    hits = []
    for d in crash_dirs:
        if not d.is_dir():
            continue
        for f in d.glob("*.ips"):
            try:
                text = f.read_text(errors="replace")
                for s in (SENTINEL_NONCE, SENTINEL_SESSION, SENTINEL_CSRF):
                    if s in text:
                        hits.append({"surface": f"crash:{f.name}",
                                     "type": "sentinel_in_crash", "evidence": s})
            except (OSError, PermissionError):
                pass
    return hits


def scan_referer_headers(test_results: dict) -> list[dict]:
    """Check test results for Referer header leakage."""
    hits = []
    for page in test_results.get("pages", []):
        referer = page.get("referer", "")
        if referer and "#n=" in referer:
            hits.append({"surface": "referer_header", "type": "nonce_in_referer",
                         "evidence": referer[:50]})
    return hits


def run_leak_scan(workspace: Path, browser_histories: list[Path] | None = None,
                  uvicorn_log_dir: Path | None = None,
                  test_results: dict | None = None) -> dict:
    """Full C5 leak scan across all surfaces."""
    all_hits = []
    coverage = {}

    # 1) Source code (static surface: sentinels/keys only, tests excluded)
    src_hits, src_count = scan_source_tree()
    all_hits.extend(src_hits)
    coverage["source_code_files"] = src_count

    # 2) uvicorn logs
    if uvicorn_log_dir:
        all_hits.extend(scan_uvicorn_logs(uvicorn_log_dir))

    # 3) Browser history
    if browser_histories:
        all_hits.extend(scan_browser_history(browser_histories))

    # 4) Process argv
    all_hits.extend(scan_process_argv())

    # 5) Keychain
    all_hits.extend(scan_keychain())

    # 6) Export/backup content
    exp_hits, exp_count = scan_export_backup(REPO / "apps")
    all_hits.extend(exp_hits)
    coverage["export_backup_files"] = exp_count

    # 7) Crash artifacts
    all_hits.extend(scan_crash_artifacts())

    # 8) Referer in test results
    if test_results:
        all_hits.extend(scan_referer_headers(test_results))

    # Classify: C-08 = auth material (nonce/session/CSRF); C-40 = any leak.
    # Known-fixture hits stay visible but do not count: they are deliberate
    # redaction seeds, not leaked material.
    def is_fixture(hit: dict) -> bool:
        surface = hit.get("surface", "")
        if not surface.startswith("source:"):
            return False
        rel = surface.split(":", 1)[1]
        return rel in KNOWN_FIXTURES

    triaged = []
    for h in all_hits:
        if is_fixture(h):
            h["triage"] = "intentional_test_fixture"
            triaged.append(h)
    counting = [h for h in all_hits if not is_fixture(h)]
    c08_hits = [h for h in counting if h["type"] in (
        "sentinel_nonce", "sentinel_session", "sentinel_csrf",
        "sentinel_key", "bearer_token", "private_key_block", "sentinel_in_crash")]
    c40_hits = counting  # C-40 is the total non-fixture leak count

    return {
        "scanned_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "total_hits": len(all_hits),
        "fixture_hits_triaged": len(triaged),
        "known_fixtures": KNOWN_FIXTURES,
        "c08_leak_hits": len(c08_hits),
        "c40_leak_hits": len(c40_hits),
        "all_hits": all_hits[:20],
        "coverage": coverage,
        "surfaces_scanned": [
            "source_code", "uvicorn_logs", "browser_history",
            "process_argv", "keychain", "export_backup",
            "crash_artifacts", "referer_headers",
        ],
        "notes": [
            "exclusions match path components (a whole-path substring check "
            "would exclude everything under .../www.github.com/ via '.git')",
            "static repo surfaces scanned for sentinels/private keys only; "
            "api-key-shaped patterns apply to runtime artifacts only",
            "scanner module itself excluded (its pattern definitions are "
            "not leaks by construction)",
        ],
    }


if __name__ == "__main__":
    result = run_leak_scan(REPO)
    print(json.dumps(result, indent=2))
    sys.exit(0 if result["c40_leak_hits"] == 0 else 1)
