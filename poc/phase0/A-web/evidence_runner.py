#!/usr/bin/env python3
"""LOCAL-P0-A evidence validator (M6 groundwork, POC-only).

Validates a final A evidence run. It is intentionally conservative: missing
checks, non-PASS REQUIRED checks, missing subcases, missing artifacts, hash
mismatches, or an unapproved A-16 waiver all fail closed.

Usage:
  python poc/phase0/A-web/evidence_runner.py --validate <run-dir>
  python poc/phase0/A-web/evidence_runner.py --inventory
  python poc/phase0/A-web/evidence_runner.py --self-test
"""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
ALL_CHECKS = [
    "A-01", "A-02", "A-03", "A-04", "A-05", "A-06", "A-07", "A-08",
    "A-09", "A-10", "A-11", "A-12", "A-13", "A-14",
    "A-15a", "A-15b", "A-15c", "A-15d", "A-15e", "A-15f", "A-15g", "A-15h",
    "A-16", "A-17", "A-18",
]
REQUIRED = [c for c in ALL_CHECKS if c != "A-16"]


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def fail(errors: list[str], message: str) -> None:
    errors.append(message)


def validate(run_dir: Path) -> list[str]:
    errors: list[str] = []
    manifest_path = run_dir / "manifest.json"
    index_path = run_dir / "evidence-index.json"
    if not manifest_path.is_file() or not index_path.is_file():
        return ["manifest.json or evidence-index.json missing"]
    manifest = json.loads(manifest_path.read_text())
    index = json.loads(index_path.read_text())

    candidate = manifest.get("candidate_sha")
    if not isinstance(candidate, str) or len(candidate) != 40:
        fail(errors, "manifest candidate_sha invalid")
    if index.get("candidate_sha") != candidate:
        fail(errors, "index candidate_sha does not match manifest")
    if manifest.get("run_id") != index.get("run_id"):
        fail(errors, "run_id mismatch between manifest and index")

    mchecks = {c.get("id"): c for c in manifest.get("checks", [])}
    ichecks = {c.get("id"): c for c in index.get("checks", [])}
    if len(mchecks) != len(manifest.get("checks", [])):
        fail(errors, "duplicate check id in manifest")
    if len(ichecks) != len(index.get("checks", [])):
        fail(errors, "duplicate check id in index")
    if set(mchecks) != set(ALL_CHECKS):
        fail(errors, f"manifest check inventory mismatch: missing={sorted(set(ALL_CHECKS)-set(mchecks))} extra={sorted(set(mchecks)-set(ALL_CHECKS))}")
    if set(ichecks) != set(ALL_CHECKS):
        fail(errors, f"index check inventory mismatch: missing={sorted(set(ALL_CHECKS)-set(ichecks))} extra={sorted(set(ichecks)-set(ALL_CHECKS))}")

    for cid in REQUIRED:
        check = mchecks.get(cid)
        if not check or check.get("status") != "PASS":
            fail(errors, f"{cid} is not PASS")
    a16 = mchecks.get("A-16")
    if a16:
        status = a16.get("status")
        if status == "WAIVED":
            waiver = run_dir / "owner-waiver.json"
            try:
                approved = json.loads(waiver.read_text()).get("approved") is True
            except (OSError, json.JSONDecodeError):
                approved = False
            if not approved:
                fail(errors, "A-16 WAIVED without owner-waiver.json approved=true")
        elif status != "PASS":
            fail(errors, f"A-16 must be PASS or approved WAIVED, got {status}")

    for cid, check in ichecks.items():
        subs = check.get("mandatory_subcases")
        if not isinstance(subs, list) or not subs:
            fail(errors, f"{cid} has no mandatory_subcases")
        for sub in subs or []:
            if sub.get("status") != "PASS":
                fail(errors, f"{cid} subcase not PASS: {sub.get('name')}")
        for art in check.get("artifacts", []):
            path = run_dir / art.get("path", "")
            if not path.is_file():
                fail(errors, f"{cid} artifact missing: {art.get('path')}")
                continue
            if art.get("sha256") != sha256(path):
                fail(errors, f"{cid} artifact hash mismatch: {art.get('path')}")
            if art.get("size") != path.stat().st_size:
                fail(errors, f"{cid} artifact size mismatch: {art.get('path')}")

    for check in manifest.get("checks", []):
        for rel in check.get("evidence", []):
            if not (run_dir / rel).is_file():
                fail(errors, f"{check.get('id')} manifest evidence missing: {rel}")

    if errors:
        return errors
    if manifest.get("verdict") != "PASS":
        fail(errors, f"manifest verdict is not PASS: {manifest.get('verdict')}")
    return errors


def self_test() -> int:
    tmp = Path(tempfile.mkdtemp(prefix="a-evidence-selftest-"))
    try:
        artifact = tmp / "artifact.txt"
        artifact.write_text("evidence\n")
        digest = sha256(artifact)
        sub = [{"name": "shape", "status": "PASS", "expected": "ok", "observed": "ok"}]
        checks = []
        for cid in ALL_CHECKS:
            checks.append({
                "id": cid,
                "class": "EXCEPTION_ELIGIBLE" if cid == "A-16" else "REQUIRED",
                "status": "PASS",
                "expected": "ok",
                "observed": "ok",
                "evidence": ["artifact.txt"],
            })
        index_checks = []
        for cid in ALL_CHECKS:
            index_checks.append({
                "id": cid,
                "class": "EXCEPTION_ELIGIBLE" if cid == "A-16" else "REQUIRED",
                "status": "PASS",
                "artifacts": [{"path": "artifact.txt", "sha256": digest, "size": artifact.stat().st_size}],
                "mandatory_subcases": sub,
            })
        candidate = "a" * 40
        (tmp / "manifest.json").write_text(json.dumps({
            "manifest_schema_version": 1, "run_id": "test", "candidate_sha": candidate,
            "checks": checks, "verdict": "PASS",
        }))
        (tmp / "evidence-index.json").write_text(json.dumps({
            "index_schema_version": 1, "run_id": "test", "candidate_sha": candidate,
            "checks": index_checks,
        }))
        valid = validate(tmp)
        if valid:
            print("SELF-TEST FAIL: valid fixture rejected:", valid)
            return 1
        # Remove one REQUIRED check -> must fail closed.
        broken = json.loads((tmp / "manifest.json").read_text())
        broken["checks"] = [c for c in broken["checks"] if c["id"] != "A-12"]
        (tmp / "manifest.json").write_text(json.dumps(broken))
        invalid = validate(tmp)
        if not any("A-12" in e for e in invalid):
            print("SELF-TEST FAIL: missing A-12 was not rejected:", invalid)
            return 1
        print("SELF-TEST PASS: valid fixture accepted; missing A-12 rejected")
        return 0
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def main() -> int:
    parser = argparse.ArgumentParser()
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--validate", type=Path)
    group.add_argument("--inventory", action="store_true")
    group.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    if args.inventory:
        print(json.dumps({"all": ALL_CHECKS, "required": REQUIRED, "exception": ["A-16"]}, indent=2))
        return 0
    if args.self_test:
        return self_test()
    errors = validate(args.validate)
    if errors:
        for error in errors:
            print(f"FAIL: {error}")
        return 1
    print("PASS: A evidence run validated")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
