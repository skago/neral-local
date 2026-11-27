"""LOCAL-P1-UX-PARITY-01-R13 receipt-recovery identity regression tests.

OD-P1-UX-01-R13 clause D: the §5.5 resume path commits blob-reference
events FROM THE RECEIPT (coordinator.resume,
``recovered_from_receipt: True``). These tests pin that the recovered
identity's provider_call_id EXACTLY equals the SAME event's envelope
key; that a receipt tampered to a WRONG provider_call_id, and a
receipt with a NULL provider_call_id, each still commit their
recovered event but form NO committed identity; and that the
follow-up plain analyze stays typed-gated with zero provider calls.

The crashed fixture is the REAL coordinator/provider flow (crash at
the commit point after the durable receipt) — no synthetic journals
beyond the tamper itself. Fake provider only, zero real calls.
"""
from __future__ import annotations

import json

import pytest

from apps.core.neral_core.decision_pipeline import (
    ANALYSIS_STRUCTURED_TYPE, PipelineError,
)
from storage.filesystem.neral_vault.canonical import canonical_bytes

from tests.runtime.test_p1_ux_parity import (
    PROBLEM_ZH, _crash_after_receipt,
)


def _structured_event(pipeline, did):
    return next(e for e in pipeline._read_events(did)
                if e["type"] == ANALYSIS_STRUCTURED_TYPE)


def _tamper_receipt(pipeline, did, provider_call_id):
    """Rewrite ONLY the RECEIPT_READY journal's receipt
    provider_call_id (the result blob is untouched and stays
    hash-valid) — the recovery path reads the id from the receipt."""
    intents = pipeline.vault_root / "decisions" / did / "intents"
    journals = sorted(intents.glob("*.json"))
    assert len(journals) == 1
    journal = json.loads(journals[0].read_bytes())
    assert journal["state"] == "RECEIPT_READY" and journal.get("receipt")
    assert journal["receipt"]["result_path"].startswith("analyses/")
    journal["receipt"]["provider_call_id"] = provider_call_id
    journals[0].write_bytes(canonical_bytes(journal))


def test_r13_case1_recovered_identity_carries_envelope_key(tmp_path):
    # the recovered blob-reference event's committed identity carries
    # provider_call_id EXACTLY equal to that SAME event's envelope key
    # (never None, never another event's id), with zero new calls
    pipeline, calls, did = _crash_after_receipt(tmp_path)
    assert calls["count"] == 1  # only the crashed call
    pipeline.analyze(did, structured=True)  # recovery — no second call
    assert calls["count"] == 1
    event = _structured_event(pipeline, did)
    payload = event["payload"]
    assert payload["kind"] == "analysis_result"
    assert payload.get("recovered_from_receipt") is True
    assert event["idempotency_key"] == f"{did}-analysis-structured-1"
    assert payload["provider_call_id"] == event["idempotency_key"]
    identities = pipeline._committed_identities(did)
    assert len(identities) == 1
    identity = identities[0]
    assert identity.decision_id == did
    assert identity.revision == 1
    assert identity.envelope_key == event["idempotency_key"]
    assert identity.provider_call_id == event["idempotency_key"]
    assert identity.provider_call_id is not None


def test_r13_case2_wrong_receipt_id_commits_event_but_no_identity(tmp_path):
    # a receipt tampered to a WRONG provider_call_id: the recovery
    # still commits exactly one event from the receipt (no second
    # billed call), but the mismatching id forms NO committed identity
    pipeline, calls, did = _crash_after_receipt(tmp_path)
    _tamper_receipt(pipeline, did, "wrong-call-id")
    pipeline.analyze(did, structured=True)
    assert calls["count"] == 1
    event = _structured_event(pipeline, did)
    assert event["payload"]["recovered_from_receipt"] is True
    assert event["payload"]["provider_call_id"] == "wrong-call-id"
    assert event["payload"]["provider_call_id"] != event["idempotency_key"]
    assert pipeline._committed_identities(did) == ()


def test_r13_case3_null_receipt_id_commits_event_but_no_identity(tmp_path):
    # a receipt with a NULL provider_call_id: the recovered
    # blob-reference event carries no usable id and forms NO
    # committed identity (the lenient absence rule is legacy-inline
    # only — production blob-reference requires a non-empty match)
    pipeline, calls, did = _crash_after_receipt(tmp_path)
    _tamper_receipt(pipeline, did, None)
    pipeline.analyze(did, structured=True)
    assert calls["count"] == 1
    event = _structured_event(pipeline, did)
    assert event["payload"]["recovered_from_receipt"] is True
    assert event["payload"]["provider_call_id"] is None
    assert pipeline._committed_identities(did) == ()


def test_r13_case4_unidentified_recovery_keeps_plain_analyze_typed(tmp_path):
    # after an unidentified recovery (wrong receipt id) the follow-up
    # PLAIN analyze stays typed-gated with ZERO new provider calls —
    # the corrupted history never silently re-bills
    pipeline, calls, did = _crash_after_receipt(tmp_path)
    _tamper_receipt(pipeline, did, "wrong-call-id")
    pipeline.analyze(did, structured=True)
    assert pipeline._committed_identities(did) == ()
    with pytest.raises(PipelineError) as excinfo:
        pipeline.analyze(did, structured=True)
    assert excinfo.value.code == "analysis.reanalysis_reason_required"
    assert excinfo.value.status == 422
    assert calls["count"] == 1
