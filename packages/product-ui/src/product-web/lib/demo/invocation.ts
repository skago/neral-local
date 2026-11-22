/** S4 §13.1 — Demo-side invocation resolver (presentation-layer helper).
 *  The AUTHORITATIVE emission path is lib/demo/emit.ts (used by the generic
 *  API client). This resolver exists for Demo UI components that need to
 *  preview the invocation for a declared action without going through the
 *  client (e.g. disabled-state checks). It reads the SAME compact allowlist. */

import {
  findCompactScenario,
  type DemoActionKind,
  DEMO_ACTION_KINDS,
  DEMO_IDENTITY_EMAILS,
} from "./allowlist";

export { DEMO_ACTION_KINDS, isDemoActionKind } from "./allowlist";
export type { DemoActionKind } from "./allowlist";
export { DEMO_IDENTITY_EMAILS } from "./allowlist";

export type DemoLocale = "en" | "zh-CN";

export interface DemoResolutionState {
  enabled: boolean;
  identityEmail: string | null;
  scenarioId: string | null;
}

function localeSuffix(locale: DemoLocale): "en" | "zh_cn" {
  return locale === "en" ? "en" : "zh_cn";
}

function baseOperationFor(action: DemoActionKind): string {
  switch (action) {
    case "INITIAL_ANALYSIS": return "initial_analysis";
    case "CLARIFIED_ANALYSIS": return "clarified_analysis";
    case "ANALYSIS_RETRY": return "analysis_retry";
    case "OUTCOME_REVIEW": return "outcome_review";
    case "MEANING_GENERATE": return "meaning_generate";
    case "PATTERN_DISCOVERY": return "pattern_discovery";
  }
}

/** Resolve the opaque invocation value for an explicitly declared action.
 *  Returns null (fail closed) on any gate miss — same semantics as the
 *  authoritative emission boundary. */
export function resolveSandboxInvocation(
  action: DemoActionKind,
  locale: DemoLocale,
  state: DemoResolutionState,
): string | null {
  if (!state.enabled || !state.scenarioId || !state.identityEmail) return null;
  const scenario = findCompactScenario(state.scenarioId);
  if (!scenario) return null;
  const base = baseOperationFor(action);
  const localeKey = `${base}_${localeSuffix(locale)}`;
  const operation = scenario.declaredOperations.includes(localeKey)
    ? localeKey
    : scenario.declaredOperations.includes(base)
      ? base
      : null;
  if (!operation) return null;
  return `${scenario.scenario_id}::${operation}`;
}
