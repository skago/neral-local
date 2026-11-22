/**
 * PB-01E-2B — commercial funnel helpers (product-layer, privacy-safe).
 *
 * Owns exactly two things for the product surfaces:
 *   1. the same-tab pending-return marker (sessionStorage, 24h TTL,
 *      four fixed fields, consume-then-validate);
 *   2. normalization of checkout provider / error codes into the frozen
 *      PB-01D enums (raw provider/error text never passes through).
 *
 * Every storage access is guarded: a failing/cleared/blocked storage must
 * never affect checkout or the page. See the PB-01D contract §7.2.
 */

const MARKER_KEY = "pcos.checkout-return.v1";
const MARKER_TTL_MS = 24 * 60 * 60 * 1000;

export const MARKER_FIELDS = ["version", "created_at_ms", "offered_plan", "provider"] as const;

export interface CheckoutReturnMarker {
  version: 1;
  created_at_ms: number;
  offered_plan: "pro";
  provider: "creem" | "mock";
}

export type BetaProvider = "creem" | "mock";

/** Only creem/mock enter the beta funnel; stripe and unknown values do not. */
export function normalizeProvider(rawProvider: string | null | undefined): BetaProvider | null {
  return rawProvider === "creem" || rawProvider === "mock" ? rawProvider : null;
}

const ALLOWED_ERROR_CODES: readonly string[] = [
  "billing.already_subscribed",
  "billing.plan_invalid",
  "billing.period_invalid",
  "configuration_error",
  "provider_unavailable",
  "provider_timeout",
  "provider_rate_limit",
  "provider_authentication",
  "provider_response_error",
  "request_failed",
  "unknown",
];

/**
 * Frozen error-code normalization: a stable PcosApiError code passes through
 * only when it is on the frozen enum; a network TypeError maps to
 * request_failed; anything else maps to `unknown` (explicitly normalized by
 * the caller — raw messages/provider bodies/URLs never travel).
 */
export function normalizeCheckoutErrorCode(error: unknown): string {
  const code = (error as { code?: unknown } | null)?.code;
  if (typeof code === "string" && ALLOWED_ERROR_CODES.includes(code)) {
    return code;
  }
  if (error instanceof TypeError) {
    return "request_failed";
  }
  return "unknown";
}

function isBetaProvider(value: unknown): value is BetaProvider {
  return value === "creem" || value === "mock";
}

function validMarker(value: unknown): CheckoutReturnMarker | null {
  if (typeof value !== "object" || value === null) return null;
  const marker = value as Record<string, unknown>;
  const keys = Object.keys(marker).sort();
  if (
    keys.length !== MARKER_FIELDS.length ||
    !MARKER_FIELDS.every((field) => keys.includes(field))
  ) {
    return null; // missing or extra fields → corrupt
  }
  const { version, created_at_ms, offered_plan, provider } = marker;
  if (
    version !== 1
    || typeof created_at_ms !== "number"
    || !Number.isSafeInteger(created_at_ms)
    || created_at_ms < 0
  ) {
    return null;
  }
  if (offered_plan !== "pro" || !isBetaProvider(provider)) {
    return null;
  }
  return { version: 1, created_at_ms, offered_plan: "pro", provider };
}

/**
 * Write the pending-return marker (sessionStorage, same-tab only).
 * Best-effort: storage failures are swallowed — checkout must proceed.
 */
export function storePendingReturnMarker(provider: BetaProvider): void {
  try {
    const marker: CheckoutReturnMarker = {
      version: 1,
      created_at_ms: Date.now(),
      offered_plan: "pro",
      provider,
    };
    window.sessionStorage.setItem(MARKER_KEY, JSON.stringify(marker));
  } catch {
    /* storage unavailable/blocked — analytics loss, never a checkout error */
  }
}

/** Remove a pending handoff without reading or emitting it. Used when local
 * navigation fails and whenever authenticated identity state is cleared. */
export function clearPendingReturnMarker(): void {
  try {
    window.sessionStorage.removeItem(MARKER_KEY);
  } catch {
    /* storage unavailable/blocked — product and auth flows continue */
  }
}

/**
 * Consume the marker: delete FIRST, then validate. An expired, corrupted,
 * field-mismatched, or enum-illegal marker is cleared and returns null, so a
 * marker can never be consumed twice — including across React Strict Mode
 * double-mounts (the first mount deletes it).
 */
export function consumePendingReturnMarker(): CheckoutReturnMarker | null {
  try {
    const raw = window.sessionStorage.getItem(MARKER_KEY);
    window.sessionStorage.removeItem(MARKER_KEY);
    if (!raw) return null;
    const marker = validMarker(JSON.parse(raw) as unknown);
    if (!marker) return null;
    const ageMs = Date.now() - marker.created_at_ms;
    if (ageMs < 0 || ageMs > MARKER_TTL_MS) return null; // future-dated or expired
    return marker;
  } catch {
    return null;
  }
}
