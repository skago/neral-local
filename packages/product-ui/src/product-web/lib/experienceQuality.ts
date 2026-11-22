import type { ExperienceAnalyzeResponse } from "../types";

const CONTEXT_MARKERS = /今天|昨天|上周|最近|当时|在.+时|项目|工作|学习|会议|家里|学校|公司|\btoday\b|\byesterday\b|\bproject\b|\bmeeting\b|\bincident\b/iu;
const ACTION_MARKERS = /我|我们|决定|尝试|完成|处理|沟通|购买|买了|选择|开始|停止|调整|解决|\bresolved?\b|\bchecked?\b|\bcollected?\b|\baligned?\b|\bcompared?\b|\bran\b|\bdecided?\b|\bcreated?\b/iu;
const OUTCOME_MARKERS = /结果|最终|后来|因此|导致|完成|失败|成功|发现|学到|感到|收益|损失|\bresult\b|\boutcome\b|\bcompleted?\b|\bresolved?\b|\bfailed?\b|\bsucceeded?\b|\blearned?\b|\bimproved?\b/iu;
const FEELING_MARKERS = /开心|高兴|难受|失落|紧张|焦虑|轻松|放松|生气|害怕|担心|犹豫|感受|感觉|觉得|睡眠|精力|情绪|\bfelt\b|\bfeeling\b/iu;
const INTERACTION_MARKERS = /聊天|谈话|见面|一起|对方|朋友|同事|领导|家人|父亲|母亲|媳妇|儿子|女儿|\btalked?\b|\bmet\b|\btogether\b/iu;
const OBSERVATION_MARKERS = /我发现|我注意到|每次|最近几次|往往|通常|反而|变化|\bnoticed?\b|\bobserved?\b/iu;

export type ExperienceQuality = {
  ready: boolean;
  gaps: string[];
  detailCount: number;
};

export type FastInputRoute = {
  intent: "record_experience" | "discover_pattern" | "make_decision";
  confidence: number;
  clarification_needed: false;
  dispatch: { workflow: string; path: null };
};

const REPEATED_PATTERN_MARKERS = /总是|经常|反复|每次|多次|多段经历|一贯|习惯|规律|模式|共同点/iu;
const DECISION_MARKERS = /要不要|是否|该不该|值不值得|还是.{0,30}(?:选择|去|留|做|不做)|怎么选|如何选择|二选一/iu;

/**
 * Zero-network routing for only the unambiguous intake cases. Ambiguous text
 * deliberately returns null so the existing Input Understanding Agent remains
 * the authority instead of a brittle keyword classifier.
 */
export function fastRouteInput(input: string): FastInputRoute | null {
  const value = input.trim().replace(/\s+/g, " ");
  if (!value) return null;

  if (REPEATED_PATTERN_MARKERS.test(value) && value.length >= 18) {
    return {
      intent: "discover_pattern",
      confidence: 0.94,
      clarification_needed: false,
      dispatch: { workflow: "discover_pattern", path: null },
    };
  }
  if (DECISION_MARKERS.test(value)) {
    return {
      intent: "make_decision",
      confidence: 0.94,
      clarification_needed: false,
      dispatch: { workflow: "make_decision", path: null },
    };
  }

  const quality = assessExperienceQuality(value);
  if (value.length >= 24 && quality.ready) {
    return {
      intent: "record_experience",
      confidence: 0.92,
      clarification_needed: false,
      dispatch: { workflow: "record_experience", path: null },
    };
  }
  return null;
}

export function assessExperienceQuality(input: string): ExperienceQuality {
  const value = input.trim().replace(/\s+/g, " ");
  const detailCount = [
    CONTEXT_MARKERS.test(value),
    ACTION_MARKERS.test(value),
    OUTCOME_MARKERS.test(value),
    FEELING_MARKERS.test(value),
    INTERACTION_MARKERS.test(value),
    OBSERVATION_MARKERS.test(value),
  ].filter(Boolean).length;
  const gaps: string[] = [];

  const ready = value.length >= 12 && detailCount >= 1;
  if (!ready) gaps.push("可以再写一句：今天具体发生了什么，或这件事让你有什么感受？");

  return {
    ready,
    gaps,
    detailCount,
  };
}

export function looksLikeBriefExperience(input: string): boolean {
  const value = input.trim();
  return (
    value.length > 0 &&
    value.length < 24 &&
    !/[?？]/u.test(value) &&
    (CONTEXT_MARKERS.test(value) || ACTION_MARKERS.test(value))
  );
}

export function canonicalMomentText(input: string): string {
  return input
    .normalize("NFKC")
    .toLocaleLowerCase()
    .replace(/[\p{P}\p{S}\s_]+/gu, "");
}

function draftDescription(value: Record<string, unknown>) {
  const text = value.description;
  return typeof text === "string" ? text.trim() : "";
}

/** Canonical readable Moment body shared by every AI-assisted capture path.
 *
 * O8 adaptive labels: the same repository fields render differently per shape —
 * 情境/事件 → 背景, 感受/复盘 → 感受 / 复盘, 行动/选择 → 行动 / 选择, etc.
 * A Situation/Feeling Moment therefore reads as a real organized draft instead
 * of a single STAR-shaped 背景 block.
 */
export function structuredExperienceSummary(result: ExperienceAnalyzeResponse): string {
  const sections = [
    ["背景", draftDescription(result.draft.context)],
    ["身份 / 关系", draftDescription(result.draft.role)],
    ["挑战 / 为难", draftDescription(result.draft.challenge)],
    ["行动 / 选择", draftDescription(result.draft.action)],
    ["结果 / 变化", draftDescription(result.draft.outcome)],
    ["感受 / 复盘", draftDescription(result.draft.reflection)],
  ].filter((section) => section[1]);
  return sections.map(([label, value]) => `【${label}】\n${value}`).join("\n\n");
}

