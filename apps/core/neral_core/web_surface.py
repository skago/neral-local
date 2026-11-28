"""A production-shaped same-origin web surface.

The static bundle and API routes are served by the one E Core uvicorn process.
The scripted data behind the API is POC-only; the transport/route/static
surface is the production-shaped seam exercised by A.
"""
from __future__ import annotations

import asyncio
import importlib.util
import json
import mimetypes
import os
import sys
from pathlib import Path
from urllib.parse import unquote

from apps.core.neral_core.decision_pipeline import DecisionPipeline, PipelineError
from apps.core.neral_core.keychain import KeychainError
from providers.config import configure_provider, read_provider
from providers.openai_compat import PROVIDER_TYPES

from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import FileResponse, HTMLResponse, JSONResponse, Response, StreamingResponse

from apps.core.neral_core.security import (
    BootstrapNonceStore, SessionStore, cookie_header, json_content_type,
    sec_fetch_ok, valid_host, valid_host_any, valid_origin, valid_origin_any,
)
from starlette.routing import Route


REPO_ROOT = Path(__file__).resolve().parents[3]
# Frozen (B packaging): static assets are bundled by PyInstaller into
# _MEIPASS/web; source runs resolve the repo path as before.
if getattr(sys, "frozen", False):
    WEB_DIST = Path(getattr(sys, "_MEIPASS", "")) / "web"
else:
    WEB_DIST = REPO_ROOT / "apps" / "web" / "dist"

SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "Content-Security-Policy": (
        "default-src 'self'; script-src 'self'; style-src 'self'; "
        "img-src 'self' data:; connect-src 'self'; base-uri 'none'; "
        "frame-ancestors 'none'; object-src 'none'"
    ),
    "X-Frame-Options": "DENY",
    "Cross-Origin-Opener-Policy": "same-origin",
    "Cross-Origin-Resource-Policy": "same-origin",
}


def _with_headers(response: Response, cache: str = "no-store") -> Response:
    for key, value in SECURITY_HEADERS.items():
        response.headers.setdefault(key, value)
    response.headers["Cache-Control"] = cache
    return response


def _json(data: object, status_code: int = 200) -> JSONResponse:
    return _with_headers(JSONResponse(data, status_code=status_code))


def _error(code: str, message: str, status_code: int = 400) -> JSONResponse:
    return _json({"ok": False, "error": {"code": code, "message": message, "retryable": False}}, status_code)


def _thread_response(thread: dict | None, status_code: int = 200) -> JSONResponse:
    if thread is None:
        return _error("thread.not_found", "Decision not found", 404)
    return _json({"ok": True, "thread": thread}, status_code)


async def health(_: Request) -> JSONResponse:
    return _json({"ok": True, "runtime": "local", "surface": "a-static"})


async def settings(request: Request) -> JSONResponse:
    pipeline = getattr(request.app.state, "pipeline", None)
    if pipeline is None:
        # POC/fixture path: static synthetic payload (never production)
        return _json({
            "vault": "local",
            "provider": "not-configured",
            "status": "local-synthetic",
        })
    # S4 production path: real doctor health. Zero-leak: the provider key
    # never leaves the Keychain (only key_present crosses), and no prompt
    # or nonce appears in the payload.
    doctor = await asyncio.to_thread(pipeline.doctor)
    provider = doctor["provider"]
    provider_label = "not configured"
    if provider["configured"]:
        provider_label = (f"{provider['model'] or 'unknown model'} via "
                          f"{provider['base_url'] or 'unknown endpoint'}"
                          + (" (key present)" if provider["key_present"]
                             else " (key missing)"))
    status = "ready" if (doctor["healthy"] and provider["ready"]) else (
        "vault unhealthy" if not doctor["healthy"] else "action needed")
    return _json({
        "vault": f"{doctor['vault']['root']} ({'healthy' if doctor['healthy'] else 'unhealthy'})",
        "provider": provider_label,
        "status": status,
        "doctor": doctor,
        "hint": doctor["hint"],
    })


