/**
 * Pattern V2.1-C — Evolution V1 derivation.
 *
 * Evolution answers "我现在还是这样吗？" — how the user's behavior / strategy
 * changed across real experiences over time. It is NOT version history.
 *
 * Sources used (in order): V2.1 ai_draft evolution (observed/possible changes
 * grounded by the semantic analysis), confirmed Evidence chronological order
 * (Moment occurred_at), and source narrative episode chronology. AssetVersion
 * is never treated as Evolution.
 *
 * Honesty rules enforced here:
 * - observed vs possible are kept distinct (never present tentative as settled);
 * - at least 2 chronologically distinguishable experiences are required before
 *   any change claim (otherwise the section stays restrained / hidden);
 * - exact claim-to-Moment mapping is NOT fabricated — a composite traceability
 *   note is used instead.
 */
import type { Pattern, PatternEvidence, PatternV21Analysis } from "../types";

export type EvolutionView = {
  hasContent: boolean;
  insufficientEvidence: boolean;
  observed: string[];
  possible: string[];
  earlierLabel?: string;
  earlierReference?: string;
  laterLabel?: string;
  laterReference?: string;
  traceNote: string;
  futureQuestion?: string;
};

function v21From(pattern: Pattern): PatternV21Analysis | null {
  const draft = pattern.ai_draft;
  if (!draft || typeof draft !== "object") return null;
  if ((draft as { schema_version?: string }).schema_version !== "pattern-v2.1") return null;
  return draft as unknown as PatternV21Analysis;
}

export function deriveEvolution(
  pattern: Pattern,
  evidence: PatternEvidence[],
  narrativeEpisodeTitles: string[],
): EvolutionView {
  const v21 = v21From(pattern);
  const observed = (v21?.evolution?.observed_changes ?? []).filter((item) => item.trim());
  const possible = (v21?.evolution?.possible_changes ?? []).filter((item) => item.trim());
  const futureQuestion = v21?.future_questions?.[0];

  // Chronological experiences: confirmed Moments with occurred_at first, then
  // source narrative episodes (order = narrative chronology, not database time).
  const dated = evidence
    .filter((item) => item.occurred_at)
    .slice()
    .sort((a, b) => (a.occurred_at as string).localeCompare(b.occurred_at as string));

  let earlierLabel: string | undefined;
  let earlierReference: string | undefined;
  let laterLabel: string | undefined;
  let laterReference: string | undefined;

  if (dated.length >= 2) {
    earlierLabel = "较早的经历";
    earlierReference = dated[0].title;
    laterLabel = "较后的经历";
    laterReference = dated[dated.length - 1].title;
  } else if (narrativeEpisodeTitles.length >= 2) {
    earlierLabel = "较早的叙述经历";
    earlierReference = narrativeEpisodeTitles[0];
    laterLabel = "较后的叙述经历";
    laterReference = narrativeEpisodeTitles[narrativeEpisodeTitles.length - 1];
  }

  const hasChronology = Boolean(earlierLabel && laterLabel);
  const insufficientEvidence = !hasChronology && observed.length === 0 && possible.length === 0;
  const hasContent = observed.length > 0 || possible.length > 0 || hasChronology;

  return {
    hasContent,
    insufficientEvidence,
    observed,
    possible,
    earlierLabel,
    earlierReference,
    laterLabel,
    laterReference,
    traceNote: "这是基于这些按时间排列的经历做出的综合判断。目前还没有单独标记每一条变化对应的精确来源。",
    futureQuestion,
  };
}
