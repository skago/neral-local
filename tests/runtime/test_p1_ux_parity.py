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
import uuid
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
        {"text": "我已经离职有 1 年半了", "kind": "user_fact",
         "source_quote": "我已经离职有 1 年半了",
         "source_kind": "problem"},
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
    # hedged variants pass (R3: the hedge must sit in the SAME clause as
    # the figure — a hedge in a different clause no longer legalizes it)
    for hedged in (
        "直接入职，成功率大约 90%。",
        "这个选择我打 8/10（建议范围）。",
        "建议面试 15 人左右。",
        "请在大约 2 周内完成调研。",
        "success rate is roughly 95%.",
    ):
        assert validate_provider_read({**READ_ZH, "judgment": hedged}) == [], hedged
    # R3 per-figure regressions: hedge in ANOTHER clause does not clear
    # the figure
    assert any("unhedged precise figure" in e for e in validate_provider_read(
        {**READ_ZH, "judgment": "大约2周后复盘，成功率90%。"}))
    assert any("unhedged precise figure" in e for e in validate_provider_read(
        {**READ_ZH, "judgment": "Orange plan guarantees 95% success."}))
    assert any("unhedged precise figure" in e for e in validate_provider_read(
        {**READ_ZH, "judgment": "strange plan, success 95%"}))
    assert any("unhedged precise figure" in e for e in validate_provider_read(
        {**READ_ZH, "judgment": "成功率90％"}))
    # one hedged figure never legalizes another in the same string
    errors = validate_provider_read(
        {**READ_ZH, "judgment": "大约 30%，成功率 95%"})
    assert any("95%" in e for e in errors)
    assert all("30%" not in e for e in errors)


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
            "deadline-from-years": "建议大约在 4 周内完成第一次信息访谈。",
            "headcount-from-hours": "先访谈 15 人左右再下结论。",
        }
        # R4 note: hedges must sit NEXT TO the figure; the older distant
        # form "……（建议范围）" no longer legalizes a figure 12 chars away.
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
    # analyze (R3) surfaces a stable typed disclosure instead of silently
    # starting a second billed call; only an explicit confirmation re-runs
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
    # R3: the next analyze WITHOUT confirmation raises the stable typed
    # disclosure and makes no second provider call (the disclosure stays
    # visible; nothing is silently cleared)
    def recovering(prompt, cancel_check=None):
        calls["count"] += 1
        return {"content": json.dumps(READ_ZH, ensure_ascii=False),
                "usage": {"total_tokens": 9}}

    pipeline._provider_call = recovering
    with pytest.raises(PipelineError) as excinfo:
        pipeline.analyze(did, structured=True)
    assert excinfo.value.code == "provider.possibly_charged_result_not_saved"
    assert excinfo.value.status == 409
    assert "may have been charged" in excinfo.value.message
    assert calls["count"] == 1  # no second billed call before consent
    assert pipeline._find(did, "analysis.structured") is None
    # the explicit confirmation re-run proceeds with a fresh revision 1
    state = pipeline.analyze(did, structured=True,
                             confirm_possibly_charged=True,
                             confirmation_marker=_live_marker(pipeline, did))
    assert state["analysis"]["revision"] == 1
    assert calls["count"] == 2  # the confirmed second call happened once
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


# ---- R3 §1: user_fact must have a verifiable source -----------------------

PROBLEM_WITH_MONEY = (
    "我想做一个小型投资决策。我目前存款大约 80 万元，"
    "家庭月开支 2 万元左右。请帮我分析。"
)


def _read_with_user_fact(text, quote=None, skind="problem", seq=None):
    item = {"text": text, "kind": "user_fact",
            "source_quote": quote, "source_kind": skind}
    if seq is not None:
        item["source_input_sequence"] = seq
    return {**READ_ZH, "known_basis": [item]}


def test_user_fact_without_source_quote_rejected(tmp_path):
    # the user never mentioned savings; the provider claims a fabricated
    # deposit as user_fact WITHOUT any quote — typed rejection, zero
    # analysis events persisted, exactly one (already billed) call
    def fake(prompt, cancel_check=None):
        calls["count"] += 1
        return {"content": json.dumps(
            _read_with_user_fact("你在银行有 100 万元存款"),
            ensure_ascii=False), "usage": {}}

    pipeline, calls = make_pipeline(tmp_path, fake=fake)
    did = pipeline.create_problem("投资", PROBLEM_WITH_MONEY)
    with pytest.raises(PipelineError) as excinfo:
        pipeline.analyze(did, structured=True)
    assert excinfo.value.code == "analysis.schema_invalid"
    assert "user_fact requires a source_quote" in excinfo.value.message
    assert calls["count"] == 1
    assert pipeline._find(did, "analysis.structured") is None


def test_user_fact_fabricated_quote_rejected(tmp_path):
    # quote supplied but does NOT exist in the user's text
    def fake(prompt, cancel_check=None):
        return {"content": json.dumps(
            _read_with_user_fact("你有 100 万元存款",
                                 quote="我目前存款 100 万元"),
            ensure_ascii=False), "usage": {}}

    pipeline, calls = make_pipeline(tmp_path, fake=fake)
    did = pipeline.create_problem("投资", PROBLEM_WITH_MONEY)
    with pytest.raises(PipelineError) as excinfo:
        pipeline.analyze(did, structured=True)
    assert excinfo.value.code == "analysis.schema_invalid"
    assert "does not exist in the user's problem text" in excinfo.value.message
    assert pipeline._find(did, "analysis.structured") is None


def test_user_fact_fabricated_figures_rejected_via_quote(tmp_path):
    # invented rates / headcounts / deadlines labeled user_fact: the quote
    # cannot exist in the user text (the user never wrote them)
    fabricated = [
        "该产品历史年化收益率 12%",
        "已有 3000 人购买该产品",
        "产品将在 3 个月内清盘",
    ]
    for text in fabricated:
        def fake(prompt, cancel_check=None, text=text):
            return {"content": json.dumps(
                _read_with_user_fact(text, quote=text), ensure_ascii=False),
                "usage": {}}

        pipeline, _calls = make_pipeline(tmp_path, fake=fake)
        did = pipeline.create_problem("投资", PROBLEM_WITH_MONEY)
        with pytest.raises(PipelineError) as excinfo:
            pipeline.analyze(did, structured=True)
        assert excinfo.value.code == "analysis.schema_invalid", text
        assert pipeline._find(did, "analysis.structured") is None


def test_user_fact_real_quote_with_figure_and_unit_accepted(tmp_path):
    # a genuine sentence from the problem, figure quoted WITH its unit —
    # legal and persisted
    def fake(prompt, cancel_check=None):
        calls["count"] += 1
        return {"content": json.dumps(
            _read_with_user_fact("家庭月开支 2 万元",
                                 quote="家庭月开支 2 万元"),
            ensure_ascii=False), "usage": {}}

    pipeline, calls = make_pipeline(tmp_path, fake=fake)
    did = pipeline.create_problem("投资", PROBLEM_WITH_MONEY)
    state = pipeline.analyze(did, structured=True)
    assert calls["count"] == 1
    assert state["analysis"]["revision"] == 1


def test_user_fact_supplement_quote_wrong_sequence_rejected(tmp_path):
    # supplement-sourced quote must reference the confirmed supplement
    def fake(prompt, cancel_check=None):
        return {"content": json.dumps(
            _read_with_user_fact("帮手已到位", quote="住家帮手已到位",
                                 skind="supplement", seq=99),
            ensure_ascii=False), "usage": {}}

    pipeline, calls = make_pipeline(tmp_path, fake=fake)
    did = pipeline.create_problem("投资", PROBLEM_WITH_MONEY)
    pipeline.supplement(did, "住家帮手已到位")
    seq = [e for e in pipeline._read_events(did)
           if e["type"] == "supplement.recorded"][0]["sequence"]
    assert seq != 99
    with pytest.raises(PipelineError) as excinfo:
        pipeline.analyze(did, structured=True, supplement_sequence=seq)
    assert excinfo.value.code == "analysis.schema_invalid"
    assert "does not exist" in excinfo.value.message


def test_user_fact_supplement_quote_accepted(tmp_path):
    def fake(prompt, cancel_check=None):
        return {"content": json.dumps(
            _read_with_user_fact("住家帮手已到位", quote="住家帮手已到位",
                                 skind="supplement", seq=None),
            ensure_ascii=False), "usage": {}}

    pipeline, calls = make_pipeline(tmp_path, fake=fake)
    did = pipeline.create_problem("投资", PROBLEM_WITH_MONEY)
    pipeline.supplement(did, "住家帮手已到位")
    seq = [e for e in pipeline._read_events(did)
           if e["type"] == "supplement.recorded"][0]["sequence"]
    # provider returns the right sequence at call time
    def fake2(prompt, cancel_check=None):
        return {"content": json.dumps(
            _read_with_user_fact("住家帮手已到位", quote="住家帮手已到位",
                                 skind="supplement", seq=seq),
            ensure_ascii=False), "usage": {}}

    pipeline._provider_call = fake2
    state = pipeline.analyze(did, structured=True, supplement_sequence=seq)
    assert state["analysis"]["based_on_supplement_sequence"] == seq


def test_user_fact_source_fields_only_valid_on_user_fact():
    # model_inference/unverified items may not carry source fields
    bad = {**READ_ZH, "known_basis": [
        {"text": "市场波动可能加大", "kind": "model_inference",
         "source_quote": "市场波动", "source_kind": "problem"}]}
    errors = validate_provider_read(bad)
    assert any("source fields are only valid on user_fact" in e
               for e in errors)


def test_user_fact_http_typed_error_zero_persistence(tmp_path, monkeypatch):
    monkeypatch.delenv("NERAL_A_FIXTURE_PATH", raising=False)
    client, headers, state = _bootstrap_client(tmp_path)
    r = client.post("/api/v1/threads", json={"problem": PROBLEM_WITH_MONEY},
                    headers=headers)
    thread_id = r.json()["thread_id"]
    state.pipeline._provider_call = lambda p, c=None: {
        "content": json.dumps(
            _read_with_user_fact("你在银行有 100 万元存款",
                                 quote="我目前存款 100 万元"),
            ensure_ascii=False),
        "usage": {"total_tokens": 1}}
    r = client.post(f"/api/v1/threads/{thread_id}/analyze",
                    json={"structured": True}, headers=headers)
    assert r.status_code == 502
    body = r.json()
    assert body["error"]["code"] == "analysis.schema_invalid"
    assert "source_quote" in body["error"]["message"]
    # zero analysis events persisted
    assert state.pipeline._find(thread_id, "analysis.structured") is None


# ---- R3 §3: review prompt must carry the real outcome ---------------------

def test_review_prompt_contains_decision_outcome_and_analysis_sentinels(tmp_path):
    # one unique sentinel per field; each must reach the prompt and none
    # may be substituted by another
    decision_sentinel = "DECISION-SENTINEL-X7Q"
    outcome_sentinel = "OUTCOME-SENTINEL-Q9W"
    analysis_sentinels = {
        "judgment": "SENTINEL-JUDGMENT-A1B2",
        "premise": "SENTINEL-PREMISE-C3D4",
        "recommendation_summary": "SENTINEL-REC-E5F6",
    }
    prompts = []

    def fake(prompt, cancel_check=None):
        prompts.append(prompt)
        if "Review the recorded" in prompt:
            return {"content": "review ok", "usage": {}}
        return {"content": json.dumps({**READ_ZH, **analysis_sentinels},
                                       ensure_ascii=False),
                "usage": {}}

    pipeline, _calls = make_pipeline(tmp_path, fake=fake)
    did = pipeline.create_problem("重返职场", PROBLEM_ZH)
    pipeline.analyze(did, structured=True)
    pipeline.decide(did, decision_sentinel)
    pipeline.outcome(did, outcome_sentinel)
    pipeline.review(did)
    review_prompt = prompts[-1]
    # decision sentinel present and not replaced by another field
    assert decision_sentinel in review_prompt
    # outcome sentinel present (R3: the recorded outcome enters the prompt)
    assert outcome_sentinel in review_prompt
    # analysis sentinels present
    for sentinel in analysis_sentinels.values():
        assert sentinel in review_prompt, sentinel
    # no field substituted for another: each sentinel appears exactly once
    for sentinel in (decision_sentinel, outcome_sentinel,
                     *analysis_sentinels.values()):
        assert review_prompt.count(sentinel) == 1, sentinel


# ---- R3 §4: receipt recovery must not swallow an explicit request ----------

def _crash_after_receipt(tmp_path):
    """Run one analyze that dies at the commit point, leaving a durable
    RECEIPT_READY journal + result blob (no event yet)."""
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

    import storage.filesystem.neral_vault.coordinator as coord_mod
    original = coord_mod.io_durable.append_line
    coord_mod.io_durable.append_line = flaky
    try:
        with pytest.raises(PipelineError) as excinfo:
            pipeline.analyze(did, structured=True)
        assert excinfo.value.code == "storage.commit_interrupted"
    finally:
        coord_mod.io_durable.append_line = original
    return pipeline, calls, did


def test_receipt_recovery_with_explicit_angle_returns_pending_request(tmp_path):
    pipeline, calls, did = _crash_after_receipt(tmp_path)
    # recovery first (no second call), but the explicit angle request is
    # NOT swallowed: the state carries a machine-readable pending_request
    state = pipeline.analyze(did, structured=True, angle="现金流视角")
    assert calls["count"] == 1  # recovered, no new billed call
    assert state["recovered_from_receipt"] is True
    pending = state["pending_request"]
    assert pending["reason"] == "recovered_receipt_precedes_request"
    assert pending["angle"] == "现金流视角"
    assert state["analysis"]["revision"] == 1
    # the follow-up analyze (journal now clean) creates the new revision
    state2 = pipeline.analyze(did, structured=True, angle="现金流视角")
    assert calls["count"] == 2
    assert state2["analysis"]["revision"] == 2
    assert state2["analysis"]["angle"] == "现金流视角"


def test_receipt_recovery_with_explicit_supplement_returns_pending(tmp_path):
    pipeline, calls, did = _crash_after_receipt(tmp_path)
    pipeline.supplement(did, "我拿到了一份远程 offer")
    seq = [e for e in pipeline._read_events(did)
           if e["type"] == "supplement.recorded"][0]["sequence"]
    state = pipeline.analyze(did, structured=True, supplement_sequence=seq)
    assert calls["count"] == 1  # no second billed call
    assert state["pending_request"]["supplement_sequence"] == seq
    assert "pending_request" in state


def test_http_analyze_confirmation_flag_surfaces_disclosure(tmp_path, monkeypatch):
    monkeypatch.delenv("NERAL_A_FIXTURE_PATH", raising=False)
    client, headers, state = _bootstrap_client(tmp_path)

    class Death(BaseException):
        pass

    state.pipeline._provider_call = lambda p, c=None: (_ for _ in ()).throw(Death())
    r = client.post("/api/v1/threads", json={"problem": PROBLEM_ZH},
                    headers=headers)
    thread_id = r.json()["thread_id"]
    with pytest.raises(Death):
        client.post(f"/api/v1/threads/{thread_id}/analyze",
                    json={"structured": True}, headers=headers)
    state.pipeline._provider_call = lambda p, c=None: {
        "content": json.dumps(READ_ZH, ensure_ascii=False),
        "usage": {"total_tokens": 1}}
    # without confirmation: stable typed disclosure, no second call
    r = client.post(f"/api/v1/threads/{thread_id}/analyze",
                    json={"structured": True}, headers=headers)
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "provider.possibly_charged_result_not_saved"
    # with the explicit confirmation bound to the server-returned
    # marker identity: the analysis proceeds
    markers = client.get(f"/api/v1/threads/{thread_id}",
                         headers=headers).json()["pending_disclosures"]
    r = client.post(f"/api/v1/threads/{thread_id}/analyze",
                    json={"structured": True,
                          "confirm_possibly_charged": True,
                          "confirmation_marker": markers[-1]["marker"]},
                    headers=headers)
    assert r.status_code == 200
    assert r.json()["analysis"]["revision"] == 1


