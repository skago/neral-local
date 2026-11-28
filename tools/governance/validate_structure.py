"""Validate the canonical LOCAL-BOOT-01 repository structure."""
from __future__ import annotations

import sys
from pathlib import Path

from tools.governance.common import ROOT, fail, git, ok, sha256_file

EXPECTED_DIRS = [
    ".github/workflows",
    "apps/cli",
    "apps/core",
    "apps/web",
    "packages/product-ui",
    "packages/contracts",
    "packages/contracts/schemas",
    "storage/filesystem",
    "storage/filesystem/neral_vault",
    "providers",
    "packaging",
    "tests/fixtures/evidence",
    "tests/governance",
    "tests/storage/filesystem",
    "tests/runtime",
    "tools/governance",
    "poc/phase0/D-vault",
    "poc/phase0/E-runtime",
    "poc/phase0/A-web",
    "poc/phase0/C-security",
    "poc/phase0/B-release",
    "poc/phase0/fixtures",
    "poc/phase0/tools",
    "docs/roadmap",
    "docs/governance",
    "docs/compatibility",
    "docs/evidence",
]

EXPECTED_FILES = [
    "README.md",
    "AGENTS.md",
    "LICENSE",
    "SECURITY.md",
    "CONTRIBUTING.md",
    "Makefile",
    "pyproject.toml",
    "uv.lock",
    "package.json",
    "package-lock.json",
    ".gitignore",
    ".github/workflows/ci.yml",
    "docs/roadmap/NERAL_LOCAL_PROGRAM_EXECUTION_AND_REPOSITORY_GOVERNANCE_2026-11-20.md",
    "docs/roadmap/NERAL_LOCAL_PHASE0_POC_PLAN_2026-11-20.md",
    "docs/roadmap/NERAL_LOCAL_BOOT_01_ZCODE_TASK_PACKET.md",
    "docs/roadmap/NERAL_LOCAL_P0_D_ZCODE_TASK_PACKET.md",
    "docs/governance/PROGRAM_STATE.md",
    "docs/governance/OWNER_DECISIONS.md",
    "docs/governance/SOURCE_PROVENANCE.md",
    "docs/compatibility/COMPATIBILITY_MATRIX.md",
    "docs/evidence/README.md",
    "packages/contracts/schemas/evidence-envelope.schema.json",
    "packages/contracts/schemas/phase0-manifest.schema.json",
    "packages/contracts/schemas/phase0-gate.schema.json",
    "packages/contracts/schemas/phase0-d-evidence-index.schema.json",
    "poc/phase0/D-vault/test-plan.md",
]

ROADMAP_HASHES = {
    "docs/roadmap/NERAL_LOCAL_PROGRAM_EXECUTION_AND_REPOSITORY_GOVERNANCE_2026-11-20.md":
        "c7267d1e10bfd4def55bc3bc8537d57cdbbc8e446981503167b2efde0d76bbaa",
    "docs/roadmap/NERAL_LOCAL_PHASE0_POC_PLAN_2026-11-20.md":
        "6db6e3816631499ae34cdb17e5b0e91a2095fc3b1cc1dc6d21112fbe2613511c",
    "docs/roadmap/NERAL_LOCAL_BOOT_01_ZCODE_TASK_PACKET.md":
        "848a0fa0081139ed6b178632fa9745bff5ea0d063f120a43fcf123ce558d1f3d",
    "docs/roadmap/NERAL_LOCAL_P0_D_ZCODE_TASK_PACKET.md":
        "edadf7d06eeb75bb364338af1c99433dfcc5f954ed4fbb3ad039ff1e1d13ff9f",
    "docs/roadmap/NERAL_LOCAL_P0_E_ZCODE_TASK_PACKET.md":
        "13435a33662bc832381b235368f8aa3c9e0baab146ea3946d4d2b645a4ef7597",
}


