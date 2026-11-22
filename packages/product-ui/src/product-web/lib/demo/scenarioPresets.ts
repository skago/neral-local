/** S4-R4B-R1 §一+§四 / S4-R4B-R2 §一 — build-gated workspace preset lookup.
 *
 *  This module imports the rich catalog (display copy + frozen S2 preset
 *  truth) and may ONLY be loaded through a NEXT_PUBLIC_DEMO_MODE-gated
 *  dynamic import from resident product modules. A Demo-disabled production
 *  build never creates this chunk, so no catalog content reaches the browser
 *  bundle. The S2 JSON itself never enters the client.
 *
 *  S4-R4B-R2 §一: every preset result carries its SOURCE IDENTITY
 *  (scenarioId + locale). Consumers derive an activePreset by comparing that
 *  identity against the CURRENT demo scenario/locale during render — a stale
 *  preset is invalid the moment either changes, with no passive-effect lag. */

import { findDemoScenario, type DemoLocale } from "./catalog";

export interface DemoWorkspacePreset {
  scenarioId: string;
  locale: DemoLocale;
  initial_situation: string;
  clarification_choice: string | null;
  user_decision: string | null;
  outcome: string | null;
  /** Demo-only frozen outcome action metadata (present iff outcome is) */
  outcome_action: {
    execution_status: "COMPLETED_AS_DECIDED";
    observation_stage: "FINAL";
  } | null;
}

function text(
  value: { en: string; "zh-CN": string } | undefined,
  locale: DemoLocale,
): string | null {
  if (!value) return null;
  return locale === "zh-CN" ? value["zh-CN"] : value.en;
}

/** Build the preset WITH its source identity. Returns null only for an
 *  unknown scenario id (an allowlisted id with no preset fields still
 *  returns a record with null fields). */
export function workspacePresetFor(
  scenarioId: string,
  locale: DemoLocale,
): DemoWorkspacePreset | null {
  const scenario = findDemoScenario(scenarioId);
  if (!scenario) return null;
  const outcome = text(scenario.preset.outcome, locale);
  return {
    scenarioId,
    locale,
    initial_situation: text(scenario.preset.initial_situation, locale) ?? "",
    clarification_choice: text(scenario.preset.clarification_choice, locale),
    user_decision: text(scenario.preset.user_decision, locale),
    outcome,
    outcome_action: outcome && scenario.preset.outcome_action
      ? {
          execution_status: scenario.preset.outcome_action.execution_status,
          observation_stage: scenario.preset.outcome_action.observation_stage,
        }
      : null,
  };
}

/** §一 rule: a loaded preset is ACTIVE only when its source identity matches
 *  the CURRENT scenario and canonical locale exactly. Anything else (stale
 *  scenario, stale locale, not yet loaded, load failure) is null. */
export function activePresetOf(
  loaded: DemoWorkspacePreset | null,
  currentScenarioId: string | null,
  currentLocale: DemoLocale,
): DemoWorkspacePreset | null {
  if (!loaded) return null;
  if (loaded.scenarioId !== currentScenarioId) return null;
  if (loaded.locale !== currentLocale) return null;
  return loaded;
}

export function initialSituationFor(scenarioId: string, locale: DemoLocale): string | null {
  return workspacePresetFor(scenarioId, locale)?.initial_situation ?? null;
}

export function scenarioTitleFor(scenarioId: string, locale: DemoLocale): string | null {
  const scenario = findDemoScenario(scenarioId);
  if (!scenario) return null;
  return locale === "zh-CN" ? scenario.title["zh-CN"] : scenario.title.en;
}
