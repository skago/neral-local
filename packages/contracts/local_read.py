"""local.read.v1 — the Local structured analysis contract validator.

LOCAL-P1-UX-PARITY-01 (R1-hardened). Pure-stdlib strict validation of one
structured analysis result (packages/contracts/schemas/local-read-v1.schema.json
is the documentary JSON Schema of the STORED shape). The provider returns
the read WITHOUT provenance; the pipeline validates that shape here, then
assembles the stored read by adding pipeline-owned provenance.

R1 contract-consistency guarantees (LOCAL-P1-UX-PARITY-01-R1):
- field specs are ONE table mirrored field-by-field against the JSON
  Schema (required/type/maxLength/maxItems/enums); a unit test asserts
  the parity, and no validation path can raise KeyError on missing or
  null optional fields;
- ``cautions``/``language`` may be absent, but when present a null value
  is a type error exactly like the JSON Schema;
- required arrays passed as null are rejected;
- the pipeline passes the EXPECTED language (detected from the user's
  text) and the validator rejects a read whose declared language does
  not match (a Chinese question cannot be answered with language=en);
- precision guard: percentages, x/10 or x/100 scores, explicit score
  wording, headcounts (N 人/名/位), deadlines (N 天/周/个月内, M月D日前),
  bare decimals (0.75), and confidence-worded numbers are rejected
  unless the SAME string carries a hedge/range marker or every matched
  number appears in the user's own text (``user_numbers``, extracted by
  the pipeline). known_basis ``user_fact`` items stay exempt.

HARD vs SOFT guarantee boundary (disclosed): the precision guard is a
hard guarantee ONLY for the pattern classes listed above; numbers in
forms not matched by those patterns (e.g. Chinese-numeral quantities
like 四十, or unpatterned phrasing) remain a SOFT, prompt-guided
constraint. The module docstring, RUN_RECORD, and delivery report state
this narrowing; it is not claimed as a blanket ban on all invented
numbers.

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

MAX_NEXT_STEPS = 5
MAX_BASIS_ITEMS = 20
MAX_SIMPLE_ITEMS = 20
MAX_CAUTIONS = 10
MAX_JUDGMENT_LENGTH = 4000
MAX_PREMISE_LENGTH = 2000
MAX_RECOMMENDATION_LENGTH = 2000
MAX_BASIS_TEXT_LENGTH = 1000

# One spec table per provider-facing field. ``kind`` drives validation:
#   const  — must equal READ_SCHEMA_VERSION
#   enum   — value in ``values``
#   str    — string, min length 1 (after strip) when ``nonempty``
#   strlist— array of non-empty strings, at most ``max_items``
#   basis  — array of {text, kind} items, at most ``max_items``
# This table is mirrored field-by-field against
# local-read-v1.schema.json; tests/runtime/test_p1_ux_parity.py asserts
# the parity (required/type/maxLength/maxItems/enum per field).
FIELD_SPECS: tuple[dict[str, Any], ...] = (
    {"key": "schema", "required": True, "kind": "const"},
    {"key": "readiness", "required": True, "kind": "enum",
     "values": READINESS_VALUES},
    {"key": "mode", "required": True, "kind": "enum", "values": MODE_VALUES},
    {"key": "judgment", "required": True, "kind": "str", "nonempty": True,
     "max_length": MAX_JUDGMENT_LENGTH},
    {"key": "premise", "required": True, "kind": "str", "nonempty": False,
     "max_length": MAX_PREMISE_LENGTH},
    {"key": "known_basis", "required": True, "kind": "basis",
     "max_items": MAX_BASIS_ITEMS},
    {"key": "unknowns", "required": True, "kind": "strlist",
     "max_items": MAX_SIMPLE_ITEMS},
    {"key": "change_conditions", "required": True, "kind": "strlist",
     "max_items": MAX_SIMPLE_ITEMS},
    {"key": "next_steps", "required": True, "kind": "strlist",
     "max_items": MAX_NEXT_STEPS},
    {"key": "recommendation_summary", "required": True, "kind": "str",
     "nonempty": False, "max_length": MAX_RECOMMENDATION_LENGTH},
    {"key": "cautions", "required": False, "kind": "strlist",
     "max_items": MAX_CAUTIONS},
    {"key": "language", "required": False, "kind": "str", "nonempty": False,
     "max_length": 35,  # RFC 5646 language-tag length convention
     "pattern": _LANGUAGE_RE, "pattern_error": "language must be a BCP47 tag"},
)

# --- precision guard patterns (Arabic-numeral forms only; see module
# docstring for the hard/soft boundary) ------------------------------------
_PRECISION_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("percentage", re.compile(r"\d+(?:\.\d+)?\s*%")),
    ("score-fraction", re.compile(r"\b\d+(?:\.\d+)?\s*/\s*(?:10|100)\b")),
    ("score-worded", re.compile(
        r"(?:评分|得分|打分|score)[^\d%]{0,6}\d+(?:\.\d+)?", re.IGNORECASE)),
    ("headcount", re.compile(r"\d+\s*(?:人|名|位)")),
    ("age", re.compile(r"\d+\s*岁")),
    ("deadline-relative", re.compile(
        r"\d+\s*(?:天|日|周|星期|个月|个月以内|月|年)\s*(?:内|之内|以内|前|之前)")),
    ("deadline-date", re.compile(r"\d+\s*月\s*\d+\s*[日号]\s*(?:前|之前)")),
    ("decimal-confidence", re.compile(r"\b0\.\d+\b")),
    ("confidence-worded", re.compile(
        r"(?:置信度|把握|信心|概率|confidence|probability|certainty)"
        r"[^\d%]{0,8}\d+(?:\.\d+)?", re.IGNORECASE)),
)
_HEDGE_MARKERS = (
    "约", "左右", "大致", "大概", "范围", "区间", "量级", "估算", "估计",
    "建议范围", "roughly", "approximately", "approx", "about ", "range",
    "estimate", "order of", "suggested",
)
_NUMBER_TOKEN_RE = re.compile(r"\d+(?:\.\d+)?")


def extract_user_numbers(*texts: str) -> frozenset[str]:
    """Numeric tokens that appear in the USER's own text.

    Figures matching these tokens are user-sourced and exempt from the
    precision guard everywhere (restating a user's number is not
    inventing it).
    """
    tokens: set[str] = set()
    for text in texts:
        if text:
            tokens.update(_NUMBER_TOKEN_RE.findall(text))
    return frozenset(tokens)


def normalize_language_tag(tag: str) -> str | None:
    trimmed = tag.strip()
    if not _LANGUAGE_RE.match(trimmed):
        return None
    parts = trimmed.split("-")
    primary = parts[0].lower()
    tail = [p if len(p) == 4 and p[0].isalpha() else p.upper() for p in parts[1:]]
    return "-".join([primary] + tail)


def language_matches(declared: Any, expected: str) -> bool:
    """Exact normalized-tag match. A Chinese question must not accept
    language=en; zh-CN does not silently accept zh-TW either (the prompt
    asked for one specific script)."""
    if not isinstance(declared, str):
        return False
    declared_norm = normalize_language_tag(declared)
    expected_norm = normalize_language_tag(expected)
    return declared_norm is not None and declared_norm == expected_norm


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


def validate_provider_read(
    obj: Any,
    expected_language: str | None = None,
    user_numbers: frozenset[str] | None = None,
) -> list[str]:
    """Validate the provider-facing shape (everything except provenance).

    Returns a list of stable error strings; empty means valid. Never
    raises — missing/null optional fields produce errors, not KeyError.
    """
    errors: list[str] = []
    if not isinstance(obj, dict):
        return ["read is not a JSON object"]
    keys = set(obj.keys())
    spec_by_key = {spec["key"]: spec for spec in FIELD_SPECS}
    required = {spec["key"] for spec in FIELD_SPECS if spec["required"]}
    for missing in sorted(required - keys):
        errors.append(f"missing field: {missing}")
    for extra in sorted(keys - set(PROVIDER_KEYS)):
        if extra == "provenance":
            errors.append("provenance is pipeline-owned; provider must not return it")
        else:
            errors.append(f"unexpected field: {extra}")
    if errors:
        return errors

    for spec in FIELD_SPECS:
        key = spec["key"]
        # required keys are guaranteed present by the early-return above;
        # optional keys may be absent — absence is valid, null is not
        if key not in obj:
            continue
        value = obj[key]
        kind = spec["kind"]
        if kind == "const":
            if value != READ_SCHEMA_VERSION:
                errors.append(f"schema must be {READ_SCHEMA_VERSION}")
        elif kind == "enum":
            if value not in spec["values"]:
                errors.append(f"{key} must be {'|'.join(spec['values'])}")
        elif kind == "str":
            if not isinstance(value, str):
                errors.append(f"{key} must be a string")
                continue
            if spec.get("nonempty") and not value.strip():
                errors.append(f"{key} must be a non-empty string")
            if len(value) > spec["max_length"]:
                errors.append(f"{key} exceeds {spec['max_length']} characters")
            # (spec access above uses required spec fields only; every
            # "str" spec carries max_length — see FIELD_SPECS)
            pattern = spec.get("pattern")
            if pattern is not None and not pattern.match(value):
                errors.append(spec["pattern_error"])
        elif kind == "strlist":
            errors.extend(_string_list_errors(value, key, spec["max_items"]))
        elif kind == "basis":
            errors.extend(_basis_errors(value, spec["max_items"]))

    if expected_language is not None and "language" in obj:
        if not language_matches(obj["language"], expected_language):
            errors.append(
                f"language {obj['language']!r} does not match the user's "
                f"primary language {expected_language!r}")
    # Honesty guard on free text (known_basis user facts and numbers that
    # appear in the user's own text are exempt).
    numbers = user_numbers or frozenset()
    for key in ("judgment", "premise", "recommendation_summary"):
        errors.extend(_precision_errors(obj[key], key, numbers))
    for key in ("unknowns", "change_conditions", "next_steps", "cautions"):
        errors.extend(_precision_list_errors(obj.get(key), key, numbers))
    errors.extend(_precision_basis_errors(obj["known_basis"], numbers))
    return errors


def assemble_stored_read(provider_obj: dict, long_term_context_used: bool,
                         prompt_sha256: str, usage: dict) -> dict:
    """Build the stored local.read.v1 object from a VALIDATED provider read.

    Callers must run validate_provider_read first (or treat
    parse_and_validate as the combined helper). Provenance is added only
    here.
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


