/**
 * AUTH-P0-3 — central auth error policy.

One small, dependency-free module classifying authentication failures so
the API client and UI agree on a single semantic:

 * - SESSION-INVALIDATING codes clear local authenticated state and return
 *   the shell to LoginGate. This is an EXACT allowlist — never a bare
 *   `status === 401` heuristic, because an unknown 401 may be a scoped
 *   resource error and must not silently log the user out.
 * - `auth.reauthentication_required` is a scoped step-up signal: the
 *   session stays intact and the calling surface handles the flow.
 * - `auth.verification_unavailable` is a transient backend/verification
 *   outage: the session stays intact, the request is retryable.
 *
 * Predicates read the stable `code` carried by `PcosApiError` (plain
 * `{ code }` shapes are accepted for test ergonomics).
 */

export type SessionInvalidatingCode =
  | "auth.unauthenticated"
  | "auth.invalid_token"
  | "auth.account_deleted"
  | "auth.mock_disabled"
  | "auth.invalid_identity";

const SESSION_INVALIDATING_CODES: ReadonlySet<string> = new Set([
  "auth.unauthenticated",
  "auth.invalid_token",
  "auth.account_deleted",
  "auth.mock_disabled",
  "auth.invalid_identity",
] satisfies SessionInvalidatingCode[]);

function errorCodeOf(error: unknown): string | null {
  if (error instanceof Error) {
    const code = (error as { code?: unknown }).code;
    return typeof code === "string" ? code : null;
  }
  if (error && typeof error === "object" && "code" in error) {
    const code = (error as { code?: unknown }).code;
    return typeof code === "string" ? code : null;
  }
  return null;
}

/** True only for the exact allowlisted session-invalidating codes. */
export function isSessionInvalidatingAuthError(error: unknown): boolean {
  const code = errorCodeOf(error);
  return code !== null && SESSION_INVALIDATING_CODES.has(code);
}

/** Scoped step-up signal — the session is preserved. */
export function isReauthenticationRequired(error: unknown): boolean {
  return errorCodeOf(error) === "auth.reauthentication_required";
}

/** Transient verification outage — the session is preserved. */
export function isVerificationUnavailable(error: unknown): boolean {
  return errorCodeOf(error) === "auth.verification_unavailable";
}