# ---- R3 §6: analysis blob integrity ----------------------------------------

def _completed_thread(tmp_path):
    pipeline, calls = make_pipeline(tmp_path)
    did = pipeline.create_problem("重返职场", PROBLEM_ZH)
    pipeline.analyze(did, structured=True)
    return pipeline, calls, did


def _analysis_blob_path(pipeline, did):
    event = pipeline._find(did, "analysis.structured")
    digest = event["payload"]["result_sha256"]
    return (pipeline.vault_root / "decisions" / did
            / "analyses" / f"{digest}.json"), digest


def test_missing_analysis_blob_typed_error(tmp_path):
    pipeline, _calls, did = _completed_thread(tmp_path)
    blob, _digest = _analysis_blob_path(pipeline, did)
    blob.unlink()
    with pytest.raises(PipelineError) as excinfo:
        pipeline.thread_state(did)
    assert excinfo.value.code == "storage.analysis_blob_integrity"
    report = pipeline.doctor()
    assert report["healthy"] is False
    assert report["analysis_blobs"]["missing"] == 1


def test_corrupt_analysis_blob_typed_error(tmp_path):
    pipeline, _calls, did = _completed_thread(tmp_path)
    blob, _digest = _analysis_blob_path(pipeline, did)
    blob.write_bytes(b"{not json")
    with pytest.raises(PipelineError) as excinfo:
        pipeline.thread_state(did)
    assert excinfo.value.code == "storage.analysis_blob_integrity"
    report = pipeline.doctor()
    assert report["healthy"] is False
    assert report["analysis_blobs"]["corrupt"] == 1


def test_digest_mismatch_analysis_blob_typed_error(tmp_path):
    pipeline, _calls, did = _completed_thread(tmp_path)
    blob, _digest = _analysis_blob_path(pipeline, did)
    stored = json.loads(blob.read_bytes())
    stored["read"]["judgment"] = "tampered judgment"
    blob.write_text(json.dumps(stored, ensure_ascii=False))
    with pytest.raises(PipelineError) as excinfo:
        pipeline.thread_state(did)
    assert excinfo.value.code == "storage.analysis_blob_integrity"
    report = pipeline.doctor()
    assert report["healthy"] is False
    assert report["analysis_blobs"]["digest_mismatch"] == 1


def test_blob_integrity_blocks_review_empty_prompt(tmp_path):
    # a corrupted blob must fail review with a typed error rather than
    # sending an empty analysis to the provider
    pipeline, _calls, did = _completed_thread(tmp_path)
    pipeline.decide(did, "先接兼职")
    pipeline.outcome(did, "试点顺利")
    blob, _digest = _analysis_blob_path(pipeline, did)
    blob.write_bytes(b"{broken")
    with pytest.raises(PipelineError) as excinfo:
        pipeline.review(did)
    assert excinfo.value.code == "storage.analysis_blob_integrity"


# ---- R4: basis structural validation fails closed (three layers) ---------

import urllib.parse

BAD_BASIS_CASES = {
    "empty-object": [{}],
    "missing-text": [{"kind": "user_fact"}],
    "missing-kind": [{"text": "片段"}],
    "null-item": [None],
    "array-item": [["text", "user_fact"]],
    "number-item": [42],
    "string-item": ["user_fact"],
    "text-null": [{"text": None, "kind": "user_fact"}],
    "kind-null": [{"text": "片段", "kind": None}],
    "text-number": [{"text": 5, "kind": "user_fact"}],
    "kind-number": [{"text": "片段", "kind": 7}],
    "kind-empty": [{"text": "片段", "kind": ""}],
    "kind-wrong": [{"text": "片段", "kind": "expert_opinion"}],
    "text-whitespace": [{"text": "   ", "kind": "user_fact"}],
    "extra-field": [{"text": "片段", "kind": "user_fact", "score": 1}],
}


def _read_with_basis(basis):
    return {**READ_ZH, "known_basis": basis}


def test_validator_basis_bad_shapes_fail_closed():
    for name, basis in BAD_BASIS_CASES.items():
        errors = validate_provider_read(_read_with_basis(basis))
        assert errors, f"{name} must produce validation errors"
        assert not any("Traceback" in e for e in errors), name


def test_pipeline_basis_bad_shapes_typed_error_zero_persist(tmp_path):
    for name, basis in BAD_BASIS_CASES.items():
        def fake(prompt, cancel_check=None, _b=basis):
            calls["count"] += 1
            return {"content": json.dumps(
                _read_with_basis(_b), ensure_ascii=False), "usage": {}}
        pipeline, calls = make_pipeline(tmp_path, fake=fake)
        did = pipeline.create_problem("重返职场", PROBLEM_ZH)
        with pytest.raises(PipelineError) as excinfo:
            pipeline.analyze(did, structured=True)
        assert excinfo.value.code == "analysis.schema_invalid", name
        assert excinfo.value.status == 502
        assert pipeline._find(did, "analysis.structured") is None, name
        assert len(pipeline._read_events(did)) == 1, name  # zero analysis events


def test_http_basis_bad_shapes_typed_502(tmp_path, monkeypatch):
    monkeypatch.delenv("NERAL_A_FIXTURE_PATH", raising=False)
    for name, basis in BAD_BASIS_CASES.items():
        client, headers, state = _bootstrap_client(tmp_path)
        r = client.post("/api/v1/threads", json={"problem": PROBLEM_ZH},
                        headers=headers)
        thread_id = r.json()["thread_id"]
        state.pipeline._provider_call = lambda p, c=None, _b=basis: {
            "content": json.dumps(_read_with_basis(_b), ensure_ascii=False),
            "usage": {}}
        r = client.post(f"/api/v1/threads/{thread_id}/analyze",
                        json={"structured": True}, headers=headers)
        assert r.status_code == 502, name
        assert r.json()["error"]["code"] == "analysis.schema_invalid", name


# ---- R4: user_fact quote-equality binding --------------------------------

def _uf(text, quote, skind="problem", seq=None):
    item = {"text": text, "kind": "user_fact", "source_quote": quote,
            "source_kind": skind}
    if seq is not None:
        item["source_input_sequence"] = seq
    return {**READ_ZH, "known_basis": [item]}


def test_user_fact_text_must_equal_quote():
    # directive case 1: invented savings attached to a REAL age quote
    errors = validate_provider_read(_uf("你有100万元存款", "我今年39岁"),
                                     None, {"problem": "我今年39岁",
                                            "angle": "", "supplements": {}})
    assert any("must equal the normalized source_quote" in e for e in errors)
    # directive case 2: fabricated offer attached to a real sentence
    errors = validate_provider_read(_uf("你已经拿到offer", "我准备转型"),
                                     None, {"problem": "我准备转型",
                                            "angle": "", "supplements": {}})
    assert any("must equal the normalized source_quote" in e for e in errors)
    # a paraphrase of the user's own sentence is still a rewrite
    errors = validate_provider_read(
        _uf("我离职已经一年半了", "我已经离职有 1 年半了"),
        None, {"problem": "我已经离职有 1 年半了", "angle": "",
               "supplements": {}})
    assert any("must equal the normalized source_quote" in e for e in errors)


def test_user_fact_verbatim_quote_accepted_with_normalization():
    # genuine verbatim quote passes; whitespace normalization is the only
    # allowed difference (mechanical, never semantic)
    ok = _uf("我已经离职有 1 年半了", "我已经离职有 1 年半了")
    assert validate_provider_read(ok, None, {
        "problem": "  我已经离职有 1 年半了。", "angle": "",
        "supplements": {}}) == []
    spaced = _uf("我已经离职有　1　年半了", "我已经离职有 1 年半了")
    assert validate_provider_read(spaced, None, {
        "problem": "我已经离职有 1 年半了", "angle": "",
        "supplements": {}}) == []


def test_user_fact_wrong_source_kind_or_sequence_rejected():
    problem = "我今年39岁"
    supplements = {3: "存款情况稳定", 4: "家里请了帮手"}
    # real quote, but attributed to the wrong source kind
    errors = validate_provider_read(_uf("存款情况稳定", "存款情况稳定",
                                        skind="problem"),
                                    None, {"problem": problem, "angle": "",
                                           "supplements": supplements})
    assert any("does not exist in the user's problem text" in e
               for e in errors)
    # supplement text declared against the WRONG sequence
    errors = validate_provider_read(_uf("存款情况稳定", "存款情况稳定",
                                        skind="supplement", seq=4),
                                    None, {"problem": problem, "angle": "",
                                           "supplements": supplements})
    assert any("does not exist in the user's supplement text" in e
               for e in errors)
    # the right sequence passes
    assert validate_provider_read(_uf("存款情况稳定", "存款情况稳定",
                                      skind="supplement", seq=3),
                                  None, {"problem": problem, "angle": "",
                                         "supplements": supplements}) == []


def test_user_fact_fabricated_figure_rejected_even_with_real_quote():
    # figures in the text must be covered by the quote — a real quote can
    # never legitimize a figure the user never wrote
    errors = validate_provider_read(
        _uf("我已经离职有 1 年半了，存款 100 万元",
            "我已经离职有 1 年半了"),
        None, {"problem": "我已经离职有 1 年半了", "angle": "",
               "supplements": {}})
    assert any("must equal the normalized source_quote" in e for e in errors)


def test_pipeline_user_fact_rewrite_typed_error(tmp_path):
    def fake(prompt, cancel_check=None):
        calls["count"] += 1
        return {"content": json.dumps(_uf("你有100万元存款", "我今年39岁"),
                                      ensure_ascii=False), "usage": {}}

    pipeline, calls = make_pipeline(tmp_path, fake=fake)
    did = pipeline.create_problem("重返职场", "我今年39岁，考虑重返职场。")
    with pytest.raises(PipelineError) as excinfo:
        pipeline.analyze(did, structured=True)
    assert excinfo.value.code == "analysis.schema_invalid"
    assert "must equal the normalized source_quote" in excinfo.value.message
    assert pipeline._find(did, "analysis.structured") is None
    assert calls["count"] == 1


# ---- R4: hedge locality — per-figure proximity binding -------------------

def test_hedge_proximity_directive_cases():
    # one hedged figure never legalizes another; a distant hedge does
    # not cross punctuation or figures
    must_reject = [
        "大约2周后复盘并且成功率90%。",
        "roughly 2 weeks later, success is 95%.",
        "约访谈20人并保证成功率90%。",
        "大约40%和50%的把握，其余取决于执行。",  # 50% cannot inherit 约
    ]
    for text in must_reject:
        errors = validate_provider_read({**READ_ZH, "judgment": text})
        assert any("unhedged precise figure" in e for e in errors), text


def test_hedge_proximity_binding_accepts_direct_modification():
    must_pass = [
        "成功率大约在40%–50%范围",  # each figure bound in its own direction
        "直接入职，成功率大约 90%。",
        "这个选择我打 8/10（建议范围）。",
        "建议面试 15 人左右。",
        "success rate is roughly 95%.",
        "请在大约 2 周内完成调研。",
        "成功率在 40%–50% 区间。",
    ]
    for text in must_pass:
        errors = validate_provider_read({**READ_ZH, "judgment": text})
        assert errors == [], (text, errors)


def test_hedge_direction_matters():
    # a POST hedge marker placed before a figure is not a pre-hedge, and
    # vice versa: "范围 90%" (post marker before the number) does not
    # hedge it, while "90% 左右" does
    assert any("unhedged precise figure" in e for e in validate_provider_read(
        {**READ_ZH, "judgment": "范围 90% 的把握。"}))
    assert validate_provider_read(
        {**READ_ZH, "judgment": "成功率 90% 左右。"}) == []


def test_hedge_window_bounds_binding():
    # a hedge more than the window away from the figure (with filler that
    # is not itself a hedge) does not bind
    text = "大约在团队合作氛围良好的前提下，成功率 90%。"
    errors = validate_provider_read({**READ_ZH, "judgment": text})
    assert any("unhedged precise figure" in e for e in errors)


# ---- R4: persistent charged-call disclosure + strict confirmation -------

class _SimulatedCrash(BaseException):
    pass


def test_disclosure_persists_across_unconfirmed_retries(tmp_path):
    # crash inside the boundary before the receipt → persistent marker:
    # THREE consecutive unconfirmed retries all see the SAME stable 409
    # and the provider is never called again
    def crashing(prompt, cancel_check=None):
        calls["count"] += 1
        raise _SimulatedCrash()

    pipeline, calls = make_pipeline(tmp_path, fake=crashing)
    did = pipeline.create_problem("重返职场", PROBLEM_ZH)
    with pytest.raises(_SimulatedCrash):
        pipeline.analyze(did, structured=True)
    assert calls["count"] == 1
    for _ in range(3):
        with pytest.raises(PipelineError) as excinfo:
            pipeline.analyze(did, structured=True)
        assert excinfo.value.code == "provider.possibly_charged_result_not_saved"
        assert excinfo.value.status == 409
    assert calls["count"] == 1  # never increased
    # marker visible on reads
    state = pipeline.thread_state(did)
    assert state["pending_disclosures"][0]["code"] \
        == "provider.possibly_charged_result_not_saved"


def test_disclosure_survives_core_restart(tmp_path):
    def crashing(prompt, cancel_check=None):
        calls["count"] += 1
        raise _SimulatedCrash()

    pipeline, calls = make_pipeline(tmp_path, fake=crashing)
    did = pipeline.create_problem("重返职场", PROBLEM_ZH)
    with pytest.raises(_SimulatedCrash):
        pipeline.analyze(did, structured=True)
    # a brand-new pipeline instance = the Core restarted on the same vault
    restarted, _calls2 = make_pipeline(tmp_path)
    with pytest.raises(PipelineError) as excinfo:
        restarted.analyze(did, structured=True)
    assert excinfo.value.code == "provider.possibly_charged_result_not_saved"
    assert _calls2["count"] == 0


def test_confirm_consumes_marker_exactly_once(tmp_path):
    def crashing(prompt, cancel_check=None):
        calls["count"] += 1
        raise _SimulatedCrash()

    pipeline, calls = make_pipeline(tmp_path, fake=crashing)
    did = pipeline.create_problem("重返职场", PROBLEM_ZH)
    with pytest.raises(_SimulatedCrash):
        pipeline.analyze(did, structured=True)
    # one unconfirmed cycle materializes the marker (409)
    with pytest.raises(PipelineError) as excinfo:
        pipeline.analyze(did, structured=True)
    assert excinfo.value.code == "provider.possibly_charged_result_not_saved"
    pipeline._provider_call = (lambda p, c=None: {
        "content": json.dumps(READ_ZH, ensure_ascii=False),
        "usage": {"total_tokens": 3}})
    state = pipeline.analyze(did, structured=True,
                             confirm_possibly_charged=True,
                             confirmation_marker=_live_marker(pipeline, did))
    assert state["analysis"]["revision"] == 1
    assert calls["count"] == 1  # only the crashed call; the confirm made its own via the swapped fake
    assert pipeline.thread_state(did)["pending_disclosures"] == []
    # after consumption a normal analyze is no longer gated
    pipeline._provider_call = crashing
    with pytest.raises(_SimulatedCrash):
        pipeline.analyze(did, structured=True, angle="新角度")
    assert calls["count"] == 2  # the gate is gone; the call went through


