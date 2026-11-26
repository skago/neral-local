"""LOCAL-P1-UX-PARITY-01-R11 recovery-isolation regression tests.

OD-P1-UX-01-R11 clause D: these tests MUST fail on the R10 candidate
(75c8404) and pass on R11. They pin the exact committed-identity
structure (no bare set[int] anywhere), the classifier-first confirm
branching, the classifier-driven completion sweep, the full-identity
dedup rules, and the UI reachability counterpart (the React click test
lives in apps/web/src/pages/RecoveryBanners.reachability.test.tsx; the
end-to-end provider-once proof runs in the fake-provider browser QA).
"""
from __future__ import annotations

import json
import threading
import uuid

import pytest

from apps.core.neral_core.decision_pipeline import (
    ANALYSIS_STRUCTURED_TYPE, DecisionPipeline, PipelineError,
)
from packages.contracts.local_read import READ_SCHEMA_VERSION

from tests.runtime.test_p1_ux_parity import (
    PROBLEM_ZH, READ_ZH, _SimulatedCrash, _corrupt_sidecar,
    _crash_angle_reanalysis, _live_marker, _live_marker_list,
    _make_corrupt_marker, _materialize_charged_with_context,
    _valid_context, make_pipeline,
)


def _append_synthetic_analysis(pipeline, did, payload, envelope_key):
    """Append a committed-looking analysis.structured event with NO
    provider call (provider_flow=None). The identity tests craft
    inconsistent envelope/payload pairs this way — in production no
    committed event can look like this, which is exactly why such
    events must form NO committed identity."""
    pipeline._append_event(did, ANALYSIS_STRUCTURED_TYPE, payload,
                           idempotency_key=envelope_key)


def _marker_by_name(pipeline, did, name):
    return next(m for m in pipeline._read_markers(did)
                if m["marker"] == name)


def _working_provider(calls):
    def provider(prompt, cancel_check=None):
        calls["count"] += 1
        return {"content": json.dumps(READ_ZH, ensure_ascii=False),
                "usage": {"total_tokens": 42}}
    return provider


def _gate_refuses(pipeline, did, calls):
    """Plain analyze must hit the stable 409 gate with zero calls."""
    with pytest.raises(PipelineError) as excinfo:
        pipeline.analyze(did, structured=True)
    assert excinfo.value.code == "provider.possibly_charged_result_not_saved"
    assert excinfo.value.status == 409
    assert calls["count"] == 0


def _crashed_marker_scenario(tmp_path):
    """rev1 committed → angle re-analysis crashed inside the boundary →
    restart → the persistent charged marker materialized (409 cycle).
    Returns (pipeline, calls, did, marker_name)."""
    pipeline, calls = make_pipeline(tmp_path)
    did = pipeline.create_problem("重返职场", PROBLEM_ZH)
    pipeline.analyze(did, structured=True)
    _crash_angle_reanalysis(pipeline, did, "从财务压力角度")
    restarted, calls2 = make_pipeline(tmp_path)
    with pytest.raises(PipelineError):
        restarted.analyze(did, structured=True)  # materialize the marker
    marker = _live_marker(restarted, did)
    assert marker is not None
    return restarted, calls2, did, marker


# ---- clause A: identity formation (directive cases 1-4) ----------------


def test_r11_case1_same_revision_different_event_key_not_stale(tmp_path):
    # directive case 1: a committed-looking event whose payload claims
    # revision 2 but whose ENVELOPE key is tampered forms NO identity;
    # the marker claiming revision 2 must NOT be misjudged stale
    pipeline, calls, did, marker = _crashed_marker_scenario(tmp_path)
    _append_synthetic_analysis(
        pipeline, did,
        {"revision": 2, "read": {}, "prompt_sha256": "", "usage": {}},
        f"{did}-analysis-structured-2-TAMPERED")
    identities = pipeline._committed_identities(did)
    # only the genuine revision-1 event formed an identity
    assert [i.revision for i in identities] == [1]
    assert all(i.envelope_key == f"{did}-analysis-structured-{i.revision}"
               for i in identities)
    m = _marker_by_name(pipeline, did, marker)
    assert pipeline._classify_charged_marker(m, did, identities) == "active"
    # behaviorally: still visible as a pending disclosure (NOT excluded
    # as stale) and the gate still refuses plain analyzes
    pending = pipeline.thread_state(did)["pending_disclosures"]
    assert any(pd["marker"] == marker for pd in pending)
    _gate_refuses(pipeline, did, calls)


