#!/usr/bin/env python3
"""LOCAL-P0-A evidence builder (M6 groundwork, POC-only).

Consumes a run-local `results.json` and writes `manifest.json` plus
`evidence-index.json` with artifact hashes/sizes. It only computes PASS when
every REQUIRED check is PASS and A-16 is PASS or approved WAIVED; the result is
then re-validated with evidence_runner.py.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import evidence_runner  # noqa: E402

ALL_CHECKS = evidence_runner.ALL_CHECKS
REQUIRED = evidence_runner.REQUIRED


def sha256(path: Path) -> str:
    return evidence_runner.sha256(path)


def candidate_sha() -> str:
    return subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True, capture_output=True, check=True).stdout.strip()


def build(run_dir: Path) -> list[str]:
    results_path = run_dir / "results.json"
    if not results_path.is_file():
        return ["results.json missing"]
    data = json.loads(results_path.read_text())
    run_id = data.get("run_id")
    checks = data.get("checks", [])
    ids = [c.get("id") for c in checks]
    errors: list[str] = []
    if len(ids) != len(set(ids)):
        errors.append("duplicate check id in results")
    if set(ids) != set(ALL_CHECKS):
        errors.append(f"results inventory mismatch: missing={sorted(set(ALL_CHECKS)-set(ids))} extra={sorted(set(ids)-set(ALL_CHECKS))}")
    if not run_id:
        errors.append("run_id missing")

    manifest_checks = []
    index_checks = []
    verdict = "PASS"
    for check in checks:
        cid = check.get("id")
        status = check.get("status")
        artifacts = []
        for rel in check.get("artifacts", []):
            path = run_dir / rel
            if not path.is_file():
                errors.append(f"{cid} artifact missing: {rel}")
                continue
            artifacts.append({"path": rel, "sha256": sha256(path), "size": path.stat().st_size})
        subs = check.get("mandatory_subcases", [])
        if not subs:
            errors.append(f"{cid} has no mandatory_subcases")
        manifest_checks.append({
            "id": cid,
            "class": "EXCEPTION_ELIGIBLE" if cid == "A-16" else "REQUIRED",
            "status": status,
            "expected": check.get("expected", ""),
            "observed": check.get("observed", ""),
            "evidence": [a["path"] for a in artifacts],
        })
        index_checks.append({
            "id": cid,
            "class": "EXCEPTION_ELIGIBLE" if cid == "A-16" else "REQUIRED",
            "status": status,
            "artifacts": artifacts,
            "mandatory_subcases": subs,
        })
        if cid in REQUIRED and status != "PASS":
            verdict = "FAIL" if verdict != "FAIL" else verdict
        if cid == "A-16" and status not in {"PASS", "WAIVED"}:
            verdict = "FAIL"

    manifest = {
        "manifest_schema_version": 1,
        "evidence_schema_version": 1,
        "poc": "A",
        "run_id": run_id,
        "candidate_sha": candidate_sha(),
        "checks": manifest_checks,
        "verdict": verdict if not errors else "FAIL",
    }
    index = {
        "index_schema_version": 1,
        "run_id": run_id,
        "candidate_sha": manifest["candidate_sha"],
        "checks": index_checks,
    }
    (run_dir / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    (run_dir / "evidence-index.json").write_text(json.dumps(index, indent=2) + "\n")
    errors.extend(evidence_runner.validate(run_dir))
    return errors


def self_test() -> int:
    tmp = Path(tempfile.mkdtemp(prefix="a-evidence-build-"))
    try:
        (tmp / "artifact.txt").write_text("evidence\n")
        sub = [{"name": "shape", "status": "PASS", "expected": "ok", "observed": "ok"}]
        checks = [{
            "id": cid,
            "status": "PASS",
            "expected": "ok",
            "observed": "ok",
            "artifacts": ["artifact.txt"],
            "mandatory_subcases": sub,
        } for cid in ALL_CHECKS]
        (tmp / "results.json").write_text(json.dumps({"run_id": "selftest", "checks": checks}))
        errors = build(tmp)
        if errors:
            print("SELF-TEST FAIL:", errors)
            return 1
        print("SELF-TEST PASS: builder produced a validated evidence run")
        return 0
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def main() -> int:
    parser = argparse.ArgumentParser()
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--run", type=Path)
    group.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    if args.self_test:
        return self_test()
    errors = build(args.run)
    if errors:
        for error in errors:
            print(f"FAIL: {error}")
        return 1
    print("PASS: evidence manifest/index built and validated")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
