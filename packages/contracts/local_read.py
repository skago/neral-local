"""local.read.v1 — the Local structured analysis contract validator.

LOCAL-P1-UX-PARITY-01. Pure-stdlib strict validation of one structured
analysis result (packages/contracts/schemas/local-read-v1.schema.json is
the documentary JSON Schema of the STORED shape). The provider returns the
read WITHOUT provenance; the pipeline validates that shape here, then
assembles the stored read by adding pipeline-owned provenance.

Honesty guards (QA findings UI-PARITY-002/003):
- the key set is exact — a provider can neither omit a required field nor
  smuggle extra fields (e.g. a confidence number field cannot exist);
- percentage-looking figures are rejected unless the SAME string carries a
  hedge/range marker, or the figure sits in a ``user_fact`` basis item
  (numbers may only come from the user or be explicitly marked as
  suggested ranges/hedges);
- provenance is never accepted from the provider — the pipeline owns
  ``long_term_context_used``/``prompt_sha256``/``usage``.

Nothing here imports apps/, poc/, or tests/; callers map the returned
error strings onto typed pipeline errors. Validation never mutates the
input and never persists anything.
"""
from __future__ import annotations

import json
import re
from typing import Any

READ_SCHEMA_VERSION = "local.read.v1"

READINESS_VALUES = ("ready", "not_ready")
MODE_VALUES = ("direct", "conditional", "consultative")
BASIS_KINDS = ("user_fact", "model_inference", "unverified")

PROVIDER_KEYS = (
    "schema", "readiness", "mode", "judgment", "premise", "known_basis",
    "unknowns", "change_conditions", "next_steps", "recommendation_summary",
    "cautions", "language",
)
OPTIONAL_PROVIDER_KEYS = ("cautions", "language")
# Stored (full) shape = provider shape + pipeline-owned provenance.
FULL_KEYS = PROVIDER_KEYS + ("provenance",)

_LANGUAGE_RE = re.compile(r"^[a-zA-Z]{2,8}(-[a-zA-Z0-9]{2,8})*$")
_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
_PERCENT_RE = re.compile(r"\d+(\.\d+)?\s*%")
# A percentage is honest only if the same string hedges it (suggested
# range/order-of-magnitude wording). Single-char 约 is accepted deliberately:
# the guard fires only when a bare percentage is present, and fail-closed
# toward honesty is the intended trade-off.
_HEDGE_MARKERS = (
    "约", "左右", "大致", "大概", "范围", "区间", "量级", "估算", "估计",
    "建议范围", "roughly", "approximately", "approx", "about ", "range",
    "estimate", "order of", "suggested",
)

MAX_NEXT_STEPS = 5
MAX_BASIS_ITEMS = 20
MAX_SIMPLE_ITEMS = 20
MAX_CAUTIONS = 10


def parse_provider_read(content: str | bytes) -> dict:
    """Strict JSON parse of the provider content.

    Raises ValueError (not a pipeline type) with a stable message; the
    pipeline maps any ValueError onto its typed schema-error path. No
    fence stripping, no leniency, no retry here.
    """
    if isinstance(content, bytes):
        content = content.decode("utf-8")
    obj = json.loads(content)
    if not isinstance(obj, dict):
        raise ValueError("provider content is not a JSON object")
    return obj


def validate_provider_read(obj: Any) -> list[str]:
    """Validate the provider-facing shape (everything except provenance).

    Returns a list of stable error strings; empty means valid.
    """
    errors: list[str] = []
    if not isinstance(obj, dict):
        return ["read is not a JSON object"]
    keys = set(obj.keys())
    required = set(PROVIDER_KEYS) - set(OPTIONAL_PROVIDER_KEYS)
    for missing in sorted(required - keys):
        errors.append(f"missing field: {missing}")
    for extra in sorted(keys - set(PROVIDER_KEYS)):
        if extra == "provenance":
            errors.append("provenance is pipeline-owned; provider must not return it")
        else:
            errors.append(f"unexpected field: {extra}")
    if errors:
        return errors

    if obj["schema"] != READ_SCHEMA_VERSION:
        errors.append(f"schema must be {READ_SCHEMA_VERSION}")
    if obj["readiness"] not in READINESS_VALUES:
        errors.append("readiness must be ready|not_ready")
    if obj["mode"] not in MODE_VALUES:
        errors.append("mode must be direct|conditional|consultative")
    if not isinstance(obj["judgment"], str) or not obj["judgment"].strip():
        errors.append("judgment must be a non-empty string")
    for key in ("premise", "recommendation_summary"):
        if not isinstance(obj[key], str):
            errors.append(f"{key} must be a string")
    for key in ("unknowns", "change_conditions", "next_steps"):
        errors.extend(_string_list_errors(obj[key], key, MAX_SIMPLE_ITEMS))
    errors.extend(_string_list_errors(obj.get("cautions"), "cautions", MAX_CAUTIONS))
    errors.extend(_basis_errors(obj["known_basis"]))
    language = obj.get("language")
    if language is not None and (not isinstance(language, str)
                                 or not _LANGUAGE_RE.match(language)):
        errors.append("language must be a BCP47 tag")
    # Honesty guard on free text (known_basis user facts are exempt).
    for key in ("judgment", "premise", "recommendation_summary"):
        errors.extend(_precision_errors(obj[key], key))
    for key in ("unknowns", "change_conditions", "next_steps", "cautions"):
        errors.extend(_precision_list_errors(obj[key], key))
    errors.extend(_precision_basis_errors(obj["known_basis"]))
    return errors


