"""Canonical old-run tree digest (CORRECTIVE-01 contract §8)."""
from pathlib import Path
import hashlib
import json

ROOT = Path("docs/evidence/phase0/E-runtime")
RUNS = (
    "2026-11-21T104904Z",
    "2026-11-21T104936Z",
    "2026-11-21T105007Z",
    "2026-11-21T105053Z",
    "2026-11-21T105154Z",
)

for run in RUNS:
    run_dir = ROOT / run
    if not run_dir.is_dir():
        raise SystemExit(f"missing run directory: {run_dir}")
    records = []
    for path in run_dir.rglob("*"):
        if path.is_symlink():
            raise SystemExit(f"symlink forbidden: {path}")
        if path.is_dir():
            continue
        if not path.is_file():
            raise SystemExit(f"non-regular entry forbidden: {path}")
        data = path.read_bytes()
        records.append({
            "path": path.relative_to(run_dir).as_posix(),
            "sha256": hashlib.sha256(data).hexdigest(),
            "size_bytes": len(data),
        })
    records.sort(key=lambda item: item["path"].encode("utf-8"))
    payload = b"".join(
        (json.dumps(
            item,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        ) + "\n").encode("utf-8")
        for item in records
    )
    print(
        run,
        hashlib.sha256(payload).hexdigest(),
        len(records),
        sum(item["size_bytes"] for item in records),
    )
