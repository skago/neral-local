"use client";

/**
 * PUBLIC-SURFACE-P0 — the ONE public product root (/).
 *
 * Frozen contract: exactly five content sections (hero, product loop,
 * compounding value incl. the continuity contrast, trust and user control,
 * final signup CTA) plus header/footer chrome. Restrained, product-specific
 * copy from the governed `landing` catalog namespace — no marketing claims,
 * no internal machinery, no social proof, no pricing.
 *
 * Authenticated visitors see the same page with `Open PCOS` replacing the
 * auth actions (§4) — identity comes from the existing PcosAuthProvider, no
 * second auth-state implementation, and `/` never redirects anyone.
 */

import { useEffect } from "react";
import Link from "next/link";
import { useTranslations } from "next-intl";
import { analytics } from "@web-analytics";
import { supportMailto } from "../../lib/public/contact";
import { usePcosAuth } from "../../context/PcosAuthContext";
// PUBLIC-SURFACE-01-R1: theme control on the public landing.
import { ThemeToggle } from "../../../../../platform/runtime/web/components/ui/ThemeToggle";
import styles from "../../PcosMvp.module.css";
import landingStyles from "./PublicLandingPage.module.css";

export function PublicLandingPage() {
  const t = useTranslations("landing");
  const legalNav = useTranslations("legal");
  const supportLabel = useTranslations("support");
  const themeT = useTranslations("shell");
  const { status } = usePcosAuth();
  const authenticated = status === "authenticated";

  useEffect(() => {
    // PUBLIC-SURFACE-P0 §14: one governed page_viewed { page: "landing" }.
    // The funnel stays measurable through the existing auth events.
    analytics.page("landing");
  }, []);

  const authHref = "/auth?mode=signup&next=%2Fpcos";
  const signInHref = "/auth?mode=signin&next=%2Fpcos";

  return (
    <main className={landingStyles.page}>
      <header className={landingStyles.header}>
        <span className={styles.eyebrow}>{t("brand")}</span>
        {authenticated ? (
          <Link className={styles.primaryLink} href="/pcos">{t("openCta")}</Link>
        ) : (
          <nav className={landingStyles.headerActions} aria-label="Account">
            <Link className={styles.linkLike} href={signInHref}>{t("secondaryCta")}</Link>
            <Link className={styles.primaryLink} href={authHref}>{t("primaryCta")}</Link>
          </nav>
        )}
      </header>

      {/* ------------------------------------------------------- 1. hero */}
      <section className={landingStyles.section} aria-labelledby="landing-hero-title" data-section="hero">
        <p className={styles.eyebrow}>{t("heroEyebrow")}</p>
        <h1 id="landing-hero-title">{t("heroTitle")}</h1>
        <p className={landingStyles.lede}>{t("heroBody")}</p>
        {authenticated ? (
          <Link className={styles.primaryButton} href="/pcos" data-cta="open-pcos">{t("openCta")}</Link>
        ) : (
          <div className={landingStyles.ctaRow}>
            <Link className={styles.primaryButton} href={authHref} data-cta="signup">{t("primaryCta")}</Link>
            <Link className={styles.linkLike} href={signInHref} data-cta="signin">{t("secondaryCta")}</Link>
          </div>
        )}
      </section>

      {/* --------------------------------------------- 2. product loop example */}
      <section className={landingStyles.section} aria-labelledby="landing-example-title" data-section="example">
        <p className={styles.eyebrow}>{t("exampleEyebrow")}</p>
        <h2 id="landing-example-title">{t("exampleTitle")}</h2>
        <ol className={landingStyles.loop}>
          <li>{t("stepSituation")}</li>
          <li>{t("stepClarify")}</li>
          <li>{t("stepDecide")}</li>
          <li>{t("stepOutcome")}</li>
          <li>{t("stepRevise")}</li>
          <li>{t("stepReuse")}</li>
        </ol>
      </section>

      {/* --------------------------- 3. compounding value + continuity contrast */}
      <section className={landingStyles.section} aria-labelledby="landing-compounding-title" data-section="compounding">
        <p className={styles.eyebrow}>{t("compoundingEyebrow")}</p>
        <h2 id="landing-compounding-title">{t("compoundingTitle")}</h2>
        <div className={landingStyles.triple}>
          <div>
            <h3>{t("remembersTitle")}</h3>
            <p>{t("remembersBody")}</p>
          </div>
          <div>
            <h3>{t("changesTitle")}</h3>
            <p>{t("changesBody")}</p>
          </div>
          <div>
            <h3>{t("accumulatesTitle")}</h3>
            <p>{t("accumulatesBody")}</p>
          </div>
        </div>
        <p className={landingStyles.contrast}>{t("contrastBody")}</p>
      </section>

      {/* -------------------------------------------------- 4. trust & control */}
      <section className={landingStyles.section} aria-labelledby="landing-trust-title" data-section="trust">
        <p className={styles.eyebrow}>{t("trustEyebrow")}</p>
        <h2 id="landing-trust-title">{t("trustTitle")}</h2>
        <ul className={landingStyles.principles}>
          <li>{t("trustPropose")}</li>
          <li>{t("trustOwn")}</li>
          <li>{t("trustTrace")}</li>
          <li>{t("trustCorrect")}</li>
          <li>{t("trustRevise")}</li>
        </ul>
      </section>

      {/* --------------------------------------------------- 5. final CTA */}
      <section className={landingStyles.section} aria-labelledby="landing-final-title" data-section="final-cta">
        <h2 id="landing-final-title">{t("finalTitle")}</h2>
        <p className={landingStyles.lede}>{t("finalBody")}</p>
        {authenticated ? (
          <Link className={styles.primaryButton} href="/pcos" data-cta="open-pcos">{t("openCta")}</Link>
        ) : (
          <Link className={styles.primaryButton} href={authHref} data-cta="signup">{t("primaryCta")}</Link>
        )}
      </section>

      <footer className={landingStyles.footer}>
        <span>{t("footerNote")}</span>
        {/* PROD-P0-01/02: legal + support chrome. Footer navigation does not
            alter the frozen five-section content contract. */}
        <nav className={landingStyles.headerActions} aria-label="Legal">
          <Link className={styles.linkLike} href="/privacy">{legalNav("privacyNav")}</Link>
          <Link className={styles.linkLike} href="/terms">{legalNav("termsNav")}</Link>
          {supportMailto() ? (
            <a className={styles.linkLike} href={supportMailto() ?? "#"} data-testid="landing-support-mailto">
              {supportLabel("linkLabel")}
            </a>
          ) : null}
        </nav>
        {/* PUBLIC-SURFACE-01-R1: theme control without requiring sign-in. */}
        <ThemeToggle
          labels={{
            light: themeT("themeLight"),
            dark: themeT("themeDark"),
            system: themeT("themeSystem"),
            ariaPrefix: themeT("themeAriaPrefix"),
            ariaNext: themeT("themeAriaNext"),
          }}
        />
      </footer>
    </main>
  );
}
