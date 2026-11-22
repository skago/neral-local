/**
 * PUBLIC-SURFACE-01 Phase B — theme preference for the product surfaces.
 *
 * Same contract as the marketing composable
 * (apps/neral-marketing/composables/useTheme.ts):
 * - storage key `neral.theme`, values light | dark | system
 * - light/dark set `data-theme` on <html>; system REMOVES the attribute so
 *   the `prefers-color-scheme` block in @web-ui/core/theme.css decides
 * - any read/parse/persist failure falls back to system
 * - THEME_BOOTSTRAP_SCRIPT is the single source injected by the root layout
 *   before first paint (no flash, no hydration involvement).
 */

export const THEME_STORAGE_KEY = "neral.theme";

export type ThemePreference = "light" | "dark" | "system";

export const THEME_PREFERENCES: readonly ThemePreference[] = [
  "light",
  "dark",
  "system",
];

export function isThemePreference(value: unknown): value is ThemePreference {
  return value === "light" || value === "dark" || value === "system";
}

export function normalizeStoredTheme(
  value: string | null | undefined,
): ThemePreference {
  return isThemePreference(value) ? value : "system";
}

export function readStoredTheme(): ThemePreference {
  if (typeof window === "undefined") return "system";
  try {
    return normalizeStoredTheme(
      window.localStorage.getItem(THEME_STORAGE_KEY),
    );
  } catch {
    return "system";
  }
}

export function systemPrefersDark(): boolean {
  if (typeof window === "undefined" || !window.matchMedia) return false;
  return window.matchMedia("(prefers-color-scheme: dark)").matches;
}

/** Resolved colors actually shown: system defers to the OS preference. */
export function resolveTheme(
  preference: ThemePreference,
): "light" | "dark" {
  if (preference === "system") return systemPrefersDark() ? "dark" : "light";
  return preference;
}

export function applyTheme(preference: ThemePreference): void {
  if (typeof document === "undefined") return;
  const root = document.documentElement;
  if (preference === "light" || preference === "dark") {
    root.dataset.theme = preference;
    root.style.colorScheme = preference;
  } else {
    // PUBLIC-SURFACE-01-R1: System must leave BOTH the attribute and any
    // inline color-scheme empty so the `prefers-color-scheme` blocks in
    // @web-ui/core/theme.css keep owning colors while the OS preference
    // changes at runtime (no JS involvement needed, no stale override).
    delete root.dataset.theme;
    root.style.removeProperty("color-scheme");
  }
}

export function persistTheme(preference: ThemePreference): void {
  if (typeof window === "undefined") return;
  try {
    window.localStorage.setItem(THEME_STORAGE_KEY, preference);
  } catch {
    // Private-mode/quota failures must not break switching; the in-memory
    // choice still applies for this visit.
  }
}

const THEME_CYCLE: Record<ThemePreference, ThemePreference> = {
  light: "dark",
  dark: "system",
  system: "light",
};

export function nextThemePreference(current: ThemePreference): ThemePreference {
  return THEME_CYCLE[current];
}

/**
 * Runs before first paint in the root layout. Persists nothing, reads only.
 * Explicit light/dark set `data-theme` + inline color-scheme; System sets
 * NEITHER, so the `prefers-color-scheme` blocks in theme.css own runtime OS
 * changes. Any throw (blocked storage etc.) leaves System in charge.
 */
export const THEME_BOOTSTRAP_SCRIPT =
  "(function(){try{var s=localStorage.getItem('neral.theme');" +
  "var d=document.documentElement;" +
  "if(s==='light'||s==='dark'){d.dataset.theme=s;d.style.colorScheme=s;}" +
  "}catch(e){}})();";
