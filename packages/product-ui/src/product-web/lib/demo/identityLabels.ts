/**
 * S6-R6 §六A — Demo identity DISPLAY labels.
 *
 * The four demo emails are IDENTITY TRUTH (auth + allowlist keep using
 * them) but must never be RENDERED in Demo mode artifacts: screenshots,
 * videos and traces would freeze them. Surfaces display the localized role
 * label instead. Non-allowlisted addresses have no demo label.
 */
export const DEMO_IDENTITY_LABEL_KEYS = {
  "demo-reviewer@neral.local": "identityReviewer",
  "demo-free@neral.local": "identityFree",
  "demo-pro@neral.local": "identityPro",
  "demo-empty@neral.local": "identityEmpty",
} as const;

export type DemoIdentityEmail = keyof typeof DEMO_IDENTITY_LABEL_KEYS;
export type DemoIdentityLabelKey = (typeof DEMO_IDENTITY_LABEL_KEYS)[DemoIdentityEmail];

export function demoIdentityLabelKey(email: string): DemoIdentityLabelKey | null {
  return (DEMO_IDENTITY_LABEL_KEYS as Record<string, DemoIdentityLabelKey>)[email] ?? null;
}

/** The display label for an identity email in Demo mode: the localized role
 *  label, or null when the address is unknown/absent (callers then render
 *  nothing — never the raw email). */
export function demoIdentityDisplayLabel(
  email: string | null | undefined,
  translate: (key: DemoIdentityLabelKey) => string,
): string | null {
  if (!email) return null;
  const key = demoIdentityLabelKey(email);
  return key ? translate(key) : null;
}
