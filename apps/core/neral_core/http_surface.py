"""Minimal ASGI lifecycle surface served by uvicorn (§5.1, E-22).

Loopback-only 127.0.0.1, OS-selected port by default (port 0). A minimal
health/bootstrap surface — FastAPI, static assets, and product routes stay
out of scope for E.
"""
from __future__ import annotations


class AsgiLifecycleApp:
    """Minimal ASGI app: /healthz and /bootstrap only."""

    def __init__(self, core) -> None:
        self.core = core

    async def __call__(self, scope, receive, send) -> None:
        if scope["type"] != "http":
            return
        path = scope.get("path", "")
        if path == "/healthz":
            body = b'{"ok": true}'
            await send({"type": "http.response.start", "status": 200,
                        "headers": [(b"content-type", b"application/json")]})
            await send({"type": "http.response.body", "body": body})
            return
        if path == "/bootstrap":
            # E proves lifecycle only; C owns hostile-request hardening.
            await send({"type": "http.response.start", "status": 200,
                        "headers": [(b"content-type", b"application/json")]})
            await send({"type": "http.response.body",
                        "body": b'{"ok": true, "surface": "lifecycle-only"}'})
            return
        await send({"type": "http.response.start", "status": 404, "headers": []})
        await send({"type": "http.response.body", "body": b""})
