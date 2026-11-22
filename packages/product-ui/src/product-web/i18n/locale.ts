/**
 * PX-4A — UI locale resolution for the PCOS product surface.
 *
 * UI locale ONLY: this module never feeds generated-content paths
 * (thread / Meaning / Decision / Review / Learning services). Resolution is
 * client-side and deliberately ignores URL locale, query params, cookies and
 * subdomains — the saved preference wins, then the browser languages, then
 * English as the default/fallback.
 */

export type UiLocale = "en" | "zh-CN" | "zh-TW";

/** Generated-content APIs currently persist one Chinese content locale. UI
 * script choice stays separate so adding Traditional Chinese never creates an
 * unsupported API value or rewrites existing user/AI content. */
export type ContentLocale = "en" | "zh-CN";

export const DEFAULT_UI_LOCALE: UiLocale = "en";

export const UI_LOCALE_STORAGE_KEY = "pcos.ui.locale";

export const UI_LOCALES: readonly UiLocale[] = ["en", "zh-CN", "zh-TW"];

export function isUiLocale(value: unknown): value is UiLocale {
  return value === "en" || value === "zh-CN" || value === "zh-TW";
}

/** Normalize browser/user locale tags to the three supported UI catalogs. */
export function normalizeUiLocale(value: string | null | undefined): UiLocale | null {
  if (!value) return null;
  const trimmed = value.trim();
  if (!trimmed) return null;
  const lower = trimmed.toLowerCase();
  if (lower === "en" || lower === "en-*" || lower.startsWith("en-")) return "en";
  if (
    lower === "zh-tw"
    || lower.startsWith("zh-tw-")
    || lower === "zh-hk"
    || lower.startsWith("zh-hk-")
    || lower === "zh-mo"
    || lower.startsWith("zh-mo-")
    || lower === "zh-hant"
    || lower.startsWith("zh-hant-")
  ) return "zh-TW";
  if (lower === "zh" || lower.startsWith("zh-")) return "zh-CN";
  return null;
}

/** First supported browser language wins; unsupported languages fall back to English. */
export function browserPreferredLocale(): UiLocale {
  if (typeof navigator === "undefined") return DEFAULT_UI_LOCALE;
  const candidates = [
    ...(navigator.languages ?? []),
    navigator.language,
  ].filter((value): value is string => Boolean(value));
  for (const candidate of candidates) {
    const normalized = normalizeUiLocale(candidate);
    if (normalized) return normalized;
  }
  return DEFAULT_UI_LOCALE;
}

/** localStorage preference → browser languages → English. */
export function resolveUiLocale(): UiLocale {
  if (typeof window === "undefined") return DEFAULT_UI_LOCALE;
  try {
    const saved = normalizeUiLocale(window.localStorage.getItem(UI_LOCALE_STORAGE_KEY));
    if (saved) return saved;
  } catch {
    // storage unavailable (privacy mode etc.) — fall through to the browser
  }
  return browserPreferredLocale();
}

export function persistUiLocale(locale: UiLocale): void {
  if (typeof window === "undefined") return;
  try {
    window.localStorage.setItem(UI_LOCALE_STORAGE_KEY, locale);
  } catch {
    // persistence is a convenience; the in-memory switch still applies
  }
}

/** Keep password-recovery email in the same language as the auth page the
 * user is currently reading. The active locale already resolves an explicit
 * saved preference first, then the browser language, with English as the safe
 * fallback. */
export function recoveryEmailLocale(): UiLocale {
  return getActiveLocale();
}

export function contentLocaleForUiLocale(locale: UiLocale): ContentLocale {
  return locale === "en" ? "en" : "zh-CN";
}

// The crash boundary renders outside the React tree after an error, so the
// provider also publishes the active locale through this module-level mirror.
let activeLocale: UiLocale = DEFAULT_UI_LOCALE;

export function setActiveLocale(locale: UiLocale): void {
  activeLocale = locale;
}

export function getActiveLocale(): UiLocale {
  return activeLocale;
}
