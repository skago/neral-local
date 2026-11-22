"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useTranslations } from "next-intl";
import type { ReactNode } from "react";
import { useState } from "react";
import { usePcosAuth } from "../../context/PcosAuthContext";
import { LoadingState } from "../ui/AsyncState";
// PUBLIC-SURFACE-01: shared theme control (platform primitive, product labels)
import { ThemeToggle } from "../../../../../../src/platform/runtime/web/components/ui/ThemeToggle";
import styles from "../../PcosMvp.module.css";
import { PcosDemoProvider, usePcosDemo } from "../../context/PcosDemoContext";
// S4-R4B §bundle: Demo presentation loads ONLY through build-flag-gated
// dynamic imports. The guards repeat the single authority expression from
// lib/demo/demoMode.ts INLINE so webpack folds them at parse time and a
// Demo-disabled production build never creates or fetches these chunks.
import dynamic from "next/dynamic";
const DemoBannerLazy = process.env.NEXT_PUBLIC_DEMO_MODE === "true"
  ? dynamic(() => import("../demo/DemoBanner").then((m) => m.DemoBanner), {
      ssr: false,
      loading: () => null,
    })
  : null;
const DemoIdentityPanelLazy = process.env.NEXT_PUBLIC_DEMO_MODE === "true"
  ? dynamic(() => import("../demo/DemoIdentityPanel").then((m) => m.DemoIdentityPanel), {
      ssr: false,
      loading: () => null,
    })
  : null;
import { clearDemoStoreState } from "../../lib/demo/demoStore";
import { demoIdentityLabelKey } from "../../lib/demo/identityLabels";
import { productDisplayName } from "@web-ui/branding";

/** S4 §7.2: Demo one-click identity panel replaces the free-form local
 *  email entry while Demo mode is enabled. */
function LoginGate() {
  const t = useTranslations("shell");
  const { localMockEnabled, loginLocal } = usePcosAuth();
  const demo = usePcosDemo();
  const [email, setEmail] = useState("dev@example.com");
  const [error, setError] = useState("");

  if (demo.enabled) {
    return (
      <main className={styles.loginPage}>
        <section className={styles.loginCard}>
          <p className={styles.eyebrow}>{t("loginEyebrow")}</p>
          <h1>{t("loginTitle")}</h1>
          <p>{t("loginBody")}</p>
          {DemoIdentityPanelLazy ? <DemoIdentityPanelLazy /> : null}
        </section>
      </main>
    );
  }

  return (
    <main className={styles.loginPage}>
      <section className={styles.loginCard}>
        <p className={styles.eyebrow}>{t("loginEyebrow")}</p>
        <h1>{t("loginTitle")}</h1>
        <p>{t("loginBody")}</p>
        {localMockEnabled ? (
          <form
            onSubmit={(event) => {
              event.preventDefault();
              try {
                loginLocal(email);
                setError("");
              } catch (caught) {
                setError(
                  caught instanceof Error
                    ? caught.message
                    : t("signInFailed"),
                );
              }
            }}
          >
            <label>
              {t("loginEmailLabel")}
              <input
                value={email}
                onChange={(event) => setEmail(event.target.value)}
                type="email"
                autoComplete="email"
              />
            </label>
            <button className={styles.primaryButton} type="submit">
              {t("loginLocalCta")}
            </button>
            {error ? (
              <p role="alert" className={styles.fieldError}>
                {error}
              </p>
            ) : null}
          </form>
        ) : (
          <>
            <p className={styles.notice}>{t("loginMockDisabled")}</p>
            <Link className={styles.primaryLink} href="/auth?next=/pcos">
              {t("loginOpenSignIn")}
            </Link>
          </>
        )}
      </section>
    </main>
  );
}

export function PcosShell({ children }: { children: ReactNode }) {
  return (
    <PcosDemoProvider>
      <PcosShellInner>{children}</PcosShellInner>
    </PcosDemoProvider>
  );
}

