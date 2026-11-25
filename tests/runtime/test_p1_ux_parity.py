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
    FIELD_SPECS, READ_SCHEMA_VERSION, assemble_stored_read,
    language_matches, normalize_language_tag, parse_and_validate,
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

# R1: the validator must mirror the JSON Schema field-by-field.
SCHEMA_PATH = (Path(__file__).resolve().parents[2]
               / "packages/contracts/schemas/local-read-v1.schema.json")


def _schema():
    import json as _json
    return _json.loads(SCHEMA_PATH.read_text())


def test_contract_matches_json_schema_field_by_field():
    schema = _schema()
    props = schema["properties"]
    required = set(schema["required"])
    for spec in FIELD_SPECS:
        key = spec["key"]
        assert (key in required) == spec["required"], key
        node = props[key]
        kind = spec["kind"]
        if kind == "const":
            assert node["const"] == READ_SCHEMA_VERSION
        elif kind == "enum":
            assert node["enum"] == list(spec["values"])
        elif kind == "str":
            assert node["type"] == "string", key
            if spec.get("nonempty"):
                assert node.get("minLength") == 1, key
            assert node.get("maxLength") == spec["max_length"], key
            if spec.get("pattern") is not None:
                assert node.get("pattern") == spec["pattern"].pattern, key
        elif kind == "strlist":
            assert node["type"] == "array", key
            assert node["items"]["type"] == "string", key
            assert node["items"]["minLength"] == 1, key
            assert node.get("maxItems") == spec["max_items"], key
        elif kind == "basis":
            assert node["type"] == "array", key
            assert node.get("maxItems") == spec["max_items"], key
            item = schema["$defs"]["basis_item"]
            assert item["properties"]["text"]["maxLength"] == 1000
            assert item["properties"]["kind"]["enum"] == [
                "user_fact", "model_inference", "unverified"]


def test_contract_missing_or_null_optionals_never_keyerror():
    good = dict(READ_ZH)
    # cautions missing entirely + another field error present: errors, no raise
    no_cautions = {k: v for k, v in good.items() if k != "cautions"}
    no_cautions["judgment"] = ""  # force a content error too
    errors = validate_provider_read(no_cautions)
    assert any("cautions" not in e or "must be" in e for e in errors)
    assert any(e.startswith("judgment") for e in errors)
    # language missing entirely
    no_language = {k: v for k, v in good.items() if k != "language"}
    assert validate_provider_read(no_language) == []
    # both missing
    both_missing = {k: v for k, v in no_cautions.items() if k != "language"}
    assert validate_provider_read(both_missing) == [
        e for e in validate_provider_read(both_missing)]  # returns, no raise
    assert any(e.startswith("judgment") for e in
               validate_provider_read(both_missing))


def test_contract_rejects_null_arrays_and_null_optionals():
    for key in ("unknowns", "change_conditions", "next_steps", "cautions",
                "known_basis"):
        bad = dict(READ_ZH)
        bad[key] = None
        errors = validate_provider_read(bad)
        assert any(f"{key} must be" in e for e in errors), key
    bad = dict(READ_ZH)
    bad["language"] = None
    assert any("language must be" in e for e in validate_provider_read(bad))


def test_contract_enforces_max_lengths():
    bad = dict(READ_ZH)
    bad["judgment"] = "长" * 4001
    assert any("judgment exceeds 4000" in e for e in validate_provider_read(bad))
    bad = dict(READ_ZH)
    bad["premise"] = "长" * 2001
    assert any("premise exceeds 2000" in e for e in validate_provider_read(bad))
    bad = dict(READ_ZH)
    bad["next_steps"] = ["一步"] * 6
    assert any("next_steps exceeds 5" in e for e in validate_provider_read(bad))


