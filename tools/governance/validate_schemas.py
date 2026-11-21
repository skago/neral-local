"""Validate Local schemas, positive/negative fixtures, and evidence integrity."""
from __future__ import annotations

import hashlib
import json
import sys
from datetime import datetime
from pathlib import Path, PurePosixPath

from jsonschema import Draft202012Validator, FormatChecker

from tools.governance.common import ROOT, load_json

SCHEMAS = ROOT / "packages/contracts/schemas"
FIXTURES = ROOT / "tests/fixtures/evidence"
RUNS = ROOT / "docs/evidence/runs"
FAILED_REGISTRY_PATH = ROOT / "docs/governance/FAILED_EVIDENCE_REGISTRY.json"

# The fixed Git audit chain every BOOT-02 proof must restate in full
# (OD-BOOT-GIT-01/02; same governance-fact style as ROADMAP_HASHES in
# validate_structure.py). The run's own candidate_sha is required in addition.
BOOT02_CHAIN_REQUIRED_SHAS = [
    "1351503941b0f087650073229a30a5cb36a296db",
    "5022666a5ae94827d7621ef0b5d1c3485d7b409e",
    "c70f10dbbf85d985d4e5f03a5a66340dcc0de7f8",
    "0df9e6459ec063f994ecbb593a6aea1a190ec547",
]

INTEGRITY_ERROR_CODES = {
    "ARTIFACT_NOT_RUN_RELATIVE",
    "ARTIFACT_NOT_FOUND",
    "ARTIFACT_HASH_MISMATCH",
    "ARTIFACT_SIZE_MISMATCH",
    "COMMAND_STDOUT_NOT_FOUND",
    "COMMAND_STDERR_NOT_FOUND",
    "PATH_ESCAPE",
    "BOOT02_SHA_MISMATCH",
}


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _is_absolute_or_escape(rel: str) -> bool:
    pure = PurePosixPath(rel)
    return pure.is_absolute() or ".." in pure.parts


def artifact_integrity_errors(run_root: Path, envelope: dict) -> list[str]:
    """Stable-code integrity errors for envelope artifacts.

    Artifact paths must resolve from the RUN root (never the repository root,
    never absolute, never escaping). A path that exists only relative to the
    repository root is reported as ARTIFACT_NOT_RUN_RELATIVE — the exact R1
    defect class.
    """
    codes: list[str] = []
    run_root_resolved = run_root.resolve()
    for artifact in envelope.get("artifacts", []):
        rel = artifact.get("path", "")
        if PurePosixPath(rel).is_absolute():
            codes.append("ARTIFACT_NOT_RUN_RELATIVE")
            continue
        if ".." in PurePosixPath(rel).parts:
            codes.append("PATH_ESCAPE")
            continue
        target = (run_root / rel).resolve()
        if not target.is_relative_to(run_root_resolved):
            codes.append("PATH_ESCAPE")
            continue
        if not target.is_file():
            # Paths that resolve only from the repository root are the
            # recorded R1 failure mode; anything else is simply missing.
            if (ROOT / rel).is_file():
                codes.append("ARTIFACT_NOT_RUN_RELATIVE")
            else:
                codes.append("ARTIFACT_NOT_FOUND")
            continue
        data = target.read_bytes()
        if sha256_bytes(data) != artifact.get("sha256"):
            codes.append("ARTIFACT_HASH_MISMATCH")
        if len(data) != artifact.get("size_bytes"):
            codes.append("ARTIFACT_SIZE_MISMATCH")
    return codes


def command_integrity_errors(run_root: Path, envelope: dict) -> list[str]:
    """Stable-code integrity errors for command stdout/stderr references."""
    codes: list[str] = []
    run_root_resolved = run_root.resolve()
    for command in envelope.get("commands", []):
        for key, missing_code in (
            ("stdout_path", "COMMAND_STDOUT_NOT_FOUND"),
            ("stderr_path", "COMMAND_STDERR_NOT_FOUND"),
        ):
            rel = command.get(key, "")
            if _is_absolute_or_escape(rel):
                codes.append("PATH_ESCAPE")
                continue
            target = (run_root / rel).resolve()
            if not target.is_relative_to(run_root_resolved):
                codes.append("PATH_ESCAPE")
            elif not target.is_file():
                codes.append(missing_code)
    return codes


