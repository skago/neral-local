"""Provider adapters (LOCAL-P0-B §4/§5.6, production-shaped).

One production adapter type per BYOK provider class; all provider calls —
including fault-injection calls — go through these adapters (B-38b parity).
The API key is fetched at call time through an injected secret provider
(Keychain) and exists only in request memory: never in argv, env, files,
logs, error messages, or return values.

Error mapping is explicit and total; no silent fallback, no silent retry.
`instrument` receives the observation trail used by B-38b evidence.
"""
from __future__ import annotations

import http.client
import json
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from typing import Callable

AGENT = "neral-local/0.1"
DEFAULT_TIMEOUT_S = 30.0

SECRET_SOURCE = Callable[[], bytes]
CANCEL_CHECK = Callable[[], bool]
INSTRUMENT = Callable[[dict], None]

PROVIDER_TYPES = ("ollama", "openai-compat")


class ProviderError(RuntimeError):
    """Typed provider failure; safe to surface (never contains the key)."""

    def __init__(self, code: str, detail: str = "", status: int | None = None,
                 retryable: bool = False) -> None:
        self.code = code
        self.detail = detail
        self.status = status
        self.retryable = retryable
        super().__init__(f"{code}: {detail}" if detail else code)


@dataclass
class ProviderConfig:
    provider_type: str
    base_url: str
    model: str
    secret: SECRET_SOURCE | None = None  # None for ollama (keyless)
    timeout_s: float = DEFAULT_TIMEOUT_S
    instrument: INSTRUMENT | None = None
    extra_headers: dict = field(default_factory=dict)
    _trace: list[dict] = field(default_factory=list, repr=False)

    def _note(self, stage: str, **fields) -> None:
        entry = {"stage": stage, "at_s": round(time.monotonic(), 3), **fields}
        self._trace.append(entry)
        if self.instrument is not None:
            self.instrument(entry)


def _require_config(config: ProviderConfig, needs_secret: bool) -> None:
    if config.provider_type not in PROVIDER_TYPES:
        raise ProviderError("provider.config_invalid",
                            f"unknown provider type {config.provider_type!r}")
    if not config.base_url or not config.model:
        raise ProviderError("provider.config_missing",
                            "base_url and model are required")
    if needs_secret and config.secret is None:
        raise ProviderError("provider.config_missing",
                            "no key source configured")


def _send(config: ProviderConfig, path: str, body: bytes,
          timeout_s: float) -> tuple[int, bytes, str]:
    request = urllib.request.Request(
        f"{config.base_url.rstrip('/')}{path}",
        data=body,
        headers={
            "Content-Type": "application/json",
            "User-Agent": AGENT,
            **config.extra_headers,
            **({"Authorization": f"Bearer {config.secret().decode()}"}
               if config.provider_type == "openai-compat" and config.secret else {}),
        },
        method="POST")
    try:
        with urllib.request.urlopen(request, timeout=timeout_s) as response:
            return response.status, response.read(), ""
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read(), ""
    except urllib.error.URLError as exc:
        reason = str(exc.reason)
        if "timed out" in reason or "timeout" in reason.lower():
            raise ProviderError("provider.timeout", reason,
                                retryable=True) from exc
        raise ProviderError("provider.connection_error", reason,
                            retryable=False) from exc
    except TimeoutError as exc:
        # read-side timeout raises socket.timeout directly (B-36a)
        raise ProviderError("provider.timeout", str(exc),
                            retryable=True) from exc
    except OSError as exc:
        # mid-response socket loss surfaces here
        raise ProviderError("provider.connection_error", str(exc),
                            retryable=False) from exc


def _error_for_status(status: int, body: bytes) -> ProviderError:
    detail = body.decode(errors="replace")[:300]
    if status == 401:
        return ProviderError("provider.auth_failed",
                             "authentication failed; check the stored key",
                             status=status, retryable=False)
    if status == 404:
        return ProviderError("provider.model_not_found",
                             "model or endpoint not found", status=status)
    if status == 429:
        return ProviderError("provider.rate_limited",
                             "rate limited; back off and retry later",
                             status=status, retryable=True)
    return ProviderError("provider.http_error", detail, status=status)


def _validate_completion(payload: bytes) -> dict:
    try:
        data = json.loads(payload)
    except ValueError as exc:
        raise ProviderError("provider.schema_error",
                            "response is not valid JSON") from exc
    if not isinstance(data, dict):
        raise ProviderError("provider.schema_error", "response is not an object")
    choices = data.get("choices")
    content = None
    if isinstance(choices, list) and choices:
        message = choices[0].get("message") if isinstance(choices[0], dict) else None
        content = message.get("content") if isinstance(message, dict) else None
    if not isinstance(content, str):
        raise ProviderError("provider.schema_error",
                            "response missing choices[0].message.content")
    usage = data.get("usage") if isinstance(data.get("usage"), dict) else {}
    return {"content": content, "usage": usage}


