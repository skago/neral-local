#!/usr/bin/env python3
"""LOCAL-P0-A A-16 visual comparison tooling (POC-only).

Compares candidate screenshots against an INDEPENDENT baseline directory.
It never declares A-16 PASS: any non-zero difference is reported for explicit
explanation or Owner WAIVED review.
"""
from __future__ import annotations

import argparse
import json
import shutil
import tempfile
from pathlib import Path

from PIL import Image, ImageChops


def compare_one(base: Path, cand: Path, diff_path: Path) -> dict:
    with Image.open(base) as b_img, Image.open(cand) as c_img:
        b = b_img.convert("RGB")
        c = c_img.convert("RGB")
        if b.size != c.size:
            return {"baseline": str(base), "candidate": str(cand), "size_mismatch": [b.size, c.size], "pass": False}
        diff = ImageChops.difference(b, c)
        bbox = diff.getbbox()
        pixels = b.size[0] * b.size[1]
        changed = 0
        total = 0
        if bbox:
            for px in diff.getdata():
                total += sum(px)
                if any(px):
                    changed += 1
        diff_path.parent.mkdir(parents=True, exist_ok=True)
        diff.save(diff_path)
        return {
            "baseline": str(base),
            "candidate": str(cand),
            "width": b.size[0],
            "height": b.size[1],
            "changed_pixels": changed,
            "changed_ratio": changed / pixels if pixels else 0,
            "mean_abs_channel_sum": total / (pixels * 3) if pixels else 0,
            "diff_image": str(diff_path),
            "pass": changed == 0,
        }


def compare_dirs(baseline: Path, candidate: Path, diff_dir: Path) -> dict:
    b_files = {p.relative_to(baseline): p for p in baseline.rglob("*.png")}
    c_files = {p.relative_to(candidate): p for p in candidate.rglob("*.png")}
    missing = sorted(str(p) for p in b_files.keys() - c_files.keys())
    extra = sorted(str(p) for p in c_files.keys() - b_files.keys())
    results = []
    for rel in sorted(b_files.keys() & c_files.keys()):
        results.append(compare_one(b_files[rel], c_files[rel], diff_dir / rel))
    changed = [r for r in results if not r.get("pass", False)]
    return {
        "baseline": str(baseline),
        "candidate": str(candidate),
        "missing_in_candidate": missing,
        "extra_in_candidate": extra,
        "images": results,
        "changed_images": len(changed),
        "a16_status": "NEEDS_OWNER_REVIEW" if (missing or extra or changed) else "NO_DIFFERENCE",
        "note": "A-16 is not auto-PASS; differences need explanation or Owner WAIVED.",
    }


def self_test() -> int:
    tmp = Path(tempfile.mkdtemp(prefix="a-visual-"))
    try:
        base = tmp / "base"; cand = tmp / "cand"; diff = tmp / "diff"
        base.mkdir(); cand.mkdir()
        a = Image.new("RGB", (10, 10), (255, 255, 255)); a.save(base / "x.png")
        b = a.copy(); b.putpixel((0, 0), (0, 0, 0)); b.save(cand / "x.png")
        report = compare_dirs(base, cand, diff)
        if report["changed_images"] != 1:
            print("SELF-TEST FAIL: expected one changed image")
            return 1
        c = a.copy(); c.save(cand / "x.png")
        report = compare_dirs(base, cand, diff)
        if report["changed_images"] != 0:
            print("SELF-TEST FAIL: expected identical images")
            return 1
        print("SELF-TEST PASS: difference detected and identical images accepted")
        return 0
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--baseline", type=Path)
    parser.add_argument("--candidate", type=Path)
    parser.add_argument("--diff-dir", type=Path)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    if args.self_test:
        return self_test()
    if not args.baseline or not args.candidate:
        parser.error("--baseline and --candidate are required")
    diff_dir = args.diff_dir or (args.candidate / "diff")
    report = compare_dirs(args.baseline, args.candidate, diff_dir)
    text = json.dumps(report, indent=2) + "\n"
    if args.out:
        args.out.write_text(text)
    else:
        print(text)
    return 0 if not report["missing_in_candidate"] and not report["extra_in_candidate"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
