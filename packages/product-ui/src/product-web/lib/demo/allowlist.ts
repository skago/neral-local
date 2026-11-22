/** S4-R2 §10 — compact operation/identity authority (NOT display copy).
 *
 * Owns: DemoActionKind closed union, identity allowlist, scenario ids,
 * per-scenario declared operation sets. The emission boundary (emit.ts) and
 * the generic API client import ONLY from this module; the rich bilingual
 * display catalog (catalog.ts) is imported exclusively by Demo presentation
 * components. The S2 fixture JSON never enters the browser bundle. */

export const DEMO_ACTION_KINDS = [
  "INITIAL_ANALYSIS",
  "CLARIFIED_ANALYSIS",
  "ANALYSIS_RETRY",
  "OUTCOME_REVIEW",
  "MEANING_GENERATE",
  "PATTERN_DISCOVERY",
] as const;

export type DemoActionKind = (typeof DEMO_ACTION_KINDS)[number];

export function isDemoActionKind(value: unknown): value is DemoActionKind {
  return (
    typeof value === "string"
    && (DEMO_ACTION_KINDS as readonly string[]).includes(value)
  );
}

export const DEMO_IDENTITY_EMAILS = [
  "demo-reviewer@neral.local",
  "demo-free@neral.local",
  "demo-pro@neral.local",
  "demo-empty@neral.local",
] as const;

export type DemoIdentityEmail = (typeof DEMO_IDENTITY_EMAILS)[number];

export interface CompactScenario {
  scenario_id: string;
  /** exact locale-suffixed operation keys declared by the S2 contract */
  declaredOperations: readonly string[];
  recommendedIdentity: DemoIdentityEmail;
}

const CORE_TEN_OPS = [
  "initial_analysis_en", "initial_analysis_zh_cn",
  "analysis_retry_en", "analysis_retry_zh_cn",
  "outcome_review_en", "outcome_review_zh_cn",
  "meaning_generate_en", "meaning_generate_zh_cn",
  "pattern_discovery_en", "pattern_discovery_zh_cn",
] as const;

const REVIEWER: DemoIdentityEmail = "demo-reviewer@neral.local";
const FREE: DemoIdentityEmail = "demo-free@neral.local";

export const DEMO_SCENARIO_ALLOWLIST: readonly CompactScenario[] = [
  { scenario_id: "internal-transfer", recommendedIdentity: REVIEWER, declaredOperations: CORE_TEN_OPS },
  { scenario_id: "upward-feedback", recommendedIdentity: REVIEWER, declaredOperations: CORE_TEN_OPS },
  { scenario_id: "career-transition", recommendedIdentity: REVIEWER, declaredOperations: CORE_TEN_OPS },
  { scenario_id: "two-vendors", recommendedIdentity: REVIEWER, declaredOperations: CORE_TEN_OPS },
  { scenario_id: "cofounder-commitment", recommendedIdentity: REVIEWER, declaredOperations: CORE_TEN_OPS },
  { scenario_id: "scope-creep-priorities", recommendedIdentity: REVIEWER,
    declaredOperations: ["initial_analysis_en", "initial_analysis_zh_cn", "clarified_analysis_en", "clarified_analysis_zh_cn"] },
  { scenario_id: "ai-unavailable", recommendedIdentity: REVIEWER,
    declaredOperations: ["initial_analysis"] },
  { scenario_id: "quota-exhausted-free", recommendedIdentity: FREE,
    declaredOperations: ["quota_exhausted"] },
];

export function findCompactScenario(scenarioId: string): CompactScenario | null {
  return DEMO_SCENARIO_ALLOWLIST.find((s) => s.scenario_id === scenarioId) ?? null;
}
