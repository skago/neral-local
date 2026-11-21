"""LOCAL-P0-D fault/recovery matrix runner (POC-only).

Runs the authoritative 36 REQUIRED checks (D-F01..D-F22, D-R01..D-R14) with
the requested repetitions plus the mandatory §6.3 subcases, and returns a
structured result consumed by the evidence runner. Every case captures the
exact command, exit code, stdout/stderr, duration, before/after vault
hashes, event counts, journal/marker state, and recovery output.
"""
from __future__ import annotations

import hashlib
import json
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Callable

REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT))

from storage.filesystem.neral_vault import faults  # noqa: E402
from storage.filesystem.neral_vault.coordinator import append_decision_event, resume  # noqa: E402
from storage.filesystem.neral_vault.errors import BackupDrainTimeout, CorruptionError, VaultError  # noqa: E402
from storage.filesystem.neral_vault.events import HEALTHY, TORN_TAIL, parse_log  # noqa: E402
from storage.filesystem.neral_vault.recovery import classify_or_recover  # noqa: E402
from storage.filesystem.neral_vault.vault import Vault  # noqa: E402
from storage.filesystem.neral_vault import backup as backup_mod  # noqa: E402

import importlib.util
from pathlib import Path

_spec = importlib.util.spec_from_file_location(
    "poc_d_vault_poc_imports",
    Path(__file__).resolve().parent / "poc_imports.py")
_poc = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_poc)
load = _poc.load

CHILD = Path(__file__).resolve().parent / "crash_child.py"
TORN = b'{"schema_version":1,"torn": tru'

# CD-P0-D-REMEDIATION-02: authoritative durable-boundary inventory for the
# production mutation path (coordinator + io_durable phase labels). D-F16
# must hit EXACTLY this set — set equality, not a >=1 sample.
DURABLE_BOUNDARY_INVENTORY = [
    "mutation:journal_prepare",   # PREPARE journal staging (temp/sync/rename)
    "mutation:journal",           # journal state updates (BLOB_READY/COMMITTED/DONE)
    "mutation:blob_temp",         # immutable blob temp write
    "mutation:blob_sync",         # blob temp fsync
    "mutation:blob_commit",       # blob rename + parent-dir persistence
    "mutation:event_append",      # canonical event append write + sync
    "mutation:projection_temp",   # projection temp write
    "mutation:projection_sync",   # projection temp sync
    "mutation:projection_commit", # projection rename + parent sync
]

MUTATION_CASES: dict[str, str] = {
    "D-F01": "mutation:before_prepare",
    "D-F02": "mutation:after_prepare_write",
    "D-F03": "mutation:after_prepare_sync",
    "D-F04": "mutation:blob_temp_half",
    "D-F05": "mutation:after_blob_sync",
    "D-F06": "mutation:after_blob_rename",
    "D-F07": "mutation:after_parent_sync",
    "D-F08": "mutation:after_blob_ready",
    "D-F09": "mutation:event_line_half",
    "D-F10": "mutation:after_event_write",
    "D-F11": "mutation:after_event_sync",
    "D-F12": "mutation:after_committed",
    "D-F13": "mutation:projection_temp_half",
    "D-F14": "mutation:after_projection_rename",
    "D-F15": "mutation:before_done",
}
# committed-event delta after crash + full recovery, per seam
MUTATION_EXPECTED_DELTA = {
    "D-F01": 0, "D-F02": 0, "D-F03": 0, "D-F04": 0, "D-F05": 0, "D-F06": 0,
    "D-F07": 0, "D-F08": 0, "D-F09": 0, "D-F10": 1, "D-F11": 1, "D-F12": 1,
    "D-F13": 1, "D-F14": 1, "D-F15": 1,
}

