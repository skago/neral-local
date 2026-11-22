/**
 * Moment capture draft protection (O9).
 *
 * A raw Moment narrative is high-value source data. If the user navigates away
 * mid-capture, the draft must be recoverable. This is a frontend-only, account-
 * scoped localStorage draft — NOT a Confirmed Moment and NOT a server asset.
 *
 * Account isolation: the draft stores the identity that wrote it; a draft whose
 * identity differs from the current session is never restored.
 *
 * Priority of protected data: raw text > user edits > AI output.
 */
import { getSessionIdentity } from "./auth/session";

export type MomentCaptureDraft = {
  identity: string;
  rawText: string;
  title: string;
  description: string;
  updatedAt: string;
};

export const MOMENT_CAPTURE_DRAFT_KEY = "pcos:moment-capture:draft";

export function saveMomentCaptureDraft(payload: MomentCaptureDraft): boolean {
  try {
    if (typeof window === "undefined") return false;
    window.localStorage.setItem(MOMENT_CAPTURE_DRAFT_KEY, JSON.stringify(payload));
    return true;
  } catch {
    return false;
  }
}

/** Returns the draft only when it belongs to the given identity. */
export function loadMomentCaptureDraft(identity: string): MomentCaptureDraft | null {
  try {
    if (typeof window === "undefined") return null;
    const raw = window.localStorage.getItem(MOMENT_CAPTURE_DRAFT_KEY);
    if (!raw) return null;
    const parsed = JSON.parse(raw) as Partial<MomentCaptureDraft>;
    if (
      !parsed
      || typeof parsed.rawText !== "string"
      || parsed.identity !== identity
    ) {
      return null;
    }
    return {
      identity: parsed.identity,
      rawText: parsed.rawText,
      title: typeof parsed.title === "string" ? parsed.title : "",
      description: typeof parsed.description === "string" ? parsed.description : "",
      updatedAt: typeof parsed.updatedAt === "string" ? parsed.updatedAt : new Date().toISOString(),
    };
  } catch {
    return null;
  }
}

export function clearMomentCaptureDraft(): void {
  try {
    if (typeof window === "undefined") return;
    window.localStorage.removeItem(MOMENT_CAPTURE_DRAFT_KEY);
  } catch {
    // best-effort; an un-clearable draft must never block the flow
  }
}

/** Current account identity (async because Supabase/mock session resolution). */
export async function currentMomentDraftIdentity(): Promise<string> {
  const identity = await getSessionIdentity();
  return identity ?? "unknown";
}