def assemble_stored_read(provider_obj: dict, long_term_context_used: bool,
                         prompt_sha256: str, usage: dict) -> dict:
    """Build the stored local.read.v1 object from a VALIDATED provider read.

    Callers must run validate_provider_read first (or treat this module's
    combined parse_validate helper). Provenance is added only here.
    """
    stored = dict(provider_obj)
    stored["provenance"] = {
        "long_term_context_used": bool(long_term_context_used),
        "prompt_sha256": prompt_sha256,
        "usage": dict(usage or {}),
    }
    return stored


def validate_stored_read(obj: Any) -> list[str]:
    """Validate the full stored shape (provider shape + provenance)."""
    errors: list[str] = []
    if not isinstance(obj, dict):
        return ["stored read is not a JSON object"]
    keys = set(obj.keys())
    required = set(FULL_KEYS) - set(OPTIONAL_PROVIDER_KEYS)
    for missing in sorted(required - keys):
        errors.append(f"missing field: {missing}")
    for extra in sorted(keys - set(FULL_KEYS)):
        errors.append(f"unexpected field: {extra}")
    if any(e.startswith(("missing field", "unexpected field")) for e in errors):
        return errors
    provenance = obj.get("provenance")
    if not isinstance(provenance, dict):
        return ["provenance must be an object"]
    pkeys = set(provenance.keys())
    if pkeys != {"long_term_context_used", "prompt_sha256", "usage"}:
        errors.append("provenance keys must be exactly long_term_context_used/prompt_sha256/usage")
    else:
        if not isinstance(provenance["long_term_context_used"], bool):
            errors.append("provenance.long_term_context_used must be boolean")
        if not isinstance(provenance["prompt_sha256"], str) \
                or not _SHA256_RE.match(provenance["prompt_sha256"]):
            errors.append("provenance.prompt_sha256 must be a 64-char hex digest")
        if not isinstance(provenance["usage"], dict):
            errors.append("provenance.usage must be an object")
    provider_view = {k: v for k, v in obj.items() if k != "provenance"}
    errors.extend(validate_provider_read(provider_view))
    return errors


def parse_and_validate(content: str | bytes) -> tuple[dict | None, list[str]]:
    """Combined strict parse + provider-shape validation."""
    try:
        obj = parse_provider_read(content)
    except ValueError as exc:
        return None, [f"invalid JSON: {exc}"]
    errors = validate_provider_read(obj)
    if errors:
        return None, errors
    return obj, []


# ---- internals -----------------------------------------------------------

def _string_list_errors(value: Any, key: str, limit: int) -> list[str]:
    if value is None:
        return []
    if not isinstance(value, list):
        return [f"{key} must be an array of strings"]
    errors: list[str] = []
    if len(value) > limit:
        errors.append(f"{key} exceeds {limit} items")
    for item in value:
        if not isinstance(item, str) or not item.strip():
            errors.append(f"{key} items must be non-empty strings")
            break
    return errors


def _basis_errors(value: Any) -> list[str]:
    if not isinstance(value, list):
        return ["known_basis must be an array"]
    errors: list[str] = []
    if len(value) > MAX_BASIS_ITEMS:
        errors.append(f"known_basis exceeds {MAX_BASIS_ITEMS} items")
    for item in value:
        if not isinstance(item, dict) or set(item.keys()) != {"text", "kind"}:
            errors.append("known_basis items must be objects with exactly text/kind")
            continue
        if not isinstance(item["text"], str) or not item["text"].strip():
            errors.append("known_basis text must be a non-empty string")
        if item["kind"] not in BASIS_KINDS:
            errors.append("known_basis kind must be user_fact|model_inference|unverified")
    return errors


def _precision_errors(text: Any, where: str) -> list[str]:
    if not isinstance(text, str):
        return []
    if _PERCENT_RE.search(text) and not any(m in text.lower() for m in _HEDGE_MARKERS):
        return [f"{where}: bare percentage without a hedge/range marker "
                f"(figures must be user-sourced or explicitly hedged)"]
    return []


def _precision_list_errors(value: Any, where: str) -> list[str]:
    if not isinstance(value, list):
        return []
    errors: list[str] = []
    for index, item in enumerate(value):
        if isinstance(item, str):
            errors.extend(f"{where}[{index}]: {e}"
                          for e in _precision_errors(item, "item"))
    return errors


def _precision_basis_errors(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []
    errors: list[str] = []
    for index, item in enumerate(value):
        # user facts may carry exact figures; inferences and unverified
        # items may not
        if isinstance(item, dict) and item.get("kind") in ("model_inference", "unverified"):
            errors.extend(f"known_basis[{index}]: {e}"
                          for e in _precision_errors(item.get("text"), "item"))
    return errors
