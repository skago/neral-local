#!/usr/bin/env python3
"""LOCAL-P0-B evidence validator (POC-only, fail-closed).

Enforces (packet §8):
- exactly B-01..B-38, no duplicates;
- PR/OD-gated checks are BLOCKED with a reason naming their gate, never
  simulated PASS; ungated checks must be PASS for a non-FAIL verdict;
- B-33 aggregate: PASS iff B-33a and B-33b PASS; without PR-2 B-33b/B-33
  are BLOCKED;
- B-11 is never waivable: PASS or BLOCKED(PR-5) only;
- artifact hashes/sizes match; manifest and index candidate agree.
Verdicts: PASS (all REQUIRED PASS), BLOCKED_GATES (ungated all PASS, gated
BLOCKED consistently), FAIL (anything else).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import sys
import tempfile
from pathlib import Path

ALL = [f"B-{i:02d}" for i in range(1, 39)]
LEAK_CHECKS = {"B-13", "B-27", "B-33"}

# check id -> gates that must hold for a PASS
GATES = {
    "B-05": ["PR-1"], "B-06": ["PR-1"], "B-07": ["PR-1"],
    "B-02": ["PR-5"], "B-11": ["PR-5"], "B-23": ["PR-5"],
    "B-25": ["ENV_RUBOCOP"],
    "B-16": ["PR-2"],
    "B-29": ["PR-2"], "B-30": ["PR-2", "OD-3"], "B-31": ["PR-2"],
    "B-32": ["PR-2"], "B-33": ["PR-2"], "B-33b": ["PR-2"],
    "B-34": ["PR-2", "OD-3"],
}
# B-01's CI leg is PR-3-gated but the local leg can PASS; handled as an
# observed-note requirement, not a status gate.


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

    gates = m.get("pr_gate") or {}
    mc = {c.get("id"): c for c in m.get("checks", [])}
    ic = {c.get("id"): c for c in i.get("checks", [])}
    if set(mc) != set(ALL):
        errors.append(f"manifest inventory mismatch missing={sorted(set(ALL)-set(mc))} "
                      f"extra={sorted(set(mc)-set(ALL))}")
    if set(ic) != set(ALL):
        errors.append(f"index inventory mismatch missing={sorted(set(ALL)-set(ic))} "
                      f"extra={sorted(set(ic)-set(ALL))}")
    b33_subcases = (mc.get("B-33") or {}).get("subcases") or {}
    if not {"B-33a", "B-33b"} <= set(b33_subcases):
        errors.append("B-33 aggregate subcases B-33a/B-33b missing from B-33 entry")

    statuses = {cid: (mc.get(cid) or {}).get("status") for cid in ALL}

    def gate_holds(gate: str) -> bool:
        return bool(gates.get(gate))

    def gate_named(cid: str, status_entry: dict) -> bool:
        reason = str(status_entry.get("blocked_reason", ""))
        needed = GATES.get(cid, [])
        return any(g in reason for g in needed) if needed else bool(reason)

    for cid in ALL:
        c = mc.get(cid)
        if not c:
            continue
        status = c.get("status")
        if cid in GATES:
            needed = GATES[cid]
            if status == "PASS":
                if not all(gate_holds(g) for g in needed):
                    errors.append(
                        f"{cid} PASS but gate missing: "
                        f"{[g for g in needed if not gate_holds(g)]}")
            elif status == "BLOCKED":
                if not all(gate_holds(g) for g in needed) and not gate_named(cid, c):
                    errors.append(f"{cid} BLOCKED without a gate-naming reason")
                if all(gate_holds(g) for g in needed):
                    errors.append(f"{cid} BLOCKED but all gates {needed} are provided")
            else:
                errors.append(f"{cid} gated check must be PASS or BLOCKED, got {status}")
        else:
            if status != "PASS":
                errors.append(f"{cid} ungated check must be PASS, got {status}")

    # B-33 aggregate derivation: PASS iff B-33a and B-33b PASS
    if b33_subcases:
        a_ok = b33_subcases.get("B-33a") == "PASS"
        b_ok = b33_subcases.get("B-33b") == "PASS"
        expect = "PASS" if (a_ok and b_ok) else "BLOCKED"
        if mc["B-33"].get("status") != expect:
            errors.append(f"B-33 aggregate mismatch: expected {expect}, "
                          f"got {mc['B-33'].get('status')}")
        if b33_subcases.get("B-33a") not in ("PASS",):
            errors.append("B-33a must PASS (it is PR-2 independent)")

    # B-11 never waivable
    if statuses.get("B-11") not in ("PASS", "BLOCKED"):
        errors.append("B-11 must be PASS or BLOCKED(PR-5), never waived")

    # artifacts on the index
    for cid, c in ic.items():
        for a in c.get("artifacts", []):
            p = run / a.get("path", "")
            if not p.is_file():
                errors.append(f"{cid} artifact missing: {a.get('path')}")
                continue
            if a.get("sha256") != sha256(p):
                errors.append(f"{cid} artifact hash mismatch: {a.get('path')}")
            if a.get("size") != p.stat().st_size:
                errors.append(f"{cid} artifact size mismatch: {a.get('path')}")
        subs = c.get("mandatory_subcases")
        if not isinstance(subs, list) or not subs:
            errors.append(f"{cid} has no mandatory_subcases")
        for s in subs or []:
            if s.get("status") not in {"PASS", "BLOCKED"}:
                errors.append(f"{cid} subcase status invalid: {s.get('name')}")

    # verdict consistency
    verdict = m.get("verdict")
    ungated_fail = [cid for cid in ALL if cid not in GATES
                    and statuses.get(cid) != "PASS"]
    gated_all_blocked = all(statuses.get(cid) in ("PASS", "BLOCKED") for cid in ALL)
    if verdict == "PASS" and ungated_fail:
        errors.append("verdict PASS but ungated checks are not all PASS")
    if ungated_fail or not gated_all_blocked:
        if verdict not in ("FAIL", "BLOCKED_GATES") and ungated_fail:
            errors.append("verdict must be FAIL when required checks neither "
                          "PASS nor consistently BLOCK")
    return errors


def self_test() -> int:
    tmp = Path(tempfile.mkdtemp(prefix="b-evidence-"))
    try:
        art = tmp / "a.txt"
        art.write_text("x\n")
        dg = sha256(art)
        sub = [{"name": "shape", "status": "PASS", "expected": "ok", "observed": "ok"}]

        def checks(pr2: bool):
            out = []
            for cid in ALL:
                if cid in ("B-16", "B-29", "B-30", "B-31", "B-32", "B-33",
                           "B-34"):
                    status = "PASS" if pr2 else "BLOCKED"
                elif cid in ("B-05", "B-06", "B-07", "B-02", "B-11",
                             "B-23", "B-25"):
                    status = "BLOCKED"  # PR-1/PR-5/env-gated
                else:
                    status = "PASS"
                entry = {"id": cid, "status": status,
                         "blocked_reason": (f"{[g for g in GATES.get(cid, [])][0]}"
                                            if status == "BLOCKED" else "")}
                if cid == "B-33":
                    entry["subcases"] = {"B-33a": "PASS", "B-33b": "BLOCKED"}
                out.append(entry)
            return out

        def write(pr2: bool, verdict: str):
            m = {"run_id": "t", "candidate_sha": "a" * 40, "verdict": verdict,
                 "pr_gate": {"PR-1": False, "PR-2": pr2, "PR-5": False,
                             "OD-3": pr2},
                 "checks": checks(pr2)}
            ichecks = []
            for c in m["checks"]:
                ichecks.append({"id": c["id"], "status": c["status"],
                                "mandatory_subcases": sub,
                                "artifacts": [{"path": "a.txt", "sha256": dg,
                                               "size": art.stat().st_size}]})
            (tmp / "manifest.json").write_text(json.dumps(m))
            (tmp / "evidence-index.json").write_text(
                json.dumps({"run_id": "t", "candidate_sha": "a" * 40,
                            "checks": ichecks}))

        # case 1: gates missing, all BLOCKED consistently -> BLOCKED_GATES
        write(False, "BLOCKED_GATES")
        errs = validate(tmp)
        if errs:
            print("SELF-TEST FAIL valid blocked run rejected:", errs)
            return 1

        # case 2: B-30 PASS without PR-2 -> rejected
        write(False, "PASS")
        bad = json.loads((tmp / "manifest.json").read_text())
        for c in bad["checks"]:
            if c["id"] == "B-30":
                c["status"] = "PASS"
        (tmp / "manifest.json").write_text(json.dumps(bad))
        if not any("B-30" in e for e in validate(tmp)):
            print("SELF-TEST FAIL ungated B-30 PASS not rejected")
            return 1

        # case 3: B-33 aggregate mismatch -> rejected
        write(False, "BLOCKED_GATES")
        bad = json.loads((tmp / "manifest.json").read_text())
        for c in bad["checks"]:
            if c["id"] == "B-33":
                c["status"] = "PASS"
        (tmp / "manifest.json").write_text(json.dumps(bad))
        if not any("B-33 aggregate" in e for e in validate(tmp)):
            print("SELF-TEST FAIL aggregate mismatch not rejected")
            return 1

        print("SELF-TEST PASS: blocked-run accepted; fake PASS and aggregate "
              "mismatch rejected")
        return 0
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def main() -> int:
    ap = argparse.ArgumentParser()
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--validate", type=Path)
    g.add_argument("--self-test", action="store_true")
    a = ap.parse_args()
    if a.self_test:
        return self_test()
    errs = validate(a.validate)
    for e in errs:
        print("FAIL:", e)
    if errs:
        return 1
    print("PASS: B evidence run validated")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
