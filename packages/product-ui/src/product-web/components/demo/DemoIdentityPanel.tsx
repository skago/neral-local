"use client";

/** S4 §7.2 — one-click selection of the four allowlisted demo identities.
 *  Replaces the free-form local email entry while Demo mode is enabled.
 *  Switching identity clears scenario/operation state BEFORE calling the
 *  existing local login path (no second auth mechanism). */

import { useState } from "react";
import { usePcosDemo } from "../../context/PcosDemoContext";
import { isAnalyticsActive } from "@web-analytics";
import { usePcosAuth } from "../../context/PcosAuthContext";
import { useTranslations } from "next-intl";
import styles from "./DemoIdentityPanel.module.css";

const IDENTITY_CARDS = [
  { email: "demo-reviewer@neral.local", descKey: "identityReviewer" },
  { email: "demo-free@neral.local", descKey: "identityFree" },
  { email: "demo-pro@neral.local", descKey: "identityPro" },
  { email: "demo-empty@neral.local", descKey: "identityEmpty" },
] as const;

export function DemoIdentityPanel() {
  const { enabled, locale, selectIdentity, commitIdentity } = usePcosDemo();
  const { localMockEnabled, loginLocal } = usePcosAuth();
  const t = useTranslations("demo");
  const [error, setError] = useState("");
  if (!enabled || !localMockEnabled) {
    // §5: local mock auth unavailable → safe local-setup message only
    if (!enabled) return null;
    return (
      <div className={styles.panel} data-testid="demo-identity-setup">
        <p>{t("localSetupUnavailable")}</p>
      </div>
    );
  }
  const choose = (email: string) => {
    // §14.3.4 runtime defense: Demo actions never identify/track through a
    // real analytics transport — refuse demo login when analytics is live.
    if (isAnalyticsActive()) {
      setError(t("analyticsIncompatible"));
      return;
    }
    setError("");
    // §14.3.2: clear old selection BEFORE loginLocal; commit only on success;
    // failed login shows fixed localized copy, never the caught internal error.
    selectIdentity(email as typeof IDENTITY_CARDS[number]["email"]);
    try {
      loginLocal(email);
      commitIdentity(email as typeof IDENTITY_CARDS[number]["email"]);
    } catch {
      setError(t("signInFailed"));
    }
  };
  return (
    <section className={styles.panel} aria-label={t("identityPanelLabel")} data-testid="demo-identity-panel">
      <h2 className={styles.heading}>{t("identityPanelLabel")}</h2>
      <ul className={styles.cards}>
        {IDENTITY_CARDS.map((card) => (
          <li key={card.email}>
            <button
              type="button"
              className={styles.card}
              onClick={() => choose(card.email)}
              data-testid={`demo-identity-${card.email.split("@")[0]}`}
            >
              {/* S6-R6 §六A: the email is identity TRUTH but never DISPLAY
                  text — Demo surfaces render the localized role label only,
                  so screenshots/videos/traces carry no email address. */}
              <span className={styles.cardEmail}>{t(card.descKey)}</span>
            </button>
          </li>
        ))}
      </ul>
      {error ? (
        <p role="alert" className={styles.error}>{error}</p>
      ) : null}
    </section>
  );
}
