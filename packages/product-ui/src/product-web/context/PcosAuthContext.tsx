"use client";

import {
  createContext,
  type ReactNode,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
} from "react";
import {
  clearLocalAuthenticatedState,
  logoutLocal,
  createLocalSession,
  isMockSessionActive as mockActive,
  localMockAuthEnabled,
  setCurrentSupabaseSession,
} from "../lib/auth/session";
import { onSessionInvalidated } from "../lib/auth/sessionLifecycle";
import {
  analytics,
  identifyAnalyticsUser,
  isAnalyticsActive,
  resetAnalyticsIdentity,
} from "@web-analytics";
import { pcosService } from "../services/pcosService";
import { createSupabaseBrowserClient } from "../../../../platform/runtime/web/lib/supabase";

/**
 * AUTH-P0-3 §1: explicit auth status. Simple React state — no state
 * libraries. `session_error` means session-RESTORATION infrastructure
 * failure only; ordinary product/API failures never land here (§16).
 */
export type AuthStatus = "loading" | "authenticated" | "unauthenticated" | "session_error";

type AuthState = {
  status: AuthStatus;
  /** True only when status === "authenticated" (back-compat shape). */
  ready: boolean;
  identity: string | null;
  localMockEnabled: boolean;
  loginLocal: (email: string) => void;
  logout: () => Promise<void>;
  /** §5: retry after a session-restoration infrastructure failure. */
  retrySessionRestore: () => void;
};

const PcosAuthContext = createContext<AuthState | null>(null);

