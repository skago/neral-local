"""Validate Local schemas and positive/negative fixtures."""
from __future__ import annotations

import json
import sys
from datetime import datetime
from pathlib import Path

from jsonschema import Draft202012Validator, FormatChecker

from tools.governance.common import ROOT, load_json

SCHEMAS = ROOT / "packages/contracts/schemas"
FIXTURES = ROOT / "tests/fixtures/evidence"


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

    actual_runs = sorted((ROOT / "docs/evidence/runs").glob("**/evidence-envelope.json"))
    for run in actual_runs:
        errors = envelope_semantic_errors(load_json(run))
        schema_errors = errors_for("evidence-envelope.schema.json", str(run.relative_to(FIXTURES))) if run.is_relative_to(FIXTURES) else []
        # Actual evidence is validated by its own schema validator below.
        validator = Draft202012Validator(
            load_json(SCHEMAS / "evidence-envelope.schema.json"), format_checker=FormatChecker()
        )
        schema_errors = [e.message for e in validator.iter_errors(load_json(run))]
        if schema_errors or errors:
            bad += 1
            print(f"FAIL: actual evidence {run}: {schema_errors + errors}")
        else:
            print(f"PASS: actual evidence {run}")

    if bad:
        return 1
    print("PASS: all schema fixtures and actual evidence")
    return 0


if __name__ == "__main__":
    sys.exit(main())
