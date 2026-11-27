"""LOCAL-P1-UX-PARITY-01-R12 production identity binding regression tests.

OD-P1-UX-01-R12 clause B: these tests MUST fail on the R11 candidate
(35e257e) and pass on R12. They pin that `_committed_identities()`
reads the REAL provider_call_id from the RAW event reference payload
(production blob-reference shape), never from the resolved blob
content; that a wrong/missing/malformed outer provider_call_id forms NO
committed identity; and that such events leave their charged markers
active, visible, gated, and confirm-typed per the original contract.

At least one fixture is produced by the REAL coordinator/provider flow
(cases 1-2); the crafted blob-reference fixtures reuse the production
payload shape with hash-valid blobs.
"""
from __future__ import annotations

import json

import pytest

from apps.core.neral_core.decision_pipeline import (
    ANALYSIS_STRUCTURED_TYPE, PipelineError,
)
from storage.filesystem.neral_vault.canonical import canonical_bytes, sha256_hex

from tests.runtime.test_p1_ux_parity import (
    PROBLEM_ZH, READ_ZH, _SimulatedCrash, _crash_angle_reanalysis,
    _live_marker, _materialize_charged_with_context, _valid_context,
    make_pipeline,
)


def _working_provider(calls):
    def provider(prompt, cancel_check=None):
        calls["count"] += 1
        return {"content": json.dumps(READ_ZH, ensure_ascii=False),
                "usage": {"total_tokens": 42}}
    return provider


def _structured_event(pipeline, did):
    return next(e for e in pipeline._read_events(did)
                if e["type"] == ANALYSIS_STRUCTURED_TYPE)


def _crashed_scenario(tmp_path):
    """rev1 committed via the REAL coordinator/provider flow → angle
    re-analysis crashed inside the boundary → restart → persistent
    charged marker materialized (409 cycle)."""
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


def _craft_blob_reference(pipeline, did, revision, provider_call_id,
                          include_id=True):
    """Craft a hash-valid blob + a production-shaped blob-reference
    analysis.structured event with a CONTROLLED outer provider_call_id
    (the coordinator's payload shape; the blob content carries NO
    provider_call_id — exactly what the real flow stores)."""
    result = {"revision": revision, "read": {}, "prompt_sha256": "",
              "usage": {}}
    result_bytes = canonical_bytes(result)
    digest = sha256_hex(result_bytes)
    analyses = pipeline.vault_root / "decisions" / did / "analyses"
    analyses.mkdir(parents=True, exist_ok=True)
    (analyses / f"{digest}.json").write_bytes(result_bytes)
    payload = {"kind": "analysis_result", "result_sha256": digest}
    if include_id:
        payload["provider_call_id"] = provider_call_id
    pipeline._append_event(did, ANALYSIS_STRUCTURED_TYPE, payload,
                           idempotency_key=f"{did}-analysis-structured-{revision}")


def _gate_refuses(pipeline, did, calls):
    with pytest.raises(PipelineError) as excinfo:
        pipeline.analyze(did, structured=True)
    assert excinfo.value.code == "provider.possibly_charged_result_not_saved"
    assert excinfo.value.status == 409
    assert calls["count"] == 0


# ---- cases 1+2: the REAL coordinator fixture ----------------------------


def test_r12_case1_real_flow_writes_blob_reference_with_provider_id(tmp_path):
    # case 1: the REAL coordinator/provider flow produces a
    # blob-reference event whose OUTER payload carries a non-empty
    # provider_call_id (the envelope key) — the production shape
    pipeline, calls = make_pipeline(tmp_path)
    did = pipeline.create_problem("重返职场", PROBLEM_ZH)
    pipeline.analyze(did, structured=True)
    event = _structured_event(pipeline, did)
    payload = event["payload"]
    assert payload["kind"] == "analysis_result"
    assert isinstance(payload["result_sha256"], str) and payload["result_sha256"]
    pid = payload["provider_call_id"]
    assert isinstance(pid, str) and pid
    assert pid == event["idempotency_key"]


def test_r12_case2_identity_carries_the_real_provider_call_id(tmp_path):
    # case 2: the formed _CommittedIdentity.provider_call_id equals the
    # OUTER event key — NOT None (R11 read it from the resolved blob
    # content and got None for every production event)
    pipeline, calls = make_pipeline(tmp_path)
    did = pipeline.create_problem("重返职场", PROBLEM_ZH)
    pipeline.analyze(did, structured=True)
    event = _structured_event(pipeline, did)
    identities = pipeline._committed_identities(did)
    assert len(identities) == 1
    identity = identities[0]
    assert identity.decision_id == did
    assert identity.revision == 1
    assert identity.envelope_key == f"{did}-analysis-structured-1"
    assert identity.provider_call_id == event["idempotency_key"]
    assert identity.provider_call_id is not None