export function PcosAuthProvider({ children }: { children: ReactNode }) {
  const [status, setStatus] = useState<AuthStatus>("loading");
  const [identity, setIdentity] = useState<string | null>(null);
  const [restoreAttempt, setRestoreAttempt] = useState(0);
  // AUTH-P0-3 §2: exactly ONE live subscription per mounted provider;
  // Strict Mode mount→cleanup→remount unsubscribes the first attempt.
  const subscribedRef = useRef(false);
  // GROWTH-P0-1 §10/§24: authenticated_entry once per authenticated entry;
  // re-armed on logout / invalidation so the next entry announces again.
  const entryAnnouncedRef = useRef(false);

  const announceAuthenticatedEntry = () => {
    if (entryAnnouncedRef.current) return;
    entryAnnouncedRef.current = true;
    // PB-01E-0: identify only with the server-derived, domain-separated HMAC
    // subject (never the internal UUID, email, Supabase sub, or display identity).
    // PostHog merges the anonymous pre-auth history at identify time.
    // Identity resolution runs ONLY when the transport is active — disabled
    // environments never issue the lookup. Best-effort: resolution failure
    // leaves analytics anonymous until the next authenticated entry.
    if (isAnalyticsActive()) {
      void pcosService
        .getPlatformUser()
        .then((user) => {
          if (user.analytics_subject_id) {
            return identifyAnalyticsUser(user.analytics_subject_id);
          }
          return undefined;
        })
        .catch(() => undefined);
    }
    analytics.track("authenticated_entry");
  };

  // ------------------------------------------------------------- restore
  useEffect(() => {
    let active = true;
    // Mock restore works fully without any Supabase configuration (§37).
    if (mockActive()) {
      setIdentity(
        (sessionStorage.getItem("pcos-local-mock-token") ?? "").replace("mock-token:", "") || null,
      );
      setStatus("authenticated");
      return () => { active = false; };
    }
    const supabase = createSupabaseBrowserClient();
    if (!supabase) {
      // No auth provider configured on this device: nothing to restore.
      setStatus("unauthenticated");
      return () => { active = false; };
    }
    setStatus("loading");
    supabase.auth
      .getSession()
      .then(({ data }) => {
        if (!active) return;
        setCurrentSupabaseSession(
          data.session ? { access_token: data.session.access_token } : null,
        );
        setIdentity(
          data.session?.user.email ?? data.session?.user.id ?? null,
        );
        setStatus(data.session ? "authenticated" : "unauthenticated");
      })
      .catch(() => {
        // §5: infrastructure failure is distinct from "no session" and
        // must never eagerly log the user out or hang in loading.
        if (active) setStatus("session_error");
      });
    return () => { active = false; };
  }, [restoreAttempt]);

  // ------------------------------------------- single Supabase subscription
  useEffect(() => {
    if (subscribedRef.current) return;
    const supabase = createSupabaseBrowserClient();
    if (!supabase) return;
    subscribedRef.current = true;
    // §3: the callback is synchronous and lightweight — it only mirrors
    // state from the event-supplied Session. No awaits, no API calls.
    const { data } = supabase.auth.onAuthStateChange((event, session) => {
      // §15: an active local mock identity/session must never be
      // overwritten by Supabase auth events.
      if (mockActive()) return;
      setCurrentSupabaseSession(
        session ? { access_token: session.access_token } : null,
      );
      switch (event) {
        case "INITIAL_SESSION":
          setIdentity(session?.user.email ?? session?.user.id ?? null);
          setStatus(session ? "authenticated" : "unauthenticated");
          if (session) announceAuthenticatedEntry();
          break;
        case "SIGNED_IN":
          // repeated SIGNED_IN for the same user is idempotent
          setIdentity(session?.user.email ?? session?.user.id ?? null);
          setStatus("authenticated");
          announceAuthenticatedEntry();
          break;
        case "TOKEN_REFRESHED":
          // remain authenticated; the mirror already carries the new token.
          // A refresh for an existing session IS an authenticated session.
          setIdentity(session?.user.email ?? session?.user.id ?? null);
          setStatus("authenticated");
          announceAuthenticatedEntry();
          break;
        case "USER_UPDATED":
          setIdentity(session?.user.email ?? session?.user.id ?? null);
          setStatus("authenticated");
          announceAuthenticatedEntry();
          break;
        case "SIGNED_OUT":
          // §3/§13: local clear only — NEVER call supabase.auth.signOut
          // from inside the SIGNED_OUT handler (recursion).
          clearLocalAuthenticatedState();
          setIdentity(null);
          setStatus("unauthenticated");
          entryAnnouncedRef.current = false;
          break;
        default:
          // PASSWORD_RECOVERY / MFA_CHALLENGE_VERIFIED etc. are out of scope
          break;
      }
    });
    return () => {
      subscribedRef.current = false;
      data.subscription.unsubscribe();
    };
  }, []);

  // ---------------------------------------- API → provider invalidation seam
  useEffect(() => {
    // AUTH-P0-3 §7/§8: classified session-invalidating auth failures from
    // the shared API client clear local authenticated state (storage keys)
    // and drop the shell to LoginGate. No Supabase signOut from this path —
    // the presented token is already dead or locally invalid.
    return onSessionInvalidated(() => {
      clearLocalAuthenticatedState();
      setIdentity(null);
      setStatus("unauthenticated");
      entryAnnouncedRef.current = false;
      // account deletion destroys the user: the analytics identity must not
      // survive it (GROWTH-P0-1 §8)
      void resetAnalyticsIdentity();
    });
  }, []);

  const value = useMemo<AuthState>(() => ({
    status,
    ready: status === "authenticated",
    identity,
    localMockEnabled: localMockAuthEnabled(),
    loginLocal(email) {
      const normalized = createLocalSession(email);
      setIdentity(normalized);
      setStatus("authenticated");
      announceAuthenticatedEntry();
    },
    async logout() {
      // §13: local clear first; best-effort LOCAL-scope Supabase signOut.
      await logoutLocal();
      setIdentity(null);
      setStatus("unauthenticated");
      // GROWTH-P0-1 §10: the event is emitted BEFORE the identity reset so
      // it stays attributable to the authenticated analytics identity; the
      // reset then issues a fresh anonymous identity (§8).
      analytics.track("logout_completed");
      entryAnnouncedRef.current = false;
      void resetAnalyticsIdentity();
    },
    retrySessionRestore() {
      setRestoreAttempt((n) => n + 1);
    },
  }), [identity, status]);

  return <PcosAuthContext.Provider value={value}>{children}</PcosAuthContext.Provider>;
}

export function usePcosAuth() {
  const context = useContext(PcosAuthContext);
  if (!context) throw new Error("usePcosAuth must be used within PcosAuthProvider");
  return context;
}
