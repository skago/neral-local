import { request } from "../lib/api/client";
import type { DemoActionKind } from "../lib/demo/allowlist";

export type ThreadLifecycle = "draft" | "thinking" | "need_information" | "decided" | "paused";
export type AnalysisStatus = "idle" | "running" | "ready" | "failed";
export type OutcomeState = "none" | "waiting" | "due" | "recorded";

export interface ThreadSummary {
  thread_id: string;
  lifecycle_stage: ThreadLifecycle;
  outcome_state: OutcomeState;
  ai_usage_policy: "DEFAULT" | "EXCLUDE_AUTOMATIC_REUSE";
  title: string | null;
  title_preview?: string | null;
  updated_at: string;
  archived: boolean;
  analysis_status?: AnalysisStatus;
  /** P1-013 authoritative backend derivation (never inferred client-side):
   *  waiting | observing (NOT_YET_CLEAR) | recorded (conclusive outcome). */
  outcome_status?: "" | "waiting" | "observing" | "recorded";
  /** P1-016 full authoritative consumer status key (one shared projection). */
  consumer_status?:
    | "draft" | "thinking" | "needs_info" | "judgment_ready"
    | "waiting_outcome" | "observing" | "outcome_recorded" | "paused";
}

export interface OutcomeReview {
  summary: string;
  verified: string[];
  differed: string[];
  /** P1-018: later variables split into three causally-neutral kinds. */
  new_information: string[];
  new_choices: string[];
  new_outcomes: string[];
  future: string[];
  /** Legacy P1-019 read-only field (pre-P1-035 reviews). */
  learning_candidate?: string;
  /** Legacy P1-019 field; no longer grants cognition-write authority. */
  learning_asset_id?: string;
  /** P1-035: structured tentative learning proposal (view-only). */
  learning_proposal?: {
    proposal_type:
      | "KEEP" | "QUALIFY" | "REVISE" | "QUESTION"
      | "NEW_CANDIDATE" | "NO_LEARNING_YET";
    proposal_statement: string;
    basis: string[];
    limitations: string[];
    scope?: string;
    what_to_watch_next: string[];
    understanding_ref?: string | null;
  };
  schema_version?: string;
  review_attempt_ref?: string;
  generated_at?: string;
  source_refs?: Record<string, unknown>;
  /** P1-036: user adoption state on this proposal. */
  adoption?: {
    schema_version?: string;
    status: "ACCEPTED" | "EDITED_AND_ACCEPTED" | "REJECTED" | "DEFERRED";
    action?: string;
    action_id?: string;
    acted_at?: string;
    final_statement?: string | null;
    target_understanding_id?: string | null;
    target_understanding_version_before?: number | null;
    target_understanding_version_after?: number | null;
    evidence_relationship_id?: string | null;
    resulting_evidence_maturity?: string | null;
    resulting_ownership?: string | null;
    meaning_stale_reason?: string | null;
    idempotency_key?: string;
    /** P1-036/P1-037 fields already returned by the backend adoption
     *  payload (contract typing synchronization only — no API change). */
    proposal_type?: string | null;
    canonical_statement?: string | null;
    current_version?: number | null;
    quality_state?: string | null;
    evidence_revision?: string | null;
    meaning_stale_marked?: boolean;
    edited_statement?: string | null;
    adoption_effect?: string | null;
  };
}

export interface ThreadOutcome {
  fact: string;
  interpretation: string | null;
  comparison?: "MATCHED" | "DIFFERENT" | "NOT_YET_CLEAR" | null;
  recorded_at: string;
  /** P1-014: authoritative review flags from the read model. */
  review?: OutcomeReview | null;
  review_eligible?: boolean;
  review_available?: boolean;
}

export interface ConsultativeOptionView {
  label: string;
  meaning: string;
  strengths: string[];
  costs_or_risks: string[];
  key_condition: string;
  source?: "USER" | "PCOS_SUGGESTED";
}

export interface ConsultativeView {
  problem_frame: string;
  options: ConsultativeOptionView[];
  current_ranking: string[];
  decisive_factors: string[];
}

export interface ReflectionResponseView {
  /** Owner-approved v1.1: first-class Reflection payload (additive; legacy
   *  stored outputs render through the judgment/sections path). Sparse
   *  fields are null and must never render as empty headings. */
  schema_version: string;
  orientation: string;
  emerging_meaning: string | null;
  evidence_boundary: string | null;
  carry_forward_cue: string | null;
}

