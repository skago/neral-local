/** S4-R4B-R3 §二 — the ONE seam through which resident components load the
 *  build-gated preset module. Production wires it to the NEXT_PUBLIC_DEMO_MODE
 *  inline-guarded dynamic import; tests replace it with a promise they
 *  control, so "the loader has not resolved yet" is a real, held state.
 *  The default export preserves the production behavior byte-for-byte. */

import type { DemoWorkspacePreset } from "./scenarioPresets";

export type PresetModule = typeof import("./scenarioPresets");

export type PresetLoader = (
  scenarioId: string,
  locale: "en" | "zh-CN",
) => Promise<DemoWorkspacePreset | null>;

const productionLoader: PresetLoader = async (scenarioId, locale) => {
  const m = await import("./scenarioPresets");
  return m.workspacePresetFor(scenarioId, locale);
};

/** Mutable so a test can install a controlled loader; never exported as a
 *  React binding — read fresh at each load call. */
let currentLoader: PresetLoader = productionLoader;

export function presetLoader(): PresetLoader {
  return currentLoader;
}

export function installPresetLoaderForTests(loader: PresetLoader): void {
  currentLoader = loader;
}

export function resetPresetLoader(): void {
  currentLoader = productionLoader;
}
