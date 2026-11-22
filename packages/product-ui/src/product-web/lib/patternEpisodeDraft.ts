/**
 * Pattern V2.1-D1 episode review model (frontend-only, no persistence).
 *
 * A narrative episode is a DRAFT, not a domain asset:
 *   Narrative Episode ≠ Confirmed Moment ≠ Confirmed Evidence.
 * Only the user may confirm an episode into a Moment, and only a user action
 * decides whether that Moment supports / challenges the Pattern.
 *
 * Review state is transient frontend state. The only durable write-back is the
 * episode → Moment provenance inside the existing `ai_draft.source_episodes`
 * JSONB (`created_moment_asset_id`), which enables cross-refresh recovery
 * without any DB migration or new entity.
 */
import type { PatternV21Analysis } from "../types";

export type EpisodeRelation = "none" | "support" | "counter" | null;

export type EpisodeReviewStatus =
  | "pending"
  | "editing"
  | "saving"
  | "created_unconfirmed"
  | "saved"
  | "deferred"
  | "linking"
  | "linked_support"
  | "linked_counter"
  | "link_failed";

export type EpisodeDraft = {
  local_id: string;
  order: number;
  title: string;
  summary: string;
  source_excerpt: string | null;
  occurred_at: string | null;
  recurring_context: string;
  recurring_behavior: string;
  difference_note: string;

  status: EpisodeReviewStatus;
  momentId: string | null;
  relation: EpisodeRelation;
  error: string | null;
  // D1-T01: Moment record created but confirmation (validateCard) not complete.
  // Kept so 完成确认 retry can call ONLY validateCard with the same identifiers.
  createdMomentExperienceId: string | null;
  createdCardId: string | null;
  // D1-T02: Moment confirmed but episode→Moment provenance write-back failed.
  // The warning must stay visible while the Moment itself remains a confirmed
  // user-owned fact; retry re-runs ONLY the provenance merge+PUT.
  provenanceFailed: boolean;
};

export const SAVED_STATUSES: ReadonlySet<EpisodeReviewStatus> = new Set([
  "saved",
  "linking",
  "linked_support",
  "linked_counter",
  "link_failed",
]);

export function isSavedStatus(status: EpisodeReviewStatus): boolean {
  return SAVED_STATUSES.has(status);
}

export function isLinkedStatus(status: EpisodeReviewStatus): boolean {
  return status === "linked_support" || status === "linked_counter";
}

/** Fallback label when the AI payload is malformed (§70/§71). Never invents content. */
export function episodeDisplayTitle(draft: Pick<EpisodeDraft, "title" | "order">): string {
  return draft.title || `经历 ${draft.order}`;
}

/** Derive review drafts from the persisted V2.1 analysis (source_episodes). */
export function deriveEpisodeDrafts(v21: PatternV21Analysis | null): EpisodeDraft[] {
  if (!v21) return [];
  return (v21.source_episodes ?? []).map((episode, index) => {
    const localId =
      typeof episode.id === "string" && episode.id.trim() ? episode.id : `episode-${index}`;
    const momentId =
      typeof episode.created_moment_asset_id === "string" && episode.created_moment_asset_id
        ? episode.created_moment_asset_id
        : null;
    return {
      local_id: localId,
      order: index + 1,
      title: (episode.title ?? "").trim(),
      summary: (episode.summary ?? "").trim(),
      source_excerpt: null,
      occurred_at: null,
      recurring_context: (episode.recurring_context ?? "").trim(),
      recurring_behavior: (episode.recurring_behavior ?? "").trim(),
      difference_note: (episode.difference_note ?? "").trim(),
      status: momentId ? "saved" : "pending",
      momentId,
      relation: null,
      error: null,
      createdMomentExperienceId: null,
      createdCardId: null,
      provenanceFailed: false,
    };
  });
}