def parse_and_validate(
    content: str | bytes,
    expected_language: str | None = None,
    user_numbers: frozenset[str] | None = None,
) -> tuple[dict | None, list[str]]:
    """Combined strict parse + provider-shape validation."""
    try:
        obj = parse_provider_read(content)
    except ValueError as exc:
        return None, [f"invalid JSON: {exc}"]
    errors = validate_provider_read(obj, expected_language, user_numbers)
    if errors:
        return None, errors
    return obj, []


# ---- internals -----------------------------------------------------------

def _string_list_errors(value: Any, key: str, limit: int) -> list[str]:
    if not isinstance(value, list):
        # covers null, strings, numbers — same verdict as the JSON Schema
        return [f"{key} must be an array of strings"]
    errors: list[str] = []
    if len(value) > limit:
        errors.append(f"{key} exceeds {limit} items")
    for item in value:
        if not isinstance(item, str) or not item.strip():
            errors.append(f"{key} items must be non-empty strings")
            break
    return errors


def _basis_errors(value: Any, limit: int) -> list[str]:
    if not isinstance(value, list):
        return ["known_basis must be an array"]
    errors: list[str] = []
    if len(value) > limit:
        errors.append(f"known_basis exceeds {limit} items")
    for item in value:
        if not isinstance(item, dict) or set(item.keys()) != {"text", "kind"}:
            errors.append("known_basis items must be objects with exactly text/kind")
            continue
        text = item["text"]
        if not isinstance(text, str) or not text.strip():
            errors.append("known_basis text must be a non-empty string")
        elif len(text) > MAX_BASIS_TEXT_LENGTH:
            errors.append(f"known_basis text exceeds {MAX_BASIS_TEXT_LENGTH} characters")
        if item["kind"] not in BASIS_KINDS:
            errors.append("known_basis kind must be user_fact|model_inference|unverified")
    return errors


