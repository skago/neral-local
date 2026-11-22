"use client";

/** S4 §7.1 — persistent, unmistakable Demo / Synthetic / Local-only
 *  disclosure. Rendered on all authenticated product pages while Demo mode is
 *  enabled; renders nothing when disabled. Reuses shared design tokens and
 *  follows Light/Dark/System through them. */

import { usePcosDemo } from "../../context/PcosDemoContext";
import { useTranslations } from "next-intl";
import { scenarioTitleFor } from "../../lib/demo/scenarioPresets";
import { demoIdentityLabelKey } from "../../lib/demo/identityLabels";
import styles from "./DemoBanner.module.css";

export function DemoBanner() {
  const { enabled, identityEmail, scenarioId, locale } = usePcosDemo();
  const t = useTranslations("demo");
  if (!enabled) return null;
  const scenarioTitle = scenarioId ? scenarioTitleFor(scenarioId, locale) : null;
  // S6-R6 §六A: localized role label — the email itself is never rendered
  const identityLabelKey = identityEmail ? demoIdentityLabelKey(identityEmail) : null;
  return (
    <div className={styles.banner} role="status" data-testid="demo-banner">
      <strong className={styles.badge}>{t("badge")}</strong>
      <span className={styles.line}>
        {t("syntheticOnly")} · {t("localInternal")} · {t("scriptedNotLive")} · {t("noRealPayment")}
      </span>
      {identityEmail && identityLabelKey ? (
        <span className={styles.meta}>{t("identityLabel")}: {t(identityLabelKey)}</span>
      ) : null}
      {scenarioTitle ? (
        <span className={styles.meta}>{t("scenarioLabel")}: {scenarioTitle}</span>
      ) : null}
    </div>
  );
}
