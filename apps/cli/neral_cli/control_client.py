"""Bounded JSONL AF_UNIX control client (packet §5.4)."""
from __future__ import annotations

import json
import socket
import uuid
from pathlib import Path

from packages.contracts import runtime_contracts as rc


class ControlError(RuntimeError):
    def __init__(self, code: str, detail: str = "") -> None:
        self.code = code
        super().__init__(f"{code}: {detail}")


def request(sock_path: Path, cmd: str, args: dict | None = None,
            timeout_s: float = rc.CONTROL_TIMEOUT_S) -> dict:
    payload = json.dumps({
        "cmd": cmd, "request_id": uuid.uuid4().hex, "args": args or {},
    }, ensure_ascii=False) + "\n"
    if len(payload.encode()) > rc.MAX_CONTROL_LINE_BYTES:
        raise ControlError("control.oversized")
    client = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    client.settimeout(timeout_s)
    try:
        client.connect(str(sock_path))
        client.sendall(payload.encode("utf-8"))
        buffer = b""
        while b"\n" not in buffer:
            chunk = client.recv(4096)
            if not chunk:
                raise ControlError("control.disconnected")
            buffer += chunk
            if len(buffer) > rc.MAX_CONTROL_LINE_BYTES:
                raise ControlError("control.oversized")
        response = json.loads(buffer.split(b"\n", 1)[0].decode("utf-8"))
        if not response.get("ok"):
            raise ControlError(response.get("error", "control.error"))
        return response.get("data") or {}
    except socket.timeout as exc:
        raise ControlError("control.timeout") from exc
    except ConnectionRefusedError as exc:
        raise ControlError("control.disconnected", "connection refused") from exc
    except (socket.error, ValueError) as exc:
        raise ControlError("control.malformed_json", str(exc)) from exc
    finally:
        client.close()


def handshake(sock_path: Path, timeout_s: float = rc.CONTROL_TIMEOUT_S) -> dict | None:
    """Best-effort identity probe used by start's validation path."""
    try:
        return request(sock_path, "doctor", {}, timeout_s=timeout_s)
    except ControlError:
        return None
