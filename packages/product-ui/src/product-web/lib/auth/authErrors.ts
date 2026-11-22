/**
 * AUTH-P0-4 §13 — centralized provider-auth error normalization.
 *
 * UI components consume only the stable categories produced here. The
 * classification prefers structured provider fields (`code`, `status`) and
 * falls back to a small, centralized, tested message-recognition table —
 * so no component ever needs `error.message.includes(...)` branching, and
 * raw provider text never reaches the UI.
 */

export type AuthErrorCategory =
  | "invalid_credentials"
  | "verification_required"
  | "link_expired"
  | "rate_limited"
  | "email_send_failed"
  | "password_too_weak"
  | "password_reused"
  | "network_unavailable"
  | "captcha_failed"
  | "generic_auth_error";

/** Supabase Auth structured error codes → categories. */
const CODE_CATEGORIES: Record<string, AuthErrorCategory> = {
  invalid_credentials: "invalid_credentials",
  user_not_found: "invalid_credentials",
  email_not_confirmed: "verification_required",
  signup_disabled: "generic_auth_error",
  user_banned: "generic_auth_error",
  email_exists: "verification_required", // enumeration-neutral pending path
  user_already_exists: "verification_required",
  provider_email_needs_verification: "verification_required",
  weak_password: "password_too_weak",
  same_password: "password_reused",
  email_send_failed: "email_send_failed",
  over_request_rate_limit: "rate_limited",
  over_email_send_rate_limit: "rate_limited",
  request_timeout: "network_unavailable",
  bad_jwt: "link_expired",
  expired_token: "link_expired",
  otp_expired: "link_expired",
  session_not_found: "link_expired",
  session_expired: "link_expired",
  refresh_token_not_found: "link_expired",
  refresh_token_already_used: "link_expired",
  flow_state_not_found: "link_expired",
  flow_state_expired: "link_expired",
  bad_code_verifier: "link_expired",
  captcha_failed: "captcha_failed",
  captcha_verification_failed: "captcha_failed",
};

/** Centralized (tested) message-recognition fallback for legacy/edge
 *  provider responses that carry no structured code. */
const MESSAGE_RULES: Array<[RegExp, AuthErrorCategory]> = [
  [/invalid login credentials/i, "invalid_credentials"],
  [/email not (?:confirmed|verified)/i, "verification_required"],
  [/confirm(?: your)? email/i, "verification_required"],
  [/(?:new password.*(?:different|same)|same password|different from (?:the )?(?:old|current) password)/i, "password_reused"],
  [/(?:weak password|password (?:is )?too (?:weak|short)|password should (?:be at least|contain)|password must (?:be|contain|include))/i, "password_too_weak"],
  [/rate limit|too many requests|every \d+ seconds|wait/i, "rate_limited"],
  [/failed to fetch|networkerror|network request failed|load failed/i, "network_unavailable"],
  [/expired|no longer valid|already (?:been )?used/i, "link_expired"],
  [/(?:session|flow state).*(?:not found|no longer exists)|refresh token.*(?:not found|already used|revoked)|code verifier/i, "link_expired"],
  [/failed to send|delivery|smtp/i, "email_send_failed"],
  [/captcha|turnstile|challenge/i, "captcha_failed"],
];

export function normalizeSupabaseAuthError(error: unknown): AuthErrorCategory {
  if (error === null || error === undefined) return "generic_auth_error";

  const source = error as {
    code?: unknown;
    status?: unknown;
    message?: unknown;
    name?: unknown;
  };

  // structured provider status
  const status = typeof source.status === "number" ? source.status : undefined;
  if (status === 429) return "rate_limited";
  if (status === 422) {
    const code = typeof source.code === "string" ? source.code : "";
    if (code === "weak_password" || code === "email_exists") {
      return CODE_CATEGORIES[code];
    }
  }

  // structured provider code
  const code = typeof source.code === "string" ? source.code : null;
  if (code !== null && code in CODE_CATEGORIES) {
    return CODE_CATEGORIES[code];
  }

  // transport-level failures (AuthRetryableFetchError / TypeError)
  const name = typeof source.name === "string" ? source.name : "";
  if (name.includes("Retryable") || name === "TypeError") {
    return "network_unavailable";
  }
  if (status !== undefined && status >= 500) return "network_unavailable";

  // small centralized recognition fallback (never scattered in components)
  const message = typeof source.message === "string" ? source.message : "";
  for (const [pattern, category] of MESSAGE_RULES) {
    if (pattern.test(message)) return category;
  }

  return "generic_auth_error";
}
