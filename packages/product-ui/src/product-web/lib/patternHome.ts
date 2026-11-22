/**
 * Pattern V2.1-C — Sensemaking Home deterministic classification.
 *
 * Turns the Pattern list payload into a cognitive-change workspace: each
 * Pattern is classified into exactly one semantic section by a priority chain
 * (rethink > evolving > new_evidence > new_understanding > stable) so a Pattern
 * never appears twice. Classification is derived state — nothing is persisted.
 *
 * "Why now" reasons are only produced when grounded in actual state (evidence,
 * interpretation feedback, maturity, evolution signal). Legacy Patterns without
 * a V2.1 analysis are handled safely (compact card, honest reason).
 */
import type { Pattern, PatternV21Analysis, PatternInterpretation } from "../types";

export type PatternHomeSection =
  | "new_understanding"
  | "new_evidence"
  | "rethink"
  | "evolving"
  | "stable";

export type PatternHomeItem = {
  pattern_id: string;
  core_statement: string;
  section: PatternHomeSection;
  why_now: string;
  evidence_summary?: string;
  unresolved_question?: string;
  latest_change_at?: string;
};

export type PatternHomeSections = Record<PatternHomeSection, PatternHomeItem[]>;

export const SECTION_ORDER: PatternHomeSection[] = [
  "rethink",
  "evolving",
  "new_evidence",
  "new_understanding",
  "stable",
];

// Derivation windows (documented fallback — see V2.1-C report §5/§33; no
// precision is claimed beyond these conservative heuristics).
export const NEW_EVIDENCE_WINDOW_MS = 14 * 24 * 60 * 60 * 1000;
export const NEW_UNDERSTANDING_WINDOW_MS = 7 * 24 * 60 * 60 * 1000;

function v21From(pattern: Pattern): PatternV21Analysis | null {
  const draft = pattern.ai_draft;
  if (!draft || typeof draft !== "object") return null;
  if ((draft as { schema_version?: string }).schema_version !== "pattern-v2.1") return null;
  return draft as unknown as PatternV21Analysis;
}

function interpretationUnits(v21: PatternV21Analysis | null): PatternInterpretation[] {
  if (!v21) return [];
  const units: PatternInterpretation[] = [];
  const kinds = ["decision_logic", "value_tension", "possible_driver"] as const;
  const keys: Record<string, "decision_logic" | "value_tensions" | "possible_drivers"> = {
    decision_logic: "decision_logic",
    value_tension: "value_tensions",
    possible_driver: "possible_drivers",
  };
  for (const kind of kinds) {
    const items = v21.understanding?.[keys[kind]] ?? [];
    items.forEach((text, index) => {
      const id = `interp-${kind}-${index}`;
      const stored = v21.interpretations?.[id];
      units.push({
        id,
        kind,
        text,
        state: stored?.state ?? "proposed",
        user_clarification: stored?.user_clarification ?? null,
        user_text: stored?.user_text ?? null,
        updated_at: stored?.updated_at ?? null,
      });
    });
  }
  return units;
}

function parseDate(value: string | null | undefined): number | null {
  if (!value) return null;
  const time = Date.parse(value);
  return Number.isFinite(time) ? time : null;
}

function coreStatement(pattern: Pattern): string {
  return (
    (pattern.user_statement || "").trim()
    || (pattern.behavior_description || "").trim()
    || pattern.name.trim()
  );
}

type InterpretationSummary = {
  rejectedCount: number;
  hasPartialUnresolved: boolean;
  correctedAt: number | null;
};

function interpretationSummary(v21: PatternV21Analysis | null): InterpretationSummary {
  let rejectedCount = 0;
  let hasPartialUnresolved = false;
  let correctedAt: number | null = null;
  for (const unit of interpretationUnits(v21)) {
    if (unit.state === "rejected") rejectedCount += 1;
    if (unit.state === "partial" && !unit.user_text) hasPartialUnresolved = true;
    // partial + user_text or edited = the user corrected/shaped this understanding.
    if ((unit.state === "partial" && unit.user_text) || unit.state === "edited") {
      const at = parseDate(unit.updated_at);
      if (at && (correctedAt === null || at > correctedAt)) correctedAt = at;
    }
  }
  return { rejectedCount, hasPartialUnresolved, correctedAt };
}

export function classifyPatternHome(
  patterns: Pattern[],
  now: Date = new Date(),
): PatternHomeSections {
  const sections: PatternHomeSections = {
    rethink: [],
    evolving: [],
    new_evidence: [],
    new_understanding: [],
    stable: [],
  };
  const nowMs = now.getTime();
  for (const pattern of patterns) {
    if (pattern.status === "deleted" || pattern.status === "archived") continue;
    const item = classifyOne(pattern, nowMs);
    if (item) sections[item.section].push(item);
  }
  for (const key of SECTION_ORDER) {
    sections[key].sort((a, b) => (b.latest_change_at ?? "").localeCompare(a.latest_change_at ?? ""));
  }
  return sections;
}