# ---- cases 3-8: wrong outer id → no identity, marker active -------------


def _tampered_id_scenario(tmp_path):
    restarted, calls2, did, marker = _crashed_scenario(tmp_path)
    _craft_blob_reference(restarted, did, 2, "wrong-call-id")
    return restarted, calls2, did, marker


def test_r12_case3_wrong_provider_id_forms_no_identity(tmp_path):
    # cases 3+4: hash-valid blob, canonical revision/key — but the
    # OUTER provider_call_id is wrong → NO committed identity (on R11
    # the blob-content lookup read None and the absence rule FORMED one)
    restarted, calls2, did, marker = _tampered_id_scenario(tmp_path)
    identities = restarted._committed_identities(did)
    assert [i.revision for i in identities] == [1]
    assert all(i.provider_call_id == f"{did}-analysis-structured-1"
               for i in identities)


def test_r12_case5_marker_stays_active(tmp_path):
    # case 5: the charged marker claiming revision 2 stays ACTIVE
    restarted, calls2, did, marker = _tampered_id_scenario(tmp_path)
    identities = restarted._committed_identities(did)
    m = next(x for x in restarted._read_markers(did)
             if x["code"] == restarted.CHARGED_CODE)
    assert restarted._classify_charged_marker(m, did, identities) == "active"


def test_r12_case6_marker_stays_visible(tmp_path):
    # case 6: thread_state() neither deletes nor hides the marker
    restarted, calls2, did, marker = _tampered_id_scenario(tmp_path)
    pending = restarted.thread_state(did)["pending_disclosures"]
    assert any(pd["marker"] == marker for pd in pending)
    pending_again = restarted.thread_state(did)["pending_disclosures"]
    assert any(pd["marker"] == marker for pd in pending_again)


def test_r12_case7_gate_blocks_plain_analyze(tmp_path):
    # case 7: a plain analyze is 409-gated with ZERO new fake-provider
    # calls (on R11 the misjudged stale marker let analyze BYPASS the
    # gate and start a new billed call)
    restarted, calls2, did, marker = _tampered_id_scenario(tmp_path)
    calls2["count"] = 0
    _gate_refuses(restarted, did, calls2)
    _gate_refuses(restarted, did, calls2)


def test_r12_case8_confirm_follows_the_original_contract(tmp_path):
    # case 8a: in the corrupted-history scenario the confirm of the
    # active marker is REFUSED typed (its revision is no longer the
    # next revision), zero calls, marker kept — on R11 the misformed
    # identity made the marker stale and returned confirmation_stale
    restarted, calls2, did, marker = _tampered_id_scenario(tmp_path)
    with pytest.raises(PipelineError) as excinfo:
        restarted.analyze(did, structured=True, angle="从财务压力角度",
                          confirm_possibly_charged=True,
                          confirmation_marker=marker)
    assert excinfo.value.code == "recovery.no_safe_replay_context"
    assert calls2["count"] == 0
    disc = restarted.vault_root / "decisions" / did / "disclosures"
    assert (disc / marker).exists()
    # case 8b: the honest lifecycle still confirms per the original
    # contract — real blob-reference history, exactly one call
    pipeline, calls = make_pipeline(tmp_path / "honest")
    did2 = pipeline.create_problem("重返职场", PROBLEM_ZH)
    pipeline.analyze(did2, structured=True)
    _crash_angle_reanalysis(pipeline, did2, "从财务压力角度")
    restarted2, calls3 = make_pipeline(tmp_path / "honest")
    with pytest.raises(PipelineError):
        restarted2.analyze(did2, structured=True)
    marker2 = _live_marker(restarted2, did2)
    restarted2._provider_call = _working_provider(calls3)
    state = restarted2.analyze(did2, structured=True, angle="从财务压力角度",
                               confirm_possibly_charged=True,
                               confirmation_marker=marker2)
    assert state["analysis"]["revision"] == 2
    assert calls3["count"] == 1


# ---- cases 9-10: missing / malformed outer provider_call_id -------------