function PcosShellInner({ children }: { children: ReactNode }) {
  const t = useTranslations("shell");
  const td = useTranslations("demo");
  const { status, identity, logout, retrySessionRestore } = usePcosAuth();
  const demo = usePcosDemo();
  // S6-R6-R1 §一: Demo mode renders the LOCALIZED ROLE LABEL for the account
  // area (title attribute included) and derives the avatar from a fixed Demo
  // marker — the email is identity truth for auth but never display text.
  // Non-Demo behavior is untouched.
  const demoLabelKey = demo.enabled && identity ? demoIdentityLabelKey(identity) : null;
  const identityDisplay = demoLabelKey ? td(demoLabelKey) : (identity ?? "");
  // evaluated before the early auth returns — guard the unauthenticated null
  const avatarText = demoLabelKey ? "D" : (identity ? identity.slice(0, 1).toUpperCase() : "");
  const pathname = usePathname();
  // AUTH-P0-3 §17: explicit status rendering. loading → loading state;
  // session_error → retryable restore-error surface; unauthenticated →
  // LoginGate (mounted protected children are removed immediately when the
  // status transitions dynamically); authenticated → product shell.
  if (status === "loading") {
    return <main className={styles.loginPage}><LoadingState label={t("checkingSession")} /></main>;
  }
  if (status === "session_error") {
    return (
      <main className={styles.loginPage}>
        <div className={styles.error} role="alert">
          <strong>{t("sessionErrorTitle")}</strong>
          <span>{t("sessionErrorBody")}</span>
          <button className={styles.secondaryButton} onClick={retrySessionRestore}>
            {t("sessionErrorRetry")}
          </button>
        </div>
      </main>
    );
  }
  if (status === "unauthenticated" || !identity) return <LoginGate />;

  // Primary navigation is the ONE semantic list shared by desktop sidebar and
  // mobile bottom nav. Feedback is a Settings sub-feature, not a top-level
  // entry: /feedback keeps its route (deep links stay valid) and maps to the
  // Settings section for the active state. Matching is exact-or-slash-prefix
  // so no unrelated route can inherit an item.
  const navigation = [
    {
      href: "/pcos",
      label: t("navHome"),
      marker: "H",
      match: (path: string) => path === "/pcos",
    },
    {
      href: "/about-me",
      label: t("navAbout"),
      marker: "A",
      match: (path: string) => path === "/about-me" || path.startsWith("/about-me/"),
    },
    {
      href: "/settings",
      label: t("navSettings"),
      marker: "S",
      match: (path: string) =>
        path === "/settings" || path.startsWith("/settings/")
        || path === "/feedback" || path.startsWith("/feedback/"),
    },
  ];

  const signOutWithDemoClear = () => {
    // S4 §5: sign-out clears Demo selection before the session transition.
    clearDemoStoreState();
    void logout();
  };

  return (
    <PcosDemoBannerHost>
    <div className={styles.appShell}>
      <aside className={styles.sidebar}>
        <Link href="/pcos" className={styles.brand} aria-label={t("brandAria")}>
          <span className={styles.brandMark}>C</span>
          <span className={styles.brandCopy}>
            {productDisplayName()}
            <small>Know how you work</small>
          </span>
        </Link>
        <nav aria-label={t("navAria")}>
          {navigation.map((item) => {
            const active = item.match(pathname);
            return (
              <Link
                aria-current={active ? "page" : undefined}
                className={active ? styles.navActive : undefined}
                href={item.href}
                key={item.href}
              >
                <span aria-hidden="true" className={styles.navMarker}>{item.marker}</span>
                <span>{item.label}</span>
              </Link>
            );
          })}
        </nav>
        <div className={styles.themeRow}>
          <ThemeToggle
            labels={{
              light: t("themeLight"),
              dark: t("themeDark"),
              system: t("themeSystem"),
              ariaPrefix: t("themeAriaPrefix"),
              ariaNext: t("themeAriaNext"),
            }}
          />
        </div>
        <div className={styles.account}>
          <span className={styles.avatar} aria-hidden="true">
            {avatarText}
          </span>
          <span className={styles.accountIdentity} title={identityDisplay}>{identityDisplay}</span>
          <button onClick={signOutWithDemoClear}>{t("signOut")}</button>
        </div>
      </aside>
      {/* B8 收口（I3）：受保护内容按身份重挂——同一会话内直换账号（SIGNED_IN
          不经 SIGNED_OUT）时，旧身份已加载的页面数据随子树卸载丢弃，新身份
          从全新挂载开始取数；晚到的旧响应落在已卸载组件上（React no-op）。 */}
      {/* B8 收口（I3）：受保护内容按身份重挂——同一会话内直换账号（SIGNED_IN
          不经 SIGNED_OUT）时，旧身份已加载的页面数据随子树卸载丢弃，新身份
          从全新挂载开始取数；晚到的旧响应落在已卸载组件上（React no-op）。 */}
      <main key={identity ?? "anonymous"} className={styles.main}>{children}</main>
    </div>
    </PcosDemoBannerHost>
  );
}

/** S4 §7.1: persistent disclosure banner, rendered on every authenticated
 *  page while Demo mode is enabled. Lives inside PcosDemoProvider. */
function PcosDemoBannerHost({ children }: { children: ReactNode }) {
  return (
    <>
      {DemoBannerLazy ? <DemoBannerLazy /> : null}
      {children}
    </>
  );
}