def test_r11_case2_same_event_key_different_revision_not_stale(tmp_path):
    # directive case 2: an event whose ENVELOPE key is canonical for
    # revision 3 but whose payload claims revision 2 forms NO identity
    pipeline, calls, did, marker = _crashed_marker_scenario(tmp_path)
    _append_synthetic_analysis(
        pipeline, did,
        {"revision": 2, "read": {}, "prompt_sha256": "", "usage": {}},
        f"{did}-analysis-structured-3")
    identities = pipeline._committed_identities(did)
    assert [i.revision for i in identities] == [1]
    m = _marker_by_name(pipeline, did, marker)
    assert pipeline._classify_charged_marker(m, did, identities) == "active"
    pending = pipeline.thread_state(did)["pending_disclosures"]
    assert any(pd["marker"] == marker for pd in pending)
    _gate_refuses(pipeline, did, calls)


def test_r11_case3_provider_call_id_mismatch_not_stale(tmp_path):
    # directive case 3: payload provider_call_id differing from the
    # envelope key forms NO identity
    pipeline, calls, did, marker = _crashed_marker_scenario(tmp_path)
    _append_synthetic_analysis(
        pipeline, did,
        {"revision": 2, "provider_call_id": "different-call-id",
         "read": {}, "prompt_sha256": "", "usage": {}},
        f"{did}-analysis-structured-2")
    identities = pipeline._committed_identities(did)
    assert [i.revision for i in identities] == [1]
    m = _marker_by_name(pipeline, did, marker)
    assert pipeline._classify_charged_marker(m, did, identities) == "active"
    pending = pipeline.thread_state(did)["pending_disclosures"]
    assert any(pd["marker"] == marker for pd in pending)
    _gate_refuses(pipeline, did, calls)


@pytest.mark.parametrize("bad_revision", [True, 2.0, "2"])
def test_r11_case4_bad_revision_types_form_no_identity(tmp_path, bad_revision):
    # directive case 4: bool/float/string resolved revisions form NO
    # identity (strictly positive int only)
    pipeline, calls, did, marker = _crashed_marker_scenario(tmp_path)
    _append_synthetic_analysis(
        pipeline, did,
        {"revision": bad_revision, "read": {}, "prompt_sha256": "",
         "usage": {}},
        f"{did}-analysis-structured-2")
    identities = pipeline._committed_identities(did)
    assert [i.revision for i in identities] == [1]
    m = _marker_by_name(pipeline, did, marker)
    assert pipeline._classify_charged_marker(m, did, identities) == "active"


def test_r11_case5_matrix_markers_never_misjudged_stale(tmp_path):
    # directive case 5: all four identity-violating event shapes leave
    # the marker NOT stale — visible in pending_disclosures, never
    # silently cleaned by the scan-based cleanup
    inconsistent_events = [
        ("tampered-envelope",
         {"revision": 2, "read": {}, "prompt_sha256": "", "usage": {}},
         "{did}-analysis-structured-2-TAMPERED"),
        ("key-revision-split",
         {"revision": 2, "read": {}, "prompt_sha256": "", "usage": {}},
         "{did}-analysis-structured-3"),
        ("provider-id-mismatch",
         {"revision": 2, "provider_call_id": "other", "read": {},
          "prompt_sha256": "", "usage": {}},
         "{did}-analysis-structured-2"),
        ("string-revision",
         {"revision": "2", "read": {}, "prompt_sha256": "", "usage": {}},
         "{did}-analysis-structured-2"),
    ]
    for name, payload, key_template in inconsistent_events:
        pipeline, calls, did, marker = _crashed_marker_scenario(
            tmp_path / name)
        _append_synthetic_analysis(pipeline, did, payload,
                                   key_template.format(did=did))
        identities = pipeline._committed_identities(did)
        m = _marker_by_name(pipeline, did, marker)
        assert pipeline._classify_charged_marker(
            m, did, identities) != "stale_satisfied", name
        pending = pipeline.thread_state(did)["pending_disclosures"]
        assert any(pd["marker"] == marker for pd in pending), name


