"""LOCAL-P1-MVP S2: real provider pipeline tests (hermetic).

The provider boundary is exercised through the pipeline's `provider_call`
seam (D packet §4.3 pattern) — no network, no Keychain, no real key.
Zero-leak assertions scan every persisted byte of the Vault for the fake
key sentinel AND the prompt instruction template (B-27/B-33: key, nonce,
and prompt never appear in logs/vault/export/backup).
"""
from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
from starlette.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from apps.core.neral_core.web_surface import create_app
from providers.openai_compat import ProviderError
from apps.core.neral_core.decision_pipeline import (
    ANALYSIS_TEMPLATE, BudgetLedger, DecisionPipeline, PipelineError,
)
from storage.filesystem.neral_vault.vault import Vault

FAKE_KEY = "neral-p1-fake-key-sentinel-4f8a2b"
PROBLEM = "Should we relocate the team standup to the morning?"


def make_pipeline(tmp_path, fake=None):
    Vault.create(tmp_path)
    calls = {"count": 0, "prompts": []}

    def default_fake(prompt, cancel_check=None):
        calls["count"] += 1
        calls["prompts"].append(prompt)
        return {"content": "fake analysis: stay at 10am",
                "usage": {"total_tokens": 42}}

    return DecisionPipeline(tmp_path / "Neral", tmp_path / "rt",
                            provider_call=fake or default_fake), calls


def vault_bytes(tmp_path) -> bytes:
    data = b""
    for path in sorted((tmp_path / "Neral").rglob("*")):
        if path.is_file():
            data += path.read_bytes()
    return data


def test_budget_ledger_caps_one_billed_call():
    ledger = BudgetLedger(cap=1)
    ok, _ = ledger.authorize()
    ledger.record()
    ok2, refusal = ledger.authorize()
    assert ok and not ok2 and "budget.exceeded" in refusal


def test_create_analyze_persists_real_analysis_zero_leak(tmp_path):
    pipeline, calls = make_pipeline(tmp_path)
    did = pipeline.create_problem("Standup time", PROBLEM)
    state = pipeline.analyze(did)
    assert state["phase"] == "analysis_ready"
    assert state["lifecycle_stage"] == "analyzed"
    assert state["analysis"]["summary"] == "fake analysis: stay at 10am"
    assert state["analysis"]["usage"] == {"total_tokens": 42}
    # exactly ONE billed provider call for the analyze action
    assert calls["count"] == 1
    # zero-leak: neither the fake key nor the prompt template appears in
    # any persisted byte; the prompt itself is only a sha256 reference
    blob = vault_bytes(tmp_path)
    assert FAKE_KEY.encode() not in blob
    assert b"local decision-support assistant" not in blob
    assert PROBLEM.encode() in blob  # user's own recorded problem IS product data
    event = pipeline._find(did, "analysis.ready")
    assert len(event["payload"]["prompt_sha256"]) == 64
    import hashlib
    expected = hashlib.sha256(
        ANALYSIS_TEMPLATE.format(title="Standup time",
                                 problem=PROBLEM).encode()).hexdigest()
    assert event["payload"]["prompt_sha256"] == expected


def test_provider_error_typed_no_partial_commit(tmp_path):
    def failing(prompt, cancel_check=None):
        calls["count"] += 1
        raise ProviderError("provider.rate_limited", "rate limited",
                            status=429, retryable=True)

    pipeline, calls = make_pipeline(tmp_path, fake=failing)
    did = pipeline.create_problem("Standup", PROBLEM)
    with pytest.raises(PipelineError) as excinfo:
        pipeline.analyze(did)
    assert excinfo.value.code == "provider.rate_limited"
    assert excinfo.value.status == 429 and excinfo.value.retryable is True
    # no silent fabrication: nothing persisted, no half commit
    assert pipeline._find(did, "analysis.ready") is None
    assert calls["count"] == 1  # the one authorized attempt was made


def test_cancelled_before_request_no_call_no_write(tmp_path):
    def refusing(prompt, cancel_check=None):
        if cancel_check is not None and cancel_check():
            raise ProviderError("provider.cancelled", "cancelled before request")
        return {"content": "x", "usage": {}}

    pipeline, calls = make_pipeline(tmp_path, fake=refusing)
    did = pipeline.create_problem("Standup", PROBLEM)
    with pytest.raises(PipelineError) as excinfo:
        pipeline.analyze(did, cancel_check=lambda: True)
    assert excinfo.value.code == "provider.cancelled"
    assert calls["count"] == 0
    assert pipeline._find(did, "analysis.ready") is None


