import { createSupabaseBrowserClient } from "../../../../../platform/runtime/web/lib/supabase";
import {
  clearLocalMockSession,
  createLocalMockSession,
  getLocalMockToken,
  localMockAuthEnabled,
} from "../../../../../platform/runtime/web/lib/auth";
import { clearPendingReturnMarker } from "../analytics/commercialFunnel";

export const pcosMockTokenKey = "pcos-local-mock-token";
export const platformWorkspaceIdKey = "platform.workspace_id";

function browserStorage() {
  return typeof window === "undefined" ? null : window.sessionStorage;
}

// ---------------------------------------------------------------------------
// AUTH-P0-3 §4: the Supabase Session is the source of truth. The provider's
// subscription mirrors the latest known session here so TOKEN_REFRESHED is
// visible to the very next API request without an async getSession round
// trip; getSession() remains the safe fallback during initialization.
// This is a mirror, never an independent token cache.
// ---------------------------------------------------------------------------
let currentSessionMirror: { access_token: string } | null = null;

export function setCurrentSupabaseSession(session: { access_token: string } | null): void {
  currentSessionMirror = session;
}

function currentMirrorToken(): string | null {
  const token = currentSessionMirror?.access_token;
  return typeof token === "string" && token ? token : null;
}

function mockSessionActive(): boolean {
  return Boolean(getLocalMockToken() ?? browserStorage()?.getItem(pcosMockTokenKey))
    && localMockAuthEnabled();
}

export async function getAccessToken(): Promise<string | null> {
  if (mockSessionActive()) {
    return (
      getLocalMockToken()
      ?? browserStorage()?.getItem(pcosMockTokenKey)
      ?? null
    );
  }
  const mirrorToken = currentMirrorToken();
  if (mirrorToken) return mirrorToken;
  const supabase = createSupabaseBrowserClient();
  if (!supabase) return null;
  const { data } = await supabase.auth.getSession();
  return data.session?.access_token ?? null;
}

export async function getSessionIdentity(): Promise<string | null> {
  if (mockSessionActive()) {
    const token =
      getLocalMockToken() ?? browserStorage()?.getItem(pcosMockTokenKey) ?? null;
    return token?.startsWith("mock-token:") ? token.slice("mock-token:".length) : null;
  }
  const mirrorToken = currentMirrorToken();
  if (mirrorToken) return null; // identity resolution goes through /api/me, not the mirror
  const supabase = createSupabaseBrowserClient();
  if (!supabase) return null;
  const { data } = await supabase.auth.getSession();
  return data.session?.user.email ?? data.session?.user.id ?? null;
}

export function createLocalSession(email: string): string {
  const identity = createLocalMockSession(email);
  browserStorage()?.setItem(pcosMockTokenKey, `mock-token:${identity}`);
  return identity;
}

/** True when a local mock identity/session is active on this device. */
export function isMockSessionActive(): boolean {
  return mockSessionActive();
}

// ---------------------------------------------------------------------------
// AUTH-P0-3 §12/§13: clear separation between LOCAL clearing and provider
// signOut.
// ---------------------------------------------------------------------------

/** Local-only authenticated-state clearing (AUTH-P0-3 §12):
 *  - mock token keys + legacy mock key
 *  - platform.workspace_id (device-scoped workspace selection)
 *  Supabase signOut is deliberately NOT called here. Storage-scoped
 *  clearing only — never localStorage.clear()/sessionStorage.clear();
 *  device preferences such as pcos.ui.locale are preserved. */
export function clearLocalAuthenticatedState(): void {
  clearLocalMockSession();
  clearPendingReturnMarker();
  browserStorage()?.removeItem(pcosMockTokenKey);
  if (typeof window !== "undefined") {
    window.localStorage.removeItem(platformWorkspaceIdKey);
  }
}

/** Explicit product logout (§13): clear local state FIRST, then
 *  best-effort Supabase signOut with LOCAL scope (no unrelated-device
 *  revocation). Remains logged out even if signOut fails. */
export async function logoutLocal(): Promise<void> {
  clearLocalAuthenticatedState();
  setCurrentSupabaseSession(null);
  const supabase = createSupabaseBrowserClient();
  if (supabase) {
    try {
      await supabase.auth.signOut({ scope: "local" });
    } catch {
      // best-effort only — local state is already cleared
    }
  }
}

/** AUTH-P0-2 durable-deletion cleanup: retains its global/best-effort
 *  signOut semantics (no scope restriction). Mock credentials and
 *  platform.workspace_id are cleared; device preferences preserved. */
export async function clearAuthenticatedState(): Promise<void> {
  clearLocalAuthenticatedState();
  setCurrentSupabaseSession(null);
  const supabase = createSupabaseBrowserClient();
  if (supabase) {
    try {
      await supabase.auth.signOut();
    } catch {
      // best-effort only
    }
  }
}

export { localMockAuthEnabled };
