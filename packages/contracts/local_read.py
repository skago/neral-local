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
  text); in that context the language field is REQUIRED and must match —
  missing, null, or a mismatched tag (a Chinese question answered with
  language=en) are all contract failures (R2). Without a pipeline
  context the field stays optional, exactly as the JSON Schema says;

R4 user_fact quote-equality rule (LOCAL-P1-UX-PARITY-01-R4, tightening
R3): ``user_fact.text`` must EQUAL the normalized ``source_quote``
(whitespace-collapsed) — "the quote exists in the user text" alone never
proves the basis, because a model can invent a claim and staple a real
quote to it. Model rewrites cannot be labeled user_fact; UI-level
annotations belong outside the fact text. Figures/units coverage is
subsumed by the equality and kept as defense in depth.

R3 user_fact verifiable-source rule (LOCAL-P1-UX-PARITY-01-R3):
- with the pipeline context ``user_inputs`` (problem / angle /
  confirmed supplements — the exact texts the prompt was built from),
  every ``known_basis`` item of kind ``user_fact`` MUST carry
  ``source_quote`` + ``source_kind`` (+ ``source_input_sequence`` for
  supplements) whose quote verbatim exists in the referenced user text;
- every precise figure in the item text must appear in the quote
  TOGETHER WITH its unit (numbers are never legalized by a bare digit
  match);
- a user_fact without a provable quote is a contract failure
  (``analysis.schema_invalid``); the provider's ``kind`` label alone
  never exempts the precision guard;
- items that cannot be proven must be ``model_inference`` or
  ``unverified`` (and then follow the precision guard like all
  non-user_fact text).

R3 precision guard (per-figure hedges):
- percentages recognize ASCII ``%`` AND full-width ``％``;
- English hedge markers match on word boundaries only (``Orange`` and
  ``strange`` never satisfy ``range``);
- a hedge marker only clears the precise figure in ITS OWN clause
  (clauses split on sentence/comma punctuation): one hedged figure never
  legalizes another unhedged figure in the same string;
- pattern classes: percentages, x/10 or x/100 scores, explicit score
  wording, headcounts (N 人/名/位), age (N 岁), deadlines (N 天/周/个月内,
  M月D日前), bare decimals (0.75), and confidence-worded numbers. Exact
  figures are legal ONLY inside known_basis items of kind ``user_fact``
  (with the verifiable-source rule above); prose restatement of a user
  number must carry a hedge marker like other figures.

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
    ("percentage", re.compile(r"\d+(?:\.\d+)?\s*[％%]")),
    ("score-fraction", re.compile(r"\b\d+(?:\.\d+)?\s*/\s*(?:10|100)\b")),
    ("score-worded", re.compile(
        r"(?:评分|得分|打分|score)[^\d%％]{0,6}\d+(?:\.\d+)?", re.IGNORECASE)),
    ("headcount", re.compile(r"\d+\s*(?:人|名|位)")),
    ("age", re.compile(r"\d+\s*岁")),
    ("deadline-relative", re.compile(
        r"\d+\s*(?:天|日|周|星期|个月|个月以内|月|年)\s*(?:内|之内|以内|前|之前)")),
    ("deadline-date", re.compile(r"\d+\s*月\s*\d+\s*[日号]\s*(?:前|之前)")),
    ("decimal-confidence", re.compile(r"\b0\.\d+\b")),
    ("confidence-worded", re.compile(
        r"(?:置信度|把握|信心|概率|confidence|probability|certainty)"
        r"[^\d%％]{0,8}\d+(?:\.\d+)?", re.IGNORECASE)),
)
# R4: hedges bind PER FIGURE by PROXIMITY and DIRECTION. A hedge clears
# the figure it directly modifies only: a pre-marker (约/大约/roughly/…)
# must sit BEFORE the figure and a post-marker (左右/范围/…/suggested
# trailing) AFTER it, within a small character window, with NO clause
# punctuation and NO other precise figure between hedge and figure. One
# hedged figure therefore never legalizes another, and a distant hedge
# never crosses a comma to rescue a number.
_PRE_HEDGE_ZH = ("大约", "约", "大致", "大概", "估算", "估计", "接近")
_POST_HEDGE_ZH = ("左右", "上下", "范围", "区间", "量级", "以内", "之内")
# English markers match on WORD BOUNDARIES only: `Orange`/`strange` must
# never satisfy `range` (R3), and they act as PRE-markers (R4).
_HEDGE_MARKERS_EN = re.compile(
    r"\b(?:roughly|approximately|approx|about|range|ranges|ranging|estimate"
    r"|estimates|estimated|order\s+of|suggested)\b", re.IGNORECASE)