def main() -> int:
    errors: list[str] = []
    for rel in EXPECTED_DIRS:
        if not (ROOT / rel).is_dir():
            errors.append(f"missing directory: {rel}")
    for rel in EXPECTED_FILES:
        if not (ROOT / rel).is_file():
            errors.append(f"missing file: {rel}")

    for rel, expected in ROADMAP_HASHES.items():
        path = ROOT / rel
        if path.is_file() and sha256_file(path) != expected:
            errors.append(f"roadmap hash mismatch: {rel}")

    license_text = (ROOT / "LICENSE").read_text(encoding="utf-8")
    if "Apache License" not in license_text or "Version 2.0" not in license_text:
        errors.append("LICENSE is not Apache-2.0")

    try:
        # OD-P1-REMOTE-01 (+ its 2026-11-28 amendment): the Owner-created
        # origin is the ONLY allowed remote, accepted in exactly TWO forms
        # of the SAME repository identity — the SSH literal used for the
        # local mount and the HTTPS form actions/checkout@v4 sets on the
        # GitHub Actions runner (observed failing run 46124909651). Zero
        # remotes remains valid (the pre-mount state keeps validating);
        # any other remote name or URL fails.
        ALLOWED_ORIGINS = (
            "git@github.com:skago/neral-local.git",
            "https://github.com/skago/neral-local",
        )
        remote_lines = [ln for ln in git("remote", "-v").splitlines()
                        if ln.strip()]
        for line in remote_lines:
            parts = line.split()
            if len(parts) < 2 or parts[0] != "origin" \
                    or parts[1] not in ALLOWED_ORIGINS:
                errors.append(
                    f"unexpected git remote: {' '.join(parts[:2])}")
        branch = git("branch", "--show-current")
        # Phase-aware state check (LOCAL-P0-D packet §9.1): the Bootstrap-only
        # PROGRAM_STATE substring is retained on poc/bootstrap; the D branch
        # requires exactly the reviewed D transition states. Arbitrary states
        # are never accepted.
        if branch not in {"main", "poc/bootstrap", "poc/d-vault", "poc/e-runtime", "poc/a-static-ui", "poc/c-localhost-security", "poc/b-packaging", "poc/cap-capacity"}:
            errors.append(f"unexpected branch: {branch}")
        program_state = (ROOT / "docs/governance/PROGRAM_STATE.md").read_text(encoding="utf-8")
        if branch == "poc/b-packaging":
            if "LOCAL-P0-B: IMPLEMENTED" not in program_state:
                errors.append("PROGRAM_STATE lacks an authorized LOCAL-P0-B state on poc/b-packaging")
            if "OD-P0-E-INIT-01" not in program_state:
                errors.append("PROGRAM_STATE lacks the canonical OD-P0-E-INIT-01 record")
            for stale in ("LOCAL-P0-C/B/CAP/X: NOT_STARTED",):
                if stale in program_state:
                    errors.append(f"PROGRAM_STATE carries stale state {stale}")
        elif branch == "poc/d-vault":
            d_states = (
                "LOCAL-P0-D: IMPLEMENTING",
                "LOCAL-P0-D: REMEDIATION_IMPLEMENTED_PENDING_REVIEW",
                "LOCAL-P0-D: REMEDIATION_CORRECTIVE_IMPLEMENTED_PENDING_REVIEW",
            )
            if not any(s in program_state for s in d_states):
                errors.append("PROGRAM_STATE lacks an authorized LOCAL-P0-D state on poc/d-vault")
        elif branch == "poc/e-runtime":
            e_states = (
                "LOCAL-P0-E: IMPLEMENTING",
                "LOCAL-P0-E: IMPLEMENTED_PENDING_RESULT_REVIEW",
            )
            if not any(s in program_state for s in e_states):
                errors.append("PROGRAM_STATE lacks an authorized LOCAL-P0-E state on poc/e-runtime")
            if "OD-P0-E-INIT-01" not in program_state:
                errors.append("PROGRAM_STATE lacks the canonical OD-P0-E-INIT-01 record")
            for stale in ("LOCAL-P0-D: NOT_STARTED",):
                if stale in program_state:
                    errors.append(f"PROGRAM_STATE carries stale state {stale}")
            if "LOCAL-BOOT-01: GATE_PASS — CODEX ENGINEERING GATE" not in program_state:
                errors.append("PROGRAM_STATE lacks the Codex engineering-gate record on poc/d-vault")
            if "LOCAL-BOOT-01: IMPLEMENTED_PENDING_REVIEW" not in program_state:
                errors.append("PROGRAM_STATE lost the retained Bootstrap history states")
        elif branch == "poc/cap-capacity":
            cap_states = ("LOCAL-P0-CAP: IMPLEMENTING", "LOCAL-P0-CAP: IMPLEMENTED")
            if not any(s in program_state for s in cap_states):
                errors.append("PROGRAM_STATE lacks an authorized LOCAL-P0-CAP state on poc/cap-capacity")
            if "OD-P0-B-LOCAL-01" not in program_state:
                errors.append("PROGRAM_STATE lacks the canonical OD-P0-B-LOCAL-01 record")
            for stale in ("LOCAL-P0-CAP/X: NOT_STARTED",):
                if stale in program_state:
                    errors.append(f"PROGRAM_STATE carries stale state {stale}")
        elif "LOCAL-BOOT-01: IMPLEMENTED_PENDING_REVIEW" not in program_state:
            errors.append("PROGRAM_STATE lacks candidate state")
    except RuntimeError as exc:
        errors.append(str(exc))

    ignore_probe = "docs/evidence/runs/structure-probe"
    import subprocess
    probe = subprocess.run(
        ["git", "check-ignore", "-q", ignore_probe],
        cwd=ROOT,
        text=True,
        capture_output=True,
    )
    if probe.returncode != 0:
        errors.append("docs/evidence/runs/ is not gitignored")
    phase0_probe = subprocess.run(
        ["git", "check-ignore", "-q", "docs/evidence/phase0/probe"],
        cwd=ROOT, text=True, capture_output=True,
    )
    if phase0_probe.returncode != 0:
        errors.append("docs/evidence/phase0/ is not gitignored")

    if errors:
        for error in errors:
            print(f"FAIL: {error}")
        return 1
    ok("canonical structure, roadmap hashes, branch, origin allowlist, evidence ignore")
    return 0


if __name__ == "__main__":
    sys.exit(main())
