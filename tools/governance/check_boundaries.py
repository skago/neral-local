"""Reject product/runtime/Cloud boundary violations at bootstrap."""
from __future__ import annotations

import json
import os
import subprocess
import tomllib
from pathlib import Path

from tools.governance.common import ROOT

EXCLUDED = {".git", ".venv", "node_modules", "__pycache__", ".pytest_cache", ".ruff_cache"}
BANNED_NAMES = {"Dockerfile", "docker-compose.yml", "docker-compose.yaml", ".gitmodules"}
BANNED_SUFFIXES = {".sqlite", ".sqlite3", ".db"}
CLOUD_HOST_PATH = "/Users/" + "user/www.github.com/web-saas-template"
BANNED_DEPENDENCIES = {
    "next", "react", "react-dom", "vite", "@supabase/supabase-js", "@supabase/ssr",
    "sqlalchemy", "asyncpg", "redis", "psycopg", "psycopg2", "alembic",
}
SCRIPT_NAMES = {"Makefile"}
SCRIPT_SUFFIXES = {".sh", ".bash", ".zsh"}
SCRIPT_BANNED = ("uvicorn", "next start", "redis-server", "postgres", "docker compose", "docker run")


def files() -> list[Path]:
    result: list[Path] = []
    for base, dirs, names in os.walk(ROOT):
        dirs[:] = [d for d in dirs if d not in EXCLUDED]
        for name in names:
            path = Path(base) / name
            rel = path.relative_to(ROOT)
            # Raw evidence runs are gitignored (repo policy) and may hold
            # hundreds of thousands of dataset files (CAP S0..S3): boundary
            # rules target the product tree, not raw run contents. Skip the
            # whole evidence root (extends the original docs/evidence/runs/
            # skip; prune the directory so os.walk never descends).
            if str(rel) == "docs/evidence" or str(rel).startswith("docs/evidence/"):
                dirs[:] = []
                continue
            if path.is_symlink():
                result.append(path)
            else:
                result.append(path)
    return result


