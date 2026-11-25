"""Foreground Core composition root (packet §5.6).

Usage (POC children): python -m apps.core.neral_core.main
  --vault <vault-root> --runtime-root <dir> [--test-port N] [--hold-open]

Single-instance algorithm: runtime.lock non-blocking -> descriptor/handshake
validation -> D Vault writer lease -> D recovery BEFORE listen -> bind
127.0.0.1 port 0 -> publish descriptor -> READY/open.
"""
from __future__ import annotations

import argparse
import fcntl
import json
import os
import signal
import sys
import threading
import time
from pathlib import Path

import uvicorn

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from packages.contracts import runtime_contracts as rc

from apps.core.neral_core import browser as browser_mod
from apps.core.neral_core import recovery as recovery_mod
from apps.core.neral_core import runtime_identity as rid
from apps.core.neral_core.control import ControlServer
from apps.core.neral_core.lifecycle import Lifecycle
from apps.core.neral_core.logging import RedactingLogger
from apps.core.neral_core.mutation_gate import AdmissionClosed, MutationGate
from apps.core.neral_core.sessions import SessionStore
from storage.filesystem.neral_vault import backup as backup_mod
from storage.filesystem.neral_vault.errors import LockError
from storage.filesystem.neral_vault.vault import Vault

APP_VERSION = "0.1.0-poc-e"
_DEFAULT_OPENER = object()