def test_unconfigured_provider_typed_error(tmp_path):
    Vault.create(tmp_path)
    pipeline = DecisionPipeline(tmp_path / "Neral", tmp_path / "rt")
    # production default boundary with no provider configured
    did = pipeline.create_problem("Standup", PROBLEM)
    with pytest.raises(PipelineError) as excinfo:
        pipeline.analyze(did)
    assert excinfo.value.code == "provider.unconfigured"
    assert excinfo.value.status == 503


def test_decide_outcome_persist_without_provider(tmp_path):
    # S3 flow: decide (choice) and outcome (summary) are separate steps,
    # both provider-free; outcome requires the recorded decision
    pipeline, calls = make_pipeline(tmp_path)
    did = pipeline.create_problem("Standup", PROBLEM)
    with pytest.raises(PipelineError) as excinfo:
        pipeline.outcome(did, "standup stayed at 10am")
    assert excinfo.value.code == "decision.outcome_prerequisites_missing"
    state = pipeline.decide(did, "keep 10am", "team vote")
    assert state["phase"] == "decided"
    assert state["decision"]["choice"] == "keep 10am"
    state = pipeline.outcome(did, "standup stayed at 10am")
    assert state["phase"] == "outcome_recorded"
    assert state["outcome"]["summary"] == "standup stayed at 10am"
    assert calls["count"] == 0  # no provider involvement in decide/outcome


def test_review_provider_backed_prerequisites(tmp_path):
    pipeline, calls = make_pipeline(tmp_path)
    did = pipeline.create_problem("Standup", PROBLEM)
    with pytest.raises(PipelineError) as excinfo:
        pipeline.review(did)
    assert excinfo.value.code == "decision.review_prerequisites_missing"
    pipeline.analyze(did)
    pipeline.decide(did, "keep 10am")
    with pytest.raises(PipelineError) as excinfo:
        pipeline.review(did)  # still missing the outcome step
    assert excinfo.value.code == "decision.review_prerequisites_missing"
    pipeline.outcome(did, "standup stayed at 10am")
    state = pipeline.review(did)
    assert state["phase"] == "review_ready"
    assert state["review"]["summary"]
    assert calls["count"] == 2  # one analyze + one review, each capped at 1


def _bootstrap_client(tmp_path):
    Vault.create(tmp_path)
    core = SimpleNamespace(
        descriptor=SimpleNamespace(instance_id="p1test"), port=51399,
        vault_root=tmp_path / "Neral", runtime_root=tmp_path / "rt")
    asgi = create_app(core)
    # create_app wraps middleware; unwrap to the Starlette app for state
    starlette_app = asgi
    while not hasattr(starlette_app, "state"):
        starlette_app = starlette_app.app
    client = TestClient(asgi, base_url="http://p1test.localhost:51399")
    nonce = starlette_app.state.nonces.issue("p1test", 51399)
    r = client.post("/api/local/bootstrap", json={"nonce": nonce},
                    headers={"Origin": "http://p1test.localhost:51399",
                             "Sec-Fetch-Site": "same-origin"})
    csrf = r.json()["csrf"]
    headers = {"Origin": "http://p1test.localhost:51399",
               "Sec-Fetch-Site": "same-origin",
               "Content-Type": "application/json",
               "X-Neral-CSRF": csrf}
    return client, headers, starlette_app.state