@pytest.mark.parametrize("include_id", [False])
def test_r12_case9_missing_provider_id_forms_no_identity(tmp_path, include_id):
    # case 9: a blob-reference event with NO provider_call_id forms NO
    # identity (the lenient absence rule is legacy-inline only)
    restarted, calls2, did, marker = _crashed_scenario(tmp_path)
    _craft_blob_reference(restarted, did, 2, None, include_id=False)
    assert [i.revision for i in restarted._committed_identities(did)] == [1]
    calls2["count"] = 0
    _gate_refuses(restarted, did, calls2)


@pytest.mark.parametrize("bad_id", [None, ["x"], 42, ""])
def test_r12_case10_malformed_provider_id_forms_no_identity(tmp_path, bad_id):
    # case 10: null / array / number / empty-string provider_call_id
    # forms NO identity; the marker stays active and gated
    restarted, calls2, did, marker = _crashed_scenario(tmp_path)
    _craft_blob_reference(restarted, did, 2, bad_id)
    assert [i.revision for i in restarted._committed_identities(did)] == [1]
    identities = restarted._committed_identities(did)
    m = next(x for x in restarted._read_markers(did)
             if x["code"] == restarted.CHARGED_CODE)
    assert restarted._classify_charged_marker(m, did, identities) == "active"
    calls2["count"] = 0
    _gate_refuses(restarted, did, calls2)


# ---- case 11: legacy inline compatibility matrix ------------------------


def test_r12_case11_legacy_inline_matrix(tmp_path):
    # case 11: the legacy inline contract is explicit and pinned —
    # a PRESENT provider_call_id must equal the envelope key; ABSENCE
    # is allowed and forms an identity with provider_call_id None
    base = {"revision": 2, "read": {}, "prompt_sha256": "", "usage": {}}

    # (a) inline WITHOUT provider_call_id → identity with None
    pipeline, calls = make_pipeline(tmp_path / "a")
    did = pipeline.create_problem("重返职场", PROBLEM_ZH)
    pipeline.analyze(did, structured=True)
    pipeline._append_event(did, ANALYSIS_STRUCTURED_TYPE, dict(base),
                           idempotency_key=f"{did}-analysis-structured-2")
    ids = pipeline._committed_identities(did)
    assert [(i.revision, i.provider_call_id) for i in ids] == [
        (1, f"{did}-analysis-structured-1"),
        (2, None),
    ]

    # (b) inline WITH a MATCHING provider_call_id → identity carries it
    pipeline, calls = make_pipeline(tmp_path / "b")
    did = pipeline.create_problem("重返职场", PROBLEM_ZH)
    pipeline.analyze(did, structured=True)
    inline = dict(base)
    inline["provider_call_id"] = f"{did}-analysis-structured-2"
    pipeline._append_event(did, ANALYSIS_STRUCTURED_TYPE, inline,
                           idempotency_key=f"{did}-analysis-structured-2")
    ids = pipeline._committed_identities(did)
    assert ids[-1].provider_call_id == f"{did}-analysis-structured-2"

    # (c) inline with a MISMATCHED provider_call_id → NO identity
    pipeline, calls = make_pipeline(tmp_path / "c")
    did = pipeline.create_problem("重返职场", PROBLEM_ZH)
    pipeline.analyze(did, structured=True)
    inline = dict(base)
    inline["provider_call_id"] = "other-id"
    pipeline._append_event(did, ANALYSIS_STRUCTURED_TYPE, inline,
                           idempotency_key=f"{did}-analysis-structured-2")
    assert [i.revision for i in pipeline._committed_identities(did)] == [1]


# ---- case 12: digest mismatch keeps the typed integrity error -----------


def test_r12_case12_digest_mismatch_keeps_typed_error(tmp_path):
    # case 12: a blob-reference event whose result_sha256 does not match
    # any hash-valid blob keeps raising the EXISTING typed
    # storage.analysis_blob_integrity error
    restarted, calls2, did, marker = _crashed_scenario(tmp_path)
    digest = "f" * 64  # no such blob
    payload = {"kind": "analysis_result", "result_sha256": digest,
               "provider_call_id": f"{did}-analysis-structured-2"}
    restarted._append_event(did, ANALYSIS_STRUCTURED_TYPE, payload,
                            idempotency_key=f"{did}-analysis-structured-2")
    with pytest.raises(PipelineError) as excinfo:
        restarted._committed_identities(did)
    assert excinfo.value.code == "storage.analysis_blob_integrity"
