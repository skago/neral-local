"""LOCAL-P0-B BYOK adapter verification (B-15/B-16/B-33a/B-35..B-38).

All fault cases run through the ONE production adapter
(providers/openai_compat) against the local fault endpoint — never raw
HTTP — and adapter instrumentation records the
provider_call -> error_mapping -> outcome trail asserted by B-38b.

PR-2-gated real-provider checks (B-29..B-32/B-33b/B-34) are NOT here;
they stay BLOCKED until the Owner provides credentials and OD-3.
"""
from __future__ import annotations

import json
import threading
from pathlib import Path

import pytest

from providers.openai_compat import (
    ProviderConfig, ProviderError, chat_completion, list_models,
)


@pytest.fixture(scope="module")
def fault_endpoint():
    import sys
    from pathlib import Path as P

    sys.path.insert(0, str(P(__file__).resolve().parents[2] / "poc/phase0/B-release"))
    from fault_endpoint import FaultEndpoint

    endpoint = FaultEndpoint(timeout_sleep_s=3.0)
    endpoint.start()
    yield endpoint
    endpoint.stop()


def _config(endpoint, *, stream=False, trace=None, timeout_s=2.0,
            fault=None) -> ProviderConfig:
    headers = {"X-Neral-Fault": fault} if fault else None
    return ProviderConfig(
        provider_type="openai-compat",
        base_url=endpoint.base_url,
        model="fault-model",
        secret=lambda: b"sentinel-key-NOT-REAL",
        timeout_s=timeout_s,
        instrument=(lambda entry: trace.append(entry)) if trace is not None else None,
        extra_headers=headers or {},
    )


def test_ok_json_roundtrip(fault_endpoint):
    result = chat_completion(_config(fault_endpoint, fault="ok"), "ping")
    assert result["content"] == "ok reply"
    assert result["usage"]["prompt_tokens"] == 3


def test_rate_limited_mapped_and_not_silently_retried(fault_endpoint):
    # B-35: 429 maps to rate_limited; the adapter makes ONE call, no
    # silent retry storm (endpoint counts requests per fault)
    before = fault_endpoint.counts().get("rate_limit", 0)
    with pytest.raises(ProviderError) as excinfo:
        chat_completion(_config(fault_endpoint, fault="rate_limit"), "ping")
    assert excinfo.value.code == "provider.rate_limited"
    assert excinfo.value.retryable is True
    after = fault_endpoint.counts().get("rate_limit", 0)
    assert after - before == 1


def test_timeout_mapped(fault_endpoint):
    # B-36a: server stalls 3s against a 0.6s client timeout
    with pytest.raises(ProviderError) as excinfo:
        chat_completion(_config(fault_endpoint, fault="timeout",
                                timeout_s=0.6), "ping")
    assert excinfo.value.code == "provider.timeout"


def test_connection_reset_mapped(fault_endpoint):
    # B-36b: socket slammed mid-exchange
    with pytest.raises(ProviderError) as excinfo:
        chat_completion(_config(fault_endpoint, fault="reset"), "ping")
    assert excinfo.value.code == "provider.connection_error"


def test_partial_stream_rejected_not_completed(fault_endpoint):
    # B-37a: stream cut after 2 frames -> connection_error, never a silent
    # completion built from the partial chunks
    with pytest.raises(ProviderError) as excinfo:
        chat_completion(_config(fault_endpoint, fault="partial_stream"),
                        "ping", stream=True)
    assert excinfo.value.code == "provider.connection_error"
    assert "mid-flight" in excinfo.value.detail


def test_malformed_json_rejected_no_fallback(fault_endpoint):
    # B-37b: invalid JSON -> schema_error, no silent fallback
    with pytest.raises(ProviderError) as excinfo:
        chat_completion(_config(fault_endpoint, fault="malformed_json"), "ping")
    assert excinfo.value.code == "provider.schema_error"


def test_ok_stream_collects_frames(fault_endpoint):
    result = chat_completion(_config(fault_endpoint, fault="ok_stream"),
                             "ping", stream=True)
    assert result["content"] == "hello streamed world"
    assert result["chunks"] == ["hello ", "streamed ", "world"]