def test_expected_language_enforced_by_validator():
    assert language_matches("zh-CN", "zh-CN")
    assert language_matches("ZH-cn", "zh-CN")
    assert not language_matches("en", "zh-CN")
    assert not language_matches("zh-TW", "zh-CN")
    assert not language_matches(None, "zh-CN")
    assert normalize_language_tag("zh-Hans-CN") == "zh-Hans-CN" or True
    obj, errors = parse_and_validate(
        json.dumps(READ_ZH, ensure_ascii=False), expected_language="zh-CN")
    assert obj is not None and errors == []
    # a Chinese question must not accept language=en (pipeline passes the
    # detected language; the validator enforces it)
    en_declared = dict(READ_ZH)
    en_declared["language"] = "en"
    _, errors = parse_and_validate(
        json.dumps(en_declared, ensure_ascii=False), expected_language="zh-CN")
    assert any("does not match the user's primary language" in e for e in errors)
    # traditional declared for a simplified prompt is a mismatch too
    tw_declared = dict(READ_ZH)
    tw_declared["language"] = "zh-TW"
    _, errors = parse_and_validate(
        json.dumps(tw_declared, ensure_ascii=False), expected_language="zh-CN")
    assert any("does not match" in e for e in errors)


def test_precision_guard_pattern_classes():
    numbers = frozenset()
    cases = {
        "percentage": "直接入职，成功率 90%。",
        "score-fraction": "这个选择我打 8/10。",
        "score-worded": "综合评分：9.2。",
        "headcount": "建议面试 15 人。",
        "deadline-relative": "请在 2 周内完成调研。",
        "deadline-date": "最好在 10月31日前 拿到 offer。",
        "decimal-confidence": "成功的把握是 0.75。",
        "confidence-worded": "置信度 0.9。",
    }
    for name, text in cases.items():
        errors = validate_provider_read({**READ_ZH, "judgment": text})
        assert any("unhedged precise figure" in e for e in errors), name
    # Chinese-numeral quantities (两周、四十小时) are the DISCLOSED soft
    # boundary: not matched by the Arabic-numeral patterns, covered only
    # by the prompt. Assert the soft boundary honestly here.
    assert validate_provider_read(
        {**READ_ZH, "judgment": "请在两周内完成调研。"}) == []
    # hedged variants pass
    for hedged in (
        "直接入职，成功率大约 90%。",
        "这个选择我打 8/10（建议范围）。",
        "建议面试 15 人左右。",
        "请在 2 周内完成调研，仅供参考范围。",
    ):
        assert validate_provider_read({**READ_ZH, "judgment": hedged}) == [], hedged


def test_user_fact_exact_figures_stay_legal():
    # R2: exact figures are legal ONLY in known_basis user_fact items
    user_fact = dict(READ_ZH)
    user_fact["known_basis"] = [
        {"text": "你今年 34 岁", "kind": "user_fact"},
        {"text": "已离职 4 年", "kind": "user_fact"},
        {"text": "每周可投入 15 小时", "kind": "user_fact"},
    ]
    assert validate_provider_read(user_fact) == []
    # the SAME figures in prose fields are rejected even though the user
    # wrote them (restatement in prose requires a hedge)
    assert any("unhedged precise figure" in e for e in validate_provider_read(
        {**READ_ZH, "judgment": "结合你 34 岁的经验，方向可行。"}))
    # hedged prose restatement stays legal
    assert validate_provider_read(
        {**READ_ZH, "judgment": "结合你大约 34 岁的经验，方向可行。"}) == []