# Clause punctuation: a barrier between hedge and figure breaks binding.
_CLAUSE_SPLIT = re.compile(r"[，。；！？、,;!?…\n]")
_HEDGE_WINDOW = 6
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
    user_inputs: dict | None = None,
) -> list[str]:
    """Validate the provider-facing shape (everything except provenance).

    Returns a list of stable error strings; empty means valid. Never
    raises — missing/null optional fields produce errors, not KeyError.

    R3: ``user_inputs`` (the pipeline context) is ``{"problem": str,
    "angle": str, "supplements": {sequence: text}}`` — the exact user
    texts the prompt was built from. In that context every
    ``known_basis`` item of kind ``user_fact`` MUST carry a verifiable
    ``source_quote`` (+ ``source_kind``, and ``source_input_sequence``
    for supplements) that actually exists in the referenced input, with
    each precise figure quoted together with its unit. An unprovable
    user_fact is a contract failure; the provider's ``kind`` label alone
    never exempts the precision guard.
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

    errors.extend(_user_fact_source_errors(obj["known_basis"], user_inputs))

    # R2: in the pipeline validation context (expected_language given)
    # the language field is REQUIRED and must match — missing, null, or
    # mismatched tags are all contract failures. The general schema keeps
    # language optional; this context rule is the documented narrowing.
    if expected_language is not None:
        if "language" not in obj or obj["language"] is None:
            errors.append(
                "language is required and must match the user's primary "
                f"language {expected_language!r}")
        elif not language_matches(obj["language"], expected_language):
            errors.append(
                f"language {obj['language']!r} does not match the user's "
                f"primary language {expected_language!r}")
    # Honesty guard on free text: ONLY known_basis user_fact items may
    # carry exact figures (R2 — no cross-semantic token exemption).
    for key in ("judgment", "premise", "recommendation_summary"):
        errors.extend(_precision_errors(obj[key], key))
    for key in ("unknowns", "change_conditions", "next_steps", "cautions"):
        errors.extend(_precision_list_errors(obj.get(key), key))
    errors.extend(_precision_basis_errors(obj["known_basis"]))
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
    user_inputs: dict | None = None,
) -> tuple[dict | None, list[str]]:
    """Combined strict parse + provider-shape validation."""
    try:
        obj = parse_provider_read(content)
    except ValueError as exc:
        return None, [f"invalid JSON: {exc}"]
    errors = validate_provider_read(obj, expected_language, user_inputs)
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


BASIS_SOURCE_KEYS = ("source_quote", "source_kind", "source_input_sequence")
SOURCE_KIND_VALUES = ("problem", "angle", "supplement")


def _basis_errors(value: Any, limit: int) -> list[str]:
    if not isinstance(value, list):
        return ["known_basis must be an array"]
    errors: list[str] = []
    if len(value) > limit:
        errors.append(f"known_basis exceeds {limit} items")
    for index, item in enumerate(value):
        where = f"known_basis[{index}]"
        if not isinstance(item, dict):
            errors.append(f"{where}: must be an object with text/kind")
            continue
        keys = set(item.keys())
        extra = keys - {"text", "kind"} - set(BASIS_SOURCE_KEYS)
        if extra:
            errors.append(
                f"{where}: may only carry text/kind plus "
                "source_quote/source_kind/source_input_sequence")
            continue
        # R4 fail-closed: verify the REQUIRED keys exist BEFORE any field
        # access — a provider JSON with {}, null fields, arrays, wrong
        # types, or missing text/kind can never raise KeyError/TypeError;
        # everything returns a stable validation error.
        if "text" not in keys or "kind" not in keys:
            errors.append(f"{where}: requires both text and kind")
            continue
        text = item["text"]
        if not isinstance(text, str) or not text.strip():
            errors.append(f"{where}: text must be a non-empty string")
        elif len(text) > MAX_BASIS_TEXT_LENGTH:
            errors.append(f"{where}: text exceeds {MAX_BASIS_TEXT_LENGTH} characters")
        if item["kind"] not in BASIS_KINDS:
            errors.append(f"{where}: kind must be user_fact|model_inference|unverified")
        # structural shape of the R3 source fields
        quote = item.get("source_quote")
        if "source_quote" in item \
                and (not isinstance(quote, str) or not quote.strip()
                     or len(quote) > MAX_BASIS_TEXT_LENGTH):
            errors.append("source_quote must be a non-empty string of at "
                          f"most {MAX_BASIS_TEXT_LENGTH} characters")
        skind = item.get("source_kind")
        if "source_kind" in item and skind not in SOURCE_KIND_VALUES:
            errors.append("source_kind must be problem|angle|supplement")
        seq = item.get("source_input_sequence")
        if "source_input_sequence" in item \
                and (not isinstance(seq, int) or isinstance(seq, bool)
                     or seq < 1):
            errors.append("source_input_sequence must be a positive integer")
        if item.get("kind") != "user_fact" \
                and set(item.keys()) & set(BASIS_SOURCE_KEYS):
            errors.append("source fields are only valid on user_fact items")
    return errors


def _figure_spans(text: str) -> list[str]:
    """ALL precise-figure matches (hedged or not) — used to require that
    a user_fact's figures are quoted together with their units."""
    spans: list[str] = []
    for _, pattern in _PRECISION_PATTERNS:
        spans.extend(m.group(0) for m in pattern.finditer(text))
    return spans