async def provider_config(request: Request) -> JSONResponse:
    """In-product provider (BYOK) configuration — LOCAL-P1-KEYSET-01.

    The API key crosses this boundary ONCE and is stored straight to
    the macOS Keychain via configure_provider (service com.neral.local,
    account provider-<vault_id>): never written to files, never logged,
    never echoed back, never returned in any response. Saving the key
    again from the product re-creates the item under the current
    binary's access identity (set_key recovery), which is what stops
    the recurring macOS authorization prompt after rebuilds.
    """
    pipeline = getattr(request.app.state, "pipeline", None)
    if pipeline is None:
        # POC/fixture path: never touches the real Keychain
        return _error("provider.surface_unavailable",
                      "provider configuration requires the production "
                      "Core", 503)
    try:
        body = await request.json()
    except ValueError:
        return _error("request.invalid_json",
                      "Request body must be JSON", 400)
    provider_type = str(body.get("provider_type") or "openai-compat")
    if provider_type not in PROVIDER_TYPES:
        return _error("config.provider_type_unsupported",
                      f"unsupported provider type: {provider_type}", 422)
    base_url = str(body.get("base_url") or "").strip()
    model = str(body.get("model") or "").strip()
    key = str(body.get("key") or "")
    if not base_url or not model:
        return _error("config.fields_required",
                      "base_url and model are required", 422)
    api_key: bytes | None = key.encode() if key else None
    key = ""  # drop the only text copy; bytes go to the Keychain
    stored = await asyncio.to_thread(
        read_provider, pipeline.runtime_root, pipeline.vault_id)
    if api_key is None and not (stored and stored.get("key_present")):
        return _error("config.key_required",
                      "an API key is required until one is stored", 422)
    try:
        await asyncio.to_thread(
            configure_provider, pipeline.runtime_root, pipeline.vault_id,
            provider_type=provider_type, base_url=base_url, model=model,
            api_key=api_key)
    except KeychainError as exc:
        return _error(exc.code, str(exc), 503)
    except OSError as exc:
        return _error("config.store_failed", str(exc), 500)
    finally:
        api_key = None
    # response carries ONLY presence metadata: never the key, no echo
    stored = await asyncio.to_thread(
        read_provider, pipeline.runtime_root, pipeline.vault_id)
    return _json({"ok": True, "provider": {
        "provider_type": (stored or {}).get("provider_type"),
        "base_url": (stored or {}).get("base_url"),
        "model": (stored or {}).get("model"),
        "key_present": bool((stored or {}).get("key_present")),
        "ready": bool((stored or {}).get("ready")),
    }})


async def session(request: Request) -> JSONResponse:
    sid = request.cookies.get("neral_session")
    sessions = request.app.state.sessions
    if not sid:
        return _error("session.required", "Session required", 401)
    rec = sessions.get(sid)
    if rec is None:
        return _error("session.invalid", "Session invalid", 401)
    return _json({"ok": True, "csrf": rec["csrf"]})


async def bootstrap_exchange(request: Request) -> JSONResponse:
    core = request.app.state.core
    if core is None or getattr(core, "descriptor", None) is None:
        return _error("bootstrap.unavailable", "Bootstrap unavailable", 503)
    instance_id = core.descriptor.instance_id
    port = core.port
    if not json_content_type(request.headers.get("content-type")):
        return _error("content_type.invalid", "Content-Type must be application/json", 415)
    if not valid_host(request.headers.get("host"), instance_id, port):
        return _error("host.invalid", "Host is not allowed", 421)
    origin = request.headers.get("origin")
    if origin is not None and not valid_origin(origin, instance_id, port):
        return _error("origin.invalid", "Origin is not allowed", 403)
    if not sec_fetch_ok(request.headers.get("sec-fetch-site")):
        return _error("fetch_site.invalid", "Cross-site request rejected", 403)
    nonces = request.app.state.nonces
    if nonces.rate_limited(instance_id):
        return _error("bootstrap.rate_limited", "Too many attempts", 429)
    try:
        body = await request.json()
    except ValueError:
        return _error("bootstrap.invalid", "Bootstrap request invalid", 401)
    nonce = body.get("nonce") if isinstance(body, dict) else None
    if not isinstance(nonce, str) or not nonces.consume(nonce, instance_id, port):
        return _error("bootstrap.invalid", "Bootstrap request invalid", 401)
    created = request.app.state.sessions.create()
    response = _json({"ok": True, "csrf": created["csrf"]})
    response.headers.append("set-cookie", cookie_header(created["session_id"]))
    return response


class NullFixture:
    """Production default: no POC data surface is loaded."""

    def list_threads(self):
        return []

    def create(self, title, problem):
        return None

    def get(self, thread_id):
        return None

    def transition(self, thread_id, action, payload=None):
        return None

    def resume(self, thread_id):
        return None


