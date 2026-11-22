/**
 * PX-4A — frontend error localization.
 *
 * Maps stable error signals (PcosApiError codes and transport status) to
 * catalog keys with a localized generic fallback. Backend error contracts are
 * untouched; unknown/arbitrary backend text is NEVER rendered verbatim on
 * launch-critical surfaces — it falls back to the generic localized message.
 */
import { PcosApiError } from "../lib/api/client";

export type LocalizedErrorKey =
  | "errors.unauthenticated"
  | "errors.notFound"
  | "errors.conflict"
  | "errors.validation"
  | "errors.network"
  | "errors.server"
  | "errors.generic";

const CODE_KEYS: Record<string, LocalizedErrorKey> = {
  "auth.unauthenticated": "errors.unauthenticated",
  "workspace.not_found": "errors.notFound",
  request_failed: "errors.network",
};

export function localizedErrorKey(error: unknown): LocalizedErrorKey {
  if (error instanceof PcosApiError) {
    const byCode = CODE_KEYS[error.code];
    if (byCode) return byCode;
  }
  const status = (error as { status?: number }).status;
  if (status === 401) return "errors.unauthenticated";
  if (status === 404) return "errors.notFound";
  if (status === 409) return "errors.conflict";
  if (status === 422) return "errors.validation";
  if (typeof status === "number" && status >= 500) return "errors.server";
  return "errors.generic";
}