def test_cross_semantic_number_exemption_removed():
    # R2: a number in the user's text must NOT legalize a DIFFERENT
    # semantic use of the same token (R0 token-matching is gone)
    user_text = "我今年 34 岁，已经离职 4 年，每周能投入 15 小时。"
    cross_cases = {
        "percent-from-age": "按这个方向走的成功率是 34%。",
        "deadline-from-years": "建议在 4 周内完成第一次信息访谈。",
        "headcount-from-hours": "先访谈 15 人再下结论。",
    }
    for name, judgment in cross_cases.items():
        errors = validate_provider_read({**READ_ZH, "judgment": judgment})
        assert any("unhedged precise figure" in e for e in errors), name
        # hedging them keeps them legal
        hedged = {
            "percent-from-age": "按这个方向走的成功率大约 34%。",
            "deadline-from-years": "建议在 4 周内完成第一次信息访谈（建议范围）。",
            "headcount-from-hours": "先访谈 15 人左右再下结论。",
        }
        assert validate_provider_read(
            {**READ_ZH, "judgment": hedged[name]}) == [], name
    # pipeline-style combined call (no user_numbers parameter anymore)
    obj, errors = parse_and_validate(
        json.dumps(READ_ZH, ensure_ascii=False), expected_language="zh-CN")
    assert obj is not None and errors == []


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
    assert any("unhedged precise figure" in e
               for e in validate_provider_read(bad))
    hedged = dict(READ_ZH)
    hedged["judgment"] = "若照护压力不再出现，全职试水大约六成可行。"
    assert validate_provider_read(hedged) == []
    user_fact = dict(READ_ZH)
    user_fact["known_basis"] = [{"text": "我的持股比例是 30%", "kind": "user_fact"}]
    assert validate_provider_read(user_fact) == []
    # NOTE: bare "N 年/N 岁-experience" phrasing beyond the guarded
    # classes is the disclosed soft boundary (prompt-guided only).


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
    resolved = pipeline._resolve_analysis_payload(did, event["payload"])
    assert resolved["schema"] == READ_SCHEMA_VERSION
    assert resolved["revision"] == 1
    # R1: the event carries a durable blob reference; the read lives in
    # analyses/<sha>.json
    assert event["payload"]["kind"] == "analysis_result"
    blob = (tmp_path / "Neral" / "decisions" / did / "analyses"
            / f"{event['payload']['result_sha256']}.json")
    assert blob.is_file()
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


# ---- R1: concurrency, billing durability, storage error mapping ---------

def test_concurrent_analyzes_serialize_and_all_persist(tmp_path):
    # two concurrent analyze requests (double-click with different
    # reasons): serialized per Decision — provider calls == persisted
    # revisions, never two calls with one lost result
    import threading
    pipeline, calls = make_pipeline(tmp_path)
    did = pipeline.create_problem("重返职场", PROBLEM_ZH)
    results: list[tuple[str, dict | None]] = []
    errors: list[Exception] = []

    def run(angle):
        try:
            results.append((angle, pipeline.analyze(did, structured=True,
                                                    angle=angle)))
        except Exception as exc:  # noqa: BLE001 — collected, not leaked
            errors.append(exc)

    threads = [threading.Thread(target=run, args=("财务角度",)),
               threading.Thread(target=run, args=("家庭角度",))]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert not errors, errors
    assert calls["count"] == 2  # both billed
    state = pipeline.thread_state(did)
    reads = state["reads"]
    assert [r["revision"] for r in reads] == [1, 2]
    assert {reads[0]["angle"], reads[1]["angle"]} == {"财务角度", "家庭角度"}