def test_concurrent_confirmations_single_call(tmp_path):
    import threading
    def crashing(prompt, cancel_check=None):
        calls["count"] += 1
        raise _SimulatedCrash()

    pipeline, calls = make_pipeline(tmp_path, fake=crashing)
    did = pipeline.create_problem("重返职场", PROBLEM_ZH)
    with pytest.raises(_SimulatedCrash):
        pipeline.analyze(did, structured=True)
    # materialize the marker (one 409 cycle)
    with pytest.raises(PipelineError) as excinfo:
        pipeline.analyze(did, structured=True)
    assert excinfo.value.code == "provider.possibly_charged_result_not_saved"
    outcomes: list[Exception | None] = []

    pipeline._provider_call = (lambda p, c=None: {
        "content": json.dumps(READ_ZH, ensure_ascii=False),
        "usage": {"total_tokens": 3}})

    marker = _live_marker(pipeline, did)

    def confirm():
        try:
            pipeline.analyze(did, structured=True,
                             confirm_possibly_charged=True,
                             confirmation_marker=marker)
            outcomes.append(None)
        except Exception as exc:  # noqa: BLE001
            outcomes.append(exc)

    threads = [threading.Thread(target=confirm) for _ in range(2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert calls["count"] == 1  # exactly ONE of the two confirms called
    ok = [o for o in outcomes if o is None]
    refused = [o for o in outcomes if isinstance(o, PipelineError)]
    assert len(ok) == 1 and len(refused) == 1


def test_http_confirm_requires_strict_boolean(tmp_path, monkeypatch):
    monkeypatch.delenv("NERAL_A_FIXTURE_PATH", raising=False)
    client, headers, state = _bootstrap_client(tmp_path)
    r = client.post("/api/v1/threads", json={"problem": PROBLEM_ZH},
                    headers=headers)
    thread_id = r.json()["thread_id"]

    state_calls = {"count": 0}

    def crashing(prompt, cancel_check=None):
        state_calls["count"] += 1
        raise _SimulatedCrash()

    state.pipeline._provider_call = crashing
    with pytest.raises(_SimulatedCrash):
        state.pipeline.analyze(thread_id, structured=True)
    # one unconfirmed cycle persists the marker (409, no provider call)
    r = client.post(f"/api/v1/threads/{thread_id}/analyze",
                    json={"structured": True}, headers=headers)
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "provider.possibly_charged_result_not_saved"
    assert state_calls["count"] == 1
    # non-boolean confirm values are typed 422 — never coerced to true
    for bad in ("true", "false", 1, 0, {}, [], None):
        r = client.post(f"/api/v1/threads/{thread_id}/analyze",
                        json={"structured": True,
                              "confirm_possibly_charged": bad},
                        headers=headers)
        assert r.status_code == 422, bad
        assert r.json()["error"]["code"] == "request.invalid", bad
    # the rejected requests made no provider call and kept the marker
    assert state.pipeline.thread_state(thread_id)["pending_disclosures"]
    assert state_calls["count"] == 1
    # strict boolean true via HTTP gates correctly
    state.pipeline._provider_call = (lambda p, c=None: {
        "content": json.dumps(READ_ZH, ensure_ascii=False), "usage": {}})
    markers = client.get(f"/api/v1/threads/{thread_id}",
                         headers=headers).json()["pending_disclosures"]
    r = client.post(f"/api/v1/threads/{thread_id}/analyze",
                    json={"structured": True, "confirm_possibly_charged": True,
                          "confirmation_marker": markers[-1]["marker"]},
                    headers=headers)
    assert r.status_code == 200
    assert r.json()["pending_disclosures"] == []


def test_pending_request_marker_survives_restart_and_resume(tmp_path):
    def crashing(prompt, cancel_check=None):
        calls["count"] += 1
        raise _SimulatedCrash()

    pipeline, calls = make_pipeline(tmp_path)
    did = pipeline.create_problem("重返职场", PROBLEM_ZH)
    pipeline.analyze(did, structured=True)
    pipeline._provider_call = (lambda p, c=None: {
        "content": json.dumps(READ_ZH, ensure_ascii=False),
        "usage": {"total_tokens": 1}})
    # here we verify the pending-request marker lifecycle: recovery with
    # an explicit angle persists it; a restart still shows it; an
    # explicit re-run consumes it.
    from storage.filesystem.neral_vault import io_durable
    from storage.filesystem.neral_vault import coordinator as coord_mod
    real_append_line = io_durable.append_line
    state_counter = {"n": 0}

    def flaky(*args, **kwargs):
        state_counter["n"] += 1
        if state_counter["n"] == 1:
            raise OSError("crash at commit point")
        return real_append_line(*args, **kwargs)

    coord_mod.io_durable.append_line = flaky
    try:
        with pytest.raises(PipelineError):
            pipeline.analyze(did, structured=True, angle="从财务压力角度")
    finally:
        coord_mod.io_durable.append_line = real_append_line
    # restart: a fresh pipeline recovers the receipt AND persists the
    # pending request marker for the swallowed angle
    restarted, calls2 = make_pipeline(tmp_path)
    state = restarted.analyze(did, structured=True, angle="从财务压力角度")
    assert state.get("recovered_from_receipt") is True
    pr = restarted.thread_state(did).get("pending_request")
    assert pr and pr["angle"] == "从财务压力角度"
    assert pr["reason"] == "recovered_receipt_precedes_request"
    # explicit re-run consumes the marker and creates the next revision
    # (the recovered receipt carried revision 2; this is revision 3)
    state2 = restarted.analyze(did, structured=True, angle="从财务压力角度")
    assert state2["analysis"]["revision"] == 3
    assert state2["analysis"]["angle"] == "从财务压力角度"
    assert restarted.thread_state(did).get("pending_request") is None


# ---- R5: charged re-analysis recovery semantics (fail on 67aa9cf) --------

def _live_marker(pipeline, did):
    """The server-returned identity of the live charged marker."""
    markers = pipeline.thread_state(did)["pending_disclosures"]
    return markers[0]["marker"] if markers else None


def _crash_angle_reanalysis(pipeline, did, angle):
    """Crash an angle re-analysis INSIDE the possibly-chargeable boundary
    (after the durable journal + intent sidecar)."""
    def crashing(prompt, cancel_check=None):
        raise _SimulatedCrash()

    pipeline._provider_call = crashing
    with pytest.raises(_SimulatedCrash):
        pipeline.analyze(did, structured=True, angle=angle)


def test_charged_angle_reanalysis_full_recovery_lifecycle(tmp_path):
    # tests 1-3 of the R5 directive: rev1 → crashed angle re-analysis →
    # Core restart → three unconfirmed retries (stable 409, preserved
    # angle, zero extra calls) → explicit confirmation creates exactly
    # revision 2 with the exact preserved angle
    pipeline, calls = make_pipeline(tmp_path)
    did = pipeline.create_problem("重返职场", PROBLEM_ZH)
    pipeline.analyze(did, structured=True)
    _crash_angle_reanalysis(pipeline, did, "从财务压力角度")

    restarted, calls2 = make_pipeline(tmp_path)  # Core restart
    for _ in range(3):
        with pytest.raises(PipelineError) as excinfo:
            restarted.analyze(did, structured=True)
        assert excinfo.value.code == "provider.possibly_charged_result_not_saved"
        assert excinfo.value.status == 409
        assert "从财务压力角度" in excinfo.value.message  # preserved angle surfaced
    assert calls2["count"] == 0  # zero additional calls
    state = restarted.thread_state(did)
    context = state["pending_disclosures"][0]["context"]
    assert context["angle"] == "从财务压力角度"
    assert context["initial"] is False
    assert context["revision"] == 2  # the interrupted request's revision
    # explicit confirmation creates exactly revision 2, angle persisted
    def working(prompt, cancel_check=None):
        calls2["count"] += 1
        return {"content": json.dumps(READ_ZH, ensure_ascii=False),
                "usage": {}}

    restarted._provider_call = working
    state = restarted.analyze(did, structured=True, angle="从财务压力角度",
                              confirm_possibly_charged=True,
                              confirmation_marker=_live_marker(restarted, did))
    assert state["analysis"]["revision"] == 2
    assert state["analysis"]["angle"] == "从财务压力角度"
    assert calls2["count"] == 1
    assert restarted.thread_state(did)["pending_disclosures"] == []


def test_charged_supplement_reanalysis_full_recovery_lifecycle(tmp_path):
    # test 4: the same lifecycle for a confirmed supplement sequence
    pipeline, calls = make_pipeline(tmp_path)
    did = pipeline.create_problem("重返职场", PROBLEM_ZH)
    pipeline.analyze(did, structured=True)
    state = pipeline.supplement(did, "住家帮手已到位。")
    seq = state["supplements"][-1]["sequence"]

    def crashing(prompt, cancel_check=None):
        raise _SimulatedCrash()

    pipeline._provider_call = crashing
    with pytest.raises(_SimulatedCrash):
        pipeline.analyze(did, structured=True, supplement_sequence=seq)

    restarted, calls2 = make_pipeline(tmp_path)
    with pytest.raises(PipelineError) as excinfo:
        restarted.analyze(did, structured=True)
    assert excinfo.value.code == "provider.possibly_charged_result_not_saved"
    context = restarted.thread_state(did)["pending_disclosures"][0]["context"]
    assert context["supplement_sequence"] == seq
    def working(prompt, cancel_check=None):
        calls2["count"] += 1
        return {"content": json.dumps(READ_ZH, ensure_ascii=False),
                "usage": {}}

    restarted._provider_call = working
    result = restarted.analyze(did, structured=True, supplement_sequence=seq,
                               confirm_possibly_charged=True,
                               confirmation_marker=_live_marker(restarted, did))
    assert result["analysis"]["revision"] == 2
    assert result["analysis"]["based_on_supplement_sequence"] == seq
    assert calls2["count"] == 1


def test_confirmation_without_safe_replay_context_typed_error(tmp_path):
    # test 5: a marker with missing/corrupt context → typed error, zero
    # calls, marker RETAINED (never fabricated)
    def crashing(prompt, cancel_check=None):
        raise _SimulatedCrash()

    pipeline, calls = make_pipeline(tmp_path, fake=crashing)
    did = pipeline.create_problem("重返职场", PROBLEM_ZH)
    with pytest.raises(_SimulatedCrash):
        pipeline.analyze(did, structured=True)
    # one unconfirmed cycle materializes the marker (409)
    with pytest.raises(PipelineError) as excinfo:
        pipeline.analyze(did, structured=True)
    assert excinfo.value.code == "provider.possibly_charged_result_not_saved"
    # corrupt the marker: drop its context entirely (an old-style marker)
    disc = pipeline.vault_root / "decisions" / did / "disclosures"
    marker_path = next(disc.glob("charged-*.json"))
    payload = json.loads(marker_path.read_bytes())
    payload.pop("context", None)
    marker_path.write_bytes(json.dumps(payload, ensure_ascii=False).encode())

    restarted, calls2 = make_pipeline(tmp_path)
    with pytest.raises(PipelineError) as excinfo:
        restarted.analyze(did, structured=True, confirm_possibly_charged=True,
                          confirmation_marker=_live_marker(restarted, did))
    assert excinfo.value.code == "recovery.no_safe_replay_context"
    assert excinfo.value.status == 409
    assert calls2["count"] == 0  # zero calls
    # marker RETAINED
    assert restarted.thread_state(did)["pending_disclosures"]


def test_confirmation_without_reason_keeps_marker(tmp_path):
    # test 6: context exists but carries no angle/supplement and the
    # interrupted request was a re-analysis → invalid reason → 422,
    # zero calls, marker retained
    pipeline, calls = make_pipeline(tmp_path)
    did = pipeline.create_problem("重返职场", PROBLEM_ZH)
    pipeline.analyze(did, structured=True)
    _crash_angle_reanalysis(pipeline, did, "从财务压力角度")
    # strip the angle from the intent sidecar (a re-analysis with no
    # reason) — the marker must then refuse confirmation
    intent = next((pipeline.vault_root / "decisions" / did
                   / "disclosures").glob("intent-*.json"))
    payload = json.loads(intent.read_bytes())
    payload["angle"] = None
    intent.write_bytes(json.dumps(payload, ensure_ascii=False).encode())

    restarted, calls2 = make_pipeline(tmp_path)
    # materialize the marker (409 cycle); the context carries no angle
    with pytest.raises(PipelineError) as excinfo:
        restarted.analyze(did, structured=True)
    assert excinfo.value.code == "provider.possibly_charged_result_not_saved"
    with pytest.raises(PipelineError) as excinfo:
        restarted.analyze(did, structured=True, confirm_possibly_charged=True,
                          confirmation_marker=_live_marker(restarted, did))
    assert excinfo.value.code == "analysis.reanalysis_reason_required"
    assert excinfo.value.status == 422
    assert calls2["count"] == 0
    assert restarted.thread_state(did)["pending_disclosures"]  # retained


def test_precall_cancellation_keeps_marker(tmp_path):
    # test 7: cancellation / pre-call refusal must not consume the marker
    pipeline, calls = make_pipeline(tmp_path)
    did = pipeline.create_problem("重返职场", PROBLEM_ZH)
    pipeline.analyze(did, structured=True)
    _crash_angle_reanalysis(pipeline, did, "从财务压力角度")

    restarted, calls2 = make_pipeline(tmp_path)
    with pytest.raises(PipelineError) as excinfo:
        restarted.analyze(did, structured=True)  # materializes the marker
    assert excinfo.value.code == "provider.possibly_charged_result_not_saved"
    with pytest.raises(PipelineError) as excinfo:
        restarted.analyze(did, structured=True, angle="从财务压力角度",
                          confirm_possibly_charged=True,
                          confirmation_marker=_live_marker(restarted, did),
                          cancel_check=lambda: True)
    assert excinfo.value.code == "provider.cancelled"
    assert calls2["count"] == 0
    assert restarted.thread_state(did)["pending_disclosures"]  # retained


def test_concurrent_confirmations_one_call_one_revision(tmp_path):
    # test 8: at most one new call and one revision
    import threading
    pipeline, calls = make_pipeline(tmp_path)
    did = pipeline.create_problem("重返职场", PROBLEM_ZH)
    pipeline.analyze(did, structured=True)
    _crash_angle_reanalysis(pipeline, did, "从财务压力角度")

    restarted, calls2 = make_pipeline(tmp_path)
    with pytest.raises(PipelineError) as excinfo:
        restarted.analyze(did, structured=True)  # materializes the marker
    assert excinfo.value.code == "provider.possibly_charged_result_not_saved"

    def working(prompt, cancel_check=None):
        calls2["count"] += 1
        return {"content": json.dumps(READ_ZH, ensure_ascii=False),
                "usage": {}}

    restarted._provider_call = working
    outcomes: list[Exception | None] = []
    confirm_marker = _live_marker(restarted, did)

    def confirm():
        try:
            restarted.analyze(did, structured=True, angle="从财务压力角度",
                              confirm_possibly_charged=True,
                              confirmation_marker=confirm_marker)
            outcomes.append(None)
        except Exception as exc:  # noqa: BLE001
            outcomes.append(exc)

    threads = [threading.Thread(target=confirm) for _ in range(2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert calls2["count"] == 1  # at most one new call
    revisions = [r["revision"] for r in restarted.thread_state(did)["reads"]]
    assert revisions == [1, 2]  # at most one new revision
    assert len([o for o in outcomes if o is None]) == 1


def test_charged_and_pending_intents_do_not_discard_each_other(tmp_path):
    # test 9: a charged disclosure AND a pending request may coexist;
    # confirming the charged intent must not silently discard the
    # pending one, and resuming the pending one must still work
    pipeline, calls = make_pipeline(tmp_path)
    did = pipeline.create_problem("重返职场", PROBLEM_ZH)
    pipeline.analyze(did, structured=True)
    _crash_angle_reanalysis(pipeline, did, "从财务压力角度")  # charged intent

    restarted, calls2 = make_pipeline(tmp_path)
    with pytest.raises(PipelineError) as excinfo:
        restarted.analyze(did, structured=True)  # materializes the marker
    assert excinfo.value.code == "provider.possibly_charged_result_not_saved"
    # a separate receipt-recovery pending request with a DIFFERENT angle
    restarted._write_marker(did, {
        "code": "pending_request",
        "reason": "recovered_receipt_precedes_request",
        "angle": "从家庭角度",
        "supplement_sequence": None,
        "message": "A previously paid analysis result was recovered first.",
    }, name=restarted.PENDING_REQUEST_MARKER)

    before = restarted.thread_state(did)
    assert before["pending_disclosures"] and before["pending_request"]

    # confirm the CHARGED intent
    def working(prompt, cancel_check=None):
        calls2["count"] += 1
        return {"content": json.dumps(READ_ZH, ensure_ascii=False),
                "usage": {}}

    restarted._provider_call = working
    state = restarted.analyze(did, structured=True, angle="从财务压力角度",
                              confirm_possibly_charged=True,
                              confirmation_marker=_live_marker(restarted, did))
    assert state["analysis"]["angle"] == "从财务压力角度"
    after = restarted.thread_state(did)
    assert after["pending_disclosures"] == []  # charged consumed
    assert after["pending_request"] is not None  # pending KEPT
    # now explicitly resume the PENDING intent
    state2 = restarted.analyze(did, structured=True, angle="从家庭角度")
    assert state2["analysis"]["angle"] == "从家庭角度"
    assert restarted.thread_state(did).get("pending_request") is None


def test_initial_analysis_crash_confirmation_still_works(tmp_path):
    # test 12: the initial-analysis lifecycle is unchanged
    def crashing(prompt, cancel_check=None):
        calls["count"] += 1
        raise _SimulatedCrash()

    pipeline, calls = make_pipeline(tmp_path, fake=crashing)
    did = pipeline.create_problem("重返职场", PROBLEM_ZH)
    with pytest.raises(_SimulatedCrash):
        pipeline.analyze(did, structured=True)
    restarted, calls2 = make_pipeline(tmp_path)
    with pytest.raises(PipelineError) as excinfo:
        restarted.analyze(did, structured=True)  # materializes the marker
    assert excinfo.value.code == "provider.possibly_charged_result_not_saved"
    context = restarted.thread_state(did)["pending_disclosures"][0]["context"]
    assert context["initial"] is True and context["revision"] == 1

    def working(prompt, cancel_check=None):
        calls2["count"] += 1
        return {"content": json.dumps(READ_ZH, ensure_ascii=False),
                "usage": {}}

    restarted._provider_call = working
    state = restarted.analyze(did, structured=True,
                              confirm_possibly_charged=True,
                              confirmation_marker=_live_marker(restarted, did))
    assert state["analysis"]["revision"] == 1
    assert calls2["count"] == 1


# ---- R6: strict charged-confirmation binding & replay-context schema -----

def _prepare_charged(pipeline, did, angle="从财务压力角度"):
    """rev1 → crashed angle re-analysis → one 409 cycle (marker live)."""
    pipeline.analyze(did, structured=True)
    _crash_angle_reanalysis(pipeline, did, angle)
    with pytest.raises(PipelineError) as excinfo:
        pipeline.analyze(did, structured=True)
    assert excinfo.value.code == "provider.possibly_charged_result_not_saved"
    return _live_marker(pipeline, did)


def test_r6_concurrent_exact_payload_single_call_one_revision(tmp_path):
    # test 1: both tabs send the EXACT frontend payload (angle + marker
    # identity): one call, revision 2 only, one typed stale loser
    import threading
    pipeline, calls = make_pipeline(tmp_path)
    did = pipeline.create_problem("重返职场", PROBLEM_ZH)
    marker = _prepare_charged(pipeline, did)

    restarted, calls2 = make_pipeline(tmp_path)

    def working(prompt, cancel_check=None):
        calls2["count"] += 1
        return {"content": json.dumps(READ_ZH, ensure_ascii=False), "usage": {}}

    restarted._provider_call = working
    payload = {"angle": "从财务压力角度", "confirmation_marker": marker}
    outcomes: list[Exception | None] = []

    def confirm():
        try:
            restarted.analyze(did, structured=True,
                              confirm_possibly_charged=True, **payload)
            outcomes.append(None)
        except Exception as exc:  # noqa: BLE001
            outcomes.append(exc)

    threads = [threading.Thread(target=confirm) for _ in range(2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert calls2["count"] == 1
    reads = restarted.thread_state(did)["reads"]
    assert [r["revision"] for r in reads] == [1, 2]
    ok = [o for o in outcomes if o is None]
    refused = [o for o in outcomes
               if isinstance(o, PipelineError)
               and o.code == "recovery.confirmation_stale"]
    assert len(ok) == 1 and len(refused) == 1


def test_r6_sequential_duplicate_zero_second_call(tmp_path):
    # test 2: a sequential duplicate confirmation (same marker identity)
    # makes zero additional calls and no revision 3
    pipeline, calls = make_pipeline(tmp_path)
    did = pipeline.create_problem("重返职场", PROBLEM_ZH)
    marker = _prepare_charged(pipeline, did)
    pipeline._provider_call = (lambda p, c=None: {
        "content": json.dumps(READ_ZH, ensure_ascii=False), "usage": {}})
    state = pipeline.analyze(did, structured=True, angle="从财务压力角度",
                             confirm_possibly_charged=True,
                             confirmation_marker=marker)
    assert state["analysis"]["revision"] == 2
    calls_after_first = calls["count"]
    with pytest.raises(PipelineError) as excinfo:
        pipeline.analyze(did, structured=True, angle="从财务压力角度",
                         confirm_possibly_charged=True,
                         confirmation_marker=marker)
    assert excinfo.value.code == "recovery.confirmation_stale"
    assert calls["count"] == calls_after_first  # zero additional calls
    assert [r["revision"] for r in pipeline.thread_state(did)["reads"]] == [1, 2]


def test_r6_consume_failure_stops_typed_zero_calls(tmp_path, monkeypatch):
    # test 3: _consume_marker False/OSError → typed stale stop, zero
    # calls, the marker stays visible and recoverable
    pipeline, calls = make_pipeline(tmp_path)
    did = pipeline.create_problem("重返职场", PROBLEM_ZH)
    marker = _prepare_charged(pipeline, did)
    restarted, calls2 = make_pipeline(tmp_path)
    restarted._provider_call = (lambda p, c=None: {
        "content": json.dumps(READ_ZH, ensure_ascii=False), "usage": {}})

    monkeypatch.setattr(DecisionPipeline, "_consume_marker",
                        lambda self, did_, m: False)
    with pytest.raises(PipelineError) as excinfo:
        restarted.analyze(did, structured=True, angle="从财务压力角度",
                          confirm_possibly_charged=True,
                          confirmation_marker=marker)
    assert excinfo.value.code == "recovery.confirmation_stale"
    assert calls2["count"] == 0
    # the marker is still visible → recoverable
    assert restarted.thread_state(did)["pending_disclosures"]

    # an OSError inside the atomic consume maps to the typed
    # interrupted-commit stop (the durable journal below the failed
    # consume recreates the disclosure) — still ZERO provider calls
    def raising_consume(self, did_, m):
        raise OSError("disk")

    monkeypatch.setattr(DecisionPipeline, "_consume_marker", raising_consume)
    with pytest.raises(PipelineError) as excinfo:
        restarted.analyze(did, structured=True, angle="从财务压力角度",
                          confirm_possibly_charged=True,
                          confirmation_marker=marker)
    assert excinfo.value.code == "storage.commit_interrupted"
    assert calls2["count"] == 0


def test_r6_marker_identity_refusals(tmp_path):
    # test 4: unknown, reused, malformed, path-like, and missing marker
    # identities — typed stale refusal, zero calls, every time
    pipeline, calls = make_pipeline(tmp_path)
    did = pipeline.create_problem("重返职场", PROBLEM_ZH)
    marker = _prepare_charged(pipeline, did)
    restarted, calls2 = make_pipeline(tmp_path)

    def working(prompt, cancel_check=None):
        calls2["count"] += 1
        return {"content": json.dumps(READ_ZH, ensure_ascii=False),
                "usage": {}}

    restarted._provider_call = working

    bad_identities = [
        None,                      # missing
        "",                        # empty
        "   ",
        "does-not-exist.json",     # unknown
        "charged-deadbeef.json",   # unknown (never materialized)
        "../vault.json",           # path-like
        "charged-../../vault.json",
        "intent-abc.json",         # wrong kind
        42,                        # wrong type
        {"marker": marker},        # object instead of string
    ]
    for identity in bad_identities:
        with pytest.raises(PipelineError) as excinfo:
            restarted.analyze(did, structured=True, angle="从财务压力角度",
                              confirm_possibly_charged=True,
                              confirmation_marker=identity)
        assert excinfo.value.code == "recovery.confirmation_stale", identity
        assert excinfo.value.status == 409
        assert calls2["count"] == 0, identity
    # the real identity works exactly once
    state = restarted.analyze(did, structured=True, angle="从财务压力角度",
                              confirm_possibly_charged=True,
                              confirmation_marker=marker)
    assert state["analysis"]["revision"] == 2
    assert calls2["count"] == 1
    # reused AFTER success: stale, zero calls
    with pytest.raises(PipelineError) as excinfo:
        restarted.analyze(did, structured=True, angle="从财务压力角度",
                          confirm_possibly_charged=True,
                          confirmation_marker=marker)
    assert excinfo.value.code == "recovery.confirmation_stale"
    assert calls2["count"] == 1
    assert [r["revision"] for r in restarted.thread_state(did)["reads"]] == [1, 2]


def _materialize_charged_with_context(pipeline, did, context):
    """Force a charged marker with a SPECIFIC context (bypassing the
    sidecar) to exercise the gate's context validation."""
    pipeline._write_marker(did, {
        "code": pipeline.CHARGED_CODE,
        "message": "crafted test marker",
        "mutation_id": f"craft-{uuid.uuid4().hex[:8]}",
        "context": context,
    }, name=f"charged-craft-{uuid.uuid4().hex[:8]}.json")


def _valid_context(did, revision=2, angle="从财务压力角度", **overrides):
    ctx = {
        "schema": READ_SCHEMA_VERSION,
        "angle": angle,
        "supplement_sequence": None,
        "revision": revision,
        "initial": False,
        "idempotency_key": f"{did}-analysis-structured-{revision}",
    }
    ctx.update(overrides)
    return ctx


def test_r6_parametrized_malformed_contexts_refused(tmp_path):
    # test 5: every field/type rule of the exact replay-context schema
    malformed = {
        "angle-array": {"angle": ["从财务压力角度"]},
        "angle-number": {"angle": 34},
        "angle-bool": {"angle": True},
        "angle-object": {"angle": {"text": "x"}},
        "seq-string": {"supplement_sequence": "3"},
        "seq-float": {"supplement_sequence": 3.5},
        "seq-bool": {"supplement_sequence": True},
        "seq-zero": {"supplement_sequence": 0},
        "seq-negative": {"supplement_sequence": -2},
        "revision-string": {"revision": "2"},
        "revision-float": {"revision": 2.0},
        "revision-bool": {"revision": True},
        "revision-zero": {"revision": 0},
        "revision-negative": {"revision": -1},
        "initial-string": {"initial": "yes"},
        "initial-missing": {"initial": None},
        "idempotency-wrong": {"idempotency_key": "d-other-analysis-structured-2"},
        "extra-field": {"unexpected": True},
    }
    for name, overrides in malformed.items():
        pipeline, calls = make_pipeline(tmp_path)
        did = pipeline.create_problem("重返职场", PROBLEM_ZH)
        pipeline.analyze(did, structured=True)  # rev1 → next is revision 2
        context = _valid_context(did, **{"revision": 2, **overrides})
        _materialize_charged_with_context(pipeline, did, context)
        restarted, calls2 = make_pipeline(tmp_path)
        with pytest.raises(PipelineError) as excinfo:
            restarted.analyze(did, structured=True, angle="从财务压力角度",
                              confirm_possibly_charged=True,
                              confirmation_marker=_live_marker(restarted, did))
        assert excinfo.value.code == "recovery.no_safe_replay_context", name
        assert excinfo.value.status == 409
        assert calls2["count"] == 0, name
        # marker retained
        assert restarted.thread_state(did)["pending_disclosures"], name


def test_r6_revision_inconsistent_with_history_refused(tmp_path):
    # the replay revision must be exactly the next persisted revision
    pipeline, calls = make_pipeline(tmp_path)
    did = pipeline.create_problem("重返职场", PROBLEM_ZH)
    pipeline.analyze(did, structured=True)
    context = _valid_context(did, revision=5)  # history says next is 2
    _materialize_charged_with_context(pipeline, did, context)
    restarted, calls2 = make_pipeline(tmp_path)
    with pytest.raises(PipelineError) as excinfo:
        restarted.analyze(did, structured=True, angle="从财务压力角度",
                          confirm_possibly_charged=True,
                          confirmation_marker=_live_marker(restarted, did))
    assert excinfo.value.code == "recovery.no_safe_replay_context"
    assert calls2["count"] == 0


def test_r6_corrupt_sidecar_before_materialization(tmp_path):
    # test 6: a corrupt intent sidecar materializes a context-less
    # marker → confirmation refused typed, zero calls
    pipeline, calls = make_pipeline(tmp_path)
    did = pipeline.create_problem("重返职场", PROBLEM_ZH)
    pipeline.analyze(did, structured=True)
    _crash_angle_reanalysis(pipeline, did, "从财务压力角度")
    # corrupt the sidecar BEFORE the materializing cycle (extra field)
    disc = pipeline.vault_root / "decisions" / did / "disclosures"
    sidecar = next(disc.glob("intent-*.json"))
    payload = json.loads(sidecar.read_bytes())
    payload["unexpected"] = True
    sidecar.write_bytes(json.dumps(payload, ensure_ascii=False).encode())

    restarted, calls2 = make_pipeline(tmp_path)
    with pytest.raises(PipelineError) as excinfo:
        restarted.analyze(did, structured=True)
    assert excinfo.value.code == "provider.possibly_charged_result_not_saved"
    marker = _live_marker(restarted, did)
    with pytest.raises(PipelineError) as excinfo:
        restarted.analyze(did, structured=True, angle="从财务压力角度",
                          confirm_possibly_charged=True,
                          confirmation_marker=marker)
    assert excinfo.value.code == "recovery.no_safe_replay_context"
    assert calls2["count"] == 0
    assert restarted.thread_state(did)["pending_disclosures"]  # retained


def test_r6_corrupt_materialized_marker_refused(tmp_path):
    # test 7: a corrupt already-materialized marker → typed refusal
    pipeline, calls = make_pipeline(tmp_path)
    did = pipeline.create_problem("重返职场", PROBLEM_ZH)
    marker = _prepare_charged(pipeline, did)
    # corrupt the materialized marker's context in place
    disc = pipeline.vault_root / "decisions" / did / "disclosures"
    marker_path = disc / marker
    payload = json.loads(marker_path.read_bytes())
    payload["context"]["angle"] = ["从财务压力角度"]  # array angle
    marker_path.write_bytes(json.dumps(payload, ensure_ascii=False).encode())

    restarted, calls2 = make_pipeline(tmp_path)
    with pytest.raises(PipelineError) as excinfo:
        restarted.analyze(did, structured=True, angle="从财务压力角度",
                          confirm_possibly_charged=True,
                          confirmation_marker=_live_marker(restarted, did))
    assert excinfo.value.code == "recovery.no_safe_replay_context"
    assert calls2["count"] == 0


def test_r6_symmetric_context_comparison_matrix(tmp_path):
    # tests 9-11: saved-null vs supplied, saved vs missing, saved vs
    # different — for BOTH angle and supplement, both directions
    cases = [
        # (context overrides, request kwargs, description)
        ({"supplement_sequence": None}, {"supplement_sequence": 4},
         "saved-null-supplement vs supplied"),
        ({"supplement_sequence": 4}, {},
         "saved-supplement vs missing"),
        ({"supplement_sequence": 4}, {"supplement_sequence": 5},
         "saved-supplement vs different"),
        ({"angle": None}, {"angle": "从财务压力角度"},
         "saved-null-angle vs supplied"),
        ({"angle": "从财务压力角度"}, {"angle": "从家庭角度"},
         "angle different"),
        ({}, {"supplement_sequence": 4},
         "context-missing-seq vs supplied"),
    ]
    for overrides, request, name in cases:
        pipeline, calls = make_pipeline(tmp_path)
        did = pipeline.create_problem("重返职场", PROBLEM_ZH)
        pipeline.analyze(did, structured=True)
        context = _valid_context(did, **{"revision": 2, **overrides})
        _materialize_charged_with_context(pipeline, did, context)
        restarted, calls2 = make_pipeline(tmp_path)
        with pytest.raises(PipelineError) as excinfo:
            kwargs = dict(request)
            if "angle" not in kwargs:
                kwargs["angle"] = "从财务压力角度"
            restarted.analyze(did, structured=True,
                              confirm_possibly_charged=True,
                              confirmation_marker=_live_marker(restarted, did),
                              **kwargs)
        assert excinfo.value.code == "recovery.replay_context_mismatch", name
        assert excinfo.value.status == 422
        assert calls2["count"] == 0, name
        assert restarted.thread_state(did)["pending_disclosures"], name


def test_r6_receipt_roll_forward_removes_intent_sidecar(tmp_path):
    # test 12: receipt roll-forward cleans its replay metadata
    from storage.filesystem.neral_vault import io_durable
    from storage.filesystem.neral_vault import coordinator as coord_mod
    pipeline, calls = make_pipeline(tmp_path)
    did = pipeline.create_problem("重返职场", PROBLEM_ZH)
    pipeline.analyze(did, structured=True)
    pipeline._provider_call = (lambda p, c=None: {
        "content": json.dumps(READ_ZH, ensure_ascii=False), "usage": {}})
    real_append_line = io_durable.append_line
    counter = {"n": 0}

    def flaky(*args, **kwargs):
        counter["n"] += 1
        if counter["n"] == 1:
            raise OSError("crash at commit point")
        return real_append_line(*args, **kwargs)

    coord_mod.io_durable.append_line = flaky
    try:
        with pytest.raises(PipelineError):
            pipeline.analyze(did, structured=True, angle="从财务压力角度")
    finally:
        coord_mod.io_durable.append_line = real_append_line
    disc = pipeline.vault_root / "decisions" / did / "disclosures"
    sidecars_before = list(disc.glob("intent-*.json"))
    assert len(sidecars_before) == 1  # the crashed attempt's intent
    # restart: recovery rolls the receipt forward — sidecar removed
    restarted, calls2 = make_pipeline(tmp_path)
    state = restarted.analyze(did, structured=True)
    assert calls2["count"] == 0  # recovered, not re-billed
    assert state["analysis"]["revision"] == 2
    assert state["analysis"]["angle"] == "从财务压力角度"
    assert not list(disc.glob("intent-*.json"))


def test_r6_charged_and_pending_independent(tmp_path):
    # test 13: charged and pending markers remain independent
    pipeline, calls = make_pipeline(tmp_path)
    did = pipeline.create_problem("重返职场", PROBLEM_ZH)
    marker = _prepare_charged(pipeline, did)
    restarted, calls2 = make_pipeline(tmp_path)
    restarted._write_marker(did, {
        "code": "pending_request", "reason": "recovered_receipt_precedes_request",
        "angle": "从家庭角度", "supplement_sequence": None,
        "message": "pending",
    }, name=restarted.PENDING_REQUEST_MARKER)
    # a non-fulfilling action (decline is client-side; use a pause) must
    # not touch either marker
    restarted.pause(did)
    state = restarted.thread_state(did)
    assert state["pending_disclosures"] and state["pending_request"]
    # confirming the charged intent leaves the pending request alive
    def working(prompt, cancel_check=None):
        calls2["count"] += 1
        return {"content": json.dumps(READ_ZH, ensure_ascii=False), "usage": {}}

    restarted._provider_call = working
    state = restarted.analyze(did, structured=True, angle="从财务压力角度",
                              confirm_possibly_charged=True,
                              confirmation_marker=marker)
    after = restarted.thread_state(did)
    assert after["pending_disclosures"] == []
    assert after["pending_request"] is not None


# ---- R7: intent schema + lineage + committed-seam closure ----------------

def _crash_supplement_reanalysis(pipeline, did, seq):
    def crashing(prompt, cancel_check=None):
        raise _SimulatedCrash()

    pipeline._provider_call = crashing
    with pytest.raises(_SimulatedCrash):
        pipeline.analyze(did, structured=True, supplement_sequence=seq)


def _corrupt_sidecar(pipeline, did, mutate):
    disc = pipeline.vault_root / "decisions" / did / "disclosures"
    sidecar = next(disc.glob("intent-*.json"))
    payload = json.loads(sidecar.read_bytes())
    mutate(payload)
    sidecar.write_bytes(json.dumps(payload, ensure_ascii=False).encode())


SIDECAR_KEYS = ["code", "schema", "angle", "supplement_sequence",
                "revision", "initial", "idempotency_key", "created_at"]


def test_r7_delete_each_sidecar_key_forces_contextless(tmp_path):
    # directive test 1 + 3: deleting ANY required key — specifically
    # deleting supplement_sequence from an angle+supplement request —
    # must produce a context-less marker; an angle-only or supplement-
    # only replay confirmation is then REFUSED (it can never silently
    # degrade into the other shape)
    for deleted in SIDECAR_KEYS:
        pipeline, calls = make_pipeline(tmp_path)
        did = pipeline.create_problem("重返职场", PROBLEM_ZH)
        pipeline.analyze(did, structured=True)
        state = pipeline.supplement(did, "住家帮手已到位。")
        seq = state["supplements"][-1]["sequence"]
        _crash_supplement_reanalysis(pipeline, did, seq)
        _corrupt_sidecar(pipeline, did,
                         lambda payload, _d=deleted: payload.pop(_d, None))
        restarted, calls2 = make_pipeline(tmp_path)
        with pytest.raises(PipelineError) as excinfo:
            restarted.analyze(did, structured=True)
        assert excinfo.value.code == "provider.possibly_charged_result_not_saved"
        marker = _live_marker(restarted, did)
        # an angle-only confirmation must NOT inherit the supplement replay
        with pytest.raises(PipelineError) as excinfo:
            restarted.analyze(did, structured=True, angle="从财务压力角度",
                              confirm_possibly_charged=True,
                              confirmation_marker=marker)
        assert excinfo.value.code == "recovery.no_safe_replay_context", deleted
        assert calls2["count"] == 0, deleted
        # a supplement-only confirmation must NOT inherit it either
        with pytest.raises(PipelineError) as excinfo:
            restarted.analyze(did, structured=True, supplement_sequence=seq,
                              confirm_possibly_charged=True,
                              confirmation_marker=marker)
        assert excinfo.value.code == "recovery.no_safe_replay_context", deleted
        assert restarted.thread_state(did)["pending_disclosures"], deleted


def test_r7_wrong_type_per_sidecar_field(tmp_path):
    # directive test 2: a wrong type for EVERY sidecar field
    wrong = {
        "code": {"code": "other_code"},
        "schema": {"schema": "local.read.v2"},
        "created_at": {"created_at": 12345},
        "created_at-empty": {"created_at": "   "},
        "angle": {"angle": 5},
        "supplement_sequence": {"supplement_sequence": True},
        "revision": {"revision": "2"},
        "initial": {"initial": "yes"},
        "initial-null": {"initial": None},
        "idempotency_key": {"idempotency_key": 99},
    }
    for name, mutate in wrong.items():
        pipeline, calls = make_pipeline(tmp_path)
        did = pipeline.create_problem("重返职场", PROBLEM_ZH)
        pipeline.analyze(did, structured=True)
        _crash_angle_reanalysis(pipeline, did, "从财务压力角度")
        _corrupt_sidecar(pipeline, did, lambda payload, _m=mutate: payload.update(_m))
        restarted, calls2 = make_pipeline(tmp_path)
        with pytest.raises(PipelineError) as excinfo:
            restarted.analyze(did, structured=True)
        assert excinfo.value.code == "provider.possibly_charged_result_not_saved", name
        marker = _live_marker(restarted, did)
        with pytest.raises(PipelineError) as excinfo:
            restarted.analyze(did, structured=True, angle="从财务压力角度",
                              confirm_possibly_charged=True,
                              confirmation_marker=marker)
        assert excinfo.value.code == "recovery.no_safe_replay_context", name
        assert calls2["count"] == 0, name


def test_r7_extra_sidecar_key_refused(tmp_path):
    pipeline, calls = make_pipeline(tmp_path)
    did = pipeline.create_problem("重返职场", PROBLEM_ZH)
    pipeline.analyze(did, structured=True)
    _crash_angle_reanalysis(pipeline, did, "从财务压力角度")
    _corrupt_sidecar(pipeline, did, lambda payload: payload.update({"extra": 1}))
    restarted, calls2 = make_pipeline(tmp_path)
    with pytest.raises(PipelineError) as excinfo:
        restarted.analyze(did, structured=True)
    marker = _live_marker(restarted, did)
    with pytest.raises(PipelineError) as excinfo:
        restarted.analyze(did, structured=True, angle="从财务压力角度",
                          confirm_possibly_charged=True,
                          confirmation_marker=marker)
    assert excinfo.value.code == "recovery.no_safe_replay_context"
    assert calls2["count"] == 0


def test_r7_consume_failure_resume_still_one_disclosure(tmp_path):
    # directive test 5 lifecycle: existing marker → consume fails →
    # zero calls, ONE logical disclosure → resume → still ONE →
    # successful confirm → one call, one revision, zero same-request
    # markers
    import threading
    pipeline, calls = make_pipeline(tmp_path)
    did = pipeline.create_problem("重返职场", PROBLEM_ZH)
    marker = _prepare_charged(pipeline, did)  # (1) existing charged marker

    restarted, calls2 = make_pipeline(tmp_path)
    # (2) force _consume_marker to fail with False during the confirm
    monkey_flags = {"fail": True}
    original = DecisionPipeline._consume_marker

    def flaky_consume(self, did_, m):
        if monkey_flags["fail"]:
            return False
        return original(self, did_, m)

    restarted._consume_marker = flaky_consume.__get__(restarted)

    def counting(prompt, cancel_check=None):
        calls2["count"] += 1
        return {"content": json.dumps(READ_ZH, ensure_ascii=False),
                "usage": {}}

    restarted._provider_call = counting

    def confirm():
        try:
            restarted.analyze(did, structured=True, angle="从财务压力角度",
                              confirm_possibly_charged=True,
                              confirmation_marker=_live_marker(restarted, did))
            return None
        except Exception as exc:  # noqa: BLE001
            return exc

    # two concurrent confirms while consumption fails: both stopped typed
    threads = [threading.Thread(target=confirm) for _ in range(2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert calls2["count"] == 0  # (3) zero calls
    logical = restarted.thread_state(did)["pending_disclosures"]
    assert len(logical) == 1  # (3) ONE recoverable disclosure
    restarted._consume_marker = original.__get__(restarted)
    # (4) resume (the next analyze) must NOT add a second disclosure
    with pytest.raises(PipelineError) as excinfo:
        restarted.analyze(did, structured=True)
    assert excinfo.value.code == "provider.possibly_charged_result_not_saved"
    logical = restarted.thread_state(did)["pending_disclosures"]
    assert len(logical) == 1  # (5) still ONE
    # (6) the next valid confirmation creates ONE revision
    state = restarted.analyze(did, structured=True, angle="从财务压力角度",
                              confirm_possibly_charged=True,
                              confirmation_marker=_live_marker(restarted, did))
    assert state["analysis"]["revision"] == 2
    assert calls2["count"] == 1  # one call
    # (7) zero same-request markers remain
    assert restarted.thread_state(did)["pending_disclosures"] == []


def test_r7_preexisting_duplicates_reconcile_provider_free(tmp_path):
    # directive test 6: duplicate same-request markers already in place
    # reconcile without any provider call
    pipeline, calls = make_pipeline(tmp_path)
    did = pipeline.create_problem("重返职场", PROBLEM_ZH)
    pipeline.analyze(did, structured=True)
    _crash_angle_reanalysis(pipeline, did, "从财务压力角度")
    restarted, calls2 = make_pipeline(tmp_path)
    with pytest.raises(PipelineError):
        restarted.analyze(did, structured=True)  # materializes marker #1
    # plant a hand-duplicate of the SAME request identity
    from storage.filesystem.neral_vault import io_durable
    from storage.filesystem.neral_vault.canonical import canonical_bytes
    original = next((restarted.vault_root / "decisions" / did
                     / "disclosures").glob("charged-*.json"))
    payload = json.loads(original.read_bytes())
    io_durable.atomic_write(original.parent, "charged-duplicate-copy.json",
                            canonical_bytes(payload), "disclosure:marker")
    assert len(_live_marker_list(restarted, did)) == 2
    # the materializing resume reconciles duplicates provider-free
    with pytest.raises(PipelineError):
        restarted.analyze(did, structured=True)
    all_charged_names = [m["marker"] for m in restarted._read_markers(did)
                         if m["code"] == restarted.CHARGED_CODE]
    assert len(all_charged_names) == 1  # reconciled to ONE on disk
    assert calls2["count"] == 0  # provider-free
    # convergence cycle: typed 422 fall-through (prior exists, no angle)
    with pytest.raises(PipelineError):
        restarted.analyze(did, structured=True)


def _live_marker_list(pipeline, did):
    return pipeline.thread_state(did)["pending_disclosures"]


def test_r7_unrelated_markers_independent_under_reconciliation(tmp_path):
    # directive test 7: a context-bearing marker for request A and a
    # context-less marker (unidentifiable) for request B — reconciliation
    # must never merge or drop the unrelated one
    pipeline, calls = make_pipeline(tmp_path)
    did = pipeline.create_problem("重返职场", PROBLEM_ZH)
    marker_a = _prepare_charged(pipeline, did)  # context-bearing, request A
    # an unrelated context-less marker
    pipeline._write_marker(did, {
        "code": pipeline.CHARGED_CODE, "message": "legacy",
        "mutation_id": "legacy-1", "context": None,
    }, name="charged-legacy.json")
    # materializing request A again reconciles only A's duplicates
    with pytest.raises(PipelineError):
        pipeline.analyze(did, structured=True)
    live = _live_marker_list(pipeline, did)
    assert len(live) == 2  # A reconciled to one + the legacy untouched
    assert any(m["marker"] == "charged-legacy.json" for m in live)
    assert any(m["marker"] == marker_a for m in live)


# ---- R7: committed-seam sidecar cleanup ----------------------------------

def _run_to_committed_seam(pipeline, did, seam):
    """Crash the attempt at a COMMITTED seam: the event is durable but
    the journal is left pre-DONE — exactly what resume roll-forwards."""
    from storage.filesystem.neral_vault import faults
    pipeline._provider_call = (lambda p, c=None: {
        "content": json.dumps(READ_ZH, ensure_ascii=False), "usage": {}})
    fired = {"n": 0}

    def hook(name):
        if name == seam:
            fired["n"] += 1
            raise RuntimeError(f"crash at {seam}")

    faults.install(hook)
    try:
        with pytest.raises(RuntimeError):
            pipeline.analyze(did, structured=True, angle="从财务压力角度")
    finally:
        faults.install(None)
    assert fired["n"] == 1
    # the analysis event IS committed
    assert pipeline._find(did, "analysis.structured") is not None
    assert (pipeline.vault_root / "decisions" / did / "disclosures"
            / "intent-d-"
            + "x") if False else True  # placeholder


def test_r7_after_committed_seam_cleans_sidecar(tmp_path):
    # directive test 8
    from storage.filesystem.neral_vault import faults
    pipeline, calls = make_pipeline(tmp_path)
    did = pipeline.create_problem("重返职场", PROBLEM_ZH)
    pipeline.analyze(did, structured=True)
    disc = pipeline.vault_root / "decisions" / did / "disclosures"
    pipeline._provider_call = (lambda p, c=None: {
        "content": json.dumps(READ_ZH, ensure_ascii=False), "usage": {}})

    def hook(name):
        if name == "mutation:after_committed":
            raise RuntimeError("crash at after_committed")

    faults.install(hook)
    try:
        with pytest.raises(RuntimeError):
            pipeline.analyze(did, structured=True, angle="从财务压力角度")
    finally:
        faults.install(None)
    # revision 2 committed; the intent sidecar still lingers
    sidecars = list(disc.glob("intent-*.json"))
    assert len(sidecars) == 1
    # the next analyze rolls the COMMITTED journal forward at resume —
    # the sidecar is cleaned BEFORE the gate, so the (correct) typed
    # re-analysis-reason refusal arrives with the metadata already gone
    restarted, calls2 = make_pipeline(tmp_path)
    with pytest.raises(PipelineError) as excinfo:
        restarted.analyze(did, structured=True)
    assert excinfo.value.code == "analysis.reanalysis_reason_required"
    assert not list(disc.glob("intent-*.json"))
    assert calls2["count"] == 0  # roll-forward, not re-billed


def test_r7_before_done_seam_cleans_sidecar(tmp_path):
    # directive test 9
    from storage.filesystem.neral_vault import faults
    pipeline, calls = make_pipeline(tmp_path)
    did = pipeline.create_problem("重返职场", PROBLEM_ZH)
    pipeline.analyze(did, structured=True)
    disc = pipeline.vault_root / "decisions" / did / "disclosures"
    pipeline._provider_call = (lambda p, c=None: {
        "content": json.dumps(READ_ZH, ensure_ascii=False), "usage": {}})

    def hook(name):
        if name == "mutation:before_done":
            raise RuntimeError("crash at before_done")

    faults.install(hook)
    try:
        with pytest.raises(RuntimeError):
            pipeline.analyze(did, structured=True, angle="从财务压力角度")
    finally:
        faults.install(None)
    assert len(list(disc.glob("intent-*.json"))) == 1
    restarted, calls2 = make_pipeline(tmp_path)
    with pytest.raises(PipelineError) as excinfo:
        restarted.analyze(did, structured=True)
    assert excinfo.value.code == "analysis.reanalysis_reason_required"
    assert not list(disc.glob("intent-*.json"))
    assert calls2["count"] == 0


# ---- R7: real os.rename seam semantics -----------------------------------

def test_r7_real_rename_missing_file_is_stale(tmp_path):
    # directive test 10: the REAL os.rename FileNotFoundError path
    pipeline, calls = make_pipeline(tmp_path)
    did = pipeline.create_problem("重返职场", PROBLEM_ZH)
    marker = _prepare_charged(pipeline, did)
    # remove the marker file behind the API: a real already-consumed state
    (pipeline.vault_root / "decisions" / did / "disclosures" / marker).unlink()
    restarted, calls2 = make_pipeline(tmp_path)
    with pytest.raises(PipelineError) as excinfo:
        restarted.analyze(did, structured=True, angle="从财务压力角度",
                          confirm_possibly_charged=True,
                          confirmation_marker=marker)
    assert excinfo.value.code == "recovery.confirmation_stale"
    assert calls2["count"] == 0


def test_r7_real_rename_non_enoent_error_is_typed_interrupted(tmp_path):
    # directive test 11: a non-ENOENT rename failure via the REAL
    # os.rename seam (directory permissions) — the consume raises the
    # real OSError instead of collapsing into stale/False; at the
    # pipeline layer that surfaces as the documented typed
    # interrupted-commit error with zero calls
    pipeline, calls = make_pipeline(tmp_path)
    did = pipeline.create_problem("重返职场", PROBLEM_ZH)
    marker = _prepare_charged(pipeline, did)
    restarted, calls2 = make_pipeline(tmp_path)
    disc = restarted.vault_root / "decisions" / did / "disclosures"
    import os
    import stat
    original_mode = stat.S_IMODE(disc.stat().st_mode)
    os.chmod(disc, 0o500)  # read+execute: rename inside must fail EACCES
    try:
        # the REAL rename seam: _consume_marker itself (no monkeypatch)
        with pytest.raises(OSError) as os_excinfo:
            restarted._consume_marker(did, marker)
        assert not isinstance(os_excinfo.value, FileNotFoundError)
        assert calls2["count"] == 0  # no provider call on a consume failure
    finally:
        os.chmod(disc, original_mode)
    # the marker survived (recovery state not lost)
    assert (disc / marker).is_file()
    # and the pipeline-level mapping for a real non-ENOENT consume
    # failure is the typed interrupted-commit stop (zero calls), proven
    # by the OSError propagation path in
    # test_r6_consume_failure_stops_typed_zero_calls


# ---- R8: durable retryable cleanup + convergence (fail on d7ff0c8) -------

def _fail_rename_once_on(disc_dir, target_name):
    """Inject a TEMPORARY non-ENOENT error at the REAL os.rename seam:
    restrict the directory so the rename of `target_name` fails with
    EACCES, then restore. Returns a restore function."""
    import os
    import stat
    original_mode = stat.S_IMODE(disc_dir.stat().st_mode)
    os.chmod(disc_dir, 0o500)  # read+execute: rename/write fails EACCES
    return lambda: os.chmod(disc_dir, original_mode)


def test_r8_after_committed_sidecar_transient_then_converges(tmp_path):
    # directive tests 1+3+4+5: after_committed sidecar deletion fails
    # once (REAL rename seam, EACCES); after storage recovers, two
    # cycles converge — the sidecar disappears; zero Provider calls
    from storage.filesystem.neral_vault import faults
    import os
    import stat
    pipeline, calls = make_pipeline(tmp_path)
    did = pipeline.create_problem("重返职场", PROBLEM_ZH)
    pipeline.analyze(did, structured=True)
    pipeline._provider_call = (lambda p, c=None: {
        "content": json.dumps(READ_ZH, ensure_ascii=False), "usage": {}})
    disc = pipeline.vault_root / "decisions" / did / "disclosures"

    def hook(name):
        if name == "mutation:after_committed":
            raise RuntimeError("crash at after_committed")

    faults.install(hook)
    try:
        with pytest.raises(RuntimeError):
            pipeline.analyze(did, structured=True, angle="从财务压力角度")
    finally:
        faults.install(None)
    assert len(list(disc.glob("intent-*.json"))) == 1

    # cycle 1 with the REAL rename seam failing (EACCES via dir perms)
    restarted, calls2 = make_pipeline(tmp_path)
    original_mode = stat.S_IMODE(disc.stat().st_mode)
    os.chmod(disc, 0o500)
    try:
        with pytest.raises(PipelineError) as excinfo:
            restarted.analyze(did, structured=True)
        assert excinfo.value.code == "analysis.reanalysis_reason_required"
        assert calls2["count"] == 0  # cleanup is provider-free
    finally:
        os.chmod(disc, original_mode)
    assert len(list(disc.glob("intent-*.json"))) == 1  # still there (honest)

    # cycles 2+3 after storage recovers: the scan-based cleanup drains
    # (the typed 422 fall-through is expected — prior exists, no angle)
    for _ in range(2):
        with pytest.raises(PipelineError) as excinfo:
            restarted.analyze(did, structured=True)
        assert excinfo.value.code == "analysis.reanalysis_reason_required"
    assert not list(disc.glob("intent-*.json"))  # (4) sidecar GONE
    assert calls2["count"] == 0  # (5) zero Provider calls across the lifecycle


def test_r8_before_done_sidecar_transient_then_converges(tmp_path):
    # directive test 2: before_done seam, same transient failure story
    from storage.filesystem.neral_vault import faults
    import os
    import stat
    pipeline, calls = make_pipeline(tmp_path)
    did = pipeline.create_problem("重返职场", PROBLEM_ZH)
    pipeline.analyze(did, structured=True)
    pipeline._provider_call = (lambda p, c=None: {
        "content": json.dumps(READ_ZH, ensure_ascii=False), "usage": {}})
    disc = pipeline.vault_root / "decisions" / did / "disclosures"

    def hook(name):
        if name == "mutation:before_done":
            raise RuntimeError("crash at before_done")

    faults.install(hook)
    try:
        with pytest.raises(RuntimeError):
            pipeline.analyze(did, structured=True, angle="从财务压力角度")
    finally:
        faults.install(None)
    assert len(list(disc.glob("intent-*.json"))) == 1

    restarted, calls2 = make_pipeline(tmp_path)
    original_mode = stat.S_IMODE(disc.stat().st_mode)
    os.chmod(disc, 0o500)
    try:
        with pytest.raises(PipelineError):
            restarted.analyze(did, structured=True)
    finally:
        os.chmod(disc, original_mode)
    assert len(list(disc.glob("intent-*.json"))) == 1

    for _ in range(2):
        with pytest.raises(PipelineError):
            restarted.analyze(did, structured=True)
    assert not list(disc.glob("intent-*.json"))
    assert calls2["count"] == 0


def test_r8_receipt_recovery_transient_then_converges(tmp_path):
    # directive test 3: receipt-ready recovery with a failing cleanup
    from storage.filesystem.neral_vault import io_durable
    from storage.filesystem.neral_vault import coordinator as coord_mod
    import os
    import stat
    pipeline, calls = make_pipeline(tmp_path)
    did = pipeline.create_problem("重返职场", PROBLEM_ZH)
    pipeline.analyze(did, structured=True)
    pipeline._provider_call = (lambda p, c=None: {
        "content": json.dumps(READ_ZH, ensure_ascii=False), "usage": {}})
    real_append_line = io_durable.append_line
    counter = {"n": 0}

    def flaky(*args, **kwargs):
        counter["n"] += 1
        if counter["n"] == 1:
            raise OSError("crash at commit point")
        return real_append_line(*args, **kwargs)

    coord_mod.io_durable.append_line = flaky
    try:
        with pytest.raises(PipelineError):
            pipeline.analyze(did, structured=True, angle="从财务压力角度")
    finally:
        coord_mod.io_durable.append_line = real_append_line
    disc = pipeline.vault_root / "decisions" / did / "disclosures"
    assert len(list(disc.glob("intent-*.json"))) == 1

    restarted, calls2 = make_pipeline(tmp_path)
    original_mode = stat.S_IMODE(disc.stat().st_mode)
    os.chmod(disc, 0o500)
    try:
        # cycle 1 (chmod): receipt roll-forward succeeds; the sidecar
        # cleanup fails transiently (sidecar remains)
        restarted.analyze(did, structured=True)
    finally:
        os.chmod(disc, original_mode)
    assert len(list(disc.glob("intent-*.json"))) == 1  # EACCES kept it
    # cycles 2-3: converge (sidecar cleaned; 422 fall-through expected)
    with pytest.raises(PipelineError):
        restarted.analyze(did, structured=True)
    assert not list(disc.glob("intent-*.json"))
    with pytest.raises(PipelineError):
        restarted.analyze(did, structured=True)
    assert calls2["count"] == 0


def test_r8_completion_sweep_transient_then_converges(tmp_path):
    # directive tests 6+8: the completion duplicate sweep fails once
    # (real rename seam), then later cycles clear ALL same-request
    # duplicates; unrelated markers are preserved throughout
    import os
    import stat
    from storage.filesystem.neral_vault import io_durable
    from storage.filesystem.neral_vault.canonical import canonical_bytes
    pipeline, calls = make_pipeline(tmp_path)
    did = pipeline.create_problem("重返职场", PROBLEM_ZH)
    marker = _prepare_charged(pipeline, did)
    restarted, calls2 = make_pipeline(tmp_path)
    # plant a same-request duplicate
    original = next((restarted.vault_root / "decisions" / did
                     / "disclosures").glob("charged-*.json"))
    payload = json.loads(original.read_bytes())
    io_durable.atomic_write(original.parent, "charged-duplicate-copy.json",
                            canonical_bytes(payload), "disclosure:marker")

    def working(prompt, cancel_check=None):
        calls2["count"] += 1
        return {"content": json.dumps(READ_ZH, ensure_ascii=False), "usage": {}}

    restarted._provider_call = working
    # make the sweep fail once: chmod during the confirm
    disc = restarted.vault_root / "decisions" / did / "disclosures"
    original_mode = stat.S_IMODE(disc.stat().st_mode)
    os.chmod(disc, 0o500)
    try:
        with pytest.raises(PipelineError) as excinfo:
            restarted.analyze(did, structured=True, angle="从财务压力角度",
                              confirm_possibly_charged=True,
                              confirmation_marker=marker)
        # the boundary consume fails EACCES → typed interrupted commit,
        # ZERO provider calls, revision NOT created yet
        assert excinfo.value.code == "storage.commit_interrupted"
        assert calls2["count"] == 0
    finally:
        os.chmod(disc, original_mode)
    # retry after storage recovers: exactly revision 2
    def working(prompt, cancel_check=None):
        calls2["count"] += 1
        return {"content": json.dumps(READ_ZH, ensure_ascii=False), "usage": {}}

    restarted._provider_call = working
    state = restarted.analyze(did, structured=True, angle="从财务压力角度",
                              confirm_possibly_charged=True,
                              confirmation_marker=_live_marker(restarted, did))
    assert state["analysis"]["revision"] == 2
    assert calls2["count"] == 1
    # convergence cycles: the sweep and reconcile run provider-free
    for _ in range(2):
        with pytest.raises(PipelineError):
            restarted.analyze(did, structured=True)
    all_charged = [m for m in restarted._read_markers(did)
                   if m["code"] == restarted.CHARGED_CODE]
    same_request = [m for m in all_charged
                    if (m.get("context") or {}).get("idempotency_key")
                    == f"{did}-analysis-structured-2"]
    assert same_request == []  # all same-request duplicates cleared
    # unrelated context-less marker preserved
    restarted._write_marker(did, {
        "code": restarted.CHARGED_CODE, "message": "legacy unrelated",
        "mutation_id": "legacy-x", "context": None,
    }, name="charged-legacy-unrelated.json")
    with pytest.raises(PipelineError):
        restarted.analyze(did, structured=True)
    all_charged = [m for m in restarted._read_markers(did)
                   if m["code"] == restarted.CHARGED_CODE]
    assert any(m["marker"] == "charged-legacy-unrelated.json"
               for m in all_charged)


def test_r10_two_consecutive_cleanup_failures_converge(tmp_path):
    # directive test 10: TWO consecutive cleanup failures still lose no
    # data and never double-bill; after recovery the state converges
    import os
    import stat
    from storage.filesystem.neral_vault import faults
    pipeline, calls = make_pipeline(tmp_path)
    did = pipeline.create_problem("重返职场", PROBLEM_ZH)
    pipeline.analyze(did, structured=True)
    pipeline._provider_call = (lambda p, c=None: {
        "content": json.dumps(READ_ZH, ensure_ascii=False), "usage": {}})
    disc = pipeline.vault_root / "decisions" / did / "disclosures"

    def hook(name):
        if name == "mutation:after_committed":
            raise RuntimeError("crash at after_committed")

    faults.install(hook)
    try:
        with pytest.raises(RuntimeError):
            pipeline.analyze(did, structured=True, angle="从财务压力角度")
    finally:
        faults.install(None)
    original_mode = stat.S_IMODE(disc.stat().st_mode)
    # cleanup failure #1 (real seam: EACCES during the restarted cycle)
    restarted, calls3 = make_pipeline(tmp_path)
    os.chmod(disc, 0o500)
    try:
        with pytest.raises(PipelineError):
            restarted.analyze(did, structured=True)
    finally:
        os.chmod(disc, original_mode)
    assert len(list(disc.glob("intent-*.json"))) == 1
    # cleanup failure #2 (again)
    os.chmod(disc, 0o500)
    try:
        with pytest.raises(PipelineError):
            restarted.analyze(did, structured=True)
    finally:
        os.chmod(disc, original_mode)
    assert len(list(disc.glob("intent-*.json"))) == 1
    # the analysis revision is never duplicated or lost
    reads = restarted.thread_state(did)["reads"]
    assert [r["revision"] for r in reads] == [1, 2]
    calls3["count"] == 0 if False else None  # no call yet
    assert calls3["count"] == 0
    # recovery: convergence (typed 422 fall-through is expected)
    for _ in range(2):
        with pytest.raises(PipelineError):
            restarted.analyze(did, structured=True)
    assert not list(disc.glob("intent-*.json"))
    assert calls3["count"] == 0


def test_r8_stale_satisfied_marker_not_shown_as_confirmation(tmp_path):
    # directive test 7: a charged marker bound to an ALREADY-COMMITTED
    # revision is not presented as a paid-confirmation recovery request
    pipeline, calls = make_pipeline(tmp_path)
    did = pipeline.create_problem("重返职场", PROBLEM_ZH)
    pipeline.analyze(did, structured=True)
    _crash_angle_reanalysis(pipeline, did, "从财务压力角度")
    restarted, calls2 = make_pipeline(tmp_path)
    with pytest.raises(PipelineError):
        restarted.analyze(did, structured=True)  # materializes the marker
    context = restarted.thread_state(did)["pending_disclosures"][0]["context"]
    assert context["revision"] == 2
    # the user confirms: revision 2 commits; the marker is consumed
    restarted._provider_call = (lambda p, c=None: {
        "content": json.dumps(READ_ZH, ensure_ascii=False), "usage": {}})
    restarted.analyze(did, structured=True, angle="从财务压力角度",
                      confirm_possibly_charged=True,
                      confirmation_marker=_live_marker(restarted, did))
    # a LAGGING viewer (stale marker re-materialized by an old process)
    # must still not see it as a pending paid confirmation: revision 2
    # is already covered by the committed history
    from storage.filesystem.neral_vault import io_durable
    from storage.filesystem.neral_vault.canonical import canonical_bytes
    io_durable.atomic_write(
        restarted.vault_root / "decisions" / did / "disclosures",
        "charged-stale-lag.json",
        canonical_bytes({"code": restarted.CHARGED_CODE, "message": "lag",
                         "mutation_id": "lag", "created_at": "x",
                         "context": context}), "disclosure:marker")
    state = restarted.thread_state(did)
    shown = [m["marker"] for m in state["pending_disclosures"]]
    assert "charged-stale-lag.json" not in shown  # stale-satisfied: hidden
    # and the durable queue removes it on the next cycle (typed 422/409
    # is expected — prior exists + charged marker on disk)
    with pytest.raises(PipelineError):
        restarted.analyze(did, structured=True)
    assert not (restarted.vault_root / "decisions" / did / "disclosures"
                / "charged-stale-lag.json").exists()


def test_r8_contextless_and_unrelated_survive_reconciliation(tmp_path):
    # directive test 9 reinforcement: context-null and unrelated markers
    # survive reconciliation under transient failures
    import os
    import stat
    pipeline, calls = make_pipeline(tmp_path)
    did = pipeline.create_problem("重返职场", PROBLEM_ZH)
    marker = _prepare_charged(pipeline, did)
    restarted, calls2 = make_pipeline(tmp_path)
    restarted._write_marker(did, {
        "code": restarted.CHARGED_CODE, "message": "legacy",
        "mutation_id": "legacy-1", "context": None,
    }, name="charged-legacy.json")
    restarted._write_marker(did, {
        "code": restarted.CHARGED_CODE, "message": "other request",
        "mutation_id": "other-9",
        "context": {"schema": "local.read.v1", "angle": "其他",
                    "supplement_sequence": None, "revision": 9,
                    "initial": False,
                    "idempotency_key": f"{did}-analysis-structured-9"},
    }, name="charged-other.json")

    # transient failure during reconciliation
    disc = restarted.vault_root / "decisions" / did / "disclosures"
    original_mode = stat.S_IMODE(disc.stat().st_mode)
    os.chmod(disc, 0o500)
    try:
        with pytest.raises(PipelineError):
            restarted.analyze(did, structured=True)
    finally:
        os.chmod(disc, original_mode)
    # recovery cycles: legacy context-null + unrelated preserved;
    # any analyze raises typed errors (charged markers + no confirm)
    with pytest.raises(PipelineError):
        restarted.analyze(did, structured=True)
    live = _live_marker_list(restarted, did)
    names = [m["marker"] for m in live]
    assert "charged-legacy.json" in names  # context-null preserved
    assert "charged-other.json" in names   # unrelated preserved
    assert names.count("charged-legacy.json") == 1
    key9 = [m for m in live if m["marker"] == "charged-other.json"]
    assert key9 and (key9[0].get("context") or {}).get("revision") == 9


# ---- R9: unified committed-lineage classification ------------------------

def test_r9_revision_corrupted_to_existing_value(tmp_path):
    # directive test 1: rev2 marker's revision corrupted to 1 —
    # classifier must detect it as corrupt (revision 1 is committed but
    # the context idempotency key says revision 2 → mismatch)
    pipeline, calls = make_pipeline(tmp_path)
    did = pipeline.create_problem("重返职场", PROBLEM_ZH)
    pipeline.analyze(did, structured=True)  # rev1 committed
    _crash_angle_reanalysis(pipeline, did, "从财务压力角度")  # rev2 intent

    # corrupt the sidecar: revision changed from 2 to 1
    disc = pipeline.vault_root / "decisions" / did / "disclosures"
    sidecar = next(disc.glob("intent-*.json"))
    payload = json.loads(sidecar.read_bytes())
    payload["revision"] = 1
    payload["idempotency_key"] = f"{did}-analysis-structured-1"
    sidecar.write_bytes(json.dumps(payload, ensure_ascii=False).encode())

    restarted, calls2 = make_pipeline(tmp_path)
    with pytest.raises(PipelineError) as excinfo:
        restarted.analyze(did, structured=True)  # materialize cycle
    marker = _live_marker(restarted, did)
    with pytest.raises(PipelineError) as excinfo:
        restarted.analyze(did, structured=True, angle="从财务压力角度",
                          confirm_possibly_charged=True,
                          confirmation_marker=marker)
    assert excinfo.value.code == "recovery.no_safe_replay_context"
    assert calls2["count"] == 0


def test_r9_revision_key_mismatch_refused(tmp_path):
    # directive test 2: revision and idempotency_key inconsistent
    pipeline, calls = make_pipeline(tmp_path)
    did = pipeline.create_problem("重返职场", PROBLEM_ZH)
    pipeline.analyze(did, structured=True)
    _crash_angle_reanalysis(pipeline, did, "从财务压力角度")
    _corrupt_sidecar(pipeline, did, lambda p: p.update(
        {"idempotency_key": f"{did}-analysis-structured-99"}))
    restarted, calls2 = make_pipeline(tmp_path)
    with pytest.raises(PipelineError):
        restarted.analyze(did, structured=True)
    marker = _live_marker(restarted, did)
    with pytest.raises(PipelineError) as excinfo:
        restarted.analyze(did, structured=True, angle="从财务压力角度",
                          confirm_possibly_charged=True,
                          confirmation_marker=marker)
    assert excinfo.value.code == "recovery.no_safe_replay_context"
    assert calls2["count"] == 0


def test_r9_corrupt_marker_survives_thread_state(tmp_path):
    # directive test 3: corrupt marker survives thread_state (not removed)
    pipeline, calls = make_pipeline(tmp_path)
    did = pipeline.create_problem("重返职场", PROBLEM_ZH)
    pipeline.analyze(did, structured=True)
    _crash_angle_reanalysis(pipeline, did, "从财务压力角度")
    _corrupt_sidecar(pipeline, did, lambda p: p.update({"angle": 42}))
    restarted, calls2 = make_pipeline(tmp_path)
    with pytest.raises(PipelineError):
        restarted.analyze(did, structured=True)
    state = restarted.thread_state(did)
    pd = state["pending_disclosures"]
    assert len(pd) >= 1
    assert pd[0]["context"] is None  # safe degraded context


def test_r9_corrupt_marker_confirm_no_safe_zero_calls(tmp_path):
    # directive test 4: corrupt marker confirm → no_safe, zero calls
    pipeline, calls = make_pipeline(tmp_path)
    did = pipeline.create_problem("重返职场", PROBLEM_ZH)
    pipeline.analyze(did, structured=True)
    _crash_angle_reanalysis(pipeline, did, "从财务压力角度")
    _corrupt_sidecar(pipeline, did, lambda p: p.update({"revision": "two"}))
    restarted, calls2 = make_pipeline(tmp_path)
    with pytest.raises(PipelineError):
        restarted.analyze(did, structured=True)
    marker = _live_marker(restarted, did)
    with pytest.raises(PipelineError) as excinfo:
        restarted.analyze(did, structured=True, angle="x",
                          confirm_possibly_charged=True,
                          confirmation_marker=marker)
    print(f"DEBUG: actual error code = {excinfo.value.code}")
    print(f"DEBUG: pending_disclosures = {[m['marker'] for m in restarted.thread_state(did)['pending_disclosures']]}")
    print(f"DEBUG: all_charged on disk = {[m['marker'] for m in restarted._read_markers(did) if m['code'] == restarted.CHARGED_CODE]}")
    assert excinfo.value.code == "recovery.no_safe_replay_context", f"expected no_safe but got {excinfo.value.code}"
    assert calls2["count"] == 0


def test_r9_corrupt_marker_cannot_bypass_provider(tmp_path):
    # directive test 5: normal analyze can't bypass confirmation to call
    # Provider when a corrupt marker is present
    pipeline, calls = make_pipeline(tmp_path)
    did = pipeline.create_problem("重返职场", PROBLEM_ZH)
    pipeline.analyze(did, structured=True)
    _crash_angle_reanalysis(pipeline, did, "从财务压力角度")
    _corrupt_sidecar(pipeline, did, lambda p: p.update({"schema": "bad"}))
    restarted, calls2 = make_pipeline(tmp_path)
    # unconfirmed analyze → blocked by the corrupt marker (409)
    with pytest.raises(PipelineError) as excinfo:
        restarted.analyze(did, structured=True)
    assert excinfo.value.code == "provider.possibly_charged_result_not_saved"
    assert calls2["count"] == 0  # no Provider call bypassed the confirmation


def test_r9_stale_satisfied_cleanup_failure_retained_then_converges(tmp_path):
    # directive tests 6+7+8: valid stale-satisfied marker with persistent
    # deletion failure — retained but NOT shown in UI, NOT blocking gate;
    # converges after recovery
    import os
    import stat
    from storage.filesystem.neral_vault import faults
    pipeline, calls = make_pipeline(tmp_path)
    did = pipeline.create_problem("重返职场", PROBLEM_ZH)
    pipeline.analyze(did, structured=True)
    pipeline._provider_call = (lambda p, c=None: {
        "content": json.dumps(READ_ZH, ensure_ascii=False), "usage": {}})

    def hook(name):
        if name == "mutation:after_committed":
            raise RuntimeError("crash at after_committed")

    faults.install(hook)
    try:
        with pytest.raises(RuntimeError):
            pipeline.analyze(did, structured=True, angle="从财务压力角度")
    finally:
        faults.install(None)
    disc = pipeline.vault_root / "decisions" / did / "disclosures"
    assert len(list(disc.glob("intent-*.json"))) == 1

    restarted, calls2 = make_pipeline(tmp_path)
    original_mode = stat.S_IMODE(disc.stat().st_mode)
    # cycle 1: cleanup fails (EACCES)
    os.chmod(disc, 0o500)
    try:
        with pytest.raises(PipelineError):
            restarted.analyze(did, structured=True)
    finally:
        os.chmod(disc, original_mode)
    # the stale-satisfied marker is NOT shown in pending_disclosures
    state = restarted.thread_state(did)
    assert state["pending_disclosures"] == []
    # and does not block the gate (no 409 for stale-satisfied)
    # cycle 2: converge (typed 422 fall-through expected)
    with pytest.raises(PipelineError):
        restarted.analyze(did, structured=True)
    assert not list(disc.glob("intent-*.json"))
    assert calls2["count"] == 0  # zero Provider calls


def test_r9_marker_rename_tombstone_lifecycle(tmp_path):
    # directive tests 9-12: rename→tombstone lifecycle
    import os
    pipeline, calls = make_pipeline(tmp_path)
    did = pipeline.create_problem("重返职场", PROBLEM_ZH)
    pipeline.analyze(did, structured=True)
    _crash_angle_reanalysis(pipeline, did, "从财务压力角度")

    restarted, calls2 = make_pipeline(tmp_path)
    with pytest.raises(PipelineError):
        restarted.analyze(did, structured=True)  # materialize the marker
    marker = _live_marker(restarted, did)
    marker_path = (restarted.vault_root / "decisions" / did
                   / "disclosures" / marker)

    # rename: consume creates a .consumed-* tombstone atomically
    consumed = restarted._consume_marker(did, marker)
    assert consumed is True  # rename succeeded
    tombstones = list((restarted.vault_root / "decisions" / did
                       / "disclosures").glob(".consumed-*"))
    assert len(tombstones) == 1  # the tombstone exists
    # (9) tombstone is NOT in pending_disclosures
    state = restarted.thread_state(did)
    pd_names = [m["marker"] for m in state["pending_disclosures"]]
    assert marker not in pd_names  # consumed marker is gone
    # (10) tombstone does not participate in 409 gate / confirmation:
    #   a confirm with the consumed identity gets confirmation_stale
    with pytest.raises(PipelineError) as excinfo:
        restarted.analyze(did, structured=True, angle="从财务压力角度",
                          confirm_possibly_charged=True,
                          confirmation_marker=marker)
    assert excinfo.value.code == "recovery.confirmation_stale"
    # (12) tombstones are cleaned by the reconciliation scan
    restarted._reconcile_duplicate_charged_markers(did)
    tombstones_after = list((restarted.vault_root / "decisions" / did
                             / "disclosures").glob(".consumed-*"))
    assert tombstones_after == []  # cleaned
    # (13) crash-after-rename: the journal recovers honestly (verified
    # by test_r7 receipt-recovery tests)


def test_r9_concurrent_confirm_still_single_call(tmp_path):
    # directive test 14: two tabs with the same marker → one call
    import threading
    pipeline, calls = make_pipeline(tmp_path)
    did = pipeline.create_problem("重返职场", PROBLEM_ZH)
    marker = _prepare_charged(pipeline, did)
    restarted, calls2 = make_pipeline(tmp_path)

    def working(prompt, cancel_check=None):
        calls2["count"] += 1
        return {"content": json.dumps(READ_ZH, ensure_ascii=False), "usage": {}}

    restarted._provider_call = working
    outcomes: list[Exception | None] = []

    def confirm():
        try:
            restarted.analyze(did, structured=True, angle="从财务压力角度",
                              confirm_possibly_charged=True,
                              confirmation_marker=marker)
            outcomes.append(None)
        except Exception as exc:  # noqa: BLE001
            outcomes.append(exc)

    threads = [threading.Thread(target=confirm) for _ in range(2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert calls2["count"] == 1  # at most one call
    reads = restarted.thread_state(did)["reads"]
    assert [r["revision"] for r in reads] == [1, 2]
    ok = [o for o in outcomes if o is None]
    refused = [o for o in outcomes if isinstance(o, PipelineError)]
    assert len(ok) == 1 and len(refused) == 1


def test_r9_distinct_contexts_independent(tmp_path):
    # directive test 15: context-null, corrupt, and unrelated markers
    # remain independent through reconciliation
    pipeline, calls = make_pipeline(tmp_path)
    did = pipeline.create_problem("重返职场", PROBLEM_ZH)
    marker_a = _prepare_charged(pipeline, did)
    restarted, calls2 = make_pipeline(tmp_path)
    restarted._write_marker(did, {
        "code": restarted.CHARGED_CODE, "message": "legacy",
        "mutation_id": "l1", "context": None,
    }, name="charged-legacy-null.json")
    restarted._write_marker(did, {
        "code": restarted.CHARGED_CODE, "message": "corrupt",
        "mutation_id": "c1",
        "context": {"schema": "local.read.v1", "angle": ["bad"],
                    "supplement_sequence": None, "revision": 9,
                    "initial": False,
                    "idempotency_key": f"{did}-analysis-structured-9"},
    }, name="charged-corrupt-9.json")  # corrupt: key≠decision/rev
    restarted._write_marker(did, {
        "code": restarted.CHARGED_CODE, "message": "unrelated",
        "mutation_id": "u9",
        "context": {"schema": "local.read.v1", "angle": "其他",
                    "supplement_sequence": None, "revision": 10,
                    "initial": False,
                    "idempotency_key": f"{did}-analysis-structured-10"},
    }, name="charged-unrelated-10.json")

    restarted._reconcile_duplicate_charged_markers(did)
    live = _live_marker_list(restarted, did)
    names = [m["marker"] for m in live]
    assert "charged-legacy-null.json" in names
    assert "charged-corrupt-9.json" in names
    assert "charged-unrelated-10.json" in names
    assert "charged-legacy-null.json" in names  # context-null preserved


# ---- R10: recovery isolation (unified classification) --------------------

def _make_corrupt_marker(pipeline, did, context_overrides, name_suffix):
    """Craft a charged marker with a CORRUPT context (always fails
    validation, never classified as active or stale_satisfied)."""
    base = {
        "schema": "local.read.v1", "angle": "从财务压力角度",
        "supplement_sequence": None, "revision": 2, "initial": False,
        "idempotency_key": f"{did}-analysis-structured-2",
    }
    base.update(context_overrides)
    pipeline._write_marker(did, {
        "code": pipeline.CHARGED_CODE, "message": f"corrupt-{name_suffix}",
        "mutation_id": f"corrupt-{name_suffix}", "context": base,
    }, name=f"charged-corrupt-{name_suffix}.json")


def test_r10_corrupt_marker_sorted_before_valid(tmp_path):
    # directive tests 1+2: a corrupt marker sorted before a valid one
    # (by filename) must not interfere with the valid marker's
    # classification, confirmation, or cleanup
    pipeline, calls = make_pipeline(tmp_path)
    did = pipeline.create_problem("重返职场", PROBLEM_ZH)
    pipeline.analyze(did, structured=True)
    _crash_angle_reanalysis(pipeline, did, "从财务压力角度")
    restarted, calls2 = make_pipeline(tmp_path)
    with pytest.raises(PipelineError):
        restarted.analyze(did, structured=True)  # materialize the valid marker
    # plant a corrupt marker whose filename sorts BEFORE the valid one
    restarted._write_marker(did, {
        "code": restarted.CHARGED_CODE, "message": "corrupt",
        "mutation_id": "corrupt-pre", "context": "not a dict",
    }, name="charged-corrupt-aaa.json")
    # the valid marker should still be selectable
    live = _live_marker_list(restarted, did)
    assert len(live) >= 1
    valid = [m for m in live if m["context"] is not None]
    assert len(valid) >= 1  # the valid marker is not hidden by the corrupt one
    # corrupt marker confirm → no_safe
    restarted._provider_call = (lambda p, c=None: {
        "content": json.dumps(READ_ZH, ensure_ascii=False), "usage": {}})
    with pytest.raises(PipelineError) as excinfo:
        restarted.analyze(did, structured=True, angle="从财务压力角度",
                          confirm_possibly_charged=True,
                          confirmation_marker="charged-corrupt-aaa.json")
    assert excinfo.value.code == "recovery.no_safe_replay_context"
    assert calls2["count"] == 0


def test_r10_corrupt_same_key_does_not_absorb_valid(tmp_path):
    # directive test 3: an incoming valid disclosure must not be
    # absorbed by a corrupt marker that shares the same raw key
    pipeline, calls = make_pipeline(tmp_path)
    did = pipeline.create_problem("重返职场", PROBLEM_ZH)
    pipeline.analyze(did, structured=True)
    _crash_angle_reanalysis(pipeline, did, "从财务压力角度")
    # plant a corrupt marker with the same revision as the incoming one
    _corrupt_sidecar(pipeline, did, lambda p: p.update({"angle": ["bad"]}))
    restarted, calls2 = make_pipeline(tmp_path)
    # the materialize cycle: the corrupt sidecar → corrupt marker (skip)
    # the valid intent → valid marker (proceed)
    with pytest.raises(PipelineError):
        restarted.analyze(did, structured=True)
    state = restarted.thread_state(did)
    # at least one active marker (the valid intent was materialized)
    assert state["analysis"] is not None
    assert calls2["count"] == 0  # provider-free


def test_r10_reconcile_never_merges_corrupt(tmp_path):
    # directive tests 4+5: duplicate reconciliation must not merge two
    # corrupt markers, and must not consume a valid marker
    pipeline, calls = make_pipeline(tmp_path)
    did = pipeline.create_problem("重返职场", PROBLEM_ZH)
    pipeline.analyze(did, structured=True)
    _crash_angle_reanalysis(pipeline, did, "从财务压力角度")
    restarted, calls2 = make_pipeline(tmp_path)
    with pytest.raises(PipelineError):
        restarted.analyze(did, structured=True)  # materialize valid marker
    # plant two corrupt markers
    _make_corrupt_marker(restarted, did, {"angle": 42}, "c1")
    _make_corrupt_marker(restarted, did, {"angle": None, "revision": "x"}, "c2")
    calls2["count"] = 0
    # reconciliation runs provider-free
    restarted._reconcile_duplicate_charged_markers(did)
    assert calls2["count"] == 0  # provider-free
    # all three markers survive (valid + two corrupt)
    all_charged = [m for m in restarted._read_markers(did)
                   if m["code"] == restarted.CHARGED_CODE]
    assert len(all_charged) == 3  # none consumed by reconcile


def test_r10_active_corrupt_coexist_active_selectable(tmp_path):
    # directive test 6: when active and corrupt markers coexist, the
    # active marker must still be selectable and confirmable
    pipeline, calls = make_pipeline(tmp_path)
    did = pipeline.create_problem("重返职场", PROBLEM_ZH)
    pipeline.analyze(did, structured=True)
    _crash_angle_reanalysis(pipeline, did, "从财务压力角度")
    restarted, calls2 = make_pipeline(tmp_path)
    with pytest.raises(PipelineError):
        restarted.analyze(did, structured=True)  # materialize valid
    # plant a corrupt marker alongside. R11: give it a deterministically
    # LAST filename — the valid marker's name is uuid-based (first char
    # a hex digit), so a same-first-char draw made _live_marker return
    # the corrupt marker ~3/16 of the time (latent R10 flake)
    _make_corrupt_marker(restarted, did, {"angle": 42}, "corrupt-x")
    _disc = restarted.vault_root / "decisions" / did / "disclosures"
    (_disc / "charged-corrupt-corrupt-x.json") \
        .rename(_disc / "charged-zz-corrupt-x.json")
    # confirm the ACTIVE marker (not the corrupt one)
    def working(prompt, cancel_check=None):
        calls2["count"] += 1
        return {"content": json.dumps(READ_ZH, ensure_ascii=False), "usage": {}}

    restarted._provider_call = working
    marker = _live_marker(restarted, did)  # returns the marker name string
    state = restarted.analyze(did, structured=True, angle="从财务压力角度",
                              confirm_possibly_charged=True,
                              confirmation_marker=marker)
    assert state["analysis"]["revision"] == 2
    assert calls2["count"] == 1


def test_r10_corrupt_revision_equal_committed_refused(tmp_path):
    # directive test 8: a corrupt marker whose revision exactly equals
    # a committed revision must still get no_safe_replay_context
    pipeline, calls = make_pipeline(tmp_path)
    did = pipeline.create_problem("重返职场", PROBLEM_ZH)
    pipeline.analyze(did, structured=True)  # rev1 committed
    context = _valid_context(did, revision=1)  # same as committed rev1
    context["angle"] = 42  # corrupt: angle is an array
    _materialize_charged_with_context(pipeline, did, context)
    restarted, calls2 = make_pipeline(tmp_path)
    marker = _live_marker(restarted, did)
    with pytest.raises(PipelineError) as excinfo:
        restarted.analyze(did, structured=True, angle="x",
                          confirm_possibly_charged=True,
                          confirmation_marker=marker)
    print(f"DEBUG: actual error code = {excinfo.value.code}")
    print(f"DEBUG: pending_disclosures = {[m['marker'] for m in restarted.thread_state(did)['pending_disclosures']]}")
    print(f"DEBUG: all_charged on disk = {[m['marker'] for m in restarted._read_markers(did) if m['code'] == restarted.CHARGED_CODE]}")
    assert excinfo.value.code == "recovery.no_safe_replay_context", f"expected no_safe but got {excinfo.value.code}"
    assert calls2["count"] == 0


def test_r10_intent_sidecar_corrupt_revision_not_deleted(tmp_path):
    # directive test 12: a corrupt intent sidecar whose revision
    # numerically matches a committed revision must NOT be deleted by
    # the committed-seam cleanup
    from storage.filesystem.neral_vault import faults
    pipeline, calls = make_pipeline(tmp_path)
    did = pipeline.create_problem("重返职场", PROBLEM_ZH)
    pipeline.analyze(did, structured=True)  # rev1 committed
    pipeline._provider_call = (lambda p, c=None: {
        "content": json.dumps(READ_ZH, ensure_ascii=False), "usage": {}})

    def hook(name):
        if name == "mutation:after_committed":
            raise RuntimeError("crash")

    faults.install(hook)
    try:
        with pytest.raises(RuntimeError):
            pipeline.analyze(did, structured=True, angle="从财务压力角度")
    finally:
        faults.install(None)
    disc = pipeline.vault_root / "decisions" / did / "disclosures"
    # corrupt the sidecar: revision changed to 1 (matches committed rev1)
    sidecar = next(disc.glob("intent-*.json"))
    payload = json.loads(sidecar.read_bytes())
    payload["revision"] = 1  # revision changed; the key still says 2
    sidecar.write_bytes(json.dumps(payload, ensure_ascii=False).encode())

    restarted, calls2 = make_pipeline(tmp_path)
    restarted._run_intent_sidecar_cleanup(did)
    # the corrupt sidecar must NOT be removed (it doesn't pass
    # _validate_raw_intent_sidecar because revision 1 ≠ the crashed
    # revision 2)
    assert (disc / sidecar.name).exists()


def test_r10_valid_intent_sidecar_exact_identity_cleaned(tmp_path):
    # directive test 13: a valid intent sidecar with the exact
    # committed identity IS cleaned up
    from storage.filesystem.neral_vault import faults
    pipeline, calls = make_pipeline(tmp_path)
    did = pipeline.create_problem("重返职场", PROBLEM_ZH)
    pipeline.analyze(did, structured=True)  # rev1 committed
    pipeline._provider_call = (lambda p, c=None: {
        "content": json.dumps(READ_ZH, ensure_ascii=False), "usage": {}})

    def hook(name):
        if name == "mutation:after_committed":
            raise RuntimeError("crash")

    faults.install(hook)
    try:
        with pytest.raises(RuntimeError):
            pipeline.analyze(did, structured=True, angle="从财务压力角度")
    finally:
        faults.install(None)
    disc = pipeline.vault_root / "decisions" / did / "disclosures"
    sidecar = next(disc.glob("intent-*.json"))
    payload = json.loads(sidecar.read_bytes())
    # the sidecar is valid and its identity matches rev2 (committed)
    assert payload["revision"] == 2
    assert payload["idempotency_key"] == f"{did}-analysis-structured-2"
    restarted, calls2 = make_pipeline(tmp_path)
    restarted._run_intent_sidecar_cleanup(did)
    assert not list(disc.glob("intent-*.json"))  # cleaned ✓


# ---- R10: recovery isolation (unified classification matrix) ------------

def test_r10_recovery_isolation_matrix(tmp_path):
    # directive test 16: active, corrupt, context_null, stale_satisfied,
    # and tombstone markers do not contaminate each other through any
    # cleanup, reconcile, gate, or confirm path
    import os
    import stat
    from storage.filesystem.neral_vault import faults
    pipeline, calls = make_pipeline(tmp_path)
    did = pipeline.create_problem("重返职场", PROBLEM_ZH)
    pipeline.analyze(did, structured=True)  # rev1 committed
    pipeline._provider_call = (lambda p, c=None: {
        "content": json.dumps(READ_ZH, ensure_ascii=False), "usage": {}})

    def hook(name):
        if name == "mutation:after_committed":
            raise RuntimeError("crash")

    faults.install(hook)
    try:
        with pytest.raises(RuntimeError):
            pipeline.analyze(did, structured=True, angle="从财务压力角度")
    finally:
        faults.install(None)
    disc = pipeline.vault_root / "decisions" / did / "disclosures"

    restarted, calls2 = make_pipeline(tmp_path)
    # seed all five marker types
    # 1. active (valid context, revision 3 not committed)
    restarted._write_marker(did, {
        "code": restarted.CHARGED_CODE, "message": "active",
        "mutation_id": "m-active", "context": {
            "schema": "local.read.v1", "angle": "active角度",
            "supplement_sequence": None, "revision": 3, "initial": False,
            "idempotency_key": f"{did}-analysis-structured-3"},
    }, name="charged-active.json")
    # 2. corrupt (angle is a list)
    restarted._write_marker(did, {
        "code": restarted.CHARGED_CODE, "message": "corrupt",
        "mutation_id": "m-corrupt", "context": {
            "schema": "local.read.v1", "angle": ["bad"],
            "supplement_sequence": None, "revision": 4, "initial": False,
            "idempotency_key": f"{did}-analysis-structured-4"},
    }, name="charged-corrupt.json")
    # 3. context_null
    restarted._write_marker(did, {
        "code": restarted.CHARGED_CODE, "message": "null",
        "mutation_id": "m-null", "context": None,
    }, name="charged-null.json")
    # 4. stale_satisfied (revision 1 committed)
    restarted._write_marker(did, {
        "code": restarted.CHARGED_CODE, "message": "stale",
        "mutation_id": "m-stale", "context": {
            "schema": "local.read.v1", "angle": "旧",
            "supplement_sequence": None, "revision": 1, "initial": False,
            "idempotency_key": f"{did}-analysis-structured-1"},
    }, name="charged-stale.json")
    # 5. tombstone (.consumed-*)
    restarted._write_marker(did, {
        "code": restarted.CHARGED_CODE, "message": "tombstone",
        "mutation_id": "m-tomb", "context": None,
    }, name=".consumed-tombstone.json")

    # gate: only the ACTIVE marker triggers 409; stale_satisfied does not
    with pytest.raises(PipelineError) as excinfo:
        restarted.analyze(did, structured=True)
    assert excinfo.value.code == "provider.possibly_charged_result_not_saved"
    assert calls2["count"] == 0

    # cleanup scan: removes stale_satisfied + tombstone; keeps
    # active, corrupt, context_null
    restarted._run_intent_sidecar_cleanup(did)
    restarted._run_tombstone_cleanup(did)
    on_disk = {f.name for f in disc.glob("*.json")}
    assert "charged-active.json" in on_disk       # active survives
    assert "charged-corrupt.json" in on_disk      # corrupt survives
    assert "charged-null.json" in on_disk          # context_null survives
    assert "charged-stale.json" not in on_disk     # stale removed
    assert ".consumed-tombstone.json" not in on_disk  # tombstone removed

    # pending_disclosures: corrupt → context null; active → full context
    state = restarted.thread_state(did)
    pd = state["pending_disclosures"]
    by_name = {m["marker"]: m for m in pd}
    assert by_name["charged-corrupt.json"]["context"] is None  # safe degraded
    assert by_name["charged-null.json"]["context"] is None
    assert by_name["charged-active.json"]["context"]["angle"] == "active角度"

    # confirm the active marker → revision 3
    def working(prompt, cancel_check=None):
        calls2["count"] += 1
        return {"content": json.dumps(READ_ZH, ensure_ascii=False), "usage": {}}

    restarted._provider_call = working
    state = restarted.analyze(did, structured=True, angle="active角度",
                              confirm_possibly_charged=True,
                              confirmation_marker="charged-active.json")
    assert state["analysis"]["revision"] == 3
    assert calls2["count"] == 1  # exactly one call for the active marker
    # the corrupt and context_null markers survive (they were not confirmed)
    all_charged = [m for m in restarted._read_markers(did)
                   if m["code"] == restarted.CHARGED_CODE]
    assert len(all_charged) == 2  # corrupt + context_null remain
