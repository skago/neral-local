"""LOCAL-P1-UX-PARITY-01: structured analysis contract tests (hermetic).

Everything runs through the pipeline's provider_call seam with fake
providers — no network, no Keychain, no real key. The structured contract
(`local.read.v1`, packages/contracts/local_read.py) must fail typed and
persist NOTHING on malformed or contract-violating provider output, keep
every historical read append-only, and never leak the prompt or a fake
key into the Vault.
"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

import pytest
from starlette.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from apps.core.neral_core.web_surface import create_app
from apps.core.neral_core.decision_pipeline import (
    DecisionPipeline, PipelineError, detect_content_language, structured_prompt,
)
from packages.contracts.local_read import (
    READ_SCHEMA_VERSION, assemble_stored_read, parse_and_validate,
    validate_provider_read, validate_stored_read,
)
from storage.filesystem.neral_vault.vault import Vault

FAKE_KEY = "neral-ux-fake-key-sentinel-91c4d7"
# Same input class as the 2026-11-25 UI audit comparison case.
PROBLEM_ZH = (
    "1.我已经离职有 1 年半了，一直在家休息和照顾家人。现在家人状态稳定，"
    "我在考虑要不要重新找一份全职工作。"
)
PROBLEM_EN = "Should I return to full-time work after an 18-month break?"

READ_ZH = {
    "schema": READ_SCHEMA_VERSION,
    "readiness": "ready",
    "mode": "conditional",
    "judgment": "若家人照护需求确实已稳定，重返职场的方向是可行的，但建议先明确目标岗位与节奏。",
    "premise": "家人状态稳定意味着你每周可以投入全职工作时间。",
    "known_basis": [
        {"text": "你已经离职约 1 年半，期间主要在家照顾家人", "kind": "user_fact"},
        {"text": "家人状态稳定可能降低照护压力", "kind": "model_inference"},
        {"text": "职场对简历空窗的态度因行业而异", "kind": "unverified"},
    ],
    "unknowns": ["目标行业与岗位", "家庭在紧急情况下是否仍需要你随叫随到"],
    "change_conditions": ["若家人再次需要密集照护，全职节奏的前提就不成立"],
    "next_steps": [
        "本周内写下两个目标岗位方向",
        "联系一位同行做一次信息访谈",
    ],
    "recommendation_summary": "先以兼职或项目制方式试水，同时保留照护弹性。",
    "cautions": ["此判断仅基于本次描述"],
    "language": "zh-CN",
}


def make_pipeline(tmp_path, fake=None):
    Vault.create(tmp_path)
    calls = {"count": 0, "prompts": []}

    def default_fake(prompt, cancel_check=None):
        calls["count"] += 1
        calls["prompts"].append(prompt)
        return {"content": json.dumps(READ_ZH, ensure_ascii=False),
                "usage": {"total_tokens": 42}}

    return DecisionPipeline(tmp_path / "Neral", tmp_path / "rt",
                            provider_call=fake or default_fake), calls


def vault_bytes(tmp_path) -> bytes:
    data = b""
    for path in sorted((tmp_path / "Neral").rglob("*")):
        if path.is_file():
            data += path.read_bytes()
    return data


# ---- contract unit behavior ---------------------------------------------

def test_contract_rejects_provenance_smuggling_and_extra_fields():
    bad = dict(READ_ZH)
    bad["provenance"] = {"long_term_context_used": True,
                         "prompt_sha256": "0" * 64, "usage": {}}
    errors = validate_provider_read(bad)
    assert any("provenance" in e for e in errors)
    bad2 = dict(READ_ZH)
    bad2["confidence"] = 0.75
    assert any("confidence" in e for e in validate_provider_read(bad2))


def test_contract_rejects_bare_percentage_but_accepts_hedged_or_user_fact():
    bad = dict(READ_ZH)
    bad["judgment"] = "重返职场的成功把握是 75%。"
    assert any("percentage" in e for e in validate_provider_read(bad))
    hedged = dict(READ_ZH)
    hedged["judgment"] = "若照护压力不再出现，全职试水大约六成可行。"
    assert validate_provider_read(hedged) == []
    user_fact = dict(READ_ZH)
    user_fact["known_basis"] = [{"text": "我的持股比例是 30%", "kind": "user_fact"}]
    assert validate_provider_read(user_fact) == []


def test_contract_malformed_json_typed_message():
    obj, errors = parse_and_validate("这是自由文本，不是 JSON")
    assert obj is None and errors and "invalid JSON" in errors[0]


def test_assemble_stored_read_full_validation():
    stored = assemble_stored_read(dict(READ_ZH), False, "a" * 64, {"total_tokens": 3})
    assert validate_stored_read(stored) == []
    assert stored["provenance"]["long_term_context_used"] is False
    assert stored["provenance"]["prompt_sha256"] == "a" * 64


# ---- language detection ---------------------------------------------------

def test_detect_content_language_variants():
    assert detect_content_language(PROBLEM_ZH) == "zh-CN"
    assert detect_content_language("我已經離職一年半了，家裡狀況穩定。") == "zh-TW"
    assert detect_content_language(PROBLEM_EN) == "en"
    assert detect_content_language("転職を検討しています") == "ja"
    assert detect_content_language("이직을 고민하고 있습니다") == "ko"


def test_structured_prompt_demands_user_language_and_bans_invented_figures():
    prompt = structured_prompt("再就业", PROBLEM_ZH, "zh-CN")
    assert "简体中文" in prompt and "JSON" in prompt
    assert "NEVER invent precise figures" in prompt
    assert "user_fact" in prompt and "provenance" not in prompt.split("JSON shape")[0]


# ---- pipeline structured path --------------------------------------------

def test_structured_analyze_persists_versioned_read_single_call(tmp_path):
    pipeline, calls = make_pipeline(tmp_path)
    did = pipeline.create_problem("重返职场", PROBLEM_ZH)
    state = pipeline.analyze(did, structured=True)
    assert state["phase"] == "analysis_ready"
    analysis = state["analysis"]
    assert analysis["legacy"] is False
    assert analysis["read"]["schema"] == READ_SCHEMA_VERSION
    assert analysis["read"]["provenance"]["long_term_context_used"] is False
    assert len(analysis["read"]["provenance"]["prompt_sha256"]) == 64
    assert analysis["read"]["provenance"]["usage"] == {"total_tokens": 42}
    assert state["reads"][-1]["revision"] == 1
    # exactly ONE billed provider call; language follows the user's text
    assert calls["count"] == 1
    assert "简体中文" in calls["prompts"][0]
    event = pipeline._find(did, "analysis.structured")
    assert event["payload"]["schema"] == READ_SCHEMA_VERSION
    assert event["payload"]["revision"] == 1
    # zero-leak: prompt instructions and fake key never reach the Vault
    blob = vault_bytes(tmp_path)
    assert FAKE_KEY.encode() not in blob
    assert b"local decision-support assistant" not in blob
    assert "NEVER invent precise figures".encode() not in blob
    assert PROBLEM_ZH.encode() in blob  # the user's own words ARE product data


def test_malformed_json_typed_error_zero_persistence_no_retry(tmp_path):
    def fenced(prompt, cancel_check=None):
        calls["count"] += 1
        return {"content": "```json\n{\"schema\": \"not json here\"}\n```",
                "usage": {}}

    pipeline, calls = make_pipeline(tmp_path, fake=fenced)
    did = pipeline.create_problem("重返职场", PROBLEM_ZH)
    with pytest.raises(PipelineError) as excinfo:
        pipeline.analyze(did, structured=True)
    assert excinfo.value.code == "analysis.schema_invalid"
    assert excinfo.value.status == 502
    assert calls["count"] == 1  # no automatic retry
    assert pipeline._find(did, "analysis.structured") is None
    assert len(pipeline._read_events(did)) == 1  # only problem.recorded


def test_contract_violations_typed_error_zero_persistence(tmp_path):
    cases = [
        ("not json", {"content": "自由文本回退", "usage": {}}),
        ("missing field", {"content": json.dumps(
            {k: v for k, v in READ_ZH.items() if k != "unknowns"},
            ensure_ascii=False), "usage": {}}),
        ("wrong enum", {"content": json.dumps(
            {**READ_ZH, "mode": "definitive"}, ensure_ascii=False),
            "usage": {}}),
        ("extra field", {"content": json.dumps(
            {**READ_ZH, "confidence": 0.8}, ensure_ascii=False),
            "usage": {}}),
        ("provenance smuggled", {"content": json.dumps(
            {**READ_ZH, "provenance": {"long_term_context_used": True,
                                       "prompt_sha256": "0" * 64,
                                       "usage": {}}}, ensure_ascii=False),
            "usage": {}}),
        ("bare precision", {"content": json.dumps(
            {**READ_ZH, "recommendation_summary": "直接入职，成功率 90%。"},
            ensure_ascii=False), "usage": {}}),
    ]
    for name, fake_result in cases:
        def fake(prompt, cancel_check=None, _r=fake_result):
            return dict(_r)
        pipeline, calls = make_pipeline(tmp_path, fake=fake)
        did = pipeline.create_problem("重返职场", PROBLEM_ZH)
        with pytest.raises(PipelineError) as excinfo:
            pipeline.analyze(did, structured=True)
        assert excinfo.value.code == "analysis.schema_invalid", name
        assert pipeline._find(did, "analysis.structured") is None
        assert len(pipeline._read_events(did)) == 1  # zero partial persistence


def test_legacy_summary_readable_and_marked_legacy(tmp_path):
    def fake(prompt, cancel_check=None):
        calls["count"] += 1
        return {"content": "fake free-text analysis",
                "usage": {"total_tokens": 5}}
    pipeline, calls = make_pipeline(tmp_path, fake=fake)
    did = pipeline.create_problem("重返职场", PROBLEM_ZH)
    state = pipeline.analyze(did)  # legacy default path unchanged
    assert state["analysis"]["summary"] == "fake free-text analysis"
    assert state["analysis"]["legacy"] is True
    assert state["reads"][0]["legacy"] is True
    assert calls["count"] == 1


def test_reanalysis_requires_reason_then_appends_revision(tmp_path):
    pipeline, calls = make_pipeline(tmp_path)
    did = pipeline.create_problem("重返职场", PROBLEM_ZH)
    pipeline.analyze(did, structured=True)  # revision 1 (fresh: no reason needed)
    assert calls["count"] == 1
    with pytest.raises(PipelineError) as excinfo:
        pipeline.analyze(did, structured=True)  # bare re-analysis: refused
    assert excinfo.value.code == "analysis.reanalysis_reason_required"
    assert excinfo.value.status == 422
    assert calls["count"] == 1  # refused before any second call
    state = pipeline.analyze(did, structured=True, angle="从财务压力角度")
    assert calls["count"] == 2  # one call per analysis action, still capped
    reads = state["reads"]
    assert len(reads) == 2 and reads[0]["revision"] == 1 and reads[1]["revision"] == 2
    assert reads[1]["angle"] == "从财务压力角度"
    assert state["analysis"]["revision"] == 2
    blob = vault_bytes(tmp_path)
    assert PROBLEM_ZH.encode() in blob and "从财务压力角度".encode() in blob


def test_supplement_then_confirmed_reanalysis_uses_it(tmp_path):
    pipeline, calls = make_pipeline(tmp_path)
    did = pipeline.create_problem("重返职场", PROBLEM_ZH)
    state = pipeline.analyze(did, structured=True)
    # provider-free append
    before = calls["count"]
    state = pipeline.supplement(did, "家里请了住家帮手，工作日可以全职投入。")
    assert calls["count"] == before
    seq = state["supplements"][-1]["sequence"]
    assert state["supplements"][-1]["text"].startswith("家里请了住家帮手")
    state = pipeline.analyze(did, structured=True, supplement_sequence=seq)
    assert calls["count"] == before + 1
    assert "家里请了住家帮手" in calls["prompts"][-1]
    assert state["analysis"]["based_on_supplement_sequence"] == seq
    assert state["analysis"]["revision"] == 2
    assert len(state["reads"]) == 2  # both reads retained
    with pytest.raises(PipelineError) as excinfo:
        pipeline.analyze(did, structured=True, supplement_sequence=999)
    assert excinfo.value.code == "supplement.not_found"
    with pytest.raises(PipelineError) as excinfo:
        pipeline.supplement(did, "  ")
    assert excinfo.value.code == "supplement.empty"


def test_pause_appends_event_without_provider(tmp_path):
    pipeline, calls = make_pipeline(tmp_path)
    did = pipeline.create_problem("重返职场", PROBLEM_ZH)
    pipeline.analyze(did, structured=True)
    state = pipeline.pause(did)
    assert calls["count"] == 1  # only the earlier analysis call
    assert state["paused"] is True
    pipeline.pause(did)  # idempotent
    assert calls["count"] == 1
    rows = {r["thread_id"]: r for r in pipeline.list_threads()}
    assert rows[did]["paused"] is True


def test_structured_flow_then_decide_outcome_review(tmp_path):
    def fake(prompt, cancel_check=None):
        calls["count"] += 1
        if prompt.startswith("You are a local decision-support assistant."
                             " Review"):
            return {"content": "review ok", "usage": {}}
        return {"content": json.dumps(READ_ZH, ensure_ascii=False),
                "usage": {"total_tokens": 1}}
    pipeline, calls = make_pipeline(tmp_path, fake=fake)
    did = pipeline.create_problem("重返职场", PROBLEM_ZH)
    pipeline.analyze(did, structured=True)
    state = pipeline.decide(did, "先接一个兼职项目", "保留照护弹性")
    assert state["phase"] == "decided"
    state = pipeline.outcome(did, "两周内谈成了一个试点项目")
    assert state["phase"] == "outcome_recorded"
    state = pipeline.review(did)
    assert state["phase"] == "review_ready"
    assert state["review"]["legacy"] is True
    assert len(state["reads"]) == 1 and state["reads"][0]["legacy"] is False


# ---- HTTP surface ---------------------------------------------------------

def _bootstrap_client(tmp_path):
    Vault.create(tmp_path)
    from types import SimpleNamespace
    core = SimpleNamespace(
        descriptor=SimpleNamespace(instance_id="uxtest"), port=51401,
        vault_root=tmp_path / "Neral", runtime_root=tmp_path / "rt")
    asgi = create_app(core)
    starlette_app = asgi
    while not hasattr(starlette_app, "state"):
        starlette_app = starlette_app.app
    client = TestClient(asgi, base_url="http://uxtest.localhost:51401")
    nonce = starlette_app.state.nonces.issue("uxtest", 51401)
    r = client.post("/api/local/bootstrap", json={"nonce": nonce},
                    headers={"Origin": "http://uxtest.localhost:51401",
                             "Sec-Fetch-Site": "same-origin"})
    csrf = r.json()["csrf"]
    headers = {"Origin": "http://uxtest.localhost:51401",
               "Sec-Fetch-Site": "same-origin",
               "Content-Type": "application/json",
               "X-Neral-CSRF": csrf}
    return client, headers, starlette_app.state


def test_web_surface_structured_loop_end_to_end(tmp_path, monkeypatch):
    monkeypatch.delenv("NERAL_A_FIXTURE_PATH", raising=False)
    client, headers, state = _bootstrap_client(tmp_path)
    assert state.pipeline is not None
    r = client.post("/api/v1/threads", json={"problem": PROBLEM_ZH},
                    headers=headers)
    assert r.status_code == 201
    thread_id = r.json()["thread_id"]
    state.pipeline._provider_call = lambda p, c=None: {
        "content": json.dumps(READ_ZH, ensure_ascii=False),
        "usage": {"total_tokens": 9}}

    r = client.post(f"/api/v1/threads/{thread_id}/analyze",
                    json={"structured": True}, headers=headers)
    assert r.status_code == 200
    body = r.json()
    assert body["analysis"]["read"]["schema"] == READ_SCHEMA_VERSION
    assert body["paused"] is False

    r = client.post(f"/api/v1/threads/{thread_id}/supplement",
                    json={"text": "住家帮手已到位。"}, headers=headers)
    assert r.status_code == 200
    seq = r.json()["supplements"][-1]["sequence"]

    r = client.post(f"/api/v1/threads/{thread_id}/analyze",
                    json={"structured": True, "supplement_sequence": seq},
                    headers=headers)
    assert r.status_code == 200
    assert r.json()["analysis"]["revision"] == 2

    r = client.post(f"/api/v1/threads/{thread_id}/pause", json={},
                    headers=headers)
    assert r.status_code == 200 and r.json()["paused"] is True

    # a bare legacy analyze is an idempotent no-op once any analysis exists
    # (contracts never mix silently)
    r = client.post(f"/api/v1/threads/{thread_id}/analyze", json={},
                    headers=headers)
    assert r.status_code == 200
    assert r.json()["analysis"]["revision"] == 2
    # ...and a bare structured re-analysis still needs an explicit reason
    r = client.post(f"/api/v1/threads/{thread_id}/analyze",
                    json={"structured": True}, headers=headers)
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "analysis.reanalysis_reason_required"

    # typed schema failure surfaces over HTTP with nothing persisted
    state.pipeline._provider_call = lambda p, c=None: {
        "content": "自由文本回退", "usage": {}}
    r = client.post(f"/api/v1/threads/{thread_id}/analyze",
                    json={"structured": True, "angle": "换个角度"},
                    headers=headers)
    assert r.status_code == 502
    assert r.json()["error"]["code"] == "analysis.schema_invalid"

    r = client.get(f"/api/local/stream?thread_id={thread_id}")
    assert r.status_code == 200 and "analysis_ready" in r.text

    blob = vault_bytes(tmp_path)
    assert FAKE_KEY.encode() not in blob
    assert b"NEVER invent precise figures" not in blob


def test_web_surface_list_threads_paused_flag(tmp_path, monkeypatch):
    monkeypatch.delenv("NERAL_A_FIXTURE_PATH", raising=False)
    client, headers, state = _bootstrap_client(tmp_path)
    r = client.post("/api/v1/threads", json={"problem": PROBLEM_EN},
                    headers=headers)
    thread_id = r.json()["thread_id"]
    r = client.post(f"/api/v1/threads/{thread_id}/pause", json={},
                    headers=headers)
    assert r.status_code == 200
    r = client.get("/api/v1/threads")
    row = next(row for row in r.json()["threads"] if row["thread_id"] == thread_id)
    assert row["paused"] is True and row["phase"] == "draft"