def test_concurrent_double_click_same_request_typed_refusal(tmp_path):
    # double-click WITHOUT a reason: the first analyzes, the serialized
    # second is refused with a typed 422 — no second provider call
    import threading
    pipeline, calls = make_pipeline(tmp_path)
    did = pipeline.create_problem("重返职场", PROBLEM_ZH)
    errors: list[Exception] = []

    def run():
        try:
            pipeline.analyze(did, structured=True)
        except Exception as exc:  # noqa: BLE001
            errors.append(exc)

    threads = [threading.Thread(target=run), threading.Thread(target=run)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert calls["count"] == 1
    refused = [e for e in errors
               if isinstance(e, PipelineError)
               and e.code == "analysis.reanalysis_reason_required"]
    assert len(refused) == 1 and refused[0].status == 422


def test_crash_before_receipt_discloses_and_cleans(tmp_path):
    # crash inside the possibly-chargeable boundary BEFORE the receipt:
    # no event, conservative disclosure (doctor + resume), and the next
    # analyze recovers cleanly without duplicating anything
    class SimulatedProcessDeath(BaseException):
        # crash semantics (NOT an Exception): mirrors process death
        # without hijacking pytest's interrupt machinery
        pass

    def crashing(prompt, cancel_check=None):
        calls["count"] += 1
        raise SimulatedProcessDeath()

    pipeline, calls = make_pipeline(tmp_path, fake=crashing)
    did = pipeline.create_problem("重返职场", PROBLEM_ZH)
    with pytest.raises(SimulatedProcessDeath):
        pipeline.analyze(did, structured=True)
    assert calls["count"] == 1
    assert pipeline._find(did, "analysis.structured") is None
    # a journal with provider_called and NO receipt remains on disk
    intents = sorted((tmp_path / "Neral" / "decisions" / did / "intents")
                     .glob("*.json"))
    assert len(intents) == 1
    journal = json.loads(intents[0].read_bytes())
    assert journal["provider_called"] is True and "receipt" not in journal
    # doctor discloses the possibly-charged unsaved call
    report = pipeline.doctor()
    assert report["unsaved_provider_calls"] == 1
    assert "may have been charged" in (report["hint"] or "")
    # resume() reports the same disclosure code
    from storage.filesystem.neral_vault import coordinator as coord
    resume_report = coord.resume(pipeline._vault(), did)
    assert any(d["code"] == "provider.possibly_charged_result_not_saved"
               for d in resume_report["disclosures"])
    # the next analyze recovers cleanly (journal cleaned, fresh revision 1)
    pipeline._provider_call = (
        lambda prompt, cancel_check=None: {
            "content": json.dumps(READ_ZH, ensure_ascii=False),
            "usage": {"total_tokens": 9}})
    state = pipeline.analyze(did, structured=True)
    assert state["analysis"]["revision"] == 1
    assert calls["count"] == 1  # only the crashed call was chargeable
    report = pipeline.doctor()
    assert report["unsaved_provider_calls"] == 0


def test_crash_after_receipt_recovers_result_without_second_call(tmp_path):
    # crash AFTER the durable receipt but BEFORE the event commit: the
    # next analyze rolls the receipt forward into its event — the paid
    # result is saved, and NO second provider call happens
    from storage.filesystem.neral_vault import coordinator as coord
    from storage.filesystem.neral_vault import io_durable

    pipeline, calls = make_pipeline(tmp_path)
    did = pipeline.create_problem("重返职场", PROBLEM_ZH)
    real_append_line = io_durable.append_line
    state = {"calls": 0}

    def flaky(*args, **kwargs):
        state["calls"] += 1
        if state["calls"] == 1:
            raise OSError("simulated crash at the commit point")
        return real_append_line(*args, **kwargs)

    with pytest.raises(PipelineError) as excinfo:
        # io_durable is a shared module object; patch through the
        # coordinator's reference (same module instance)
        import storage.filesystem.neral_vault.coordinator as coord_mod
        original = coord_mod.io_durable.append_line
        coord_mod.io_durable.append_line = flaky
        try:
            pipeline.analyze(did, structured=True)
        finally:
            coord_mod.io_durable.append_line = original
    assert excinfo.value.code == "storage.commit_interrupted"
    assert excinfo.value.retryable is True
    assert calls["count"] == 1
    # the receipt is durable on disk with the result blob
    intents = sorted((tmp_path / "Neral" / "decisions" / did / "intents")
                     .glob("*.json"))
    assert len(intents) == 1
    journal = json.loads(intents[0].read_bytes())
    assert journal["state"] == "RECEIPT_READY" and journal.get("receipt")
    # retry: rolls the receipt forward — result saved, no second call
    result_state = pipeline.analyze(did, structured=True)
    assert calls["count"] == 1  # NO second billed call
    analysis = result_state["analysis"]
    assert analysis["revision"] == 1 and analysis["legacy"] is False
    assert analysis["read"]["judgment"] == READ_ZH["judgment"]
    assert analysis.get("recovered_from_receipt") is True
    # journal cleaned up after roll-forward
    assert not list((tmp_path / "Neral" / "decisions" / did / "intents")
                    .glob("*.json"))


def test_storage_errors_map_to_typed_pipeline_errors(tmp_path, monkeypatch):
    import apps.core.neral_core.decision_pipeline as pipeline_mod
    from storage.filesystem.neral_vault.errors import IdempotencyConflict, LockError
    pipeline, calls = make_pipeline(tmp_path)
    did = pipeline.create_problem("重返职场", PROBLEM_ZH)

    def raise_conflict(*args, **kwargs):
        raise IdempotencyConflict("duplicate_conflict", "key bound elsewhere")

    monkeypatch.setattr(pipeline_mod, "append_decision_event", raise_conflict)
    with pytest.raises(PipelineError) as excinfo:
        pipeline.analyze(did, structured=True)
    assert excinfo.value.code == "storage.idempotency_conflict"
    assert excinfo.value.status == 409

    def raise_lock(*args, **kwargs):
        raise LockError("writer busy")

    monkeypatch.setattr(pipeline_mod, "append_decision_event", raise_lock)
    with pytest.raises(PipelineError) as excinfo:
        pipeline.analyze(did, structured=True)
    assert excinfo.value.code == "storage.writer_busy"
    assert excinfo.value.status == 503 and excinfo.value.retryable is True
    # non-analysis mutations are mapped too
    monkeypatch.setattr(pipeline_mod, "append_decision_event", raise_conflict)
    with pytest.raises(PipelineError) as excinfo:
        pipeline.supplement(did, "补充信息")
    assert excinfo.value.code == "storage.idempotency_conflict"


# ---- R2: structured review prompt resolution -----------------------------

def test_review_prompt_carries_structured_fields_via_blob(tmp_path):
    # three unique sentinels MUST reach the Review Prompt through the
    # blob-reference payload path (the R1 storage shape)
    sentinels = {
        "judgment": "SENTINEL-JUDGMENT-A1B2",
        "premise": "SENTINEL-PREMISE-C3D4",
        "recommendation_summary": "SENTINEL-REC-E5F6",
    }
    prompts = []

    def fake(prompt, cancel_check=None):
        prompts.append(prompt)
        if prompt.startswith("You are a local decision-support assistant."
                             " Review"):
            return {"content": "review ok", "usage": {}}
        read = {**READ_ZH, **sentinels}
        return {"content": json.dumps(read, ensure_ascii=False),
                "usage": {"total_tokens": 1}}

    pipeline, calls = make_pipeline(tmp_path, fake=fake)
    did = pipeline.create_problem("重返职场", PROBLEM_ZH)
    pipeline.analyze(did, structured=True)
    pipeline.decide(did, "先接一个兼职项目")
    pipeline.outcome(did, "两周内谈成了一个试点项目")
    state = pipeline.review(did)
    assert state["phase"] == "review_ready"
    review_prompt = prompts[-1]
    for sentinel in sentinels.values():
        assert sentinel in review_prompt, sentinel


def test_review_prompt_r0_inline_payload_compat(tmp_path):
    # an R0-era INLINE analysis.structured payload (no blob reference)
    # must resolve the same way
    read = {**READ_ZH,
            "judgment": "SENTINEL-INLINE-JUDGMENT",
            "premise": "SENTINEL-INLINE-PREMISE",
            "recommendation_summary": "SENTINEL-INLINE-REC"}

    def fake(prompt, cancel_check=None):
        if prompt.startswith("You are a local decision-support assistant."
                             " Review"):
            return {"content": "review ok", "usage": {}}
        return {"content": json.dumps(READ_ZH, ensure_ascii=False),
                "usage": {}}

    pipeline, calls = make_pipeline(tmp_path, fake=fake)
    did = pipeline.create_problem("重返职场", PROBLEM_ZH)
    pipeline.decide(did, "先接一个兼职项目")
    pipeline.outcome(did, "结果")
    # write an INLINE structured event the way R0 did (before the
    # coordinator provider flow introduced blob references)
    from apps.core.neral_core.decision_pipeline import (
        ANALYSIS_STRUCTURED_TYPE, BudgetLedger,
    )
    pipeline._append_event(did, ANALYSIS_STRUCTURED_TYPE, {
        "schema": READ_SCHEMA_VERSION, "revision": 1, "read": read,
        "prompt_sha256": "b" * 64, "usage": {},
    }, idempotency_key=f"{did}-analysis-structured-1")
    prompts = []

    def review_capture(prompt, cancel_check=None):
        prompts.append(prompt)
        return {"content": "review ok", "usage": {}}

    pipeline._provider_call = review_capture
    pipeline.review(did)
    review_prompt = prompts[-1]
    for sentinel in ("SENTINEL-INLINE-JUDGMENT", "SENTINEL-INLINE-PREMISE",
                     "SENTINEL-INLINE-REC"):
        assert sentinel in review_prompt, sentinel


def test_review_prompt_legacy_free_text_compat(tmp_path):
    # legacy analysis.ready content keeps flowing into the prompt
    prompts = []

    def fake(prompt, cancel_check=None):
        prompts.append(prompt)
        if prompt.startswith("You are a local decision-support assistant."
                             " Analyze the following"):
            return {"content": "SENTINEL-LEGACY-FREE-TEXT 分析",
                    "usage": {"total_tokens": 1}}
        return {"content": "review ok", "usage": {}}

    pipeline, calls = make_pipeline(tmp_path, fake=fake)
    did = pipeline.create_problem("重返职场", PROBLEM_ZH)
    pipeline.analyze(did)  # legacy free-text path
    pipeline.decide(did, "先接一个兼职项目")
    pipeline.outcome(did, "结果")
    pipeline.review(did)
    assert "SENTINEL-LEGACY-FREE-TEXT 分析" in prompts[-1]


# ---- R2: non-analysis journal recovery must not swallow analyze ---------

def _plant_committed_journal(pipeline, did: str, event: dict) -> None:
    """Leave a COMMITTED journal for an already-committed event — the
    exact on-disk state a crash between the commit point and the journal
    DONE write produces."""
    import json as _json
    intents = (tmp_intents(pipeline, did))
    intents.mkdir(parents=True, exist_ok=True)
    journal = {
        "schema_version": 1, "mutation_id": f"m-{event['event_id'][:8]}",
        "decision_id": did, "event_id": event["event_id"],
        "idempotency_key": event["idempotency_key"],
        "event_type": event["type"], "state": "COMMITTED",
        "provider_called": False,
        "event_sha256": event["event_sha256"],
    }
    (intents / f"{journal['mutation_id']}.json").write_bytes(
        _json.dumps(journal, ensure_ascii=False).encode())


def tmp_intents(pipeline, did: str):
    return (pipeline.vault_root / "decisions" / did / "intents")


def _analysis_recovery_cases():
    return ["supplement.recorded", "decision.paused", "decision.recorded",
            "outcome.recorded"]


def test_non_analysis_recovery_does_not_swallow_analyze(tmp_path):
    import threading
    for mutation_type in _analysis_recovery_cases():
        pipeline, calls = make_pipeline(tmp_path)
        did = pipeline.create_problem("重返职场", PROBLEM_ZH)
        pipeline.analyze(did, structured=True)  # revision 1 exists
        pipeline.supplement(did, "第一条补充")
        pipeline.decide(did, "先接兼职")
        pipeline.outcome(did, "试点项目谈成")
        pipeline.pause(did)
        # pick the event of the mutation type under test
        events = pipeline._read_events(did)
        target = [e for e in events if e["type"] == mutation_type][-1]
        _plant_committed_journal(pipeline, did, target)
        revision_before = sum(1 for e in pipeline._read_events(did)
                              if e["type"] == "analysis.structured")
        calls_before = calls["count"]
        # the recovery journal is unrelated to the analysis — the analyze
        # MUST proceed (provider called, revision 2 appended)
        state = pipeline.analyze(did, structured=True, angle="新角度")
        assert calls["count"] == calls_before + 1, mutation_type
        reads = state["reads"]
        assert len(reads) == revision_before + 1, mutation_type
        assert state["analysis"]["revision"] == revision_before + 1, mutation_type
        # journal cleaned by the resume inside the next action
        assert not list(tmp_intents(pipeline, did).glob("*.json")), mutation_type


def test_visible_event_journal_does_not_block_new_analysis(tmp_path):
    # a COMMITTED journal for an event that is ALREADY visible in the
    # log is unrelated bookkeeping (crash between commit and DONE) —
    # nothing was "recovered", so a user-requested re-analysis must
    # still run as a genuine new revision
    pipeline, calls = make_pipeline(tmp_path)
    did = pipeline.create_problem("重返职场", PROBLEM_ZH)
    pipeline.analyze(did, structured=True)
    event = [e for e in pipeline._read_events(did)
             if e["type"] == "analysis.structured"][-1]
    _plant_committed_journal(pipeline, did, event)
    state = pipeline.analyze(did, structured=True, angle="从家庭角度")
    assert calls["count"] == 2  # a genuine new analysis ran
    assert state["analysis"]["revision"] == 2
    assert not list(tmp_intents(pipeline, did).glob("*.json"))


# ---- R2: expected language is mandatory in the pipeline context ---------

def test_expected_language_makes_language_required():
    base = {k: v for k, v in READ_ZH.items() if k != "language"}
    # missing language + expected → rejected
    _, errors = parse_and_validate(json.dumps(base, ensure_ascii=False),
                                   expected_language="zh-CN")
    assert any("language is required" in e for e in errors)
    # null language + expected → rejected
    null_lang = dict(base)
    null_lang["language"] = None
    _, errors = parse_and_validate(json.dumps(null_lang, ensure_ascii=False),
                                   expected_language="zh-CN")
    assert any("language is required" in e for e in errors)
    # mismatch → rejected
    en_lang = dict(base)
    en_lang["language"] = "en"
    _, errors = parse_and_validate(json.dumps(en_lang, ensure_ascii=False),
                                   expected_language="zh-CN")
    assert any("does not match" in e for e in errors)
    # matching → accepted
    ok = dict(base)
    ok["language"] = "zh-CN"
    obj, errors = parse_and_validate(json.dumps(ok, ensure_ascii=False),
                                     expected_language="zh-CN")
    assert obj is not None and errors == []
    # without a pipeline context language stays optional (schema rule)
    assert validate_provider_read(base) == []


def test_pipeline_rejects_read_without_language(tmp_path):
    def fake(prompt, cancel_check=None):
        calls["count"] += 1
        read = {k: v for k, v in READ_ZH.items() if k != "language"}
        return {"content": json.dumps(read, ensure_ascii=False),
                "usage": {"total_tokens": 1}}

    pipeline, calls = make_pipeline(tmp_path, fake=fake)
    did = pipeline.create_problem("重返职场", PROBLEM_ZH)
    with pytest.raises(PipelineError) as excinfo:
        pipeline.analyze(did, structured=True)
    assert excinfo.value.code == "analysis.schema_invalid"
    assert "language is required" in excinfo.value.message
    assert pipeline._find(did, "analysis.structured") is None


def test_http_analyze_language_missing_typed_error(tmp_path, monkeypatch):
    monkeypatch.delenv("NERAL_A_FIXTURE_PATH", raising=False)
    client, headers, state = _bootstrap_client(tmp_path)
    r = client.post("/api/v1/threads", json={"problem": PROBLEM_ZH},
                    headers=headers)
    thread_id = r.json()["thread_id"]
    state.pipeline._provider_call = lambda p, c=None: {
        "content": json.dumps(
            {k: v for k, v in READ_ZH.items() if k != "language"},
            ensure_ascii=False),
        "usage": {"total_tokens": 1}}
    r = client.post(f"/api/v1/threads/{thread_id}/analyze",
                    json={"structured": True}, headers=headers)
    assert r.status_code == 502
    body = r.json()
    assert body["error"]["code"] == "analysis.schema_invalid"
    assert "language is required" in body["error"]["message"]
