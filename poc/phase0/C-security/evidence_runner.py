#!/usr/bin/env python3
"""LOCAL-P0-C evidence validator (POC-only, fail-closed).

C-01..C-40: 38 REQUIRED, C-38/C-39 OUT_OF_SCOPE_ASSERTION (DISCLOSED).
C-08/C-40 must have zero leak hits.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import sys
import tempfile
from pathlib import Path

ALL = [f"C-{i:02d}" for i in range(1, 41)]
OUT_OF_SCOPE = {"C-38", "C-39"}
REQUIRED = [c for c in ALL if c not in OUT_OF_SCOPE]
LEAK_CHECKS = {"C-08", "C-40"}


def sha256(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def validate(run: Path) -> list[str]:
    errors: list[str] = []
    mp, ip = run / "manifest.json", run / "evidence-index.json"
    if not mp.is_file() or not ip.is_file():
        return ["manifest.json or evidence-index.json missing"]
    m, i = json.loads(mp.read_text()), json.loads(ip.read_text())
    cand = m.get("candidate_sha")
    if not isinstance(cand, str) or len(cand) != 40:
        errors.append("invalid candidate_sha")
    if i.get("candidate_sha") != cand:
        errors.append("index candidate_sha mismatch")
    if m.get("run_id") != i.get("run_id"):
        errors.append("run_id mismatch")
    mc = {c.get("id"): c for c in m.get("checks", [])}
    ic = {c.get("id"): c for c in i.get("checks", [])}
    if set(mc) != set(ALL):
        errors.append(f"manifest inventory mismatch missing={sorted(set(ALL)-set(mc))} extra={sorted(set(mc)-set(ALL))}")
    if set(ic) != set(ALL):
        errors.append(f"index inventory mismatch missing={sorted(set(ALL)-set(ic))} extra={sorted(set(ic)-set(ALL))}")
    for cid in REQUIRED:
        c = mc.get(cid)
        if not c or c.get("status") != "PASS":
            errors.append(f"{cid} is not PASS")
    for cid in OUT_OF_SCOPE:
        c = mc.get(cid)
        if not c or c.get("status") != "DISCLOSED":
            errors.append(f"{cid} must be DISCLOSED, not PASS")
    for cid, c in ic.items():
        subs = c.get("mandatory_subcases")
        if not isinstance(subs, list) or not subs:
            errors.append(f"{cid} has no mandatory_subcases")
        for s in subs or []:
            if s.get("status") not in {"PASS", "DISCLOSED"}:
                errors.append(f"{cid} subcase not PASS/DISCLOSED: {s.get('name')}")
        for a in c.get("artifacts", []):
            p = run / a.get("path", "")
            if not p.is_file():
                errors.append(f"{cid} artifact missing: {a.get('path')}")
                continue
            if a.get("sha256") != sha256(p):
                errors.append(f"{cid} artifact hash mismatch: {a.get('path')}")
            if a.get("size") != p.stat().st_size:
                errors.append(f"{cid} artifact size mismatch: {a.get('path')}")
        if cid in LEAK_CHECKS and c.get("leak_hits") != 0:
            errors.append(f"{cid} leak_hits must be 0")
    if m.get("verdict") != "PASS":
        errors.append("manifest verdict is not PASS")
    return errors


def self_test() -> int:
    tmp = Path(tempfile.mkdtemp(prefix="c-evidence-"))
    try:
        art = tmp / "a.txt"; art.write_text("x\n"); dg = sha256(art)
        sub = [{"name": "shape", "status": "PASS", "expected": "ok", "observed": "ok"}]
        mchecks, ichecks = [], []
        for cid in ALL:
            status = "DISCLOSED" if cid in OUT_OF_SCOPE else "PASS"
            mchecks.append({"id": cid, "status": status, "evidence": ["a.txt"]})
            ichecks.append({"id": cid, "status": status, "mandatory_subcases": sub,
                            "artifacts": [{"path": "a.txt", "sha256": dg, "size": art.stat().st_size}],
                            "leak_hits": 0})
        cand = "a" * 40
        (tmp / "manifest.json").write_text(json.dumps({"run_id": "t", "candidate_sha": cand, "checks": mchecks, "verdict": "PASS"}))
        (tmp / "evidence-index.json").write_text(json.dumps({"run_id": "t", "candidate_sha": cand, "checks": ichecks}))
        if validate(tmp):
            print("SELF-TEST FAIL valid rejected", validate(tmp)); return 1
        bad = json.loads((tmp / "evidence-index.json").read_text())
        for c in bad["checks"]:
            if c["id"] == "C-08": c["leak_hits"] = 1
        (tmp / "evidence-index.json").write_text(json.dumps(bad))
        if not any("C-08" in e for e in validate(tmp)):
            print("SELF-TEST FAIL leak not rejected"); return 1
        print("SELF-TEST PASS: valid accepted; C-08 leak rejected")
        return 0
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def main() -> int:
    ap = argparse.ArgumentParser()
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--validate", type=Path)
    g.add_argument("--inventory", action="store_true")
    g.add_argument("--self-test", action="store_true")
    a = ap.parse_args()
    if a.inventory:
        print(json.dumps({"all": ALL, "required": REQUIRED, "out_of_scope": sorted(OUT_OF_SCOPE)}, indent=2)); return 0
    if a.self_test:
        return self_test()
    errs = validate(a.validate)
    for e in errs: print("FAIL:", e)
    if errs: return 1
    print("PASS: C evidence run validated"); return 0


if __name__ == "__main__":
    raise SystemExit(main())
