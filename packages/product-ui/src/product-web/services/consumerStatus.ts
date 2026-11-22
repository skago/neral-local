/**
 * P1-016 — ONE shared consumer status projection.
 *
 * The backend read model emits the authoritative `consumer_status` key;
 * the fallback below reproduces the SAME matrix for views/fixtures that only
 * carry lifecycle/outcome fields (legacy-compatible, no independent
 * inference beyond the shared precedence). Home groups, History item status
 * and any Workspace summary all map through this single module.
 *
 * PX-4A: this module owns SEMANTIC keys and precedence only — display copy
 * lives in the i18n catalogs and is resolved through translator-aware
 * helpers (no hooks at module scope, no hard-coded labels here).
 */

export type ConsumerStatusKey =
  | "draft"
  | "thinking"
  | "needs_info"
  | "judgment_ready"
  | "waiting_outcome"
  | "observing"
  | "outcome_recorded"
  | "paused";

export interface ConsumerStatusSource {
  lifecycle_stage: string;
  analysis_status?: string;
  outcome_status?: string;
  consumer_status?: string;
}

/** Translator-aware label resolution: catalog key → localized copy. */
export type StatusTranslate = (key: string) => string;

/** Catalog keys (under the `status` namespace) — same key drives group
 *  heading semantics everywhere. */
export const CONSUMER_STATUS_LABEL_KEYS: Record<ConsumerStatusKey, string> = {
  draft: "status.draft",
  thinking: "status.thinking",
  needs_info: "status.needs_info",
  judgment_ready: "status.judgment_ready",
  waiting_outcome: "status.waiting_outcome",
  observing: "status.observing",
  outcome_recorded: "status.outcome_recorded",
  paused: "status.paused",
};

export function consumerStatusKey(t: ConsumerStatusSource): ConsumerStatusKey {
  if (
    t.consumer_status === "draft" || t.consumer_status === "thinking"
    || t.consumer_status === "needs_info" || t.consumer_status === "judgment_ready"
    || t.consumer_status === "waiting_outcome" || t.consumer_status === "observing"
    || t.consumer_status === "outcome_recorded" || t.consumer_status === "paused"
  ) {
    return t.consumer_status;
  }
  // Shared fallback matrix — mirrors backend _consumer_status precedence:
  // paused < outcome(recorded > observing > waiting) < needs_info <
  // judgment_ready < thinking < draft.
  if (t.lifecycle_stage === "paused") return "paused";
  if (t.lifecycle_stage === "decided") {
    if (t.outcome_status === "recorded") return "outcome_recorded";
    if (t.outcome_status === "observing") return "observing";
    return "waiting_outcome";
  }
  if (t.lifecycle_stage === "need_information") return "needs_info";
  if (t.lifecycle_stage === "thinking" && t.analysis_status === "ready") return "judgment_ready";
  if (t.lifecycle_stage === "draft") return "draft";
  return "thinking";
}

export function consumerStatusLabel(t: ConsumerStatusSource, translate: StatusTranslate): string {
  return translate(CONSUMER_STATUS_LABEL_KEYS[consumerStatusKey(t)]);
}

// ----------------------------- P1-017 journey-stage presentation layer

/**
 * Consumer journey stage — a pure PRESENTATION grouping over the P1-016
 * authoritative detail status (never a second lifecycle derivation, never
 * persisted). Users see four stages; detail stays as sub-status.
 */
export type JourneyStage = "in_progress" | "judgment_ready" | "decided" | "ended";

/** Catalog keys (under `status.journey`). */
export const JOURNEY_STAGE_LABEL_KEYS: Record<JourneyStage, string> = {
  in_progress: "status.journey.in_progress",
  judgment_ready: "status.journey.judgment_ready",
  decided: "status.journey.decided",
  ended: "status.journey.ended",
};

/** Item-level sub-status catalog keys (under `status.sub`) — shown on cards
 * inside a stage context (least repetitive: one useful label, never two
 * badges). */
export const JOURNEY_SUBSTATUS_LABEL_KEYS: Record<ConsumerStatusKey, string> = {
  draft: "status.sub.draft",
  thinking: "status.sub.thinking",
  needs_info: "status.sub.needs_info",
  paused: "status.sub.paused",
  judgment_ready: "status.sub.judgment_ready",
  waiting_outcome: "status.sub.waiting_outcome",
  observing: "status.sub.observing",
  outcome_recorded: "status.sub.outcome_recorded",
};

export function journeyStageOf(t: ConsumerStatusSource): JourneyStage {
  switch (consumerStatusKey(t)) {
    case "judgment_ready":
      return "judgment_ready";
    case "waiting_outcome":
    case "observing":
      return "decided";
    case "outcome_recorded":
      return "ended";
    default:
      return "in_progress"; // draft / thinking / needs_info / paused
  }
}