def _user_fact_source_errors(value: Any, user_inputs: dict | None) -> list[str]:
    """R3 verifiable-source rule for user_fact basis items.

    With a pipeline context (``user_inputs``), every user_fact MUST carry
    source_quote/source_kind whose quote actually exists in the
    referenced user text, and every precise figure in the item text must
    appear in the quote together with its unit. Without a context (stored
    reads being re-validated) only the structural shape applies.
    """
    if not isinstance(value, list) or user_inputs is None:
        return []
    errors: list[str] = []
    supplements = user_inputs.get("supplements") or {}
    for index, item in enumerate(value):
        if not isinstance(item, dict) or item.get("kind") != "user_fact":
            continue
        where = f"known_basis[{index}]"
        quote = item.get("source_quote")
        if not isinstance(quote, str) or not quote.strip():
            errors.append(f"{where}: user_fact requires a source_quote "
                          f"proving it came from the user's own text; "
                          f"unprovable claims must be model_inference or "
                          f"unverified")
            continue
        skind = item.get("source_kind")
        if skind not in SOURCE_KIND_VALUES:
            errors.append(f"{where}: user_fact requires source_kind "
                          f"(problem|angle|supplement)")
            continue
        if skind == "supplement":
            seq = item.get("source_input_sequence")
            if not isinstance(seq, int) or isinstance(seq, bool):
                errors.append(f"{where}: supplement-sourced user_fact "
                              f"requires source_input_sequence")
                continue
            source_text = str(supplements.get(seq, ""))
        else:
            source_text = str(user_inputs.get(skind, "") or "")
        quote_trimmed = quote.strip()
        if quote_trimmed not in source_text:
            errors.append(f"{where}: source_quote does not exist in the "
                          f"user's {skind} text")
            continue
        # R4 quote-equality: the fact text must BE the quoted user text
        # (normalized whitespace) — no model rewriting, no semantic
        # inference, no invented attachments to a real quote.
        norm_text = _normalized_text(str(item.get("text", "")))
        norm_quote = _normalized_text(quote_trimmed)
        if norm_text != norm_quote:
            errors.append(
                f"{where}: user_fact.text must equal the normalized "
                f"source_quote; rewritten or unrelated claims must be "
                f"model_inference or unverified")
            continue
        # defense in depth: precise figures must be quoted WITH units
        # (subsumed by equality, kept explicit)
        for span in _figure_spans(str(item.get("text", ""))):
            if span not in quote_trimmed:
                errors.append(
                    f"{where}: precise figure ({span.strip()}) is not "
                    f"covered by the quoted user text")
    return errors


