"use client";

/** S4-R4A §4+§5 — product-scoped Demo provider/store with auth-aware lifecycle.
 *
 * §4: registers ALL three live accessors (identity, locale, scenario) from
 * React state — never from sessionStorage. Cleans up on unmount via
 * resetLiveAccessors(). Locale comes from the canonical usePcosLocale().
 *
 * §5: reads the real AuthStatus. loading → no clearing, no header;
 * authenticated → live identity must match stored, else clear;
 * unauthenticated/session_error → clear everything + reset accessors;
 * non-demo identity → clear. loginLocal failure → pending cleared, fixed
 * localized copy, no internal error detail. */

import React, {
  createContext,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
} from "react";
import { usePcosAuth } from "./PcosAuthContext";
import { usePcosLocale } from "../i18n/PcosIntlProvider";
import {
  clearDemoStoreState,
  defaultDemoStoreState,
  readDemoStoreState,
  selectIdentity as storeSelectIdentity,
  selectScenario as storeSelectScenario,
  writeDemoStoreState,
  type DemoStoreState,
} from "../lib/demo/demoStore";
import { isDemoModeEnabled } from "../lib/demo/demoMode";
import {
  registerLiveDemoState,
  resetLiveAccessors,
  type LiveDemoState,
} from "../lib/demo/emit";
import {
  DEMO_IDENTITY_EMAILS,
  type DemoIdentityEmail,
} from "../lib/demo/allowlist";
// S4-R4B-R1 §四: the resident context depends ONLY on the compact allowlist
// and the store. The rich catalog (presets, display copy) is reachable
// exclusively through build-gated dynamic imports (lib/demo/scenarioPresets
// and the gated Demo components) — never through this module.
import type { DemoLocale } from "../lib/demo/catalog";

interface PcosDemoContextValue {
  enabled: boolean;
  identityEmail: DemoIdentityEmail | null;
  /** compact allowlist id only — rich catalog data is NOT exposed here */
  scenarioId: string | null;
  locale: DemoLocale;
  selectIdentity: (email: DemoIdentityEmail) => void;
  commitIdentity: (email: DemoIdentityEmail) => void;
  selectScenario: (scenarioId: string) => void;
  clearSelection: () => void;
}

const PcosDemoContext = createContext<PcosDemoContextValue | null>(null);

const DISABLED_VALUE: PcosDemoContextValue = {
  enabled: false,
  identityEmail: null,
  scenarioId: null,
  locale: "en" as DemoLocale,
  selectIdentity: () => undefined,
  commitIdentity: () => undefined,
  selectScenario: () => undefined,
  clearSelection: () => undefined,
};

export function PcosDemoProvider({ children }: { children: React.ReactNode }) {
  const enabled = isDemoModeEnabled();
  const { status, identity } = usePcosAuth();
  const localeController = usePcosLocale();
  const liveLocale = localeController.locale as DemoLocale;
  const [state, setState] = useState<DemoStoreState>(() =>
    enabled ? readDemoStoreState() : defaultDemoStoreState(),
  );
  const pendingIdentityRef = useRef<DemoIdentityEmail | null>(null);

  // §5: auth-aware lifecycle — the auth status drives state transitions
  useEffect(() => {
    if (!enabled) return;

    if (status === "loading") {
      // §5.1: during restore, do NOT clear persisted Demo state and do NOT
      // allow sandbox headers (the accessors remain at safe defaults until
      // authentication completes)
      return;
    }

    if (status === "authenticated" && identity) {
      const stored = readDemoStoreState();
      // §5.2: live identity must match stored identity to restore the
      // scenario; different allowlisted identity or non-demo → clear
      if (stored.identityEmail && stored.identityEmail !== identity) {
        clearDemoStoreState();
        setState(defaultDemoStoreState());
        return;
      }
      if (!DEMO_IDENTITY_EMAILS.includes(identity as never)) {
        // §5.2: non-demo authenticated identity → clear
        clearDemoStoreState();
        setState(defaultDemoStoreState());
        return;
      }
      setState(stored);
      return;
    }

    if (status === "unauthenticated" || status === "session_error") {
      // §5.3: clear memory + storage. Header authorization is handled by the
      // live gate (status check runs inside the registry getter at read
      // time) — no accessor reset is needed or wanted here.
      clearDemoStoreState();
      setState(defaultDemoStoreState());
      return;
    }
  }, [enabled, status, identity]);

  // §三 (R4A-R3): single current-state ref, updated SYNCHRONOUSLY on every
  // render. The registry getter reads this ref at call time and evaluates
  // the full authorization contract live (enabled / authenticated /
  // allowlisted identity / canonical locale / allowlisted scenario). There
  // is no render closure to go stale: a child firing a request in
  // useLayoutEffect in the same commit as a status change already observes
  // the new state — the passive effect below only manages registry
  // ownership and unmount cleanup, never authorization values.
  const liveStateRef = useRef<LiveDemoState>({
    enabled,
    status,
    identityEmail: identity,
    locale: liveLocale,
    scenarioId: state.scenarioId,
  });
  liveStateRef.current = {
    enabled,
    status,
    identityEmail: identity,
    locale: liveLocale,
    scenarioId: state.scenarioId,
  };

  // §6 (R4A-R2): registration ownership lives in the emit module's registry —
  // registerLiveDemoState() returns an opaque disposer that only takes effect
  // while ITS registration is the current owner. StrictMode double-mount and
  // stale cleanups can never clear a newer registration. The registration is
  // per-mount (not per-value): authorization values flow through the ref.
  useEffect(() => {
    if (!enabled) {
      resetLiveAccessors();
      return;
    }
    return registerLiveDemoState(() => liveStateRef.current);
    // per-mount registration only — status/identity/locale/scenario flow
    // through liveStateRef, never through effect re-runs
  }, [enabled]);

  const value = useMemo<PcosDemoContextValue>(() => {
    if (!enabled) return DISABLED_VALUE;

    // §4.2: switching identity clears the old scenario BEFORE loginLocal
    const selectIdentity = (email: DemoIdentityEmail) => {
      clearDemoStoreState();
      setState(defaultDemoStoreState());
      pendingIdentityRef.current = email;
    };
    // §4.2: commit only after successful login
    const commitIdentity = (email: DemoIdentityEmail) => {
      if (pendingIdentityRef.current !== email) return;
      pendingIdentityRef.current = null;
      const next = { identityEmail: email, scenarioId: null };
      writeDemoStoreState(next);
      setState(next);
    };
    const selectScenario = (scenarioId: string) => {
      if (!state.identityEmail) return;
      setState(storeSelectScenario(state, scenarioId));
    };
    const clearSelection = () => {
      clearDemoStoreState();
      setState(defaultDemoStoreState());
    };

    return {
      enabled,
      identityEmail: state.identityEmail,
      scenarioId: state.scenarioId,
      locale: liveLocale,
      selectIdentity,
      commitIdentity,
      selectScenario,
      clearSelection,
    };
  }, [enabled, state, liveLocale, identity]);

  return <PcosDemoContext.Provider value={value}>{children}</PcosDemoContext.Provider>;
}

export function usePcosDemo(): PcosDemoContextValue {
  // Outside the provider: DISABLED by default — zero UI/storage/header delta
  return useContext(PcosDemoContext) ?? DISABLED_VALUE;
}
