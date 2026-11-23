"""LOCAL-P0-B fault endpoint (POC-only, plan §8.6.1 item 7).

A controlled OpenAI-compatible endpoint on 127.0.0.1 that injects:
  429 rate limit / timeout / connection reset / partial stream /
  malformed JSON / normal streaming / normal JSON.

The production adapter (providers/openai_compat) drives it; nothing here
is imported by production code. Selection via the `X-Neral-Fault` header
so real adapter requests need no schema changes.
"""
from __future__ import annotations

import json
import socket
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

FAULTS = ("rate_limit", "timeout", "reset", "partial_stream",
          "malformed_json", "ok_stream", "ok", "slow_ok")

SSE_FRAME = ('data: {"choices":[{"delta":{"content":"%s"}}]}\n\n')


class FaultState:
    def __init__(self) -> None:
        self.counts: dict[str, int] = {}
        self.lock = threading.Lock()
        self.active_requests = 0

    def bump(self, fault: str) -> None:
        with self.lock:
            self.counts[fault] = self.counts.get(fault, 0) + 1


def make_handler(state: FaultState, timeout_sleep_s: float = 3.0):
    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, fmt, *args):  # silence
            pass

        def _sse(self, chunks: list[str], finish: bool = True) -> None:
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.end_headers()
            for chunk in chunks:
                self.wfile.write((SSE_FRAME % chunk).encode())
                self.wfile.flush()
                time.sleep(0.05)
            if finish:
                self.wfile.write(b"data: [DONE]\n\n")
                self.wfile.flush()

        def do_POST(self):  # noqa: N802
            length = int(self.headers.get("Content-Length", 0))
            self.rfile.read(length)
            fault = self.headers.get("X-Neral-Fault", "ok")
            state.bump(fault)
            try:
                if fault == "rate_limit":
                    body = json.dumps({
                        "error": {"message": "rate limit exceeded",
                                  "type": "requests"}}).encode()
                    self.send_response(429)
                    self.send_header("Content-Type", "application/json")
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)
                elif fault == "timeout":
                    # stall past any sane client timeout, then respond
                    time.sleep(timeout_sleep_s)
                    body = b'{"choices":[{"message":{"content":"late"}}]}'
                    self.send_response(200)
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)
                elif fault == "reset":
                    # slam the connection mid-exchange (connection_error)
                    self.connection.setsockopt(
                        socket.SOL_SOCKET, socket.SO_LINGER,
                        __import__("struct").pack("ii", 1, 0))
                    self.connection.close()
                elif fault == "partial_stream":
                    # stream two frames then die: adapter must reject, not
                    # silently complete (B-37a)
                    self.send_response(200)
                    self.send_header("Content-Type", "text/event-stream")
                    self.end_headers()
                    self.wfile.write((SSE_FRAME % "partial-1").encode())
                    self.wfile.flush()
                    time.sleep(0.05)
                    self.wfile.write((SSE_FRAME % "partial-2").encode())
                    self.wfile.flush()
                    self.connection.setsockopt(
                        socket.SOL_SOCKET, socket.SO_LINGER,
                        __import__("struct").pack("ii", 1, 0))
                    self.connection.close()
                elif fault == "malformed_json":
                    body = b"{not json at all"
                    self.send_response(200)
                    self.send_header("Content-Type", "application/json")
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)
                elif fault == "ok_stream":
                    self._sse(["hello ", "streamed ", "world"])
                elif fault == "ok":
                    body = json.dumps({
                        "id": "cmpl-fault-ok",
                        "choices": [{"message": {"content": "ok reply"}}],
                        "usage": {"prompt_tokens": 3, "completion_tokens": 2},
                    }).encode()
                    self.send_response(200)
                    self.send_header("Content-Type", "application/json")
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)
                else:
                    self.send_error(400, "unknown fault")
            except (BrokenPipeError, ConnectionResetError):
                pass  # client cancelled / test closed early: expected

    return Handler


class FaultEndpoint:
    def __init__(self, timeout_sleep_s: float = 3.0) -> None:
        self.state = FaultState()
        self.server = ThreadingHTTPServer(
            ("127.0.0.1", 0),
            make_handler(self.state, timeout_sleep_s))
        self.server.daemon_threads = True
        self.port = self.server.server_address[1]
        self.base_url = f"http://127.0.0.1:{self.port}"

    def counts(self) -> dict[str, int]:
        return dict(self.state.counts)

    def start(self) -> None:
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def stop(self) -> None:
        self.server.shutdown()
        self.server.server_close()