export interface AnalysisResultView {
  judgment: string;
  key_reasons: string[];
  next_action: string | null;
  what_would_change: string[];
  output_mode?: "DIRECT" | "CONDITIONAL" | "CONSULTATIVE" | "NOT_APPLICABLE";
  recommendation_readiness?: "READY_TO_DECIDE" | "NOT_READY_TO_DECIDE" | "NOT_APPLICABLE";
  /** P1-012: REFLECTION = non-decision input; no decision CTAs. */
  response_intent?: "DECISION" | "REFLECTION";
  reflection_response?: ReflectionResponseView | null;
  critical_unknowns?: string[];
  sections?: Record<string, string>;
  /** P1-032: what each relevant understanding actually changed in the
   *  committed analysis (minimal read-only projection). */
  relevant_context_effects?: RelevantContextEffectView[];
  /** P1-033: the AI recommendation as an analysis artifact — explicitly
   *  NOT the user decision (final_decision is a separate user-owned field). */
  recommendation?: {
    summary: string | null;
    readiness?: string | null;
    mode?: string | null;
    output_mode?: string | null;
    attempt_ref?: string | null;
    stale?: boolean;
  };
  consultative?: ConsultativeView;
}

export interface ThreadView {
  thread_id: string;
  lifecycle_stage: ThreadLifecycle;
  ai_usage_policy: "DEFAULT" | "EXCLUDE_AUTOMATIC_REUSE";
  client_rev: number;
  title: string | null;
  current_problem: string | null;
  has_situation: boolean;
  analysis: { status: AnalysisStatus; stale: boolean; error_class?: string | null };
  analysis_result:
    | (AnalysisResultView & { incomplete?: boolean; reason_code?: string })
    | {
        incomplete: true;
        reason_code?: string;
        relevant_context_effects?: RelevantContextEffectView[];
      }
    | null;
  outcome_state: OutcomeState;
  /** P0-019: outcome recorded before the decision was revised — read-only
   *  history, never silently lost. */
  previous_outcome?: ThreadOutcome | null;
  outcome: ThreadOutcome | null;
  final_decision: string | null;
  decision_note: string | null;
  /** P1-033: post-commit provenance — the recommendation snapshot at
   *  commit time stays a separate artifact from the user decision. */
  commitment?: {
    commitment_source: string | null;
    committed_at: string | null;
    recommendation_snapshot: string | null;
    analysis_attempt_ref: string | null;
  } | null;
  paused: boolean;
  archived: boolean;
  created_at: string;
  updated_at: string;
}

export interface ClarificationQuestionView {
  id: string;
  question: string;
}

export interface ResumeState {
  thread_id: string;
  lifecycle_stage: ThreadLifecycle;
  analysis: {
    status: AnalysisStatus;
    stale: boolean;
    retry_available: boolean;
    error_class?: string | null;
  };
  clarification_remaining: number;
  clarification_questions?: ClarificationQuestionView[];
  clarification_degraded?: boolean;
  has_decision: boolean;
  has_outcome: boolean;
  outcome_state: OutcomeState;
  is_paused: boolean;
  next_required_action: string;
}

export interface RelevantPastView {
  id: string;
  kind: string;
  title: string | null;
  reason: string | null;
  status: string | null;
  /** EX-05: present only when kind === "episode" — the user-facing
   * projection (situation at the time, decision, recorded execution/
   * outcome with boundary labels). Internal ids never render. */
  episode?: {
    decision: { value: string | null; boundary: string };
    execution: { actual_execution: string | null; boundary: string };
    outcome: { actual_outcome: string | null; boundary: string };
    situation_snapshot: {
      current_problem: string | null;
      situation_id: string | null;
      captured_at: string | null;
      boundary: string;
    };
    has_outcome: boolean;
  };
}

/** P1-031: a long-term Understanding that survived deterministic
 *  eligibility + one batched contextual relevance judgment for THIS
 *  decision. A perspective/reference — never an instruction. */
export interface RelevantUnderstandingView {
  source_ref: string;
  canonical_understanding: string;
  relevance: string;
  relevance_reason: string | null;
  matched_decision_structure: string | null;
  important_difference: string | null;
  decision_question: string | null;
  evidence_maturity: string;
  ownership_state: string;
  mode: string;
}