def test_r11_case6_no_analyze_bypass_past_confirmation(tmp_path):
    # directive case 6: after an identity-inconsistent event, a plain
    # analyze must NOT bypass the confirmation gate — the stable 409
    # holds and the provider is NOT called (on R10 the revision-only
    # lineage misjudged the marker stale and the analyze BYPASSED it,
    # silently starting a new billed call)
    pipeline, calls, did, marker = _crashed_marker_scenario(tmp_path)
    _append_synthetic_analysis(
        pipeline, did,
        {"revision": 2, "read": {}, "prompt_sha256": "", "usage": {}},
        f"{did}-analysis-structured-2-TAMPERED")
    calls["count"] = 0
    for _ in range(3):
        _gate_refuses(pipeline, did, calls)
    # no NEW revision was created behind the user's back: the reads
    # list (rev1 + the crafted event) is unchanged by the refusals
    before = [(r.get("revision"), r.get("legacy")) for r
              in pipeline.thread_state(did)["reads"]]
    assert before == [(1, False), (2, False)]


# ---- clause A: intent sidecar deletion (directive case 7) --------------


def test_r11_case7_intent_sidecar_coincidental_match_not_deleted(tmp_path):
    # directive case 7a: a VALID sidecar whose key matches a committed
    # event's envelope key — but whose payload revision is INCONSISTENT
    # with that key — forms NO identity, so the sidecar is NOT deleted
    # (on R10 the envelope-key set alone deleted it)
    pipeline, calls, did, marker = _crashed_marker_scenario(tmp_path)
    disc = pipeline.vault_root / "decisions" / did / "disclosures"
    sidecars = sorted(disc.glob("intent-*.json"))
    assert len(sidecars) == 1
    sidecar = sidecars[0]
    _append_synthetic_analysis(
        pipeline, did,
        {"revision": 3, "read": {}, "prompt_sha256": "", "usage": {}},
        f"{did}-analysis-structured-2")  # envelope says 2, payload says 3
    pipeline._run_intent_sidecar_cleanup(did)
    assert sidecar.exists()  # exact identity never formed → retained
    # directive case 7b: a sidecar whose REVISION alone numerically
    # matches a committed revision is corrupt (validation fails) and is
    # never deleted either
    def crashing(prompt, cancel_check=None):
        raise _SimulatedCrash()

    pipeline2, calls2 = make_pipeline(tmp_path / "b")
    did2 = pipeline2.create_problem("重返职场二", PROBLEM_ZH)
    pipeline2.analyze(did2, structured=True)  # rev1 committed
    pipeline2._provider_call = crashing
    with pytest.raises(_SimulatedCrash):
        pipeline2.analyze(did2, structured=True, angle="从通勤角度")
    disc2 = pipeline2.vault_root / "decisions" / did2 / "disclosures"
    sidecar2 = next(disc2.glob("intent-*.json"))
    payload = json.loads(sidecar2.read_bytes())
    payload["revision"] = 1  # matches committed rev1; key still says 2
    sidecar2.write_bytes(json.dumps(payload, ensure_ascii=False).encode())
    restarted2, _ = make_pipeline(tmp_path / "b")
    restarted2._run_intent_sidecar_cleanup(did2)
    assert sidecar2.exists()


# ---- clause B: completion sweep (directive case 8) ---------------------


