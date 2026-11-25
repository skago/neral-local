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
import threading
import uuid
from pathlib import Path
from typing import Callable, Any

from packages.contracts.local_read import (
    READ_SCHEMA_VERSION, assemble_stored_read, extract_user_numbers,
    parse_and_validate,
)
from providers.config import build_config, read_provider
from providers.openai_compat import ProviderConfig, ProviderError, chat_completion
from storage.filesystem.neral_vault import projections
from storage.filesystem.neral_vault.coordinator import append_decision_event
from storage.filesystem.neral_vault.events import parse_log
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
    "Decision: {decision}\nAnalysis: {analysis}\n"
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
# intentionally absent from the requested shape).
_READ_SHAPE_EXAMPLE = {
    "schema": READ_SCHEMA_VERSION,
    "readiness": "ready | not_ready",
    "mode": "direct | conditional | consultative",
    "judgment": "<conditional judgment in the user's language>",
    "premise": "<the premise this judgment rests on>",
    "known_basis": [
        {"text": "<one basis item>", "kind": "user_fact | model_inference | unverified"}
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
        "- NEVER invent precise figures (percentages, headcounts, deadlines,"
        " confidence levels). Numbers must come from the user, or be marked in"
        " the same sentence as a suggested range/approximation (e.g. 大约/roughly).",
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
                "no provider is configured; run `neral config`",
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
        if provider_call is not None:
            self._provider_call = provider_call
        else:
            self._provider_call = _real_provider_call(
                self.runtime_root, self.vault_id, {})

    # ---- helpers ---------------------------------------------------------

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
            append_decision_event(
                self._vault(), decision_id, "problem.recorded",
                {"title": title, "problem": problem},
                idempotency_key=f"{decision_id}-problem")
        return decision_id

    def analyze(self, decision_id: str,
                cancel_check: CANCEL_CHECK | None = None,
                structured: bool = False, angle: str = "",
                supplement_sequence: int | None = None) -> dict:
        """Run the analysis step.

        Default (structured=False) keeps the S2 legacy free-text behavior
        unchanged. structured=True runs the local.read.v1 contract: strict
        JSON in the user's primary language, contract-validated, appended
        as a versioned analysis.structured event. A re-analysis (one
        already exists) requires a new angle or a confirmed supplement —
        every prior read is retained.
        """
        title, problem = self._problem_text(decision_id)
        if structured:
            return self._analyze_structured(
                decision_id, title, problem, cancel_check, angle,
                supplement_sequence)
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
                            supplement_sequence: int | None) -> dict:
        events = self._read_events(decision_id)
        prior = [e for e in events
                 if e["type"] in ("analysis.ready", ANALYSIS_STRUCTURED_TYPE)]
        supplement_text = ""
        if supplement_sequence is not None:
            supplement_text = self._supplement_text(events, supplement_sequence)
        if prior and not angle.strip() and not supplement_text:
            raise PipelineError(
                "analysis.reanalysis_reason_required",
                "a new analysis needs a new angle or a confirmed supplement",
                status=422)
        language = detect_content_language(
            " ".join(x for x in (problem, angle, supplement_text) if x))
        prompt = structured_prompt(title, problem, language, angle,
                                   supplement_text)
        result = self._authorized_call(prompt, cancel_check)
        obj, errors = parse_and_validate(
            str(result.get("content", "")),
            expected_language=language,
            user_numbers=extract_user_numbers(problem, angle, supplement_text),
        )
        if errors:
            # typed operable failure; NOTHING is persisted (no free-text
            # fallback, no retry, no partial commit)
            raise PipelineError(
                "analysis.schema_invalid",
                f"provider response failed the {READ_SCHEMA_VERSION} "
                f"contract: {'; '.join(errors[:5])}",
                status=502)
        revision = sum(1 for e in events
                       if e["type"] == ANALYSIS_STRUCTURED_TYPE) + 1
        prompt_sha = self._prompt_sha256(prompt)
        read = assemble_stored_read(
            obj, long_term_context_used=False,  # About Me stays UX-PARITY-02
            prompt_sha256=prompt_sha, usage=result.get("usage") or {})
        payload: dict[str, Any] = {
            "schema": READ_SCHEMA_VERSION,
            "revision": revision,
            "read": read,
            "prompt_sha256": prompt_sha,
            "usage": read["provenance"]["usage"],
        }
        if angle.strip():
            payload["angle"] = angle.strip()
        if supplement_sequence is not None:
            payload["based_on_supplement_sequence"] = supplement_sequence
        with self._lock:
            append_decision_event(
                self._vault(), decision_id, ANALYSIS_STRUCTURED_TYPE, payload,
                idempotency_key=f"{decision_id}-analysis-structured-{revision}")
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
            append_decision_event(
                self._vault(), decision_id, "supplement.recorded",
                {"text": text}, idempotency_key=f"{decision_id}-supplement-{seq}")
        return self.thread_state(decision_id)

    def pause(self, decision_id: str) -> dict:
        """Set aside: append a pause event only. Provider-free, reversible
        in the sense that it never blocks any later user action."""
        if self._find(decision_id, "decision.paused") is not None:
            return self.thread_state(decision_id)
        with self._lock:
            append_decision_event(
                self._vault(), decision_id, "decision.paused", {},
                idempotency_key=f"{decision_id}-pause")
        return self.thread_state(decision_id)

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
            append_decision_event(
                self._vault(), decision_id, "decision.recorded",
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
            append_decision_event(
                self._vault(), decision_id, "outcome.recorded",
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
        # fields or the legacy free text), never from a rewrite of history
        analysis_text = ""
        if structured and (legacy is None
                           or structured[-1]["sequence"] > legacy["sequence"]):
            read = structured[-1]["payload"].get("read", {})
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
            append_decision_event(
                self._vault(), decision_id, event_type, payload,
                idempotency_key=f"{key_base}-{seq}")
        return self.thread_state(decision_id)

    # ---- reads -----------------------------------------------------------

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
                                 "paused": False}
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
                structured_read = {
                    "legacy": False,
                    "sequence": event["sequence"],
                    "occurred_at": event.get("occurred_at", ""),
                    "revision": event["payload"].get("revision", 0),
                    "read": event["payload"].get("read", {}),
                    "prompt_sha256": event["payload"].get("prompt_sha256", ""),
                    "usage": event["payload"].get("usage", {}),
                }
                if event["payload"].get("angle"):
                    structured_read["angle"] = event["payload"]["angle"]
                if event["payload"].get("based_on_supplement_sequence") is not None:
                    structured_read["based_on_supplement_sequence"] = \
                        event["payload"]["based_on_supplement_sequence"]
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

        stored = read_provider(self.runtime_root, self.vault_id)
        provider = {
            "configured": stored is not None,
            "provider_type": (stored or {}).get("provider_type"),
            "base_url": (stored or {}).get("base_url"),
            "model": (stored or {}).get("model"),
            "key_present": bool((stored or {}).get("key_present")),
            "ready": bool((stored or {}).get("ready")),
        }
        hint = None
        if not provider["configured"]:
            hint = "No provider configured. Run `neral config` to store your BYOK key in the macOS Keychain."
        elif not provider["ready"]:
            hint = "Provider key missing. Run `neral config` again to re-store the key."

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
        return {
            "healthy": vault_ok,
            "vault": {"ok": vault_ok, "root": str(self.vault_root),
                      "detail": detail},
            "provider": provider,
            "permissions": permissions,
            "hint": hint,
        }


def json_loads(data: bytes) -> dict:
    import json

    return json.loads(data)
