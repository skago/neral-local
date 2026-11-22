/**
 * PUBLIC-SURFACE-P0 → PROD-P0-01/02 — public legal surface (privacy/terms)
 * and the one public support-contact contract.
 *
 * The monitored support address is public configuration
 * (NEXT_PUBLIC_SUPPORT_EMAIL); production build validation rejects a missing
 * or placeholder value, so a rendered mailto link is always a real,
 * operator-configured address. The final legally-approved Privacy/Terms
 * copy and effective dates remain a Production Bring-up dependency — the
 * copy below describes actual product behavior only.
 */

export function supportEmailAddress(): string | null {
  const raw = process.env.NEXT_PUBLIC_SUPPORT_EMAIL?.trim() ?? "";
  if (!raw || !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(raw)) return null;
  return raw;
}

export function supportMailto(): string | null {
  const email = supportEmailAddress();
  return email ? `mailto:${email}?subject=${encodeURIComponent("Neral Beta feedback")}` : null;
}
