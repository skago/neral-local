"use client";

import type { ReactNode } from "react";
import { Component } from "react";
import { initAnalytics } from "@web-analytics";
import { PcosAuthProvider } from "../context/PcosAuthContext";
import { getActiveLocale } from "../i18n/locale";
import { catalogFor } from "../i18n/PcosIntlProvider";
import { reportRenderFailure } from "../../../../platform/runtime/web/lib/monitoring/sentry";
import { PcosShell } from "./layout/PcosShell";
import styles from "../PcosMvp.module.css";

// GROWTH-P0-1 §3: exactly-once initialization at the product root module
// scope (module-level guard makes re-imports/rerenders no-ops). No-op unless
// production + explicitly enabled + configured; never network in test/local.
void initAnalytics();

export class PcosErrorBoundary extends Component<{ children: ReactNode }, { failed: boolean }> {
  state = { failed: false };
  static getDerivedStateFromError() { return { failed: true }; }
  // OBS-P0-2 §10: exactly one bounded event per unexpected render failure.
  // No props/state/component stack: the shared sanitizer forwards the
  // message-free exception type/stack and approved operational tags only.
  // Subtree errors stop here — global-error.tsx and the SDK never see them,
  // so no duplicate capture is possible.
  componentDidCatch(error: Error) {
    reportRenderFailure(error);
  }
  render() {
    if (this.state.failed) {
      // The crash boundary renders outside hooks; it reads the active UI
      // locale mirror (PX-4A) instead of the translation context.
      const copy = catalogFor(getActiveLocale()).common;
      return <main className={styles.loginPage}><div className={styles.error} role="alert"><strong>{copy.crashTitle}</strong><span>{copy.crashHint}</span></div></main>;
    }
    return this.props.children;
  }
}

export function PcosApp({ children }: { children: ReactNode }) {
  return <PcosErrorBoundary><PcosAuthProvider><PcosShell>{children}</PcosShell></PcosAuthProvider></PcosErrorBoundary>;
}
