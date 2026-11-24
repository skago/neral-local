"""LOCAL-P1-MVP S6: loopback visual onboarding (OD-P1-LOCAL-02).

One entry point (`neral` with no subcommand, or `neral setup`) opens the
browser to this page when the Vault is uninitialized or the provider is
unconfigured. Three steps on one loopback page:

  1. init   — choose the Vault parent directory (default ~/Documents),
              reusing the production init logic (Keychain probe, Vault
              create, 0700/0600) via commands.init_vault_at;
  2. config — provider type / base_url / model / key. The key is POSTed
              once and stored STRAIGHT to the macOS Keychain
              (com.neral.local, account provider-<vault_id>) via
              configure_provider: never written to files, never logged,
              never echoed back, never returned in any response;
  3. start  — only when initialized + provider ready; the CLI then shuts
              this server down and execs the foreground Core (the main
              app: Home / Decision / Outcome / Settings).

Security (C defaults on this path too): binds 127.0.0.1 only and refuses
any non-loopback Host; session cookie + CSRF token issued with the page
and required on every POST; Origin must be exactly
http://127.0.0.1:<port>; Sec-Fetch-Site same-origin; JSON content-type.
No access logs (uvicorn access_log=False) and no logging anywhere in
this module — the key exists only in the request body long enough to be
handed to the Keychain.
"""
from __future__ import annotations

import json
import os
import threading
from pathlib import Path

import uvicorn
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import HTMLResponse, JSONResponse, Response
from starlette.routing import Route

from apps.cli.neral_cli.commands import init_vault_at
from apps.core.neral_core.security import (
    SessionStore, cookie_header, json_content_type, sec_fetch_ok,
)
from apps.core.neral_core.web_surface import SECURITY_HEADERS
from providers.config import configure_provider, key_account, read_provider

SESSION_COOKIE = "neral_session"
PORT_PLACEHOLDER = 0  # bound at runtime; the page is origin-relative


def _error(code: str, message: str, status_code: int = 400) -> JSONResponse:
    return _json({"ok": False,
                  "error": {"code": code, "message": message,
                            "retryable": False}}, status_code)


def _json(data: object, status_code: int = 200) -> JSONResponse:
    response = JSONResponse(data, status_code=status_code)
    for key, value in SECURITY_HEADERS.items():
        response.headers.setdefault(key, value)
    response.headers.setdefault("Cache-Control", "no-store")
    return response


def _loopback_host(host: str | None, port: int) -> bool:
    return host in (f"127.0.0.1:{port}", f"localhost:{port}")


def _loopback_origin(origin: str | None, port: int) -> bool:
    return origin in (f"http://127.0.0.1:{port}",
                      f"http://localhost:{port}")


class OnboardingState:
    """Session store + readiness + the start handoff signal."""

    def __init__(self, runtime_root: Path, vault_root: Path) -> None:
        self.runtime_root = Path(runtime_root)
        self.vault_root = Path(vault_root)
        self.sessions = SessionStore()
        self.port = 0
        self.start_requested = threading.Event()

    # -- readiness ---------------------------------------------------------

    def vault_id(self) -> str | None:
        path = self.vault_root / "vault.json"
        if not path.is_file():
            return None
        try:
            return json.loads(path.read_bytes()).get("vault_id")
        except (OSError, ValueError):
            return None

    def initialized(self) -> bool:
        return self.vault_id() is not None

    def provider_ready(self) -> bool:
        vault_id = self.vault_id()
        if vault_id is None:
            return False
        stored = read_provider(self.runtime_root, vault_id)
        return bool(stored and stored.get("ready"))

    def ready(self) -> bool:
        return self.initialized() and self.provider_ready()

    def _csrf_of(self, request: Request) -> tuple[str | None, str | None]:
        sid = request.cookies.get(SESSION_COOKIE)
        if not sid:
            return None, None
        record = self.sessions.get(sid)
        if record is None:
            return sid, None
        return sid, record["csrf"]

    def guard(self, request: Request) -> JSONResponse | None:
        """C-default guards for onboarding POSTs (loopback-only)."""
        # the bound port is authoritative once known; before that (unit
        # tests), the request's own URL port defines the loopback origin
        port = self.port or request.url.port or 0
        host = request.headers.get("host")
        if not _loopback_host(host, port):
            return _error("host.invalid",
                          "onboarding is loopback-only (127.0.0.1)", 421)
        origin = request.headers.get("origin")
        if not _loopback_origin(origin, port):
            return _error("origin.rejected", "Origin is not allowed", 403)
        if not sec_fetch_ok(request.headers.get("sec-fetch-site")):
            return _error("fetch_site.invalid",
                          "Cross-site request rejected", 403)
        if not json_content_type(request.headers.get("content-type")):
            return _error("content_type.invalid",
                          "Content-Type must be application/json", 415)
        sid, csrf = self._csrf_of(request)
        token = request.headers.get("x-neral-csrf", "")
        if not sid or not csrf or not self.sessions.validate_csrf(sid, token):
            return _error("csrf.invalid", "CSRF validation failed", 403)
        return None


