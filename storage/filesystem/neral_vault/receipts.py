"""Provider receipt persistence boundary (packet §5.5).

The production-shaped boundary accepts an injected provider callable — never
a URL, key, SDK, or network call inside this package. The durable sequence
is::

    PREPARE -> provider call -> result blob at final content-addressed path
            + parent fsync -> durable receipt -> event commit

Crash windows:
  - before the receipt is durable: the resume path reports the explicit
    "possibly charged and result not saved" disclosure and never retries
    silently;
  - after the receipt, before the event: resume commits exactly one event
    from the verified receipt/blob and makes no second provider call.

A stable idempotency key is reused for explicit retries (§5.5).
"""
from __future__ import annotations

from typing import Any, Callable

from storage.filesystem.neral_vault.coordinator import append_decision_event

ProviderCall = Callable[[dict], dict]

DISCLOSURE_BEFORE_RECEIPT = (
    "provider.possibly_charged_result_not_saved: the provider call may have "
    "been charged, but its result was not saved. No automatic retry was made."
)


def run_analysis_mutation(
    vault,
    decision_id: str,
    request: dict,
    provider_call: ProviderCall,
    idempotency_key: str,
) -> dict[str, Any]:
    """Append one analysis-result event through the receipt boundary."""
    return append_decision_event(
        vault,
        decision_id=decision_id,
        event_type="analysis_completed",
        payload={"kind": "analysis_request", "request": request},
        idempotency_key=idempotency_key,
        provider_call=provider_call,
    )
