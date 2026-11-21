"""Bounded JSONL-over-AF_UNIX control server (packet §5.4).

Commands exactly: status, doctor, backup, export, reset-session,
bootstrap.create. No shutdown command. Malformed/oversized/partial/duplicate/
timeout input fails without crashing or mutating the Core.
"""
from __future__ import annotations

import json
import os
import socket
import threading
from pathlib import Path
from typing import Callable

from packages.contracts import runtime_contracts as rc


class ControlServer:
    def __init__(self, sock_path: Path, handler: Callable[[dict], dict],
                 trace: Callable[[str, dict], None]) -> None:
        self.path = Path(sock_path)
        self.handler = handler
        self.trace = trace
        self._seen_request_ids: set[str] = set()
        self._lock = threading.Lock()
        self._server: socket.socket | None = None
        self._threads: list[threading.Thread] = []

    def start(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        if self.path.exists():
            self.path.unlink()
        server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        server.bind(str(self.path))
        os.chmod(self.path, 0o600)
        server.listen(16)
        server.settimeout(0.2)
        self._server = server
        thread = threading.Thread(target=self._accept_loop, daemon=True)
        thread.start()
        self._threads.append(thread)

    def _accept_loop(self) -> None:
        while self._server is not None:
            try:
                conn, _ = self._server.accept()
            except socket.timeout:
                continue
            except OSError:
                return
            worker = threading.Thread(target=self._serve, args=(conn,), daemon=True)
            worker.start()
            self._threads.append(worker)

    def _serve(self, conn: socket.socket) -> None:
        try:
            conn.settimeout(rc.CONTROL_TIMEOUT_S)
            buffer = b""
            while True:
                chunk = conn.recv(4096)
                if not chunk:
                    return  # client disconnect: no crash, no mutation
                buffer += chunk
                if len(buffer) > rc.MAX_CONTROL_LINE_BYTES:
                    self._respond(conn, {"ok": False, "request_id": None,
                                         "error": "control.oversized"})
                    return
                if b"\n" in buffer:
                    line, buffer = buffer.split(b"\n", 1)
                    response = self._handle_line(line)
                    self._respond(conn, response)
        except (socket.timeout, OSError):
            return
        finally:
            try:
                conn.close()
            except OSError:
                pass

    def _handle_line(self, line: bytes) -> dict:
        if not line.strip():
            return {"ok": False, "request_id": None, "error": "control.partial_line"}
        try:
            request = json.loads(line.decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            return {"ok": False, "request_id": None, "error": "control.malformed_json"}
        if not isinstance(request, dict) or "cmd" not in request:
            return {"ok": False, "request_id": request.get("request_id"),
                    "error": "control.malformed_json"}
        request_id = request.get("request_id")
        with self._lock:
            if request_id is not None and request_id in self._seen_request_ids:
                return {"ok": False, "request_id": request_id,
                        "error": "control.duplicate_request_id"}
            if request_id is not None:
                self._seen_request_ids.add(str(request_id))
        cmd = request["cmd"]
        if cmd not in rc.CONTROL_COMMANDS:
            return {"ok": False, "request_id": request_id,
                    "error": "control.unknown_command"}
        try:
            data = self.handler(cmd, request.get("args") or {})
            return {"ok": True, "request_id": request_id, "data": data}
        except Exception as exc:  # noqa: BLE001 — bounded error surface
            return {"ok": False, "request_id": request_id,
                    "error": f"control.handler_error:{type(exc).__name__}"}

    @staticmethod
    def _respond(conn: socket.socket, response: dict) -> None:
        try:
            payload = json.dumps(response, ensure_ascii=False) + "\n"
            conn.sendall(payload.encode("utf-8")[: rc.MAX_CONTROL_LINE_BYTES])
        except OSError:
            pass

    def stop(self) -> None:
        server = self._server
        self._server = None
        if server is not None:
            try:
                server.close()
            finally:
                if self.path.exists():
                    self.path.unlink()
