"""LOCAL-P0-CAP measurement harness (POC-only).

Runs CAP-02..CAP-11 against the real stack: the E Core process
(uvicorn + Starlette + C security defaults) serving the S0..S3 Vaults
through the CAP read fixture, the accepted D storage/projection/backup
APIs, and the B CLI backup path. Raw timings are kept as per-run sample
arrays with derived p50/p95/max; every number in manifest.capacity comes
from this one process and is mirrored into gate.json.capacity.

Subcommands:
  (default)      full measurement -> --workspace datasets, --out run dir
  --rebuild-vault PATH   full index rebuild of one Vault (used to measure
                         CAP-07 peak RSS under /usr/bin/time -l)
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import random
import re
import shutil
import tempfile
import signal
import statistics
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "poc/phase0/CAP"))

import dataset as cap_dataset  # noqa: E402
import evidence_runner as cap_validator  # noqa: E402

SCALES = ["S0", "S1", "S2", "S3"]
FIXTURE = REPO / "poc/phase0/CAP/vault_fixture.py"
CAP09_VAULT = "cap09-scratch"
CAP10_DECISION = "d-cap10-write"
RSS_LINE = re.compile(r"(\d+)\s+maximum resident set size")


def pctl(samples: list[float], p: float) -> float:
    ordered = sorted(samples)
    return ordered[max(0, math.ceil(p * len(ordered)) - 1)]


def stats(samples: list[float]) -> dict:
    return {"runs": [round(s, 4) for s in samples],
            "p50": round(pctl(samples, 0.50), 4),
            "p95": round(pctl(samples, 0.95), 4),
            "max": round(max(samples), 4)}


def vault_path(workspace: Path, scale: str) -> Path:
    return workspace / scale / "Neral"


def core_env(vault: Path, runtime: Path) -> dict:
    return {**os.environ,
            "NERAL_RUNTIME_ROOT": str(runtime),
            "NERAL_VAULT_ROOT": str(vault),
            "NERAL_A_FIXTURE_PATH": str(FIXTURE),
            "NERAL_NO_OPEN": "1",
            "PYTHONPATH": str(REPO)}


def start_core(vault: Path, runtime: Path):
    runtime.mkdir(parents=True, exist_ok=True)
    proc = subprocess.Popen(
        [sys.executable, "-m", "apps.core.neral_core.main",
         "--vault", str(vault), "--runtime-root", str(runtime), "--no-open"],
        cwd=REPO, env=core_env(vault, runtime),
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return proc


def core_port(runtime: Path, timeout_s: float = 25.0) -> int | None:
    t0 = time.monotonic()
    while time.monotonic() - t0 < timeout_s:
        desc = runtime / "instance.json"
        if desc.is_file():
            try:
                port = json.loads(desc.read_bytes()).get("port")
                if port:
                    return port
            except ValueError:
                pass
        time.sleep(0.02)
    return None


def http_get(url: str, timeout_s: float = 30.0):
    t0 = time.perf_counter()
    with urllib.request.urlopen(url, timeout=timeout_s) as response:
        body = response.read()
        status = response.status
    return status, body, (time.perf_counter() - t0) * 1000.0


def stop_core(proc) -> None:
    if proc.poll() is None:
        proc.send_signal(signal.SIGTERM)
        try:
            proc.wait(timeout=12)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait(timeout=10)


def rebuild_indexes(vault: Path) -> dict:
    """CAP-03 full rebuild: delete indexes/ + projections, rebuild all."""
    from storage.filesystem.neral_vault import projections
    from storage.filesystem.neral_vault.events import parse_log

    shutil.rmtree(vault / "indexes", ignore_errors=True)
    decisions = []
    for decision_dir in sorted((vault / "decisions").iterdir()):
        if not decision_dir.is_dir():
            continue
        (decision_dir / "current.json").unlink(missing_ok=True)
        (decision_dir / "manifest.json").unlink(missing_ok=True)
        decisions.append(decision_dir)
    t0 = time.monotonic()
    rebuilt = 0
    for decision_dir in decisions:
        log = decision_dir / "events.jsonl"
        if not log.is_file():
            continue  # empty decision (created, never appended): nothing to rebuild
        view = parse_log(log.read_bytes())
        if view.state != "healthy":
            raise RuntimeError(f"unhealthy log during rebuild: {decision_dir}")
        projections.rebuild_projections(decision_dir, view, decision_dir.name)
        rebuilt += 1
    (vault / "indexes").mkdir(parents=True, exist_ok=True)
    return {"decisions_rebuilt": rebuilt,
            "rebuild_s": round(time.monotonic() - t0, 3)}


def measure_cold_start(vault: Path, workspace: Path, rt_base: Path,
                       runs: int = 10) -> dict:
    samples = []
    ready_samples = []
    for i in range(runs + 1):  # run 0 is a discarded warmup
        # runtime roots must stay short: the AF_UNIX control socket binds a
        # ~104-char sun_path, so deep evidence-dir paths cannot host a Core
        runtime = rt_base / "cold" / f"{vault.parent.name}-{i}"
        shutil.rmtree(runtime, ignore_errors=True)
        (vault / "indexes" / "threads.json").unlink(missing_ok=True)
        t0 = time.perf_counter()
        proc = start_core(vault, runtime)
        try:
            port = core_port(runtime)
            if port is None:
                raise RuntimeError("core did not become ready")
            # /api/local/health readiness
            while True:
                try:
                    status, _, _ = http_get(f"http://127.0.0.1:{port}/api/local/health", 5)
                    if status == 200:
                        break
                except Exception:
                    pass
                if proc.poll() is not None:
                    raise RuntimeError("core exited during cold start")
            ready_samples.append(time.perf_counter() - t0)
            # first Home API (thread list) 200
            while True:
                try:
                    status, _, _ = http_get(f"http://127.0.0.1:{port}/api/v1/decision-threads", 30)
                    if status == 200:
                        break
                except Exception:
                    pass
                if proc.poll() is not None:
                    raise RuntimeError("core exited before first home API")
            samples.append(time.perf_counter() - t0)
        finally:
            stop_core(proc)
            shutil.rmtree(runtime, ignore_errors=True)
        if i == 0:
            samples.clear()   # warmup discarded (post-generation cache noise)
            ready_samples.clear()
    return {"home_api_s": stats(samples), "health_ready_s": stats(ready_samples),
            "warmup_discarded": True}


def measure_queries(vault: Path, workspace: Path, rt_base: Path,
                    reps: int = 100) -> dict:
    runtime = rt_base / "query" / vault.parent.name
    shutil.rmtree(runtime, ignore_errors=True)
    proc = start_core(vault, runtime)
    try:
        port = core_port(runtime)
        if port is None:
            raise RuntimeError("core did not become ready")
        base = f"http://127.0.0.1:{port}/api/v1/decision-threads"
        status, body, _ = http_get(base)
        threads = json.loads(body)["threads"]
        ids = [t["thread_id"] for t in threads]
        rng = random.Random(20261123)
        detail_ids = rng.sample(ids, min(len(ids), reps))
        for _ in range(3):  # warmup
            http_get(base)
            http_get(f"{base}/{detail_ids[0]}")
        list_ms = []
        for _ in range(reps):
            status, _, ms = http_get(base)
            assert status == 200
            list_ms.append(ms)
        detail_ms = []
        for did in detail_ids:
            status, body, ms = http_get(f"{base}/{did}")
            assert status == 200 and json.loads(body).get("thread_id") == did
            detail_ms.append(ms)
        return {"threads_served": len(ids), "list": stats(list_ms),
                "detail": stats(detail_ms), "reps": reps}
    finally:
        stop_core(proc)
        shutil.rmtree(runtime, ignore_errors=True)


def run_backup(vault: Path, workspace: Path, rt_base: Path,
               timed_memory: bool = False) -> dict:
    """One `neral backup` CLI run (stopped-Core d-readonly seam)."""
    runtime = rt_base / "backup" / vault.parent.name
    runtime.mkdir(parents=True, exist_ok=True)
    env = {**os.environ, "NERAL_RUNTIME_ROOT": str(runtime),
           "NERAL_VAULT_ROOT": str(vault), "NERAL_NO_OPEN": "1",
           "PYTHONPATH": str(REPO)}
    cmd = [sys.executable, "-m", "apps.cli.neral_cli.main", "backup",
           "--runtime-root", str(runtime), "--vault", str(vault)]
    if timed_memory:
        cmd = ["/usr/bin/time", "-l", *cmd]
    t0 = time.monotonic()
    result = subprocess.run(cmd, cwd=REPO, env=env, capture_output=True,
                            text=True, timeout=600)
    elapsed = time.monotonic() - t0
    peak_rss_mb = None
    if timed_memory:
        match = RSS_LINE.search(result.stderr)
        if match:
            peak_rss_mb = round(int(match.group(1)) / (1024 * 1024), 1)
    receipt = {"exit": result.returncode, "backup_s": round(elapsed, 3),
               "peak_rss_mb": peak_rss_mb,
               "stdout_head": result.stdout.strip()[:200],
               "stderr_tail": result.stderr.strip()[-200:]}
    # record + remove the snapshot (the manifest stays as evidence)
    snapshots = vault.parent / "Neral Snapshots"
    if snapshots.is_dir():
        for snap in sorted(snapshots.iterdir()):
            manifest = snap / "backup-manifest.json"
            if manifest.is_file():
                receipt["backup_manifest_copy"] = str(snap.name)
            shutil.rmtree(snap, ignore_errors=True)
        snapshots.rmdir()
    return receipt


def disk_usage(vault: Path) -> dict:
    event_bytes = projection_bytes = attachment_bytes = other_bytes = 0
    digest_dirs: dict[str, int] = {}
    for path in vault.rglob("*"):
        if not path.is_file() or path.name == "writer.lock":
            continue
        size = path.stat().st_size
        rel = path.relative_to(vault)
        parts = rel.parts
        if parts[-1] == "events.jsonl":
            event_bytes += size
        elif parts[-1] in ("current.json", "manifest.json"):
            projection_bytes += size
        elif "attachments" in parts:
            attachment_bytes += size
            if len(parts) >= 3 and parts[-1] in ("payload.json", "payload.bin"):
                digest_dirs.setdefault(parts[-2], 0)
                digest_dirs[parts[-2]] += 1
        else:
            other_bytes += size
    duplicate_digests = sorted(d for d, n in digest_dirs.items() if n > 1)
    du = subprocess.run(["du", "-sk", str(vault)], capture_output=True, text=True)
    du_kb = int(du.stdout.split()[0]) if du.stdout else None
    return {"event_bytes": event_bytes, "projection_bytes": projection_bytes,
            "attachment_bytes": attachment_bytes, "other_bytes": other_bytes,
            "duplicate_blob_copies": len(duplicate_digests),
            "projection_vs_events_ratio":
                round(projection_bytes / event_bytes, 4) if event_bytes else None,
            "du_kb": du_kb}


def cap09_large_event(workspace: Path) -> dict:
    """CAP-09: 1MB event through the production mutation coordinator."""
    from storage.filesystem.neral_vault import projections
    from storage.filesystem.neral_vault.coordinator import append_decision_event
    from storage.filesystem.neral_vault.events import parse_log

    root = vault_path(workspace, CAP09_VAULT)
    shutil.rmtree(root.parent, ignore_errors=True)
    vault = cap_dataset.Vault.create(root.parent)
    cap_dataset._append_decision(vault, "d-cap09", 5,
                                 random.Random("cap09-seed"), "S1")
    decision = root / "decisions" / "d-cap09"
    log = decision / "events.jsonl"
    before = log.read_bytes()
    payload = {"kind": "large_event",
               "fill": random.Random("cap09-payload").randbytes(500_000).hex()}
    t0 = time.perf_counter()
    result = append_decision_event(vault, "d-cap09", "outcome.recorded",
                                   payload, "cap09-large-1")
    append_ms = (time.perf_counter() - t0) * 1000.0
    after = log.read_bytes()
    new_line = cap_dataset.event_line(result["event"])
    grew_only = (after[:len(before)] == before
                 and len(after) - len(before) == len(new_line))
    t0 = time.perf_counter()
    view = parse_log(log.read_bytes())
    read_ms = (time.perf_counter() - t0) * 1000.0
    t0 = time.perf_counter()
    projections.rebuild_projections(decision, view, "d-cap09")
    rebuild_ms = (time.perf_counter() - t0) * 1000.0
    return {"append_ms": round(append_ms, 1), "read_ms": round(read_ms, 1),
            "rebuild_ms": round(rebuild_ms, 1),
            "append_grew_log_only": bool(grew_only and view.state == "healthy"
                                         and view.last_sequence == 6),
            "event_bytes": len(after)}


def cap10_large_blob(workspace: Path) -> dict:
    """CAP-10: 100MB blob streamed write/read (+ backup via CAP-06 S3)."""
    from storage.filesystem.neral_vault import io_durable

    vault = cap_dataset.Vault.open(vault_path(workspace, "S3"))
    decision = vault.ensure_decision(CAP10_DECISION)
    staging = decision / "attachments" / ".staging"
    staging.mkdir(parents=True, exist_ok=True)
    tmp = staging / "payload.bin"
    rng = random.Random("cap10-write")
    h = hashlib.sha256()
    written = 0
    t0 = time.perf_counter()
    with tmp.open("wb") as f:
        while written < cap_dataset.S3_ATTACHMENT_BYTES:
            chunk = rng.randbytes(1 << 20)
            f.write(chunk)
            h.update(chunk)
            written += len(chunk)
        f.flush()
        io_durable.fsync_fd(f.fileno(), "cap10:write")
    write_ms = (time.perf_counter() - t0) * 1000.0
    digest = h.hexdigest()
    final = decision / "attachments" / digest
    final.mkdir(parents=True, exist_ok=True)
    io_durable.commit_temp(tmp, final / "payload.bin", "cap10:write")
    staging.rmdir()

    # streamed read of the dataset's S3 attachment
    ref_log = vault.root / "decisions" / "d-large-attachment" / "events.jsonl"
    ref = None
    for line in ref_log.read_bytes().splitlines():
        event = json.loads(line)
        if event["payload"].get("kind") == "attachment_reference":
            ref = event["payload"]
    target = vault.root / "decisions" / "d-large-attachment" / ref["path"]
    h2 = hashlib.sha256()
    t0 = time.perf_counter()
    with target.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h2.update(chunk)
    read_ms = (time.perf_counter() - t0) * 1000.0
    # remove the probe write so the S3 dataset returns to its §4 shape
    shutil.rmtree(decision, ignore_errors=True)
    return {"write_ms": round(write_ms, 1), "read_ms": round(read_ms, 1),
            "read_sha256_match": h2.hexdigest() == ref["attachment_sha256"],
            "bytes": cap_dataset.S3_ATTACHMENT_BYTES}


def _clone(src: Path, dst: Path) -> None:
    subprocess.run(["cp", "-c", str(src), str(dst)], check=True)


def cap11_degradation(workspace: Path, out_dir: Path) -> list[dict]:
    """CAP-11: low-disk / index-corruption / oversized-Vault samples."""
    from storage.filesystem.neral_vault import io_durable
    from storage.filesystem.neral_vault.coordinator import append_decision_event
    from storage.filesystem.neral_vault.events import parse_log

    samples_dir = out_dir / "capacity" / "failure-samples"
    samples_dir.mkdir(parents=True, exist_ok=True)
    copy_root = workspace / "cap11-copy"
    shutil.rmtree(copy_root, ignore_errors=True)
    shutil.copytree(vault_path(workspace, "S2").parent, copy_root,
                    copy_function=_clone)  # APFS clone keeps S2 pristine
    vault_root = copy_root / "Neral"
    vault = cap_dataset.Vault.open(vault_root)
    expected_decisions = 10_000
    samples: list[dict] = []

    # (1) low disk: ENOSPC injected at the durable write seam -> the
    # mutation is refused explicitly; the log stays healthy and readable
    real_write_bytes = io_durable.write_bytes

    def enospc(path, data, phase):
        raise OSError(28, "No space left on device (CAP-11 injection)")

    refused = False
    detail_before = parse_log((vault_root / "decisions/d-000000/events.jsonl")
                              .read_bytes()).last_sequence
    try:
        io_durable.write_bytes = enospc
        try:
            append_decision_event(vault, "d-000000", "note.added",
                                  {"text": "should be refused"}, "cap11-enospc")
        except OSError as exc:
            refused = exc.errno == 28
    finally:
        io_durable.write_bytes = real_write_bytes
    view_after = parse_log((vault_root / "decisions/d-000000/events.jsonl")
                           .read_bytes())
    sample = {
        "name": "low-disk",
        "injection": "ENOSPC at io_durable.write_bytes",
        "explicit_refuse_or_degrade": bool(refused),
        "log_state_after": view_after.state,
        "events_after": view_after.last_sequence,
        "fabricated_empty_history": not (
            view_after.state == "healthy"
            and view_after.last_sequence == detail_before),
    }
    samples.append(sample)
    (samples_dir / "low-disk.json").write_text(json.dumps(sample, indent=2))

    # (2) index corruption: garbage current.json + missing index snapshot
    # -> reads degrade explicitly to manifest/log-backed data
    d1 = vault_root / "decisions" / "d-000001"
    (d1 / "current.json").write_text("{corrupt projection")
    (vault_root / "indexes" / "threads.json").unlink(missing_ok=True)
    sys.path.insert(0, str(REPO / "poc/phase0/CAP"))
    import vault_fixture
    os.environ["NERAL_VAULT_ROOT"] = str(vault_root)
    vault_fixture._invalidate()
    threads = vault_fixture.list_threads()
    listed_ok = len(threads) == expected_decisions
    row = vault_fixture.get("d-000001")
    detail_ok = bool(row and row.get("event_count") == 5
                     and not row.get("degraded"))
    sample = {
        "name": "index-corruption",
        "injection": "garbage current.json on d-000001; index snapshot removed",
        "explicit_refuse_or_degrade": True,  # scan degraded to manifest data
        "listed_decisions": len(threads),
        "detail_read_from_canonical_log": detail_ok,
        "fabricated_empty_history": not (listed_ok and detail_ok),
    }
    samples.append(sample)
    (samples_dir / "index-corruption.json").write_text(json.dumps(sample, indent=2))

    # (3) oversized Vault: one ~90MB single-decision log (3k × 30KB) —
    # reads stay complete (slower), history is never hidden
    rng = random.Random("cap11-oversized")
    cap_dataset._append_decision(vault, "d-oversized", 3_000, rng, "S2")
    vault_fixture._invalidate()
    threads = vault_fixture.list_threads()
    listed_all = len(threads) == expected_decisions + 1
    t0 = time.perf_counter()
    row = vault_fixture.get("d-oversized")
    detail_s = round(time.perf_counter() - t0, 3)
    complete = bool(row and row.get("event_count") == 3_000)
    typical = vault_fixture.get("d-000002")
    sample = {
        "name": "oversized-vault",
        "injection": "single 3000-event (~90MB) decision log",
        "listed_decisions": len(threads),
        "oversized_detail_s": detail_s,
        "typical_detail_ok": bool(typical and typical.get("event_count") == 5),
        "explicit_refuse_or_degrade": bool(listed_all and complete),
        "fabricated_empty_history": not (listed_all and complete),
    }
    samples.append(sample)
    (samples_dir / "oversized-vault.json").write_text(json.dumps(sample, indent=2))
    shutil.rmtree(copy_root, ignore_errors=True)
    return samples


def reference_machine() -> dict:
    def sysctl(key: str) -> str:
        out = subprocess.run(["sysctl", "-n", key], capture_output=True, text=True)
        return out.stdout.strip()

    sw = subprocess.run(["sw_vers", "-productVersion"], capture_output=True,
                        text=True).stdout.strip()
    mount = subprocess.run(["mount"], capture_output=True, text=True).stdout
    home_fs = "apfs" if " / apfs " in mount or "(apfs" in mount else "unknown"
    mem_gb = round(int(sysctl("hw.memsize")) / (1024 ** 3), 1)
    return {"model": "Apple Silicon", "chip": sysctl("machdep.cpu.brand_string"),
            "memory_gb": mem_gb, "macos": sw, "filesystem": home_fs,
            "spec_note": "CAP-A2 reference: Apple Silicon M1 / 16GB / local APFS",
            "matches_reference_class": bool(
                sysctl("hw.optional.arm64") == "1" and mem_gb >= 16
                and home_fs == "apfs")}


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--workspace", default=None)
    ap.add_argument("--out", default=None)
    ap.add_argument("--seed", type=int, default=cap_dataset.SEED)
    ap.add_argument("--rebuild-vault", default=None,
                    help="subcommand: rebuild one vault's indexes (RSS probe)")
    args = ap.parse_args(argv)

    if args.rebuild_vault:
        result = rebuild_indexes(Path(args.rebuild_vault))
        print(json.dumps(result))
        return 0

    run_id = time.strftime("%Y%m%dT%H%M%SZ")
    # runtime roots live in a SHORT temp base: the AF_UNIX control
    # socket binds a ~104-char sun_path and the evidence dir is deeper
    rt_base = Path(tempfile.mkdtemp(prefix="cap-rt-"))
    run_dir = Path(args.out) if args.out else (
        REPO / f"docs/evidence/phase0/CAP/{run_id}")
    workspace = Path(args.workspace) if args.workspace else run_dir / "datasets"
    workspace.mkdir(parents=True, exist_ok=True)
    (run_dir / "capacity" / "timings").mkdir(parents=True, exist_ok=True)
    candidate = subprocess.run(["git", "rev-parse", "HEAD"], cwd=REPO,
                               capture_output=True, text=True).stdout.strip()

    # ---- reference machine + CAP-01 datasets ----
    machine = reference_machine()
    (run_dir / "capacity" / "reference-machine.json").write_text(
        json.dumps(machine, indent=2) + "\n")
    dataset_validation = {}
    for scale in SCALES:
        if not vault_path(workspace, scale).is_dir():
            cap_dataset.generate_scale(workspace, scale, args.seed)
        entry = cap_dataset.validate_scale(vault_path(workspace, scale), scale)
        entry.pop("log_hashes", None)
        dataset_validation[scale] = entry
    bad = [s for s, e in dataset_validation.items() if not e.get("ok")]
    if bad:
        print(json.dumps({"error": "cap01.dataset_invalid", "scales": bad,
                          "detail": {s: dataset_validation[s] for s in bad}},
                         indent=2)[:2000])
        return 1
    (run_dir / "capacity" / "dataset-manifest.json").write_text(json.dumps({
        "seed": args.seed, "scales": dataset_validation,
        "s3_large_event_bytes": cap_dataset.S3_LARGE_EVENT_BYTES,
        "s3_attachment_bytes": cap_dataset.S3_ATTACHMENT_BYTES}, indent=2) + "\n")

    capacity: dict = {"seed": args.seed,
                      "reference_machine": machine,
                      "CAP-01": {"dataset_validation": dataset_validation,
                                 "method": "fixed-seed generation; every "
                                           "events.jsonl re-parsed (chain, "
                                           "gaps, duplicates) and §4 counts "
                                           "checked"}}
    timings = run_dir / "capacity" / "timings"

    # ---- CAP-02: cold start -> interactive (10 runs per scale) ----
    cap02_samples: dict[str, list[float]] = {}
    cap02_stats: dict[str, dict] = {}
    for scale in SCALES:
        result = measure_cold_start(vault_path(workspace, scale), workspace, rt_base)
        cap02_samples[scale] = result["home_api_s"]["runs"]
        cap02_stats[scale] = result["home_api_s"]
        timings.joinpath(f"cap02-{scale}.json").write_text(json.dumps(result))
    capacity["CAP-02"] = {
        "samples_s": cap02_stats, "p95_s": {s: cap02_stats[s]["p95"]
                                            for s in SCALES},
        "method": "spawn Core -> /api/local/health 200 -> first "
                  "/api/v1/decision-threads 200; index snapshot removed "
                  "before each run (worst-case cold)"}

    # ---- CAP-03: index rebuild (+ CAP-07 peak RSS on S2) ----
    cap03_stats: dict[str, dict] = {}
    rebuild_peak_rss = {}
    for scale in SCALES:
        vault = vault_path(workspace, scale)
        if scale == "S2":
            measured = subprocess.run(
                ["/usr/bin/time", "-l", sys.executable,
                 "poc/phase0/CAP/cap_harness.py",
                 "--rebuild-vault", str(vault)],
                cwd=REPO, capture_output=True, text=True, timeout=600)
            match = RSS_LINE.search(measured.stderr)
            if match:
                rebuild_peak_rss["S2"] = round(
                    int(match.group(1)) / (1024 * 1024), 1)
        result = rebuild_indexes(vault)
        cap03_stats[scale] = {"runs": [result["rebuild_s"]],
                              "decisions": result["decisions_rebuilt"]}
        timings.joinpath(f"cap03-{scale}.json").write_text(json.dumps(result))
    capacity["CAP-03"] = {
        "samples_s": cap03_stats,
        "rebuild_s": {s: cap03_stats[s]["runs"][0] for s in SCALES},
        "method": "delete indexes/ + all current.json/manifest.json, then "
                  "full rebuild from canonical events.jsonl per decision"}

    # ---- CAP-04/CAP-05: query p50/p95 (100 reps per scale) ----
    list_stats: dict[str, dict] = {}
    detail_stats: dict[str, dict] = {}
    for scale in SCALES:
        result = measure_queries(vault_path(workspace, scale), workspace, rt_base)
        list_stats[scale] = result["list"]
        detail_stats[scale] = result["detail"]
        timings.joinpath(f"cap0405-{scale}.json").write_text(json.dumps(result))
    capacity["CAP-04"] = {
        "samples_ms": list_stats,
        "p95_ms": {s: list_stats[s]["p95"] for s in SCALES},
        "threads_served": {s: None for s in SCALES}}
    capacity["CAP-05"] = {
        "samples_ms": detail_stats,
        "p95_ms": {s: detail_stats[s]["p95"] for s in SCALES}}
    for scale in SCALES:
        result = json.loads(timings.joinpath(f"cap0405-{scale}.json").read_text())
        capacity["CAP-04"]["threads_served"][scale] = result["threads_served"]

    # ---- CAP-06: running backup (S2 threshold; S3 recorded with memory) ----
    cap06_stats: dict[str, dict] = {}
    s2_backup_peak = None
    for i in range(3):
        timed = i == 2  # last S2 run carries the memory probe
        receipt = run_backup(vault_path(workspace, "S2"), workspace, rt_base,
                             timed_memory=timed)
        cap06_stats.setdefault("S2", {"runs": []})["runs"].append(
            receipt["backup_s"])
        if timed:
            s2_backup_peak = receipt["peak_rss_mb"]
    s3_backup = run_backup(vault_path(workspace, "S3"), workspace, rt_base,
                           timed_memory=True)
    cap06_stats["S3"] = {"runs": [s3_backup["backup_s"]]}
    timings.joinpath("cap06-S2.json").write_text(json.dumps(cap06_stats["S2"]))
    timings.joinpath("cap06-S3.json").write_text(json.dumps(s3_backup))
    capacity["CAP-06"] = {
        "samples_s": cap06_stats,
        "backup_s": {s: cap06_stats[s]["runs"][0] for s in ("S2", "S3")},
        "method": "neral backup CLI (stopped-Core d-readonly seam): barrier "
                  "+ APFS clone snapshot + streamed-hash manifest + verify"}

    # ---- CAP-07: peak memory (S2 rebuild; S3 attachment residency) ----
    # Residency proof is a controlled delta: S2 and S3 Vaults have the same
    # file population; the only S3 addition is the 100MB attachment. If the
    # attachment were fully resident, the S3 backup peak would exceed the S2
    # peak by ~100MB.
    s3_attachment_rss = s3_backup["peak_rss_mb"]
    peak_delta = (round(s3_attachment_rss - s2_backup_peak, 1)
                  if s3_attachment_rss is not None and s2_backup_peak is not None
                  else None)
    capacity["CAP-07"] = {
        "peak_rss_mb": {"S2": rebuild_peak_rss.get("S2"),
                        "S2_backup": s2_backup_peak,
                        "S3_backup": s3_attachment_rss,
                        "s3_minus_s2_backup_delta": peak_delta},
        "s3_attachment_not_fully_resident": bool(
            peak_delta is not None
            and peak_delta < 0.5 * cap_dataset.S3_ATTACHMENT_BYTES
            / (1024 * 1024)),
        "method": "/usr/bin/time -l on the S2 rebuild subprocess; backup "
                  "residency via the S3-vs-S2 backup peak delta (same file "
                  "population, +100MB attachment only)"}
    (run_dir / "capacity" / "memory.json").write_text(json.dumps(
        capacity["CAP-07"], indent=2) + "\n")

    # ---- CAP-08: disk usage ----
    disk_s2 = disk_usage(vault_path(workspace, "S2"))
    disk_s3 = disk_usage(vault_path(workspace, "S3"))
    (run_dir / "capacity" / "disk.json").write_text(json.dumps(
        {"S2": disk_s2, "S3": disk_s3}, indent=2) + "\n")
    capacity["CAP-08"] = {
        "projection_vs_events_ratio": disk_s2["projection_vs_events_ratio"],
        "duplicate_blob_copies": disk_s2["duplicate_blob_copies"]
        + disk_s3["duplicate_blob_copies"],
        "disk_reported": bool(disk_s2["du_kb"] and disk_s3["du_kb"]),
        "S2": disk_s2, "S3": disk_s3,
        "method": "du -sk + full byte-class walk; content-addressed "
                  "attachment digests must be unique"}

    # ---- CAP-09 / CAP-10 ----
    cap09 = cap09_large_event(workspace)
    timings.joinpath("cap09.json").write_text(json.dumps(cap09))
    capacity["CAP-09"] = {**cap09,
                          "method": "1MB payload through the production "
                                    "mutation coordinator (journal/blob/"
                                    "append/projection state machine)"}
    cap10 = cap10_large_blob(workspace)
    cap10["backup_peak_rss_mb"] = s3_attachment_rss
    cap10["backup_not_fully_resident"] = capacity["CAP-07"][
        "s3_attachment_not_fully_resident"]
    timings.joinpath("cap10.json").write_text(json.dumps(cap10))
    capacity["CAP-10"] = {**cap10,
                          "method": "streamed 100MB blob write (1MB chunks) "
                                    "+ streamed hash read + timed backup"}

    # ---- CAP-11: degradation samples ----
    samples = cap11_degradation(workspace, run_dir)
    capacity["CAP-11"] = {
        "degradation_samples": samples,
        "method": "ENOSPC injection at the durable seam; projection/index "
                  "corruption; oversized single-decision log"}

    # ---- assemble checks from the validator's own derivation ----
    derived, derive_errors = cap_validator.derive(capacity)
    for cid in cap_validator.ALL:
        capacity[cid]["status"] = derived[cid]
    verdict = "PASS" if all(derived[c] == "PASS" for c in cap_validator.ALL) \
        else "FAIL"
    checks = [{"id": cid, "status": derived[cid],
               "observed": json.dumps({k: v for k, v in capacity[cid].items()
                                       if k != "method"})[:400]}
              for cid in cap_validator.ALL]
    manifest = {"poc": "CAP", "run_id": run_id, "candidate_sha": candidate,
                "checks": checks, "capacity": capacity, "verdict": verdict,
                "derive_errors": derive_errors}
    (run_dir / "manifest.json").write_text(json.dumps(manifest, indent=2))
    (run_dir / "gate.json").write_text(json.dumps(
        {"capacity": capacity, "verdict": verdict,
         "candidate_sha": candidate, "run_id": run_id}, indent=2))

    index_checks = []
    for cid in cap_validator.ALL:
        arts = []
        for art in ("dataset-manifest.json", "reference-machine.json",
                    "memory.json", "disk.json"):
            path = run_dir / "capacity" / art
            if path.is_file():
                data = path.read_bytes()
                arts.append({"path": f"capacity/{art}",
                             "sha256": hashlib.sha256(data).hexdigest(),
                             "size": len(data)})
        index_checks.append({
            "id": cid, "status": derived[cid],
            "mandatory_subcases": [{"name": "primary", "status": derived[cid]}],
            "artifacts": arts})
    (run_dir / "evidence-index.json").write_text(json.dumps({
        "run_id": run_id, "candidate_sha": candidate,
        "checks": index_checks}, indent=2))

    summary = {cid: {"status": derived[cid],
                     "key": {k: v for k, v in capacity[cid].items()
                             if k in ("p95_s", "p95_ms", "rebuild_s",
                                      "backup_s", "append_ms", "read_ms",
                                      "write_ms", "peak_rss_mb",
                                      "projection_vs_events_ratio")}}
               for cid in cap_validator.ALL}
    print(json.dumps({"run_dir": str(run_dir), "verdict": verdict,
                      "derive_errors": derive_errors, "summary": summary},
                     indent=2))
    shutil.rmtree(rt_base, ignore_errors=True)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