def test_web_surface_production_path_end_to_end(tmp_path, monkeypatch):
    # production selection: no NERAL_A_FIXTURE_PATH -> pipeline active
    monkeypatch.delenv("NERAL_A_FIXTURE_PATH", raising=False)
    client, headers, state = _bootstrap_client(tmp_path)
    assert state.pipeline is not None

    r = client.post("/api/v1/decision-threads", json={"title": "Standup",
                                                      "problem": PROBLEM},
                    headers=headers)
    assert r.status_code == 201
    thread_id = r.json()["thread_id"]

    # real vault persistence behind the created thread
    assert (tmp_path / "Neral" / "decisions" / thread_id / "events.jsonl").is_file()

    # wire a fake provider into the live pipeline (no network in tests)
    state.pipeline._provider_call = (
        lambda prompt, cancel_check=None: {
            "content": "fake analysis", "usage": {"total_tokens": 7}})
    r = client.post(f"/api/v1/decision-threads/{thread_id}/analyze",
                    headers=headers)
    assert r.status_code == 200
    assert r.json()["lifecycle_stage"] == "analyzed"
    assert state.pipeline._provider_call is not None

    # re-analyze on the same thread is idempotent (no second billed call)
    r = client.post(f"/api/v1/decision-threads/{thread_id}/analyze",
                    headers=headers)
    assert r.status_code == 200

    # provider failure on a fresh thread -> typed operable error, nothing
    # persisted (no silent fabrication, no half commit)
    def failing(prompt, cancel_check=None):
        raise ProviderError("provider.auth_failed", "bad key", status=401)
    r = client.post("/api/v1/decision-threads", json={"title": "T2",
                                                      "problem": "P2"},
                    headers=headers)
    thread2 = r.json()["thread_id"]
    state_before = len(state.pipeline._read_events(thread2))
    state.pipeline._provider_call = failing
    r = client.post(f"/api/v1/decision-threads/{thread2}/analyze",
                    headers=headers)
    assert r.status_code == 502
    assert r.json()["error"]["code"] == "provider.auth_failed"
    assert len(state.pipeline._read_events(thread2)) == state_before

    # decide + review round out the workflow
    state.pipeline._provider_call = (
        lambda prompt, cancel_check=None: {"content": "review ok",
                                           "usage": {}})
    r = client.post(f"/api/v1/decision-threads/{thread_id}/decide",
                    json={"decision": "keep 10am"}, headers=headers)
    assert r.status_code == 200 and r.json()["phase"] == "decided"
    r = client.post(f"/api/v1/decision-threads/{thread_id}/outcome",
                    json={"summary": "kept the 10am standup"}, headers=headers)
    assert r.status_code == 200 and r.json()["phase"] == "outcome_recorded"
    r = client.post(f"/api/v1/decision-threads/{thread_id}/review",
                    headers=headers)
    assert r.status_code == 200
    body = r.json()
    assert body["phase"] == "review_ready" and body["review"]["summary"]

    # zero-leak through the whole HTTP path
    blob = vault_bytes(tmp_path)
    assert FAKE_KEY.encode() not in blob
    assert b"local decision-support assistant" not in blob

    # list + stream reflect persisted state
    r = client.get("/api/v1/decision-threads")
    listed = {row["thread_id"] for row in r.json()["threads"]}
    assert r.status_code == 200 and {thread_id, thread2} <= listed
    r = client.get(f"/api/local/stream?thread_id={thread_id}")
    assert r.status_code == 200
    assert "analysis_ready" in r.text


def test_doctor_reports_vault_provider_permissions(tmp_path, monkeypatch):
    import apps.core.neral_core.decision_pipeline as dp

    pipeline, calls = make_pipeline(tmp_path)
    did = pipeline.create_problem("Standup", PROBLEM)
    pipeline.analyze(did)
    pipeline.decide(did, "keep 10am")
    pipeline.outcome(did, "standup stayed at 10am")

    # unconfigured provider -> actionable hint, key never touched
    report = pipeline.doctor()
    assert report["healthy"] is True
    assert report["provider"]["configured"] is False
    assert report["provider"]["key_present"] is False
    assert report["hint"] and "neral config" in report["hint"]
    assert report["permissions"]["vault_root"] and report["permissions"]["vault_json"]
    # zero-leak: the fake key sentinel never appears in the doctor payload
    import json
    assert FAKE_KEY not in json.dumps(report)

    # configured provider (monkeypatched read_provider; key stays Keychain-side)
    monkeypatch.setattr(dp, "read_provider", lambda rt, vid: {
        "provider_type": "openai-compat", "base_url": "https://api.example.test",
        "model": "test-model", "key_present": True, "ready": True})
    report = pipeline.doctor()
    assert report["provider"]["configured"] is True
    assert report["provider"]["key_present"] is True
    assert report["provider"]["ready"] is True
    assert report["hint"] is None


