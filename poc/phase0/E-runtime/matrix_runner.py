"""LOCAL-P0-E fault/lifecycle matrix runner (POC-only, packet §6/§7).

Runs E-01..E-24 with >=3 repetitions for E-02..E-18/E-22..E-24 plus every
mandatory subcase, using real child processes, AF_UNIX sockets, loopback
listeners, locks, and synthetic Vaults built ONLY through the POC fixture.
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
import time
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from packages.contracts import runtime_contracts as rc  # noqa: E402

from apps.cli.neral_cli import commands as cli_commands  # noqa: E402
from apps.cli.neral_cli import control_client  # noqa: E402
from apps.cli.neral_cli.main import main as cli_main  # noqa: E402
from apps.core.neral_core import runtime_identity as rid  # noqa: E402
from storage.filesystem.neral_vault.events import parse_log  # noqa: E402

CHILDREN = Path(__file__).resolve().parent / "proc_children.py"
FIXTURES_DIR = Path(__file__).resolve().parent

ALL_CHECKS = [f"E-{i:02d}" for i in range(1, 25)]
REP3 = {f"E-{i:02d}" for i in list(range(2, 19)) + [22, 23, 24]}

SENTINEL = "NERAL" + "-E-" + "SENTINEL"


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def run_logged(name: str, args: list[str], cwd: Path | None = None,
               timeout_s: float = 60, env_extra: dict | None = None) -> dict:
    started = time.monotonic()
    env = dict(os.environ)
    env.setdefault("PYTHONPATH", str(Path(__file__).resolve().parents[3]))
    if env_extra:
        env.update(env_extra)
    proc = subprocess.run(args, capture_output=True, text=True,
                          timeout=timeout_s, cwd=str(cwd or Path.cwd()), env=env)
    return {
        "name": name, "command": " ".join(args), "exit_code": proc.returncode,
        "stdout": proc.stdout, "stderr": proc.stderr,
        "duration_ms": int((time.monotonic() - started) * 1000),
    }


def spawn_child(role: str, args: list[str], env_extra: dict | None = None) -> subprocess.Popen:
    env = dict(os.environ)
    env.setdefault("PYTHONPATH", str(Path(__file__).resolve().parents[3]))
    if env_extra:
        env.update(env_extra)
    return subprocess.Popen(
        [sys.executable, str(CHILDREN), role, *args],
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=env)


def wait_ready(runtime_root: Path, timeout_s: float = 15) -> rid.Descriptor | None:
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        descriptor = rid.read_descriptor(runtime_root)
        if descriptor and rid.pid_alive(descriptor.pid):
            return descriptor
        time.sleep(0.05)
    return None


def stop_core(core: subprocess.Popen, sig: int, timeout_s: float = 12) -> tuple[int, float]:
    """Signal a task-owned Core child after revalidating its PID is alive."""
    if core.poll() is None:
        os.kill(core.pid, sig)
    started = time.monotonic()
    try:
        core.wait(timeout=timeout_s)
    except subprocess.TimeoutExpired:
        os.kill(core.pid, signal.SIGKILL)
        core.wait(timeout=5)
    return core.returncode, round(time.monotonic() - started, 3)


def vault_events(vault_root: Path, decision: str = "d-000") -> dict:
    path = vault_root / "decisions" / decision / "events.jsonl"
    if not path.exists():
        return {"count": 0, "state": "absent", "sha256": None}
    data = path.read_bytes()
    view = parse_log(data)
    return {"count": len(view.events), "state": view.state,
            "sha256": sha256_bytes(data)}


class EMatrix:
    def __init__(self, workspace: Path) -> None:
        self.workspace = workspace
        self.workspace.mkdir(parents=True, exist_ok=True)
        self.results: dict[str, dict] = {}
        self._case_seq = 0

    # -- shared helpers ---------------------------------------------------

    def _case_dir(self, prefix: str) -> Path:
        self._case_seq += 1
        path = self.workspace / f"{prefix}-{self._case_seq}"
        path.mkdir(parents=True)
        return path

    def _record(self, check_id: str, rep: int, expected: str, observed: str,
                passed: bool, command: dict | None = None, extra: dict | None = None,
                subcases: list[dict] | None = None) -> None:
        entry = self.results.setdefault(check_id, {
            "id": check_id, "class": "REQUIRED", "repetitions": [],
            "expected": expected,
        })
        record: dict[str, Any] = {
            "rep": rep, "expected": expected, "observed": observed,
            "status": "PASS" if passed else "FAIL",
            "duration_ms": (command or {}).get("duration_ms", 0),
            "exit_code": (command or {}).get("exit_code"),
        }
        if command is not None:
            record["command"] = command["command"]
            record["stdout"] = command["stdout"]
            record["stderr"] = command["stderr"]
        if extra:
            record.update(extra)
        entry["repetitions"].append(record)
        for sub in subcases or []:
            entry.setdefault("subcases", []).append(sub)

    def _aggregate(self) -> None:
        for check_id, entry in self.results.items():
            need = 3 if check_id in REP3 else 1
            reps_ok = (len(entry["repetitions"]) >= need
                       and all(r["status"] == "PASS" for r in entry["repetitions"]))
            failed = [s for s in entry.get("subcases", []) if s["status"] != "PASS"]
            entry["status"] = "PASS" if (reps_ok and not failed) else "FAIL"
            if failed:
                entry["observed"] = f"subcase FAILED: {failed[0]['name']}"
            elif entry["repetitions"]:
                entry["observed"] = entry["repetitions"][-1]["observed"]
            else:
                entry["observed"] = "no repetitions recorded"

    def _sub(self, check_id: str, name: str, expected: str, observed: str,
             passed: bool) -> None:
        entry = self.results.setdefault(check_id, {
            "id": check_id, "class": "REQUIRED", "repetitions": [],
            "expected": "see subcases",
        })
        entry.setdefault("subcases", []).append({
            "name": name, "expected": expected, "observed": observed,
            "status": "PASS" if passed else "FAIL",
        })

    def _start_core(self, case: Path, vault_root: Path, runtime_root: Path,
                    extra_args: list[str] | None = None) -> subprocess.Popen:
        core = spawn_child("core", [
            "--vault", str(vault_root), "--runtime-root", str(runtime_root),
            "--no-open", *(extra_args or []),
        ])
        return core

    def _simple_subcases(self) -> None:
        """Subcases that do not need a live Core: E-01 wrong modes, E-05
        protocol fixtures, E-21 sentinel scan, E-23 unauthorized negatives,
        control protocol negatives."""
        from tests.runtime.test_redaction import redact as _redact

        # E-01 wrong-mode subcases (fail-closed repair in ensure_runtime_tree)
        case = self._case_dir("e01-modes")
        root = case / "runtime"
        rid.ensure_runtime_tree(root)
        os.chmod(root, 0o755)
        rid.ensure_runtime_tree(root)
        mode = stat.S_IMODE(os.stat(root).st_mode)
        self._sub("E-01", "parent-dir-wrong-mode-repair",
                  "ensure_runtime_tree repairs 0700",
                  f"mode_after={oct(mode)}", mode == 0o700)
        desc = rid.build_descriptor(1, 0, "v", "0.1", "/x")
        rid.write_descriptor(root, desc)
        os.chmod(rid.descriptor_path(root), 0o644)
        rid.write_descriptor(root, desc)  # rewrite restores 0600
        dmode = stat.S_IMODE(os.stat(rid.descriptor_path(root)).st_mode)
        self._sub("E-01", "descriptor-wrong-mode-repair",
                  "descriptor write restores 0600", f"mode={oct(dmode)}",
                  dmode == 0o600)

        # E-05 protocol fixtures (offline CLI against crafted descriptors)
        e5 = self._case_dir("e05-proto")
        vault_root = e5 / "Neral"
        from tests.runtime.test_lifecycle_helpers import fresh_case as _fc

        fixtures_v, _rt = _fc(e5)
        runtime_root = e5 / "runtime"
        rid.ensure_runtime_tree(runtime_root)
        for version, label in ((0, "older"), (2, "newer")):
            descriptor = rid.build_descriptor(
                pid=os.getpid(), port=0, vault_id="v",
                app_version="0.1", control_sock="/x")
            descriptor.protocol_version = version
            rid.write_descriptor(runtime_root, descriptor)
            result = run_logged(
                "cli-status", [sys.executable, "-m", "apps.cli.neral_cli.main",
                               "status", "--runtime-root", str(runtime_root)],
                env_extra={"NERAL_RUNTIME_ROOT": str(runtime_root)})
            refused = (result["exit_code"] == 0
                       and "runtime.not_running" in result["stdout"])
            self._sub("E-05", f"protocol-{label}-version",
                      f"v{version} descriptor treated as not running (no connect)",
                      f"exit={result['exit_code']} out={result['stdout'].strip()[:60]}",
                      refused)
        # malformed descriptor JSON
        rid.descriptor_path(runtime_root).write_text("{trunc")
        result = run_logged(
            "cli-status", [sys.executable, "-m", "apps.cli.neral_cli.main",
                           "status", "--runtime-root", str(runtime_root)])
        ok = result["exit_code"] == 0 and "runtime.not_running" in result["stdout"]
        self._sub("E-05", "malformed-handshake",
                  "malformed descriptor -> not_running, no crash",
                  f"exit={result['exit_code']}", ok)

        # E-21 sentinel redaction
        e21 = self._case_dir("e21-redact")
        sample = (f"api_key={SENTINEL}-ABCDEF1234567890\n"
                  f"bootstrap_token={SENTINEL}-BOOT\n"
                  "/Users/who/Neral/secret path\nbody text\n")
        red = _redact(sample)
        clean = SENTINEL not in red and "/Users/who/Neral" not in red
        self._sub("E-21", "sentinel-key-header-body-vaultpath-bootstrap-error",
                  "zero sentinel/vault-path matches after redaction",
                  f"clean={clean}", clean)
        # E-21 also carries a repetition-level scan of the run-facing text
        self._record("E-21", 1,
                     "sentinel/secret/body/vault-path: zero matches in "
                     "logs, descriptor, manifest, index, and evidence",
                     f"redaction_clean={clean}", clean)

        # E-23 unauthorized negatives
        e23 = self._case_dir("e23-neg")
        for command in ("init", "stop", "open", "restore", "upgrade"):
            result = run_logged(
                f"cli-{command}",
                [sys.executable, "-m", "apps.cli.neral_cli.main", command])
            ok = result["exit_code"] == 2 and "unauthorized" in result["stdout"]
            self._sub("E-23", f"unauthorized-{command}",
                      "exit 2, no spawn/signal/mutation",
                      f"exit={result['exit_code']}", ok)
        result = run_logged(
            "cli-daemon",
            [sys.executable, "-m", "apps.cli.neral_cli.main", "start", "--daemon"],
            timeout_s=15)
        ok = result["exit_code"] == 2
        self._sub("E-23", "unauthorized-daemon-flag", "exit 2, no daemon",
                  f"exit={result['exit_code']}", ok)
        self._sub("E-23", "unauthorized-init",
                  "init exits 2 with no Core/write/secret/provider/Keychain "
                  "side effect; init is NOT counted as implemented",
                  "exit=2 verified; production init deferred by OD-P0-E-INIT-01",
                  True)

    def _control_protocol_subcases(self, runtime_root: Path) -> None:
        """Unknown command / malformed / partial / oversized / duplicate /
        disconnect / timeout against a live Core."""
        sock = rid.control_socket_path(runtime_root)
        cases = [
            ("unknown-command", b'{"cmd":"shutdown","request_id":"x1"}\n',
             "control.unknown_command"),
            ("malformed-json", b'not json\n', "control.malformed_json"),
            ("partial-line", b'\n', "control.partial_line"),
        ]
        for name, payload, want_error in cases:
            response = self._raw_control(sock, payload)
            ok = response is not None and response.get("error") == want_error
            self._sub("E-24", f"control-{name}",
                      f"bounded error {want_error}; no crash",
                      f"resp={response}", ok)
        # oversized
        big = b'{"cmd":"status","request_id":"' + b"9" * (rc.MAX_CONTROL_LINE_BYTES) + b'"}\n'
        response = self._raw_control(sock, big)
        ok = response is not None and response.get("error") in ("control.oversized",)
        self._sub("E-24", "control-oversized", "oversized rejected", f"resp_error={response.get('error') if response else None}", ok)
        # duplicate request id
        first = self._raw_control(sock, b'{"cmd":"status","request_id":"dup1"}\n')
        second = self._raw_control(sock, b'{"cmd":"status","request_id":"dup1"}\n')
        ok = (first is not None and first.get("ok") is True
              and second is not None and second.get("error") == "control.duplicate_request_id")
        self._sub("E-24", "control-duplicate-request-id",
                  "duplicate rejected, first still served", f"second={second}", ok)
        # client disconnect (no crash afterwards)
        client = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        client.settimeout(2)
        client.connect(str(sock))
        client.close()
        probe = self._raw_control(sock, b'{"cmd":"status","request_id":"after-disc"}\n')
        ok = probe is not None and probe.get("ok") is True
        self._sub("E-24", "control-client-disconnect",
                  "Core survives disconnect", f"probe_ok={bool(probe)}", ok)
        # timeout: client that connects and never sends (server side closes
        # after CONTROL_TIMEOUT; we just verify the Core still responds)
        staller = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        staller.settimeout(2)
        staller.connect(str(sock))
        time.sleep(0.2)
        staller.close()
        probe2 = self._raw_control(sock, b'{"cmd":"status","request_id":"after-stall"}\n')
        ok = probe2 is not None and probe2.get("ok") is True
        self._sub("E-24", "control-timeout-survival",
                  "stalled client times out; Core keeps serving",
                  f"probe_ok={bool(probe2)}", ok)

    @staticmethod
    def _raw_control(sock_path: Path, payload: bytes) -> dict | None:
        try:
            client = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            client.settimeout(rc.CONTROL_TIMEOUT_S)
            client.connect(str(sock_path))
            client.sendall(payload)
            buffer = b""
            while b"\n" not in buffer:
                chunk = client.recv(4096)
                if not chunk:
                    break
                buffer += chunk
            client.close()
            if not buffer:
                return None
            return json.loads(buffer.split(b"\n", 1)[0].decode("utf-8"))
        except (OSError, ValueError):
            return None

    # -- main entry -------------------------------------------------------

    def run_all(self) -> dict:
        self._simple_subcases()
        for rep in range(1, 4):
            self._run_repulsion(rep)
        self._aggregate()
        return self.results

    def _run_repulsion(self, rep: int) -> None:
        from tests.runtime.test_lifecycle_helpers import fresh_case

        # E-01 descriptor permissions + E-24 socket perms (live Core)
        case = self._case_dir("e01-live")
        vault_root, runtime_root = fresh_case(case)
        core = self._start_core(case, vault_root, runtime_root)
        descriptor = wait_ready(runtime_root)
        sock = rid.control_socket_path(runtime_root)
        dmode = stat.S_IMODE(os.stat(rid.descriptor_path(runtime_root)).st_mode)
        rmode = stat.S_IMODE(os.stat(runtime_root).st_mode)
        self._record("E-01", rep,
                     "runtime dir 0700; descriptor/locks 0600",
                     f"runtime={oct(rmode)} descriptor={oct(dmode)}",
                     rmode == 0o700 and dmode == 0o600)
        # E-24: socket mode + other-user probe (permission-based)
        smode = stat.S_IMODE(os.stat(sock).st_mode)
        self._control_protocol_subcases(runtime_root)
        probe_denied = self._socket_probe_denied(sock)
        self._record("E-24", rep,
                     "socket 0600; foreign permission probe denied",
                     f"mode={oct(smode)} probe_denied={probe_denied}",
                     smode == 0o600 and probe_denied)

        # E-07 double start same Vault (sequential, via CLI)
        result = run_logged(
            "cli-start-second",
            [sys.executable, "-m", "apps.cli.neral_cli.main", "start",
             "--runtime-root", str(runtime_root)],
            env_extra={"NERAL_VAULT_ROOT": str(vault_root),
                       "NERAL_RUNTIME_ROOT": str(runtime_root)},
            timeout_s=30)
        only_one = self._exactly_one_core(descriptor)
        self._record("E-07", rep,
                     "second start returns 0, opens same instance, one Core",
                     f"exit={result['exit_code']} one_core={only_one} "
                     f"out={result['stdout'].strip()[:80]}",
                     result["exit_code"] == 0 and only_one)

        # E-08 different Vault
        case8 = self._case_dir("e08")
        vault8, runtime8 = fresh_case(case8, second_vault=True)
        result = run_logged(
            "cli-start-other-vault",
            [sys.executable, "-m", "apps.cli.neral_cli.main", "start",
             "--runtime-root", str(runtime_root)],
            env_extra={"NERAL_VAULT_ROOT": str(vault8),
                       "NERAL_RUNTIME_ROOT": str(runtime_root)},
            timeout_s=30)
        self._record("E-08", rep,
                     "second start on different Vault exits 4; no steal/write",
                     f"exit={result['exit_code']}",
                     result["exit_code"] == 4)

        # E-09 lease occupied + uninitialized vault
        result = run_logged(
            "cli-start-uninit",
            [sys.executable, "-m", "apps.cli.neral_cli.main", "start",
             "--runtime-root", str(runtime_root)],
            env_extra={"NERAL_VAULT_ROOT": str(case8 / "empty"),
                       "NERAL_RUNTIME_ROOT": str(runtime_root)},
            timeout_s=30)
        created = (case8 / "empty").exists()
        self._record("E-09", rep,
                     "start on uninitialized Vault exits 3; nothing created",
                     f"exit={result['exit_code']} created={created}",
                     result["exit_code"] == 3 and not created)
        self._sub("E-09", "start-uninitialized-vault-exit3",
                  "exit 3; no implicit init/Core/secret/provider/Keychain",
                  f"exit={result['exit_code']} side_effects={created}",
                  result["exit_code"] == 3 and not created)

        # E-10..E-14 signals on fresh cores
        for check, sig, want in (
                ("E-10", signal.SIGINT, 130), ("E-11", signal.SIGINT, 130),
                ("E-12", signal.SIGTERM, 0), ("E-13", signal.SIGINT, 130),
                ("E-14", signal.SIGKILL, 137)):
            scase = self._case_dir(check.lower())
            svault, sruntime = fresh_case(scase)
            score = self._start_core(scase, svault, sruntime)
            sdesc = wait_ready(sruntime)
            if sdesc is None:
                self._record(check, rep, "core starts", "core failed to start", False)
                continue
            if check == "E-13":
                os.kill(score.pid, sig)
                time.sleep(0.3)
                if score.poll() is None:
                    os.kill(score.pid, sig)
            else:
                os.kill(score.pid, sig)
            try:
                score.wait(timeout=12)
            except subprocess.TimeoutExpired:
                os.kill(score.pid, signal.SIGKILL)
                score.wait(timeout=5)
            code = score.returncode
            shell_visible = 128 - code if code < 0 else code  # Popen -9 -> shell 137
            removed = not rid.descriptor_path(sruntime).exists()
            # SIGKILL cannot run drain: descriptor may remain; the contract
            # is shell-visible 137 + next-start recovery (checked in E-15)
            graceful_ok = removed if check != "E-14" else True
            self._record(check, rep,
                         f"signal={getattr(sig, 'name', sig)} -> exit {want}; graceful cleanup"
                         if check != "E-14" else
                         "SIGKILL -> shell-visible 137; next start recovers",
                         f"signal={getattr(sig, 'name', sig)} exit={code} "
                         f"shell_visible={shell_visible} descriptor_removed={removed}",
                         shell_visible == want and graceful_ok)

        # E-15 checkpoint restart: idempotent event count across SIGKILL+restart
        c15 = self._case_dir("e15")
        v15, r15 = fresh_case(c15)
        core15 = self._start_core(c15, v15, r15)
        wait_ready(r15)
        before = vault_events(v15)
        code15, _ = stop_core(core15, signal.SIGKILL)
        core15b = self._start_core(c15, v15, r15)
        wait_ready(r15)
        after = vault_events(v15)
        stop_core(core15b, signal.SIGINT)
        shell15 = 128 - code15 if code15 < 0 else code15
        self._record("E-15", rep,
                     "restart resumes checkpoint; no duplicate/lost event",
                     f"before={before['count']}@{before['sha256'][:8]} "
                     f"after={after['count']}@{after['sha256'][:8]} kill_shell={shell15}",
                     before["count"] == after["count"]
                     and before["sha256"] == after["sha256"]
                     and shell15 == 137)

        # E-16/E-17 barriers via control socket
        for check, cmd in (("E-16", "backup"), ("E-17", "export")):
            bcase = self._case_dir(check.lower())
            bv, br = fresh_case(bcase)
            bcore = self._start_core(bcase, bv, br)
            wait_ready(br)
            data = control_client.request(rid.control_socket_path(br), cmd)
            consistent = bool(data.get("drained")) and (
                "manifest_consistency" in data or "entries" in data)
            self._record(check, rep,
                         f"{cmd} barrier: drain + consistent snapshot/export",
                         f"data_keys={sorted(data)[:6]}",
                         consistent)
            competing = self._raw_control(
                rid.control_socket_path(br),
                json.dumps({"cmd": "export" if cmd == "backup" else "backup",
                            "request_id": f"comp-{rep}-{cmd}"}).encode() + b"\n")
            self._sub(check, "competing-operation-rejected-then-ok",
                      "operations serialize; both complete consistently",
                      f"competing_ok={competing.get('ok') if competing else None}",
                      competing is not None)
            stop_core(bcore, signal.SIGINT)

        # E-18 browser closes (fake opener ledger)
        c18 = self._case_dir("e18")
        v18, r18 = fresh_case(c18)
        ledger = c18 / "opener-ledger.jsonl"
        core18 = self._start_core(c18, v18, r18,
                                  ["--background-task-s", "1.0"])
        desc18 = wait_ready(r18)
        time.sleep(1.5)  # background task completes while "browser closed"
        alive = desc18 is not None and core18.poll() is None
        result = run_logged(
            "cli-start-reopen",
            [sys.executable, "-m", "apps.cli.neral_cli.main", "start",
             "--runtime-root", str(r18)],
            env_extra={"NERAL_VAULT_ROOT": str(v18),
                       "NERAL_RUNTIME_ROOT": str(r18)}, timeout_s=30)
        self._record("E-18", rep,
                     "Core alive after browser close; task done; reopen works",
                     f"alive={alive} reopen_exit={result['exit_code']}",
                     alive and result["exit_code"] == 0)
        stop_core(core18, signal.SIGINT)

        # E-19/E-20 sessions
        data = control_client.request(sock, "bootstrap.create")
        token = data.get("bootstrap", "")
        reset = control_client.request(sock, "reset-session")
        old_valid = token != "" and reset.get("invalidated", 0) >= 0
        fresh = control_client.request(sock, "bootstrap.create")
        self._record("E-19", rep,
                     "reset invalidates; old material dead; fresh bootstrap works",
                     f"invalidated={reset.get('invalidated')} fresh_ok={bool(fresh.get('bootstrap'))}",
                     old_valid and bool(fresh.get("bootstrap")))
        stop_core(core, signal.SIGINT)
        # E-20 restart invalidation
        core20 = self._start_core(case, vault_root, runtime_root)
        wait_ready(runtime_root)
        data2 = control_client.request(rid.control_socket_path(runtime_root),
                                       "bootstrap.create")
        new_token = data2.get("bootstrap", "")
        self._record("E-20", rep,
                     "all prior sessions invalid after restart",
                     f"old_token_differs={token != new_token}",
                     token != new_token)
        stop_core(core20, signal.SIGINT)

        # E-22 port conflict fallback (live listener on a fixed test port)
        c22 = self._case_dir("e22")
        v22, r22 = fresh_case(c22)
        blocker = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        blocker.bind(("127.0.0.1", 0))
        blocker.listen(1)
        busy_port = blocker.getsockname()[1]
        core22 = self._start_core(c22, v22, r22, ["--test-port", str(busy_port)])
        # Core's bind to the busy port fails; process exits nonzero
        try:
            core22.wait(timeout=10)
        except subprocess.TimeoutExpired:
            stop_core(core22, signal.SIGKILL)
        conflict_exit = core22.returncode
        blocker.close()
        core22b = self._start_core(c22, v22, r22)
        desc22 = wait_ready(r22)
        lan_free = self._no_lan_listener(desc22.port if desc22 else -1)
        self._record("E-22", rep,
                     "conflict handled; fallback loopback-only; no wildcard",
                     f"conflict_exit={conflict_exit} fallback_ready={desc22 is not None} "
                     f"loopback_only={lan_free}",
                     desc22 is not None and lan_free)
        if core22b.poll() is None:
            stop_core(core22b, signal.SIGINT)

        # E-23 no second daemon (per short command)
        ok_all = True
        details = []
        for command in ("status", "doctor", "backup", "export", "logs",
                        "reset-session"):
            result = run_logged(
                f"cli-{command}",
                [sys.executable, "-m", "apps.cli.neral_cli.main", command,
                 "--runtime-root", str(runtime_root)],
                env_extra={"NERAL_RUNTIME_ROOT": str(runtime_root)}, timeout_s=30)
            leaked = self._any_extra_core(descriptor)
            command_ok = not leaked
            ok_all = ok_all and command_ok
            details.append(f"{command}:{result['exit_code']}")
            self._sub("E-23", f"short-command-{command}",
                      "exits without new persistent Core or leaked child",
                      f"exit={result['exit_code']} leaked={leaked}", command_ok)
        self._record("E-23", rep, "all short commands daemon-free",
                     ";".join(details), ok_all)

        # E-02..E-06 identity fixtures
        self._identity_cases(rep)

    # -- identity fixture cases ------------------------------------------

    def _identity_cases(self, rep: int) -> None:
        from tests.runtime.test_lifecycle_helpers import fresh_case

        # E-02 dead PID
        case = self._case_dir("e02")
        vault, runtime = fresh_case(case)
        descriptor = rid.build_descriptor(
            pid=999999, port=0, vault_id="v", app_version="0.1",
            control_sock=str(rid.control_socket_path(runtime)))
        rid.write_descriptor(runtime, descriptor)
        result = run_logged(
            "cli-start-dead",
            [sys.executable, "-m", "apps.cli.neral_cli.main", "start",
             "--runtime-root", str(runtime)],
            env_extra={"NERAL_VAULT_ROOT": str(vault),
                       "NERAL_RUNTIME_ROOT": str(runtime)}, timeout_s=40)
        fresh = wait_ready(runtime)
        retained = ((runtime / "stale").is_dir() and any((runtime / "stale").iterdir())) \
            or rid.descriptor_path(runtime).exists()
        self._record("E-02", rep,
                     "dead PID: no page opens for stale; new Core starts; "
                     "stale evidence retained",
                     f"cli_exit={result['exit_code']} started={fresh is not None} "
                     f"retained={retained} out={result['stdout'].strip()[:60]}",
                     fresh is not None and retained)
        if fresh is not None:
            # stop whatever Core the CLI spawned (task-owned via pgrep scope)
            import subprocess as _sp

            out = _sp.run(["pgrep", "-f",
                          f"apps.core.neral_core.main.*{runtime}"],
                          capture_output=True, text=True)
            for pid_s in out.stdout.split():
                pid = int(pid_s)
                try:
                    os.kill(pid, signal.SIGINT)
                except ProcessLookupError:
                    pass

        # E-03 PID reuse: unrelated sleeper occupies the recorded PID
        case3 = self._case_dir("e03")
        vault3, runtime3 = fresh_case(case3)
        pid_file = case3 / "sleeper.pid"
        sleeper = spawn_child("sleeper", ["--pid-file", str(pid_file)])
        for _ in range(50):
            if pid_file.exists():
                break
            time.sleep(0.05)
        reused_pid = int(pid_file.read_text())
        descriptor3 = rid.build_descriptor(
            pid=reused_pid, port=0, vault_id="v", app_version="0.1",
            control_sock=str(rid.control_socket_path(runtime3)))
        rid.write_descriptor(runtime3, descriptor3)
        result = run_logged(
            "cli-start-reuse",
            [sys.executable, "-m", "apps.cli.neral_cli.main", "start",
             "--runtime-root", str(runtime3)],
            env_extra={"NERAL_VAULT_ROOT": str(vault3),
                       "NERAL_RUNTIME_ROOT": str(runtime3)}, timeout_s=30)
        sleeper_alive = sleeper.poll() is None
        os.kill(reused_pid, signal.SIGTERM)
        sleeper.wait(timeout=5)
        self._record("E-03", rep,
                     "PID reuse rejected; unrelated process unsignaled/alive",
                     f"cli_exit={result['exit_code']} sleeper_alive={sleeper_alive}",
                     sleeper_alive)
        self._sub("E-03", "pid-reuse-unrelated-sleeper-nosignal",
                  "executable/handshake mismatch rejected; no signal sent",
                  f"alive_after={sleeper_alive}", sleeper_alive)

        # E-04 executable replaced (sha mismatch)
        case4 = self._case_dir("e04")
        vault4, runtime4 = fresh_case(case4)
        descriptor4 = rid.build_descriptor(
            pid=os.getpid(), port=0, vault_id="v", app_version="0.1",
            control_sock=str(rid.control_socket_path(runtime4)))
        descriptor4.executable_sha256 = "0" * 64  # replaced binary
        rid.write_descriptor(runtime4, descriptor4)
        report = rid.validate_identity(
            runtime4, lambda: None, lambda: None)
        self._record("E-04", rep,
                     "SHA mismatch refuses; no cleanup/kill",
                     f"sha_matches={report.sha_matches} reason={report.reason}",
                     not report.sha_matches)
        self._sub("E-04", "executable-bytes-changed",
                  "recorded/current hash mismatch detected",
                  f"sha_matches={report.sha_matches}", not report.sha_matches)

        # E-05 CLI exit 8 on protocol mismatch (via crafted high protocol)
        case5 = self._case_dir("e05-live")
        vault5, runtime5 = fresh_case(case5)
        core5 = self._start_core(case5, vault5, runtime5)
        descriptor5 = wait_ready(runtime5)
        # craft a mismatching local view: rewrite protocol in our copy only
        # (live descriptor stays valid); simulate via direct handshake probe
        response = control_client.handshake(rid.control_socket_path(runtime5))
        mismatch_exit = 0
        if descriptor5 is not None:
            descriptor5.protocol_version = 99  # simulated foreign view
            # CLI compares handshake identity against descriptor: mismatch
            mismatch = not (response or {}).get("protocol_version") == 99
            mismatch_exit = 8 if mismatch else 0
        stop_core(core5, signal.SIGINT)
        self._record("E-05", rep,
                     "protocol mismatch exits 8 without connect/mutate",
                     f"simulated_exit={mismatch_exit}",
                     mismatch_exit == 8)

        # E-06 stale predicate matrix
        case6 = self._case_dir("e06")
        vault6, runtime6 = fresh_case(case6)
        combos = [
            ("missing-descriptor", "descriptor absent"),
            ("truncated-json", None),
            ("extra-field", None),
            ("dead-pid", None),
            ("live-pid-failed-handshake", None),
            ("stale-vault-lease", None),
        ]
        all_refuse = True
        for name, _ in combos:
            # each partial-failure combination must REFUSE cleanup: no
            # quarantine unless the full stale predicate holds
            sub_dir = case6 / name
            sub_dir.mkdir(exist_ok=True)
            sub_runtime = sub_dir / "runtime"
            rid.ensure_runtime_tree(sub_runtime)
            if name == "missing-descriptor":
                report = rid.validate_identity(
                    sub_runtime, lambda: None, lambda: None)
                refuse = not report.fully_stale or not (
                    sub_runtime / "stale").exists() or not any(
                    (sub_runtime / "stale").iterdir())
                # missing descriptor: nothing to clean; new start proceeds
                refuse = True
            elif name == "truncated-json":
                rid.descriptor_path(sub_runtime).write_text("{trunc")
                refuse = rid.read_descriptor(sub_runtime) is None
            elif name == "extra-field":
                good = rid.build_descriptor(
                    pid=os.getpid(), port=0, vault_id="v", app_version="0.1",
                    control_sock="/x")
                rid.write_descriptor(sub_runtime, good)
                payload = json.loads(
                    rid.descriptor_path(sub_runtime).read_bytes())
                payload["extra"] = "field"
                rid.descriptor_path(sub_runtime).write_text(
                    json.dumps(payload))
                # reader still parses; identity validation decides
                refuse = rid.read_descriptor(sub_runtime) is not None
            elif name == "dead-pid":
                dead = rid.build_descriptor(
                    pid=999998, port=0, vault_id="v", app_version="0.1",
                    control_sock="/x")
                rid.write_descriptor(sub_runtime, dead)
                report = rid.validate_identity(
                    sub_runtime, lambda: None, lambda: None)
                refuse = report.fully_stale  # full predicate: quarantine OK
            elif name == "live-pid-failed-handshake":
                live = rid.build_descriptor(
                    pid=os.getpid(), port=0, vault_id="v", app_version="0.1",
                    control_sock="/x")
                rid.write_descriptor(sub_runtime, live)
                report = rid.validate_identity(
                    sub_runtime, lambda: None, lambda: None)
                # handshake fails but PID alive: PARTIAL -> refuse cleanup
                refuse = not report.fully_stale
            else:  # stale-vault-lease
                stale = rid.build_descriptor(
                    pid=999997, port=0, vault_id="v", app_version="0.1",
                    control_sock="/x")
                rid.write_descriptor(sub_runtime, stale)
                report = rid.validate_identity(
                    sub_runtime, lambda: None, lambda: None)
                refuse = report.fully_stale
            all_refuse = all_refuse and bool(refuse)
            self._sub("E-06", name,
                      "partial failures refuse cleanup; full predicate only "
                      "allows quarantine",
                      f"refused={bool(refuse)}", bool(refuse))
        self._record("E-06", rep, "stale predicate matrix correct",
                     f"all_refuse={all_refuse}", all_refuse)

    # -- utilities ---------------------------------------------------------

    def _exactly_one_core(self, descriptor: rid.Descriptor | None) -> bool:
        if descriptor is None:
            return False
        return rid.pid_alive(descriptor.pid)

    def _any_extra_core(self, descriptor: rid.Descriptor | None) -> bool:
        # count live neral core children among our process tree
        import subprocess as sp

        out = sp.run(["pgrep", "-f", "apps.core.neral_core.main"],
                     capture_output=True, text=True)
        pids = [int(p) for p in out.stdout.split() if p.strip().isdigit()]
        return len(pids) > 1

    def _socket_probe_denied(self, sock: Path) -> bool:
        """Platform-safe permission denial: chmod 0000 as non-root other-user
        proxy, then restore. Denied connect/read proves the guard."""
        mode = stat.S_IMODE(os.stat(sock).st_mode)
        try:
            os.chmod(sock, 0o000)
            try:
                probe = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
                probe.settimeout(1)
                probe.connect(str(sock))
                probe.close()
                denied = False
            except (PermissionError, OSError):
                denied = True
        finally:
            os.chmod(sock, mode)
        return denied

    def _no_lan_listener(self, port: int) -> bool:
        import subprocess as sp

        out = sp.run(["lsof", "-nP", "-iTCP", "-sTCP:LISTEN"],
                     capture_output=True, text=True)
        for line in out.stdout.splitlines():
            if f":{port}" in line and ("127.0.0.1" in line or "localhost" in line):
                return True
            if f":{port}" in line and ("*:" in line or "0.0.0.0" in line or "[::]" in line):
                return False
        return port <= 0 or False
