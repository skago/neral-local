"""LOCAL-P1-MVP S2: real provider-backed Decision pipeline (production).

Replaces the scripted/demo analysis in the Decision workflow. The
`analyze` (and provider-backed `review`) step calls
providers.openai_compat.chat_completion through
providers.config.build_config — the key is read from the macOS Keychain
(com.neral.local, account provider-<vault_id>) at call time and exists
only in request memory: never argv/env/files/logs. Prompt text is built
in memory and persisted only as prompt_sha256 (B-27/B-33 zero-leak:
key, nonce, and prompt never appear in logs/vault/export/backup).

Budget (B BudgetLedger pattern): exactly ONE billed provider call per
action; the ledger refuses any further call. Cancellable: cancel_check
is passed through to the adapter (honored before dispatch and between
stream frames). No silent fallback, no silent retry: a provider failure
raises a typed PipelineError and persists NOTHING — a Decision can never
silently fabricate an analysis or half-commit.

LOCAL-P1-UX-PARITY-01 adds the structured analysis contract
(`local.read.v1`, packages/contracts/local_read.py): with
``structured=True`` the analyze step asks the provider for strict JSON in
the user's primary language, validates it against the contract, and
persists a versioned ``analysis.structured`` event. Parse or schema
failures surface as typed errors with zero partial persistence and no
automatic retry. Legacy free-text summaries stay readable and are marked
``legacy=true``; old records are never rewritten. Re-analysis (a new
angle or a user-confirmed supplement) appends a new revision and keeps
every prior read.

Persistence goes through the accepted D vault mutation coordinator
(append_decision_event). `provider_call` is the injected provider
boundary seam (D packet §4.3 pattern): tests inject a fake; production
uses the real adapter.
"""
from __future__ import annotations

import hashlib
import re
import threading
import uuid
from pathlib import Path
from typing import Callable, Any, NamedTuple

from packages.contracts.local_read import (
    READ_SCHEMA_VERSION, assemble_stored_read, parse_and_validate,
)
from providers.config import build_config, read_provider
from apps.core.neral_core.keychain import KeychainError
from providers.openai_compat import ProviderConfig, ProviderError, chat_completion
from storage.filesystem.neral_vault import projections
from storage.filesystem.neral_vault.coordinator import (
    append_decision_event, resume as coordinator_resume,
)
from storage.filesystem.neral_vault.canonical import canonical_bytes, sha256_hex
from storage.filesystem.neral_vault.errors import (
    CorruptionError, IdempotencyConflict, LockError, SchemaVersionError,
)
from storage.filesystem.neral_vault.events import parse_log, utc_now
from storage.filesystem.neral_vault import io_durable
from storage.filesystem.neral_vault.vault import Vault

import os
import stat

CANCEL_CHECK = Callable[[], bool]
PROVIDER_CALL = Callable[[str, CANCEL_CHECK | None], dict]

# Event type of one structured analysis result (append-only; one event
# per revision, never overwritten).
ANALYSIS_STRUCTURED_TYPE = "analysis.structured"

# Instruction template for the analysis step. NEVER persisted or logged;
# only its sha256 (with the problem text) is recorded on the event.
ANALYSIS_TEMPLATE = (
    "You are a local decision-support assistant. Analyze the following "
    "decision problem. Produce: (1) a short restatement, (2) key options, "
    "(3) trade-offs, (4) a recommendation with confidence. Be concise.\n\n"
    "Problem title: {title}\nProblem: {problem}\n"
)
REVIEW_TEMPLATE = (
    "You are a local decision-support assistant. Review the recorded "
    "decision outcome against the earlier analysis. Produce: (1) whether "
    "the outcome matches the recommendation, (2) risks or follow-ups. "
    "Be concise.\n\nProblem title: {title}\nProblem: {problem}\n"
    "Decision: {decision}\nOutcome: {outcome}\nAnalysis: {analysis}\n"
)

# Target-language phrases for the structured prompt (the provider must
# return every value in the user's primary language).
LANGUAGE_PHRASES = {
    "zh-CN": "Simplified Chinese (简体中文)",
    "zh-TW": "Traditional Chinese (繁體中文)",
    "ja": "Japanese (日本語)",
    "ko": "Korean (한국어)",
    "en": "English",
}

# Traditional-only ideographs: their presence marks zh-TW over zh-CN
# (simplified text never contains these code points).
_TRADITIONAL_ONLY = set(
    "國們來後說話讀書寫語開關長實現對這麼為還無個時間問題飛車馬鳥雲氣樂會裡點頭髮應該轉"
)

# JSON shape the provider must return (provenance is pipeline-owned and
# intentionally absent from the requested shape). R3: user_fact items
# carry verifiable source fields pointing back at the user's own text.
_READ_SHAPE_EXAMPLE = {
    "schema": READ_SCHEMA_VERSION,
    "readiness": "ready | not_ready",
    "mode": "direct | conditional | consultative",
    "judgment": "<conditional judgment in the user's language>",
    "premise": "<the premise this judgment rests on>",
    "known_basis": [
        {"text": "<one basis item>",
         "kind": "user_fact | model_inference | unverified",
         "source_quote": "<ONLY for user_fact: verbatim quote from the user's text>",
         "source_kind": "problem | angle | supplement",
         "source_input_sequence": "<supplement sequence; ONLY when source_kind=supplement>"}
    ],
    "unknowns": ["<what cannot be known from the description alone>"],
    "change_conditions": ["<what would change this judgment>"],
    "next_steps": ["<immediately actionable step; at most 3>"],
    "recommendation_summary": "<one-sentence suggestion>",
    "cautions": ["<optional caveat>"],
    "language": "<BCP47 tag, e.g. zh-CN>",
}


def structured_prompt(title: str, problem: str, language: str,
                      angle: str = "", supplement: str = "") -> str:
    """Build the structured-analysis instruction. In-memory only."""
    import json as _json

    phrase = LANGUAGE_PHRASES.get(language, language)
    shape = _json.dumps(_READ_SHAPE_EXAMPLE, ensure_ascii=False, indent=2)
    parts = [
        "You are a local decision-support assistant. Analyze the decision below.",
        f"Respond with ONLY one JSON object matching the shape below — no markdown"
        f" fences, no commentary. Write EVERY value in {phrase}.",
        "Rules:",
        "- The judgment must not be an absolute verdict: state the premise it rests on"
        " and choose the honest mode (direct/conditional/consultative).",
        "- Separate the user's facts (kind user_fact) from your own inferences"
        " (model_inference) and from anything unverified (unverified).",
        "- Every user_fact item MUST copy a verbatim substring of the user's"
        " own text below: its text field must EQUAL the source_quote exactly"
        " (whitespace aside — never paraphrase), source_quote must appear"
        " word-for-word in that user text, source_kind names the input"
        " (problem|angle|supplement), and source_input_sequence identifies"
        " the supplement. A claim you cannot quote verbatim is NOT a"
        " user_fact — mark it model_inference or unverified.",
        "- NEVER invent precise figures (percentages, headcounts, deadlines,"
        " confidence levels). Numbers must come from the user (quoted in a"
        " user_fact), or be marked in the same clause as a suggested range/"
        "approximation (e.g. 大约/roughly).",
        "- Give at most 3 next steps, each small and immediately actionable.",
        f"JSON shape: {shape}",
        "",
        f"Problem title: {title}",
        f"Problem: {problem}",
    ]
    if angle.strip():
        parts.append(f"Read the problem from this NEW angle the user chose: {angle.strip()}")
    if supplement.strip():
        parts.append(f"New information the user added (treat as user_fact): {supplement.strip()}")
    return "\n".join(parts)


def detect_content_language(text: str) -> str:
    """Best-effort primary-language detection for the decision text.

    zh-TW/zh-CN split by traditional-only ideographs; kana → ja; hangul
    → ko; anything else falls back to en (disclosed MVP limitation: the
    prompt then asks for English).
    """
    if any("\u3040" <= ch <= "\u30ff" for ch in text):
        return "ja"
    if any("\uac00" <= ch <= "\ud7af" for ch in text):
        return "ko"
    if any("\u4e00" <= ch <= "\u9fff" for ch in text):
        return "zh-TW" if any(ch in _TRADITIONAL_ONLY for ch in text) else "zh-CN"
    return "en"


STATUS_BY_CODE = {
    "provider.auth_failed": 502,
    "provider.model_not_found": 502,
    "provider.rate_limited": 429,
    "provider.timeout": 504,
    "provider.connection_error": 502,
    "provider.schema_error": 502,
    "provider.cancelled": 400,
    "provider.http_error": 502,
}


class PipelineError(RuntimeError):
    """Typed operable failure; `code`/`message`/`status` surface to the UI."""

    def __init__(self, code: str, message: str, status: int = 502,
                 retryable: bool = False) -> None:
        self.code = code
        self.message = message
        self.status = status
        self.retryable = retryable
        super().__init__(f"{code}: {message}")


class _CommittedIdentity(NamedTuple):
    """R11 (OD-P1-UX-01-R11 clause 2): the single committed-identity
    record for one committed analysis.structured event. Stale-satisfied
    determinations, intent-sidecar deletion, and completion cleanup all
    require an EXACT match against one of these — a numerically equal
    revision alone never satisfies anything."""
    decision_id: str
    revision: int
    envelope_key: str
    provider_call_id: str | None


class BudgetLedger:
    """Exactly `cap` billed provider calls per action (B pattern)."""

    def __init__(self, cap: int = 1) -> None:
        self.cap = cap
        self.billed = 0

    def authorize(self) -> tuple[bool, str]:
        if self.billed >= self.cap:
            return False, (f"budget.exceeded: billed {self.billed}/{self.cap} "
                           f"authorized for this action; stopping immediately")
        return True, "authorized"

    def record(self) -> None:
        self.billed += 1