function classifyOne(pattern: Pattern, nowMs: number): PatternHomeItem | null {
  const v21 = v21From(pattern);
  const interp = interpretationSummary(v21);
  const counter = pattern.counter_evidence_count > 0;
  const evidenceCount = pattern.evidence_count;
  const maturity = pattern.maturity;
  const recentEvidenceAt = parseDate(pattern.latest_evidence_at);
  const createdAt = parseDate(pattern.created_at);
  // Recency presentation windows (documented product presentation, not
  // confidence scores). "最近有新证据" is claimed conservatively: only for a
  // Pattern that already existed (older than the new-understanding window) and
  // whose latest Evidence relationship is recent. A freshly created Pattern's
  // own Evidence is NOT claimed as "new after analysis" — no timing heuristic
  // (e.g. sub-minute thresholds) is used as a semantic rule; we simply do not
  // know when a relationship was added relative to analysis.
  const freshlyCreated = Boolean(
    createdAt && nowMs - createdAt < NEW_UNDERSTANDING_WINDOW_MS,
  );
  const recentEvidence = Boolean(
    recentEvidenceAt
    && createdAt
    && nowMs - recentEvidenceAt < NEW_EVIDENCE_WINDOW_MS
    && !freshlyCreated,
  );
  const recentCreated = freshlyCreated;
  const correctedRecent = Boolean(
    interp.correctedAt && nowMs - interp.correctedAt < NEW_UNDERSTANDING_WINDOW_MS,
  );
  const evolution = v21?.evolution;
  const evolvingSignal = Boolean(
    evolution && (evolution.observed_changes.length > 0 || evolution.possible_changes.length > 0),
  );
  const v21Present = v21 !== null;
  const unresolvedQuestion = v21?.future_questions?.[0] ?? (counter ? "这个理解在什么情况下不成立，还需要更多经历确认。" : "还需要更多经历来确认这个理解。");

  // Section priority chain — a Pattern appears in exactly one section.
  const conservativeStable =
    evidenceCount >= 2
    && !counter
    && maturity !== "hypothesis"
    && maturity !== "challenged"
    && maturity !== "legacy_unknown";
  let section: PatternHomeSection;
  if (counter || interp.rejectedCount > 0 || maturity === "challenged" || interp.hasPartialUnresolved) {
    section = "rethink";
  } else if (evolvingSignal) {
    section = "evolving";
  } else if (recentEvidence) {
    section = "new_evidence";
  } else if (freshlyCreated || correctedRecent || (v21Present && evidenceCount < 2) || evidenceCount === 0) {
    section = "new_understanding";
  } else if (conservativeStable) {
    section = "stable";
  } else if (evidenceCount >= 1 && !counter) {
    section = "stable";
  } else {
    section = "new_understanding";
  }

  // "Why now" — only a grounded reason is shown.
  let whyNow = "还需要验证";
  if (correctedRecent) whyNow = "你最近修正了一个理解";
  else if (counter) whyNow = "出现一个不符合这个 Pattern 的经历";
  else if (interp.rejectedCount > 0) whyNow = "你否定了一个原先的解释";
  else if (interp.hasPartialUnresolved) whyNow = "有一个理解还只是部分成立";
  else if (maturity === "challenged") whyNow = "这个理解正在受到挑战";
  else if (evolvingSignal) whyNow = "可能正在变化";
  else if (recentEvidence) whyNow = "最近有新证据";
  else if (section === "stable") whyNow = "目前比较稳定的认识";
  else if (recentCreated) whyNow = "最近形成的新认识";
  else if (v21Present) whyNow = "还需要验证";

  const latestChangeAt = [
    recentEvidenceAt,
    interp.correctedAt,
    parseDate(pattern.updated_at),
    createdAt,
  ].filter((value): value is number => value !== null).reduce((a, b) => Math.max(a, b), 0);

  return {
    pattern_id: pattern.asset_id,
    core_statement: coreStatement(pattern),
    section,
    why_now: whyNow,
    evidence_summary: `${evidenceCount} 段经历支持这个理解 · ${pattern.counter_evidence_count ? `${pattern.counter_evidence_count} 段情况不太一样` : "暂无不同情况"}`,
    unresolved_question: unresolvedQuestion,
    latest_change_at: latestChangeAt ? new Date(latestChangeAt).toISOString() : undefined,
  };
}
