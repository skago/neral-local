import { safeAuthRedirect } from "./sharedRedirect";

export type AuthPageMode =
  | "signin"
  | "signup"
  | "forgot-password"
  | "verification-pending";

const MODES: readonly AuthPageMode[] = [
  "signin",
  "signup",
  "forgot-password",
  "verification-pending",
];

const FALLBACK_NEXT = "/pcos";

export function authModeFromParam(value: string | null | undefined): AuthPageMode {
  return (MODES as readonly string[]).includes(value ?? "")
    ? (value as AuthPageMode)
    : "signin";
}

export function authNextFromParam(requested: string | null | undefined): string {
  if (requested == null) return FALLBACK_NEXT;
  let decoded = requested;
  try {
    decoded = decodeURIComponent(requested);
  } catch {
    decoded = requested;
  }
  return safeAuthRedirect(decoded, FALLBACK_NEXT);
}

export const AUTH_FALLBACK_NEXT = FALLBACK_NEXT;