def _real_provider_call(runtime_root: Path, vault_id: str, model_box: dict):
    """Production boundary: config + key from the Keychain at call time."""

    def call(prompt: str, cancel_check: CANCEL_CHECK | None = None) -> dict:
        stored = read_provider(runtime_root, vault_id)
        if stored is None or not stored.get("ready"):
            raise PipelineError(
                "provider.unconfigured",
                "no provider is configured; save your API key in the "
                "app Settings (or run `neral config`)",
                status=503)
        config: ProviderConfig = build_config(runtime_root, vault_id,
                                              timeout_s=120.0)
        model_box["model"] = config.model
        try:
            result = chat_completion(config, prompt, cancel_check=cancel_check)
        except ProviderError as exc:
            raise PipelineError(
                f"provider.{exc.code}" if not exc.code.startswith("provider.")
                else exc.code,
                exc.detail or exc.code,
                status=STATUS_BY_CODE.get(exc.code, 502),
                retryable=exc.retryable) from exc
        except KeychainError as exc:
            # The stored key cannot be decrypted by this binary (e.g. the
            # item's access trust belongs to an earlier build). Fail-closed
            # and actionable: re-saving the key in the app Settings re-
            # creates the item under the current binary's identity.
            raise PipelineError(
                "provider.key_unreadable",
                "the provider key could not be read from the macOS "
                "Keychain; re-save your API key in the app Settings",
                status=503, retryable=False) from exc
        return {"content": result["content"],
                "usage": result.get("usage") or {}}

    return call


