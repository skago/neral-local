/** S4 §7.4 — client-side exact-endpoint guard for sensitive operations while
 *  Demo mode is enabled. Defense in depth only; it never replaces backend
 *  authorization and never runs when Demo mode is disabled. */

const BLOCKED_PATH_PATTERNS: readonly RegExp[] = [
  /\/api\/billing\/checkout/,
  /\/api\/billing\/portal/,
  /\/api\/v1\/data-control\/export/,
  /\/api\/v1\/data-control\/account/,
];

export function isSensitivePathBlocked(path: string, demoEnabled: boolean): boolean {
  if (!demoEnabled) return false;
  return BLOCKED_PATH_PATTERNS.some((pattern) => pattern.test(path));
}