def test_r11_case8_completion_sweep_keeps_same_raw_key_corrupt(tmp_path):
    # directive case 8: a corrupt marker whose RAW context
    # idempotency_key equals the completed key must SURVIVE the
    # completion sweep (on R10 the raw-key comparison consumed it)
    pipeline, calls, did, marker = _crashed_marker_scenario(tmp_path)
    corrupt_ctx = _valid_context(did, revision=2)
    corrupt_ctx["angle"] = 42  # corrupt: wrong type
    _materialize_charged_with_context(pipeline, did, corrupt_ctx)
    corrupt_name = [m["marker"] for m in pipeline._read_markers(did)
                    if m["code"] == pipeline.CHARGED_CODE
                    and m["marker"] != marker][0]
    pipeline._provider_call = _working_provider(calls)
    state = pipeline.analyze(did, structured=True, angle="从财务压力角度",
                             confirm_possibly_charged=True,
                             confirmation_marker=marker)
    assert state["analysis"]["revision"] == 2
    disc = pipeline.vault_root / "decisions" / did / "disclosures"
    # the VALID marker is gone (consumed as stale-satisfied by identity)
    assert not (disc / marker).exists()
    # the corrupt marker with the SAME raw key is RETAINED
    assert (disc / corrupt_name).exists()
    pending = pipeline.thread_state(did)["pending_disclosures"]
    assert [pd["marker"] for pd in pending] == [corrupt_name]
    assert pending[0]["context"] is None


# ---- clause C: reachability (directive cases 9-11) ---------------------


def _three_marker_scenario(tmp_path):
    """active + corrupt + context_null coexisting, with the CORRUPT
    marker's filename sorting FIRST (charged-aaa < charged-bbb < the
    active marker's renamed charged-zzz)."""
    pipeline, calls, did, marker = _crashed_marker_scenario(tmp_path)
    disc = pipeline.vault_root / "decisions" / did / "disclosures"
    # give the ACTIVE marker a deterministically LAST filename
    (disc / marker).rename(disc / "charged-zzz-active.json")
    marker = "charged-zzz-active.json"
    # corrupt marker sorting FIRST (wrong-type angle)
    _make_corrupt_marker(pipeline, did, {"angle": 42}, "sortfirst")
    (disc / "charged-corrupt-sortfirst.json") \
        .rename(disc / "charged-aaa-corrupt.json")
    # context_null marker sorting in the middle
    pipeline._write_marker(did, {
        "code": pipeline.CHARGED_CODE, "message": "no context",
        "mutation_id": "null-ctx", "context": None,
    }, name="charged-bbb-null.json")
    order = sorted(m["marker"] for m in pipeline._read_markers(did)
                   if m["code"] == pipeline.CHARGED_CODE)
    assert order == ["charged-aaa-corrupt.json", "charged-bbb-null.json",
                     "charged-zzz-active.json"]
    return pipeline, calls, did, marker


def test_r11_case9_three_markers_coexist_active_selectable(tmp_path):
    # directive case 9: corrupt sorts first, yet all three survive with
    # their own identities and the ACTIVE marker stays confirmable
    pipeline, calls, did, marker = _three_marker_scenario(tmp_path)
    pending = pipeline.thread_state(did)["pending_disclosures"]
    assert [pd["marker"] for pd in pending] == [
        "charged-aaa-corrupt.json", "charged-bbb-null.json",
        "charged-zzz-active.json"]
    assert pending[0]["context"] is None  # corrupt
    assert pending[1]["context"] is None  # context_null
    assert pending[2]["context"]["revision"] == 2  # active, valid context
    _gate_refuses(pipeline, did, calls)
    pipeline._provider_call = _working_provider(calls)
    state = pipeline.analyze(did, structured=True, angle="从财务压力角度",
                             confirm_possibly_charged=True,
                             confirmation_marker=marker)
    assert state["analysis"]["revision"] == 2
    assert calls["count"] == 1