/** P1-032: what one relevant understanding actually changed in the
 *  committed analysis (minimal read-only projection). */
export interface RelevantContextEffectView {
  source_ref: string;
  applicability: "APPLIES" | "BOUNDARY_CASE" | "NOT_USED" | "DIFFERENT_CONTEXT";
  affected_elements: string[];
  effect_summary: string | null;
}

export interface WorkingContextView {
  thread_id: string;
  has_relevant_past: boolean;
  relevant_past: RelevantPastView | null;
  has_long_term_context: boolean;
  long_term_understanding: { meaning: string | null } | null;
  /** P1-031 relevance read model (zero provider calls on read). */
  relevance_status?: "not_run" | "completed" | "none_found" | "degraded";
  relevant_understandings?: RelevantUnderstandingView[];
}

export const threadService = {
  createThread: (input: { title?: string; current_problem?: string }) =>
    request<{ thread_id: string; lifecycle_stage: "draft" }>("/api/v1/decision-threads", {
      method: "POST",
      body: JSON.stringify(input),
    }),
  listThreads: (view?: string) =>
    request<{ threads: ThreadSummary[] }>(
      `/api/v1/decision-threads${view ? `?view=${view}` : ""}`,
    ),
  searchThreads: (input: {
    query?: string;
    status?: string;
    cursor?: string;
    pageSize?: number;
    includeArchived?: boolean;
  }) => {
    const params = new URLSearchParams();
    if (input.query) params.set("q", input.query);
    if (input.status && input.status !== "all") params.set("status", input.status);
    if (input.cursor) params.set("cursor", input.cursor);
    params.set("page_size", String(input.pageSize ?? 20));
    if (input.includeArchived) params.set("include_archived", "true");
    return request<{ threads: ThreadSummary[]; next_cursor: string | null; has_more: boolean }>(
      `/api/v1/decision-threads?${params.toString()}`,
    );
  },
  getThread: (id: string) => request<ThreadView>(`/api/v1/decision-threads/${id}`),
  getResumeState: (id: string) => request<ResumeState>(`/api/v1/decision-threads/${id}/resume`),
  updateDraft: (
    id: string,
    input: { title?: string; current_problem?: string },
    clientRev: number,
  ) =>
    request<{ thread_id: string; client_rev: number }>(
      `/api/v1/decision-threads/${id}/draft`,
      { method: "PATCH", body: JSON.stringify({ ...input, client_rev: clientRev }) },
    ),
  submit: (id: string) =>
    request<{ thread_id: string; lifecycle_stage: string; idempotent?: boolean }>(
      `/api/v1/decision-threads/${id}/submit`,
      { method: "POST", body: JSON.stringify({}) },
    ),
  // PX-4B: `uiLocale` is an advisory HINT only — the backend owns final
  // content-locale resolution and persists it per thread.
  runAnalysis: (
    id: string,
    retry = false,
    uiLocale?: "en" | "zh-CN",
    /** EX-05R2: request-scoped authorization for exactly ONE excluded
     * episode event (decision-event id) — consumed only by this run and
     * never persisted as a policy change. */
    includeOnceSourceId?: string,
    /** S4 §13.1: explicit typed Demo invocation descriptor (closed union).
     *  Internal request option ONLY — never serialized into body or URL. */
    demoAction?: DemoActionKind,
  ) =>
    request<{
      thread_id: string;
      status: string;
      questions?: number;
      reason?: string;
      violations?: string[];
    }>(
      `/api/v1/decision-threads/${id}/analysis/run${retry ? "?retry=true" : ""}`,
      {
        method: "POST",
        body: JSON.stringify({
          ...(uiLocale ? { ui_locale: uiLocale } : {}),
          ...(includeOnceSourceId
            ? { include_once_source_id: includeOnceSourceId }
            : {}),
        }),
      },
      true,
      { demoAction },
    ),
  /** P1-019: confirm the review-proposed learning (tentative understanding). */
  affirmTentative: (assetId: string) =>
    request<{ asset_id: string }>(`/api/v1/patterns/${assetId}/affirm`, {
      method: "POST",
      body: JSON.stringify({}),
    }),
  correctUnderstanding: (assetId: string, meaning: string) =>
    request<{ asset_id: string }>(`/api/v1/patterns/${assetId}`, {
      method: "PUT",
      body: JSON.stringify({ user_statement: meaning }),
    }),
  excludeUnderstanding: (assetId: string) =>
    request<{ asset_id: string }>(`/api/v1/patterns/${assetId}`, {
      method: "PUT",
      body: JSON.stringify({ ai_usage_policy: "EXCLUDE_AUTOMATIC_REUSE" }),
    }),
  generateOutcomeReview: (
    id: string,
    uiLocale?: "en" | "zh-CN",
    demoAction?: DemoActionKind,
  ) =>
    request<{ thread_id: string; status: "committed" | "existing"; review: OutcomeReview }>(
      `/api/v1/decision-threads/${id}/outcome/review`,
      { method: "POST", body: JSON.stringify({}) },
      true,
      { demoAction },
    ),
  retryAnalysis: (id: string) =>
    request<{ thread_id: string; status: string; attempt_ref?: string }>(
      `/api/v1/decision-threads/${id}/analysis/retry`,
      { method: "POST", body: JSON.stringify({}) },
    ),
  answerClarification: (id: string, answers: Record<string, string>) =>
    request<{ thread_id: string; answered: number; remaining: number }>(
      `/api/v1/decision-threads/${id}/clarification/answers`,
      { method: "POST", body: JSON.stringify({ answers }) },
    ),
  submitClarification: (id: string) =>
    request<{ thread_id: string; lifecycle_stage: string; idempotent?: boolean }>(
      `/api/v1/decision-threads/${id}/clarification/submit`,
      { method: "POST", body: JSON.stringify({}) },
    ),
  recordDecision: (
    id: string,
    input: {
      final_decision: string;
      decision_note?: string;
      commitment_source?: "ACCEPTED_RECOMMENDATION" | "CHOSE_DIFFERENTLY" | "CUSTOM" | "INDEPENDENT";
      analysis_attempt_ref?: string;
      idempotency_key?: string;
      expected_client_rev?: number;
    },
  ) =>
    request<{ thread_id: string; lifecycle_stage: string; idempotent_replay?: boolean }>(
      `/api/v1/decision-threads/${id}/decision`,
      { method: "POST", body: JSON.stringify(input) },
    ),
  reviseDecision: (
    id: string,
    input: {
      final_decision: string;
      decision_note?: string;
      commitment_source?: "ACCEPTED_RECOMMENDATION" | "CHOSE_DIFFERENTLY" | "CUSTOM" | "INDEPENDENT";
      analysis_attempt_ref?: string;
      idempotency_key?: string;
      expected_client_rev?: number;
    },
  ) =>
    request<{ thread_id: string; lifecycle_stage: string; idempotent_replay?: boolean }>(
      `/api/v1/decision-threads/${id}/decision/revise`,
      { method: "POST", body: JSON.stringify(input) },
    ),
  /** P1-034 structured observation (Observe records reality; Learn
   *  interprets it — never mixed). recorded != success. */
  recordOutcome: (
    id: string,
    input: {
      execution_status?:
        | "NOT_STARTED" | "IN_PROGRESS" | "PARTIALLY_EXECUTED"
        | "COMPLETED_AS_DECIDED" | "CHANGED_COURSE";
      observation_stage?: "INTERIM" | "FINAL";
      actual_execution?: string;
      actual_outcome?: string;
      user_evaluation?: string;
      observed_at?: string;
      idempotency_key?: string;
      expected_client_rev?: number;
      fact?: string;
      interpretation?: string;
      comparison?: "MATCHED" | "DIFFERENT" | "NOT_YET_CLEAR";
    },
  ) =>
    request<{ thread_id: string; outcome_state: string; observation_id?: string }>(
      `/api/v1/decision-threads/${id}/outcome`,
      { method: "POST", body: JSON.stringify(input) },
    ),
  /** P1-034 §31: reschedule the observation follow-up WITHOUT creating an
   *  Outcome (keeps waiting; deterministic command). */
  rescheduleFollowUp: (
    id: string,
    input: { followup_at: string; idempotency_key?: string; expected_client_rev?: number },
  ) =>
    request<{ thread_id: string; outcome_state: string; idempotent_replay?: boolean }>(
      `/api/v1/decision-threads/${id}/outcome/follow-up`,
      { method: "POST", body: JSON.stringify(input) },
    ),
  /** P1-036: explicit user adoption of a committed Learning Proposal —
   *  one atomic server command (understanding + evidence + E/U + Meaning
   *  stale). Zero provider calls. */
  adoptLearningProposal: (
    id: string,
    input: {
      action: "ACCEPT" | "EDIT_AND_ACCEPT" | "REJECT" | "DEFER";
      review_attempt_ref: string;
      proposal_fingerprint: string;
      expected_observation_id?: string;
      expected_decision_revision_ref?: Record<string, unknown>;
      expected_understanding_version?: number;
      edited_statement?: string;
      idempotency_key: string;
    },
  ) =>
    request<{ thread_id: string; adoption: Record<string, unknown> }>(
      `/api/v1/decision-threads/${id}/outcome/review/adoption`,
      { method: "POST", body: JSON.stringify(input) },
    ),
  pause: (id: string) =>
    request<{ thread_id: string; lifecycle_stage: string; paused_from: string }>(
      `/api/v1/decision-threads/${id}/pause`,
      { method: "POST", body: JSON.stringify({}) },
    ),
  resume: (id: string) =>
    request<{ thread_id: string; lifecycle_stage: string }>(
      `/api/v1/decision-threads/${id}/resume`,
      { method: "POST", body: JSON.stringify({}) },
    ),
  archiveThread: (id: string) =>
    request<{ thread_id: string; archived: boolean; idempotent?: boolean }>(
      `/api/v1/decision-threads/${id}/archive`,
      { method: "POST", body: JSON.stringify({}) },
    ),
  deleteThread: (id: string) =>
    request<{ thread_id: string; deleted: boolean }>(
      `/api/v1/decision-threads/${id}`,
      { method: "DELETE" },
    ),
  reframe: (id: string, newProblem: string, reopen = false) =>
    request<{ thread_id: string; lifecycle_stage: string; reframed: boolean; idempotent?: boolean }>(
      `/api/v1/decision-threads/${id}/reframe`,
      { method: "POST", body: JSON.stringify({ current_problem: newProblem, reopen }) },
    ),
  addNewInformation: (id: string, content: string, clientRef: string) =>
    request<{ thread_id: string; revision_id: string; analysis_status: string; idempotent: boolean }>(
      `/api/v1/decision-threads/${id}/new-information`,
      { method: "POST", body: JSON.stringify({ content, client_ref: clientRef }) },
    ),
  getAnalysisRevisions: (id: string) =>
    request<DecisionEvolution>(
      `/api/v1/decision-threads/${id}/analysis/revisions`,
    ),
  getRelevantPast: (id: string) =>
    request<WorkingContextView>(`/api/v1/decision-threads/${id}/relevant-past`),
  rejectRelevantPast: (id: string, relevantPastId: string) =>
    request<{ thread_id: string; rejected: boolean }>(
      `/api/v1/decision-threads/${id}/relevant-past/${relevantPastId}/reject`,
      { method: "POST", body: JSON.stringify({}) },
    ),
  /** P1-031: 「这次不相关」— decision-local dismissal of one surfaced
   *  relevant understanding. Never changes the Understanding itself. */
  dismissRelevantUnderstanding: (id: string, understandingAssetId: string) =>
    request<{ thread_id: string; dismissed: string; remaining: number }>(
      `/api/v1/decision-threads/${id}/relevant-understandings/${understandingAssetId}/dismiss`,
      { method: "POST", body: JSON.stringify({}) },
    ),
};

export type DecisionEvolutionProjection = {
  judgment?: string | null;
  next_action?: string | null;
  recommendation_readiness?: string | null;
  recommendation_mode?: string | null;
  output_mode?: string | null;
  critical_unknowns?: string[];
  what_would_change?: string[];
};

export type DecisionEvolutionChange = {
  kind: string;
  before?: unknown;
  after?: unknown;
  added?: string[];
  removed?: string[];
};

export type DecisionEvolution = {
  thread_id: string;
  current: DecisionEvolutionProjection | null;
  entries: Array<{
    revision_id: string;
    submitted_at: string | null;
    new_information: string;
    before: DecisionEvolutionProjection | null;
    after: DecisionEvolutionProjection | null;
    update_status: "ready" | "pending" | "failed" | "unavailable";
    changes: DecisionEvolutionChange[];
  }>;
};
