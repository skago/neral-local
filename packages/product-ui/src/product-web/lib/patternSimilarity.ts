import type { Pattern, PatternCandidate } from "../types";

function tokens(value: string): Set<string> {
  const normalized = value.normalize("NFKC").toLocaleLowerCase();
  const result = new Set(
    normalized
      .split(/[\s，。；、,.!?！？:：/()[\]{}"'“”‘’\-]+/u)
      .map((token) => token.trim())
      .filter((token) => token.length > 1),
  );
  const cjkRuns = normalized.match(/[\p{Script=Han}]{2,}/gu) ?? [];
  for (const run of cjkRuns) {
    for (let index = 0; index < run.length - 1; index += 1) {
      result.add(run.slice(index, index + 2));
    }
  }
  return result;
}

function jaccard(left: Set<string>, right: Set<string>): number {
  if (!left.size || !right.size) return 0;
  let overlap = 0;
  for (const token of left) {
    if (right.has(token)) overlap += 1;
  }
  return overlap / (left.size + right.size - overlap);
}

export type PatternSimilarityMatch = {
  pattern: Pattern;
  score: number;
};

export function patternSimilarityScore(left: Pattern, right: Pattern): number {
  const exactName = left.name.normalize("NFKC").trim().toLocaleLowerCase() ===
    right.name.normalize("NFKC").trim().toLocaleLowerCase();
  if (exactName) return 1;
  return (
    jaccard(tokens(left.name), tokens(right.name)) * 0.35 +
    jaccard(tokens(left.behavior_description || ""), tokens(right.behavior_description || "")) * 0.35 +
    jaccard(tokens(left.decision_style || ""), tokens(right.decision_style || "")) * 0.15 +
    jaccard(tokens(left.cognitive_characteristics || ""), tokens(right.cognitive_characteristics || "")) * 0.15
  );
}

export function findSimilarPattern(
  candidate: PatternCandidate,
  existingPatterns: Pattern[],
  threshold = 0.42,
): PatternSimilarityMatch | null {
  const candidateName = tokens(candidate.name);
  const candidateBehavior = tokens(candidate.behavior_description);
  let best: PatternSimilarityMatch | null = null;

  for (const pattern of existingPatterns) {
    const exactName =
      pattern.name.normalize("NFKC").trim().toLocaleLowerCase() ===
      candidate.name.normalize("NFKC").trim().toLocaleLowerCase();
    const score = exactName
      ? 1
      : (
          jaccard(candidateName, tokens(pattern.name)) * 0.35 +
          jaccard(
            candidateBehavior,
            tokens(pattern.behavior_description || ""),
          ) * 0.35 +
          jaccard(
            tokens(candidate.decision_style),
            tokens(pattern.decision_style || ""),
          ) * 0.15 +
          jaccard(
            tokens(candidate.cognitive_characteristics),
            tokens(pattern.cognitive_characteristics || ""),
          ) * 0.15
        );
    if (!best || score > best.score) best = { pattern, score };
  }

  return best && best.score >= threshold ? best : null;
}