export type EpisodeAction =
  | { type: "startEdit"; localId: string }
  | { type: "cancelEdit"; localId: string }
  | { type: "applyEdit"; localId: string; title: string; summary: string; occurredAt: string | null }
  | { type: "startSave"; localId: string }
  | { type: "structureReady"; localId: string }
  | { type: "saveFailed"; localId: string; error: string }
  | { type: "saved"; localId: string; momentId: string }
  // D1-T01: Moment record created but confirmation failed → created_unconfirmed.
  | { type: "createdUnconfirmed"; localId: string; momentId: string; experienceId: string; cardId: string }
  // D1-T01 retry: same Moment becomes confirmed (validateCard only, never create).
  | { type: "confirmSucceeded"; localId: string }
  // D1-T02: confirmed Moment but episode→Moment provenance write-back failed.
  | { type: "provenanceFailed"; localId: string; error: string }
  | { type: "provenanceSaved"; localId: string }
  | { type: "defer"; localId: string }
  | { type: "reactivate"; localId: string }
  | { type: "startLink"; localId: string }
  | { type: "linked"; localId: string; relation: "support" | "counter" }
  | { type: "declineRelation"; localId: string }
  | { type: "linkFailed"; localId: string; error: string };

/** Per-episode review state machine. Pure, unit-tested, idempotent by guard. */
export function episodeReducer(drafts: EpisodeDraft[], action: EpisodeAction): EpisodeDraft[] {
  switch (action.type) {
    case "startEdit":
      return drafts.map((d) =>
        d.local_id === action.localId && d.status === "pending"
          ? { ...d, status: "editing", error: null }
          : d,
      );
    case "cancelEdit":
      return drafts.map((d) =>
        d.local_id === action.localId && d.status === "editing" ? { ...d, status: "pending" } : d,
      );
    case "applyEdit":
      return drafts.map((d) =>
        d.local_id === action.localId && d.status === "editing"
          ? {
              ...d,
              title: action.title.trim(),
              summary: action.summary.trim(),
              occurred_at: action.occurredAt,
              status: "pending",
            }
          : d,
      );
    case "startSave":
      // Duplicate-submit guard: only pending/editing can enter saving.
      return drafts.map((d) =>
        d.local_id === action.localId && (d.status === "pending" || d.status === "editing")
          ? { ...d, status: "saving", error: null }
          : d,
      );
    case "saveFailed":
      return drafts.map((d) =>
        d.local_id === action.localId && d.status === "saving"
          ? { ...d, status: "pending", error: action.error }
          : d,
      );
    case "structureReady":
      return drafts.map((d) =>
        d.local_id === action.localId && d.status === "saving"
          ? { ...d, status: "pending", error: null }
          : d,
      );
    case "saved":
      return drafts.map((d) =>
        d.local_id === action.localId
          ? { ...d, status: "saved", momentId: action.momentId, error: null }
          : d,
      );
    case "createdUnconfirmed":
      // D1-T01: create succeeded, confirmation did not. Keep the created Moment
      // identifiers so 完成确认 retries ONLY validateCard on the same Moment.
      return drafts.map((d) =>
        d.local_id === action.localId
          ? {
              ...d,
              status: "created_unconfirmed",
              momentId: action.momentId,
              createdMomentExperienceId: action.experienceId,
              createdCardId: action.cardId,
              error: null,
            }
          : d,
      );
    case "confirmSucceeded":
      // D1-T01 retry: the SAME created Moment becomes confirmed. momentId is
      // intentionally left unchanged — never a second Moment.
      return drafts.map((d) =>
        d.local_id === action.localId && d.status === "created_unconfirmed"
          ? { ...d, status: "saved", error: null }
          : d,
      );
    case "provenanceFailed":
      // D1-T02: Moment is confirmed; only the episode→Moment provenance record
      // failed. The warning must stay visible while the Moment remains valid.
      return drafts.map((d) =>
        d.local_id === action.localId && isSavedStatus(d.status)
          ? { ...d, provenanceFailed: true, error: action.error }
          : d,
      );
    case "provenanceSaved":
      return drafts.map((d) =>
        d.local_id === action.localId ? { ...d, provenanceFailed: false, error: null } : d,
      );
    case "defer":
      return drafts.map((d) =>
        d.local_id === action.localId && (d.status === "pending" || d.status === "editing")
          ? { ...d, status: "deferred", error: null }
          : d,
      );
    case "reactivate":
      return drafts.map((d) =>
        d.local_id === action.localId && d.status === "deferred"
          ? { ...d, status: "pending" }
          : d,
      );
    case "startLink":
      return drafts.map((d) =>
        d.local_id === action.localId && isSavedStatus(d.status)
          ? { ...d, status: "linking", error: null }
          : d,
      );
    case "linked":
      return drafts.map((d) =>
        d.local_id === action.localId
          ? {
              ...d,
              status: action.relation === "support" ? "linked_support" : "linked_counter",
              relation: action.relation,
              error: null,
            }
          : d,
      );
    case "declineRelation":
      return drafts.map((d) =>
        d.local_id === action.localId && isSavedStatus(d.status)
          ? { ...d, status: "saved", relation: "none", error: null }
          : d,
      );
    case "linkFailed":
      return drafts.map((d) =>
        d.local_id === action.localId && d.status === "linking"
          ? { ...d, status: "link_failed", error: action.error }
          : d,
      );
    default:
      return drafts;
  }
}

