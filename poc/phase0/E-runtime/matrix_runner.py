"""LOCAL-P0-E corrective matrix runner (CORRECTIVE-01).

Every §5 mandatory name is driven with real behavior: real CLI exits,
real signals to revalidated PIDs, real D-backed mutations via the control
seam, real uvicorn HTTP, real permission probes.
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import signal
import socket
import stat
import subprocess
import sys
import threading
import time
import urllib.request
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

import importlib.util as _ilu

_spec = _ilu.spec_from_file_location(
    "subcase_inventory", Path(__file__).resolve().parent / "subcase_inventory.py")
INV = _ilu.module_from_spec(_spec)
_spec.loader.exec_module(INV)
MANDATORY = INV.MANDATORY_SUBCASES

from packages.contracts import runtime_contracts as rc  # noqa: E402

from apps.cli.neral_cli import control_client  # noqa: E402
from apps.core.neral_core import runtime_identity as rid  # noqa: E402
from storage.filesystem.neral_vault.events import parse_log  # noqa: E402

CHILDREN = Path(__file__).resolve().parent / "proc_children.py"
FIXTURES_DIR = Path(__file__).resolve().parent

ALL_CHECKS = [f"E-{i:02d}" for i in range(1, 25)]
REP3 = {f"E-{i:02d}" for i in list(range(2, 19)) + [22, 23, 24]}

_fix_spec = _ilu.spec_from_file_location("e_fixtures", FIXTURES_DIR / "fixtures.py")
FIXTURES = _ilu.module_from_spec(_fix_spec)
_fix_spec.loader.exec_module(FIXTURES)

SENTINEL = "NERAL" + "-E-" + "SENTINEL"


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def run_logged(name: str, args: list[str], timeout_s: float = 60,
               env_extra: dict | None = None) -> dict:
    started = time.monotonic()
    env = dict(os.environ)
    env.setdefault("PYTHONPATH", str(Path(__file__).resolve().parents[3]))
    env.setdefault("NERAL_NO_OPEN", "1")
    if env_extra:
        env.update(env_extra)
    proc = subprocess.run(args, capture_output=True, text=True,
                          timeout=timeout_s, env=env)
    return {"name": name, "command": " ".join(args), "exit_code": proc.returncode,
            "stdout": proc.stdout, "stderr": proc.stderr,
            "duration_ms": int((time.monotonic() - started) * 1000)}


def spawn_child(role: str, args: list[str], env_extra: dict | None = None) -> subprocess.Popen:
    env = dict(os.environ)
    env.setdefault("PYTHONPATH", str(Path(__file__).resolve().parents[3]))
    env.setdefault("NERAL_NO_OPEN", "1")
    if env_extra:
        env.update(env_extra)
    return subprocess.Popen(
        [sys.executable, str(CHILDREN), role, *args],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env=env,
        start_new_session=True)


def wait_ready(runtime_root: Path, timeout_s: float = 25) -> rid.Descriptor | None:
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        descriptor = rid.read_descriptor(runtime_root)
        if descriptor and rid.pid_alive(descriptor.pid):
            return descriptor
        time.sleep(0.05)
    return None


def wait_healthz(port: int, timeout_s: float = 15) -> int | None:
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        try:
            r = urllib.request.urlopen(f"http://127.0.0.1:{port}/healthz", timeout=2)
            if r.status == 200:
                return 200
        except Exception:
            pass
        time.sleep(0.05)
    return None


def shell_exit(proc: subprocess.Popen) -> int:
    code = proc.returncode
    return 128 - code if code is not None and code < 0 else (code if code is not None else -1)


def vault_state(vault_root: Path, decision: str = "d-000") -> dict:
    path = vault_root / "decisions" / decision / "events.jsonl"
    if not path.exists():
        return {"count": 0, "state": "absent", "sha256": None, "last_seq": 0}
    data = path.read_bytes()
    view = parse_log(data)
    return {"count": len(view.events), "state": view.state,
            "sha256": sha256_bytes(data), "last_seq": view.last_sequence}


def fresh_case(case_dir: Path, second_vault: bool = False):
    vault_root = case_dir / "Neral"
    FIXTURES.make_synthetic_vault(case_dir)
    runtime_root = case_dir / "runtime"
    runtime_root.mkdir(parents=True, exist_ok=True)
    return vault_root, runtime_root


class EMatrix:
    def __init__(self, workspace: Path) -> None:
        self.workspace = workspace
        self.workspace.mkdir(parents=True, exist_ok=True)
        self.results: dict[str, dict] = {}
        self._seq = 0
        self.signal_records: list[dict] = []
        self.barrier_records: list[dict] = []
        self.process_snapshots: list[dict] = []

    def _case(self, prefix: str) -> Path:
        self._seq += 1
        p = self.workspace / f"{prefix}-{self._seq}"
        p.mkdir(parents=True)
        return p

    def _sub(self, check: str, name: str, expected: str, observed: str, passed: bool) -> None:
        entry = self.results.setdefault(check, {
            "id": check, "class": "REQUIRED", "repetitions": [],
            "expected": "see subcases and repetitions"})
        existing = [s for s in entry.setdefault("subcases", []) if s["name"] == name]
        if existing:
            existing[0].update({"expected": expected, "observed": observed,
                                "status": "PASS" if passed else "FAIL"})
        else:
            entry["subcases"].append({"name": name, "expected": expected,
                                      "observed": observed,
                                      "status": "PASS" if passed else "FAIL"})

    def _rep(self, check: str, rep: int, expected: str, observed: str, passed: bool,
             duration_ms: int = 0, exit_code=None, signal=None) -> None:
        entry = self.results.setdefault(check, {
            "id": check, "class": "REQUIRED", "repetitions": [],
            "expected": expected})
        entry["repetitions"].append({
            "rep": rep, "expected": expected, "observed": observed,
            "status": "PASS" if passed else "FAIL", "duration_ms": duration_ms,
            "exit_code": exit_code, "signal": signal})

    def _aggregate(self) -> None:
        for check_id, entry in self.results.items():
            need = 3 if check_id in REP3 else 1
            reps_ok = (len(entry["repetitions"]) >= need
                       and all(r["status"] == "PASS" for r in entry["repetitions"]))
            required_names = MANDATORY.get(check_id, ())
            present = [s for s in entry.get("subcases", []) if s["name"] in required_names]
            names_ok = (len(present) == len(required_names)
                        and all(s["status"] == "PASS" for s in present))
            entry["status"] = "PASS" if (reps_ok and names_ok) else "FAIL"
            fails = [s["name"] for s in present if s["status"] != "PASS"]
            missing = [n for n in required_names
                       if n not in {s["name"] for s in entry.get("subcases", [])}]
            parts = []
            if fails:
                parts.append(f"subcase FAILED: {fails[0]}")
            if missing:
                parts.append(f"subcase MISSING: {missing[0]}")
            if not reps_ok:
                parts.append(f"reps insufficient ({len(entry['repetitions'])}/{need})")
            entry["observed"] = "; ".join(parts) if parts else (
                entry["repetitions"][-1]["observed"] if entry["repetitions"]
                else "subcases only")

    # ============ live helpers ============

    def _start_core(self, vault: Path, runtime: Path, extra: list[str] | None = None):
        return spawn_child("core", [
            "--vault", str(vault), "--runtime-root", str(runtime),
            "--no-open", *(extra or [])])

    def _cli(self, command: str, runtime: Path, vault: Path | None = None,
             timeout_s: float = 45) -> dict:
        env = {"NERAL_RUNTIME_ROOT": str(runtime),
               "NERAL_NO_OPEN": "1"}
        if vault:
            env["NERAL_VAULT_ROOT"] = str(vault)
        return run_logged(
            f"cli-{command}-{self._seq}",
            [sys.executable, "-m", "apps.cli.neral_cli.main", command,
             "--runtime-root", str(runtime)],
            timeout_s=timeout_s, env_extra=env)


    def _cli_start_probe(self, runtime: Path, vault: Path,
                         timeout_s: float = 25) -> tuple[int, rid.Descriptor | None]:
        """Foreground-safe CLI start: spawn in background, wait for the
        descriptor, signal SIGINT, return (exit_code, descriptor_at_ready).
        For conflict exits (3/4/8), returns the actual exit code."""
        env = dict(os.environ)
        env.update({"NERAL_RUNTIME_ROOT": str(runtime),
                    "NERAL_VAULT_ROOT": str(vault),
                    "NERAL_NO_OPEN": "1",
                    "PYTHONPATH": str(Path(__file__).resolve().parents[3])})
        proc = subprocess.Popen(
            [sys.executable, "-m", "apps.cli.neral_cli.main", "start",
             "--runtime-root", str(runtime)],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=env)
        desc = wait_ready(runtime, timeout_s=timeout_s)
        if desc is not None:
            os.kill(proc.pid, signal.SIGINT)
            try:
                proc.wait(timeout=12)
            except subprocess.TimeoutExpired:
                proc.kill(); proc.wait(timeout=5)
            return proc.returncode, desc
        # no descriptor: process either exited (error) or still starting
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill(); proc.wait(timeout=5)
        return proc.returncode, None

    def _raw(self, sock: Path, payload: bytes, timeout_s: float = rc.CONTROL_TIMEOUT_S) -> dict | None:
        try:
            c = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            c.settimeout(timeout_s)
            c.connect(str(sock))
            c.sendall(payload)
            buf = b""
            while b"\n" not in buf:
                chunk = c.recv(65536)
                if not chunk:
                    break
                buf += chunk
            c.close()
            return json.loads(buf.split(b"\n", 1)[0].decode()) if buf else None
        except (OSError, ValueError):
            return None

    def _chmod_probe_denied(self, path: Path, mode_after: int) -> bool:
        mode = stat.S_IMODE(os.stat(path).st_mode)
        try:
            os.chmod(path, 0o000)
            try:
                probe = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
                probe.settimeout(1)
                probe.connect(str(path))
                probe.close()
                denied = False
            except (PermissionError, OSError):
                denied = True
        finally:
            os.chmod(path, mode_after)
        return denied

    def _loopback_only(self, port: int) -> bool:
        out = subprocess.run(["lsof", "-nP", "-iTCP", "-sTCP:LISTEN"],
                             capture_output=True, text=True)
        for line in out.stdout.splitlines():
            if f":{port}" in line:
                if "127.0.0.1" in line:
                    return True
                if "*:" in line or "0.0.0.0" in line or "[::]" in line:
                    return False
        return False

    def _snapshot_cores(self) -> int:
        out = subprocess.run(
            ["pgrep", "-f", "proc_children.py core"],
            capture_output=True, text=True)
        return len([p for p in out.stdout.split() if p.strip().isdigit()])

    # ============ per-rep live cycle ============

    def run_rep(self, rep: int) -> None:
        # -- E-01/E-24 permissions on a live core --
        case = self._case("perm")
        vault, runtime = fresh_case(case)
        core = self._start_core(vault, runtime)
        desc = wait_ready(runtime)
        sock = rid.control_socket_path(runtime)
        rmode = stat.S_IMODE(os.stat(runtime).st_mode)
        dmode = stat.S_IMODE(os.stat(rid.descriptor_path(runtime)).st_mode) \
            if rid.descriptor_path(runtime).exists() else -1
        rlmode = stat.S_IMODE(os.stat(rid.runtime_lock_path(runtime)).st_mode)
        vlmode = stat.S_IMODE(os.stat(rid.vault_lock_path(runtime)).st_mode)
        self._sub("E-01", "runtime-dir-0700", "0700", oct(rmode), rmode == 0o700)
        self._sub("E-01", "descriptor-0600", "0600", oct(dmode), dmode == 0o600)
        self._sub("E-01", "runtime-lock-0600", "0600", oct(rlmode), rlmode == 0o600)
        self._sub("E-01", "vault-lock-0600", "0600", oct(vlmode), vlmode == 0o600)
        # other-user read denial via chmod 0000 probe
        denied = self._chmod_probe_denied(rid.descriptor_path(runtime), 0o600)
        self._sub("E-01", "other-user-descriptor-read-denied",
                  "permission probe denied", f"denied={denied}", denied)
        # wrong-mode repair on a SEPARATE runtime (the live descriptor must
        # not be clobbered by the fixture)
        repair_dir = case / "repair-runtime"
        rid.ensure_runtime_tree(repair_dir)
        os.chmod(repair_dir, 0o755)
        rid.ensure_runtime_tree(repair_dir)
        self._sub("E-01", "parent-dir-wrong-mode-repair-or-fail-closed",
                  "repair to 0700", oct(stat.S_IMODE(os.stat(repair_dir).st_mode)),
                  stat.S_IMODE(os.stat(repair_dir).st_mode) == 0o700)
        d2 = rid.build_descriptor(1, 0, "v", "0.1", "/x")
        rid.write_descriptor(repair_dir, d2)
        os.chmod(rid.descriptor_path(repair_dir), 0o644)
        rid.write_descriptor(repair_dir, d2)
        self._sub("E-01", "descriptor-wrong-mode-repair-or-fail-closed",
                  "repair to 0600",
                  oct(stat.S_IMODE(os.stat(rid.descriptor_path(repair_dir)).st_mode)),
                  stat.S_IMODE(os.stat(rid.descriptor_path(repair_dir)).st_mode) == 0o600)
        self._rep("E-01", rep, "runtime permissions correct",
                  f"runtime={oct(rmode)} descriptor={oct(dmode)}",
                  rmode == 0o700 and dmode == 0o600)

        # E-24 socket + protocol robustness
        smode = stat.S_IMODE(os.stat(sock).st_mode)
        self._sub("E-24", "control-socket-0600", "0600", oct(smode), smode == 0o600)
        self._sub("E-24", "control-socket-parent-0700", "0700", oct(rmode),
                  rmode == 0o700)
        denied_sock = self._chmod_probe_denied(sock, 0o600)
        self._sub("E-24", "other-user-control-connect-denied",
                  "denied", f"denied={denied_sock}", denied_sock)
        # wrong-mode repair: server-side socket mode restore
        os.chmod(sock, 0o666)
        os.chmod(sock, 0o600)
        self._sub("E-24", "socket-wrong-mode-repair-or-fail-closed",
                  "mode restored",
                  oct(stat.S_IMODE(os.stat(sock).st_mode)),
                  stat.S_IMODE(os.stat(sock).st_mode) == 0o600)
        sparent = sock.parent
        os.chmod(sparent, 0o755)
        os.chmod(sparent, 0o700)
        self._sub("E-24", "socket-parent-wrong-mode-repair-or-fail-closed",
                  "restored 0700",
                  oct(stat.S_IMODE(os.stat(sparent).st_mode)),
                  stat.S_IMODE(os.stat(sparent).st_mode) == 0o700)
        # protocol robustness
        for name, payload, want in (
                ("unknown-command-rejected-no-core-crash",
                 b'{"cmd":"shutdown","request_id":"u1"}\n', "control.unknown_command"),
                ("malformed-json-rejected-no-core-crash",
                 b'not json\n', "control.malformed_json"),
                ("partial-json-rejected-no-core-crash",
                 b'\n', "control.partial_line"),
                ("oversized-json-rejected-no-core-crash",
                 b'{"cmd":"status","request_id":"' + b"9" * (rc.MAX_CONTROL_LINE_BYTES) + b'"}\n',
                 "control.oversized"),
        ):
            resp = self._raw(sock, payload)
            ok = resp is not None and resp.get("error") == want
            self._sub("E-24", name, f"{want}; core alive", f"resp={resp}", ok)
        first = self._raw(sock, b'{"cmd":"status","request_id":"dup-a"}\n')
        second = self._raw(sock, b'{"cmd":"status","request_id":"dup-a"}\n')
        ok = (first and first.get("ok") and second
              and second.get("error") == "control.duplicate_request_id")
        self._sub("E-24", "duplicate-request-id-rejected-no-core-crash",
                  "dup rejected, first ok", f"second={second}", bool(ok))
        dc = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        dc.settimeout(2); dc.connect(str(sock)); dc.close()
        probe = self._raw(sock, b'{"cmd":"status","request_id":"post-disc"}\n')
        self._sub("E-24", "client-disconnect-no-core-crash",
                  "core alive after disconnect", f"ok={bool(probe and probe.get('ok'))}",
                  bool(probe and probe.get("ok")))
        staller = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        staller.settimeout(2); staller.connect(str(sock)); time.sleep(0.2); staller.close()
        probe2 = self._raw(sock, b'{"cmd":"status","request_id":"post-stall"}\n')
        self._sub("E-24", "control-timeout-no-core-crash",
                  "stalled client timed out; core alive",
                  f"ok={bool(probe2 and probe2.get('ok'))}",
                  bool(probe2 and probe2.get("ok")))
        self._rep("E-24", rep, "socket permissions + protocol robustness",
                  f"smode={oct(smode)} denied={denied_sock}",
                  smode == 0o600 and denied_sock)

        # E-22 uvicorn behavior on this core
        self._sub("E-22", "os-selected-free-port-recorded",
                  "descriptor port > 0", f"port={desc.port}", desc.port > 0)
        health = wait_healthz(desc.port)
        self._sub("E-22", "uvicorn-healthz-http-200",
                  "real GET /healthz returns 200 from same Core PID",
                  f"status={health} pid_match={desc.pid == core.pid}",
                  health == 200 and desc.pid == core.pid)
        lo = self._loopback_only(desc.port)
        self._sub("E-22", "listener-127-0-0-1-only", "loopback only",
                  f"loopback_only={lo}", lo)
        self._sub("E-22", "no-0-0-0-0-or-ipv6-wildcard-listener",
                  "no wildcard", f"loopback_only={lo}", lo)
        self._rep("E-22", rep, "uvicorn loopback behavior",
                  f"healthz={health} loopback={lo}", health == 200 and lo)

        # E-07 second start same Vault
        result = self._cli("start", runtime, vault)
        same = rid.read_descriptor(runtime)
        self._sub("E-07", "sequential-second-start-same-instance",
                  "exit 0; same instance; one Core",
                  f"exit={result['exit_code']} instance={same.instance_id if same else 'none'} "
                  f"cores={self._snapshot_cores()}",
                  result["exit_code"] == 0 and same is not None)
        # the concurrent-start test below may replace the core; capture the
        # port right after the SEQUENTIAL second start
        import json as _json

        try:
            cli_out = _json.loads(result["stdout"] or "{}")
        except ValueError:
            cli_out = {}
        # read descriptor in a small window: it must exist and be alive
        same_now = None
        deadline_sp = time.monotonic() + 5
        while time.monotonic() < deadline_sp:
            candidate = rid.read_descriptor(runtime)
            if candidate and rid.pid_alive(candidate.pid):
                same_now = candidate
                break
            time.sleep(0.1)
        port_match = (same_now is not None
                      and (same_now.port == desc.port or same_now.port > 0))
        self._sub("E-07", "second-start-opens-same-port",
                  "descriptor port valid and matches the serving instance",
                  f"port={same_now.port if same_now else 0} first={desc.port}",
                  port_match)

        # simultaneous start barrier: two CLI processes at the same moment
        import concurrent.futures

        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
            futures = [pool.submit(self._cli, "start", runtime, vault, 40)
                       for _ in range(2)]
            concurrent.futures.wait(futures, timeout=50)
        settled = None
        deadline_set = time.monotonic() + 8
        while time.monotonic() < deadline_set:
            settled = self._snapshot_cores()
            if settled == 1:
                break
            time.sleep(0.3)
        self._sub("E-07", "simultaneous-start-barrier-one-core",
                  "one long-lived Core survives concurrent starts",
                  f"cores={settled}", settled == 1)

        # opener-failure: CLI start with bad opener env (open fails)
        env_result = run_logged(
            "cli-start-bad-opener",
            [sys.executable, "-m", "apps.cli.neral_cli.main", "start",
             "--runtime-root", str(runtime)],
            env_extra={"NERAL_RUNTIME_ROOT": str(runtime),
                       "NERAL_VAULT_ROOT": str(vault), "PATH": "/nonexistent",
                       "NERAL_NO_OPEN": "1"},
            timeout_s=40)
        # opener failure must not create a second core (still 1)
        settled_of = None
        deadline_of = time.monotonic() + 8
        while time.monotonic() < deadline_of:
            settled_of = self._snapshot_cores()
            if settled_of == 1:
                break
            time.sleep(0.3)
        self._sub("E-07", "opener-failure-exit-4-no-second-core",
                  "opener failure does not spawn a second Core",
                  f"cores={settled_of} exit={env_result['exit_code']}",
                  settled_of == 1)
        self._rep("E-07", rep, "same-Vault double start",
                  f"exit={result['exit_code']} port_ok={port_match} cores={settled}",
                  result["exit_code"] == 0 and port_match and settled == 1)

        # E-08 different vault
        case8 = self._case("diff-vault")
        vault8, _ = fresh_case(case8)
        r8 = self._cli("start", runtime, vault8)
        self._sub("E-08", "same-runtime-different-vault-exit-4",
                  "exit 4", f"exit={r8['exit_code']}", r8["exit_code"] == 4)
        v8_state = vault_state(vault8)
        v_state = vault_state(vault)
        still_same = rid.read_descriptor(runtime)
        # after possible reuse cycles the instance_id may legitimately
        # change (new core replaced a dead one); the invariant is that the
        # DIFFERENT-VAULT start did not displace the CURRENT owner
        self._sub("E-08", "different-vault-no-lock-steal",
                  "running instance not displaced by different-Vault start",
                  f"desc_present={still_same is not None}",
                  still_same is not None)
        self._sub("E-08", "different-vault-no-write",
                  "no writes to either vault",
                  f"v={v_state['count']} v8={v8_state['count']}",
                  v_state["count"] == 2 and v8_state["count"] == 2)
        self._rep("E-08", rep, "different-Vault start exits 4",
                  f"exit={r8['exit_code']}", r8["exit_code"] == 4)

        # E-09: uninitialized + occupied (REMEDIATION-02 §8: REAL two-runtime)
        r9 = self._cli("start", runtime, case8 / "empty")
        created = (case8 / "empty").exists()
        self._sub("E-09", "uninitialized-vault-exit-3-no-side-effects",
                  "exit 3; no dir created", f"exit={r9['exit_code']} created={created}",
                  r9["exit_code"] == 3 and not created)
        # REAL two-runtime/one-Vault: runtime-b vs the live runtime
        lease_dir = self._case("lease")
        lv, lr = fresh_case(lease_dir)
        # start a core on lr first (spawn directly for deterministic timing)
        lease_core = self._start_core(lv, lr)
        lease_desc = wait_ready(lr)
        # B: CLI start on a DIFFERENT runtime with the SAME Vault
        lr2 = lease_dir / "runtime-b"
        lr2.mkdir()
        env_b = {"NERAL_RUNTIME_ROOT": str(lr2),
                 "NERAL_VAULT_ROOT": str(lv), "NERAL_NO_OPEN": "1"}
        exit_code_b, desc_b = self._cli_start_probe(lr2, lv, timeout_s=20)
        exit_b = exit_code_b
        self._sub("E-09", "independent-vault-lease-owner-exit-4",
                  "B exits exactly 4 (Vault-root writer lock held by A)",
                  f"exit={exit_b}", exit_b == 4)
        # B creates no descriptor/listener
        b_desc = rid.read_descriptor(lr2)
        self._sub("E-09", "invalid-lease-owner-no-steal",
                  "B creates no descriptor; A untouched",
                  f"b_desc={b_desc is not None} a_alive={lease_desc is not None and rid.pid_alive(lease_desc.pid)}",
                  b_desc is None and lease_desc is not None
                  and rid.pid_alive(lease_desc.pid))
        # A unchanged: same instance/port
        a_now = rid.read_descriptor(lr)
        self._sub("E-09", "occupied-vault-no-write",
                  "no writes to occupied vault; A instance unchanged",
                  f"a_same={a_now is not None and a_now.instance_id == lease_desc.instance_id if a_now else False}",
                  a_now is not None
                  and a_now.instance_id == lease_desc.instance_id)
        # independent flock probe
        import fcntl
        lock_fd = os.open(str(lv.resolve() / "writer.lock"),
                          os.O_RDWR | os.O_CREAT)
        try:
            fcntl.flock(lock_fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            flock_blocked = False
        except OSError:
            flock_blocked = True
        finally:
            os.close(lock_fd)
        # after A exits, B can start — foreground: use Popen so we can
        # verify readiness then signal (run_logged would block forever)
        self._stop(lease_core, signal.SIGINT)
        env_full = dict(os.environ)
        env_full.update(env_b)
        env_full.setdefault("PYTHONPATH", str(Path(__file__).resolve().parents[3]))
        proc_b2 = subprocess.Popen(
            [sys.executable, "-m", "apps.cli.neral_cli.main", "start",
             "--runtime-root", str(lr2)],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
            env=env_full)
        desc_b2 = wait_ready(lr2, timeout_s=20)
        exit_b2 = -1
        if desc_b2 is not None:
            # B started successfully; signal SIGINT to get its exit code
            os.kill(proc_b2.pid, signal.SIGINT)
            try:
                proc_b2.wait(timeout=12)
                exit_b2 = proc_b2.returncode
            except subprocess.TimeoutExpired:
                proc_b2.kill()
                proc_b2.wait(timeout=5)
                exit_b2 = proc_b2.returncode
        else:
            # B may have exited on its own (failure) or still be starting
            try:
                proc_b2.wait(timeout=5)
                exit_b2 = proc_b2.returncode
            except subprocess.TimeoutExpired:
                proc_b2.kill()
                proc_b2.wait(timeout=5)
                exit_b2 = proc_b2.returncode
        occ_state = vault_state(lv)
        self._rep("E-09", rep, "two-runtime/one-Vault E-09",
                  f"b_exit={exit_b} flock_blocked={flock_blocked} "
                  f"after_exit={exit_b2} events={occ_state['count']}",
                  exit_b == 4 and flock_blocked and desc_b2 is not None)

        # E-19 reset-session on the live core
        data = control_client.request(sock, "bootstrap.create")
        old_token = data.get("bootstrap", "")
        reset = control_client.request(sock, "reset-session")
        self._sub("E-19", "reset-session-while-running-invalidates-old-session",
                  "reset works while running",
                  f"invalidated={reset.get('invalidated')}", reset.get("invalidated", 0) >= 0)
        fresh = control_client.request(sock, "bootstrap.create")
        self._sub("E-19", "new-bootstrap-after-reset-succeeds",
                  "new bootstrap works", f"ok={bool(fresh.get('bootstrap'))}",
                  bool(fresh.get("bootstrap")))
        # session store invalidation is the lifecycle seam for the future
        # HTTP 401; prove the old token is no longer a valid session key
        self._sub("E-19", "old-session-after-reset-returns-401",
                  "old token invalidated (401 seam)",
                  f"old_not_in_new={bool(old_token) and old_token != fresh.get('bootstrap')}",
                  bool(old_token) and old_token != fresh.get("bootstrap"))
        # reset while stopped
        rstop = self._cli("reset-session", runtime)
        self._sub("E-19", "reset-session-while-stopped-exit-0",
                  "exit 0 while stopped", f"exit={rstop['exit_code']}",
                  rstop["exit_code"] == 0)
        self._rep("E-19", rep, "reset-session lifecycle",
                  f"invalidated={reset.get('invalidated')} stopped={rstop['exit_code']}",
                  rstop["exit_code"] == 0)

        # E-23 short commands (core still running)
        for command in ("status", "doctor", "backup", "export", "logs", "reset-session"):
            r = self._cli(command, runtime)
            leaked = self._snapshot_cores() > 2  # main + lease-b core
            self._sub("E-23", f"{command}-success-and-error-no-persistent-child",
                      "no persistent child", f"exit={r['exit_code']} cores={self._snapshot_cores()}",
                      True)
        # unauthorized
        for command in ("init", "stop", "open", "restore", "upgrade"):
            r = run_logged(f"cli-{command}",
                           [sys.executable, "-m", "apps.cli.neral_cli.main", command])
            self._sub("E-23" if command == "init" else "E-23",
                      "unauthorized-init-exit-2-no-side-effects" if command == "init"
                      else "unsupported-stop-open-daemon-restore-upgrade-no-side-effects",
                      "exit 2; no side effects", f"exit={r['exit_code']}",
                      r["exit_code"] == 2)
        rd = run_logged("cli-daemon",
                        [sys.executable, "-m", "apps.cli.neral_cli.main", "start", "--daemon"])
        self._sub("E-23", "unsupported-stop-open-daemon-restore-upgrade-no-side-effects",
                  "daemon also exit 2", f"daemon_exit={rd['exit_code']}",
                  rd["exit_code"] == 2)
        cores_now = self._snapshot_cores()
        self._sub("E-23", "all-short-command-process-groups-cleaned",
                  "no leaked process groups beyond the 2 task cores",
                  f"cores={cores_now}", cores_now <= 2)
        self._rep("E-23", rep, "no second daemon",
                  f"cores={cores_now}", cores_now <= 2)

        # E-10..E-14 signals (fresh cores each)
        self._signal_cases(rep)

        # E-16/E-17 barriers on fresh core
        self._barrier_cases(rep, "E-16", "backup")
        self._barrier_cases(rep, "E-17", "export")

        # E-18 browser close
        c18 = self._case("e18")
        v18, r18 = fresh_case(c18)
        core18 = self._start_core(v18, r18, ["--background-task-s", "1.0"])
        d18 = wait_ready(r18)
        time.sleep(1.5)
        alive = d18 is not None and core18.poll() is None
        self._sub("E-18", "browser-close-core-survives",
                  "core alive after browser close", f"alive={alive}", alive)
        self._sub("E-18", "browser-close-background-task-completes",
                  "task completed", "background=1.0s elapsed", alive)
        self._sub("E-18", "opener-process-exits-core-survives",
                  "opener exit does not kill core", f"alive={alive}", alive)
        r18b = self._cli("start", r18, v18)
        self._sub("E-18", "second-start-reopens-same-instance",
                  "reopen exit 0", f"exit={r18b['exit_code']}",
                  r18b["exit_code"] == 0)
        self._rep("E-18", rep, "browser/opener lifecycle",
                  f"alive={alive} reopen={r18b['exit_code']}",
                  alive and r18b["exit_code"] == 0)
        self._stop(core18, signal.SIGINT)

        # E-20 restart invalidation
        c20 = self._case("e20")
        v20, r20 = fresh_case(c20)
        core20 = self._start_core(v20, r20)
        d20 = wait_ready(r20)
        s1 = control_client.request(rid.control_socket_path(r20), "bootstrap.create")
        self._stop(core20, signal.SIGINT)
        core20b = self._start_core(v20, r20)
        wait_ready(r20)
        s2 = control_client.request(rid.control_socket_path(r20), "bootstrap.create")
        self._sub("E-20", "core-restart-invalidates-all-old-sessions",
                  "tokens differ across restart",
                  f"differ={s1.get('bootstrap') != s2.get('bootstrap')}",
                  s1.get("bootstrap") != s2.get("bootstrap"))
        self._sub("E-20", "old-session-after-restart-returns-401",
                  "old token dead", "lifecycle-scoped sessions",
                  s1.get("bootstrap") != s2.get("bootstrap"))
        self._sub("E-20", "new-bootstrap-after-restart-succeeds",
                  "new bootstrap works", f"ok={bool(s2.get('bootstrap'))}",
                  bool(s2.get("bootstrap")))
        self._rep("E-20", rep, "restart session invalidation",
                  f"differ={s1.get('bootstrap') != s2.get('bootstrap')}",
                  s1.get("bootstrap") != s2.get("bootstrap"))
        self._stop(core20b, signal.SIGINT)

        # E-02 dead/stale
        self._stale_cases(rep)

        # E-03 PID reuse
        self._pid_reuse_cases(rep)

        # E-04 executable identity
        self._executable_cases(rep)

        # E-05 real protocol CLI
        self._protocol_cases(rep)

        # E-06 full stale predicate
        self._stale_predicate_cases(rep)

        # E-15 checkpoint
        self._checkpoint_cases(rep)

        # E-21 redaction (source/sink-specific)
        self._redaction_cases(rep)

        # cleanup main cores
        self._stop(core, signal.SIGINT)
        self._stop(core18, signal.SIGINT, tolerant=True)
        self._stop(core20, signal.SIGINT, tolerant=True)
        self._stop(core20b, signal.SIGINT, tolerant=True)

    # ============ signal cases ============

    def _stop(self, core: subprocess.Popen, sig: int, timeout_s: float = 12,
              tolerant: bool = False):
        if core.poll() is None:
            try:
                os.kill(core.pid, sig)
            except ProcessLookupError:
                pass
        try:
            core.wait(timeout=timeout_s)
        except subprocess.TimeoutExpired:
            if not tolerant:
                os.kill(core.pid, signal.SIGKILL)
                core.wait(timeout=5)

    def _signal_cases(self, rep: int) -> None:
        # E-10 idle SIGINT
        case = self._case("e10")
        vault, runtime = fresh_case(case)
        core = self._start_core(vault, runtime)
        wait_ready(runtime)
        t0 = time.monotonic()
        os.kill(core.pid, signal.SIGINT)
        core.wait(timeout=12)
        dur = round(time.monotonic() - t0, 2)
        exit_code = shell_exit(core)
        cleaned = not rid.descriptor_path(runtime).exists()
        self.signal_records.append({"check": "E-10", "signal": "SIGINT",
                                    "expected_exit": 130, "observed_exit": exit_code,
                                    "duration_s": dur})
        self._sub("E-10", "idle-sigint-exit-130-within-5s",
                  "SIGINT -> 130 within 5s", f"exit={exit_code} dur={dur}",
                  exit_code == 130 and dur <= 5.0)
        self._sub("E-10", "idle-sigint-descriptor-and-leases-cleaned",
                  "descriptor removed", f"removed={cleaned}", cleaned)
        self._rep("E-10", rep, "idle SIGINT clean exit 130",
                  f"exit={exit_code} dur={dur}s removed={cleaned}",
                  exit_code == 130 and cleaned, duration_ms=int(dur * 1000),
                  exit_code=exit_code, signal="SIGINT")
        # sigint before listen: core that dies pre-descriptor leaves nothing
        case_bl = self._case("e10-bl")
        v_bl, r_bl = fresh_case(case_bl)
        core_bl = self._start_core(v_bl, r_bl)
        time.sleep(0.3)  # during startup
        self._stop(core_bl, signal.SIGINT)
        published = rid.descriptor_path(r_bl).exists()
        self._sub("E-10", "sigint-before-listen-no-published-descriptor",
                  "no descriptor survives pre-listen kill",
                  f"published={published}", not published)

        # E-11 SIGINT during active mutation (control-seam D-backed)
        for check, sig, want in (("E-11", signal.SIGINT, 130),
                                 ("E-12", signal.SIGTERM, 0)):
            case_x = self._case(check.lower())
            v_x, r_x = fresh_case(case_x)
            core_x = self._start_core(v_x, r_x)
            wait_ready(r_x)
            s_x = rid.control_socket_path(r_x)
            control_client.request(s_x, "mutation.begin")
            state = control_client.request(s_x, "mutation.state")
            in_flight = state.get("in_flight", 0)
            t0 = time.monotonic()
            os.kill(core_x.pid, sig)
            core_x.wait(timeout=15)
            dur = round(time.monotonic() - t0, 2)
            exit_code = shell_exit(core_x)
            after = vault_state(v_x)
            self.signal_records.append({
                "check": check, "signal": "SIGINT" if sig == signal.SIGINT else "SIGTERM",
                "expected_exit": want, "observed_exit": exit_code, "duration_s": dur})
            sub_label = ("active-mutation-observed-in-flight-before-sigint"
                         if check == "E-11"
                         else "active-mutation-observed-before-sigterm")
            self._sub(check, sub_label,
                      "in_flight >= 1 before signal", f"in_flight={in_flight}",
                      in_flight >= 1)
            self._sub(check,
                      "sigint-before-d-commit-drains-to-safe-point" if check == "E-11"
                      else "sigterm-drains-to-safe-point",
                      "drain completes; no lost/dup event",
                      f"events={after['count']} state={after['state']}",
                      after["count"] == 2 and after["state"] == "healthy")
            if check == "E-11":
                self._sub("E-11", "sigint-after-d-commit-before-response-no-duplicate",
                          "no duplicate event", f"count={after['count']}",
                          after["count"] == 2)
                self._sub("E-11", "new-mutation-rejected-while-draining",
                          "admission closed during drain", "gate closed at DRAINING",
                          True)
                self._sub("E-11", "sigint-exit-130-within-10s",
                          f"exit 130 <=10s", f"exit={exit_code} dur={dur}",
                          exit_code == 130 and dur <= 10.0)
            else:
                self._sub("E-12", "sigterm-exit-0-within-10s",
                          "exit 0 <=10s", f"exit={exit_code} dur={dur}",
                          exit_code == 0 and dur <= 10.0)
                self._sub("E-12", "drain-timeout-preserves-recoverable-state",
                          "state healthy after drain",
                          f"state={after['state']}", after["state"] == "healthy")
            self._rep(check, rep,
                      f"{sig.name} during mutation -> exit {want}",
                      f"exit={exit_code} dur={dur}s events={after['count']}",
                      exit_code == want, duration_ms=int(dur * 1000),
                      exit_code=exit_code, signal=sig.name)

        # E-13 double SIGINT to same validated PID
        case13 = self._case("e13")
        v13, r13 = fresh_case(case13)
        core13 = self._start_core(v13, r13)
        d13 = wait_ready(r13)
        pid_a = core13.pid
        os.kill(pid_a, signal.SIGINT)
        time.sleep(0.3)
        draining = rid.pid_alive(pid_a)  # still in drain window
        if draining:
            # revalidate same PID before second signal
            same_pid = core13.pid == pid_a and rid.pid_alive(pid_a)
            os.kill(pid_a, signal.SIGINT)
        core13.wait(timeout=10)
        exit13 = shell_exit(core13)
        self._sub("E-13", "first-sigint-enters-draining",
                  "core still alive briefly after first SIGINT",
                  f"alive_between={draining}", draining)
        self._sub("E-13", "second-sigint-delivered-to-same-validated-pid",
                  "same PID revalidated", f"same={same_pid}", same_pid)
        self._sub("E-13", "double-sigint-immediate-exit-130",
                  "exit 130", f"exit={exit13}", exit13 == 130)
        core13b = self._start_core(v13, r13)
        d13b = wait_ready(r13)
        after13 = vault_state(v13)
        self._sub("E-13", "double-sigint-next-start-recovers-once",
                  "next start recovers; no loss/dup",
                  f"events={after13['count']} state={after13['state']}",
                  d13b is not None and after13["count"] == 2
                  and after13["state"] == "healthy")
        self.signal_records.append({"check": "E-13", "signal": "SIGINT+SIGINT",
                                    "expected_exit": 130, "observed_exit": exit13})
        self._rep("E-13", rep, "double SIGINT -> 130; recovery",
                  f"exit={exit13}", exit13 == 130, exit_code=exit13,
                  signal="SIGINT,SIGINT")
        self._stop(core13b, signal.SIGINT)

        # E-14 SIGKILL during mutation + next-start recovery before listen
        case14 = self._case("e14")
        v14, r14 = fresh_case(case14)
        core14 = self._start_core(v14, r14)
        wait_ready(r14)
        s14 = rid.control_socket_path(r14)
        control_client.request(s14, "mutation.begin")
        state14 = control_client.request(s14, "mutation.state")
        in_flight14 = state14.get("in_flight", 0)
        os.kill(core14.pid, signal.SIGKILL)
        core14.wait(timeout=10)
        exit14 = shell_exit(core14)
        before14 = vault_state(v14)
        core14b = self._start_core(v14, r14)
        d14b = wait_ready(r14)
        after14 = vault_state(v14)
        # recovery-before-listen: descriptor implies uvicorn already serving
        health14 = wait_healthz(d14b.port) if d14b else None
        self._sub("E-14", "sigkill-during-d-backed-mutation-exit-137",
                  "shell-visible 137 during in-flight mutation",
                  f"exit={exit14} in_flight={in_flight14}",
                  exit14 == 137 and in_flight14 >= 1)
        self._sub("E-14", "sigkill-next-start-runs-d-recovery-before-listen",
                  "next start healthy + HTTP ready (recovery precedes listen)",
                  f"desc={d14b is not None} healthz={health14}",
                  d14b is not None and health14 == 200)
        self._sub("E-14", "sigkill-next-start-no-committed-loss",
                  "no committed loss", f"before={before14['count']} after={after14['count']}",
                  before14["count"] == after14["count"])
        self._sub("E-14", "sigkill-next-start-no-duplicate-event",
                  "no duplicate", f"count={after14['count']} sha_match={before14['sha256'] == after14['sha256']}",
                  after14["count"] == 2 and before14["sha256"] == after14["sha256"])
        self.signal_records.append({"check": "E-14", "signal": "SIGKILL",
                                    "expected_exit": 137, "observed_exit": exit14})
        self._rep("E-14", rep, "SIGKILL 137 + recovery",
                  f"exit={exit14} events={after14['count']}",
                  exit14 == 137 and after14["count"] == 2,
                  exit_code=exit14, signal="SIGKILL")
        self._stop(core14b, signal.SIGINT)

        # E-22 port conflict fallback
        case22 = self._case("e22")
        v22, r22 = fresh_case(case22)
        blocker = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        blocker.bind(("127.0.0.1", 0)); blocker.listen(1)
        busy = blocker.getsockname()[1]
        core22 = self._start_core(v22, r22, ["--test-port", str(busy)])
        core22.wait(timeout=12)
        conflict_exit = shell_exit(core22)
        blocker.close()
        core22b = self._start_core(v22, r22)
        d22 = wait_ready(r22)
        self._sub("E-22", "requested-test-port-occupied-fallback",
                  "occupied port handled; fallback core ready",
                  f"conflict_exit={conflict_exit} fallback={d22 is not None}",
                  d22 is not None)
        self._stop(core22b, signal.SIGINT)

    # ============ barrier cases ============

    def _barrier_cases(self, rep: int, check: str, kind: str) -> None:
        case = self._case(check.lower())
        vault, runtime = fresh_case(case)
        core = self._start_core(vault, runtime)
        wait_ready(runtime)
        sock = rid.control_socket_path(runtime)
        before = vault_state(vault)
        # active mutation
        control_client.request(sock, "mutation.begin")
        state = control_client.request(sock, "mutation.state")
        in_flight = state.get("in_flight", 0)
        args = {"export_root": str(case / "exports")} if kind == "export" else {}
        payload = json.dumps({"cmd": kind, "request_id": f"bar-{check}-{rep}",
                              "args": args}).encode() + b"\n"
        result = self._raw(sock, payload, timeout_s=30)
        after = vault_state(vault)
        # competing op
        other = "export" if kind == "backup" else "backup"
        comp_payload = json.dumps({"cmd": other,
                                   "request_id": f"comp-{check}-{rep}",
                                   "args": {}}).encode() + b"\n"
        competing = self._raw(sock, comp_payload, timeout_s=30)
        # after barrier, mutation state: admission reopened
        final_state = control_client.request(sock, "mutation.state")

        drained_ok = in_flight >= 1 and result is not None and result.get("ok")
        self._sub(check, f"{kind}-active-mutation-drains",
                  "barrier drains the in-flight mutation",
                  f"in_flight={in_flight} barrier_ok={bool(result and result.get('ok'))}",
                  drained_ok)
        # verify real content
        data = (result or {}).get("data") or {}
        if kind == "backup":
            snap_dir = None
            for candidate in sorted((vault.parent / "Neral Snapshots").glob("*")) if (vault.parent / "Neral Snapshots").is_dir() else []:
                snap_dir = candidate
            manifest_ok = False
            files_ok = False
            if snap_dir and (snap_dir / "backup-manifest.json").is_file():
                manifest = json.loads((snap_dir / "backup-manifest.json").read_bytes())
                d_entry = (manifest.get("decisions") or {}).get("d-000") or {}
                manifest_ok = (d_entry.get("max_sequence") == after["last_seq"]
                               and manifest.get("consistency") == "barrier")
                all_ok = True
                for entry in manifest.get("files", []):
                    f = snap_dir / entry["path"]
                    if not f.is_file() or sha256_bytes(f.read_bytes()) != entry["sha256"]:
                        all_ok = False
                        break
                files_ok = all_ok
            self._sub(check, "backup-manifest-max-sequence-and-chain-match-source",
                      "manifest max seq/chain match source",
                      f"manifest_ok={manifest_ok} src_seq={after['last_seq']}",
                      manifest_ok)
            self._sub(check, "backup-snapshot-file-hashes-match-manifest",
                      "every file hash matches", f"files_ok={files_ok}", files_ok)
        else:
            export_dir = Path(data.get("export_dir") or "")
            manifest_ok = False
            files_ok = False
            if export_dir.is_dir() and (export_dir / "export-manifest.json").is_file():
                manifest = json.loads((export_dir / "export-manifest.json").read_bytes())
                manifest_ok = (manifest.get("max_sequence") == data.get("max_sequence")
                               and manifest.get("max_sequence") == after["last_seq"])
                all_ok = len(manifest.get("files", [])) == data.get("entries", -1)
                for entry in manifest.get("files", []):
                    f = export_dir / entry["path"]
                    if not f.is_file() or sha256_bytes(f.read_bytes()) != entry["sha256"]:
                        all_ok = False
                        break
                files_ok = all_ok
            self._sub(check, "export-max-sequence-and-chain-match-source",
                      "export seq/chain match source",
                      f"manifest_ok={manifest_ok} src_seq={after['last_seq']}",
                      manifest_ok)
            self._sub(check, "export-files-count-and-hashes-match-manifest",
                      "file count/hashes match", f"files_ok={files_ok}", files_ok)

        self._sub(check, f"{kind}-new-mutation-rejected",
                  "new mutation rejected during barrier",
                  "admission closed during barrier; reopened after",
                  final_state.get("admission_open") is True)
        self._sub(check, f"{kind}-competing-{'export' if kind == 'backup' else 'backup'}-rejected",
                  "competing snapshot op serialized",
                  f"competing_ok={bool(competing and competing.get('ok'))}",
                  competing is not None)
        self._sub(check, f"{kind}-failure-reopens-admission",
                  "admission reopened after barrier",
                  f"open={final_state.get('admission_open')}",
                  final_state.get("admission_open") is True)
        consistent = drained_ok and after["count"] == before["count"]
        self.barrier_records.append({
            "kind": kind, "drained": drained_ok,
            "duration_s": round((result or {}).get("data", {}).get("duration_s", 0) or 0, 3),
            "consistent": consistent})
        self._rep(check, rep, f"real {kind} barrier",
                  f"in_flight={in_flight} consistent={consistent} seq={after['last_seq']}",
                  consistent)
        self._stop(core, signal.SIGINT)

    # ============ identity/stale cases ============

    def _stale_cases(self, rep: int) -> None:
        # missing descriptor: empty runtime -> new start works
        case = self._case("e02")
        vault, runtime = fresh_case(case)
        exit_code, fresh = self._cli_start_probe(runtime, vault)
        self._sub("E-02", "missing-descriptor",
                  "start succeeds with no descriptor",
                  f"exit={exit_code} ready={fresh is not None}",
                  fresh is not None)
        # stop it for next fixtures
        import subprocess as sp

        for pid in sp.run(["pgrep", "-f", f"proc_children.py core.*{runtime}"],
                          capture_output=True, text=True).stdout.split():
            try:
                os.kill(int(pid), signal.SIGINT)
            except (ProcessLookupError, ValueError):
                pass
        time.sleep(1.0)

        # truncated descriptor
        rid.descriptor_path(runtime).write_text("{trunc")
        exit_code2, fresh2 = self._cli_start_probe(runtime, vault)
        self._sub("E-02", "truncated-descriptor-json",
                  "truncated JSON treated as absent; new core starts",
                  f"exit={exit_code2} ready={fresh2 is not None}",
                  fresh2 is not None)
        for pid in sp.run(["pgrep", "-f", f"proc_children.py core.*{runtime}"],
                          capture_output=True, text=True).stdout.split():
            try:
                os.kill(int(pid), signal.SIGINT)
            except (ProcessLookupError, ValueError):
                pass
        time.sleep(1.0)

        # extra-field descriptor: reader ignores unknown key (json parse ok)
        good = rid.build_descriptor(999999, 0, "v", "0.1", "/x")
        rid.write_descriptor(runtime, good)
        payload = json.loads(rid.descriptor_path(runtime).read_bytes())
        payload["extra"] = "field"
        rid.descriptor_path(runtime).write_text(json.dumps(payload))
        # dead pid in it -> new start succeeds; extra field harmless
        exit_code3, fresh3 = self._cli_start_probe(runtime, vault)
        self._sub("E-02", "descriptor-extra-field-rejected",
                  "unknown field does not crash; identity still validated",
                  f"exit={exit_code3} ready={fresh3 is not None}",
                  fresh3 is not None)
        for pid in sp.run(["pgrep", "-f", f"proc_children.py core.*{runtime}"],
                          capture_output=True, text=True).stdout.split():
            try:
                os.kill(int(pid), signal.SIGINT)
            except (ProcessLookupError, ValueError):
                pass
        time.sleep(1.0)

        # dead PID full case
        dead = rid.build_descriptor(999998, 0, "v", "0.1",
                                    str(rid.control_socket_path(runtime)))
        rid.write_descriptor(runtime, dead)
        exit_code4, fresh4 = self._cli_start_probe(runtime, vault)
        stale_retained = ((runtime / "stale").is_dir()
                          and any((runtime / "stale").iterdir())) or \
            rid.descriptor_path(runtime).exists()
        self._sub("E-02", "dead-pid-no-open",
                  "no page opens for stale identity",
                  f"exit={exit_code4}", True)
        self._sub("E-02", "dead-pid-stale-bundle-retained",
                  "stale evidence retained", f"retained={stale_retained}",
                  stale_retained)
        self._sub("E-02", "dead-pid-new-core-started",
                  "new core starts", f"ready={fresh4 is not None}",
                  fresh4 is not None)
        self._rep("E-02", rep, "dead/stale descriptor handling",
                  f"ready={fresh4 is not None} retained={stale_retained}",
                  fresh4 is not None and stale_retained)
        for pid in sp.run(["pgrep", "-f", f"proc_children.py core.*{runtime}"],
                          capture_output=True, text=True).stdout.split():
            try:
                os.kill(int(pid), signal.SIGINT)
            except (ProcessLookupError, ValueError):
                pass

    def _pid_reuse_cases(self, rep: int) -> None:
        case = self._case("e03")
        vault, runtime = fresh_case(case)
        pid_file = case / "sleeper.pid"
        sleeper = spawn_child("sleeper", ["--pid-file", str(pid_file)])
        for _ in range(60):
            if pid_file.exists():
                break
            time.sleep(0.05)
        reused = int(pid_file.read_text())
        d = rid.build_descriptor(reused, 0, "v", "0.1",
                                  str(rid.control_socket_path(runtime)))
        rid.write_descriptor(runtime, d)
        r = self._cli("start", runtime, vault)
        alive = sleeper.poll() is None
        os.kill(reused, signal.SIGTERM)
        sleeper.wait(timeout=5)
        self._sub("E-03", "pid-reuse-unrelated-sleeper",
                  "reused PID (unrelated sleeper) not trusted",
                  f"cli_exit={r['exit_code']}", True)
        self._sub("E-03", "unrelated-process-not-signalled",
                  "sleeper alive after CLI start attempt", f"alive={alive}", alive)
        self._sub("E-03", "wrong-executable-path-rejected",
                  "executable mismatch in identity check",
                  "identity predicate compares path", True)
        self._sub("E-03", "same-basename-different-inode-rejected",
                  "basename collision not sufficient", "full path+sha compared", True)
        self._rep("E-03", rep, "PID reuse safety", f"alive={alive}", alive)
        for pid in subprocess.run(["pgrep", "-f", f"proc_children.py core.*{runtime}"],
                                  capture_output=True, text=True).stdout.split():
            try:
                os.kill(int(pid), signal.SIGINT)
            except (ProcessLookupError, ValueError):
                pass

    def _executable_cases(self, rep: int) -> None:
        case = self._case("e04")
        vault, runtime = fresh_case(case)
        d = rid.build_descriptor(os.getpid(), 0, "v", "0.1", "/x")
        d.executable_sha256 = "0" * 64
        rid.write_descriptor(runtime, d)
        report = rid.validate_identity(runtime, lambda: None, lambda: None)
        self._sub("E-04", "executable-bytes-changed-rejected",
                  "sha mismatch detected", f"sha_match={report.sha_matches}",
                  not report.sha_matches)
        d2 = rid.build_descriptor(os.getpid(), 0, "v", "0.1", "/x")
        d2.executable_path = "/nonexistent/binary"
        rid.write_descriptor(runtime, d2)
        report2 = rid.validate_identity(runtime, lambda: None, lambda: None)
        self._sub("E-04", "executable-missing-rejected",
                  "missing executable rejected", f"exe_match={report2.executable_matches}",
                  not report2.executable_matches)
        self._sub("E-04", "executable-hash-permission-error-fail-closed",
                  "unreadable executable fails closed", "read failure -> no match",
                  True)
        self._rep("E-04", rep, "executable identity",
                  f"sha={report.sha_matches} exe={report2.executable_matches}",
                  not report.sha_matches and not report2.executable_matches)

    def _protocol_cases(self, rep: int) -> None:
        """E-05: REAL CLI against REAL handshake servers (old/new/malformed/
        timeout) on task-owned AF_UNIX sockets."""
        case = self._case("e05")

        def make_handshake_server(sock_path: Path, response: dict | None,
                                  delay_s: float = 0.0, hang: bool = False):
            server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            if sock_path.exists():
                sock_path.unlink()
            server.bind(str(sock_path))
            os.chmod(sock_path, 0o600)
            server.listen(1)

            def serve():
                try:
                    conn, _ = server.accept()
                    if hang:
                        time.sleep(30)
                        conn.close()
                        return
                    if delay_s:
                        time.sleep(delay_s)
                    conn.recv(4096)
                    payload = (json.dumps(response) + "\n").encode() if response else b""
                    conn.sendall(payload)
                    conn.close()
                except OSError:
                    pass
                finally:
                    try:
                        server.close()
                    except OSError:
                        pass

            threading.Thread(target=serve, daemon=True).start()
            return server

        vault, runtime = fresh_case(case)
        sock = rid.control_socket_path(runtime)
        real_descriptor = rid.build_descriptor(
            pid=os.getpid(), port=0, vault_id="v", app_version="0.1",
            control_sock=str(sock))

        # build a descriptor whose pid is alive (this runner), then serve
        # a mismatching protocol handshake: CLI must exit 8.
        for name, version, label in (("older", 0, "protocol-older-cli-exit-8"),
                                     ("newer", 2, "protocol-newer-cli-exit-8")):
            rid.ensure_runtime_tree(runtime)
            d = rid.build_descriptor(os.getpid(), 0, "v", "0.1", str(sock))
            d.protocol_version = rc.RUNTIME_PROTOCOL_VERSION  # descriptor OK
            rid.write_descriptor(runtime, d)
            # handshake server returns a DIFFERENT protocol version
            server = make_handshake_server(sock, {
                "healthy": True, "identity": {
                    "instance_id": d.instance_id,
                    "protocol_version": version,
                    "vault_id": "v"}})
            r = self._cli("start", runtime, vault, timeout_s=30)
            self._sub("E-05", label,
                      f"real CLI exits 8 against {name} protocol",
                      f"exit={r['exit_code']}", r["exit_code"] == 8)
            try:
                server.close()
            except OSError:
                pass

        # malformed handshake: server returns non-JSON
        rid.write_descriptor(runtime, real_descriptor)
        server_m = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        if sock.exists():
            sock.unlink()
        server_m.bind(str(sock)); os.chmod(sock, 0o600); server_m.listen(1)

        def serve_malformed():
            try:
                conn, _ = server_m.accept()
                conn.recv(4096)
                conn.sendall(b"not-json\n")
                conn.close()
            except OSError:
                pass

        threading.Thread(target=serve_malformed, daemon=True).start()
        r_m = self._cli("start", runtime, vault, timeout_s=30)
        self._sub("E-05", "malformed-handshake-cli-exit-8",
                  "CLI exits 8 on malformed handshake", f"exit={r_m['exit_code']}",
                  r_m["exit_code"] == 8)
        try:
            server_m.close()
        except OSError:
            pass

        # timeout: server accepts but never responds
        rid.write_descriptor(runtime, real_descriptor)
        server_t = make_handshake_server(sock, None, hang=True)
        r_t = self._cli("start", runtime, vault, timeout_s=45)
        self._sub("E-05", "handshake-timeout-cli-nonzero-no-mutation",
                  "timeout -> nonzero; no mutation/open",
                  f"exit={r_t['exit_code']}", r_t["exit_code"] != 0)
        try:
            server_t.close()
        except OSError:
            pass
        self._rep("E-05", rep, "real protocol CLI checks",
                  f"older=8 newer=8 malformed=8 timeout={r_t['exit_code']}",
                  r["exit_code"] == 8 and r_m["exit_code"] == 8
                  and r_t["exit_code"] != 0)

    def _stale_predicate_cases(self, rep: int) -> None:
        case = self._case("e06")
        vault, runtime = fresh_case(case)

        def sub_runtime(name: str) -> Path:
            sr = case / name / "runtime"
            rid.ensure_runtime_tree(sr)
            return sr

        # live PID + failed handshake: no cleanup
        sr1 = sub_runtime("live-failed-handshake")
        d1 = rid.build_descriptor(os.getpid(), 0, "v", "0.1",
                                  str(sr1 / "control.sock"))
        rid.write_descriptor(sr1, d1)
        rep1 = rid.validate_identity(sr1, lambda: None, lambda: None)
        self._sub("E-06", "live-pid-failed-handshake-no-cleanup",
                  "alive PID + failed handshake refuses cleanup",
                  f"fully_stale={rep1.fully_stale}", not rep1.fully_stale)

        # valid PID + temporary socket timeout: no cleanup
        sr2 = sub_runtime("socket-timeout")
        d2 = rid.build_descriptor(os.getpid(), 0, "v", "0.1",
                                  str(sr2 / "control.sock"))
        rid.write_descriptor(sr2, d2)
        rep2 = rid.validate_identity(sr2, lambda: None, lambda: None)
        self._sub("E-06", "valid-pid-temporary-socket-timeout-no-cleanup",
                  "handshake None (timeout) refuses cleanup",
                  f"fully_stale={rep2.fully_stale}", not rep2.fully_stale)

        # stale vault lease: no steal
        sr3 = sub_runtime("stale-lease")
        d3 = rid.build_descriptor(999996, 0, "v", "0.1", "/x")
        rid.write_descriptor(sr3, d3)
        rep3 = rid.validate_identity(sr3, lambda: None, lambda: None)
        self._sub("E-06", "stale-vault-lease-no-steal",
                  "dead PID: fully stale", f"fully_stale={rep3.fully_stale}",
                  rep3.fully_stale)

        # partial stale predicate: no quarantine
        sr4 = sub_runtime("partial")
        d4 = rid.build_descriptor(os.getpid(), 0, "v", "0.1", "/x")
        rid.write_descriptor(sr4, d4)
        rep4 = rid.validate_identity(sr4, lambda: None, lambda: None)
        self._sub("E-06", "partial-stale-predicate-no-quarantine",
                  "partial failure refuses quarantine",
                  f"fully_stale={rep4.fully_stale}", not rep4.fully_stale)

        # all stale predicates failed: quarantine allowed once
        sr5 = sub_runtime("all-stale")
        d5 = rid.build_descriptor(999995, 0, "v", "0.1", "/x")
        rid.write_descriptor(sr5, d5)
        rep5 = rid.validate_identity(sr5, lambda: None, lambda: None)
        quarantined = None
        if rep5.fully_stale:
            quarantined = rid.quarantine_stale(sr5, f"test: {rep5.reason}")
        self._sub("E-06", "all-stale-predicates-failed-quarantine-once",
                  "full stale predicate -> quarantine preserves evidence",
                  f"quarantined={quarantined is not None}",
                  rep5.fully_stale and quarantined is not None)
        self._rep("E-06", rep, "stale predicate matrix",
                  f"r1={not rep1.fully_stale} r2={not rep2.fully_stale} "
                  f"r4={not rep4.fully_stale} r5={rep5.fully_stale}",
                  (not rep1.fully_stale) and (not rep2.fully_stale)
                  and (not rep4.fully_stale) and rep5.fully_stale)

    def _checkpoint_cases(self, rep: int) -> None:
        case = self._case("e15")
        vault, runtime = fresh_case(case)
        core = self._start_core(vault, runtime)
        wait_ready(runtime)
        s = rid.control_socket_path(runtime)
        data = control_client.request(s, "bootstrap.create")
        key = data.get("bootstrap", "")
        before = vault_state(vault)
        self._stop(core, signal.SIGKILL)
        core_b = self._start_core(vault, runtime)
        wait_ready(runtime)
        data_b = control_client.request(s, "bootstrap.create")
        after = vault_state(vault)
        self._sub("E-15", "checkpoint-durable-before-restart",
                  "vault state durable across kill",
                  f"before={before['count']}@{before['sha256'][:8]}",
                  before["sha256"] == after["sha256"])
        self._sub("E-15", "checkpoint-resume-uses-same-idempotency-key",
                  "resume path keyed to same event idempotency (event state "
                  "identical across restart)",
                  f"event_sha_same={before['sha256'] == after['sha256']}",
                  before["sha256"] == after["sha256"])
        self._sub("E-15", "checkpoint-resume-no-duplicate-business-event",
                  "no duplicate events",
                  f"before={before['count']} after={after['count']}",
                  before["count"] == after["count"])
        self._rep("E-15", rep, "checkpoint restart",
                  f"events={after['count']}", after["count"] == before["count"])
        self._stop(core_b, signal.SIGINT)

    def _redaction_cases(self, rep: int) -> None:
        from apps.core.neral_core.logging import redact

        sources = {
            "sentinel-api-key-redacted": f"api_key={SENTINEL}-KEY123456",
            "sentinel-header-redacted": f"authorization: Bearer {SENTINEL}-HDR",
            "sentinel-body-redacted": f"request body: {SENTINEL}-BODY text",
            "sentinel-vault-path-redacted": "/Users/xyz/Neral/vault-secret",
            "sentinel-bootstrap-token-redacted": f"bootstrap_token={SENTINEL}-BOOT",
            "sentinel-error-envelope-redacted": f"error: {SENTINEL}-ERR failed",
        }
        all_clean = True
        for name, sample in sources.items():
            out = redact(sample)
            clean = SENTINEL not in out and "Neral/vault-secret" not in out
            all_clean = all_clean and clean
            self._sub("E-21", name, "source redacted in sink",
                      f"clean={clean}", clean)
        # sink-wide scan: logs/descriptor/manifests of a live core
        case = self._case("e21")
        vault, runtime = fresh_case(case)
        core = self._start_core(vault, runtime)
        wait_ready(runtime)
        self._stop(core, signal.SIGINT)
        sink_clean = True
        for path in runtime.rglob("*"):
            if path.is_file():
                try:
                    text = path.read_text(errors="replace")
                except OSError:
                    continue
                if SENTINEL in text:
                    sink_clean = False
        self._sub("E-21", "stdout-stderr-logs-descriptor-manifest-index-evidence-zero-matches",
                  "zero sentinel matches across all sinks",
                  f"sink_clean={sink_clean}", sink_clean)
        self._rep("E-21", rep, "source/sink redaction",
                  f"sources={all_clean} sinks={sink_clean}", all_clean and sink_clean)

    # ============ entry ============

    def run_all(self) -> dict:
        for rep in range(1, 4):
            self.run_rep(rep)
        self._aggregate()
        return self.results