PAGE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Neral Local — Setup</title>
<style>
 body{font:16px/1.5 -apple-system,sans-serif;max-width:640px;margin:2rem auto;padding:0 1rem;color:#1a1a1a}
 h1{font-size:1.4rem} fieldset{border:1px solid #ddd;border-radius:8px;margin:1rem 0;padding:1rem}
 label{display:block;margin:.6rem 0 .2rem} input{width:100%;padding:.4rem;border:1px solid #ccc;border-radius:4px}
 button{margin-top:.8rem;padding:.5rem 1rem;border:0;border-radius:6px;background:#2b6cb0;color:#fff;cursor:pointer}
 button:disabled{background:#999;cursor:default}
 .ok{color:#22543d}.err{color:#742a2a;white-space:pre-wrap}.done{color:#22543d;font-weight:600}
 .step{font-weight:600} .hidden{display:none}
</style></head>
<body data-csrf="__CSRF__">
<h1>Neral Local — Setup</h1>
<p class="muted">Local-only page (127.0.0.1). Your provider key goes
straight into the macOS Keychain and is never written to a file or
displayed again.</p>
<p id="status" class="muted">Checking…</p>

<fieldset id="step-init">
 <legend><span class="step">1 — Vault</span></legend>
 <label for="dir">Parent directory for the Vault (creates &lt;dir&gt;/Neral)</label>
 <input id="dir" value="__HOME__/Documents">
 <button id="init-btn">Create Vault</button>
 <p id="init-msg" class="muted"></p>
</fieldset>

<fieldset id="step-config">
 <legend><span class="step">2 — Provider (BYOK)</span></legend>
 <label for="base-url">Base URL</label>
 <input id="base-url" value="https://api.deepseek.com">
 <label for="model">Model</label>
 <input id="model" value="deepseek-chat">
 <label for="key">API key (hidden; stored only in the macOS Keychain)</label>
 <input id="key" type="password" autocomplete="off">
 <button id="config-btn">Save to Keychain</button>
 <p id="config-msg" class="muted"></p>
</fieldset>

<fieldset id="step-start">
 <legend><span class="step">3 — Start</span></legend>
 <p id="start-msg" class="muted">Everything is ready.</p>
 <button id="start-btn">Start Neral</button>
</fieldset>
<p id="error" class="err" role="alert"></p>
<script>
"use strict";
const csrf = document.body.dataset.csrf;
const $ = (id) => document.getElementById(id);
const showErr = (e) => { $("error").textContent = e.message || String(e); };
async function post(path, body) {
  const r = await fetch(path, {method: "POST", credentials: "same-origin",
    headers: {"content-type": "application/json", "x-neral-csrf": csrf},
    body: JSON.stringify(body || {})});
  const d = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error((d.error && d.error.message) || "request failed");
  return d;
}
function render(s) {
  $("status").textContent = s.initialized
    ? "Vault ready." : "Vault not initialized yet.";
  $("step-init").classList.toggle("hidden", s.initialized);
  $("step-config").classList.toggle("hidden", s.provider_ready);
  $("step-start").classList.toggle("hidden", !(s.initialized && s.provider_ready));
  $("start-btn").disabled = !(s.initialized && s.provider_ready);
}
async function refresh() { render(await fetch("/api/onboard/status").then(r => r.json())); }
$("init-btn").addEventListener("click", async () => {
  $("init-btn").disabled = true; $("error").textContent = "";
  try { const d = await post("/api/onboard/init", {dir: $("dir").value});
        $("init-msg").textContent = "Vault created."; await refresh(); }
  catch (e) { showErr(e); }
  $("init-btn").disabled = false;
});
$("config-btn").addEventListener("click", async () => {
  $("config-btn").disabled = true; $("error").textContent = "";
  const keyValue = $("key").value;
  $("key").value = "";
  try { await post("/api/onboard/config", {
      base_url: $("base-url").value.trim(), model: $("model").value.trim(),
      key: keyValue });
    $("config-msg").textContent = "Key stored in the macOS Keychain.";
    await refresh();
  } catch (e) { showErr(e); }
  $("config-btn").disabled = false;
});
$("start-btn").addEventListener("click", async () => {
  $("start-btn").disabled = true; $("error").textContent = "";
  try { await post("/api/onboard/start", {});
        $("start-msg").textContent = "Starting Neral… the main app opens in a new tab. You can close this page.";
        $("start-msg").className = "done";
  } catch (e) { showErr(e); $("start-btn").disabled = false; }
});
refresh();
</script></body></html>"""


def build_onboarding_app(state: OnboardingState) -> Starlette:
    """The loopback onboarding ASGI app (bind 127.0.0.1 only)."""

    async def index(request: Request) -> Response:
        sid = request.cookies.get(SESSION_COOKIE)
        record = state.sessions.get(sid) if sid else None
        if record is None:
            created = state.sessions.create()
            record = created
            sid = created["session_id"]
        page = PAGE.replace("__CSRF__", record["csrf"]).replace(
            "__HOME__", os.path.expanduser("~"))
        response = HTMLResponse(page)
        for key, value in SECURITY_HEADERS.items():
            response.headers.setdefault(key, value)
        response.headers["Cache-Control"] = "no-store"
        if request.cookies.get(SESSION_COOKIE) != sid:
            response.headers.append("set-cookie", cookie_header(sid))
        return response

    async def status(request: Request) -> JSONResponse:
        return _json({
            "initialized": state.initialized(),
            "provider_ready": state.provider_ready(),
            "vault_root": str(state.vault_root),
            "ready": state.ready(),
        })

    async def onboard_init(request: Request) -> JSONResponse:
        denied = state.guard(request)
        if denied is not None:
            return denied
        try:
            body = await request.json()
        except ValueError:
            return _error("request.invalid_json",
                          "Request body must be JSON", 400)
        raw_dir = str(body.get("dir") or "").strip()
        parent = Path(raw_dir).expanduser() if raw_dir else \
            state.vault_root.parent
        code, receipt = await __import__("asyncio").to_thread(
            init_vault_at, parent, state.runtime_root)
        if code != 0:
            return _error(receipt.get("error", "init.failed"),
                          receipt.get("detail", "vault init failed"), 400)
        state.vault_root = Path(receipt["vault_root_resolved"])
        # receipt carries no key material (init never stores credentials)
        return _json({"ok": True, "initialized": True,
                      "vault_id": receipt.get("vault_id")})

    async def onboard_config(request: Request) -> JSONResponse:
        denied = state.guard(request)
        if denied is not None:
            return denied
        if not state.initialized():
            return _error("onboard.vault_uninitialized",
                          "initialize the Vault first", 409)
        try:
            body = await request.json()
        except ValueError:
            return _error("request.invalid_json",
                          "Request body must be JSON", 400)
        provider_type = str(body.get("provider_type") or "openai-compat")
        base_url = str(body.get("base_url") or "").strip()
        model = str(body.get("model") or "").strip()
        key = str(body.get("key") or "")
        if not base_url or not model or not key:
            return _error("config.fields_required",
                          "base_url, model and key are required", 422)
        vault_id = state.vault_id()
        assert vault_id is not None
        try:
            await __import__("asyncio").to_thread(
                configure_provider, state.runtime_root, vault_id,
                provider_type=provider_type, base_url=base_url, model=model,
                api_key=key.encode())
        except OSError as exc:
            return _error("config.store_failed", str(exc), 500)
        finally:
            key = ""  # drop the only text copy; bytes live in the Keychain
        # response carries ONLY presence: never the key, never an echo
        stored = read_provider(state.runtime_root, vault_id)
        return _json({"ok": True,
                      "key_present": bool(stored and stored.get("key_present")),
                      "ready": bool(stored and stored.get("ready"))})

    async def onboard_start(request: Request) -> JSONResponse:
        denied = state.guard(request)
        if denied is not None:
            return denied
        if not state.ready():
            return _error("onboard.not_ready",
                          "initialize the Vault and configure the provider "
                          "before starting", 409)
        state.start_requested.set()
        return _json({"ok": True, "starting": True})

    app = Starlette(routes=[
        Route("/", index),
        Route("/api/onboard/status", status),
        Route("/api/onboard/init", onboard_init, methods=["POST"]),
        Route("/api/onboard/config", onboard_config, methods=["POST"]),
        Route("/api/onboard/start", onboard_start, methods=["POST"]),
    ])
    return app


def run_onboarding(runtime_root: Path, vault_root: Path,
                   open_browser: bool = True) -> int:
    """Serve the loopback onboarding page until Start (or Ctrl-C).

    Returns 0 when the handoff to `start` was requested (or everything
    was already ready), 130 on Ctrl-C. Never logs request bodies.
    """
    state = OnboardingState(runtime_root, vault_root)
    if state.ready():
        return 0  # nothing to onboard; caller goes straight to start
    app = build_onboarding_app(state)
    config = uvicorn.Config(app, host="127.0.0.1", port=0,
                            log_level="warning", access_log=False)
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    deadline = 300  # seconds to wait for the server to bind
    while not server.started and deadline > 0:
        import time

        time.sleep(0.05)
        deadline -= 0.05
    if not server.started:
        return 1
    state.port = server.servers[0].sockets[0].getsockname()[1]
    url = f"http://127.0.0.1:{state.port}/"
    print(json.dumps({"ok": True, "onboarding_url": url,
                      "note": "loopback only; press Ctrl-C to cancel"}),
          flush=True)
    if open_browser and os.environ.get("NERAL_NO_OPEN") != "1":
        import webbrowser

        webbrowser.open(url)
    try:
        while not state.start_requested.wait(timeout=0.2):
            if not thread.is_alive():
                return 1
        server.should_exit = True
        thread.join(timeout=10)
        return 0
    except KeyboardInterrupt:
        server.should_exit = True
        thread.join(timeout=10)
        return 130