def _load_fixture():
    path = os.environ.get("NERAL_A_FIXTURE_PATH")
    if not path:
        return NullFixture()
    spec = importlib.util.spec_from_file_location("neral_a_fixture", path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot load A fixture: {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


async def list_threads(request: Request) -> JSONResponse:
    pipeline = getattr(request.app.state, "pipeline", None)
    if pipeline is not None:
        return _json({"threads": pipeline.list_threads()})
    return _json({"threads": request.app.state.fixture.list_threads()})


async def create_thread(request: Request) -> JSONResponse:
    try:
        body = await request.json()
    except ValueError:
        return _error("request.invalid_json", "Request body must be JSON", 400)
    title = str(body.get("title") or "").strip()
    problem = str(body.get("problem") or body.get("current_problem") or "").strip()
    if not title:
        title = problem[:80] if problem else "Untitled Decision"
    if not problem and not title:
        return _error("request.invalid", "current_problem is required", 422)
    pipeline = getattr(request.app.state, "pipeline", None)
    if pipeline is not None:
        # S2 production path: a real Decision persisted through the D
        # vault mutation coordinator (problem.recorded event)
        thread_id = await asyncio.to_thread(pipeline.create_problem,
                                            title, problem)
        return _json({"thread_id": thread_id, "lifecycle_stage": "draft"}, 201)
    thread = request.app.state.fixture.create(title, problem)
    if thread is None:
        return _error("fixture.unavailable", "Local fixture is not configured", 503)
    if request.url.path.startswith("/api/v1/decision-threads"):
        return _json({"thread_id": thread["thread_id"], "lifecycle_stage": "draft"}, 201)
    return _json({"ok": True, "thread": thread}, 201)


async def get_thread(request: Request) -> JSONResponse:
    pipeline = getattr(request.app.state, "pipeline", None)
    if pipeline is not None:
        try:
            return _json(await asyncio.to_thread(
                pipeline.thread_state, request.path_params["thread_id"]))
        except PipelineError as exc:
            return _typed_error(exc)
    thread = request.app.state.fixture.get(request.path_params["thread_id"])
    if request.url.path.startswith("/api/v1/decision-threads"):
        return _json(thread) if thread else _error("thread.not_found", "Decision not found", 404)
    return _thread_response(thread)


async def resume_thread(request: Request) -> JSONResponse:
    pipeline = getattr(request.app.state, "pipeline", None)
    if pipeline is not None:
        try:
            return _json(await asyncio.to_thread(
                pipeline.thread_state, request.path_params["thread_id"]))
        except PipelineError as exc:
            return _typed_error(exc)
    state = request.app.state.fixture.resume(request.path_params["thread_id"])
    return _json(state) if state else _error("thread.not_found", "Decision not found", 404)


async def review_thread(request: Request) -> JSONResponse:
    pipeline = getattr(request.app.state, "pipeline", None)
    if pipeline is not None:
        return await _run_pipeline_action(request, "review", {})
    thread = request.app.state.fixture.transition(request.path_params["thread_id"], "review", {})
    return _json(thread) if thread else _error("thread.not_found", "Decision not found", 404)


async def transition(request: Request) -> JSONResponse:
    try:
        body = await request.json() if await request.body() else {}
    except ValueError:
        body = {}
    pipeline = getattr(request.app.state, "pipeline", None)
    if pipeline is not None:
        return await _run_pipeline_action(
            request, request.path_params["action"], body)
    thread = request.app.state.fixture.transition(request.path_params["thread_id"], request.path_params["action"], body)
    if request.url.path.startswith("/api/v1/decision-threads"):
        return _json(thread) if thread else _error("thread.not_found", "Decision not found", 404)
    return _thread_response(thread, 200 if thread else 404)


async def _run_pipeline_action(request: Request, action: str,
                               body: dict) -> JSONResponse:
    """S2 production path: provider-backed workflow through the pipeline.

    The provider call is blocking, so it runs in a worker thread; the
    BudgetLedger (cap=1) inside the pipeline bounds it to exactly one
    billed call per action. Provider failures surface as typed operable
    errors — the Decision is never silently fabricated or half-committed.
    """
    pipeline = request.app.state.pipeline
    thread_id = request.path_params["thread_id"]
    try:
        if action == "analyze":
            # LOCAL-P1-UX-PARITY-01: the body selects the contract. Default
            # (no structured flag) keeps the legacy free-text behavior;
            # structured=true runs the local.read.v1 path (strict JSON,
            # typed schema errors, zero partial persistence). Re-analysis
            # requires the angle/supplement the user explicitly supplied.
            # R3/R4: confirm_possibly_charged is the user's explicit
            # second consent after a possibly-charged-but-unsaved call.
            # R4: ONLY a strict JSON boolean is accepted — "true", "false",
            # 1, 0, {}, [], and null are typed 422s, never coerced.
            raw_confirm = body.get("confirm_possibly_charged", False)
            if not isinstance(raw_confirm, bool):
                return _error(
                    "request.invalid",
                    "confirm_possibly_charged must be a JSON boolean",
                    422)
            state = await asyncio.to_thread(
                pipeline.analyze, thread_id,
                structured=bool(body.get("structured") or False),
                angle=str(body.get("angle") or ""),
                supplement_sequence=body.get("supplement_sequence"),
                confirm_possibly_charged=raw_confirm,
                # R6: the marker identity returned by the server; the
                # pipeline binds the confirmation to that ONE live
                # marker (never a client-constructed filesystem path).
                confirmation_marker=body.get("confirmation_marker"),
            )
        elif action == "supplement":
            # Something new came up: explicit user submission; stored
            # provider-free. A later analysis needs re-confirmation.
            text = str(body.get("text") or body.get("supplement") or "").strip()
            if not text:
                return _error("request.invalid",
                              "text is required for the supplement step", 422)
            state = await asyncio.to_thread(pipeline.supplement, thread_id, text)
        elif action == "pause":
            # Set aside: append-only pause event; provider is never called.
            state = await asyncio.to_thread(pipeline.pause, thread_id)
        elif action == "decide":
            decision = str(body.get("decision") or body.get("choice") or "").strip()
            if not decision:
                return _error("request.invalid",
                              "decision is required for the decide step", 422)
            state = await asyncio.to_thread(pipeline.decide, thread_id,
                                            decision,
                                            str(body.get("rationale") or ""))
        elif action in ("review", "outcome/review"):
            state = await asyncio.to_thread(pipeline.review, thread_id)
        elif action == "outcome":
            # the recorded outcome (what happened after the decision)
            summary = str(body.get("summary") or body.get("outcome") or "").strip()
            if not summary:
                return _error("request.invalid",
                              "summary is required for the outcome step", 422)
            state = await asyncio.to_thread(pipeline.outcome, thread_id,
                                            summary)
        else:
            return _error("action.unsupported",
                          f"action {action!r} is not part of the local "
                          f"workflow", 404)
    except PipelineError as exc:
        return _typed_error(exc)
    return _json(state)


def _typed_error(exc: PipelineError) -> JSONResponse:
    return _error(exc.code, exc.message, exc.status)


async def api_not_found(_: Request) -> JSONResponse:
    return _error("api.not_found", "Local API route not found", 404)


async def stream(request: Request) -> Response:
    origin = request.headers.get("origin")
    if origin:
        # Exact loopback origins only. A is not the C Gate, but hostile origins
        # must not receive Local stream data.
        allowed = {
            f"http://127.0.0.1:{request.url.port}",
            f"http://localhost:{request.url.port}",
        }
        if origin not in allowed:
            return _error("origin.rejected", "Origin is not allowed", 403)
    pipeline = getattr(request.app.state, "pipeline", None)
    thread_id = request.query_params.get("thread_id", "")
    if pipeline is not None and thread_id:
        # S2 production path: SSE reflects persisted vault state for the
        # requested Decision — events are never fabricated. The prompt is
        # never part of any event (B-27/B-33 zero-leak).
        try:
            events = await asyncio.to_thread(pipeline.stream_events, thread_id)
        except PipelineError as exc:
            return _typed_error(exc)
        if not events:
            return _error("thread.not_found", "Decision not found", 404)
    else:
        # POC/demo path (fixture runs only): the scripted shape below is
        # demo data and never enters the production pipeline.
        events = [
            {"event": "analysis_started", "sequence": 1},
            {"event": "analysis_delta", "sequence": 2},
            {"event": "analysis_ready", "sequence": 3},
        ]

    async def generate():
        for event in events:
            yield f"data: {json.dumps(event, separators=(',', ':'))}\n\n"

    response = StreamingResponse(generate(), media_type="text/event-stream")
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Accel-Buffering"] = "no"
    for key, value in SECURITY_HEADERS.items():
        response.headers.setdefault(key, value)
    return response


def _asset_response(path: str) -> Response:
    # Reject traversal before resolving; encoded slash/backslash is unsafe.
    lowered = path.lower()
    if not path or ".." in path or "\\" in path or "%2f" in lowered or "%5c" in lowered:
        return _error("asset.not_found", "Asset not found", 404)
    decoded = unquote(path)
    if decoded.startswith("/") or ".." in decoded.split("/") or "\\" in decoded:
        return _error("asset.not_found", "Asset not found", 404)
    root = (WEB_DIST / "assets").resolve()
    candidate = (root / decoded).resolve()
    if root != candidate and root not in candidate.parents:
        return _error("asset.not_found", "Asset not found", 404)
    if candidate.is_symlink() or not candidate.is_file():
        return _error("asset.not_found", "Asset not found", 404)
    media_type = mimetypes.guess_type(str(candidate))[0] or "application/octet-stream"
    return _with_headers(FileResponse(candidate, media_type=media_type), "public, max-age=31536000, immutable")


async def asset(request: Request) -> Response:
    return _asset_response(request.path_params["path"])


def _file_or_404(path: Path, media_type: str = "text/html") -> Response:
    if not path.is_file():
        return HTMLResponse("<h1>Not built</h1>", status_code=500)
    return _with_headers(FileResponse(path, media_type=media_type))


async def spa_index(_: Request) -> Response:
    return _file_or_404(WEB_DIST / "index.html")


async def bootstrap_page(_: Request) -> Response:
    return _file_or_404(WEB_DIST / "bootstrap.html")


async def page_404(_: Request) -> Response:
    return _with_headers(HTMLResponse(
        "<!doctype html><title>404</title><h1>Page not found</h1>",
        status_code=404,
    ))


def create_app(core=None) -> Starlette:
    routes = [
        Route("/healthz", health),
        Route("/api/local/health", health),
        Route("/api/local/stream", stream),
        Route("/api/local/settings", settings),
        Route("/api/local/provider", provider_config, methods=["POST"]),
        Route("/api/local/session", session),
        Route("/api/local/bootstrap", bootstrap_exchange, methods=["POST"]),
        Route("/api/v1/threads", list_threads, methods=["GET"]),
        Route("/api/v1/threads", create_thread, methods=["POST"]),
        Route("/api/v1/threads/{thread_id}", get_thread),
        Route("/api/v1/threads/{thread_id}/{action}", transition, methods=["POST"]),
        Route("/api/v1/decision-threads", list_threads, methods=["GET"]),
        Route("/api/v1/decision-threads", create_thread, methods=["POST"]),
        Route("/api/v1/decision-threads/{thread_id}", get_thread),
        Route("/api/v1/decision-threads/{thread_id}/resume", resume_thread),
        Route("/api/v1/decision-threads/{thread_id}/analysis/revisions", lambda _: _json({"revisions": []})),
        Route("/api/v1/decision-threads/{thread_id}/relevant-past", lambda _: _json({"items": []})),
        Route("/api/v1/decision-threads/{thread_id}/outcome/review", review_thread, methods=["POST"]),
        Route("/api/v1/decision-threads/{thread_id}/{action:path}", transition, methods=["POST"]),
        Route("/api/v1/about-me", lambda _: _json({"understandings": [], "inactive": [], "tentative": [], "excluded": []})),
        Route("/api/v1/patterns/about-me/list", lambda _: _json({"understandings": [], "inactive": [], "tentative": [], "excluded": []})),
        Route("/api/{path:path}", api_not_found),
        Route("/assets/{path:path}", asset),
        Route("/bootstrap", bootstrap_page),
        Route("/", spa_index),
        Route("/pcos", spa_index),
        Route("/workspace/{thread_id}", spa_index),
        Route("/settings", spa_index),
        Route("/{path:path}", page_404),
    ]

    class HeaderMiddleware:
        def __init__(self, app):
            self.app = app

        async def __call__(self, scope, receive, send):
            if scope["type"] != "http":
                await self.app(scope, receive, send)
                return
            async def send_with_headers(message):
                if message["type"] == "http.response.start":
                    headers = message.setdefault("headers", [])
                    existing = {k.lower() for k, _ in headers}
                    for key, value in SECURITY_HEADERS.items():
                        if key.lower().encode() not in existing:
                            headers.append((key.lower().encode(), value.encode()))
                await send(message)
            await self.app(scope, receive, send_with_headers)

    app = Starlette(routes=routes)
    app.state.fixture = _load_fixture()
    app.state.core = core
    app.state.nonces = BootstrapNonceStore()
    app.state.sessions = SessionStore()
    # S2 production pipeline: active only in the real Core run (no POC
    # A-fixture env). When the scripted fixture is loaded (POC/test
    # harnesses), the fixture path stays authoritative and the pipeline
    # stays off — demo-mode never enters the production path (P1 §4/S3).
    app.state.pipeline = None
    if (core is not None and isinstance(app.state.fixture, NullFixture)
            and getattr(core, "vault_root", None) is not None
            and getattr(core, "runtime_root", None) is not None
            and (Path(core.vault_root) / "vault.json").is_file()):
        app.state.pipeline = DecisionPipeline(
            Path(core.vault_root), Path(core.runtime_root),
            vault=getattr(core, "_vault", None))
    if core is not None:
        core._c_nonces = app.state.nonces
        core._c_sessions = app.state.sessions

    class RequestGuardMiddleware:
        """Mutation CSRF/content-type/Origin guard (C2/C3)."""

        MUTATIONS = {"POST", "PUT", "PATCH", "DELETE"}

        def __init__(self, inner, state):
            self.inner = inner
            self.state = state

        async def __call__(self, scope, receive, send):
            if scope["type"] != "http":
                await self.inner(scope, receive, send)
                return
            state = self.state
            headers = {k.decode().lower(): v.decode() for k, v in scope.get("headers", [])}
            core = state.core
            instance_id = core.descriptor.instance_id if core is not None and core.descriptor else ""
            port = core.port if core is not None else 0
            if instance_id and not valid_host_any(headers.get("host"), instance_id, port):
                from starlette.responses import JSONResponse
                await JSONResponse({"ok": False, "error": {"code": "host.invalid", "message": "Host is not allowed", "retryable": False}}, status_code=421)(scope, receive, send)
                return
            if "websocket" in (headers.get("upgrade", "").lower()):
                from starlette.responses import JSONResponse
                await JSONResponse({"ok": False, "error": {"code": "websocket.unsupported", "message": "WebSocket is not supported", "retryable": False}}, status_code=426)(scope, receive, send)
                return
            if scope.get("method") not in self.MUTATIONS:
                await self.inner(scope, receive, send)
                return
            path = scope.get("path", "")
            if path == "/api/local/bootstrap":
                await self.inner(scope, receive, send)
                return
            origin = headers.get("origin")
            if not origin or not valid_origin_any(origin, instance_id, port):
                from starlette.responses import JSONResponse
                await JSONResponse({"ok": False, "error": {"code": "origin.invalid", "message": "Origin is not allowed", "retryable": False}}, status_code=403)(scope, receive, send)
                return
            if not sec_fetch_ok(headers.get("sec-fetch-site")):
                from starlette.responses import JSONResponse
                await JSONResponse({"ok": False, "error": {"code": "fetch_site.invalid", "message": "Cross-site request rejected", "retryable": False}}, status_code=403)(scope, receive, send)
                return
            if not json_content_type(headers.get("content-type")):
                from starlette.responses import JSONResponse
                await JSONResponse({"ok": False, "error": {"code": "content_type.invalid", "message": "Content-Type must be application/json", "retryable": False}}, status_code=415)(scope, receive, send)
                return
            cookie_header = headers.get("cookie", "")
            sid = ""
            for part in cookie_header.split(";"):
                name, _, value = part.strip().partition("=")
                if name == "neral_session":
                    sid = value
                    break
            csrf = headers.get("x-neral-csrf", "")
            if not sid or not state.sessions.validate_csrf(sid, csrf):
                from starlette.responses import JSONResponse
                await JSONResponse({"ok": False, "error": {"code": "csrf.invalid", "message": "CSRF validation failed", "retryable": False}}, status_code=403)(scope, receive, send)
                return
            await self.inner(scope, receive, send)

    return HeaderMiddleware(RequestGuardMiddleware(app, app.state))
