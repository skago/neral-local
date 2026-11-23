#!/usr/bin/env python3
"""LOCAL-P0-B evidence validator (POC-only, fail-closed).

Enforces (packet §8, as amended by OD-P0-B-LOCAL-01):
- exactly B-01..B-38, no duplicates;
- PR/OD-gated checks are BLOCKED with a reason naming their gate, never
  simulated PASS; ungated checks must be PASS for a non-FAIL verdict;
- OD-P0-B-LOCAL-01 (2026-11-23) makes DEFERRED a first-class status for
  the local self-use scope: signing/notarization/Gatekeeper (PR-1:
  B-05/B-06/B-07), clean-Mac protocol (PR-5: B-02/B-11/B-23), the CI leg
  of B-01 (PR-3), and formula style/audit (B-25). A deferred check is
  never PASS and never simulated: it must carry a machine-checkable
  deferred_reason naming OD-P0-B-LOCAL-01 and its gate, and the manifest
  must carry od_reference=OD-P0-B-LOCAL-01. Checks outside that set stay
  honest (BLOCKED with reasons) even in a local self-use run;
- B-33 aggregate: PASS iff B-33a and B-33b PASS; without PR-2 B-33b/B-33
  are BLOCKED;
- B-11 is never waivable: PASS, BLOCKED(PR-5), or DEFERRED with an
  OD-P0-B-LOCAL-01+PR-5 reason only;
- artifact hashes/sizes match; manifest and index candidate agree.
Verdicts: PASS (all REQUIRED PASS, nothing deferred — the later milestone
shape), LOCAL_SELF_USE_PASS (everything PASS or DEFERRED under
OD-P0-B-LOCAL-01; no BLOCKED), BLOCKED_GATES (gated checks BLOCKED
consistently), FAIL (anything else).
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

# OD-P0-B-LOCAL-01 (Owner, 2026-11-23): local self-use deferrals. A check
# in this set reports DEFERRED (never PASS/simulated, never a waiver) with
# a deferred_reason naming the OD and the gate; it moves to the later
# milestone node and does not block the LOCAL_SELF_USE_PASS verdict.
OD_LOCAL = "OD-P0-B-LOCAL-01"
DEFERRED_GATES = {
    "B-05": "PR-1", "B-06": "PR-1", "B-07": "PR-1",   # PR-1 group
    "B-02": "PR-5", "B-11": "PR-5", "B-23": "PR-5",   # PR-5 group
    "B-25": "ENV_RUBOCOP",                            # formula style/audit
}
# B-01 carries the PR-3 CI-leg deferral as an exact observed note.
B01_CI_NOTE = "CI leg DEFERRED (OD-P0-B-LOCAL-01, PR-3)"
VALID_SUBCASE_STATUSES = {"PASS", "BLOCKED", "DEFERRED"}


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

    local_self_use = m.get("od_reference") == OD_LOCAL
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
            gates_ok = all(gate_holds(g) for g in needed)
            if status == "DEFERRED":
                if not local_self_use:
                    errors.append(f"{cid} DEFERRED requires manifest "
                                  f"od_reference={OD_LOCAL}")
                elif cid not in DEFERRED_GATES:
                    errors.append(f"{cid} DEFERRED but outside the {OD_LOCAL} "
                                  f"deferred set {sorted(DEFERRED_GATES)}")
                else:
                    gate = DEFERRED_GATES[cid]
                    if gate_holds(gate):
                        errors.append(f"{cid} DEFERRED but gate {gate} is provided")
                    reason = str(c.get("deferred_reason", ""))
                    if OD_LOCAL not in reason or gate not in reason:
                        errors.append(f"{cid} DEFERRED reason must name "
                                      f"{OD_LOCAL} and {gate}, got {reason!r}")
            elif status == "PASS":
                if not gates_ok:
                    errors.append(
                        f"{cid} PASS but gate missing: "
                        f"{[g for g in needed if not gate_holds(g)]}")
            elif status == "BLOCKED":
                if gates_ok:
                    errors.append(f"{cid} BLOCKED but all gates {needed} are provided")
                elif not gate_named(cid, c):
                    errors.append(f"{cid} BLOCKED without a gate-naming reason")
                elif cid in DEFERRED_GATES and local_self_use:
                    errors.append(f"{cid} BLOCKED in a {OD_LOCAL} run; the "
                                  f"directive defers it (use DEFERRED)")
            else:
                errors.append(f"{cid} gated check must be PASS, BLOCKED, or "
                              f"DEFERRED, got {status}")
        else:
            if status != "PASS":
                errors.append(f"{cid} ungated check must be PASS, got {status}")

    # B-01: the CI leg rides an exact observed note when PR-3 is deferred
    if local_self_use and not gate_holds("PR-3"):
        observed = str((mc.get("B-01") or {}).get("observed", ""))
        if B01_CI_NOTE not in observed:
            errors.append(f"B-01 must disclose the deferred CI leg with the "
                          f"exact note {B01_CI_NOTE!r}")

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

    # B-11 never waivable: DEFERRED is an OD-scoped deferral, not a waiver
    if statuses.get("B-11") not in ("PASS", "BLOCKED", "DEFERRED"):
        errors.append("B-11 must be PASS or BLOCKED(PR-5), never waived")
    if statuses.get("B-11") == "DEFERRED":
        reason = str((mc.get("B-11") or {}).get("deferred_reason", ""))
        if OD_LOCAL not in reason or "PR-5" not in reason:
            errors.append(f"B-11 DEFERRED requires an {OD_LOCAL}+PR-5 "
                          f"machine-checkable reason")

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
            if s.get("status") not in VALID_SUBCASE_STATUSES:
                errors.append(f"{cid} subcase status invalid: {s.get('name')}")

    # verdict consistency
    verdict = m.get("verdict")
    ungated_fail = [cid for cid in ALL if cid not in GATES
                    and statuses.get(cid) != "PASS"]
    # note: GATES also carries the B-33b subcase id, which is not a
    # top-level inventory check; iterate the inventory, not GATES.
    gated_bad = [cid for cid in ALL if cid in GATES
                 and statuses.get(cid) not in ("PASS", "BLOCKED", "DEFERRED")]
    blocked = [cid for cid in ALL if statuses.get(cid) == "BLOCKED"]
    deferred = [cid for cid in ALL if statuses.get(cid) == "DEFERRED"]
    if ungated_fail or gated_bad:
        errors.append("verdict inconsistent: required checks are neither PASS "
                      "nor consistently BLOCKED/DEFERRED")
    if verdict not in ("PASS", "LOCAL_SELF_USE_PASS", "BLOCKED_GATES", "FAIL"):
        errors.append(f"unknown verdict: {verdict}")
    if verdict == "PASS" and (ungated_fail or gated_bad or blocked or deferred):
        errors.append("verdict PASS requires every check PASS (no BLOCKED, "
                      "no DEFERRED)")
    if verdict == "LOCAL_SELF_USE_PASS":
        if not local_self_use:
            errors.append(f"LOCAL_SELF_USE_PASS requires od_reference={OD_LOCAL}")
        if blocked:
            errors.append(f"LOCAL_SELF_USE_PASS with BLOCKED checks {blocked}; "
                          f"non-deferred gates must be provided or deferred "
                          f"by the OD")
        if not deferred:
            errors.append("LOCAL_SELF_USE_PASS without DEFERRED checks")
    return errors


def self_test() -> int:
    tmp = Path(tempfile.mkdtemp(prefix="b-evidence-"))
    try:
        art = tmp / "a.txt"
        art.write_text("x\n")
        dg = sha256(art)
        sub = [{"name": "shape", "status": "PASS", "expected": "ok", "observed": "ok"}]

        def checks(pr2: bool, defer: bool):
            out = []
            for cid in ALL:
                if cid in ("B-16", "B-29", "B-30", "B-31", "B-32", "B-33",
                           "B-34"):
                    status = "PASS" if pr2 else "BLOCKED"
                elif defer and cid in DEFERRED_GATES:
                    status = "DEFERRED"
                elif defer and cid in ("B-05", "B-06", "B-07", "B-02",
                                       "B-11", "B-23", "B-25"):
                    status = "DEFERRED"
                elif not defer and cid in ("B-05", "B-06", "B-07", "B-02",
                                           "B-11", "B-23", "B-25"):
                    status = "BLOCKED"  # PR-1/PR-5/env-gated
                else:
                    status = "PASS"
                entry = {"id": cid, "status": status,
                         "blocked_reason": (f"{[g for g in GATES.get(cid, [])][0]}"
                                            if status == "BLOCKED" else ""),
                         "observed": ""}
                if status == "DEFERRED":
                    entry["blocked_reason"] = DEFERRED_GATES[cid]
                    entry["deferred_reason"] = (f"{OD_LOCAL} defers this check "
                                               f"({DEFERRED_GATES[cid]}) to the "
                                               f"later milestone node")
                if cid == "B-33":
                    entry["subcases"] = {"B-33a": "PASS",
                                         "B-33b": "PASS" if pr2 else "BLOCKED"}
                if cid == "B-01" and defer:
                    entry["observed"] = f"local arm64 build ok; {B01_CI_NOTE}"
                out.append(entry)
            return out

        def write(pr2: bool, verdict: str, defer: bool = False,
                  od_ref: str | None = None, mutate=None):
            manifest_od = od_ref if od_ref is not None else (
                OD_LOCAL if defer else None)
            m = {"run_id": "t", "candidate_sha": "a" * 40, "verdict": verdict,
                 "pr_gate": {"PR-1": False, "PR-2": pr2, "PR-5": False,
                             "PR-3": False, "OD-3": pr2},
                 "checks": checks(pr2, defer)}
            if manifest_od:
                m["od_reference"] = manifest_od
            if mutate:
                mutate(m)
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

        def fake_b30(m):
            for c in m["checks"]:
                if c["id"] == "B-30":
                    c["status"] = "PASS"
        write(False, "PASS", mutate=fake_b30)
        if not any("B-30" in e for e in validate(tmp)):
            print("SELF-TEST FAIL ungated B-30 PASS not rejected")
            return 1

        # case 3: B-33 aggregate mismatch -> rejected
        write(False, "BLOCKED_GATES")

        def fake_b33(m):
            for c in m["checks"]:
                if c["id"] == "B-33":
                    c["status"] = "PASS"
        write(False, "BLOCKED_GATES", mutate=fake_b33)
        if not any("B-33 aggregate" in e for e in validate(tmp)):
            print("SELF-TEST FAIL aggregate mismatch not rejected")
            return 1

        # case 4: local self-use run — deferred set DEFERRED, BYOK live
        # PASS, verdict LOCAL_SELF_USE_PASS -> accepted
        write(True, "LOCAL_SELF_USE_PASS", defer=True)
        errs = validate(tmp)
        if errs:
            print("SELF-TEST FAIL valid local self-use run rejected:", errs)
            return 1

        # case 5: simulated PASS on a deferred check (gates off) -> rejected
        write(True, "LOCAL_SELF_USE_PASS", defer=True)

        def fake_b05(m):
            for c in m["checks"]:
                if c["id"] == "B-05":
                    c["status"] = "PASS"
        write(True, "LOCAL_SELF_USE_PASS", defer=True, mutate=fake_b05)
        if not any("B-05 PASS but gate missing" in e for e in validate(tmp)):
            print("SELF-TEST FAIL simulated deferred PASS not rejected")
            return 1

        # case 6: DEFERRED without an OD-naming reason -> rejected
        write(True, "LOCAL_SELF_USE_PASS", defer=True)

        def strip_reason(m):
            for c in m["checks"]:
                if c["id"] == "B-11":
                    c["deferred_reason"] = "clean mac not available"
        write(True, "LOCAL_SELF_USE_PASS", defer=True, mutate=strip_reason)
        if not any("B-11 DEFERRED requires" in e for e in validate(tmp)):
            print("SELF-TEST FAIL DEFERRED without OD reason not rejected")
            return 1

        # case 7: DEFERRED outside the OD deferred set (B-16) -> rejected
        write(True, "LOCAL_SELF_USE_PASS", defer=True)

        def defer_b16(m):
            for c in m["checks"]:
                if c["id"] == "B-16":
                    c["status"] = "DEFERRED"
                    c["deferred_reason"] = f"{OD_LOCAL} defers (PR-2)"
        write(True, "LOCAL_SELF_USE_PASS", defer=True, mutate=defer_b16)
        if not any("B-16 DEFERRED but outside" in e for e in validate(tmp)):
            print("SELF-TEST FAIL DEFERRED outside the OD set not rejected")
            return 1

        # case 8: BLOCKED where the OD defers -> rejected in a self-use run
        write(True, "LOCAL_SELF_USE_PASS", defer=True)

        def block_b23(m):
            for c in m["checks"]:
                if c["id"] == "B-23":
                    c["status"] = "BLOCKED"
                    c["blocked_reason"] = "PR-5"
        write(True, "LOCAL_SELF_USE_PASS", defer=True, mutate=block_b23)
        if not any("B-23 BLOCKED in a" in e and "use DEFERRED" in e
                   for e in validate(tmp)):
            print("SELF-TEST FAIL BLOCKED-instead-of-DEFERRED not rejected")
            return 1

        # case 9: milestone verdict PASS riding on deferrals -> rejected
        write(True, "PASS", defer=True)
        if not any("verdict PASS requires" in e for e in validate(tmp)):
            print("SELF-TEST FAIL PASS-over-deferrals not rejected")
            return 1

        print("SELF-TEST PASS: blocked-run, local-self-use-run accepted; "
              "fake PASS, aggregate mismatch, bad deferrals rejected")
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