def test_list_threads_carries_outcome_summary(tmp_path):
    # S4 MVP history subset: the Home list rows carry each completed
    # decision's outcome summary (no separate History surface — that is
    # the Phase 2 EXCLUDE HistoryPage)
    pipeline, calls = make_pipeline(tmp_path)
    done = pipeline.create_problem("Standup", PROBLEM)
    pipeline.analyze(done)
    pipeline.decide(done, "keep 10am")
    pipeline.outcome(done, "standup stayed at 10am")
    pending = pipeline.create_problem("Hiring", "hire or not")
    rows = {r["thread_id"]: r for r in pipeline.list_threads()}
    assert rows[done]["phase"] == "outcome_recorded"
    assert rows[done]["outcome_summary"] == "standup stayed at 10am"
    assert rows[pending]["outcome_summary"] == ""
    assert rows[pending]["phase"] == "draft"


def test_settings_endpoint_real_doctor(tmp_path):
    client, headers, state = _bootstrap_client(tmp_path)
    r = client.get("/api/local/settings")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] in ("ready", "action needed", "vault unhealthy")
    assert body["hint"] and "neral config" in body["hint"]
    assert body["doctor"]["provider"]["configured"] is False
    assert body["doctor"]["permissions"]["vault_root"]
    # zero-leak: the settings payload never contains key material
    assert FAKE_KEY not in r.text


def test_pipeline_uses_core_owning_vault_writer_lock(tmp_path):
    # Real-Core regression: the Core already holds the writer lease on its
    # OWNING Vault object; a fresh Vault.open inside the pipeline would
    # raise LockError ("held by another Vault object in this process") and
    # 500 every write. The pipeline must write through the owning object
    # (acquire_writer is reentrant per object: depth++).
    from storage.filesystem.neral_vault.errors import LockError
    from storage.filesystem.neral_vault.vault import Vault as VaultCls

    vault = VaultCls.create(tmp_path)
    vault.acquire_writer()  # the Core holds the lease on the owning object
    try:
        # fresh open MUST fail while the Core owns the lease...
        with pytest.raises(LockError):
            VaultCls.open(vault.root).acquire_writer()
        # ...but the pipeline with vault=<owning> writes through it
        pipeline = DecisionPipeline(vault.root, tmp_path / "rt",
                                    provider_call=lambda p, c=None: {
                                        "content": "ok", "usage": {}},
                                    vault=vault)
        did = pipeline.create_problem("Standup", PROBLEM)
        state = pipeline.analyze(did)
        assert state["analysis"]["summary"] == "ok"
        assert pipeline._find(did, "problem.recorded") is not None
    finally:
        vault.release_writer()

    # standalone fallback (no vault object) still works after release
    standalone = DecisionPipeline(vault.root, tmp_path / "rt",
                                  provider_call=lambda p, c=None: {
                                      "content": "ok2", "usage": {}})
    did2 = standalone.create_problem("Second", PROBLEM)
    assert standalone._find(did2, "problem.recorded") is not None


def test_bootstrap_open_url_uses_instance_host(tmp_path):
    # P1-MVP handoff §6.5 fix: the second-start opener must use the
    # C-allowed instance host (127.0.0.1 would 421 in bootstrap_exchange)
    # and carry the one-time nonce issued by bootstrap.create.
    from apps.cli.neral_cli.commands import bootstrap_open_url

    url = bootstrap_open_url({"instance_id": "abc123", "port": 51444,
                              "nonce": "tok-1"})
    assert url == "http://abc123.localhost:51444/bootstrap#n=tok-1"
    # legacy/missing fields fall back without crash (defensive shape)
    assert bootstrap_open_url({"port": 1}) == "http://127.0.0.1:1/bootstrap"
    assert bootstrap_open_url({}) == "http://127.0.0.1:0/bootstrap"


def test_web_surface_fixture_path_unaffected(tmp_path, monkeypatch):
    # POC harness path: fixture env set -> pipeline stays off
    fixture = Path(__file__).resolve().parents[2] / "poc/phase0/A-web/fixture.py"
    monkeypatch.setenv("NERAL_A_FIXTURE_PATH", str(fixture))
    core = SimpleNamespace(descriptor=SimpleNamespace(instance_id="p1test"),
                           port=51399, vault_root=tmp_path / "Neral",
                           runtime_root=tmp_path / "rt")
    asgi = create_app(core)
    starlette_app = asgi
    while not hasattr(starlette_app, "state"):
        starlette_app = starlette_app.app
    state = starlette_app.state
    assert state.pipeline is None