def boot02_chain_errors(run_root: Path, envelope: dict) -> list[str]:
    """BOOT-02 chain proofs must restate the full 40-char audit-chain SHAs.

    Only applies when a run actually references a BOOT-02-od-chain.txt file
    (introduced by the corrective rounds); legacy runs without a chain file
    are not penalized.
    """
    codes: list[str] = []
    candidate = envelope.get("candidate_sha", "")
    required = list(BOOT02_CHAIN_REQUIRED_SHAS)
    if candidate:
        required.append(candidate)
    for check in envelope.get("checks", []):
        if check.get("id") != "BOOT-02":
            continue
        for reference in check.get("evidence", []):
            rel = reference if isinstance(reference, str) else ""
            if _is_absolute_or_escape(rel):
                continue
            target = (run_root / rel).resolve()
            if target.name != "BOOT-02-od-chain.txt" or not target.is_file():
                continue
            if not target.is_relative_to(run_root.resolve()):
                continue
            text = target.read_text(encoding="utf-8", errors="replace")
            if any(sha not in text for sha in required):
                codes.append("BOOT02_SHA_MISMATCH")
    return codes


def run_integrity_errors(run_root: Path, envelope: dict) -> list[str]:
    return (
        artifact_integrity_errors(run_root, envelope)
        + command_integrity_errors(run_root, envelope)
        + boot02_chain_errors(run_root, envelope)
    )


def load_failed_evidence_registry(path: Path = FAILED_REGISTRY_PATH) -> dict[str, dict]:
    if not path.is_file():
        return {}
    data = json.loads(path.read_text(encoding="utf-8"))
    return {entry["envelope_path"]: entry for entry in data.get("failed_evidence", [])}


def classify_actual_run(
    registry_entry: dict | None,
    envelope_sha256: str,
    integrity_codes: list[str],
    other_errors: list[str],
) -> str:
    """Classify one actual evidence run: PASS / EXPECTED_REVIEW_FAIL / FAIL.

    Unregistered runs must be strictly clean. Registered (review-failed)
    runs are still fully validated; they may only be reported as
    EXPECTED_REVIEW_FAIL when the recorded envelope bytes still match and the
    actual error codes cover every registered expectation.
    """
    if registry_entry is None:
        return "FAIL" if (integrity_codes or other_errors) else "PASS"
    if envelope_sha256 != registry_entry.get("envelope_sha256"):
        return "FAIL"
    expected = set(registry_entry.get("expected_error_codes", []))
    if not expected <= set(integrity_codes):
        return "FAIL"
    return "EXPECTED_REVIEW_FAIL"


def errors_for(schema_name: str, fixture_name: str) -> list[str]:
    schema = load_json(SCHEMAS / schema_name)
    fixture = load_json(FIXTURES / fixture_name)
    validator = Draft202012Validator(schema, format_checker=FormatChecker())
    errors = [f"{list(error.path)}: {error.message}" for error in validator.iter_errors(fixture)]
    if schema_name == "evidence-envelope.schema.json":
        errors.extend(envelope_semantic_errors(fixture))
    elif schema_name == "phase0-manifest.schema.json":
        errors.extend(manifest_semantic_errors(fixture))
    elif schema_name == "phase0-gate.schema.json":
        errors.extend(gate_semantic_errors(fixture))
    return errors


def envelope_semantic_errors(obj: dict) -> list[str]:
    errors: list[str] = []
    try:
        start = datetime.fromisoformat(obj["started_at"].replace("Z", "+00:00"))
        finish = datetime.fromisoformat(obj["finished_at"].replace("Z", "+00:00"))
        if finish < start:
            errors.append("finished_at precedes started_at")
    except (KeyError, ValueError):
        pass
    required = [c for c in obj.get("checks", []) if c.get("class") == "REQUIRED"]
    if obj.get("status") == "PASS" and any(c.get("status") != "PASS" for c in required):
        errors.append("top-level PASS with a non-PASS REQUIRED check")
    return errors


def manifest_semantic_errors(obj: dict) -> list[str]:
    errors: list[str] = []
    required = [c for c in obj.get("checks", []) if c.get("class") == "REQUIRED"]
    if obj.get("verdict") == "PASS" and any(c.get("status") != "PASS" for c in required):
        errors.append("manifest PASS with a non-PASS REQUIRED check")
    check_ids = [c.get("id") for c in obj.get("checks", []) if c.get("id")]
    if len(check_ids) != len(set(check_ids)):
        errors.append("manifest contains duplicate check ids")
    if obj.get("poc") == "CAP" and not obj.get("capacity"):
        errors.append("CAP manifest lacks capacity")
    if obj.get("poc") in {"E", "C"} and obj.get("capacity") and obj["capacity"].get("status") != "NOT_APPLICABLE":
        errors.append("E/C manifest has non-NOT_APPLICABLE capacity")
    return errors


def gate_semantic_errors(obj: dict) -> list[str]:
    errors: list[str] = []
    required = obj.get("required_checks", {})
    if obj.get("verdict") == "PASS" and any(required.get(k, 0) > 0 for k in ("failed", "blocked", "not_run")):
        errors.append("gate PASS with failed/blocked/not_run checks")
    return errors


