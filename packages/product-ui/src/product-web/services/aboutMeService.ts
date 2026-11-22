import { request } from "../lib/api/client";
import type { DemoActionKind } from "../lib/demo/allowlist";

export interface UnderstandingCard {
  asset_id: string;
  pattern_asset_id: string;
  meaning: string;
  user_owned: boolean;
  applicability_state: "active" | "inactive";
  ai_usage_policy: "DEFAULT" | "EXCLUDE_AUTOMATIC_REUSE";
  /** P0-021: real origin — user_rewritten | user_confirmed (stable) or the
   *  tentative hint; drives the why-panel provenance line. */
  provenance?: "user_rewritten" | "user_confirmed" | "recent_decision" | "recent_decisions";
  /** P1-026 dual axes — backend-authoritative, independently derived:
   *  evidence maturity (support-only) × ownership state. */
  evidence_maturity?: "E0" | "E1" | "E2" | "E3";
  ownership_state?: "U0" | "U1" | "U2" | "U3";
}

/** P1-009 Slice B: early-value tentative understanding (system hypothesis,
 * never user-confirmed). Provenance is a natural-language hint derived from
 * real evidence counts server-side — no numeric debug surface. */
export interface TentativeUnderstandingCard extends UnderstandingCard {
  provenance_hint: "recent_decision" | "recent_decisions";
}

export interface AboutMeView {
  understandings: UnderstandingCard[];
  inactive: UnderstandingCard[];
  tentative: TentativeUnderstandingCard[];
  /** P1-010: understandings the user stopped from automatic reuse. */
  excluded: UnderstandingCard[];
}

export interface EvidenceItem {
  relationship_id: string;
  moment_asset_id: string;
  title: string;
  occurred_at: string | null;
  /** P1-020 grounding: quote-backed items carry their evidence kind. */
  evidence_source?: string;
  /** P1-023: support = materially supporting; related = deterministic
   *  legacy link shown as related experience/early source only. */
  kind?: "support" | "related";
  /** P1-029: persisted PCOS behavioural signal for this support row
   *  (selected server-side from linked review-verified statements).
   *  Empty/absent → the panel omits the signal section entirely. */
  signal?: string;
}

/** Meaning Layer v1 — the bounded contextual implications of ONE
 *  Understanding. Evidence answers "why believe this"; Meaning answers
 *  "when is this useful". Two separate panels, never merged. */
export interface MeaningPackagePayload {
  core_implication: string;
  helps_when: string;
  watch_out_when: string;
  observe_next: { cue: string; reflection_question: string };
  possible_explanation: { enabled: boolean; text: string; epistemic_note: string };
}

export type MeaningStatus =
  | "NOT_GENERATED"
  | "GENERATING"
  | "READY"
  | "STALE"
  | "FAILED";

export interface MeaningView {
  asset_id: string;
  locale: string;
  status: MeaningStatus;
  content_origin: "generated" | "user_edited" | "none";
  meaning: MeaningPackagePayload | null;
  /** preserved AI proposal when the user's wording is effective */
  generated_proposal: MeaningPackagePayload | null;
  stale_reason: string | null;
  error_code: string | null;
  evidence_maturity: "E0" | "E1" | "E2" | "E3";
  ownership_state: "U0" | "U1" | "U2" | "U3";
  generation_disabled: boolean;
  cache_hit: boolean;
}

export const aboutMeService = {
  list: () => request<AboutMeView>("/api/v1/patterns/about-me/list"),
  affirm: (assetId: string) =>
    request<UnderstandingCard>(`/api/v1/patterns/${assetId}`, {
      method: "PUT",
      body: JSON.stringify({ applicability_state: "active" }),
    }),
  correct: (assetId: string, correctedMeaning: string) =>
    request<UnderstandingCard>(`/api/v1/patterns/${assetId}`, {
      method: "PUT",
      body: JSON.stringify({ user_statement: correctedMeaning }),
    }),
  exclude: (assetId: string) =>
    request<UnderstandingCard>(`/api/v1/patterns/${assetId}`, {
      method: "PUT",
      body: JSON.stringify({ ai_usage_policy: "EXCLUDE_AUTOMATIC_REUSE" }),
    }),
  reactivate: (assetId: string) =>
    request<UnderstandingCard>(`/api/v1/patterns/${assetId}`, {
      method: "PUT",
      body: JSON.stringify({ applicability_state: "active", ai_usage_policy: "DEFAULT" }),
    }),
  evidence: (assetId: string) =>
    request<EvidenceItem[]>(`/api/v1/patterns/${assetId}/evidence`),
  /** P1-009 Slice C: explicit user confirmation of a tentative
   *  understanding — meaning becomes user-owned. */
  affirmTentative: (assetId: string) =>
    request<UnderstandingCard>(`/api/v1/patterns/${assetId}/affirm`, {
      method: "POST",
      body: JSON.stringify({}),
    }),
  // PX-4B: every Meaning operation is EXPLICITLY locale-scoped by the
  // active UI locale — the locale selects which persisted Meaning row is
  // read/generated/edited. A UI switch alone never calls any of these.
  /** Meaning Layer v1: read + stale reconciliation only — the server never
   *  generates on GET, so lazy expansion is zero-cost. */
  meaning: (assetId: string, locale: "en" | "zh-CN" = "zh-CN") =>
    request<MeaningView>(
      `/api/v1/patterns/${assetId}/meaning?locale=${encodeURIComponent(locale)}`,
    ),
  /** Explicit user trigger only. regenerate=true is sent exclusively after
   *  the UI warned that the new AI version replaces the user's edits. */
  generateMeaning: (
    assetId: string,
    regenerate = false,
    locale: "en" | "zh-CN" = "zh-CN",
    /** S4 §13.1: explicit typed Demo invocation descriptor (closed union).
     *  Internal request option ONLY — never serialized into body or URL. */
    demoAction?: DemoActionKind,
  ) =>
    request<MeaningView>(`/api/v1/patterns/${assetId}/meaning/generate`, {
      method: "POST",
      body: JSON.stringify({ regenerate, locale }),
    }, true, { demoAction }),
  /** Complete structured package replace (no free-form merge). */
  editMeaning: (
    assetId: string,
    pkg: MeaningPackagePayload,
    locale: "en" | "zh-CN" = "zh-CN",
  ) =>
    request<MeaningView>(`/api/v1/patterns/${assetId}/meaning`, {
      method: "PATCH",
      body: JSON.stringify({ package: pkg, locale }),
    }),
  /** Meaning-only feedback; understanding_itself_wrong routes the user
   *  into the existing Understanding review flow. */
  feedbackMeaning: (
    assetId: string,
    feedbackCode: "meaning_too_far" | "help_context_wrong" | "watch_out_wrong" | "understanding_itself_wrong",
    locale: "en" | "zh-CN" = "zh-CN",
  ) =>
    request<{ recorded: boolean; next_action: string | null }>(
      `/api/v1/patterns/${assetId}/meaning/feedback?locale=${encodeURIComponent(locale)}`,
      { method: "POST", body: JSON.stringify({ feedback_code: feedbackCode }) },
    ),
};