def _normalized_text(text: str) -> str:
    """Mechanical, deterministic normalization: strip + collapse
    internal whitespace. Never semantic."""
    return " ".join(text.split())


def _hedge_candidates(text: str) -> list[tuple[int, int, str]]:
    """(start, end, direction) for every hedge marker in the text."""
    spans: list[tuple[int, int, str]] = []
    for marker in _PRE_HEDGE_ZH:
        for m in re.finditer(re.escape(marker), text):
            spans.append((m.start(), m.end(), "pre"))
    for m in _HEDGE_MARKERS_EN.finditer(text):
        spans.append((m.start(), m.end(), "pre"))
    for marker in _POST_HEDGE_ZH:
        for m in re.finditer(re.escape(marker), text):
            spans.append((m.start(), m.end(), "post"))
    return spans


def _figure_positions(text: str) -> list[tuple[int, int]]:
    positions: list[tuple[int, int]] = []
    for _, pattern in _PRECISION_PATTERNS:
        positions.extend(m.span() for m in pattern.finditer(text))
    return positions


def _unhedged_figure_spans(text: str) -> list[str]:
    """R4: each precision match is judged independently — a hedge clears
    it only when the hedge directly modifies it (right direction, within
    the window, no clause punctuation and no other figure in between)."""
    figures = sorted(set(_figure_positions(text)))
    hedges = _hedge_candidates(text)
    bound_set: set[tuple[int, int]] = set()
    for fstart, fend in figures:
        for hstart, hend, direction in hedges:
            if direction == "pre" and hend <= fstart:
                gap = text[hend:fstart]
            elif direction == "post" and hstart >= fend:
                gap = text[fend:hstart]
            else:
                continue
            if len(gap) > _HEDGE_WINDOW or _CLAUSE_SPLIT.search(gap):
                continue
            # no OTHER precise figure may sit between hedge and figure
            blocked = any(
                (hend <= fs and fe <= fstart) if direction == "pre"
                else (fend <= fs and fe <= hstart)
                for fs, fe in figures if (fs, fe) != (fstart, fend))
            if not blocked:
                bound_set.add((fstart, fend))
                break
    # a range connector (– — - ~ ～ 至 到, optionally spaced) makes both
    # ends share the same hedge: "40%–50% 区间" bounds 40% through 50%
    def _connected(gap: str) -> bool:
        return bool(gap) and all(ch in " \t–—-~～至到" for ch in gap)

    changed = True
    while changed:
        changed = False
        for astart, aend in list(bound_set):
            for bstart, bend in figures:
                if (bstart, bend) in bound_set:
                    continue
                if aend <= bstart and _connected(text[aend:bstart]):
                    bound_set.add((bstart, bend))
                    changed = True
                elif bend <= astart and _connected(text[bend:astart]):
                    bound_set.add((bstart, bend))
                    changed = True
    unhedged = [text[fs:fe] for fs, fe in figures if (fs, fe) not in bound_set]
    return unhedged


def _precision_errors(text: Any, where: str) -> list[str]:
    """Hard precision guard for the pattern classes above.

    A match passes ONLY when ITS OWN clause carries a hedge/range marker
    (R3). Chinese numeral quantities are NOT matched here — that gap is
    the disclosed soft boundary, not a hard guarantee.
    """
    if not isinstance(text, str):
        return []
    spans = _unhedged_figure_spans(text)
    if not spans:
        return []
    shown = "；".join(s.strip() for s in spans)
    return [f"{where}: unhedged precise figure ({shown}) — exact figures "
            f"are only allowed in known_basis user_fact items or with an "
            f"explicit hedge/range marker"]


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