class DecisionPipeline:
    """Provider-backed Decision workflow over the D vault."""

    def __init__(self, vault_root: Path, runtime_root: Path,
                 provider_call: PROVIDER_CALL | None = None,
                 vault: Vault | None = None) -> None:
        self.vault_root = Path(vault_root)
        self.runtime_root = Path(runtime_root)
        self.vault_id = Vault.open(self.vault_root).require_identity()["vault_id"]
        # When running inside the Core, writes MUST go through the Core's
        # OWNING Vault object: acquire_writer is reentrant per object
        # (depth++), so reusing the owner keeps the single-writer contract
        # while a fresh Vault.open would raise LockError ("held by another
        # Vault object in this process"). None (tests/standalone) falls
        # back to opening per call.
        self._vault_obj = vault
        self._lock = threading.Lock()
        # R1: per-Decision serialization for the analyze flow (check prior
        # revisions → possibly-chargeable boundary → receipt → validate →
        # commit). The Core is single-process, so a process-level
        # per-Decision lock IS the production serialization; different
        # Decisions never block each other.
        self._decision_locks: dict[str, threading.Lock] = {}
        if provider_call is not None:
            self._provider_call = provider_call
        else:
            self._provider_call = _real_provider_call(
                self.runtime_root, self.vault_id, {})

    # ---- helpers ---------------------------------------------------------

    def _decision_lock(self, decision_id: str) -> threading.Lock:
        with self._lock:
            lock = self._decision_locks.get(decision_id)
            if lock is None:
                lock = threading.Lock()
                self._decision_locks[decision_id] = lock
            return lock

    def _append_event(self, decision_id: str, event_type: str, payload,
                      idempotency_key: str | None = None,
                      provider_flow=None):
        """Coordinator append with storage errors mapped to typed
        PipelineErrors — IdempotencyConflict and LockError must never
        leak as raw 500s (R1)."""
        try:
            return append_decision_event(
                self._vault(), decision_id, event_type, payload,
                idempotency_key=idempotency_key, provider_call=provider_flow)
        except PipelineError:
            raise
        except IdempotencyConflict as exc:
            raise PipelineError("storage.idempotency_conflict", str(exc),
                                status=409) from exc
        except LockError as exc:
            raise PipelineError("storage.writer_busy",
                                "another vault mutation is in progress; "
                                "retry shortly", status=503,
                                retryable=True) from exc
        except CorruptionError as exc:
            raise PipelineError("storage.corrupt", str(exc), status=500) from exc
        except SchemaVersionError as exc:
            raise PipelineError("storage.schema_version", str(exc),
                                status=500) from exc
        except OSError as exc:
            # interrupted at the durable commit point: the event line may
            # be torn; a retry resumes from the durable receipt (no new
            # provider call)
            raise PipelineError("storage.commit_interrupted",
                                "the commit was interrupted; retrying "
                                "recovers from the receipt", status=503,
                                retryable=True) from exc

    def _vault(self) -> Vault:
        return self._vault_obj if self._vault_obj is not None \
            else Vault.open(self.vault_root)

    def _prompt_sha256(self, prompt: str) -> str:
        return hashlib.sha256(prompt.encode("utf-8")).hexdigest()

    def _read_events(self, decision_id: str) -> list[dict]:
        log = self.vault_root / "decisions" / decision_id / "events.jsonl"
        if not log.is_file():
            return []
        view = parse_log(log.read_bytes())
        return view.events if view.state == "healthy" else []

    def _find(self, decision_id: str, event_type: str) -> dict | None:
        for event in self._read_events(decision_id):
            if event["type"] == event_type:
                return event
        return None

    def _problem_text(self, decision_id: str) -> tuple[str, str]:
        event = self._find(decision_id, "problem.recorded")
        if event is None:
            raise PipelineError("decision.not_found",
                                f"no recorded problem for {decision_id}",
                                status=404)
        payload = event["payload"]
        return str(payload.get("title", "")), str(payload.get("problem", ""))

    # ---- workflow steps --------------------------------------------------

    def create_problem(self, title: str, problem: str) -> str:
        decision_id = f"d-{uuid.uuid4().hex[:12]}"
        with self._lock:
            self._append_event(
                decision_id, "problem.recorded",
                {"title": title, "problem": problem},
                idempotency_key=f"{decision_id}-problem")
        return decision_id

    def analyze(self, decision_id: str,
                cancel_check: CANCEL_CHECK | None = None,
                structured: bool = False, angle: str = "",
                supplement_sequence: int | None = None,
                confirm_possibly_charged: bool = False,
                confirmation_marker: str | None = None) -> dict:
        """Run the analysis step.

        Default (structured=False) keeps the S2 legacy free-text behavior
        unchanged. structured=True runs the local.read.v1 contract: strict
        JSON in the user's primary language, contract-validated, appended
        as a versioned analysis.structured event through the coordinator's
        §5.5 provider boundary (durable journal → possibly-chargeable
        call → result blob → receipt → commit). A re-analysis (one
        already exists) requires a new angle or a confirmed supplement —
        every prior read is retained.

        R3: when recovery cleaned a possibly-charged-but-unsaved provider
        call, this analyze returns a stable typed
        ``provider.possibly_charged_result_not_saved`` disclosure instead
        of silently starting a second billed call. The user must re-run
        with ``confirm_possibly_charged=True`` to proceed.
        """
        title, problem = self._problem_text(decision_id)
        if structured:
            return self._analyze_structured(
                decision_id, title, problem, cancel_check, angle,
                supplement_sequence, confirm_possibly_charged,
                confirmation_marker)
        if self._find(decision_id, "analysis.ready") is not None \
                or self._find(decision_id, ANALYSIS_STRUCTURED_TYPE) is not None:
            # idempotent: an analysis already exists (a legacy free-text
            # summary or a structured read) — never mix contracts silently
            return self.thread_state(decision_id)
        prompt = ANALYSIS_TEMPLATE.format(title=title, problem=problem)
        return self._provider_step(
            decision_id, prompt, "analysis.ready", f"{decision_id}-analysis",
            cancel_check, extra_payload={"title": title})

    def _analyze_structured(self, decision_id: str, title: str,
                            problem: str, cancel_check: CANCEL_CHECK | None,
                            angle: str,
                            supplement_sequence: int | None,
                            confirm_possibly_charged: bool = False,
                            confirmation_marker: str | None = None) -> dict:
        """R1 flow, serialized per Decision:

        resume leftover journals (roll a crash-after-receipt forward, or
        clean a crash-before-receipt with the charged disclosure) →
        check prior revisions → authorize the single billed call →
        coordinator provider boundary (durable provider_called journal
        BEFORE the call, result blob + durable receipt BEFORE the
        commit) → contract validation INSIDE the boundary (a schema
        failure never commits and honestly leaves a charged-call
        disclosure) → atomic event commit.

        R3 recovery semantics:
        - a receipt recovery completes the paid analysis with NO second
          provider call (unchanged); when the user's request carried an
          explicit angle/supplement the state is returned with a
          ``pending_request`` marker instead of silently swallowing it;
        - a cleaned possibly-charged-but-unsaved call raises a stable
          typed disclosure; only an explicit
          ``confirm_possibly_charged=True`` re-run may start a new call.
        """
        with self._decision_lock(decision_id):
            # recovery first: a prior crash after the durable receipt
            # MUST roll forward into its event here (no second provider
            # call); a crash before the receipt is cleaned with the
            # conservative possibly-charged disclosure.
            # R2 scoping: short-circuit ONLY when the recovery actually
            # recovered an analysis.structured result. A rolled-forward
            # supplement/pause/decision/outcome journal is unrelated to
            # this action and must NOT swallow the analyze — fall through
            # and run it.
            events_before = self._read_events(decision_id)
            analysis_before = sum(1 for e in events_before
                                  if e["type"] == ANALYSIS_STRUCTURED_TYPE)
            # R5: snapshot mutation_id → idempotency_key BEFORE resume —
            # resume cleans uncommitted journals, and the charged marker
            # must still be able to resolve its request-intent sidecar.
            journal_keys: dict[str, str] = {}
            journal_types: dict[str, str] = {}
            intents_dir = self.vault_root / "decisions" / decision_id / "intents"
            if intents_dir.is_dir():
                for jf in sorted(intents_dir.glob("*.json")):
                    try:
                        journal = json_loads(jf.read_bytes())
                    except (ValueError, OSError):
                        continue
                    if isinstance(journal, dict) \
                            and journal.get("idempotency_key"):
                        journal_keys[jf.stem] = str(journal["idempotency_key"])
                        journal_types[jf.stem] = str(journal.get("event_type", ""))
            resume_report = coordinator_resume(self._vault(), decision_id)
            # R8: intent-sidecar cleanup on EVERY cycle (before any
            # early return), so sidecars converge after transient failure
            self._run_intent_sidecar_cleanup(decision_id)

            # R7: receipt/committed cleanup applies to EVERY rolled-
            # forward ANALYSIS entry — the recovered result supersedes
            # its replay intent, regardless of the before/after counting.
            # Uncommitted possibly-charged journals keep their intent
            # (it is needed for disclosure reconstruction).
            for entry in (resume_report.get("rolled_forward") or []):
                mid = str(entry.get("mutation_id", ""))
                key = journal_keys.get(mid)
                if key and journal_types.get(mid) == ANALYSIS_STRUCTURED_TYPE:
                    # R8: the sidecar itself is the durable retry
                    # record; the per-cycle scan removes it after the
                    # event is committed (self-healing, provider-free).
                    pass
            self._run_intent_sidecar_cleanup(decision_id)
            self._reconcile_duplicate_charged_markers(decision_id)
            analysis_after = sum(1 for e in self._read_events(decision_id)
                                 if e["type"] == ANALYSIS_STRUCTURED_TYPE)
            if resume_report.get("rolled_forward") \
                    and analysis_after > analysis_before:
                # recovery completed THIS analysis — return it without
                # any new provider call or extra revision. R3/R4: an
                # explicit angle/supplement request must not disappear
                # silently — persist it so the UI can offer "resume" and
                # a restart cannot lose it.
                if angle.strip() or supplement_sequence is not None:
                    self._write_marker(decision_id, {
                        "code": "pending_request",
                        "reason": "recovered_receipt_precedes_request",
                        "angle": angle.strip() or None,
                        "supplement_sequence": supplement_sequence,
                        "message": "A previously paid analysis result was "
                                   "recovered first. Re-run the analyze to "
                                   "create the requested new revision.",
                    }, name=self.PENDING_REQUEST_MARKER)
                state = self.thread_state(decision_id)
                if angle.strip() or supplement_sequence is not None:
                    state["recovered_from_receipt"] = True
                return state
            # R4: a possibly-charged unsaved call is a PERSISTENT
            # confirmation-required marker. resume() writes fresh markers
            # for disclosures it just cleaned; until the user confirms
            # with a strict JSON boolean true, EVERY analyze returns the
            # same stable 409 and NO provider call is made.
            # R7: reconcile pre-existing same-request duplicates on
            # every analyze — a stale duplicate pair may exist without a
            # fresh journal
            self._reconcile_duplicate_charged_markers(decision_id)
            for d in (resume_report.get("disclosures") or []):
                if d.get("code") == self.CHARGED_CODE:
                    # R5: the marker carries the durable replay context
                    # resolved from the request-intent sidecar — or None
                    # when no safe replay can be constructed (never
                    # fabricated).
                    context = self._intent_context_for(
                        decision_id, d, journal_keys)
                    # R11 (OD-P1-UX-01-R11 clause 3): deduplicate the
                    # incoming disclosure only against markers the
                    # CLASSIFIER judges ACTIVE with EXACTLY the same
                    # VALIDATED identity (the full replay context) —
                    # never by raw key comparison, so a corrupt or
                    # context_null marker can never absorb a valid
                    # incoming disclosure.
                    if context is not None:
                        identities = self._committed_identities(decision_id)
                        same_identity = []
                        for existing in self._read_markers(decision_id):
                            if existing["code"] != self.CHARGED_CODE:
                                continue
                            if self._classify_charged_marker(
                                    existing, decision_id,
                                    identities) != "active":
                                continue
                            ev = self._validate_replay_context(
                                existing.get("context"), decision_id)
                            if ev is not None and ev == context:
                                same_identity.append(existing)
                        if same_identity:
                            for dup in same_identity[1:]:
                                self._consume_marker(decision_id,
                                                     dup["marker"])
                            continue
                    self._write_charged_marker(decision_id, d, context=context)
            committed_identities = self._committed_identities(decision_id)
            # R9: classify ALL charged markers. Both active AND corrupt
            # trigger the 409 gate; only active can be selected for
            # confirmation; corrupt gets no_safe_replay_context.
            # R9: all charged markers on disk participate in identity
            # matching (identity = the filename, not the context data).
            # The classifier determines which are stale-satisfied (skip)
            # and which need attention (active, corrupt, context_null).
            all_charged = [m for m in self._read_markers(decision_id)
                           if m["code"] == self.CHARGED_CODE]
            needs_attention = [
                m for m in all_charged
                if self._classify_charged_marker(
                    m, decision_id, committed_identities) != "stale_satisfied"]
            if needs_attention and confirm_possibly_charged is not True:
                preserved = (needs_attention[0].get("context") or {})
                preserved_note = ""
                if preserved.get("angle"):
                    preserved_note = f" The preserved angle is: {preserved['angle']}"
                raise PipelineError(
                    self.CHARGED_CODE,
                    "A previous provider call may have been charged but "
                    "its result was not saved. No new provider call was "
                    "made. Confirm to accept a possibly-charged second "
                    "call." + preserved_note,
                    status=409)
            # R6/R9: a confirmation is bound to ONE live marker by
            # identity. R11 (OD-P1-UX-01-R11 clause 3): the classifier
            # branches FIRST — corrupt/context_null → no_safe_replay_
            # context, stale_satisfied (exact committed identity) →
            # confirmation_stale — and ONLY an ACTIVE marker proceeds
            # to the next-revision/angle/supplement validation below.
            selected_marker: dict | None = None
            if confirm_possibly_charged is True:
                if not all_charged:
                    # nothing on disk — stale/already-consumed
                    raise PipelineError(
                        "recovery.confirmation_stale",
                        "There is no live charged-call marker to confirm "
                        "(already consumed or resolved). Zero provider "
                        "calls were made.", status=409)
                selected_marker = self._select_confirmation_marker(
                    all_charged, confirmation_marker)
                classification = self._classify_charged_marker(
                    selected_marker, decision_id, committed_identities)
                if classification in ("corrupt", "context_null"):
                    raise PipelineError(
                        "recovery.no_safe_replay_context",
                        "The charged-call marker has no safe replay "
                        "context; the request cannot be reproduced. Zero "
                        "provider calls were made and the marker is kept.",
                        status=409)
                if classification == "stale_satisfied":
                    raise PipelineError(
                        "recovery.confirmation_stale",
                        "This charged marker's revision is already "
                        "committed. Zero provider calls were made.",
                        status=409)
                # active only: the context is valid by classification;
                # it must still be consistent with the persisted history
                events_pre = self._read_events(decision_id)
                structured_count = sum(1 for e in events_pre
                                       if e["type"] == ANALYSIS_STRUCTURED_TYPE)
                validated = self._validate_replay_context(
                    selected_marker.get("context"), decision_id)
                if validated is None \
                        or validated["revision"] != structured_count + 1:
                    raise PipelineError(
                        "recovery.no_safe_replay_context",
                        "The charged-call marker's replay context is "
                        "invalid or inconsistent with the persisted "
                        "history. Zero provider calls were made and the "
                        "marker is kept.", status=409)
                context = validated
                # R5 ordering retained: validate EVERYTHING before
                # consuming — a 4xx here keeps the marker visible and
                # makes zero provider calls.
                ctx_angle = context.get("angle")
                ctx_seq = context.get("supplement_sequence")
                if ctx_angle is None and angle.strip():
                    raise PipelineError(
                        "recovery.replay_context_mismatch",
                        "The preserved context has no angle but the "
                        "request supplied one.", status=422)
                if ctx_angle is not None and angle.strip() != ctx_angle:
                    raise PipelineError(
                        "recovery.replay_context_mismatch",
                        "The supplied angle does not match the preserved "
                        "replay context.", status=422)
                if (ctx_seq is None) != (supplement_sequence is None) \
                        or (ctx_seq is not None
                            and supplement_sequence != ctx_seq):
                    raise PipelineError(
                        "recovery.replay_context_mismatch",
                        "The supplied supplement sequence does not match "
                        "the preserved replay context.", status=422)
                # adopt the server-persisted context as the sole authority
                angle = str(ctx_angle or "")
                supplement_sequence = ctx_seq
                events = self._read_events(decision_id)
                supplement_text = ""
                if supplement_sequence is not None:
                    supplement_text = self._supplement_text(
                        events, supplement_sequence)
                prior = [e for e in events
                         if e["type"] in ("analysis.ready",
                                          ANALYSIS_STRUCTURED_TYPE)]
                initial = context.get("initial") is True
                if (not initial or prior) and not angle.strip() \
                        and not supplement_text:
                    raise PipelineError(
                        "analysis.reanalysis_reason_required",
                        "a new analysis needs a new angle or a confirmed "
                        "supplement", status=422)
            else:
                events = self._read_events(decision_id)
                prior = [e for e in events
                         if e["type"] in ("analysis.ready",
                                          ANALYSIS_STRUCTURED_TYPE)]
                supplement_text = ""
                if supplement_sequence is not None:
                    supplement_text = self._supplement_text(
                        events, supplement_sequence)
                if prior and not angle.strip() and not supplement_text:
                    raise PipelineError(
                        "analysis.reanalysis_reason_required",
                        "a new analysis needs a new angle or a confirmed "
                        "supplement", status=422)
            language = detect_content_language(
                " ".join(x for x in (problem, angle, supplement_text) if x))
            prompt = structured_prompt(title, problem, language, angle,
                                       supplement_text)
            prompt_sha = self._prompt_sha256(prompt)
            revision = sum(1 for e in events
                           if e["type"] == ANALYSIS_STRUCTURED_TYPE) + 1
            key = f"{decision_id}-analysis-structured-{revision}"

            # R3 verifiable-source context: the exact user texts this
            # prompt was built from (problem + angle + the confirmed
            # supplement). user_fact items must quote back into these.
            user_inputs = {
                "problem": problem,
                "angle": angle.strip(),
                "supplements": ({supplement_sequence: supplement_text}
                                if supplement_sequence is not None else {}),
            }

            # authorize exactly one billed call BEFORE entering the
            # possibly-chargeable boundary
            ledger = BudgetLedger(cap=1)
            authorized, refusal = ledger.authorize()
            if not authorized:
                raise PipelineError("provider.budget_exceeded", refusal,
                                    status=429)
            if cancel_check is not None and cancel_check():
                raise PipelineError("provider.cancelled",
                                    "cancelled before the provider call",
                                    status=400)

            # R5: durably preserve the request intent BEFORE the boundary
            # so a crash-before-receipt leaves a reproducible context.
            initial_request = not prior
            intent_payload = {
                "code": "analysis_request_intent",
                "schema": READ_SCHEMA_VERSION,
                "angle": angle.strip() or None,
                "supplement_sequence": supplement_sequence,
                "revision": revision,
                "initial": initial_request,
                "idempotency_key": key,
            }
            if self._validate_replay_context(
                    {"schema": intent_payload["schema"],
                     "angle": intent_payload["angle"],
                     "supplement_sequence": intent_payload["supplement_sequence"],
                     "revision": intent_payload["revision"],
                     "initial": intent_payload["initial"],
                     "idempotency_key": key}, decision_id) is None:
                raise PipelineError(
                    "recovery.no_safe_replay_context",
                    "The analysis request could not produce a safe "
                    "replay context; nothing was sent to the provider.",
                    status=500)
            try:
                self._write_marker(decision_id, intent_payload,
                                   name=f"intent-{key}.json")
            except OSError as exc:
                raise PipelineError(
                    "storage.commit_interrupted",
                    f"could not persist the request intent: {exc}",
                    status=503, retryable=True) from exc

            def provider_flow(ctx: dict) -> dict:
                """Runs INSIDE the coordinator boundary: the durable
                provider_called journal is already on disk, so a crash
                from here on is disclosed conservatively even if the
                request never reached the wire. R5: the charged marker
                is consumed only here — after every pre-call validation
                and after the boundary journal is durable — so any
                earlier failure keeps the recovery state; a crash after
                this point leaves the journal, which recreates an honest
                disclosure."""
                if cancel_check is not None and cancel_check():
                    raise PipelineError("provider.cancelled",
                                        "cancelled inside the provider "
                                        "boundary", status=400)
                # R6: consume ONLY the selected, bound marker; a failed
                # atomic consume stops typed with zero provider calls
                # (the durable journal below this point recreates the
                # honest disclosure).
                if selected_marker is not None and not self._consume_marker(
                        decision_id, selected_marker["marker"]):
                    raise PipelineError(
                        "recovery.confirmation_stale",
                        "The charged-call marker was already consumed by "
                        "another confirmation. Zero provider calls were "
                        "made.", status=409)
                try:
                    result = self._provider_call(prompt, cancel_check)
                except ProviderError as exc:
                    raise PipelineError(
                        exc.code if exc.code.startswith("provider.")
                        else f"provider.{exc.code}",
                        exc.detail or exc.code,
                        status=STATUS_BY_CODE.get(exc.code, 502),
                        retryable=exc.retryable) from exc
                ledger.record()
                obj, errors = parse_and_validate(
                    str(result.get("content", "")),
                    expected_language=language,
                    user_inputs=user_inputs,
                )
                if errors:
                    # typed operable failure; NOTHING is committed (the
                    # journal stays provider_called without a receipt —
                    # resume discloses the possibly-charged call honestly;
                    # no free-text fallback, no retry)
                    raise PipelineError(
                        "analysis.schema_invalid",
                        f"provider response failed the {READ_SCHEMA_VERSION} "
                        f"contract: {'; '.join(errors[:5])}",
                        status=502)
                read = assemble_stored_read(
                    obj, long_term_context_used=False,  # About Me stays UX-PARITY-02
                    prompt_sha256=prompt_sha, usage=result.get("usage") or {})
                stored_result: dict[str, Any] = {
                    "schema": READ_SCHEMA_VERSION,
                    "revision": revision,
                    "read": read,
                    "prompt_sha256": prompt_sha,
                    "usage": read["provenance"]["usage"],
                }
                if angle.strip():
                    stored_result["angle"] = angle.strip()
                if supplement_sequence is not None:
                    stored_result["based_on_supplement_sequence"] = supplement_sequence
                return {
                    "provider_call_id": key,
                    "result": stored_result,
                }

            self._append_event(decision_id, ANALYSIS_STRUCTURED_TYPE,
                               None, idempotency_key=key,
                               provider_flow=provider_flow)
            # R11 (OD-P1-UX-01-R11 clause 3): the completion sweep
            # re-classifies EVERY charged marker with the SAME
            # classifier against the just-extended committed identities
            # — only markers re-judged stale_satisfied (exact committed
            # identity) are cleaned. A marker whose RAW
            # context.idempotency_key merely equals the completed key is
            # NOT removed unless the classifier proves it
            # stale_satisfied; corrupt, context_null, and still-active
            # markers are retained.
            sweep_identities = self._committed_identities(decision_id)
            for m in self._read_markers(decision_id):
                if m["code"] != self.CHARGED_CODE:
                    continue
                if self._classify_charged_marker(
                        m, decision_id, sweep_identities) \
                        == "stale_satisfied":
                    # R8: transient failures persist durable retry
                    # entries that converge on later cycles
                    self._consume_marker_retryable(decision_id,
                                                   m["marker"])

            # a successful new analysis consumes its own intent sidecar,
            # and consumes the pending-request marker ONLY when this
            # analysis actually fulfills it (same angle/supplement) — a
            # charged confirm with a different intent must never
            # silently discard the pending request (R5 item 9)
            pr = self._disclosures_dir(decision_id) / self.PENDING_REQUEST_MARKER
            if pr.is_file():
                try:
                    payload = json_loads(pr.read_bytes())
                    pr_angle = str(payload.get("angle") or "")
                    pr_seq = payload.get("supplement_sequence")
                    matches = pr_angle == angle.strip() and (
                        (pr_seq is None and supplement_sequence is None)
                        or (pr_seq is not None
                            and supplement_sequence == pr_seq))
                except (ValueError, OSError):
                    matches = False
                if matches:
                    self._consume_marker_retryable(
                        decision_id, self.PENDING_REQUEST_MARKER)
            # R11: the intent sidecar is NOT consumed directly — clause A
            # requires deletion ONLY through the full identity-consistency
            # rule, so the scan-based cleanup below removes it when (and
            # only when) the just-committed identity and the validated
            # sidecar agree; a sidecar that fails validation stays.
            self._run_intent_sidecar_cleanup(decision_id)
            return self.thread_state(decision_id)

    def supplement(self, decision_id: str, text: str) -> dict:
        """Record user-added information (Something new came up).

        Append-only; provider-free. A NEW analysis only happens after the
        user explicitly re-runs analyze with this supplement confirmed.
        """
        text = str(text or "").strip()
        if not text:
            raise PipelineError("supplement.empty",
                                "supplement text is required", status=422)
        with self._lock:
            seq = sum(1 for e in self._read_events(decision_id)
                      if e["type"] == "supplement.recorded") + 1
            self._append_event(
                decision_id, "supplement.recorded",
                {"text": text}, idempotency_key=f"{decision_id}-supplement-{seq}")
        return self.thread_state(decision_id)

    def pause(self, decision_id: str) -> dict:
        """Set aside: append a pause event only. Provider-free, reversible
        in the sense that it never blocks any later user action."""
        if self._find(decision_id, "decision.paused") is not None:
            return self.thread_state(decision_id)
        with self._lock:
            self._append_event(
                decision_id, "decision.paused", {},
                idempotency_key=f"{decision_id}-pause")
        return self.thread_state(decision_id)

    # ---- R4: persistent charged-call disclosure + pending request ------

    PENDING_REQUEST_MARKER = "pending-request.json"
    CHARGED_CODE = "provider.possibly_charged_result_not_saved"

    def _disclosures_dir(self, decision_id: str) -> Path:
        return self.vault_root / "decisions" / decision_id / "disclosures"

    def _read_markers(self, decision_id: str) -> list[dict]:
        """Read LIVE charged markers. R9: excludes .consumed-* tombstones
        (rename-succeeded files pending unlink are NOT live markers)."""
        d = self._disclosures_dir(decision_id)
        if not d.is_dir():
            return []
        out: list[dict] = []
        for f in sorted(d.glob("*.json")):
            if f.name.startswith(".consumed-"):
                continue  # tombstone — never a live marker
            try:
                payload = json_loads(f.read_bytes())
            except (ValueError, OSError):
                continue
            if isinstance(payload, dict) and payload.get("code"):
                out.append({"marker": f.name, **payload})
        return out

    # ---- R8: durable retryable cleanup queue ---------------------------
    #
    # Best-effort cleanup consumers (committed-seam sidecar removal,
    # duplicate reconciliation, completion sweeps, pending/intent
    # consumption) persist a durable on-disk entry when a non-ENOENT
    # storage failure interrupts them. Entries live in the disclosures
    # directory (NOT process state), survive Core restarts, and every
    # analyze/read cycle drains them provider-free until they converge
    # to zero. Cleanup NEVER triggers Provider calls, so a pending
    # entry can never re-bill a request.

    def _consume_marker_retryable(self, decision_id: str, marker: str,
                                  lineage_key: str | None = None) -> bool:
        """Cleanup-path consume: success and ENOENT/False (target
        already gone) return normally; a non-ENOENT OSError returns
        False — the target file remains visible as its own durable
        retry record and the next cycle's scan/consume re-attempts it.
        False does NOT mean 'nothing to clean' — convergence is
        structural."""
        try:
            return self._consume_marker(decision_id, marker)
        except OSError:
            return False

    def _run_intent_sidecar_cleanup(self, decision_id: str) -> None:
        """R11: self-healing cleanup using the exact committed-identity
        structure. An intent sidecar is removed ONLY when it fully
        passes `_validate_raw_intent_sidecar` AND its key/revision, the
        event envelope key, the resolved revision, and the
        provider_call_id (when present) are ALL consistent with the
        SAME formed committed identity — a sidecar whose key or
        revision alone happens to numerically match is NEVER deleted.
        Charged markers are removed only when the classifier re-judges
        them stale_satisfied against the same identities. Corrupt,
        active, and context_null are never removed by this scan.
        Idempotent: a transient failure leaves the file, and the next
        cycle retries. Never raises, never bills."""
        d = self._disclosures_dir(decision_id)
        if not d.is_dir():
            return
        identities = self._committed_identities(decision_id)
        for f in sorted(d.glob("intent-*.json")):
            try:
                sidecar = json_loads(f.read_bytes())
            except (ValueError, OSError):
                continue
            if not isinstance(sidecar, dict):
                continue
            key = sidecar.get("idempotency_key")
            if not isinstance(key, str) or not key:
                continue
            validated = self._validate_raw_intent_sidecar(
                sidecar, decision_id, key)
            if validated is None:
                continue  # corrupt sidecar: NEVER removed by cleanup
            # R11: exact four-way identity consistency with ONE formed
            # identity — sidecar key + sidecar revision vs the event's
            # envelope key + resolved revision (+ provider_call_id,
            # already enforced at identity formation and re-checked
            # here for explicitness)
            matched = any(
                identity.decision_id == decision_id
                and identity.envelope_key == key
                and identity.revision == validated["revision"]
                and (identity.provider_call_id is None
                     or identity.provider_call_id == key)
                for identity in identities)
            if matched:
                try:
                    f.unlink()
                except OSError:
                    pass  # transient — the file persists; retried next cycle
        # charged markers: remove stale-satisfied via the classifier
        for m in self._read_markers(decision_id):
            if m["code"] != self.CHARGED_CODE:
                continue
            if self._classify_charged_marker(m, decision_id,
                                             identities) \
                    == "stale_satisfied":
                try:
                    self._consume_marker(decision_id, m["marker"])
                except OSError:
                    pass  # transient — retried next cycle
        self._run_tombstone_cleanup(decision_id)

    def _run_tombstone_cleanup(self, decision_id: str) -> None:
        """R9: remove .consumed-* tombstone files (rename succeeded,
        pending-unlink). Provider-free and retried every cycle."""
        d = self._disclosures_dir(decision_id)
        if not d.is_dir():
            return
        for tombstone in sorted(d.glob(".consumed-*.json")):
            try:
                tombstone.unlink()
            except OSError:
                pass  # transient — retried next cycle

    def _reconcile_duplicate_charged_markers(self, decision_id: str) -> None:
        """R11: provider-free reconciliation of duplicate charged
        markers. Only markers the classifier judges ACTIVE participate
        in deduplication, and only when their FULL VALIDATED identity
        (the complete replay context) is exactly equal — corrupt,
        context_null, and stale_satisfied markers are never merged or
        consumed, and a raw idempotency_key alone never deduplicates."""
        identities = self._committed_identities(decision_id)
        live = [m for m in self._read_markers(decision_id)
                if m["code"] == self.CHARGED_CODE]
        seen: dict[tuple, str] = {}
        for marker in live:
            cls = self._classify_charged_marker(
                marker, decision_id, identities)
            if cls != "active":
                continue
            ev = self._validate_replay_context(
                marker.get("context"), decision_id)
            if ev is None:
                continue  # active implies valid; guard kept explicit
            signature = tuple(sorted(ev.items()))
            if signature in seen:
                self._consume_marker_retryable(
                    decision_id, marker["marker"])
            else:
                seen[signature] = marker["marker"]

    def _write_marker(self, decision_id: str, payload: dict,
                      name: str | None = None) -> None:
        d = self._disclosures_dir(decision_id)
        d.mkdir(parents=True, exist_ok=True)
        body = dict(payload)
        body.setdefault("created_at", utc_now())
        io_durable.atomic_write(d, name or f"{uuid.uuid4().hex}.json",
                                canonical_bytes(body), "disclosure:marker")

    def _consume_marker(self, decision_id: str, marker: str) -> bool:
        """Atomic consume: the rename succeeds for exactly one caller.

        R7 documented semantics (item 4): FileNotFoundError (marker
        already consumed/gone) returns False — the caller surfaces
        typed `recovery.confirmation_stale`. ANY other os.rename
        failure is NOT collapsed into that condition: the real OSError
        propagates, and the boundary caller maps it to the typed
        interrupted-commit stop with zero provider calls while the
        durable journal recreates the honest disclosure. Best-effort
        cleanup callers wrap this with try/except OSError."""
        src_path = self._disclosures_dir(decision_id) / marker
        dst = self._disclosures_dir(decision_id) / f".consumed-{uuid.uuid4().hex}-{marker}"
        try:
            os.rename(src_path, dst)
        except FileNotFoundError:
            return False
        # R9: the tombstone (.consumed-*) persists — the per-cycle
        # tombstone cleanup scan removes it provider-free. A failed
        # unlink does NOT undo the atomic claim.
        return True

    _MARKER_ID_RE = re.compile(r"charged-[A-Za-z0-9-]+\.json")
    _REPLAY_CONTEXT_KEYS = {"schema", "angle", "supplement_sequence",
                            "revision", "initial", "idempotency_key"}

    def _validate_replay_context(self, context: Any, decision_id: str) -> dict | None:
        """R6: exact replay-context schema. Returns a normalized context
        dict, or None when ANY field is wrong — the caller then treats
        the marker as context-less (typed no_safe_replay on confirm).
        Never stringifies or guesses malformed values."""
        if not isinstance(context, dict):
            return None
        if set(context.keys()) != self._REPLAY_CONTEXT_KEYS:
            return None
        if context["schema"] != READ_SCHEMA_VERSION:
            return None
        angle = context["angle"]
        if angle is not None and not isinstance(angle, str):
            return None
        seq = context["supplement_sequence"]
        if seq is not None and (not isinstance(seq, int)
                                or isinstance(seq, bool) or seq < 1):
            return None
        revision = context["revision"]
        if not isinstance(revision, int) or isinstance(revision, bool) \
                or revision < 1:
            return None
        initial = context["initial"]
        if not isinstance(initial, bool):
            return None
        key = context["idempotency_key"]
        expected_key = f"{decision_id}-analysis-structured-{revision}"
        if key != expected_key:
            return None
        return {
            "schema": context["schema"],
            "angle": angle,
            "supplement_sequence": seq,
            "revision": revision,
            "initial": initial,
            "idempotency_key": key,
        }

    def _select_confirmation_marker(self, charged_markers: list[dict],
                                    confirmation_marker: str | None) -> dict:
        """R6: bind the confirmation to ONE live marker by identity.

        Missing, non-string, malformed, path-like, or unknown identities
        — and identities not in the already-loaded live set (reused or
        already consumed) — are a stable typed stale refusal with zero
        provider calls. The filesystem is never touched with client
        input: membership is checked against the loaded marker list.
        """
        import re as _re
        if not isinstance(confirmation_marker, str) \
                or not confirmation_marker.strip():
            raise PipelineError(
                "recovery.confirmation_stale",
                "A confirmation requires the marker identity returned by "
                "the server. Zero provider calls were made.", status=409)
        marker_id = confirmation_marker.strip()
        if not _re.fullmatch(self._MARKER_ID_RE, marker_id):
            raise PipelineError(
                "recovery.confirmation_stale",
                "The confirmation marker identity is malformed. Zero "
                "provider calls were made.", status=409)
        for marker in charged_markers:
            if marker.get("marker") == marker_id:
                return marker
        raise PipelineError(
            "recovery.confirmation_stale",
            "The confirmation marker is unknown or already consumed. "
            "Zero provider calls were made.", status=409)

    def _write_charged_marker(self, decision_id: str,
                              disclosure: dict,
                              context: dict | None = None) -> None:
        payload = {
            "code": self.CHARGED_CODE,
            "message": disclosure.get("message", ""),
            "mutation_id": disclosure.get("mutation_id", ""),
            # R5: validated replay context from the durable intent
            # sidecar, or None when no safe replay can be constructed
            "context": context,
        }
        self._write_marker(decision_id, payload,
                           name=f"charged-{disclosure.get('mutation_id', uuid.uuid4().hex)}.json")

    _INTENT_SIDECAR_KEYS = {"code", "schema", "angle",
                            "supplement_sequence", "revision",
                            "initial", "idempotency_key", "created_at"}

    def _validate_raw_intent_sidecar(self, intent: Any, decision_id: str,
                                     key: str) -> dict | None:
        """R7: the ONLY validator for the raw analysis_request_intent
        sidecar. Exact raw key set (missing AND extra keys rejected —
        including created_at); code validated exactly; created_at a
        non-empty string; required fields accessed DIRECTLY after the
        key check (no .get() defaults that would turn a missing field
        into null/False); raw ``initial`` passed into validation with
        strict-bool semantics (never normalized via ``is True``).
        Returns the normalized replay context, or None — malformed
        sidecars are context-less, never fabricated."""
        if not isinstance(intent, dict):
            return None
        if set(intent.keys()) != self._INTENT_SIDECAR_KEYS:
            return None  # missing or extra keys — reject the sidecar
        if intent["code"] != "analysis_request_intent":
            return None
        if intent["schema"] != READ_SCHEMA_VERSION:
            return None
        created_at = intent["created_at"]
        if not isinstance(created_at, str) or not created_at.strip():
            return None
        angle = intent["angle"]
        if angle is not None and not isinstance(angle, str):
            return None
        seq = intent["supplement_sequence"]
        if seq is not None and (not isinstance(seq, int)
                                or isinstance(seq, bool) or seq < 1):
            return None
        revision = intent["revision"]
        if not isinstance(revision, int) or isinstance(revision, bool) \
                or revision < 1:
            return None
        initial = intent["initial"]
        if not isinstance(initial, bool):
            return None
        if intent["idempotency_key"] != f"{decision_id}-analysis-structured-{revision}":
            return None
        return {
            "schema": intent["schema"],
            "angle": angle,
            "supplement_sequence": seq,
            "revision": revision,
            "initial": initial,
            "idempotency_key": intent["idempotency_key"],
        }

    def _committed_identities(self, decision_id: str) -> tuple:
        """R11/R12 (OD-P1-UX-01-R11 clause 2, OD-P1-UX-01-R12 clause A):
        the SINGLE committed-identity structure, replacing the R10
        set[int] revision lineage.

        One identity per committed analysis.structured event, binding
        decision_id, the RESOLVED payload revision, the EVENT ENVELOPE
        idempotency_key, and the event's provider_call_id.

        R12: the provider_call_id is read from the RAW event payload —
        NOT from `_resolve_analysis_payload()`'s return. The production
        coordinator commits reference payloads
        `{"kind": "analysis_result", "result_sha256", "provider_call_id"}`
        whose REAL provider_call_id lives on the OUTER payload, while
        the resolved blob content is the stored result and does NOT
        carry it (reading there yielded None for every production
        event — the R11 defect).

        Blob-reference branch (production): provider_call_id must
        EXIST, be a non-empty string, and EXACTLY equal the envelope
        key; the resolved blob must pass the existing hash/integrity
        checks (a digest mismatch keeps raising the existing typed
        storage.analysis_blob_integrity error).

        Legacy inline branch (R0-era inline events): a PRESENT
        provider_call_id must equal the envelope key; ABSENCE is the
        documented legacy inline contract and forms identities with
        provider_call_id=None. The lenient absence rule never applies
        to production blob-reference events.

        For BOTH branches the remaining conditions are: the resolved
        revision is a strictly positive int (bool/float/string
        rejected), and the envelope key EXACTLY equals
        `<decision_id>-analysis-structured-<revision>`. ANY failure
        means NO committed identity. Payload and envelope always
        belong to the SAME event (structural: one loop iteration per
        event, never merged across events).
        """
        identities = []
        for event in self._read_events(decision_id):
            if event["type"] != ANALYSIS_STRUCTURED_TYPE:
                continue
            envelope_key = event.get("idempotency_key")
            if not isinstance(envelope_key, str) or not envelope_key:
                continue
            raw_payload = event["payload"]
            if isinstance(raw_payload, dict) \
                    and raw_payload.get("kind") == "analysis_result":
                # production blob-reference branch
                provider_call_id = raw_payload.get("provider_call_id")
                if not isinstance(provider_call_id, str) \
                        or not provider_call_id:
                    continue
                if provider_call_id != envelope_key:
                    continue
                resolved = self._resolve_analysis_payload(
                    decision_id, raw_payload)
            elif isinstance(raw_payload, dict):
                # legacy inline branch
                provider_call_id = raw_payload.get("provider_call_id")
                if provider_call_id is not None \
                        and provider_call_id != envelope_key:
                    continue
                resolved = raw_payload
            else:
                continue
            if not isinstance(resolved, dict):
                continue
            revision = resolved.get("revision")
            if not isinstance(revision, int) or isinstance(revision, bool) \
                    or revision < 1:
                continue
            if envelope_key != f"{decision_id}-analysis-structured-{revision}":
                continue
            identities.append(_CommittedIdentity(
                decision_id=decision_id,
                revision=revision,
                envelope_key=envelope_key,
                provider_call_id=provider_call_id
                if isinstance(provider_call_id, str) else None,
            ))
        return tuple(identities)

    def _classify_charged_marker(self, marker: dict, decision_id: str,
                                 committed_identities: tuple) -> str:
        """R11: single server-authoritative classifier over the exact
        committed-identity structure (never bare revisions). Returns:
        - 'stale_satisfied': context passes full validation AND its
          (decision, revision, key) EXACTLY matches a formed committed
          identity — stale satisfaction can only come from that exact
          identity, never from a numerically equal revision alone
        - 'corrupt': context fails validation (missing/extra/wrong-type
          fields, key/revision mismatch)
        - 'active': valid context whose identity matches NO committed
          identity — needs confirmation
        - 'context_null': no valid context — unidentifiable"""
        context = marker.get("context")
        if not isinstance(context, dict):
            return "context_null"
        validated = self._validate_replay_context(context, decision_id)
        if validated is None:
            return "corrupt"
        for identity in committed_identities:
            if identity.decision_id == decision_id \
                    and identity.revision == validated["revision"] \
                    and identity.envelope_key == validated["idempotency_key"]:
                return "stale_satisfied"
        return "active"

    def _intent_context_for(self, decision_id: str, disclosure: dict,
                            journal_keys: dict[str, str] | None = None) -> dict | None:
        """R5: resolve the durable request-intent sidecar for a cleaned
        possibly-charged journal. Returns the validated replay context
        (contract version, angle, supplement sequence, initial-vs-re,
        mutation identity) or None — context is NEVER fabricated."""
        mutation_id = disclosure.get("mutation_id")
        if not mutation_id:
            return None
        key = (journal_keys or {}).get(str(mutation_id))
        if not key:
            # journals may survive (e.g. marker written by an older
            # flow); fall back to reading the journal directly
            journal_path = (self.vault_root / "decisions" / decision_id
                            / "intents" / f"{mutation_id}.json")
            try:
                journal = json_loads(journal_path.read_bytes())
            except (ValueError, OSError):
                return None
            if isinstance(journal, dict):
                key = journal.get("idempotency_key")
        if not key or "/" in str(key):
            return None
        intent_path = (self._disclosures_dir(decision_id)
                       / f"intent-{key}.json")
        try:
            intent = json_loads(intent_path.read_bytes())
        except (ValueError, OSError):
            return None
        # R7: the raw sidecar is validated by ONE dedicated validator —
        # exact raw key set, direct field access, raw initial. Anything
        # malformed (missing key, wrong type, deleted supplement_sequence
        # on an angle+supplement request) is context-less: confirmation
        # is then refused with typed recovery.no_safe_replay_context and
        # the marker retained — a deleted field can never silently turn
        # an angle+supplement replay into an angle-only one.
        return self._validate_raw_intent_sidecar(intent, decision_id, key)

    def _supplement_text(self, events: list[dict], sequence: int) -> str:
        for event in events:
            if event["type"] == "supplement.recorded" \
                    and event["sequence"] == sequence:
                return str(event["payload"].get("text", ""))
        raise PipelineError("supplement.not_found",
                            f"no supplement with sequence {sequence}",
                            status=404)

    def decide(self, decision_id: str, decision: str,
               rationale: str = "") -> dict:
        if self._find(decision_id, "decision.recorded") is not None:
            return self.thread_state(decision_id)
        with self._lock:
            self._append_event(
                decision_id, "decision.recorded",
                {"choice": decision, "rationale": rationale},
                idempotency_key=f"{decision_id}-decision")
        return self.thread_state(decision_id)

    def outcome(self, decision_id: str, summary: str) -> dict:
        if self._find(decision_id, "outcome.recorded") is not None:
            return self.thread_state(decision_id)
        if self._find(decision_id, "decision.recorded") is None:
            raise PipelineError(
                "decision.outcome_prerequisites_missing",
                "outcome requires a recorded decision",
                status=409)
        with self._lock:
            self._append_event(
                decision_id, "outcome.recorded",
                {"summary": summary},
                idempotency_key=f"{decision_id}-outcome")
        return self.thread_state(decision_id)

    def review(self, decision_id: str,
               cancel_check: CANCEL_CHECK | None = None) -> dict:
        title, problem = self._problem_text(decision_id)
        legacy = self._find(decision_id, "analysis.ready")
        structured = [e for e in self._read_events(decision_id)
                      if e["type"] == ANALYSIS_STRUCTURED_TYPE]
        decision = self._find(decision_id, "decision.recorded")
        outcome = self._find(decision_id, "outcome.recorded")
        if (legacy is None and not structured) or decision is None \
                or outcome is None:
            raise PipelineError(
                "decision.review_prerequisites_missing",
                "review requires persisted analysis, decision and outcome",
                status=409)
        # review context comes from the LATEST read (structured judgment
        # fields or the legacy free text), never from a rewrite of history.
        # R2: structured events may carry a durable blob reference —
        # resolve it first, or the prompt would silently lose the read.
        analysis_text = ""
        if structured and (legacy is None
                           or structured[-1]["sequence"] > legacy["sequence"]):
            payload = self._resolve_analysis_payload(
                decision_id, structured[-1]["payload"])
            read = payload.get("read", {}) if isinstance(payload, dict) else {}
            analysis_text = "；".join(
                str(read.get(key, "")) for key in
                ("judgment", "premise", "recommendation_summary")
                if read.get(key))
        else:
            analysis_text = str((legacy or {}).get("payload", {})
                                .get("content", ""))
        prompt = REVIEW_TEMPLATE.format(
            title=title, problem=problem,
            decision=decision["payload"].get("choice", ""),
            outcome=outcome["payload"].get("summary", ""),
            analysis=analysis_text)
        return self._provider_step(
            decision_id, prompt, "outcome.review", f"{decision_id}-review",
            cancel_check)

    def _authorized_call(self, prompt: str,
                         cancel_check: CANCEL_CHECK | None) -> dict:
        """One BudgetLedger-capped provider call with typed error mapping.

        Exactly one billed call per action; a failure raises a typed
        PipelineError and nothing is persisted by this helper.
        """
        ledger = BudgetLedger(cap=1)
        authorized, refusal = ledger.authorize()
        if not authorized:
            raise PipelineError("provider.budget_exceeded", refusal, status=429)
        if cancel_check is not None and cancel_check():
            raise PipelineError("provider.cancelled",
                                "cancelled before the provider call",
                                status=400)
        try:
            result = self._provider_call(prompt, cancel_check)
        except PipelineError:
            raise  # typed operable error; nothing persisted (no partial commit)
        except ProviderError as exc:
            # defensive wrap: the production seam always maps adapter
            # errors; a raw ProviderError must never escape as a crash
            raise PipelineError(
                exc.code if exc.code.startswith("provider.")
                else f"provider.{exc.code}",
                exc.detail or exc.code,
                status=STATUS_BY_CODE.get(exc.code, 502),
                retryable=exc.retryable) from exc
        ledger.record()
        return result

    def _provider_step(self, decision_id: str, prompt: str, event_type: str,
                       key_base: str, cancel_check: CANCEL_CHECK | None,
                       extra_payload: dict | None = None) -> dict:
        result = self._authorized_call(prompt, cancel_check)
        seq = sum(1 for e in self._read_events(decision_id)
                  if e["type"] == event_type) + 1
        payload = {
            "content": str(result.get("content", "")),
            "usage": result.get("usage") or {},
            "prompt_sha256": self._prompt_sha256(prompt),
            **(extra_payload or {}),
        }
        with self._lock:
            self._append_event(
                decision_id, event_type, payload,
                idempotency_key=f"{key_base}-{seq}")
        return self.thread_state(decision_id)

    # ---- reads -----------------------------------------------------------

    def _resolve_analysis_payload(self, decision_id: str,
                                  payload: dict) -> dict:
        """Blob-reference payloads (coordinator provider flow) resolve to
        the stored result; inline payloads (R0 events, recovery) pass
        through.

        R3 integrity: the referenced blob MUST exist, parse as JSON, and
        hash to the referenced ``result_sha256``. A missing, corrupt, or
        digest-mismatched blob raises a stable typed
        ``storage.analysis_blob_integrity`` error — reads never silently
        show an empty analysis and review never sends an empty prompt.
        """
        if payload.get("kind") != "analysis_result":
            return payload
        digest = str(payload.get("result_sha256", ""))
        if not digest or "/" in digest or digest.startswith("."):
            raise PipelineError(
                "storage.analysis_blob_integrity",
                f"analysis event {decision_id} references a malformed "
                f"result_sha256",
                status=500)
        blob = (self.vault_root / "decisions" / decision_id
                / "analyses" / f"{digest}.json")
        try:
            stored = json_loads(blob.read_bytes())
        except FileNotFoundError:
            raise PipelineError(
                "storage.analysis_blob_integrity",
                f"analysis result blob {digest[:12]}… is missing",
                status=500) from None
        except (ValueError, OSError):
            raise PipelineError(
                "storage.analysis_blob_integrity",
                f"analysis result blob {digest[:12]}… is not readable JSON",
                status=500) from None
        if not isinstance(stored, dict):
            raise PipelineError(
                "storage.analysis_blob_integrity",
                f"analysis result blob {digest[:12]}… is not a JSON object",
                status=500)
        if sha256_hex(canonical_bytes(stored)) != digest:
            raise PipelineError(
                "storage.analysis_blob_integrity",
                f"analysis result blob {digest[:12]}… does not match its "
                f"referenced digest",
                status=500)
        merged = dict(stored)
        merged.setdefault("recovered_from_receipt",
                          bool(payload.get("recovered_from_receipt")))
        return merged

    def thread_state(self, decision_id: str) -> dict:
        """Reconciled S3 shape: UI `phase` + structured fields, plus the
        S2 `lifecycle_stage` and the raw `events` list.

        phase: draft → analysis_ready → decided → outcome_recorded →
        review_ready (the P1 real flow; there is no `submitted` step —
        create records the problem directly).

        LOCAL-P1-UX-PARITY-01 additions (append-only, additive keys):
        - `reads`: EVERY analysis result in sequence order, each marked
          legacy (free-text analysis.ready) or structured (a local.read.v1
          revision). History is never collapsed or rewritten.
        - `analysis`: the latest read in the S3 consumer shape, with an
          additive `legacy` flag (True for old free-text results).
        - `supplements` / `paused`: the S8-C explicit-loop records.
        """
        events = self._read_events(decision_id)
        if not events:
            raise PipelineError("decision.not_found",
                                f"unknown decision {decision_id}", status=404)
        state: dict[str, Any] = {"thread_id": decision_id, "events": [],
                                 "phase": "draft", "lifecycle_stage": "draft",
                                 "analysis": None, "decision": None,
                                 "outcome": None, "review": None,
                                 "reads": [], "supplements": [],
                                 "paused": False,
                                 "pending_disclosures": []}
        for event in events:
            state["events"].append({"type": event["type"],
                                    "sequence": event["sequence"]})
            if event["type"] == "problem.recorded":
                state["title"] = event["payload"].get("title", "")
                state["problem"] = event["payload"].get("problem", "")
            elif event["type"] == "analysis.ready":
                legacy_read = {
                    "legacy": True,
                    "sequence": event["sequence"],
                    "occurred_at": event.get("occurred_at", ""),
                    "summary": event["payload"].get("content", ""),
                    "usage": event["payload"].get("usage", {}),
                    "prompt_sha256": event["payload"].get("prompt_sha256", ""),
                }
                state["reads"].append(legacy_read)
                state["analysis"] = dict(legacy_read)
                state["phase"] = "analysis_ready"
                state["lifecycle_stage"] = "analyzed"
            elif event["type"] == ANALYSIS_STRUCTURED_TYPE:
                # R1: the coordinator provider flow commits a reference
                # payload ({kind: analysis_result, result_sha256, …}) with
                # the stored result in analyses/<sha>.json; R0-era events
                # carry the result inline. Resolve both.
                payload = self._resolve_analysis_payload(decision_id,
                                                         event["payload"])
                structured_read = {
                    "legacy": False,
                    "sequence": event["sequence"],
                    "occurred_at": event.get("occurred_at", ""),
                    "revision": payload.get("revision", 0),
                    "read": payload.get("read", {}),
                    "prompt_sha256": payload.get("prompt_sha256", ""),
                    "usage": payload.get("usage", {}),
                }
                if payload.get("angle"):
                    structured_read["angle"] = payload["angle"]
                if payload.get("based_on_supplement_sequence") is not None:
                    structured_read["based_on_supplement_sequence"] = \
                        payload["based_on_supplement_sequence"]
                if payload.get("recovered_from_receipt"):
                    structured_read["recovered_from_receipt"] = True
                state["reads"].append(structured_read)
                state["analysis"] = dict(structured_read)
                state["phase"] = "analysis_ready"
                state["lifecycle_stage"] = "analyzed"
            elif event["type"] == "supplement.recorded":
                state["supplements"].append({
                    "sequence": event["sequence"],
                    "occurred_at": event.get("occurred_at", ""),
                    "text": event["payload"].get("text", ""),
                })
            elif event["type"] == "decision.paused":
                state["paused"] = True
            elif event["type"] == "decision.recorded":
                state["decision"] = {"choice": event["payload"].get("choice",
                                                                    ""),
                                     "rationale":
                                         event["payload"].get("rationale", "")}
                state["phase"] = "decided"
                state["lifecycle_stage"] = "decided"
            elif event["type"] == "outcome.recorded":
                state["outcome"] = {"summary": event["payload"].get("summary",
                                                                    "")}
                state["phase"] = "outcome_recorded"
                state["lifecycle_stage"] = "outcome_recorded"
            elif event["type"] == "outcome.review":
                state["review"] = {"summary": event["payload"].get("content",
                                                                   ""),
                                   "legacy": True}
                state["phase"] = "review_ready"
                state["lifecycle_stage"] = "reviewed"
        try:
            self._run_intent_sidecar_cleanup(decision_id)
            self._run_tombstone_cleanup(decision_id)
        except OSError:
            pass  # read-cycle convergence; retried on the next cycle
        # R4: persistent confirmation-required markers and the pending
        # request survive restarts — surface them on every read.
        # R9: the unified classifier determines visibility per marker.
        committed_identities = self._committed_identities(decision_id)
        markers = self._read_markers(decision_id)
        state["pending_disclosures"] = []
        for m in markers:
            if m["code"] != self.CHARGED_CODE:
                continue
            classification = self._classify_charged_marker(
                m, decision_id, committed_identities)
            if classification == "stale_satisfied":
                continue  # not shown as a paid-confirmation request
            if classification == "corrupt":
                # corrupt context: visible with null context (safe)
                state["pending_disclosures"].append(
                    {"code": m["code"], "message": m.get("message", ""),
                     "marker": m["marker"], "context": None})
            else:  # active or context_null
                state["pending_disclosures"].append(
                    {"code": m["code"], "message": m.get("message", ""),
                     "marker": m["marker"], "context": m.get("context")})
        pending_request = [m for m in markers if m["code"] == "pending_request"]
        if pending_request:
            state["pending_request"] = pending_request[-1]
        return state

    def list_threads(self) -> list[dict]:
        rows: list[dict] = []
        decisions = self.vault_root / "decisions"
        if not decisions.is_dir():
            return rows
        for decision_dir in sorted(decisions.iterdir(), reverse=True):
            if not decision_dir.is_dir():
                continue
            manifest = decision_dir / "manifest.json"
            current = decision_dir / "current.json"
            if not manifest.is_file():
                continue
            try:
                m = json_loads(manifest.read_bytes())
                c = json_loads(current.read_bytes()) if current.is_file() else {}
            except ValueError:
                continue
            log = decision_dir / "events.jsonl"
            title = ""
            stage = "draft"
            outcome_summary = ""
            paused = False
            if log.is_file():
                for event in parse_log(log.read_bytes()).events:
                    if event["type"] == "problem.recorded":
                        title = event["payload"].get("title", "")
                    if event["type"] in ("analysis.ready", ANALYSIS_STRUCTURED_TYPE):
                        stage = "analysis_ready"
                    if event["type"] == "decision.recorded":
                        stage = "decided"
                    if event["type"] == "outcome.recorded":
                        stage = "outcome_recorded"
                        outcome_summary = str(event["payload"].get("summary", ""))
                    if event["type"] == "outcome.review":
                        stage = "review_ready"
                    if event["type"] == "decision.paused":
                        paused = True
            rows.append({"thread_id": decision_dir.name, "title": title,
                         "phase": stage, "lifecycle_stage": stage,
                         "outcome_summary": outcome_summary,
                         "paused": paused,
                         "event_count": m.get("event_count", 0),
                         "updated_at": c.get("updated_at", "")})
        return rows

    def stream_events(self, decision_id: str) -> list[dict]:
        """Persisted-state events for SSE; never fabricated."""
        events = [{"event": "analysis_started", "sequence": 1}]
        if self._find(decision_id, "analysis.ready") is not None \
                or self._find(decision_id, ANALYSIS_STRUCTURED_TYPE) is not None:
            events.append({"event": "analysis_ready", "sequence": 2})
        return events

    # ---- S4: real doctor ---------------------------------------------------

    def doctor(self) -> dict:
        """Real `neral doctor` health for Settings (S4).

        Vault integrity (identity readable, schema 1, log sample healthy),
        provider config + key_present (the key itself NEVER leaves the
        Keychain — only the boolean crosses this boundary), and observed
        permissions vs the B-14 baseline (0700 vault / 0600 vault.json).
        Zero-leak: no key material, no prompt, no nonce in the payload.
        """
        vault_ok = True
        detail = ""
        try:
            identity = Vault.open(self.vault_root).require_identity()
            if identity.get("schema_version") != 1:
                vault_ok = False
                detail = f"schema {identity.get('schema_version')}"
        except Exception as exc:  # noqa: BLE001 — report, never crash Settings
            vault_ok = False
            detail = f"{type(exc).__name__}"
        healthy_logs = True
        decisions = self.vault_root / "decisions"
        if decisions.is_dir():
            for decision_dir in sorted(decisions.iterdir())[:50]:
                log = decision_dir / "events.jsonl"
                if log.is_file() and parse_log(log.read_bytes()).state != "healthy":
                    healthy_logs = False
                    break
        vault_ok = vault_ok and healthy_logs
        # R3 blob-integrity: every analysis_result reference must have a
        # blob that exists, parses, and hashes to its digest — otherwise
        # doctor is unhealthy.
        blobs_report = self._check_analysis_blob_integrity()
        if not blobs_report["ok"]:
            vault_ok = False
            detail = detail or blobs_report["detail"]

        stored = read_provider(self.runtime_root, self.vault_id)
        provider = {
            "configured": stored is not None,
            "provider_type": (stored or {}).get("provider_type"),
            "base_url": (stored or {}).get("base_url"),
            "model": (stored or {}).get("model"),
            "key_present": bool((stored or {}).get("key_present")),
            "key_error": (stored or {}).get("key_error"),
            "ready": bool((stored or {}).get("ready")),
        }
        hint = None
        if not provider["configured"]:
            hint = ("No provider configured. Save your API key in the "
                    "app Settings (or run `neral config`) — it is stored "
                    "only in the macOS Keychain.")
        elif not provider["ready"]:
            hint = ("Provider key missing. Re-save your API key in the "
                    "app Settings (or run `neral config`).")
        if provider.get("key_error"):
            hint = (f"{hint or 'Provider key check failed.'} "
                    f"Keychain status: {provider['key_error']}.")

        def mode_of(path: Path) -> str:
            return oct(stat.S_IMODE(path.stat().st_mode)) if path.exists() else "missing"

        vault_json = self.vault_root / "vault.json"
        permissions = {
            "vault_root": mode_of(self.vault_root),
            "vault_json": mode_of(vault_json),
            "ok": (mode_of(self.vault_root) == "0o700"
                   and mode_of(vault_json) == "0o600"),
            "baseline": {"vault_root": "0o700", "vault_json": "0o600"},
        }
        # R1 billing-durability disclosure: a leftover journal that
        # entered the possibly-chargeable provider boundary without a
        # durable receipt may mean a charged call whose result was never
        # saved. Surfaced here (read-only scan) so recovery is honest;
        # the next structured analyze on that Decision rolls it forward
        # or cleans it.
        unsaved_calls = self._scan_unsaved_provider_calls()
        if unsaved_calls:
            disclosure = (
                f"{unsaved_calls} provider call(s) may have been charged "
                f"but not saved (interrupted analysis). The next analysis "
                f"of those Decisions cleans this up; nothing retries "
                f"automatically.")
            hint = f"{hint} {disclosure}" if hint else disclosure
        return {
            "healthy": vault_ok,
            "vault": {"ok": vault_ok, "root": str(self.vault_root),
                      "detail": detail},
            "provider": provider,
            "permissions": permissions,
            "analysis_blobs": blobs_report,
            "unsaved_provider_calls": unsaved_calls,
            "hint": hint,
        }

    def _check_analysis_blob_integrity(self) -> dict:
        """Verify every analysis_result reference: blob exists, parses as
        JSON, and its canonical SHA-256 equals the referenced digest
        (R3). Read-only; a failure makes doctor unhealthy."""
        report: dict[str, Any] = {"ok": True, "checked": 0, "detail": "",
                                  "missing": 0, "corrupt": 0,
                                  "digest_mismatch": 0}
        decisions = self.vault_root / "decisions"
        if not decisions.is_dir():
            return report
        for decision_dir in sorted(decisions.iterdir()):
            log = decision_dir / "events.jsonl"
            if not log.is_file():
                continue
            for event in parse_log(log.read_bytes()).events:
                payload = event.get("payload") or {}
                if not (isinstance(payload, dict)
                        and payload.get("kind") == "analysis_result"):
                    continue
                report["checked"] += 1
                digest = str(payload.get("result_sha256", ""))
                blob = decision_dir / "analyses" / f"{digest}.json"
                try:
                    stored = json_loads(blob.read_bytes())
                except FileNotFoundError:
                    report["missing"] += 1
                    report["ok"] = False
                    report["detail"] = (f"missing analysis blob for event "
                                        f"{event.get('sequence')}")
                    continue
                except (ValueError, OSError):
                    report["corrupt"] += 1
                    report["ok"] = False
                    report["detail"] = (f"unreadable analysis blob for "
                                        f"event {event.get('sequence')}")
                    continue
                if not isinstance(stored, dict) \
                        or sha256_hex(canonical_bytes(stored)) != digest:
                    report["digest_mismatch"] += 1
                    report["ok"] = False
                    report["detail"] = (f"digest mismatch for event "
                                        f"{event.get('sequence')}")
        return report

    def _scan_unsaved_provider_calls(self) -> int:
        """Count leftover intents journals that entered the possibly-
        chargeable boundary without a durable receipt, across all
        Decisions (read-only; resume() is the cleanup path)."""
        count = 0
        decisions = self.vault_root / "decisions"
        if not decisions.is_dir():
            return 0
        for decision_dir in sorted(decisions.iterdir()):
            intents = decision_dir / "intents"
            if not intents.is_dir():
                continue
            for journal_file in intents.glob("*.json"):
                try:
                    journal = json_loads(journal_file.read_bytes())
                except (ValueError, OSError):
                    continue
                if isinstance(journal, dict) \
                        and journal.get("provider_called") \
                        and not journal.get("receipt"):
                    count += 1
        return count


def json_loads(data: bytes) -> dict:
    import json

    return json.loads(data)
