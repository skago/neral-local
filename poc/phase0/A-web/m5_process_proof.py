#!/usr/bin/env python3
"""LOCAL-P0-A M5 local process proof (A-17/A-18).

Runs the unsigned thin harness, records the harness process tree, listeners,
architecture, binary/dist hashes, and HTTP surface. Clean-Mac PR-5 is recorded
as BLOCKED_BY_PR-5; this script never claims clean-Mac proof.
"""
from __future__ import annotations

import hashlib
import json
import platform
import re
import shutil
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import thin_harness  # noqa: E402

FORBIDDEN_PORTS = {3000, 5173, 5432, 6379}


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def ps_rows() -> list[dict]:
    out = subprocess.run(["ps", "-axo", "pid=,ppid=,comm=,args="], text=True, capture_output=True, check=False).stdout
    rows = []
    for line in out.splitlines():
        parts = line.strip().split(None, 3)
        if len(parts) < 3:
            continue
        pid, ppid, comm = parts[0], parts[1], parts[2]
        args = parts[3] if len(parts) > 3 else ""
        try:
            rows.append({"pid": int(pid), "ppid": int(ppid), "comm": comm, "args": args})
        except ValueError:
            continue
    return rows


def descendants(rows: list[dict], root: int) -> list[dict]:
    by_parent: dict[int, list[dict]] = {}
    for row in rows:
        by_parent.setdefault(row["ppid"], []).append(row)
    result = []
    stack = [root]
    while stack:
        current = stack.pop()
        result.append(current)
        stack.extend(item["pid"] for item in by_parent.get(current, []))
    return [r for r in rows if r["pid"] in set(result)]


def listeners() -> list[dict]:
    out = subprocess.run(["lsof", "-nP", "-iTCP", "-sTCP:LISTEN"], text=True, capture_output=True, check=False).stdout
    rows = []
    for line in out.splitlines()[1:]:
        parts = line.split()
        if len(parts) < 9:
            continue
        name = parts[8]
        match = re.search(r":(\d+)$", name)
        if match:
            rows.append({"pid": int(parts[1]), "command": parts[0], "addr": name, "port": int(match.group(1))})
    return rows


def http_ok(url: str) -> dict:
    try:
        with urllib.request.urlopen(url, timeout=5) as resp:
            body = resp.read(200)
            return {"status": resp.status, "content_type": resp.headers.get("content-type"), "bytes": len(body)}
    except Exception as exc:  # noqa: BLE001
        return {"error": str(exc)}


def main() -> int:
    base = ROOT / "docs" / "evidence" / "phase0" / "A-web" / "_m5-harness"
    state = thin_harness.start(base)
    try:
        rows = ps_rows()
        tree = descendants(rows, state["pid"])
        listening = listeners()
        tree_pids = {r["pid"] for r in tree}
        tree_node = [r for r in tree if "node" in r["comm"].lower() or re.search(r"(^|/)node(\\s|$)", r["args"])]
        forbidden_listeners = [l for l in listening if l["port"] in FORBIDDEN_PORTS]
        tree_db = [r for r in tree if re.search(r"postgres|redis-server|redis-server", r["comm"] + " " + r["args"], re.I)]
        global_db = [r for r in rows if re.search(r"(^|/)(postgres|redis-server)(\\s|$)", r["args"], re.I)]
        core_listener = [l for l in listening if l["port"] == state["port"] and l["pid"] in tree_pids]
        http = {
            "healthz": http_ok(f"http://127.0.0.1:{state['port']}/healthz"),
            "home": http_ok(f"http://127.0.0.1:{state['port']}/"),
        }
        dist = ROOT / "apps" / "web" / "dist"
        evidence = {
            "schema_version": 1,
            "milestone": "M5-local-process-proof",
            "candidate_head": subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True, capture_output=True).stdout.strip(),
            "harness": "poc/phase0/A-web/thin_harness.py (unsigned, local-only)",
            "core_pid": state["pid"],
            "core_port": state["port"],
            "architecture": {"machine": platform.machine(), "system": platform.system(), "release": platform.release()},
            "python": {"executable": sys.executable, "sha256": sha256(Path(sys.executable))},
            "dist": {
                "index_sha256": sha256(dist / "index.html") if (dist / "index.html").exists() else None,
                "manifest_sha256": sha256(dist / "manifest.json") if (dist / "manifest.json").exists() else None,
            },
            "process_tree": tree,
            "listeners": listening,
            "a17": {
                "local_pass": not tree_node and not [l for l in forbidden_listeners if l["port"] in {3000, 5173} and l["pid"] in tree_pids],
                "node_processes_in_tree": tree_node,
                "owned_node_listeners": [l for l in forbidden_listeners if l["port"] in {3000, 5173} and l["pid"] in tree_pids],
                "unrelated_global_node_listeners": [l for l in forbidden_listeners if l["port"] in {3000, 5173} and l["pid"] not in tree_pids],
                "final": "BLOCKED_BY_PR-5",
            },
            "a18": {
                "local_pass": not tree_db and not [l for l in forbidden_listeners if l["port"] in {5432, 6379} and l["pid"] in tree_pids],
                "db_processes_in_tree": tree_db,
                "owned_db_listeners": [l for l in forbidden_listeners if l["port"] in {5432, 6379} and l["pid"] in tree_pids],
                "unrelated_global_db_listeners": [l for l in forbidden_listeners if l["port"] in {5432, 6379} and l["pid"] not in tree_pids],
                "final": "BLOCKED_BY_PR-5",
            },
            "http": http,
            "core_listener": core_listener,
            "clean_mac": {"status": "BLOCKED_BY_PR-5", "reason": "no clean arm64 Mac provided; local proof is not clean-Mac proof"},
            "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        }
        out = ROOT / "docs" / "evidence" / "phase0" / "A-web" / "m5-process-proof.json"
        out.write_text(json.dumps(evidence, indent=2) + "\n")
        print(json.dumps({"a17_local": evidence["a17"]["local_pass"], "a18_local": evidence["a18"]["local_pass"], "http": http, "clean_mac": evidence["clean_mac"]}, indent=2))
        return 0 if evidence["a17"]["local_pass"] and evidence["a18"]["local_pass"] else 1
    finally:
        thin_harness.stop(state)
        shutil.rmtree(base, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main())