class Core:
    def __init__(self, vault_root: Path, runtime_root: Path,
                 test_port: int = 0, opener=_DEFAULT_OPENER,
                 ready_file: Path | None = None,
                 background_task_s: float = 0.0) -> None:
        self.vault_root = Path(vault_root)
        self.runtime_root = Path(runtime_root)
        self.test_port = test_port
        # Preserve an explicit JSON opener=None as "do not open"; only the
        # default sentinel installs the production LaunchServices adapter.
        self.opener = (browser_mod.make_opener()
                       if opener is _DEFAULT_OPENER else opener)
        self.ready_file = ready_file
        self.background_task_s = background_task_s
        self.logger = RedactingLogger(vault_root=self.vault_root)
        self.lifecycle: Lifecycle | None = None
        self.gate = MutationGate(self._trace)
        self.sessions = SessionStore()
        self.control: ControlServer | None = None
        self.descriptor: rid.Descriptor | None = None
        self._uvicorn_server = None
        self._http_thread = None
        self.port = 0
        self._runtime_lock_fd: int | None = None
        self._vault_lock_fd: int | None = None
        self._vault: Vault | None = None
        self._barrier_lock = threading.Lock()
        self._stop = threading.Event()
        self._forced = threading.Event()
        self._bootstrap_value: str | None = None
        self._background_result: dict | None = None
        self.barrier_ledger: list[dict] = []

    # -- helpers ---------------------------------------------------------

    def _trace(self, event: str, fields: dict) -> None:
        self.logger.emit({"kind": "lifecycle", "event": event, **fields})

    def _handshake_view(self) -> dict | None:
        if self.descriptor is None:
            return None
        return {
            "instance_id": self.descriptor.instance_id,
            "protocol_version": self.descriptor.protocol_version,
            "vault_id": self.descriptor.vault_id,
        }

    # -- bootstrap ---------------------------------------------------------

    def run(self) -> int:
        rid.ensure_runtime_tree(self.runtime_root)

        # 1) uninitialized Vault: exit 3, no implicit init, no side effects
        vault_json = self.vault_root / "vault.json"
        if not vault_json.is_file():
            self._trace("start.refused", {"reason": "vault_uninitialized"})
            return rc.EXIT_VAULT_UNINITIALIZED

        # 2) runtime lock (non-blocking)
        lock_path = rid.runtime_lock_path(self.runtime_root)
        fd = os.open(lock_path, os.O_RDWR | os.O_CREAT, 0o600)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            os.close(fd)
            self._trace("start.refused", {"reason": "runtime_lock_busy"})
            return rc.EXIT_VAULT_CONFLICT
        os.chmod(lock_path, 0o600)
        self._runtime_lock_fd = fd

        self.lifecycle = Lifecycle("pending", self._lifecycle_trace)
        self.lifecycle.transition("STARTING", "runtime lock acquired")
        self.lifecycle.transition("RUNTIME_LOCKED", "runtime.lock held")

        # 3) D Vault writer lease (REMEDIATION-02 §6): the Vault-root
        # writer.lock is the CROSS-RUNTIME authority — two runtime roots
        # cannot both write one Vault. The runtime-local vault.lock remains
        # the E-01 observable but is not the ownership proof.
        vault = Vault.open(self.vault_root)
        vault.require_identity()
        try:
            vault.acquire_writer(blocking=False)  # depth 0→1 (lifetime)
        except LockError:
            self._release_runtime_lock()
            self._trace("start.refused", {"reason": "vault_writer_busy"})
            return rc.EXIT_VAULT_CONFLICT
        self._vault = vault
        vault_lock = rid.vault_lock_path(self.runtime_root)
        vfd = os.open(vault_lock, os.O_RDWR | os.O_CREAT, 0o600)
        try:
            fcntl.flock(vfd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            os.close(vfd)
            vault.release_writer()
            self._vault = None
            self._release_runtime_lock()
            self._trace("start.refused", {"reason": "vault_lease_busy"})
            return rc.EXIT_VAULT_CONFLICT
        os.chmod(vault_lock, 0o600)
        self._vault_lock_fd = vfd
        self.lifecycle.transition("VAULT_LOCKED", "vault lease held")

        # 4) D recovery BEFORE any listen/open
        decisions = recovery_mod.list_decisions(self.vault_root)
        recovery_report = recovery_mod.recover_all(vault, decisions)
        self._trace("d.recovery", {"report": recovery_report})
        self.lifecycle.transition("RECOVERING_D", "recovery complete")
        self._recovery_report = recovery_report

        # 5) uvicorn serves the minimal ASGI app on 127.0.0.1 inside THIS
        # Core PID (CORRECTIVE-01 §7.1): no raw AF_INET listener outside
        # uvicorn; Core owns signals and coordinates uvicorn shutdown.
        from apps.core.neral_core.web_surface import create_app as create_web_app

        self._uvicorn_server = None
        app = create_web_app(self)
        config = uvicorn.Config(
            app, host="127.0.0.1", port=self.test_port, log_level="warning",
            # Core owns SIGINT/SIGTERM: uvicorn must not install handlers
            # that race our drain coordinator.
            lifespan="off", access_log=False,)
        self._uvicorn_server = uvicorn.Server(config)
        # CorrMode: run uvicorn's serve in a thread; on port conflict the
        # startup fails and run() returns — detect via started flag and the
        # thread exiting, then surface a nonzero exit. Pre-bind is done by
        # Server.startup via config.bind inside serve().
        self._http_thread = threading.Thread(
            target=self._uvicorn_server.run, daemon=True)
        self._http_thread.start()
        # wait for uvicorn to bind (fail-closed within 10s)
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline:
            if self._uvicorn_server.started:
                break
            if not self._http_thread.is_alive():
                # startup failed (port conflict): fail closed
                self._release_vault_lock()
                self._release_runtime_lock()
                self._trace("start.failed", {"reason": "uvicorn_bind_failed"})
                return 4
            time.sleep(0.05)
        if not self._uvicorn_server.started:
            self._release_vault_lock()
            self._release_runtime_lock()
            return 4
        # recover the OS-selected port from the live listening socket
        for server in getattr(self._uvicorn_server, "servers", []):
            for sock in getattr(server, "sockets", []):
                self.port = sock.getsockname()[1]
                break
            if self.port:
                break
        if not self.port:
            # fallback: descriptor rewrite happens after; fail closed here
            self._release_vault_lock()
            self._release_runtime_lock()
            self._trace("start.failed", {"reason": "port_recovery_failed"})
            return 4
        self.lifecycle.transition("LISTENING_LOOPBACK", f"port {self.port}")

        # 6) publish descriptor
        self.descriptor = rid.build_descriptor(
            pid=os.getpid(), port=self.port,
            vault_id=vault.identity["vault_id"], app_version=APP_VERSION,
            control_sock=str(rid.control_socket_path(self.runtime_root)))
        self.lifecycle.instance_id = self.descriptor.instance_id
        rid.write_descriptor(self.runtime_root, self.descriptor)

        # 7) control socket
        self.control = ControlServer(
            rid.control_socket_path(self.runtime_root), self._handle, self._trace)
        self.control.start()

        # 8) signals
        signal.signal(signal.SIGINT, self._on_signal)
        signal.signal(signal.SIGTERM, self._on_signal)

        self.lifecycle.transition("READY", "descriptor published")
        self._trace("core.ready", {
            "instance_id": self.descriptor.instance_id, "port": self.port})

        # optional opener + background task (POC flags)
        if self.ready_file is not None:
            self.ready_file.write_text(self.descriptor.instance_id, encoding="utf-8")
        if self.opener is not None:
            self._open_page()
        if self.background_task_s > 0:
            self._start_background_task()

        self._serve_loop()
        return self._drain_and_exit()

    # -- second-start path ---------------------------------------------------

    def handle_bootstrap_create(self) -> dict:
        import secrets

        if self._bootstrap_value is None:
            self._bootstrap_value = secrets.token_urlsafe(32)
            if self.lifecycle and self.lifecycle.state == "READY":
                self.lifecycle.transition("BOOTSTRAP_CREATED", "bootstrap.create")
                self.lifecycle.transition("OPENED", "bootstrap.create")
                self.lifecycle.transition("RUNNING", "open")
        self.sessions.create(self._bootstrap_value)
        # P1-MVP fix (handoff §6.5): a second start must be able to open
        # the bootstrap page over HTTP too — issue a real one-time nonce
        # from the SAME store bootstrap_exchange validates against, plus
        # the instance id so the opener uses the C-allowed host shape.
        nonce = ""
        if getattr(self, "_c_nonces", None) is not None and self.descriptor:
            nonce = self._c_nonces.issue(self.descriptor.instance_id,
                                         self.port)
        return {"bootstrap": self._bootstrap_value, "port": self.port,
                "nonce": nonce,
                "instance_id": self.descriptor.instance_id if self.descriptor
                else ""}

    def _open_page(self) -> None:
        instance_id = self.descriptor.instance_id if self.descriptor else ""
        nonce = ""
        if instance_id and hasattr(self, "_c_nonces"):
            nonce = self._c_nonces.issue(instance_id, self.port)
        url = f"http://{instance_id}.localhost:{self.port}/bootstrap"
        if nonce:
            url += f"#n={nonce}"
        result = self.opener.open(url, self._bootstrap_value or "")
        self._trace("browser.open", {"result": result})

    def _start_background_task(self) -> None:
        def work() -> None:
            started = time.monotonic()
            time.sleep(self.background_task_s)
            self._background_result = {
                "completed": True, "duration_s": round(time.monotonic() - started, 3)}

        threading.Thread(target=work, daemon=True).start()

    # -- signals / serve -----------------------------------------------------

    def _on_signal(self, signum, frame) -> None:
        if self.lifecycle is None:
            return
        self.lifecycle.note_signal(signal.Signals(signum).name)
        self._trace("signal.received", {
            "signal": signal.Signals(signum).name,
            "count": self.lifecycle.signal_count})
        if self.lifecycle.signal_count >= 2:
            self._forced.set()
            self._stop.set()
            sys.stdout.flush()
            sys.stderr.flush()
            os._exit(130)  # second SIGINT: immediate forced exit
        self._stop.set()

    def _serve_loop(self) -> None:
        while not self._stop.is_set():
            time.sleep(0.05)

    def _drain_and_exit(self) -> int:
        assert self.lifecycle is not None
        signal_name = self.lifecycle.last_signal or "SIGINT"
        self.lifecycle.transition("DRAINING", f"first {signal_name}")
        drained = self.gate.drain(min(rc.DRAIN_TIMEOUT_S, 8.0))
        self._trace("drain.result", {"drained": drained,
                                     "in_flight": self.gate.in_flight})
        self.lifecycle.transition("CHECKPOINTED", "drain complete")
        self.lifecycle.transition("STOPPING", "closing listeners")
        if self.control is not None:
            self.control.stop()
        if self._uvicorn_server is not None:
            # Core-coordinated graceful uvicorn exit (no competing signals)
            self._uvicorn_server.should_exit = True
            if self._http_thread is not None:
                self._http_thread.join(timeout=3)
        # durably remove descriptor
        desc = rid.descriptor_path(self.runtime_root)
        if desc.exists():
            desc.unlink()
        rid.fsync_dir_safe(self.runtime_root)
        self._release_vault_lock()
        self._release_runtime_lock()
        self.lifecycle.transition("STOPPED", "shutdown complete")
        exit_code = 0 if signal_name == "SIGTERM" else 130
        self._trace("core.exit", {"code": exit_code})
        return exit_code

    def _lifecycle_trace(self, record: dict) -> None:
        self.logger.emit({"kind": "state_transition", **record})

    def _release_runtime_lock(self) -> None:
        if self._runtime_lock_fd is not None:
            fcntl.flock(self._runtime_lock_fd, fcntl.LOCK_UN)
            os.close(self._runtime_lock_fd)
            self._runtime_lock_fd = None

    def _release_vault_lock(self) -> None:
        if self._vault is not None:
            self._vault.release_writer()  # depth 1→0: lifetime release
            self._vault = None
        if self._vault_lock_fd is not None:
            fcntl.flock(self._vault_lock_fd, fcntl.LOCK_UN)
            os.close(self._vault_lock_fd)
            self._vault_lock_fd = None

    # -- control handlers ------------------------------------------------------

    def _handle(self, cmd: str, args: dict) -> dict:
        if cmd == "status":
            return {
                "state": self.lifecycle.state if self.lifecycle else "ABSENT",
                "instance_id": self.descriptor.instance_id if self.descriptor else None,
                "port": self.port,
                "vault_id": self.descriptor.vault_id if self.descriptor else None,
                "in_flight": self.gate.in_flight,
            }
        if cmd == "doctor":
            return {"healthy": True,
                    "identity": self._handshake_view() if self.descriptor else None}
        if cmd == "reset-session":
            count = self.sessions.reset()
            self._bootstrap_value = None  # next create issues fresh material
            return {"invalidated": count}
        if cmd == "bootstrap.create":
            return self.handle_bootstrap_create()
        if cmd == "mutation.state":
            return {"in_flight": self.gate.in_flight,
                    "admission_open": self.gate._admission_open,
                    "rejected": self.gate.rejected}
        if cmd == "mutation.begin":
            # POC-driven D-backed mutation seam: admit + report in-flight
            admission = self.gate.admit()
            self._active_admission = admission
            return {"in_flight": self.gate.in_flight}
        if cmd == "mutation.finish":
            if getattr(self, "_active_admission", None) is not None:
                self._active_admission.release()
                self._active_admission = None
            return {"in_flight": self.gate.in_flight}
        if cmd in ("backup", "export"):
            return self._run_barrier(cmd, args)
        raise ValueError(cmd)

    def _run_barrier(self, kind: str, args: dict) -> dict:
        assert self.lifecycle is not None
        barrier_state = "BARRIER_BACKUP" if kind == "backup" else "BARRIER_EXPORT"
        origin = self.lifecycle.state
        # mutual exclusion of backup/export (REMEDIATION-02 §9)
        if not self._barrier_lock.acquire(blocking=False):
            raise RuntimeError("barrier_busy")
        self.lifecycle.transition(barrier_state, f"{kind} requested")
        self.gate.close_admission(f"{kind}_in_progress")
        started = time.monotonic()
        try:
            drained = self.gate.drain(min(rc.DRAIN_TIMEOUT_S, 8.0))
            if kind == "backup":
                assert self._vault is not None
                manifest = backup_mod.backup(self._vault, drain_timeout_s=0.1)
                outcome = {
                    "kind": "backup",
                    "snapshot_path": "[REDACTED]",
                    "max_sequences": {
                        d: v.get("max_sequence")
                        for d, v in (manifest.get("decisions") or {}).items()},
                    "manifest_consistency": manifest.get("consistency"),
                }
            else:
                outcome = self._run_export(args)
        finally:
            self.gate.open_admission()
            self._barrier_lock.release()
            if self.lifecycle.state == barrier_state:
                self.lifecycle.transition(origin, f"{kind} complete; admission reopened")
        ledger = {
            "kind": kind, "drained": drained,
            "in_flight_at_end": self.gate.in_flight,
            "rejected": self.gate.rejected,
            "duration_s": round(time.monotonic() - started, 3),
            **outcome,
        }
        self.barrier_ledger.append(ledger)
        return ledger

    def _run_export(self, args: dict) -> dict:
        """Real export: writes files + a manifest under a task-owned dir."""
        import hashlib as _h

        export_root = Path(args.get("export_root") or
                           (self.runtime_root / "exports"))
        export_root.mkdir(parents=True, exist_ok=True)
        stamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
        export_dir = export_root / f"export-{stamp}"
        export_dir.mkdir()
        files = []
        max_seq = 0
        chain = None
        for path in sorted(self.vault_root.rglob("*")):
            if path.is_file() and path.name != "writer.lock":
                rel = path.relative_to(self.vault_root)
                data = path.read_bytes()
                target = export_dir / rel
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(data)
                files.append({"path": rel.as_posix(),
                              "sha256": _h.sha256(data).hexdigest(),
                              "size_bytes": len(data)})
                if path.name == "events.jsonl":
                    view = parse_log_bytes(data)
                    max_seq = max(max_seq, view.last_sequence)
                    chain = view.last_event_sha256
        manifest = {"manifest_version": 1, "exported_at": stamp,
                    "files": files, "max_sequence": max_seq,
                    "chain_sha256": chain,
                    "export_dir": export_dir.name}
        (export_dir / "export-manifest.json").write_text(
            json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
        return {"kind": "export", "entries": len(files),
                "max_sequence": max_seq, "chain_sha256": chain,
                "export_dir": str(export_dir), "file_count": len(files)}


def parse_log_bytes(data: bytes):
    from storage.filesystem.neral_vault.events import parse_log

    return parse_log(data)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="neral-core")
    parser.add_argument("--vault", required=True)
    parser.add_argument("--runtime-root", required=True)
    parser.add_argument("--test-port", type=int, default=0)
    parser.add_argument("--ready-file", default=None)
    parser.add_argument("--background-task-s", type=float, default=0.0)
    parser.add_argument("--no-open", action="store_true")
    args = parser.parse_args(argv)
    core = Core(
        vault_root=Path(args.vault), runtime_root=Path(args.runtime_root),
        test_port=args.test_port,
        opener=None if args.no_open else browser_mod.make_opener(),
        ready_file=Path(args.ready_file) if args.ready_file else None,
        background_task_s=args.background_task_s,
    )
    return core.run()


if __name__ == "__main__":
    sys.exit(main())