CASES = [
    ("evidence-envelope.schema.json", "valid-envelope.json", True),
    ("evidence-envelope.schema.json", "observational-info.json", True),
    ("evidence-envelope.schema.json", "invalid-evidence-version.json", False),
    ("evidence-envelope.schema.json", "invalid-sha.json", False),
    ("evidence-envelope.schema.json", "invalid-path.json", False),
    ("evidence-envelope.schema.json", "required-fail-top-pass.json", False),
    ("phase0-manifest.schema.json", "valid-manifest-d.json", True),
    ("phase0-manifest.schema.json", "invalid-cap-missing-capacity.json", False),
    ("phase0-manifest.schema.json", "invalid-e-full-capacity.json", False),
    ("phase0-manifest.schema.json", "valid-capacity-cap.json", True),
    # LOCAL-BOOT-01-R1: plan-like contract (Phase 0 §9.1) and per-field negatives
    ("phase0-manifest.schema.json", "valid-manifest-plan-like.json", True),
    ("phase0-manifest.schema.json", "invalid-manifest-missing-source-sha.json", False),
    ("phase0-manifest.schema.json", "invalid-manifest-empty-environment.json", False),
    ("phase0-manifest.schema.json", "invalid-manifest-missing-commands.json", False),
    ("phase0-manifest.schema.json", "invalid-manifest-empty-checks.json", False),
    ("phase0-manifest.schema.json", "invalid-manifest-check-missing-expected.json", False),
    ("phase0-manifest.schema.json", "invalid-manifest-check-missing-observed.json", False),
    ("phase0-manifest.schema.json", "invalid-manifest-check-missing-duration.json", False),
    ("phase0-manifest.schema.json", "invalid-manifest-missing-operator.json", False),
    ("phase0-manifest.schema.json", "invalid-manifest-missing-reviewer.json", False),
    # LOCAL-P0-D §9.6: duplicate check ids and REQUIRED-fail/PASS-verdict
    ("phase0-manifest.schema.json", "invalid-manifest-duplicate-check-ids.json", False),
    ("phase0-manifest.schema.json", "invalid-manifest-required-fail-verdict-pass.json", False),
    # LOCAL-BOOT-01-R1: gate summaries (Phase 0 §9.2) with a string dataset
    ("phase0-gate.schema.json", "valid-gate-not-run.json", True),
    ("phase0-gate.schema.json", "valid-gate-plan-like-string-dataset.json", True),
    ("phase0-gate.schema.json", "invalid-gate-wrong-total.json", False),
    ("phase0-gate.schema.json", "invalid-gate-blocked-pass.json", False),
    ("phase0-gate.schema.json", "invalid-gate-missing-observational.json", False),
    ("phase0-gate.schema.json", "invalid-gate-missing-out-of-scope.json", False),
    ("phase0-gate.schema.json", "invalid-gate-missing-exception-eligible.json", False),
]


def main() -> int:
    bad = 0
    for schema_name, fixture_name, expected_valid in CASES:
        errors = errors_for(schema_name, fixture_name)
        actual_valid = not errors
        if actual_valid != expected_valid:
            bad += 1
            print(f"FAIL: {fixture_name} expected valid={expected_valid}, errors={errors}")
        else:
            print(f"PASS: {fixture_name} valid={actual_valid}")

    registry = load_failed_evidence_registry()
    for run in sorted(RUNS.glob("**/evidence-envelope.json")):
        rel = str(run.relative_to(ROOT))
        obj = load_json(run)
        validator = Draft202012Validator(
            load_json(SCHEMAS / "evidence-envelope.schema.json"), format_checker=FormatChecker()
        )
        schema_errors = [e.message for e in validator.iter_errors(obj)]
        semantic_errors = envelope_semantic_errors(obj)
        integrity_codes = run_integrity_errors(run.parent, obj)
        verdict = classify_actual_run(
            registry.get(rel), sha256_bytes(run.read_bytes()), integrity_codes,
            schema_errors + semantic_errors,
        )
        detail = f"codes={sorted(set(integrity_codes))}" if integrity_codes else "clean"
        print(f"{verdict}: actual evidence {rel} ({detail})")
        if verdict == "FAIL":
            bad += 1

    # Registered failed evidence may legitimately be absent in a clean
    # checkout (runs are gitignored) — report, never fail, on absence.
    for rel in registry:
        if not (ROOT / rel).is_file():
            print(f"NOT_PRESENT: registered failed evidence absent in this checkout: {rel}")

    if bad:
        return 1
    print("PASS: all schema fixtures and actual evidence")
    return 0


if __name__ == "__main__":
    sys.exit(main())