def test_r11_case10_pending_surfaces_active_with_valid_context(tmp_path):
    # directive case 10 (server-side counterpart of the React click
    # test): with corrupt sorting first, pending_disclosures still
    # surfaces the ACTIVE disclosure with its valid context — the UI
    # can bind the visible confirm button to it
    pipeline, calls, did, marker = _three_marker_scenario(tmp_path)
    pending = pipeline.thread_state(did)["pending_disclosures"]
    valid = [pd for pd in pending if pd["context"] is not None]
    assert len(valid) == 1
    assert valid[0]["marker"] == marker
    ctx = valid[0]["context"]
    assert ctx["idempotency_key"] == f"{did}-analysis-structured-2"
    assert ctx["angle"] == "从财务压力角度"
    # the confirm request bound to THAT identity (what the UI sends)
    # succeeds with exactly one call
    pipeline._provider_call = _working_provider(calls)
    state = pipeline.analyze(did, structured=True, angle=ctx["angle"],
                             confirm_possibly_charged=True,
                             confirmation_marker=valid[0]["marker"])
    assert state["analysis"]["revision"] == 2
    assert calls["count"] == 1


def test_r11_case11_corrupt_and_null_retained_after_active_confirm(tmp_path):
    # directive case 11: a successful ACTIVE confirm retains the
    # corrupt and context_null markers (on R10 the raw-key completion
    # sweep consumed the same-raw-key corrupt marker)
    pipeline, calls, did, marker = _three_marker_scenario(tmp_path)
    pipeline._provider_call = _working_provider(calls)
    state = pipeline.analyze(did, structured=True, angle="从财务压力角度",
                             confirm_possibly_charged=True,
                             confirmation_marker=marker)
    assert state["analysis"]["revision"] == 2
    disc = pipeline.vault_root / "decisions" / did / "disclosures"
    assert (disc / "charged-aaa-corrupt.json").exists()
    assert (disc / "charged-bbb-null.json").exists()
    assert not (disc / "charged-zzz-active.json").exists()
    pending = pipeline.thread_state(did)["pending_disclosures"]
    assert sorted(pd["marker"] for pd in pending) == [
        "charged-aaa-corrupt.json", "charged-bbb-null.json"]
    assert all(pd["context"] is None for pd in pending)


# ---- typed confirm outcomes (directive cases 12-14) --------------------


def test_r11_case12_stale_confirm_typed_confirmation_stale(tmp_path):
    # directive case 12: a stale-satisfied marker (its exact committed
    # identity exists) confirmed explicitly → recovery.confirmation_stale
    # with zero calls. The marker is kept alive into selection by a
    # read-only disclosures dir (the interrupted-cleanup seam), so the
    # CLASSIFIER branch decides the typed outcome (on R10 the same
    # scenario returned no_safe_replay_context from the ordering bug).
    pipeline, calls, did, marker = _crashed_marker_scenario(tmp_path)
    # revision 2 commits legitimately; then a stale marker mimics one
    # an interrupted cleanup left behind
    pipeline._provider_call = _working_provider(calls)
    state = pipeline.analyze(did, structured=True, angle="从财务压力角度",
                             confirm_possibly_charged=True,
                             confirmation_marker=marker)
    assert state["analysis"]["revision"] == 2
    calls["count"] = 0
    _materialize_charged_with_context(pipeline, did,
                                      _valid_context(did, revision=2))
    stale_marker = [m["marker"] for m in pipeline._read_markers(did)
                    if m["code"] == pipeline.CHARGED_CODE][0]
    identities = pipeline._committed_identities(did)
    m = _marker_by_name(pipeline, did, stale_marker)
    assert pipeline._classify_charged_marker(
        m, did, identities) == "stale_satisfied"
    disc = pipeline.vault_root / "decisions" / did / "disclosures"
    disc.chmod(0o500)
    try:
        with pytest.raises(PipelineError) as excinfo:
            pipeline.analyze(did, structured=True, angle="从财务压力角度",
                             confirm_possibly_charged=True,
                             confirmation_marker=stale_marker)
    finally:
        disc.chmod(0o700)
    assert excinfo.value.code == "recovery.confirmation_stale"
    assert calls["count"] == 0
    # the stale marker survived the refused confirmation
    assert (disc / stale_marker).exists()