def main() -> int:
    errors: list[str] = []
    for path in files():
        rel = path.relative_to(ROOT)
        if path.is_symlink():
            errors.append(f"symlink: {rel}")
        if path.name in BANNED_NAMES or path.name.startswith(".env"):
            errors.append(f"banned file: {rel}")
        if path.suffix in BANNED_SUFFIXES:
            errors.append(f"database-like file: {rel}")
        if not str(rel).startswith("docs/") and path.suffix in {".py", ".md", ".json", ".toml", ".yml", ".yaml", ""}:
            try:
                if CLOUD_HOST_PATH in path.read_text(encoding="utf-8", errors="ignore"):
                    errors.append(f"host absolute Cloud path in {rel}")
            except OSError:
                pass
        if path.name in SCRIPT_NAMES or path.suffix in SCRIPT_SUFFIXES:
            text = path.read_text(encoding="utf-8", errors="ignore")
            for token in SCRIPT_BANNED:
                if token in text:
                    errors.append(f"service launcher in {rel}: {token}")

    pyproject = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    deps = pyproject.get("project", {}).get("dependencies", [])
    # LOCAL-P0-E §5.1 authorizes uvicorn; LOCAL-P0-A §8 authorizes Starlette
    # for the same-origin static/API surface. Both MUST be exact pins.
    allowed_exact = {d for d in deps if d.startswith("uvicorn==") or d.startswith("starlette==")}
    unexpected = [d for d in deps if d not in allowed_exact]
    if unexpected or len(allowed_exact) != 2:
        errors.append(f"product runtime dependencies must be exactly pinned uvicorn+starlette, got {deps}")
    for dep in deps:
        name = dep.split("=")[0].split("<")[0].split(">")[0].strip().lower()
        if name in BANNED_DEPENDENCIES:
            errors.append(f"banned dependency: {dep}")

    package = json.loads((ROOT / "package.json").read_text(encoding="utf-8"))
    for section in ("dependencies", "devDependencies"):
        values = package.get(section, {})
        if values:
            errors.append(f"package.json {section} must be empty")
        for name in values:
            if name in BANNED_DEPENDENCIES:
                errors.append(f"banned JS dependency: {name}")

    for app in (ROOT / "apps").iterdir():
        if app.is_dir():
            visible = [p.name for p in app.iterdir() if p.name != ".gitkeep"]
            # G-X: per-module promotion manifests live at each module root
            allowed = {"README.md", "promotion-manifest.json"}
            if app.name in {"core", "cli"}:
                # LOCAL-P0-E production-shaped packages
                allowed |= {"neral_core", "neral_cli", "__init__.py"}
            if app.name == "web":
                # LOCAL-P0-A production-shaped Vite app
                allowed |= {
                    "index.html", "bootstrap.html", "package.json", "tsconfig.json",
                    "vite.config.ts", "src", "dist", "node_modules",
                }
            extra = [n for n in visible if n not in allowed]
            if extra:
                errors.append(f"apps/{app.name} contains unexpected entries {extra}")

    try:
        submodules = subprocess.run(
            ["git", "submodule", "status"], cwd=ROOT, text=True, capture_output=True, check=False
        ).stdout.strip()
        if submodules:
            errors.append("git submodules present")
        history = subprocess.run(
            ["git", "log", "--format=%s"], cwd=ROOT, text=True, capture_output=True, check=False
        ).stdout.strip().splitlines()
        # Bootstrap chain + corrective + the reviewed LOCAL-P0-D subjects
        # (packet §10.1/§10.2). Exact-string matching only — no blanket
        # "anything after Bootstrap" rule.
        allowed = {
            "chore: initialize neral-local repository",
            "chore: bootstrap neral-local governance and tooling",
            "chore: record preflight provenance",
            "fix: align phase0 evidence contracts",
            "chore: start LOCAL-P0-D vault PoC",
            "feat: implement LOCAL-P0-D filesystem vault",
            "test: add LOCAL-P0-D fault and recovery matrix",
            "test: add LOCAL-P0-D evidence runner",
            "fix: correct LOCAL-P0-D vault PoC",
            # CD-P0-D-REMEDIATION-02 (planned subjects, exact-string only)
            "test: define LOCAL-P0-D remediation contract",
            "fix: complete LOCAL-P0-D durability coverage",
            "test: complete LOCAL-P0-D evidence integrity",
            "fix: correct LOCAL-P0-D remediation",
            # LOCAL-P0-E §11.2/§11.3 planned + corrective subjects
            "chore: start LOCAL-P0-E runtime PoC",
            "feat: add LOCAL-P0-E runtime identity and control contracts",
            "feat: add LOCAL-P0-E single-core lifecycle",
            "feat: add LOCAL-P0-E CLI lifecycle commands",
            "feat: add LOCAL-P0-E signal drain and recovery",
            "feat: add LOCAL-P0-E barriers sessions and redaction",
            "test: add LOCAL-P0-E process and fault matrix",
            "test: add LOCAL-P0-E evidence contracts and runner",
            "fix: stabilize LOCAL-P0-E pre-review",
            "chore: finalize LOCAL-P0-E candidate",
            "fix: correct LOCAL-P0-E runtime PoC",
            # LOCAL-P0-E-REMEDIATION-02 planned + corrective subjects
            "fix: complete LOCAL-P0-E remediation",
            "fix: correct LOCAL-P0-E remediation",
            # LOCAL-P0-A §16.2 planned subjects (exact-string only)
            "chore: start LOCAL-P0-A static UI PoC",
            "chore: record LOCAL-P0-A source provenance",
            "feat: add LOCAL-P0-A web build",
            "feat: extract LOCAL-P0-A product UI",
            "feat: add LOCAL-P0-A local web composition",
            "feat: add LOCAL-P0-A static service",
            "test: add LOCAL-P0-A route and i18n matrix",
            "test: add LOCAL-P0-A E2E and visual evidence",
            "test: add LOCAL-P0-A clean Mac harness",
            "test: add LOCAL-P0-A evidence validator",
            "test: add LOCAL-P0-A evidence builder",
            "test: add LOCAL-P0-A visual comparator",
            "test: add LOCAL-P0-A PR5 validator",
            "chore: add LOCAL-P0-A results template",
            "chore: add LOCAL-P0-A owner waivers",
            "chore: update LOCAL-P0-A execution plan",
            "chore: add LOCAL-P0-A evidence runbook",
            "chore: add LOCAL-P0-A owner inputs",
            "chore: add LOCAL-P0-A status handoff",
            "test: finalize LOCAL-P0-A evidence candidate",
            "chore: add LOCAL-P0-C task packet",
            "chore: finalize LOCAL-P0-C task packet",
            "test: add LOCAL-P0-C evidence validator",
            "feat: add LOCAL-P0-C nonce bootstrap",
            "feat: add LOCAL-P0-C session csrf and request guards",
            "test: add LOCAL-P0-C web test dependency",
            "feat: add LOCAL-P0-C request guards",
            "feat: add LOCAL-P0-C headers and host guards",
            "test: add LOCAL-P0-C browser hostile suite",
            "test: add LOCAL-P0-C cross-port matrix",
            "test: add LOCAL-P0-C restart matrix",
            "test: add LOCAL-P0-C leak scan",
            "test: finalize LOCAL-P0-C evidence candidate",
            "chore: record LOCAL-P0-A G-A gate",
            "chore: add LOCAL-P0-B task packet",
            "feat: add LOCAL-P0-B init and keychain",
            "feat: add LOCAL-P0-B packaging build",
            "feat: add LOCAL-P0-B byok and fault endpoint",
            "feat: add LOCAL-P0-B tap lifecycle",
            "test: add LOCAL-P0-B build evidence",
            "test: add LOCAL-P0-B clean mac harness",
            "test: finalize LOCAL-P0-B evidence candidate",
            "chore: seal LOCAL-P0-C/B milestone status",
            "chore: fix LOCAL-P0-B state validator",
            "chore: record LOCAL-P0-C and B gates",
            "fix: correct LOCAL-P0-B packaging PoC",
            "chore: record LOCAL-P0-B local self-use directive",
            # OD-P0-B-LOCAL-01 local self-use continuation subjects
            "feat: add LOCAL-P0-B deferred gate semantics",
            "feat: add LOCAL-P0-B byok live verification",
            "test: finalize LOCAL-P0-B byok evidence",
            "chore: seal LOCAL-P0-B local self-use status",
            "chore: add LOCAL-P0-CAP task packet",
            "chore: start LOCAL-P0-CAP capacity PoC",
            # LOCAL-P0-CAP §9.2 planned subjects (exact-string only)
            "feat: add LOCAL-P0-CAP dataset and validator",
            "feat: add LOCAL-P0-CAP measurement harness",
            "test: finalize LOCAL-P0-CAP evidence candidate",
            "fix: correct LOCAL-P0-CAP capacity PoC",
            "chore: seal LOCAL-P0-CAP capacity status",
            "chore: record G-CAP engineering gate",
            "chore: record G-X boundary scan",
            "chore: add G-X promotion manifests",
            "chore: record G-X promotion review",
            "fix: correct LOCAL-P0-CAP promotion manifests",
            "chore: record G-X engineering gate",
            "chore: add LOCAL-P1-MVP sharding plan",
            "chore: record LOCAL-P1-MVP preflight",
            "feat: add LOCAL-P1-MVP provider pipeline",
            "chore: record LOCAL-P1-MVP S2 review",
            "feat: add LOCAL-P1-MVP real workspace",
            "chore: record LOCAL-P1-MVP S3 review",
            "feat: add LOCAL-P1-MVP settings history",
            "chore: record LOCAL-P1-MVP milestone gate",
            "chore: add LOCAL-P1-MVP visual onboarding scope",
            "feat: add LOCAL-P1-MVP visual onboarding",
            "chore: record LOCAL-P1-MVP S6 review",
            "fix: correct LOCAL-P1-MVP core pipeline writer lock",
            "chore: add LOCAL-P1-MVP menu-bar launcher scope",
            "feat: add LOCAL-P1-MVP menu-bar launcher",
            "chore: record LOCAL-P1-MVP status handoff",
            "fix: correct LOCAL-P1-MVP menu-bar launcher",
            "fix: correct LOCAL-P1-MVP bootstrap host",
            "fix: correct LOCAL-P1-MVP launcher duplicate launch",
            "fix: correct LOCAL-P1-MVP launcher reopen feedback",
            "fix: correct LOCAL-P1-MVP launcher CLI feedback",
            # LOCAL-P1-UX-PARITY-01 planned subjects (exact-string only)
            "chore: add LOCAL-P1-UX-PARITY-01 governance scope",
            "feat: add LOCAL-P1-UX-PARITY-01 structured analysis pipeline",
            "feat: add LOCAL-P1-UX-PARITY-01 local workspace UI",
            "test: finalize LOCAL-P1-UX-PARITY-01 evidence candidate",
            "fix: correct LOCAL-P1-UX-PARITY-01 web test config",
            "fix: correct LOCAL-P1-UX-PARITY-01 recommendation prefill",
            "fix: correct LOCAL-P1-UX-PARITY-01 set-aside confirmation",
            # LOCAL-P1-UX-PARITY-01-R1 repair subjects (exact-string only)
            "fix: correct LOCAL-P1-UX-PARITY-01 read contract validation",
            "fix: correct LOCAL-P1-UX-PARITY-01 analysis concurrency",
            "fix: correct LOCAL-P1-UX-PARITY-01 frontend trust boundary",
            "fix: correct LOCAL-P1-UX-PARITY-01 home lifecycle",
            "fix: correct LOCAL-P1-UX-PARITY-01 workspace provenance",
            "chore: finalize LOCAL-P1-UX-PARITY-01-R1 evidence candidate",
            # LOCAL-P1-UX-PARITY-01-R2 repair subjects (exact-string only)
            "fix: correct LOCAL-P1-UX-PARITY-01 review prompt resolution",
            "fix: correct LOCAL-P1-UX-PARITY-01 resume scoping",
            "fix: correct LOCAL-P1-UX-PARITY-01 number exemptions",
            "fix: correct LOCAL-P1-UX-PARITY-01 language enforcement",
            "fix: correct LOCAL-P1-UX-PARITY-01 frontend schema parity",
            "chore: finalize LOCAL-P1-UX-PARITY-01-R2 evidence candidate",
            # R3 subject committed WITHOUT allowlisting (process
            # deviation); its allowlist entry is authorized retroactively
            # by OD-P1-UX-01-R4 clause 1 — exact string, never reused
            ("fix: LOCAL-P1-UX-PARITY-01-R3 — verifiable user_fact sources, "
             "per-figure precision guard, outcome review, confirmation-"
             "gated recovery, canonical schema parity, blob integrity"),
            # LOCAL-P1-UX-PARITY-01-R4 repair subjects (exact-string only)
            "fix: correct LOCAL-P1-UX-PARITY-01-R4 basis validation",
            "fix: correct LOCAL-P1-UX-PARITY-01-R4 user_fact quote binding",
            "fix: correct LOCAL-P1-UX-PARITY-01-R4 hedge locality",
            "fix: correct LOCAL-P1-UX-PARITY-01-R4 disclosure persistence",
            "feat: add LOCAL-P1-UX-PARITY-01-R4 recovery UI",
            "chore: finalize LOCAL-P1-UX-PARITY-01-R4 evidence candidate",
            # LOCAL-P1-UX-PARITY-01-R5 remediation subjects (exact-string
            # only, each used at most once, in this order — OD-P1-UX-01-R5)
            "chore: authorize LOCAL-P1-UX-PARITY-01-R5 remediation",
            "fix: preserve LOCAL-P1-UX-PARITY-01-R5 charged replay intent",
            "fix: correct LOCAL-P1-UX-PARITY-01-R5 recovery interaction",
            "test: prove LOCAL-P1-UX-PARITY-01-R5 recovery semantics",
            "chore: finalize LOCAL-P1-UX-PARITY-01-R5 evidence candidate",
            # LOCAL-P1-UX-PARITY-01-R6 remediation subjects (exact-string
            # only, each used at most once, in this order — OD-P1-UX-01-R6)
            "chore: authorize LOCAL-P1-UX-PARITY-01-R6 remediation",
            "fix: bind LOCAL-P1-UX-PARITY-01-R6 charged confirmation",
            "fix: validate LOCAL-P1-UX-PARITY-01-R6 replay context",
            "fix: correct LOCAL-P1-UX-PARITY-01-R6 recovery UI state",
            "test: prove LOCAL-P1-UX-PARITY-01-R6 recovery safety",
            "chore: finalize LOCAL-P1-UX-PARITY-01-R6 evidence candidate",
            # LOCAL-P1-UX-PARITY-01-R7 remediation subjects (exact-string
            # only, each used at most once, in this order — OD-P1-UX-01-R7)
            "chore: authorize LOCAL-P1-UX-PARITY-01-R7 remediation",
            "fix: enforce LOCAL-P1-UX-PARITY-01-R7 intent schema",
            "fix: reconcile LOCAL-P1-UX-PARITY-01-R7 disclosure lineage",
            "fix: correct LOCAL-P1-UX-PARITY-01-R7 recovery controls",
            "test: prove LOCAL-P1-UX-PARITY-01-R7 seam closure",
            "chore: finalize LOCAL-P1-UX-PARITY-01-R7 evidence candidate",
            # LOCAL-P1-UX-PARITY-01-R8 remediation subjects (exact-string
            # only, each used at most once, in this order — OD-P1-UX-01-R8)
            "chore: authorize LOCAL-P1-UX-PARITY-01-R8 remediation",
            "fix: make LOCAL-P1-UX-PARITY-01-R8 cleanup retryable",
            "test: prove LOCAL-P1-UX-PARITY-01-R8 cleanup convergence",
            "docs: correct LOCAL-P1-UX-PARITY-01-R8 evidence replay",
            "chore: finalize LOCAL-P1-UX-PARITY-01-R8 evidence candidate",
            # LOCAL-P1-UX-PARITY-01-R9 remediation subjects (exact-string
            # only, each used at most once, in this order — OD-P1-UX-01-R9)
            "chore: authorize LOCAL-P1-UX-PARITY-01-R9 remediation",
            "fix: validate LOCAL-P1-UX-PARITY-01-R9 recovery lineage",
            "fix: make LOCAL-P1-UX-PARITY-01-R9 marker consumption recoverable",
            "test: prove LOCAL-P1-UX-PARITY-01-R9 paid recovery safety",
            "docs: correct LOCAL-P1-UX-PARITY-01-R9 evidence lifecycle",
            "chore: finalize LOCAL-P1-UX-PARITY-01-R9 evidence candidate",
            # LOCAL-P1-UX-PARITY-01-R10 remediation subjects (exact-string
            # only, each used at most once, in this order — OD-P1-UX-01-R10)
            "chore: authorize LOCAL-P1-UX-PARITY-01-R10 remediation",
            "fix: unify LOCAL-P1-UX-PARITY-01-R10 marker classification",
            "fix: bind LOCAL-P1-UX-PARITY-01-R10 committed identity",
            "test: prove LOCAL-P1-UX-PARITY-01-R10 recovery isolation",
            "docs: correct LOCAL-P1-UX-PARITY-01-R10 evidence record",
            "chore: finalize LOCAL-P1-UX-PARITY-01-R10 evidence candidate",
            # LOCAL-P1-UX-PARITY-01-R11 remediation subjects (exact-string
            # only, each used EXACTLY once, in this order — OD-P1-UX-01-R11)
            "chore: authorize LOCAL-P1-UX-PARITY-01-R11 remediation",
            "fix: bind LOCAL-P1-UX-PARITY-01-R11 exact analysis identity",
            "fix: complete LOCAL-P1-UX-PARITY-01-R11 recovery classification",
            "test: prove LOCAL-P1-UX-PARITY-01-R11 recovery reachability",
            "docs: correct LOCAL-P1-UX-PARITY-01-R11 evidence truth",
            "chore: finalize LOCAL-P1-UX-PARITY-01-R11 evidence candidate",
            # R11 ONE-TIME Owner-authorized 7th commit (2026-11-26, asked
            # and answered live): test-only typing fix — the six budget
            # subjects were exhausted and finalize may not carry tests.
            # OD-P1-UX-01-R12 correction: this entry was added IN the
            # same commit as the fix it authorizes — a landing-time
            # allowlisting, NOT a true pre-registration.
            "fix: correct LOCAL-P1-UX-PARITY-01-R11 reachability test typing",
            # LOCAL-P1-UX-PARITY-01-R12 remediation subjects — TRUE
            # pre-registration: these five entries land in the R12
            # governance commit BEFORE any of the subjects is used
            # (exact-string only, each used EXACTLY once, in this
            # order — OD-P1-UX-01-R12)
            "chore: authorize LOCAL-P1-UX-PARITY-01-R12 remediation",
            "fix: preserve LOCAL-P1-UX-PARITY-01-R12 blob provider identity",
            "test: prove LOCAL-P1-UX-PARITY-01-R12 production identity binding",
            "docs: correct LOCAL-P1-UX-PARITY-01-R12 evidence narrative",
            "chore: finalize LOCAL-P1-UX-PARITY-01-R12 evidence candidate",
            # LOCAL-P1-UX-PARITY-01-R13 remediation subjects — TRUE
            # pre-registration: these five entries land in the R13
            # governance commit BEFORE any of the subjects is used
            # (exact-string only, each used EXACTLY once, in this
            # order — OD-P1-UX-01-R13; NO production code in any
            # subject — evidence-auditability repair only)
            "chore: authorize LOCAL-P1-UX-PARITY-01-R13 remediation",
            "chore: mechanize LOCAL-P1-UX-PARITY-01-R13 evidence flow",
            "test: prove LOCAL-P1-UX-PARITY-01-R13 receipt recovery identity",
            "docs: index LOCAL-P1-UX-PARITY-01-R13 evidence format",
            "chore: finalize LOCAL-P1-UX-PARITY-01-R13 evidence candidate",
            # R13 ONE-TIME Owner-authorized 6th commit (2026-11-27,
            # asked live and answered): governance-tooling-only repair
            # of the subject-2 runner's lifecycle block. NON-PRECEDENT;
            # this entry lands IN the same commit as the fix it
            # authorizes — a landing-time allowlisting, NOT a
            # pre-registration (the R11 7th-commit pattern).
            "fix: correct LOCAL-P1-UX-PARITY-01-R13 evidence flow lifecycle",
            # R13 ONE-TIME Owner-authorized 7th commit (2026-11-27,
            # asked live and answered): same non-precedent pattern —
            # governance-tooling-only repair of the runner's
            # commands.txt ordering (it froze before the
            # git_status_final and validator lines existed); its
            # allowlist entry lands IN the same commit.
            "fix: correct LOCAL-P1-UX-PARITY-01-R13 evidence flow execution record",
            # LOCAL-P1-UX-PARITY-01-R14 remediation subjects — TRUE
            # pre-registration: these four entries land in the R14
            # governance commit BEFORE any subject is used (exact-
            # string only, each used EXACTLY once, in this order —
            # OD-P1-UX-01-R14; NO product code in any subject; also
            # ratifies the R13 6th/7th one-time commits above)
            "chore: authorize LOCAL-P1-UX-PARITY-01-R14 remediation",
            "chore: mechanize LOCAL-P1-UX-PARITY-01-R14 evidence receipts",
            "docs: correct LOCAL-P1-UX-PARITY-01-R14 evidence claims",
            "chore: finalize LOCAL-P1-UX-PARITY-01-R14 evidence candidate",
            # R14 ONE-TIME Owner-authorized 5th commit (2026-11-27,
            # subject dictated VERBATIM by the Owner): governance tools,
            # rule tests, and governance/evidence docs ONLY — no product
            # code. NON-PRECEDENT; this entry lands IN the same commit
            # (landing-time allowlisting, the disclosed pattern). It
            # scopes receipt verification to the current run (the
            # second R14 flow execution honestly failed on the
            # preserved pre-repair receipt's stale artifact hashes).
            "fix: scope LOCAL-P1-UX-PARITY-01-R14 receipt verification to current run",
            # LOCAL-P1-PACKAGING-01 packaging subjects — TRUE
            # pre-registration: these six entries land in the round's
            # governance commit BEFORE any subject is used (exact-
            # string only, each used EXACTLY once, in this order —
            # OD-P1-PACKAGING-01). Subject 2 is the ONLY production-
            # code subject (additive app-version surfacing); the
            # round produces LOCAL artifacts ONLY — remote/push/tag/
            # GitHub Release remain unauthorized (empty-remote rule
            # stays; release publishing needs a separate future
            # decision + validator change).
            "chore: authorize LOCAL-P1-PACKAGING-01 packaging scope",
            "feat: bundle LOCAL-P1-PACKAGING-01 frozen resources",
            "feat: add LOCAL-P1-PACKAGING-01 release build script",
            "test: prove LOCAL-P1-PACKAGING-01 artifact integrity",
            "docs: document LOCAL-P1-PACKAGING-01 two-form installation",
            "chore: finalize LOCAL-P1-PACKAGING-01 packaging candidate",
            # LOCAL-P1-REMOTE-01 remote-mount subjects — TRUE
            # pre-registration: these two entries land in the round's
            # governance commit BEFORE any subject is used (exact-
            # string only, each used EXACTLY once, in this order —
            # OD-P1-REMOTE-01; Owner-created origin
            # git@github.com:skago/neral-local.git; pushes + draft
            # release are post-candidate actions with NO commits)
            "chore: authorize LOCAL-P1-REMOTE-01 remote mount and release",
            "chore: mount LOCAL-P1-REMOTE-01 origin and record program state",
            # LOCAL-P1-KEYSET-01 in-app provider key setup subjects — TRUE
            # pre-registration: these six entries land in the round's
            # governance commit BEFORE any subject is used (exact-
            # string only, each used EXACTLY once, in this order —
            # OD-P1-KEYSET-01; Owner live-chat directive 2026-11-28)
            "chore: authorize LOCAL-P1-KEYSET-01 in-app provider key setup",
            "feat: add LOCAL-P1-KEYSET-01 keychain presence and recovery",
            "feat: add LOCAL-P1-KEYSET-01 settings provider endpoint",
            "feat: add LOCAL-P1-KEYSET-01 settings provider UI",
            "test: prove LOCAL-P1-KEYSET-01 key setup semantics",
            "chore: finalize LOCAL-P1-KEYSET-01 key setup status",
            # LOCAL-P1-KEYSTORE-01 config-file key storage subjects — TRUE
            # pre-registration: these six entries land in the round's
            # governance commit BEFORE any subject is used (exact-
            # string only, each used EXACTLY once, in this order —
            # OD-P1-KEYSTORE-01; Owner live-chat directives 2026-11-28)
            "chore: authorize LOCAL-P1-KEYSTORE-01 config-file key storage",
            "feat: add LOCAL-P1-KEYSTORE-01 config-file provider key storage",
            "feat: add LOCAL-P1-KEYSTORE-01 key storage UI and CLI copy",
            "docs: update LOCAL-P1-KEYSTORE-01 storage documentation",
            "test: prove LOCAL-P1-KEYSTORE-01 storage semantics",
            "chore: finalize LOCAL-P1-KEYSTORE-01 key storage status",
            # LOCAL-P1-REMOTE-01 amendment — ONE Owner-authorized CI
            # origin-form fix commit (2026-11-28, asked live and
            # answered): governance records + validate_structure.py
            # ONLY — no product code. NON-PRECEDENT; this entry lands
            # IN the same commit (landing-time allowlisting, the
            # disclosed pattern). The CI defect (run 46124909651):
            # actions/checkout@v4 sets origin to the HTTPS form of the
            # same repository, which the SSH-literal allowlist
            # rejected.
            "fix: accept LOCAL-P1-REMOTE-01 checkout origin form",
            # LOCAL-P1-REMOTE-01 amendment — ONE Owner-authorized release
            # truth-sync commit (2026-11-28, asked live and answered):
            # governance records ONLY — no product code, no validator
            # change. NON-PRECEDENT; this entry lands IN the same commit
            # (landing-time allowlisting, the disclosed pattern). It
            # syncs the PROGRAM_STATE release line to the published
            # reality (v0.2.0-p1 published at Owner direction, tag
            # verified at 1892257).
            "chore: record LOCAL-P1-REMOTE-01 release published",
        }
        for subject in history:
            if subject and subject not in allowed:
                errors.append(f"unexpected commit history: {subject}")
        # Dependency direction: production-shaped code must never import the
        # POC harness or tests (packet §4.1).
        for rel in ("storage", "packages", "apps"):
            base = ROOT / rel
            if not base.is_dir():
                continue
            for path in base.rglob("*.py"):
                text = path.read_text(encoding="utf-8", errors="ignore")
                for token in ("from poc", "import poc", "from tests", "import tests"):
                    if token in text:
                        errors.append(f"production import of {token.strip()} in {path.relative_to(ROOT)}")
    except Exception as exc:  # noqa: BLE001
        errors.append(str(exc))

    if errors:
        for error in errors:
            print(f"FAIL: {error}")
        return 1
    print("PASS: boundaries, dependencies, apps, and history")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
