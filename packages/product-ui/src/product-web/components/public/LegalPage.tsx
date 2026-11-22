"use client";

/**
 * PROD-P0-01 — public legal surface shared by /privacy and /terms.
 *
 * Works signed out (no auth provider), reuses the public landing visual
 * language and locale provider, and carries deliberate private-ish
 * metadata behavior from its route (placeholder legal copy is not treated
 * as production-ready, so the page stays out of the index until final
 * approved legal content lands — a Production Bring-up dependency).
 */

import Link from "next/link";
import { useTranslations } from "next-intl";
import { ThemeToggle } from "../../../../../platform/runtime/web/components/ui/ThemeToggle";
import { supportMailto } from "../../lib/public/contact";
import styles from "../../PcosMvp.module.css";
import landingStyles from "./PublicLandingPage.module.css";

export type LegalPageKind = "privacy" | "terms";

export function LegalPage({ kind }: { kind: LegalPageKind }) {
  const t = useTranslations("legal");
  const s = useTranslations("support");
  const themeT = useTranslations("shell");
  const mailto = supportMailto();

  return (
    <main className={landingStyles.page}>
      <header className={landingStyles.header}>
        <span className={styles.eyebrow}>{t("brand")}</span>
        <div className={landingStyles.headerActions}>
          <Link className={styles.linkLike} href="/">{t("backToHome")}</Link>
          <ThemeToggle
            labels={{
              light: themeT("themeLight"),
              dark: themeT("themeDark"),
              system: themeT("themeSystem"),
              ariaPrefix: themeT("themeAriaPrefix"),
              ariaNext: themeT("themeAriaNext"),
            }}
          />
        </div>
      </header>

      <section className={landingStyles.section} aria-labelledby="legal-title">
        <h1 id="legal-title">{kind === "privacy" ? t("privacyTitle") : t("termsTitle")}</h1>
        <p className={landingStyles.lede}>
          {kind === "privacy" ? t("privacyIntro") : t("termsIntro")}
        </p>
      </section>

      {kind === "privacy" ? (
        <>
          <section className={landingStyles.section} aria-labelledby="legal-storage">
            <h2 id="legal-storage">{t("privacyStorageTitle")}</h2>
            <p className={landingStyles.lede}>{t("privacyStorageBody")}</p>
          </section>
          <section className={landingStyles.section} aria-labelledby="legal-ai">
            <h2 id="legal-ai">{t("privacyAiTitle")}</h2>
            <p className={landingStyles.lede}>{t("privacyAiBody")}</p>
          </section>
          <section className={landingStyles.section} aria-labelledby="legal-controls">
            <h2 id="legal-controls">{t("privacyControlsTitle")}</h2>
            <p className={landingStyles.lede}>{t("privacyControlsBody")}</p>
          </section>
        </>
      ) : (
        <>
          <section className={landingStyles.section} aria-labelledby="legal-service">
            <h2 id="legal-service">{t("termsServiceTitle")}</h2>
            <p className={landingStyles.lede}>{t("termsServiceBody")}</p>
          </section>
          <section className={landingStyles.section} aria-labelledby="legal-accounts">
            <h2 id="legal-accounts">{t("termsAccountsTitle")}</h2>
            <p className={landingStyles.lede}>{t("termsAccountsBody")}</p>
          </section>
          <section className={landingStyles.section} aria-labelledby="legal-use">
            <h2 id="legal-use">{t("termsUseTitle")}</h2>
            <p className={landingStyles.lede}>{t("termsUseBody")}</p>
          </section>
          <section className={landingStyles.section} aria-labelledby="legal-disclaimer">
            <h2 id="legal-disclaimer">{t("termsDisclaimerTitle")}</h2>
            <p className={landingStyles.lede}>{t("termsDisclaimerBody")}</p>
          </section>
        </>
      )}

      {mailto ? (
        <section className={landingStyles.section} aria-labelledby="legal-contact">
          <h2 id="legal-contact">{t("supportHeading")}</h2>
          <p className={landingStyles.lede}>{t("supportBody")}</p>
          <a className={styles.primaryLink} href={mailto} data-testid="legal-support-mailto">{s("linkLabel")}</a>
        </section>
      ) : null}

      <footer className={landingStyles.footer}>
        <span>{t("brand")}</span>
      </footer>
    </main>
  );
}