def _has_hedge(text: str) -> bool:
    lowered = text.lower()
    return any(marker in lowered for marker in _HEDGE_MARKERS)


def _precision_errors(text: Any, where: str,
                      user_numbers: frozenset[str]) -> list[str]:
    """Hard precision guard for the pattern classes above.

    A match passes ONLY when the string carries a hedge/range marker or
    EVERY matched number is one the user wrote (user_numbers). Chinese
    numeral quantities are NOT matched here — that gap is the disclosed
    soft boundary, not a hard guarantee.
    """
    if not isinstance(text, str):
        return []
    matches = [m.group(0) for _, pattern in _PRECISION_PATTERNS
               if (m := pattern.search(text))]
    if not matches:
        return []
    if _has_hedge(text):
        return []
    for match in matches:
        for number in _NUMBER_TOKEN_RE.findall(match):
            if number not in user_numbers:
                return [f"{where}: unhedged precise figure ({match.strip()}) "
                        f"without user basis (figures must be user-sourced "
                        f"or explicitly hedged)"]
    return []


def _precision_list_errors(value: Any, where: str,
                           user_numbers: frozenset[str]) -> list[str]:
    if not isinstance(value, list):
        return []
    errors: list[str] = []
    for index, item in enumerate(value):
        if isinstance(item, str):
            errors.extend(f"{where}[{index}]: {e}"
                          for e in _precision_errors(item, "item", user_numbers))
    return errors


def _precision_basis_errors(value: Any,
                            user_numbers: frozenset[str]) -> list[str]:
    if not isinstance(value, list):
        return []
    errors: list[str] = []
    for index, item in enumerate(value):
        # user facts may carry exact figures; inferences and unverified
        # items may not
        if isinstance(item, dict) and item.get("kind") in ("model_inference", "unverified"):
            errors.extend(f"known_basis[{index}]: {e}" for e in _precision_errors(
                item.get("text"), "item", user_numbers))
    return errors