def chat_completion(config: ProviderConfig, prompt: str, *,
                    stream: bool = False,
                    cancel_check: CANCEL_CHECK | None = None) -> dict:
    """One chat completion through the production adapter.

    Non-streaming returns {"content", "usage", "request_mode"}; streaming
    returns {"content", "request_mode", "chunks"} collected from SSE frames.
    Cancel and fault semantics: no silent fallback, no automatic retry,
    no partial-commit side effect (persistence is the Vault boundary's job).
    """
    _require_config(config, needs_secret=config.provider_type == "openai-compat")
    config._note("provider_call", mode="stream" if stream else "json",
                 model=config.model)
    if cancel_check is not None and cancel_check():
        config._note("cancelled", before_request=True)
        raise ProviderError("provider.cancelled", "cancelled before request")

    body = json.dumps({
        "model": config.model,
        "messages": [{"role": "user", "content": prompt}],
        "stream": stream,
    }, separators=(",", ":")).encode()

    if not stream:
        try:
            status, payload, _ = _send(config, "/v1/chat/completions", body,
                                       config.timeout_s)
        except ProviderError as send_error:
            config._note("error_mapping", code=send_error.code)
            raise
        config._note("response", status=status)
        if status != 200:
            error = _error_for_status(status, payload)
            config._note("error_mapping", code=error.code)
            raise error
        try:
            result = _validate_completion(payload)
        except ProviderError as validation_error:
            config._note("error_mapping", code=validation_error.code)
            raise
        result["request_mode"] = "json"
        return result

    # streaming (SSE). Mid-stream loss or EOF without [DONE] raises
    # connection_error; an invalid frame raises schema_error; neither
    # falls back to a silent completion (B-37a).
    request = urllib.request.Request(
        f"{config.base_url.rstrip('/')}/v1/chat/completions",
        data=body,
        headers={
            "Content-Type": "application/json",
            "User-Agent": AGENT,
            "Accept": "text/event-stream",
            **config.extra_headers,
            **({"Authorization": f"Bearer {config.secret().decode()}"}
               if config.provider_type == "openai-compat" and config.secret else {}),
        },
        method="POST")
    config._note("provider_call", mode="stream-open")
    chunks: list[str] = []
    done_seen = False
    try:
        with urllib.request.urlopen(request, timeout=config.timeout_s) as response:
            if response.status != 200:
                error = _error_for_status(response.status, response.read())
                config._note("error_mapping", code=error.code)
                raise error
            for raw in response:
                if cancel_check is not None and cancel_check():
                    config._note("cancelled", chunks_so_far=len(chunks))
                    raise ProviderError("provider.cancelled",
                                        "cancelled mid-stream")
                line = raw.decode().strip()
                if not line.startswith("data: "):
                    continue
                frame = line[len("data: "):]
                if frame == "[DONE]":
                    done_seen = True
                    break
                try:
                    event = json.loads(frame)
                except ValueError as exc:
                    config._note("error_mapping", code="provider.schema_error")
                    raise ProviderError(
                        "provider.schema_error",
                        "stream frame is not valid JSON") from exc
                delta = (((event.get("choices") or [{}])[0] or {})
                         .get("delta") or {}).get("content")
                if isinstance(delta, str):
                    chunks.append(delta)
    except ProviderError:
        raise
    except urllib.error.HTTPError as exc:
        error = _error_for_status(exc.code, exc.read())
        config._note("error_mapping", code=error.code)
        raise error from exc
    except urllib.error.URLError as exc:
        reason = str(exc.reason)
        code = ("provider.timeout" if "timed out" in reason
                else "provider.connection_error")
        config._note("error_mapping", code=code)
        raise ProviderError(code, reason, retryable=code == "provider.timeout") \
            from exc
    except http.client.HTTPException as exc:
        # IncompleteRead: stream cut mid-flight (B-37a partial stream):
        # rejected, never silently completed
        config._note("error_mapping", code="provider.connection_error",
                     chunks_so_far=len(chunks))
        raise ProviderError(
            "provider.connection_error",
            f"stream closed mid-flight after {len(chunks)} chunks") from exc
    except OSError as exc:
        # mid-stream socket close (B-37a partial stream): rejected, never
        # silently completed
        config._note("error_mapping", code="provider.connection_error",
                     chunks_so_far=len(chunks))
        raise ProviderError(
            "provider.connection_error",
            f"stream closed mid-flight after {len(chunks)} chunks") from exc
    if not done_seen:
        # EOF (or close) without the terminal frame: the stream was cut
        # mid-flight; returning a partial completion would silently
        # disguise a broken exchange (B-37a/B-36b)
        config._note("error_mapping", code="provider.connection_error",
                     chunks_so_far=len(chunks), done_seen=False)
        raise ProviderError(
            "provider.connection_error",
            f"stream closed mid-flight after {len(chunks)} chunks")
    return {"content": "".join(chunks), "request_mode": "stream",
            "chunks": chunks}


def list_models(config: ProviderConfig) -> list[str]:
    """B-29 model discovery through the production adapter."""
    _require_config(config, needs_secret=config.provider_type == "openai-compat")
    config._note("provider_call", mode="models")
    request = urllib.request.Request(
        f"{config.base_url.rstrip('/')}/v1/models",
        headers={
            "User-Agent": AGENT,
            **config.extra_headers,
            **({"Authorization": f"Bearer {config.secret().decode()}"}
               if config.provider_type == "openai-compat" and config.secret else {}),
        })
    try:
        with urllib.request.urlopen(request, timeout=config.timeout_s) as response:
            payload = json.loads(response.read())
    except urllib.error.HTTPError as exc:
        raise _error_for_status(exc.code, exc.read()) from exc
    except urllib.error.URLError as exc:
        raise ProviderError("provider.connection_error", str(exc.reason)) from exc
    except ValueError as exc:
        raise ProviderError("provider.schema_error",
                            "models response is not valid JSON") from exc
    models = payload.get("data") if isinstance(payload, dict) else None
    if not isinstance(models, list):
        raise ProviderError("provider.schema_error", "models response malformed")
    ids = [m.get("id") for m in models if isinstance(m, dict)]
    config._note("response", models=len(ids))
    return [i for i in ids if isinstance(i, str)]
