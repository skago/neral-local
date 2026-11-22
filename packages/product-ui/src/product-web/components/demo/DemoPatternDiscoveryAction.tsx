"use client";

/** S4 §13.2 — Demo-gated preset Pattern Discovery action.
 *  Absent when Demo mode is disabled; disabled (no request) when the selected
 *  scenario does not declare the locale-specific pattern operation. Renders
 *  the API's own truth — never manufactured discovery results.
 *
 *  S4-R4B §PD — in-flight discipline: the button is disabled with an
 *  announced pending status while the request runs (no concurrent runs);
 *  a late response applies only if it is still the LATEST run of the SAME
 *  scenario on a mounted component (a scenario switch or a superseded run
 *  discards the stale response); nothing settles after unmount. */

import { useEffect, useRef, useState } from "react";
import { usePcosDemo } from "../../context/PcosDemoContext";
import { useTranslations } from "next-intl";
import {
  canRunDemoPatternDiscovery,
  runDemoPatternDiscovery,
} from "../../lib/demo/patternDiscovery";
import styles from "./DemoPatternDiscoveryAction.module.css";

export function DemoPatternDiscoveryAction() {
  const { enabled, identityEmail, scenarioId, locale } = usePcosDemo();
  const t = useTranslations("demo");
  const [resultText, setResultText] = useState<string | null>(null);
  const [failed, setFailed] = useState(false);
  const [busy, setBusy] = useState(false);
  // R4B-R1 §三: latest-run token + live scenario id + unmount guard + a
  // synchronous in-flight guard. scenarioIdRef updates SYNCHRONOUSLY during
  // render (no effect lag for a same-commit scenario switch); mountedRef is
  // explicitly true at effect setup and false only in cleanup.
  const runSeqRef = useRef(0);
  const busyRef = useRef(false);
  const scenarioIdRef = useRef<string | null>(scenarioId);
  scenarioIdRef.current = scenarioId;
  const mountedRef = useRef(true);
  useEffect(() => {
    mountedRef.current = true;
    return () => { mountedRef.current = false; };
  }, []);

  if (!enabled || !identityEmail || !scenarioId) return null;
  const state = {
    enabled: true,
    identityEmail,
    scenarioId,
  };
  const allowed = canRunDemoPatternDiscovery(state, locale);
  const run = async () => {
    if (busyRef.current || busy || !allowed) return;
    busyRef.current = true;
    const runSeq = ++runSeqRef.current;
    const runScenarioId = scenarioId;
    setFailed(false);
    setResultText(t("patternDiscoveryRunning"));
    setBusy(true);
    try {
      const result = await runDemoPatternDiscovery(state, locale);
      const superseded = runSeq !== runSeqRef.current;
      if (!superseded && mountedRef.current) {
        if (scenarioIdRef.current !== runScenarioId) {
          // the response belongs to a scenario that is no longer selected —
          // discard it together with the pending status
          setFailed(false);
          setResultText(null);
        } else {
          setResultText(
            result.status === "pending_review"
              ? t("patternDiscoveryPending", { count: result.count ?? 0 })
              : t("patternDiscoveryNoCandidate"),
          );
        }
      }
    } catch {
      const superseded = runSeq !== runSeqRef.current;
      if (!superseded && mountedRef.current) {
        if (scenarioIdRef.current !== runScenarioId) {
          setFailed(false);
          setResultText(null);
        } else {
          setFailed(true);
          setResultText(t("patternDiscoveryUnavailable"));
        }
      }
    } finally {
      busyRef.current = false;
      if (mountedRef.current && runSeq === runSeqRef.current) setBusy(false);
    }
  };
  return (
    <div className={styles.panel} data-testid="demo-pattern-discovery">
      <button
        type="button"
        className={styles.button}
        disabled={!allowed || busy}
        aria-busy={busy || undefined}
        onClick={run}
      >
        {t("patternDiscoveryAction")}
      </button>
      {!allowed ? (
        <span className={styles.hint}>{t("patternDiscoveryNotDeclared")}</span>
      ) : null}
      {resultText ? (
        <p role="status" aria-live="polite" className={failed ? styles.error : styles.result}>
          {resultText}
        </p>
      ) : null}
      <p className={styles.hint}>{t("patternDiscoverySyntheticNote")}</p>
    </div>
  );
}
