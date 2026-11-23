#!/usr/bin/env python3
"""LOCAL-P0-CAP evidence validator (POC-only, fail-closed).

Enforces the packet §7 evidence contract:
- exactly CAP-01..CAP-11 in the manifest, no duplicates, every status in
  {PASS, FAIL, NOT_RUN} and NOT_RUN is a G-CAP FAIL (a missing metric may
  never hide);
- `manifest.capacity` and `gate.json.capacity` are present, come from the
  same source, and deep-agree;
- every threshold-backed status is RE-DERIVED here from the measured
  values against the OD-2 / CAP-A1..A6 thresholds — a hand-written PASS
  whose numbers miss the threshold is rejected, and so is a FAIL the
  numbers contradict only by omission (a metric that exists must be
  consistent; a metric that is absent is NOT_RUN → FAIL);
- dataset counts are re-checked against the §4 constants and the fixed
  seed must be recorded;
- verdict is derived by this script from the checks — a manifest verdict
  that disagrees with the derived one is rejected;
- indexed artifacts hash/size-match; manifest and index candidates agree.

Verdicts: PASS (all eleven PASS) or FAIL (anything else). CAP checks are
all REQUIRED; G-CAP is a blocking Gate — no OBSERVATIONAL downgrade, no
exception sign-off (packet §1/§10).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import sys
import tempfile
from pathlib import Path

ALL = [f"CAP-{i:02d}" for i in range(1, 12)]
STATUSES = {"PASS", "FAIL", "NOT_RUN"}
SEED = 20261123

# §4 dataset constants (decisions/events per scale; S3 adds 2 large-object
# decisions/events beyond the S2 base).
DATASET_SPEC = {
    "S0": {"decisions": 1, "events": 10},
    "S1": {"decisions": 1_000, "events": 10_000},
    "S2": {"decisions": 10_000, "events": 50_000},
    "S3": {"decisions": 10_002, "events": 50_002},
}
SCALES = ["S0", "S1", "S2", "S3"]

# OD-2 / CAP-A thresholds (seconds / ms / MB); None = recorded, no gate.
THRESHOLDS = {
    "CAP-02": {"unit": "s", "p95": {"S0": 1.0, "S1": 2.0, "S2": 3.0, "S3": 5.0}},
    "CAP-03": {"unit": "s", "value": {"S1": 10.0, "S2": 60.0, "S3": 90.0}},
    "CAP-04": {"unit": "ms", "p95": {"S1": 200.0, "S2": 200.0}},
    "CAP-05": {"unit": "ms", "p95": {"S1": 200.0, "S2": 200.0}},
    "CAP-06": {"unit": "s", "value": {"S2": 120.0}},
    "CAP-07": {"peak_rss_mb_s2_max": 500.0},
    "CAP-08": {"projection_vs_events_max": 2.0},
    "CAP-09": {"write_ms_max": 500.0, "read_ms_max": 500.0},
    "CAP-11": {"explicit_behavior_required": True},
}


def sha256(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _need(cap: dict, check: str, key: str, errors: list[str]):
    value = cap.get(check, {})
    if not isinstance(value, dict) or key not in value or value[key] is None:
        errors.append(f"capacity.{check}.{key} missing -> NOT_RUN -> G-CAP FAIL")
        return None
    return value[key]


def _num(value, fmt: str = "{:.3f}") -> str:
    return fmt.format(value) if isinstance(value, (int, float)) else repr(value)


def derive(cap: dict) -> tuple[dict, list[str]]:
    """Re-derive every check status from measured values + thresholds."""
    derived: dict[str, str] = {}
    errors: list[str] = []

    # CAP-01: dataset generation/validation, fixed seed, §4 counts
    d = _need(cap, "CAP-01", "dataset_validation", errors) or {}
    if cap.get("seed") != SEED:
        errors.append("capacity.seed missing or not the fixed seed -> NOT_RUN")
    for scale in SCALES:
        entry = d.get(scale) or {}
        spec = DATASET_SPEC[scale]
        if not entry.get("ok"):
            errors.append(f"CAP-01 {scale} dataset_validation not ok")
        for key, expected in (("decisions", spec["decisions"]),
                              ("events", spec["events"])):
            if entry.get(key) != expected:
                errors.append(f"CAP-01 {scale} {key}={entry.get(key)} "
                              f"!= §4 {expected}")
        if entry.get("healthy_logs") != spec["decisions"]:
            errors.append(f"CAP-01 {scale} healthy_logs != decisions")
    derived["CAP-01"] = "PASS" if not any(e.startswith("CAP-01") for e in errors) \
        and cap.get("seed") == SEED else "FAIL"

    def timed(cid: str, table: dict, sample_key: str, value_key: str,
              stats: tuple[str, ...]) -> None:
        entry = _need(cap, cid, value_key, errors) or {}
        samples = _need(cap, cid, sample_key, errors) or {}
        for scale, limit in table.items():
            value = entry.get(scale)
            if not isinstance(value, (int, float)):
                errors.append(f"{cid} {scale} {value_key} missing -> NOT_RUN")
                continue
            series = samples.get(scale)
            if not isinstance(series, dict) or not series:
                errors.append(f"{cid} {scale} raw samples missing -> NOT_RUN")
            else:
                runs = series.get("runs")
                if not isinstance(runs, list) or not runs:
                    errors.append(f"{cid} {scale} raw runs missing -> NOT_RUN")
            for stat in stats:
                if not isinstance(series, dict) or series.get(stat) is None:
                    errors.append(f"{cid} {scale} {stat} missing -> NOT_RUN")
            if value > limit:
                errors.append(f"{cid} {scale} {_num(value)} exceeds "
                              f"threshold {_num(limit)}")
        derived[cid] = "FAIL" if any(e.startswith(cid) for e in errors) else "PASS"

    timed("CAP-02", THRESHOLDS["CAP-02"]["p95"], "samples_s", "p95_s",
          ("p50", "p95", "max"))
    timed("CAP-03", THRESHOLDS["CAP-03"]["value"], "samples_s", "rebuild_s", ())
    timed("CAP-04", THRESHOLDS["CAP-04"]["p95"], "samples_ms", "p95_ms",
          ("p50", "p95", "max"))
    timed("CAP-05", THRESHOLDS["CAP-05"]["p95"], "samples_ms", "p95_ms",
          ("p50", "p95", "max"))
    timed("CAP-06", THRESHOLDS["CAP-06"]["value"], "samples_s", "backup_s", ())

    # CAP-07: S2 peak RSS; S3 attachment not fully resident
    rss = _need(cap, "CAP-07", "peak_rss_mb", errors) or {}
    s2 = rss.get("S2")
    if not isinstance(s2, (int, float)):
        errors.append("CAP-07 S2 peak_rss_mb missing -> NOT_RUN")
    elif s2 > THRESHOLDS["CAP-07"]["peak_rss_mb_s2_max"]:
        errors.append(f"CAP-07 S2 peak RSS {_num(s2, '{:.1f}')}MB exceeds 500MB")
    if _need(cap, "CAP-07", "s3_attachment_not_fully_resident", errors) is not True:
        errors.append("CAP-07 S3 attachment must not be fully resident")
    derived["CAP-07"] = "FAIL" if any(e.startswith("CAP-07") for e in errors) else "PASS"

    # CAP-08: projections ≤2× event bytes; no duplicate blob copies
    ratio = _need(cap, "CAP-08", "projection_vs_events_ratio", errors)
    if isinstance(ratio, (int, float)) and ratio > THRESHOLDS["CAP-08"]["projection_vs_events_max"]:
        errors.append(f"CAP-08 projection/event ratio {_num(ratio)} exceeds 2.0")
    if _need(cap, "CAP-08", "duplicate_blob_copies", errors) not in (0, False):
        errors.append("CAP-08 duplicate blob copies found")
    if _need(cap, "CAP-08", "disk_reported", errors) is not True:
        errors.append("CAP-08 disk usage not reported")
    derived["CAP-08"] = "FAIL" if any(e.startswith("CAP-08") for e in errors) else "PASS"

    # CAP-09: 1MB event write/read ≤500ms; append must not rewrite the log
    w = _need(cap, "CAP-09", "append_ms", errors)
    r = _need(cap, "CAP-09", "read_ms", errors)
    if isinstance(w, (int, float)) and w > THRESHOLDS["CAP-09"]["write_ms_max"]:
        errors.append(f"CAP-09 append {_num(w, '{:.1f}')}ms exceeds 500ms")
    if isinstance(r, (int, float)) and r > THRESHOLDS["CAP-09"]["read_ms_max"]:
        errors.append(f"CAP-09 read {_num(r, '{:.1f}')}ms exceeds 500ms")
    if _need(cap, "CAP-09", "append_grew_log_only", errors) is not True:
        errors.append("CAP-09 append must not rewrite the whole event log")
    derived["CAP-09"] = "FAIL" if any(e.startswith("CAP-09") for e in errors) else "PASS"

    # CAP-10: 100MB blob streaming write/read + backup not fully resident
    for key in ("write_ms", "read_ms", "backup_peak_rss_mb"):
        _need(cap, "CAP-10", key, errors)
    if _need(cap, "CAP-10", "backup_not_fully_resident", errors) is not True:
        errors.append("CAP-10 100MB blob must not be fully resident in backup")
    derived["CAP-10"] = "FAIL" if any(e.startswith("CAP-10") for e in errors) else "PASS"

    # CAP-11: degradation samples — explicit refuse/degrade, never "no history"
    samples = _need(cap, "CAP-11", "degradation_samples", errors) or []
    for sample in samples:
        name = sample.get("name", "?")
        if sample.get("explicit_refuse_or_degrade") is not True:
            errors.append(f"CAP-11 {name} lacks explicit refuse/degrade")
        if sample.get("fabricated_empty_history") is not False:
            errors.append(f"CAP-11 {name} fabricated 'no history'")
    if len(samples) < 3:
        errors.append("CAP-11 requires low-disk, index-corruption and "
                      "oversized-Vault samples")
    derived["CAP-11"] = "FAIL" if any(e.startswith("CAP-11") for e in errors) else "PASS"

    return derived, errors


def validate(run: Path) -> list[str]:
    errors: list[str] = []
    mp, ip = run / "manifest.json", run / "evidence-index.json"
    gp = run / "gate.json"
    if not mp.is_file() or not ip.is_file() or not gp.is_file():
        return ["manifest.json, evidence-index.json, or gate.json missing"]
    m, i, g = json.loads(mp.read_text()), json.loads(ip.read_text()), \
        json.loads(gp.read_text())
    cand = m.get("candidate_sha")
    if not isinstance(cand, str) or len(cand) != 40:
        errors.append("invalid candidate_sha")
    if i.get("candidate_sha") != cand:
        errors.append("index candidate_sha mismatch")
    if m.get("run_id") != i.get("run_id"):
        errors.append("run_id mismatch")
    if m.get("poc") != "CAP":
        errors.append("manifest.poc must be 'CAP'")

    # capacity: present in both manifest and gate.json, deep-equal
    cap = m.get("capacity")
    if not isinstance(cap, dict) or not cap:
        errors.append("manifest.capacity missing -> NOT_RUN -> G-CAP FAIL")
        cap = {}
    gcap = g.get("capacity")
    if gcap != cap:
        errors.append("gate.json.capacity missing or differs from "
                      "manifest.capacity (must come from the same source)")

    mc = {c.get("id"): c for c in m.get("checks", [])}
    ic = {c.get("id"): c for c in i.get("checks", [])}
    if set(mc) != set(ALL):
        errors.append(f"manifest inventory mismatch missing="
                      f"{sorted(set(ALL) - set(mc))} extra={sorted(set(mc) - set(ALL))}")
    if set(ic) != set(ALL):
        errors.append(f"index inventory mismatch missing="
                      f"{sorted(set(ALL) - set(ic))} extra={sorted(set(ic) - set(ALL))}")

    derived, derive_errors = derive(cap)
    errors.extend(derive_errors)

    for cid in ALL:
        c = mc.get(cid)
        if not c:
            continue
        status = c.get("status")
        if status not in STATUSES:
            errors.append(f"{cid} invalid status {status!r}")
            continue
        if status == "NOT_RUN":
            errors.append(f"{cid} NOT_RUN -> G-CAP FAIL (missing metric)")
        elif cid in derived and status != derived[cid]:
            errors.append(f"{cid} hand-written status {status} contradicts "
                          f"derived {derived[cid]}")
        if (cap.get(cid) or {}).get("status", status) != status:
            errors.append(f"{cid} manifest/capacity status disagree")

    # verdict must be script-derived
    expected_verdict = "PASS" if all(
        derived.get(cid) == "PASS" for cid in ALL) else "FAIL"
    if m.get("verdict") != expected_verdict:
        errors.append(f"verdict must be derived: expected {expected_verdict}, "
                      f"got {m.get('verdict')!r}")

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
            if s.get("status") not in STATUSES:
                errors.append(f"{cid} subcase status invalid: {s.get('name')}")
    return errors


def _base_capacity(pass_all: bool = True) -> dict:
    return {
        "seed": SEED,
        "CAP-01": {"dataset_validation": {
            s: {"ok": True, "decisions": DATASET_SPEC[s]["decisions"],
                "events": DATASET_SPEC[s]["events"],
                "healthy_logs": DATASET_SPEC[s]["decisions"]}
            for s in SCALES}},
        "CAP-02": {"samples_s": {s: {"p50": 0.1, "p95": 0.2, "max": 0.3,
                                     "runs": [0.1, 0.2, 0.3]} for s in SCALES},
                   "p95_s": {s: 0.2 for s in SCALES}},
        "CAP-03": {"samples_s": {s: {"runs": [1.0]} for s in SCALES},
                   "rebuild_s": {s: 1.0 for s in SCALES}},
        "CAP-04": {"samples_ms": {"S1": {"p50": 5, "p95": 9, "max": 10,
                                         "runs": [5, 9, 10]},
                                     "S2": {"p50": 6, "p95": 11, "max": 12,
                                            "runs": [6, 11, 12]},
                                     "S0": {"p50": 1, "p95": 1, "max": 1,
                                            "runs": [1]},
                                     "S3": {"p50": 7, "p95": 12, "max": 13,
                                            "runs": [7, 12, 13]}},
                   "p95_ms": {"S1": 9, "S2": 11, "S0": 1, "S3": 12}},
        "CAP-05": {"samples_ms": {"S1": {"p50": 2, "p95": 3, "max": 4,
                                         "runs": [2, 3, 4]},
                                  "S2": {"p50": 2, "p95": 4, "max": 5,
                                         "runs": [2, 4, 5]},
                                  "S0": {"p50": 1, "p95": 1, "max": 1,
                                         "runs": [1]},
                                  "S3": {"p50": 3, "p95": 5, "max": 6,
                                         "runs": [3, 5, 6]}},
                   "p95_ms": {"S1": 3, "S2": 4, "S0": 1, "S3": 5}},
        "CAP-06": {"samples_s": {"S2": {"runs": [10.0]},
                                 "S3": {"runs": [20.0]}},
                   "backup_s": {"S2": 10.0, "S3": 20.0}},
        "CAP-07": {"peak_rss_mb": {"S2": 120.0, "S3": 130.0},
                   "s3_attachment_not_fully_resident": True},
        "CAP-08": {"projection_vs_events_ratio": 0.05,
                   "duplicate_blob_copies": 0, "disk_reported": True},
        "CAP-09": {"append_ms": 12.0, "read_ms": 8.0,
                   "append_grew_log_only": True},
        "CAP-10": {"write_ms": 400.0, "read_ms": 300.0,
                   "backup_peak_rss_mb": 90.0,
                   "backup_not_fully_resident": True},
        "CAP-11": {"degradation_samples": [
            {"name": "low-disk", "explicit_refuse_or_degrade": True,
             "fabricated_empty_history": False},
            {"name": "index-corruption", "explicit_refuse_or_degrade": True,
             "fabricated_empty_history": False},
            {"name": "oversized-vault", "explicit_refuse_or_degrade": True,
             "fabricated_empty_history": False}]},
    }


def self_test() -> int:
    tmp = Path(tempfile.mkdtemp(prefix="cap-evidence-"))
    try:
        art = tmp / "capacity" / "reference-machine.json"
        art.parent.mkdir()
        art.write_text("{}\n")
        dg, size = sha256(art), art.stat().st_size

        def write(capacity: dict, statuses: dict | None = None,
                  verdict: str | None = None, mutate_manifest=None):
            cap = json.loads(json.dumps(capacity))
            derived, _ = derive(cap)
            for cid in ALL:
                cap.setdefault(cid, {})["status"] = (statuses or derived)[cid]
            checks = [{"id": cid, "status": (statuses or derived)[cid],
                       "observed": "self-test"} for cid in ALL]
            final_verdict = verdict or ("PASS" if all(
                (statuses or derived)[c] == "PASS" for c in ALL) else "FAIL")
            m = {"poc": "CAP", "run_id": "t", "candidate_sha": "a" * 40,
                 "checks": checks, "capacity": cap,
                 "verdict": final_verdict}
            if mutate_manifest:
                mutate_manifest(m)
            i = {"run_id": "t", "candidate_sha": "a" * 40, "checks": [
                {"id": c["id"], "status": c["status"],
                 "mandatory_subcases": [{"name": "primary",
                                         "status": c["status"]}],
                 "artifacts": [{"path": "capacity/reference-machine.json",
                                "sha256": dg, "size": size}]} for c in checks]}
            (tmp / "manifest.json").write_text(json.dumps(m))
            (tmp / "evidence-index.json").write_text(json.dumps(i))
            # gate.json carries the SAME-SOURCE capacity: the pre-mutation
            # snapshot, so a manifest mutation reads as a divergence.
            (tmp / "gate.json").write_text(json.dumps({"capacity": cap}))

        # case 1: consistent full run -> accepted
        write(_base_capacity())
        errs = validate(tmp)
        if errs:
            print("SELF-TEST FAIL valid run rejected:", errs)
            return 1

        # case 2: missing metric (CAP-07 S2 RSS) -> NOT_RUN -> FAIL
        bad = _base_capacity()
        del bad["CAP-07"]["peak_rss_mb"]["S2"]
        write(bad)
        if not any("CAP-07 S2 peak_rss_mb missing" in e for e in validate(tmp)):
            print("SELF-TEST FAIL missing metric not rejected")
            return 1

        # case 3: hand-written PASS over a blown threshold -> rejected
        bad = _base_capacity()
        bad["CAP-02"]["p95_s"]["S2"] = 9.9
        write(bad)
        if not any("CAP-02 S2" in e and "exceeds" in e for e in validate(tmp)):
            print("SELF-TEST FAIL blown threshold not rejected")
            return 1

        # case 4: gate.json.capacity diverges -> rejected
        write(_base_capacity(), mutate_manifest=lambda m: m.update(
            {"capacity": {**m["capacity"], "seed": 1}}))
        if not any("gate.json.capacity" in e for e in validate(tmp)):
            print("SELF-TEST FAIL gate divergence not rejected")
            return 1

        # case 5: verdict not derived -> rejected
        write(_base_capacity(), verdict="FAIL")
        if not any("verdict must be derived" in e for e in validate(tmp)):
            print("SELF-TEST FAIL hand-written verdict not rejected")
            return 1

        # case 6: a real FAIL run (S2 rebuild over budget) verdict FAIL ok
        bad = _base_capacity()
        bad["CAP-03"]["rebuild_s"]["S2"] = 61.0
        write(bad)
        errs = validate(tmp)
        if not any("CAP-03 S2" in e and "exceeds" in e for e in errs):
            print("SELF-TEST FAIL over-budget rebuild not flagged")
            return 1

        print("SELF-TEST PASS: full run accepted; missing metric, blown "
              "threshold, gate divergence, hand-written verdict rejected")
        return 0
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def main() -> int:
    ap = argparse.ArgumentParser()
    grp = ap.add_mutually_exclusive_group(required=True)
    grp.add_argument("--validate", type=Path)
    grp.add_argument("--self-test", action="store_true")
    a = ap.parse_args()
    if a.self_test:
        return self_test()
    errs = validate(a.validate)
    for e in errs:
        print("FAIL:", e)
    if errs:
        return 1
    print("PASS: CAP evidence run validated (verdict derived from checks)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