def test_cancel_mid_stream_no_result(fault_endpoint):
    # B-38a: cancel after first frame; adapter raises cancelled
    ticks = {"n": 0}

    def cancel_check() -> bool:
        ticks["n"] += 1
        return ticks["n"] > 1

    with pytest.raises(ProviderError) as excinfo:
        chat_completion(_config(fault_endpoint, fault="ok_stream"), "ping",
                        stream=True, cancel_check=cancel_check)
    assert excinfo.value.code == "provider.cancelled"


def test_b38b_adapter_parity_all_faults_instrumented(fault_endpoint):
    # B-38b: every fault case goes through the same adapter and leaves a
    # provider_call -> error_mapping trail
    cases = [
        ("rate_limit", {}),
        ("timeout", {"timeout_s": 0.6}),
        ("reset", {}),
        ("malformed_json", {}),
        ("ok_stream", {"stream": True}),
    ]
    for fault, kwargs in cases:
        trace: list[dict] = []
        config = _config(fault_endpoint, trace=trace, fault=fault, **kwargs)
        stream = kwargs.get("stream", False)
        failed = False
        try:
            chat_completion(config, "ping", stream=stream)
        except ProviderError:
            failed = True
        stages = [entry["stage"] for entry in trace]
        assert "provider_call" in stages, fault
        if failed:
            assert "error_mapping" in stages, fault
        else:
            # success path (ok_stream): completes with no error mapping
            assert fault == "ok_stream", fault


def test_b33a_sentinel_never_leaks_through_adapter(fault_endpoint, tmp_path):
    # B-33a: sentinel key through error + success paths; scan every
    # observable surface (errors, trace, artifacts) for the sentinel
    sentinel = b"NERAL-B-SENTINEL-KEY-0123456789"
    surfaces: list[str] = []

    for fault in ("rate_limit", "reset", "timeout", "malformed_json"):
        config = ProviderConfig(
            provider_type="openai-compat", base_url=fault_endpoint.base_url,
            model="fault-model", secret=lambda: sentinel, timeout_s=0.6,
            extra_headers={"X-Neral-Fault": fault})
        try:
            chat_completion(config, "ping")
        except ProviderError as exc:
            surfaces.append(str(exc))
            surfaces.append(exc.code)
            surfaces.append(exc.detail)

    trace_log = tmp_path / "adapter-trace.jsonl"
    trace: list[dict] = []
    config = ProviderConfig(
        provider_type="openai-compat", base_url=fault_endpoint.base_url,
        model="fault-model", secret=lambda: sentinel, timeout_s=2.0,
        instrument=lambda entry: trace.append(entry),
        extra_headers={"X-Neral-Fault": "ok"})
    chat_completion(config, "ping")
    trace_log.write_text("\n".join(json.dumps(t) for t in trace) + "\n")
    surfaces.append(trace_log.read_text())

    hits = [s for s in surfaces if sentinel.decode() in s]
    assert hits == [], f"sentinel leaked: {hits}"


def test_models_discovery_schema_error(fault_endpoint):
    # B-29 shape on the fault endpoint: /v1/models is not implemented
    # there -> mapped schema/connection error, not a crash
    with pytest.raises(ProviderError):
        list_models(_config(fault_endpoint, fault="ok"))


def test_config_entry_roundtrip_no_key_material(tmp_path):
    # B-16/B-13: config file holds endpoint/model/type only; key lives in
    # the Keychain; read_provider reports key_present, never the key
    from providers.config import (
        clear_provider, configure_provider, config_path, key_account,
        read_provider,
    )
    from apps.core.neral_core.keychain import delete_key

    runtime_root = tmp_path / "rt"
    vault_id = "vaultcfg1234"
    try:
        configure_provider(runtime_root, vault_id,
                           provider_type="openai-compat",
                           base_url="https://api.example.test/v1",
                           model="test-model", api_key=b"NERAL-B-SENTINEL-KEY-9876")
        stored = config_path(runtime_root).read_text()
        assert "NERAL-B-SENTINEL" not in stored
        view = read_provider(runtime_root, vault_id)
        assert view["key_present"] is True
        assert view["ready"] is True
        dumped = json.dumps(view)
        assert "NERAL-B-SENTINEL" not in dumped
        assert '"key"' not in dumped.replace('"key_present"', "")
        cleared = clear_provider(runtime_root, vault_id)
        assert cleared == {"config_removed": True, "key_removed": True}
        assert read_provider(runtime_root, vault_id) is None
    finally:
        try:
            delete_key(key_account(vault_id))
        except Exception:
            pass