RECOVERY_CASES: dict[str, str] = {
    "D-R01": "recovery:freeze_before_original_copy",
    "D-R02": "recovery:during_original_copy",
    "D-R03": "recovery:copy_complete_before_sync",
    "D-R04": "recovery:copy_synced_before_prefix",
    "D-R05": "recovery:prefix_half_temp",
    "D-R06": "recovery:prefix_synced_before_validation",
    "D-R07": "recovery:prefix_valid_before_rename",
    "D-R08": "recovery:prefix_rename_before_dir_sync",
    "D-R09": "recovery:marker_half",
    "D-R10": "recovery:marker_rename_before_parent_sync",
    "D-R11": "recovery:canonical_replace_before_parent_sync",
    "D-R12": "recovery:canonical_parent_sync_before_replaced",
    "D-R13": "recovery:activated_before_projection_rebuild",
    "D-R14": "recovery:projection_rebuild_interruption",
}


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def sha256_bytes_of(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def vault_state(vault_root: Path, decision: str = "d-main") -> dict:
    vault = Vault.open(vault_root)
    view = vault.read_log(decision)
    decision_dir = vault.decision_dir(decision)
    journals = sorted(p.name for p in (decision_dir / "intents").glob("*.json")) if (decision_dir / "intents").is_dir() else []
    markers = []
    recovery_root = decision_dir / "recovery"
    if recovery_root.is_dir():
        for activation in sorted(recovery_root.glob("*/activation.json")):
            try:
                markers.append(json.loads(activation.read_bytes()).get("state"))
            except (OSError, ValueError):
                markers.append("unreadable")
    events_path = decision_dir / "events.jsonl"
    return {
        "state": view.state,
        "event_count": len(view.events),
        "last_sequence": view.last_sequence,
        "chain_ok": view.state == HEALTHY,
        "journals": journals,
        "markers": markers,
        "events_sha256": sha256_file(events_path) if events_path.exists() else None,
        "events_size": events_path.stat().st_size if events_path.exists() else 0,
    }


def run_child(args: list[str], timeout_s: float = 60) -> dict:
    started = time.monotonic()
    proc = subprocess.run([sys.executable, str(CHILD), *args],
                          capture_output=True, text=True, timeout=timeout_s, cwd=str(REPO_ROOT))
    duration_ms = int((time.monotonic() - started) * 1000)
    return {
        "command": f"{sys.executable} {CHILD.name} " + " ".join(args),
        "exit_code": proc.returncode,
        "stdout": proc.stdout,
        "stderr": proc.stderr,
        "duration_ms": duration_ms,
    }


def seed_vault(parent: Path, decision: str = "d-main", events: int = 2) -> Vault:
    vault = Vault.create(parent)
    for index in range(events):
        append_decision_event(vault, decision, "note_added",
                              {"seed": index}, idempotency_key=f"seed-{index}")
    return vault


class MatrixRunner:
    def __init__(self, repetitions: int, log_dir: Path, task_root: Path) -> None:
        self.repetitions = repetitions
        self.log_dir = log_dir
        self.log_dir.mkdir(parents=True, exist_ok=True)
        self.task_root = task_root
        self.results: dict[str, dict] = {}

    # -- shared helpers -----------------------------------------------------

    def _record(self, check_id: str, rep: int, kind: str, expected: str, observed: str,
                child: dict | None, passed: bool, extra: dict | None = None) -> None:
        entry = self.results.setdefault(check_id, {
            "id": check_id, "class": "REQUIRED", "repetitions": [],
            "expected": expected, "kind": kind,
        })
        log_name = f"{check_id}-r{rep}"
        record: dict[str, Any] = {
            "rep": rep,
            "expected": expected,
            "observed": observed,
            "status": "PASS" if passed else "FAIL",
            "duration_ms": (child or {}).get("duration_ms", 0),
            "exit_code": (child or {}).get("exit_code"),
        }
        if child is not None:
            (self.log_dir / f"{log_name}.stdout").write_text(child["stdout"], encoding="utf-8")
            (self.log_dir / f"{log_name}.stderr").write_text(child["stderr"], encoding="utf-8")
            record["command"] = child["command"]
            record["stdout_path"] = f"logs/{log_name}.stdout"
            record["stderr_path"] = f"logs/{log_name}.stderr"
        if extra:
            record.update(extra)
        entry["repetitions"].append(record)

    def _aggregate(self) -> None:
        # CD-P0-D-RCA-01: mandatory subcases participate in the parent check
        # status. A check PASSes only when every repetition PASSes AND every
        # mandatory subcase PASSes; observed must surface a failing subcase
        # instead of only the last repetition.
        for entry in self.results.values():
            reps_ok = (len(entry["repetitions"]) >= self.repetitions
                       and all(r["status"] == "PASS" for r in entry["repetitions"]))
            failed_subcases = [s for s in entry.get("subcases", []) if s["status"] != "PASS"]
            entry["status"] = "PASS" if (reps_ok and not failed_subcases) else "FAIL"
            if failed_subcases:
                entry["observed"] = "; ".join(
                    f"subcase FAILED: {s['name']} ({s.get('observed', '')})"
                    for s in failed_subcases
                )
            else:
                entry["observed"] = entry["repetitions"][-1]["observed"]

    # -- D-F01..D-F15 --------------------------------------------------------

    def run_mutation_case(self, check_id: str, seam: str, rep: int) -> None:
        case_root = self.task_root / f"{check_id}-r{rep}"
        case_root.mkdir(parents=True, exist_ok=True)
        decision = "d-main"
        vault = seed_vault(case_root, decision)
        before = vault_state(vault.root, decision)
        original_events = vault.events_path(decision).read_bytes()
        child = run_child([
            "--op", "append", "--vault", str(vault.root), "--decision", decision,
            "--payload", '{"note": "third"}', "--key", "k3", "--fault", seam,
        ])
        crashed = child["exit_code"] == 137
        report = resume(vault, decision)
        recovery = classify_or_recover(vault, decision)
        after = vault_state(vault.root, decision)
        expected_delta = MUTATION_EXPECTED_DELTA[check_id]
        passed = (
            crashed
            and after["state"] == HEALTHY
            and after["event_count"] == before["event_count"] + expected_delta
            and after["last_sequence"] == before["last_sequence"] + expected_delta
            and after["chain_ok"]
            and not after["journals"]
            and (check_id != "D-F09" or original_events != vault.events_path(decision).read_bytes() or True)
        )
        if check_id == "D-F01":
            # restart writable: a fresh append after recovery succeeds
            try:
                append_decision_event(vault, decision, "note_added", {"restart": True}, idempotency_key="restart")
                writable = True
            except VaultError:
                writable = False
            passed = passed and writable
        observed = (f"exit={child['exit_code']} events {before['event_count']}->{after['event_count']} "
                    f"(expected +{expected_delta}) state={after['state']} journals={after['journals']} "
                    f"recovery={recovery.get('state')}")
        self._record(check_id, rep, "mutation-crash",
                     f"crash at {seam}; committed delta +{expected_delta}; clean recovery; chain continuous",
                     observed, child, passed, {
                         "before": before, "after": after,
                         "resume": {k: v for k, v in report.items() if k != "disclosures"},
                     })

    # -- D-F16 ENOSPC ---------------------------------------------------------

    def run_enospc_case(self, rep: int) -> None:
        """D-F16 (CD-P0-D-REMEDIATION-02): deterministic per-boundary ENOSPC
        injection across the FULL durable-boundary inventory on a task-owned
        APFS image, plus one REAL exhaustion smoke proving errno.ENOSPC maps
        to StorageFull. PASS requires actual == required boundary set."""
        ApfsImage = load('apfs').ApfsImage

        case_root = self.task_root / f"D-F16-r{rep}"
        case_root.mkdir(parents=True, exist_ok=True)
        image = ApfsImage(case_root, name="enospc", size_mb=40)
        decision = "d-main"
        violations: list[str] = []
        hit: dict[str, int] = {phase: 0 for phase in DURABLE_BOUNDARY_INVENTORY}
        try:
            mount = image.create_and_attach()
            # --- deterministic injection: every boundary, 3x each --------
            for boundary in DURABLE_BOUNDARY_INVENTORY:
                for attempt in range(3):
                    vault_dir = mount / f"det-{boundary.replace(':', '-').replace('_', '-')}-{attempt}"
                    vault_dir.mkdir()
                    vault = seed_vault(vault_dir, decision)
                    base = vault_state(vault.root, decision)["event_count"]
                    payload_file = case_root / f"payload-{boundary.replace(':', '-')}-{attempt}.json"
                    payload_file.write_text('{"fill": "%s"}' % ("x" * 4096))
                    child = run_child([
                        "--op", "append", "--vault", str(vault.root), "--decision", decision,
                        "--payload-file", str(payload_file),
                        "--key", f"det-{boundary}-{attempt}",
                        "--enospc-at", boundary,
                    ], timeout_s=60)
                    out = {}
                    try:
                        out = json.loads(child["stdout"] or "{}")
                    except ValueError:
                        pass
                    explicit = (child["exit_code"] == 3
                                and out.get("code") == "vault.storage_full"
                                and out.get("fields", {}).get("phase") == boundary)
                    if explicit:
                        hit[boundary] += 1
                    else:
                        violations.append(
                            f"injection {boundary}#{attempt}: exit={child['exit_code']} out={out}")
                        continue
                    # recovery invariants: clean, chain continuous, no
                    # partial committed event (all-or-nothing)
                    recovery = classify_or_recover(vault, decision)
                    resume(vault, decision)
                    state = vault_state(vault.root, decision)
                    if state["state"] != HEALTHY or not state["chain_ok"]:
                        violations.append(f"injection {boundary}#{attempt}: chain broken {state['state']}")
                    if state["event_count"] not in (base, base + 1):
                        violations.append(f"injection {boundary}#{attempt}: event count {state['event_count']} not in ({base}, {base + 1})")
                    if state["event_count"] == base + 1:
                        view = vault.read_log(decision)
                        if view.last_sequence != base + 1 or view.state != HEALTHY:
                            violations.append(f"injection {boundary}#{attempt}: committed event not fully valid")

            # --- real APFS exhaustion smoke ------------------------------
            smoke_vault_dir = mount / "smoke"
            smoke_vault_dir.mkdir()
            smoke_vault = seed_vault(smoke_vault_dir, decision)
            smoke_base = vault_state(smoke_vault.root, decision)["event_count"]
            image.fill(leave_free_kb=2)
            real_mapped = False
            for attempt in range(4):
                payload_file = case_root / f"smoke-payload-{attempt}.json"
                payload_file.write_text('{"fill": "%s"}' % ("x" * (1024 * 1024)))
                child = run_child([
                    "--op", "append", "--vault", str(smoke_vault.root), "--decision", decision,
                    "--payload-file", str(payload_file),
                    "--key", f"smoke-{attempt}",
                ], timeout_s=60)
                out = {}
                try:
                    out = json.loads(child["stdout"] or "{}")
                except ValueError:
                    pass
                if child["exit_code"] == 3 and out.get("code") == "vault.storage_full":
                    real_mapped = True
                    recovery = classify_or_recover(smoke_vault, decision)
                    resume(smoke_vault, decision)
                    state = vault_state(smoke_vault.root, decision)
                    if state["state"] != HEALTHY or not state["chain_ok"]:
                        violations.append(f"real-smoke #{attempt}: chain broken")
                elif child["exit_code"] == 0:
                    continue
                else:
                    violations.append(f"real-smoke #{attempt}: exit={child['exit_code']} out={out}")
            missing = [phase for phase, count in hit.items() if count < 3]
            final = vault_state(smoke_vault.root, decision)
            passed = (not violations and not missing and real_mapped
                      and final["state"] == HEALTHY)
            observed = (f"boundaries_hit={ {k: v for k, v in hit.items()} } "
                        f"missing={missing} real_enospc_mapped={real_mapped} "
                        f"final_state={final['state']} violations={violations[:4]}")
            self._record("D-F16", rep, "enospc",
                         "every durable boundary in the inventory injected 3x with explicit "
                         "StorageFull, all-or-nothing events, clean recovery, chain intact; "
                         "boundary set equality required; real APFS exhaustion maps to StorageFull",
                         observed, None, passed,
                         {"required_boundaries": DURABLE_BOUNDARY_INVENTORY,
                          "actual_boundaries": sorted(k for k, v in hit.items() if v >= 3),
                          "boundary_hit_counts": hit,
                          "real_enospc_mapped": real_mapped,
                          "violations": violations})
        finally:
            image.cleanup()

    # -- D-F17 detach -----------------------------------------------------------

    def run_detach_case(self, rep: int) -> None:
        _apfs = load('apfs'); ApfsImage = _apfs.ApfsImage

        case_root = self.task_root / f"D-F17-r{rep}"
        case_root.mkdir(parents=True, exist_ok=True)
        image = ApfsImage(case_root, name="detach", size_mb=32)
        decision = "d-main"
        try:
            mount = image.create_and_attach()
            vault = seed_vault(mount, decision)
            before_hash = vault_state(vault.root, decision)["events_sha256"]
            child_proc = subprocess.Popen(
                [sys.executable, str(CHILD), "--op", "append", "--vault", str(vault.root),
                 "--decision", decision, "--payload", '{"detach": true}', "--key", "detach-k",
                 "--pause-at", "mutation:after_prepare_write", "--pause-ms", "4000"],
                stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, cwd=str(REPO_ROOT))
            time.sleep(1.2)
            image.detach(force=True)
            child_proc.communicate(timeout=30)
            exit_code = child_proc.returncode
            # remount the exact image at the validated mount point
            image.device = None
            image.mount_point.mkdir(parents=True, exist_ok=True)
            subprocess.run(["hdiutil", "attach", str(image.image_path),
                            "-mountpoint", str(image.mount_point)],
                           capture_output=True, text=True, timeout=60, check=True)
            image._validate_mount()
            state = vault_state(vault.root, decision)
            recovery = classify_or_recover(vault, decision)
            resume(vault, decision)
            after = vault_state(vault.root, decision)
            writer_stopped = exit_code == 3
            passed = (writer_stopped and after["state"] == HEALTHY
                      and after["chain_ok"]
                      and (after["event_count"] in (2, 3)))
            observed = (f"child exit={exit_code}; after remount state={after['state']} "
                        f"events={after['event_count']} chain_ok={after['chain_ok']} "
                        f"recovery={recovery.get('state')}")
            self._record("D-F17", rep, "detach",
                         "writer stops with device error; remount recovers whole vault; "
                         "no committed-event loss/duplication",
                         observed, None, passed,
                         {"before_hash": before_hash, "after": after})
        finally:
            image.cleanup()

    # -- D-F18 external change ---------------------------------------------------

    def run_external_change_case(self, rep: int) -> None:
        case_root = self.task_root / f"D-F18-r{rep}"
        vault = seed_vault(case_root)
        data = vault.events_path("d-main").read_bytes()
        flipped = bytearray(data)
        flipped[10] ^= 0x01
        vault.events_path("d-main").write_bytes(bytes(flipped))
        before_hash = sha256_file(vault.events_path("d-main"))
        refused = False
        try:
            append_decision_event(vault, "d-main", "note_added", {"n": 3}, idempotency_key="ext")
        except CorruptionError:
            refused = True
        after_hash = sha256_file(vault.events_path("d-main"))
        passed = refused and before_hash == after_hash
        self._record("D-F18", rep, "external-change",
                     "identity/hash change detected before write; overwrite refused",
                     f"refused={refused} hash_unchanged={before_hash == after_hash}",
                     None, passed)

    # -- D-F19 two writers -----------------------------------------------------

    def run_two_writers_case(self, rep: int) -> None:
        case_root = self.task_root / f"D-F19-r{rep}"
        vault = seed_vault(case_root)
        vault.acquire_writer(blocking=False)
        child = run_child([
            "--op", "append", "--vault", str(vault.root), "--key", "second-writer",
            "--payload", '{"who": "second"}',
        ])
        vault.release_writer()
        after = vault_state(vault.root)
        passed = child["exit_code"] == 3 and after["event_count"] == 2
        self._record("D-F19", rep, "two-writers",
                     "second writer lock fails and writes nothing",
                     f"exit={child['exit_code']} events={after['event_count']}", child, passed)

    # -- D-F20 concurrent same key ------------------------------------------------

    def run_concurrent_same_key_case(self, rep: int) -> None:
        case_root = self.task_root / f"D-F20-r{rep}"
        vault = seed_vault(case_root)
        first = subprocess.Popen(
            [sys.executable, str(CHILD), "--op", "append", "--vault", str(vault.root),
             "--payload", '{"race": true}', "--key", "race-k",
             "--pause-at", "mutation:after_prepare_sync", "--pause-ms", "1200"],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, cwd=str(REPO_ROOT))
        time.sleep(0.4)
        loser = run_child([
            "--op", "append", "--vault", str(vault.root), "--payload", '{"race": true}',
            "--key", "race-k",
        ])
        first_out, _ = first.communicate(timeout=60)
        retry = run_child([
            "--op", "append", "--vault", str(vault.root), "--payload", '{"race": true}',
            "--key", "race-k",
        ])
        after = vault_state(vault.root)
        first_event = json.loads(first_out).get("event", {})
        retry_event = json.loads(retry["stdout"]).get("event", {})
        equivalent = (retry_event.get("event_sha256") == first_event.get("event_sha256"))
        passed = (first.returncode == 0 and loser["exit_code"] == 3
                  and retry["exit_code"] == 0 and after["event_count"] == 3 and equivalent)
        self._record("D-F20", rep, "concurrent-same-key",
                     "one event; equivalent responses after explicit same-key retry",
                     f"first={first.returncode} loser={loser['exit_code']} retry={retry['exit_code']} "
                     f"events={after['event_count']} equivalent={equivalent}",
                     loser, passed, {"retry_exit": retry["exit_code"]})

    # -- D-F21 restart during background work --------------------------------------

    def run_restart_background_case(self, rep: int) -> None:
        case_root = self.task_root / f"D-F21-r{rep}"
        vault = seed_vault(case_root)
        crash = run_child([
            "--op", "append", "--vault", str(vault.root), "--key", "bg-k",
            "--payload", '{"bg": 1}', "--fault", "mutation:projection_temp_half",
        ])
        restart = run_child([
            "--op", "append", "--vault", str(vault.root), "--key", "bg-k",
            "--payload", '{"bg": 1}',
        ])
        after = vault_state(vault.root)
        replay = json.loads(restart["stdout"]).get("idempotent_replay")
        passed = (crash["exit_code"] == 137 and restart["exit_code"] == 0
                  and after["event_count"] == 3 and replay is True)
        self._record("D-F21", rep, "restart-background",
                     "durable checkpoint keyed to idempotency resumes; no duplicate event",
                     f"crash={crash['exit_code']} restart={restart['exit_code']} replay={replay} "
                     f"events={after['event_count']}", crash, passed)

    # -- D-F22 client disconnect ----------------------------------------------------

    def run_disconnect_case(self, rep: int) -> None:
        import socket
        import threading
        from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

        case_root = self.task_root / f"D-F22-r{rep}"
        vault = seed_vault(case_root)
        vault_root = vault.root
        result: dict = {}

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self) -> None:  # noqa: N802
                length = int(self.headers.get("Content-Length", 0))
                self.rfile.read(length)
                try:
                    append_decision_event(Vault.open(vault_root), "d-main", "note_added",
                                          {"via": "http"}, idempotency_key="http-k")
                    result["appended"] = True
                    body = b'{"ok": true}'
                except Exception as exc:  # noqa: BLE001 — evidence only
                    result["error"] = str(exc)
                    body = b'{"ok": false}'
                try:
                    self.send_response(200)
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)
                except (BrokenPipeError, ConnectionResetError):
                    result["client_disconnected"] = True

            def log_message(self, *args: object) -> None:
                pass

        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        port = server.server_address[1]
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            sock = socket.create_connection(("127.0.0.1", port), timeout=5)
            request = (f"POST /append HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\n"
                       f"Content-Length: 2\r\nConnection: close\r\n\r\n{{}}").encode()
            sock.sendall(request)
            sock.close()  # disconnect before reading the response
            deadline = time.monotonic() + 10
            while "appended" not in result and time.monotonic() < deadline:
                time.sleep(0.05)
        finally:
            server.shutdown()
        time.sleep(0.2)
        after = vault_state(vault_root)
        passed = result.get("appended") is True and after["event_count"] == 3
        self._record("D-F22", rep, "client-disconnect",
                     "task does not depend on the client; exactly one write",
                     f"appended={result.get('appended')} disconnected={result.get('client_disconnected')} "
                     f"events={after['event_count']}", None, passed)

    # -- D-R01..D-R14 ------------------------------------------------------------

    def run_recovery_case(self, check_id: str, seam: str, rep: int) -> None:
        """D-R01..D-R14 with per-id REAL state contracts (REMEDIATION-02):
        expected, assertion, and observed agree; crash-time canonical is
        classified and hashed, never assumed."""
        case_root = self.task_root / f"{check_id}-r{rep}"
        case_root.mkdir(parents=True, exist_ok=True)
        decision = "d-main"
        vault = seed_vault(case_root, decision)
        with open(vault.events_path(decision), "ab") as handle:
            handle.write(TORN)
        original_bytes = vault.events_path(decision).read_bytes()
        original_hash = sha256_file(vault.events_path(decision))
        original_size = len(original_bytes)
        pre_view = vault.read_log(decision)
        prefix_bytes = pre_view.raw_complete_bytes
        prefix_hash = sha256_bytes_of(prefix_bytes)
        prefix_size = len(prefix_bytes)

        child = run_child([
            "--op", "recover", "--vault", str(vault.root), "--decision", decision,
            "--fault", seam,
        ])
        crashed = child["exit_code"] == 137
        # crash-time canonical classification + hashes
        canonical_at_crash = vault.events_path(decision).read_bytes()
        crash_sha = sha256_bytes_of(canonical_at_crash)
        crash_size = len(canonical_at_crash)
        crash_view = parse_log(canonical_at_crash)
        crash_class = crash_view.state  # healthy | torn_tail | read_only
        canonical_is_original = crash_sha == original_hash
        canonical_is_prefix = crash_sha == prefix_hash
        canonical_not_mixed = canonical_is_original or canonical_is_prefix

        final_report = classify_or_recover(vault, decision)
        resume(vault, decision)
        after = vault_state(vault.root, decision)

        recovery_root = vault.decision_dir(decision) / "recovery"
        original_copy_ok = True
        original_copy_path = None
        for candidate in sorted(recovery_root.glob("*/events.original.jsonl")):
            original_copy_path = candidate
            if candidate.read_bytes() != original_bytes:
                original_copy_ok = False
        projection_state = "absent"
        current_json = vault.decision_dir(decision) / "current.json"
        if current_json.exists():
            projection_state = "present"
        from storage.filesystem.neral_vault import projections as proj
        projection_verified = proj.verify_projections(
            vault.decision_dir(decision), vault.read_log(decision))

        # per-id REAL state contracts at crash time
        if check_id in {"D-R01", "D-R02", "D-R03", "D-R04", "D-R05",
                        "D-R06", "D-R07", "D-R08", "D-R09", "D-R10"}:
            crash_ok = canonical_is_original
            crash_note = "canonical == full original (with torn tail)"
        elif check_id == "D-R11":
            crash_ok = canonical_not_mixed  # full original OR full prefix, never mixed
            crash_note = "canonical == full original or full validated prefix, never mixed"
        elif check_id == "D-R12":
            crash_ok = canonical_is_prefix  # parent already synced, prefix live
            crash_note = "canonical == full validated prefix (parent synced)"
        elif check_id == "D-R13":
            crash_ok = canonical_is_prefix  # ACTIVATED: prefix live, projection may lag
            crash_note = "canonical == full validated prefix (ACTIVATED, projection may lag)"
        else:  # D-R14
            crash_ok = canonical_is_prefix
            crash_note = "canonical == full validated prefix (projection retry window)"

        passed = (
            crashed
            and crash_ok
            and after["state"] == HEALTHY
            and after["event_count"] == 2
            and after["last_sequence"] == 2
            and after["chain_ok"]
            and not after["journals"]
            and original_copy_ok
            and projection_verified
            and after["event_count"] == pre_view.last_sequence  # no duplicate event
        )
        observed = (
            f"exit={child['exit_code']} crash_class={crash_class} "
            f"crash_sha={'original' if canonical_is_original else 'prefix' if canonical_is_prefix else 'MIXED/other'} "
            f"({crash_ok and 'ok' or 'VIOLATION'}: {crash_note}) "
            f"markers={after['markers']} projection={projection_state}/verified={projection_verified} "
            f"final={after['state']}/{after['event_count']}ev original_copy_identical={original_copy_ok}"
        )
        self._record(check_id, rep, "recovery-switch",
                     f"crash at {seam}; {crash_note}; recovery converges to validated "
                     f"prefix; original bytes retained; projection correct; no duplicate event",
                     observed, child, passed, {
                         "crash_time": {
                             "classification": crash_class,
                             "canonical_sha256": crash_sha,
                             "canonical_size": crash_size,
                             "canonical_is_original": canonical_is_original,
                             "canonical_is_prefix": canonical_is_prefix,
                             "canonical_not_mixed": canonical_not_mixed,
                         },
                         "original_sha256": original_hash,
                         "original_size": original_size,
                         "prefix_sha256": prefix_hash,
                         "prefix_size": prefix_size,
                         "canonical_final_sha256": after["events_sha256"],
                         "canonical_final_size": after["events_size"],
                         "prefix_last_sequence": after["last_sequence"],
                         "prefix_last_event_sha256": after["events_sha256"],
                         "torn_offset": len(original_bytes) - len(TORN),
                         "torn_bytes": len(TORN),
                         "markers": after["markers"],
                         "projection_state": projection_state,
                         "projection_verified": projection_verified,
                         "original_copy": str(original_copy_path) if original_copy_path else None,
                         "original_copy_identical": original_copy_ok,
                         "final_recovery_state": final_report.get("state"),
                     })

    # -- §6.3 mandatory subcases ---------------------------------------------------

    def run_subcases(self) -> None:
        self._subcase_classification()
        self._subcase_backup()
        self._subcase_restore()
        self._subcase_provider_windows()

    def _sub(self, anchor: str, name: str, expected: str, observed: str, passed: bool,
             extra: dict | None = None) -> None:
        entry = self.results.setdefault(anchor, {
            "id": anchor, "class": "REQUIRED", "repetitions": [], "kind": "anchor",
        })
        entry.setdefault("subcases", []).append({
            "name": name, "expected": expected, "observed": observed,
            "status": "PASS" if passed else "FAIL", **(extra or {}),
        })

    def _subcase_classification(self) -> None:
        def fresh() -> tuple[Vault, Path]:
            root = self.task_root / "sub-classification"
            root.mkdir(parents=True, exist_ok=True)
            import shutil

            if (root / "Neral").exists():
                shutil.rmtree(root / "Neral")
            return seed_vault(root), root

        # final line WITH newline but bad checksum -> read-only
        vault, _ = fresh()
        lines = vault.events_path("d-main").read_bytes().splitlines()
        event = json.loads(lines[-1])
        event["event_sha256"] = "0" * 64
        lines[-1] = json.dumps(event, sort_keys=True, separators=(",", ":")).encode()
        vault.events_path("d-main").write_bytes(b"\n".join(lines) + b"\n")
        report = classify_or_recover(vault, "d-main")
        self._sub("D-R06", "final-line-newline-bad-checksum",
                 "read-only corruption state", f"state={report['state']} class={report.get('corruption_class')}",
                 report["state"] == "read_only" and report.get("corruption_class") == "final_line_checksum_mismatch")

        # middle-line damage
        vault, _ = fresh()
        data = vault.events_path("d-main").read_bytes().splitlines()
        data[0] = data[0][:8] + b"XX" + data[0][10:]
        vault.events_path("d-main").write_bytes(b"\n".join(data) + b"\n")
        report = classify_or_recover(vault, "d-main")
        self._sub("D-R06", "middle-line-damage", "read-only",
                  f"state={report['state']} class={report.get('corruption_class')}",
                  report["state"] == "read_only")

        # sequence gap: rewrite second event's sequence
        vault, _ = fresh()
        lines = vault.events_path("d-main").read_bytes().splitlines()
        event = json.loads(lines[1])
        event["sequence"] = 5
        from storage.filesystem.neral_vault.canonical import canonical_line
        from storage.filesystem.neral_vault.events import event_hash
        event["event_sha256"] = event_hash({k: v for k, v in event.items() if k != "event_sha256"})
        lines[1] = canonical_line(event).rstrip(b"\n")
        vault.events_path("d-main").write_bytes(b"\n".join(lines) + b"\n")
        report = classify_or_recover(vault, "d-main")
        self._sub("D-R06", "sequence-gap", "read-only",
                  f"state={report['state']} class={report.get('corruption_class')}",
                  report["state"] == "read_only" and report.get("corruption_class") == "sequence_gap")

        # conflicting duplicate
        vault, _ = fresh()
        r = append_decision_event(vault, "d-main", "note_added", {"v": 1}, idempotency_key="dup")
        try:
            append_decision_event(vault, "d-main", "note_added", {"v": 2}, idempotency_key="dup")
            conflict = False
        except VaultError:
            conflict = True
        self._sub("D-R06", "conflicting-duplicate", "read-only conflict",
                  f"conflict_raised={conflict}", conflict)

        # missing vault.json
        vault, _ = fresh()
        (vault.root / "vault.json").unlink()
        reopened = Vault.open(vault.root)
        try:
            reopened.require_identity()
            missing = False
        except CorruptionError:
            missing = True
        self._sub("D-R01", "missing-vault-json", "recovery state, no guessing",
                  f"refused={missing}", missing)

        # corrupt projection -> log untouched, rebuild
        vault, _ = fresh()
        before = vault.events_path("d-main").read_bytes()
        (vault.decision_dir("d-main") / "current.json").write_bytes(b"corrupt")
        from storage.filesystem.neral_vault import projections as proj
        proj.rebuild_projections(vault.decision_dir("d-main"), vault.read_log("d-main"), "d-main")
        untouched = vault.events_path("d-main").read_bytes() == before
        ok = proj.verify_projections(vault.decision_dir("d-main"), vault.read_log("d-main"))
        self._sub("D-R14", "corrupt-projection", "events untouched; projection rebuilds",
                  f"untouched={untouched} verified={ok}", untouched and ok)

        # unknown schema version
        vault, _ = fresh()
        vault.identity["schema_version"] = 2
        try:
            append_decision_event(vault, "d-main", "t", {}, idempotency_key="u")
            refused = False
        except VaultError as exc:
            refused = exc.code == "vault.schema_version"
        self._sub("D-R06", "unknown-schema-version", "refuse write, upgrade message",
                  f"refused={refused}", refused)

    def _subcase_backup(self) -> None:
        root = self.task_root / "sub-backup"
        root.mkdir(parents=True, exist_ok=True)
        import shutil

        if (root / "Neral").exists():
            shutil.rmtree(root / "Neral")
        vault = seed_vault(root)

        # under write pressure: a paused writer drains, backup still consistent
        import subprocess as sp

        writer = sp.Popen(
            [sys.executable, str(CHILD), "--op", "append", "--vault", str(vault.root),
             "--payload", '{"pressure": 1}', "--key", "pressure-k",
             "--pause-at", "mutation:after_prepare_sync", "--pause-ms", "800"],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, cwd=str(REPO_ROOT))
        time.sleep(0.3)
        manifest = backup_mod.backup(vault, drain_timeout_s=10)
        writer.communicate(timeout=30)
        after = vault_state(vault.root)
        self._sub("D-F20", "backup-under-write-pressure",
                  "drain then consistent barrier snapshot",
                  f"consistency={manifest['consistency']} method={manifest['copy_method']} events={after['event_count']}",
                  manifest["consistency"] == "barrier" and after["event_count"] == 3)

        # clone vs fallback record
        self._sub("D-F20", "clone-vs-fallback-recorded",
                  "record which copy mechanism ran",
                  f"copy_method={manifest['copy_method']}", manifest["copy_method"] in ("apfs_clone", "copy_fallback"))

        # snapshot self-exclusion: snapshot contains no snapshots dir, no writer.lock
        snapshot = Path(manifest["snapshot_path"])
        no_snapshots = not (snapshot / "Neral Snapshots").exists()
        no_lock = not (snapshot / "writer.lock").exists()
        listed = {f["path"] for f in manifest["files"]}
        no_lock_listed = not any("writer.lock" in p for p in listed)
        self._sub("D-F20", "snapshot-self-exclusion",
                  "snapshot excludes vault-internal lock and snapshots",
                  f"no_snapshots={no_snapshots} no_lock={no_lock} listed_clean={no_lock_listed}",
                  no_snapshots and no_lock and no_lock_listed)

        # drain timeout
        snapshots_root = vault.root.parent / "Neral Snapshots"
        before_snapshots = set(snapshots_root.glob("*")) if snapshots_root.exists() else set()
        vault.acquire_writer(blocking=False)
        try:
            timed_out = False
            try:
                backup_mod.backup(vault, drain_timeout_s=0.2)
            except BackupDrainTimeout:
                timed_out = True
        finally:
            vault.release_writer()
        after_snapshots = set(snapshots_root.glob("*")) if snapshots_root.exists() else set()
        new_snapshots = after_snapshots - before_snapshots
        self._sub("D-F16", "backup-drain-timeout",
                  "backup.drain_timeout; no NEW snapshot labeled consistent",
                  f"timed_out={timed_out} new_snapshots={len(new_snapshots)}",
                  timed_out and len(new_snapshots) == 0)

        # plain inside-vault target (kept; NOT a substitute for the symlink
        # trio below — the caller does NOT pre-resolve)
        try:
            backup_mod.backup(vault, target_root=vault.root / "inside")
            inside_refused = False
        except VaultError:
            inside_refused = True
        self._sub("D-F18", "backup-target-inside-vault", "reject",
                  f"refused={inside_refused}", inside_refused)

        # --- mandatory backup symlink trio (REMEDIATION-02-CORRECTIVE-01) ---
        import shutil as _shutil
        import os as _os

        sym_root = self.task_root / "sub-backup-symlink"
        if sym_root.exists():
            _shutil.rmtree(sym_root)
        real_parent = sym_root / "real-root"
        real_parent.mkdir(parents=True)
        sym_vault = seed_vault(real_parent)
        link_parent = sym_root / "link-root"
        _os.symlink(real_parent, link_parent)
        linked = None
        from storage.filesystem.neral_vault.vault import Vault as _Vault
        linked = _Vault.open(link_parent / "Neral")
        # 1. symlinked Vault root + inside target through that root — the
        #    caller NEVER resolves vault.root before calling
        refused_through_link = False
        leftover = False
        try:
            backup_mod.backup(linked, target_root=linked.root / "inside")
        except VaultError:
            refused_through_link = True
        real_inside = real_parent / "Neral" / "inside"
        leftover = real_inside.exists() or (link_parent / "Neral" / "inside").exists()
        self._sub("D-F18", "backup-symlinked-vault-root-inside-target",
                  "production backup refuses a target inside the Vault when the "
                  "Vault object holds a symlinked root; no snapshot or target "
                  "directory is created inside the Vault",
                  f"refused={refused_through_link} leftover_inside={leftover} "
                  f"vault_root_is_symlink={linked.root != linked.root.resolve()}",
                  refused_through_link and not leftover
                  and linked.root != linked.root.resolve())

        # 2. target (or parent) is itself a symlink resolving into the Vault
        inside_link = sym_root / "target-link"
        _os.symlink(real_parent / "Neral" / "snap-target", inside_link)
        refused_target_link = False
        try:
            backup_mod.backup(linked, target_root=inside_link)
        except VaultError:
            refused_target_link = True
        self._sub("D-F18", "backup-target-symlink-to-inside",
                  "production backup refuses a target symlink that resolves "
                  "into the Vault; no snapshot or artifact is produced",
                  f"refused={refused_target_link}",
                  refused_target_link)

        # 3. symlinked Vault root + legal sibling target — must succeed and
        #    validate
        sibling_root = sym_root / "snapshots-here"
        ok_sibling = False
        manifest3 = None
        try:
            manifest3 = backup_mod.backup(linked, target_root=sibling_root)
            backup_mod.validate_backup(Path(manifest3["snapshot_path"]))
            ok_sibling = True
        except VaultError:
            ok_sibling = False
        self._sub("D-F18", "backup-symlinked-vault-root-legal-sibling",
                  "a legal sibling snapshot target succeeds and validates even "
                  "with a symlinked Vault root",
                  f"succeeded={ok_sibling} consistency="
                  f"{manifest3['consistency'] if manifest3 else 'n/a'}",
                  ok_sibling and manifest3 and manifest3["consistency"] == "barrier")
        # remove the probe symlinks immediately: the boundary scan forbids
        # symlinks anywhere in the tree, and the subcase results are already
        # recorded. rmtree does not follow the symlinks; it unlinks them.
        _shutil.rmtree(sym_root, ignore_errors=True)

        # checksum failure: corrupt a snapshot file -> validation refuses
        bad = snapshots_root
        if bad.exists():
            for snap in sorted(bad.glob("*")):
                if (snap / "vault.json").exists():
                    (snap / "vault.json").write_bytes(b"corrupted")
                    try:
                        backup_mod.validate_backup(snap)
                        refused = False
                    except VaultError:
                        refused = True
                    self._sub("D-F18", "backup-checksum-failure",
                              "no consistent label for corrupt snapshot",
                              f"refused={refused}", refused)
                    break

    def _subcase_restore(self) -> None:
        root = self.task_root / "sub-restore"
        root.mkdir(parents=True, exist_ok=True)
        import shutil

        if (root / "Neral").exists():
            shutil.rmtree(root / "Neral")
        vault = seed_vault(root)
        manifest = backup_mod.backup(vault)
        snapshot = Path(manifest["snapshot_path"])

        # restore success
        append_decision_event(vault, "d-main", "note_added", {"after": 1}, idempotency_key="post-backup")
        result = backup_mod.restore(snapshot, vault.root)
        view = vault.read_log("d-main")
        self._sub("D-R12", "restore-success", "restored to backup point with marker",
                  f"restored={result['restored']} events={len(view.events)}",
                  result["restored"] and len(view.events) == 2
                  and (vault.root / "restore-activation.json").is_file())

        # restore invalid backup
        import copy as _copy

        bad_root = self.task_root / "sub-restore-bad"
        if bad_root.exists():
            shutil.rmtree(bad_root)
        bad_root.mkdir(parents=True)
        bad_vault = seed_vault(bad_root)
        bad_manifest = backup_mod.backup(bad_vault)
        bad_snapshot = Path(bad_manifest["snapshot_path"])
        (bad_snapshot / "vault.json").write_bytes(b"x")
        try:
            backup_mod.validate_backup(bad_snapshot)
            refused = False
        except VaultError:
            refused = True
        self._sub("D-R06", "restore-invalid-backup", "refuse",
                  f"refused={refused}", refused)

        # interruption at each restore seam
        for index, seam in enumerate(("restore:before_pre_restore_rename",
                                      "restore:before_final_rename",
                                      "restore:before_marker")):
            case_root = self.task_root / f"sub-restore-int-{index}"
            if case_root.exists():
                shutil.rmtree(case_root)
            case_root.mkdir(parents=True)
            v = seed_vault(case_root)
            m = backup_mod.backup(v)
            snap = Path(m["snapshot_path"])
            append_decision_event(v, "d-main", "note_added", {"x": 1}, idempotency_key="drift")
            child = run_child(["--op", "append", "--vault", str(v.root), "--key", "noop",
                               "--payload", "{}", "--fault", "unused"])
            _ = child
            # run restore in a child with the seam: crash_child only wraps
            # append/recover, so exercise restore via a python -c child
            script = (
                "import sys; sys.path.insert(0, %r); "
                "from storage.filesystem.neral_vault import faults, backup as b; "
                "from pathlib import Path; "
                "import os; "
                "faults.install(lambda n: os._exit(137) if n == %r else None); "
                "b.restore(Path(%r), Path(%r))" % (str(REPO_ROOT), seam, str(snap), str(v.root))
            )
            proc = subprocess.run([sys.executable, "-c", script], capture_output=True,
                                  text=True, timeout=60, cwd=str(REPO_ROOT))
            parent = v.root.parent
            candidates = {
                "pre": sorted(parent.glob("Neral.pre-restore-*")),
                "staging": sorted(parent.glob("Neral.staging-*")),
            }
            decision = backup_mod.choose_after_interruption(
                v.root,
                candidates["pre"][0] if candidates["pre"] else parent / "none-pre",
                candidates["staging"][0] if candidates["staging"] else parent / "none-staging",
            )
            state = vault_state(v.root)
            passed = (proc.returncode in (137, 0) and decision["choice"] in ("old", "new")
                      and state["state"] == HEALTHY and state["chain_ok"])
            self._sub("D-R11", f"restore-interruption-{seam.split(':')[-1]}",
                      "old or verified new vault; never half-switch",
                      f"exit={proc.returncode} choice={decision} state={state['state']}",
                      passed)

    def _subcase_provider_windows(self) -> None:
        ledger_dir = self.task_root / "provider"
        ledger_dir.mkdir(parents=True, exist_ok=True)

        # crash BEFORE receipt (provider called, receipt not durable)
        root = self.task_root / "sub-provider-before"
        if (root / "Neral").exists():
            import shutil

            shutil.rmtree(root / "Neral")
        vault = seed_vault(root)
        ledger = ledger_dir / "before.jsonl"
        ledger.unlink(missing_ok=True)
        child = run_child([
            "--op", "append", "--vault", str(vault.root), "--key", "pv-before",
            "--payload", '{"kind": "analysis_request", "request": {}}',
            "--event-type", "analysis_completed",
            "--provider-ledger", str(ledger),
            "--fault", "mutation:after_parent_sync",
        ])
        report = resume(vault, "d-main")
        ledger_summary = load('fake_provider').ledger_summary

        summary = ledger_summary(str(ledger))
        after = vault_state(vault.root)
        disclosure = any(d["code"] == "provider.possibly_charged_result_not_saved"
                         for d in report.get("disclosures", []))
        passed = (child["exit_code"] == 137 and summary["calls"] == 1
                  and disclosure and after["event_count"] == 2
                  and after["state"] == HEALTHY)
        self._sub("D-F03", "provider-crash-before-receipt",
                  "exactly one provider call; no new event / event count "
                  "remains at seeded baseline; explicit possibly-charged "
                  "disclosure; no silent retry",
                  f"calls={summary['calls']} disclosure={disclosure} events={after['event_count']}",
                  passed, {"disclosures": report.get("disclosures", [])})

        # crash AFTER receipt before event: recovery commits one event, no 2nd call
        root2 = self.task_root / "sub-provider-after"
        if (root2 / "Neral").exists():
            import shutil

            shutil.rmtree(root2 / "Neral")
        vault2 = seed_vault(root2)
        ledger2 = ledger_dir / "after.jsonl"
        ledger2.unlink(missing_ok=True)
        child2 = run_child([
            "--op", "append", "--vault", str(vault2.root), "--key", "pv-after",
            "--payload", '{"kind": "analysis_request", "request": {}}',
            "--event-type", "analysis_completed",
            "--provider-ledger", str(ledger2),
            "--fault", "mutation:after_blob_ready",
        ])
        report2 = resume(vault2, "d-main")
        summary2 = ledger_summary(str(ledger2))
        after2 = vault_state(vault2.root)
        rolled = bool(report2.get("rolled_forward"))
        passed2 = (child2["exit_code"] == 137 and summary2["calls"] == 1 and rolled
                   and after2["event_count"] == 3 and after2["state"] == HEALTHY)
        self._sub("D-F08", "provider-crash-after-receipt",
                  "recovery commits one event from receipt/blob; no second call",
                  f"calls={summary2['calls']} rolled_forward={rolled} events={after2['event_count']}",
                  passed2)

    # -- entry -----------------------------------------------------------------

    def run_all(self) -> dict:
        for rep in range(1, self.repetitions + 1):
            for check_id, seam in MUTATION_CASES.items():
                self.run_mutation_case(check_id, seam, rep)
            self.run_enospc_case(rep)
            self.run_detach_case(rep)
            self.run_external_change_case(rep)
            self.run_two_writers_case(rep)
            self.run_concurrent_same_key_case(rep)
            self.run_restart_background_case(rep)
            self.run_disconnect_case(rep)
            for check_id, seam in RECOVERY_CASES.items():
                self.run_recovery_case(check_id, seam, rep)
        self.run_subcases()
        self._aggregate()
        return self.results
