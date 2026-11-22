/**
 * Deterministic presentation normalization for AI-generated consumer
 * analysis ONLY (P1-003). These helpers may normalize FORMAT but never
 * change MEANING: no invention, no rewriting, no truncation, no LLM.
 * They must never be applied to user-owned text.
 *
 * PX-4B: the generated content may now be English (thread content_locale),
 * so the presentation layer recognizes common ENGLISH judgment/reason
 * prefixes and English sentence boundaries alongside the frozen Chinese
 * rules. Chinese normalization logic is untouched, and none of this ever
 * normalizes user-authored text.
 */

// Leading list markers only: "1." "2、" "（1）" "(3)" "1)" "2）". A trailing
// digit guard keeps decimal content intact ("12.5 万元" survives). The bare
// "N)" form matters because providers emit it while the renderer supplies
// its own <ol> numbering (P1-005 "1. 1)" regression).
const LEADING_LIST_MARKER = /^\s*(?:[（(]\s*\d+\s*[）)]|\d+\s*[.、．]|\d+\s*[)）])\s*(?!\d)/;

// Bounded judgment prefixes, longest-first so alternation cannot half-match.
// PX-4B: common English judgment openers join the frozen Chinese set.
const JUDGMENT_PREFIX =
  /^\s*(?:我的判断是|倾向是|建议是|判断结果|判断是|倾向|建议|my (?:overall )?(?:judgment|take|read|recommendation) is|judgment|recommendation|my suggestion)\s*[:：]\s*/i;

const REASON_BOILERPLATE =
  /^\s*(?:主要的判断理由是|主要原因是|原因是|理由是|the main (?:reasons?|key reasons?)(?: for this)? (?:is|are)|the reason (?:is|being)|reasons?:)\s*[:：]\s*/i;

// English sentence end: a period that is NOT a decimal point (never between
// digits) — Chinese sentence-end classes are unchanged.
const _EN_SENTENCE_END = String.raw`(?<=[。！？!?]|(?<![0-9])\.(?![0-9]))`;

export function stripLeadingListMarker(text: string): string {
  // The trailing-digit guard can backtrack past the separator space when the
  // content itself starts with a digit ("1) 40 万" / "2. 5000 元"), so trim
  // the residue whitespace — format-only, meaning untouched.
  return text.replace(LEADING_LIST_MARKER, "").replace(/^[ \t\u3000]+/, "");
}

export function stripJudgmentPrefix(text: string): string {
  return text.replace(JUDGMENT_PREFIX, "");
}

export function stripReasonBoilerplate(text: string): string {
  return stripLeadingListMarker(text.replace(REASON_BOILERPLATE, ""));
}

/**
 * A provider sometimes packs several reasons into ONE list item as
 * "1）…；2）…" (P1-005 live fixture) or "1. …。2）…" (P1-007B Case 18).
 * Split ONLY on explicit numbered boundaries — after a semicolon, or after a
 * sentence end — never mid-sentence digits. Returns null when no safe split
 * exists; the caller renders the original.
 */
export function splitReasonItems(reason: string): string[] | null {
  const bySeparator = reason
    .split(/[；;]\s*(?=[（(]?\d+\s*[）)])/)
    .map((p) => stripLeadingListMarker(p.trim()))
    .filter(Boolean);
  if (bySeparator.length > 1) return bySeparator;

  // "…表态。2）写下…" — split before numbered clauses that directly follow a
  // sentence end. Trailing digit guard keeps "6 个月"/"1.5 小时" content
  // intact because they never sit at a sentence boundary here.
  // PX-4B: English sentence ends (non-decimal periods) count too.
  const bySentenceEnd = reason
    .split(new RegExp(`${_EN_SENTENCE_END}\\s*(?=[（(]?\\d+\\s*[）).、．](?!\\d))`))
    .map((p) => stripLeadingListMarker(p.trim()))
    .filter(Boolean);
  return bySentenceEnd.length > 1 ? bySentenceEnd : null;
}

/** Split into sentence-boundary paragraphs, preserving exact sentence text.
 *  PX-4B: English sentences (non-decimal period) split as well. */
export function formatJudgmentParagraphs(judgment: string): string[] {
  const parts = judgment
    .split(new RegExp(`${_EN_SENTENCE_END}\\s*`))
    .map((s) => s.trim())
    .filter(Boolean);
  return parts.length > 0 ? parts : [judgment];
}

/**
 * Split a next-action paragraph into visible action items ONLY when the
 * source text itself carries explicit clause separators (；/;/newline, or a
 * numbered clause that follows a sentence end). Returns null when a safe
 * split cannot be determined — the caller must then render the original
 * paragraph unchanged (semantic safety > prettier formatting).
 */
export function splitActionClauses(nextAction: string): string[] | null {
  const bySeparator = nextAction
    .split(/[；;\n]+/)
    .map((p) => stripLeadingListMarker(p.trim()))
    .filter(Boolean);
  if (bySeparator.length > 1) return bySeparator;

  // "…表态。1）写下…。2）约谈…" — split before numbered clauses that
  // directly follow a sentence end (never mid-sentence digits like "3 家").
  const byNumbered = nextAction
    .split(new RegExp(`${_EN_SENTENCE_END}\\s*[（(]?\\d+\\s*[）)]`))
    .map((p) => p.trim())
    .filter(Boolean);
  if (byNumbered.length > 1) return byNumbered;

  return null;
}