/**
 * Cross-refresh recovery: merge fresh base drafts (from the current Pattern,
 * which may now carry persisted provenance) with local session state, and
 * reconcile evidence relationships.
 *
 * Priority:
 *   1. Authoritative Evidence match (support / counter) wins.
 *   2. In-flight operations (saving / linking / link_failed) are preserved.
 *   3. Persisted provenance (base momentId) confirms a saved state.
 *   4. Local knowledge of a saved moment outlives a stale base (provenance
 *      write may still be in flight) — never silently resets to pending.
 */
export function reconcileEpisodeDrafts(
  base: EpisodeDraft[],
  local: EpisodeDraft[],
  supportMomentIds: ReadonlySet<string>,
  counterMomentIds: ReadonlySet<string>,
): EpisodeDraft[] {
  const localById = new Map(local.map((draft) => [draft.local_id, draft]));
  return base.map((draft) => {
    const prev = localById.get(draft.local_id);
    const momentId = draft.momentId ?? prev?.momentId ?? null;
    // D1-T02: the provenance-failure warning survives Evidence linking — the
    // flag lives on the draft, not inside the base ai_draft re-derivation.
    const provenanceFailed = prev?.provenanceFailed ?? draft.provenanceFailed;
    if (momentId && supportMomentIds.has(momentId)) {
      return { ...draft, momentId, status: "linked_support", relation: "support", provenanceFailed };
    }
    if (momentId && counterMomentIds.has(momentId)) {
      return { ...draft, momentId, status: "linked_counter", relation: "counter", provenanceFailed };
    }
    if (!prev) return draft;
    if (prev.status === "saving" || prev.status === "linking" || prev.status === "link_failed") {
      return prev;
    }
    if (draft.momentId && !prev.momentId) {
      return { ...draft, status: "saved", momentId: draft.momentId };
    }
    return prev;
  });
}

export type EpisodeProgress = {
  reviewable: number;
  saved: number;
  deferred: number;
  pending: number;
  linked: number;
  createdUnconfirmed: number;
};

/** Narrative count ≠ Moment count ≠ Evidence count are never collapsed (§31/§44). */
export function episodeProgress(drafts: EpisodeDraft[]): EpisodeProgress {
  const saved = drafts.filter((d) => isSavedStatus(d.status)).length;
  const deferred = drafts.filter((d) => d.status === "deferred").length;
  const createdUnconfirmed = drafts.filter((d) => d.status === "created_unconfirmed").length;
  return {
    reviewable: drafts.length,
    saved,
    deferred,
    pending: drafts.length - saved - deferred - createdUnconfirmed,
    linked: drafts.filter((d) => isLinkedStatus(d.status)).length,
    createdUnconfirmed,
  };
}

/**
 * Build the ai_draft write-back that records episode → Moment provenance.
 * Returns null when the episode cannot be mapped (report honestly, do not
 * fabricate). Field additions only; all other ai_draft content is preserved.
 */
export function applyProvenanceToDraft(
  aiDraft: Record<string, unknown>,
  localId: string,
  momentId: string,
): Record<string, unknown> | null {
  const episodes = Array.isArray(aiDraft.source_episodes)
    ? (aiDraft.source_episodes as Array<Record<string, unknown>>)
    : [];
  const index = episodes.findIndex((episode, i) => {
    const episodeId =
      typeof episode?.id === "string" && episode.id ? episode.id : `episode-${i}`;
    return episodeId === localId;
  });
  if (index === -1) return null;
  const updated = episodes.map((episode, i) =>
    i === index ? { ...episode, created_moment_asset_id: momentId } : episode,
  );
  return { ...aiDraft, source_episodes: updated };
}