export type StructuredDraftAssessment = {
  meaningful: boolean;
  missingFields: string[];
};

const NARRATIVE_FIELD_LABELS: Record<string, string> = {
  context: "事情发生的具体背景",
  role: "你当时的身份或关系（如有）",
  challenge: "当时在意或为难的地方（如有）",
  action: "你做出的选择或行动（如有）",
  outcome: "后来发生的变化或你的感受（如有）",
  reflection: "事后的认识（可选）",
};

/** Prevent a degraded model response from relabelling the untouched source as a draft. */
export function assessStructuredDraft(
  result: ExperienceAnalyzeResponse,
  source: string,
): StructuredDraftAssessment {
  const fieldValues = [
    ["context", draftDescription(result.draft.context)],
    ["role", draftDescription(result.draft.role)],
    ["challenge", draftDescription(result.draft.challenge)],
    ["action", draftDescription(result.draft.action)],
    ["outcome", draftDescription(result.draft.outcome)],
    ["reflection", draftDescription(result.draft.reflection)],
  ] as const;
  const nonEmpty = fieldValues.filter(([, value]) => value);
  const sourceCanonical = canonicalMomentText(source);
  const onlyValueCanonical = nonEmpty.length === 1
    ? canonicalMomentText(nonEmpty[0][1])
    : "";
  const meaningful = Boolean(result.ai_available) && (
    nonEmpty.length >= 2 ||
    (nonEmpty.length === 1 && onlyValueCanonical !== sourceCanonical)
  );
  const reportedMissing = result.input_analysis?.missing_narrative_fields ?? [];
  // A Moment is a grounded experience, not a STAR form. Missing role, action,
  // challenge or outcome must never invalidate an ordinary-life observation.
  const missingFields = [...new Set(reportedMissing)]
    .map((key) => NARRATIVE_FIELD_LABELS[key] ?? key)
    .slice(0, 1);
  return { meaningful, missingFields };
}

export function fallbackMomentTitle(input: string): string {
  const normalized = input.trim().replace(/\s+/g, " ");
  const clauses = normalized
    .split(/[，,。；;：:！？!?\n]/u)
    .map((clause) => clause
      .trim()
      .replace(/^(?:我)?(?:最近|今天|昨天|前几天|这几天|上周|本周|当时)/u, "")
      .replace(/^我(?=[\p{Script=Han}])/u, "")
      .trim())
    .filter(Boolean);
  const selected: string[] = [];
  for (const originalClause of clauses) {
    let clause = originalClause;
    if (selected.some((value) => value.includes("项目"))) {
      clause = clause.replace(/^这个项目/u, "").trim();
    }
    if (!clause || (clause.length <= 2 && clauses.length > 1)) continue;
    const candidate = [...selected, clause].join("，");
    if (candidate.length > 24) break;
    selected.push(clause);
  }
  const title = selected.join("，") || clauses[0] || "一段生活记录";
  return title.slice(0, 24);
}

/** O8: a Moment Card title should be concise and source-grounded. When the AI
 * title is empty, an entire-paragraph echo of the raw input, or overlong, fall
 * back to short source-grounded clauses — never let a whole paragraph or an
 * unbounded first sentence become the title. */
export function compactMomentTitle(value: string, source: string): string {
  const trimmed = value.trim();
  if (!trimmed) return fallbackMomentTitle(source);
  if (
    trimmed.length > 32 ||
    canonicalMomentText(trimmed) === canonicalMomentText(source)
  ) {
    return fallbackMomentTitle(source);
  }
  return trimmed;
}

const RESUME_SECTION_HEADING = /^(工作经历|项目经历|实习经历|职业经历|主要项目|work experience|project experience|employment)$/iu;
const DATED_LINE = /(?:19|20)\d{2}(?:[./年-]\d{1,2})?.{0,18}(?:至今|现在|present|(?:19|20)\d{2})/iu;
const INLINE_DATE_RANGE = /(?:19|20)\d{2}(?:[./年-]\d{1,2})?\s*(?:[-–—~至到]\s*(?:(?:19|20)\d{2}(?:[./年-]\d{1,2})?|至今|现在|present))/giu;

export function splitResumeIntoMoments(input: string, limit = 8): string[] {
  const normalized = input.replace(/\r\n?/g, "\n").trim();
  if (normalized.length < 240) return [normalized];

  const lines = normalized
    .split("\n")
    .map((line) => line.trim())
    .filter(Boolean);
  const groups: string[] = [];
  let current: string[] = [];

  const flush = () => {
    const value = current.join("\n").trim();
    if (value.length >= 40) groups.push(value);
    current = [];
  };

  for (const line of lines) {
    if (RESUME_SECTION_HEADING.test(line)) {
      flush();
      continue;
    }
    if (DATED_LINE.test(line) && current.length) flush();
    current.push(line);
  }
  flush();

  if (groups.length < 2) {
    const dateOffsets = [...normalized.matchAll(INLINE_DATE_RANGE)].map((match) => match.index);
    if (dateOffsets.length >= 2) {
      const inlineGroups = dateOffsets.map((offset, index) => {
        const start = index === 0 ? 0 : offset;
        const end = dateOffsets[index + 1] ?? normalized.length;
        return normalized.slice(start, end).trim();
      }).filter((value) => value.length >= 80);
      if (inlineGroups.length >= 2) return inlineGroups.slice(0, limit);
    }
    // Paragraphs are often different facets of the same event (background,
    // constraint, action, outcome). Blank lines alone are not evidence of
    // independent Moments, so only explicit dated sections split a narrative.
    return [normalized];
  }
  return groups.slice(0, limit);
}