def test_r11_case13_corrupt_confirm_typed_no_safe(tmp_path):
    # directive case 13: corrupt confirm → recovery.no_safe_replay_
    # context, marker kept, zero calls
    pipeline, calls, did, marker = _crashed_marker_scenario(tmp_path)
    _make_corrupt_marker(pipeline, did, {"angle": 42}, "explicit")
    corrupt_name = "charged-corrupt-explicit.json"
    with pytest.raises(PipelineError) as excinfo:
        pipeline.analyze(did, structured=True, angle="从财务压力角度",
                         confirm_possibly_charged=True,
                         confirmation_marker=corrupt_name)
    assert excinfo.value.code == "recovery.no_safe_replay_context"
    assert calls["count"] == 0
    assert (pipeline.vault_root / "decisions" / did / "disclosures"
            / corrupt_name).exists()


def test_r11_case14_active_confirm_exactly_one_call(tmp_path):
    # directive case 14: the honest crash lifecycle — explicit active
    # confirmation creates exactly revision 2 with exactly one call
    pipeline, calls, did, marker = _crashed_marker_scenario(tmp_path)
    pipeline._provider_call = _working_provider(calls)
    state = pipeline.analyze(did, structured=True, angle="从财务压力角度",
                             confirm_possibly_charged=True,
                             confirmation_marker=marker)
    assert state["analysis"]["revision"] == 2
    assert state["analysis"]["angle"] == "从财务压力角度"
    assert calls["count"] == 1
    assert pipeline.thread_state(did)["pending_disclosures"] == []


def test_r11_case15_two_tab_concurrent_active_confirm_single_call(tmp_path):
    # directive case 15: two concurrent confirms of the SAME active
    # marker → exactly one provider call; the loser gets the typed
    # stale refusal (rename = atomic claim)
    pipeline, calls, did, marker = _crashed_marker_scenario(tmp_path)
    restarted, calls2 = make_pipeline(tmp_path)
    outcomes = []

    def confirm():
        try:
            restarted.analyze(did, structured=True, angle="从财务压力角度",
                              confirm_possibly_charged=True,
                              confirmation_marker=marker)
            outcomes.append(None)
        except Exception as exc:  # noqa: BLE001
            outcomes.append(exc)

    restarted._provider_call = _working_provider(calls2)
    threads = [threading.Thread(target=confirm) for _ in range(2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert calls2["count"] == 1
    ok = [o for o in outcomes if o is None]
    refused = [o for o in outcomes
               if isinstance(o, PipelineError)
               and o.code == "recovery.confirmation_stale"]
    assert len(ok) == 1 and len(refused) == 1
    reads = restarted.thread_state(did)["reads"]
    assert [r["revision"] for r in reads if not r.get("legacy")] == [1, 2]


def test_r11_case16_tombstone_guarantees_preserved(tmp_path):
    # directive case 16: R10's tombstone guarantees hold — the rename
    # is the atomic claim, .consumed-* tombstones are NOT live markers,
    # and the per-cycle cleanup removes them provider-free
    pipeline, calls, did, marker = _crashed_marker_scenario(tmp_path)
    assert pipeline._consume_marker(did, marker) is True
    disc = pipeline.vault_root / "decisions" / did / "disclosures"
    tombstones = list(disc.glob(".consumed-*.json"))
    assert len(tombstones) == 1
    # excluded from the live set → no charged pending disclosure
    pending = pipeline.thread_state(did)["pending_disclosures"]
    assert pending == []
    assert not (disc / marker).exists()
    # per-cycle cleanup removes the tombstone, provider-free
    pipeline._run_tombstone_cleanup(did)
    assert list(disc.glob(".consumed-*.json")) == []
    assert calls["count"] == 0
