"use client";

/**
 * AUTH-P0-4 — the canonical public auth experience (product-owned).
 *
 * Modes: signin | signup | forgot-password |
 * verification-pending. Password reset completion lives on the separate
 * /auth/reset-password route because it requires a valid recovery session.
 *
 * All provider interaction goes through the existing Supabase browser
 * singleton; success converges into the AUTH-P0-3 lifecycle via
 * onAuthStateChange (no manual token cache, no second session system, no
 * internal PCOS row creation here). Local/test mock auth keeps working
 * without SMTP, callbacks or production Supabase configuration, and
 * production never sees the mock controls (localMockAuthEnabled is false).
 *
 * Enumeration protection: sign-in failures are generic; signup duplicates
 * and every request-style flow (magic link, forgot password, resend) end in
 * neutral, existence-blind copy.
 */

import { useCallback, useEffect, useMemo, useState } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import { useTranslations } from "next-intl";
import { createSupabaseBrowserClient } from "../../../../../platform/runtime/web/lib/supabase";
import {
  createLocalSession,
  isMockSessionActive,
  localMockAuthEnabled,
} from "../../lib/auth/session";
import { analytics } from "@web-analytics";
import { supportMailto } from "../../lib/public/contact";
// PUBLIC-SURFACE-01-R1: theme control reachable before sign-in.
import { ThemeToggle } from "../../../../../platform/runtime/web/components/ui/ThemeToggle";
import { normalizeEmail } from "../../lib/auth/email";
import { normalizeSupabaseAuthError, type AuthErrorCategory } from "../../lib/auth/authErrors";
import { safeAuthRedirect } from "../../lib/auth/sharedRedirect";
import {
  AUTH_FALLBACK_NEXT,
  authModeFromParam,
  authNextFromParam,
  type AuthPageMode,
} from "../../lib/auth/authQuery";
import { captchaConfig, type CaptchaConfig } from "../../lib/auth/captcha";
import { TurnstileChallenge } from "./TurnstileChallenge";
import styles from "../../PcosMvp.module.css";
import { productDisplayName } from "@web-ui/branding";
import { getPublicBetaStatus, type PublicBetaStatus } from "../../lib/public/beta";
import { recoveryEmailLocale, type UiLocale } from "../../i18n/locale";

export type { AuthPageMode } from "../../lib/auth/authQuery";

const FALLBACK_NEXT = AUTH_FALLBACK_NEXT;

function readInitialMode(): AuthPageMode {
  if (typeof window === "undefined") return "signin";
  return authModeFromParam(new URLSearchParams(window.location.search).get("mode"));
}

function readInitialNext(): string {
  if (typeof window === "undefined") return FALLBACK_NEXT;
  return authNextFromParam(new URLSearchParams(window.location.search).get("next"));
}

function callbackUrl(flow: "signup" | "recovery", next: string, mailLocale?: UiLocale): string {
  const params = new URLSearchParams({ flow });
  if (flow === "recovery") {
    params.set("mail_locale", mailLocale ?? "en");
  } else if (next && next !== FALLBACK_NEXT) {
    params.set("next", encodeURIComponent(next));
  }
  return `${window.location.origin}/auth/callback?${params.toString()}`;
}

export function AuthPageClient({
  initialMode = readInitialMode(),
  initialNext = readInitialNext(),
}: {
  initialMode?: AuthPageMode;
  initialNext?: string;
} = {}) {
  const t = useTranslations("authPage");
  const themeT = useTranslations("shell");
  const legalNav = useTranslations("legal");
  const router = useRouter();
  const [mode, setMode] = useState<AuthPageMode>(initialMode);
  const [next, setNext] = useState<string>(initialNext);
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [busyAction, setBusyAction] = useState<string | null>(null);
  const [errorCategory, setErrorCategory] = useState<AuthErrorCategory | null>(null);
  const [neutralNotice, setNeutralNotice] = useState<string | null>(null);
  const [captchaToken, setCaptchaToken] = useState<string | null>(null);
  const [captchaReset, setCaptchaReset] = useState(0);
  const [betaStatus, setBetaStatus] = useState<PublicBetaStatus | null>(null);

  const supabaseAvailable = useMemo(() => Boolean(createSupabaseBrowserClient()), []);
  const mockMode = useMemo(() => isMockSessionActive() || localMockAuthEnabled(), []);
  const captcha = useMemo<CaptchaConfig | null>(() => {
    try { return captchaConfig(); } catch { return null; }
  }, []);
  const captchaRequired = !mockMode && captcha?.required === true;
  const captchaMisconfigured = !mockMode && captcha === null;
  const receiveCaptchaToken = useCallback((token: string | null) => {
    setCaptchaToken(token);
    if (token) setErrorCategory(null);
  }, []);
  const captchaFailed = useCallback(() => setErrorCategory("captcha_failed"), []);

  function captchaForRequest(): string | undefined | null {
    if (!captchaRequired) return undefined;
    if (!captchaToken) {
      setErrorCategory("captcha_failed");
      setBusyAction(null);
      return null;
    }
    return captchaToken;
  }

  function consumeCaptcha(): void {
    if (!captchaRequired) return;
    setCaptchaToken(null);
    setCaptchaReset((value) => value + 1);
  }

  // keep the mode shareable without framework router churn
  useEffect(() => {
    if (typeof window === "undefined") return;
    const url = new URL(window.location.href);
    url.searchParams.set("mode", mode);
    window.history.replaceState(null, "", url.toString());
  }, [mode]);

  useEffect(() => {
    let current = true;
    void getPublicBetaStatus().then((status) => {
      if (current) setBetaStatus(status);
    });
    return () => { current = false; };
  }, []);

  // GROWTH-P0-1 §10: the current public funnel entry — emitted when an entry
  // mode is actually rendered. No URL/query content, metadata only.
  useEffect(() => {
    const funnelMode =
      mode === "signup" ? "signup"
      : mode === "signin" ? "login"
      : mode === "forgot-password" ? "recovery"
      : null; // verification-pending is not a funnel entry render
    if (!funnelMode) return;
    analytics.track("auth_page_viewed", { mode: funnelMode });
  }, [mode]);

  function goToValidatedTarget(): void {
    router.push(safeAuthRedirect(next, FALLBACK_NEXT));
  }

  function fail(category: AuthErrorCategory): void {
    setErrorCategory(category);
    setBusyAction(null);
  }

  function withGuard(action: string, run: () => Promise<void>): () => void {
    return () => {
      if (busyAction !== null) return; // duplicate-submit guard
      setBusyAction(action);
      setErrorCategory(null);
      setNeutralNotice(null);
      void run();
    };
  }

  // ---------------------------------------------------------- password sign-in
  async function runSignIn(): Promise<void> {
    const supabase = createSupabaseBrowserClient();
    if (!supabase) return fail("generic_auth_error");
    const requestCaptcha = captchaForRequest();
    if (requestCaptcha === null) return;
    try {
      const { error } = await supabase.auth.signInWithPassword({
        email: normalizeEmail(email),
        password,
        options: requestCaptcha ? { captchaToken: requestCaptcha } : undefined,
      });
      if (error) return fail(normalizeSupabaseAuthError(error));
      analytics.track("login_succeeded");
      // AUTH-P0-3: SIGNED_IN fires through onAuthStateChange; navigate to
      // the validated next or the canonical /pcos fallback.
      goToValidatedTarget();
    } catch {
      fail("network_unavailable");
    } finally {
      consumeCaptcha();
    }
  }

  // ---------------------------------------------------------- password signup
  async function runSignUp(): Promise<void> {
    if (betaStatus?.enabled && !betaStatus.signup_enabled) {
      setBusyAction(null);
      return;
    }
    const supabase = createSupabaseBrowserClient();
    if (!supabase) return fail("generic_auth_error");
    const requestCaptcha = captchaForRequest();
    if (requestCaptcha === null) return;
    analytics.track("signup_submitted"); // intent, immediately pre-request
    try {
      const { data, error } = await supabase.auth.signUp({
        email: normalizeEmail(email),
        password,
        options: {
          emailRedirectTo: callbackUrl("signup", next),
          ...(requestCaptcha ? { captchaToken: requestCaptcha } : {}),
        },
      });
      if (error) {
        const category = normalizeSupabaseAuthError(error);
        // §14 enumeration protection: a duplicate signup must not disclose
        // account existence — show the neutral verification-pending path.
        // GROWTH-P0-1 §10: the neutral pending path emits signup_completed
        // identically to the fresh path, or the event itself would reveal
        // whether the account already existed.
        if (category === "verification_required") {
          analytics.track("signup_completed");
          enterVerificationPending();
          return;
        }
        return fail(category);
      }
      // Production contract (Confirm Email enabled): a user object may be
      // returned but the session stays null until the email is confirmed.
      // GROWTH-P0-1 §10: accepted-by-provider; fired identically for the
      // neutral pending path so account existence is never revealed.
      analytics.track("signup_completed");
      if (data.session) {
        goToValidatedTarget(); // dev/config without confirmation: converge now
        return;
      }
      enterVerificationPending();
    } catch {
      fail("network_unavailable");
    } finally {
      consumeCaptcha();
    }
  }

  function enterVerificationPending(): void {
    analytics.track("verification_required");
    setMode("verification-pending");
    setBusyAction(null);
    if (typeof window !== "undefined") {
      const url = new URL(window.location.href);
      url.searchParams.set("mode", "verification-pending");
      window.history.replaceState(null, "", url.toString());
    }
  }

  // --------------------------------------------------------- forgot password
  async function runForgotPassword(): Promise<void> {
    const supabase = createSupabaseBrowserClient();
    if (!supabase) return fail("generic_auth_error");
    const requestCaptcha = captchaForRequest();
    if (requestCaptcha === null) return;
    try {
      const { error } = await supabase.auth.resetPasswordForEmail(
        normalizeEmail(email),
        {
          redirectTo: callbackUrl("recovery", next, recoveryEmailLocale()),
          ...(requestCaptcha ? { captchaToken: requestCaptcha } : {}),
        },
      );
      // §10: always neutral — never disclose whether the email exists.
      setNeutralNotice(t("resetSent"));
      setBusyAction(null);
      void error;
    } catch (caught) {
      // normalize the failure class (rate limit / network / delivery) without
      // leaking provider internals; the visible outcome stays neutral.
      const category = normalizeSupabaseAuthError(caught);
      if (category === "rate_limited") setNeutralNotice(t("rateLimitedWait"));
      else setNeutralNotice(t("resetSent"));
      setBusyAction(null);
    } finally {
      consumeCaptcha();
    }
  }

  // ------------------------------------------------------ verification resend
  async function runResendVerification(): Promise<void> {
    const supabase = createSupabaseBrowserClient();
    if (!supabase) return fail("generic_auth_error");
    const requestCaptcha = captchaForRequest();
    if (requestCaptcha === null) return;
    try {
      await supabase.auth.resend({
        type: "signup",
        email: normalizeEmail(email),
        options: {
          emailRedirectTo: callbackUrl("signup", next),
          ...(requestCaptcha ? { captchaToken: requestCaptcha } : {}),
        },
      });
    } catch {
      // neutral: the resend outcome never discloses account existence
    } finally {
      consumeCaptcha();
    }
    setNeutralNotice(t("verificationResent"));
    setBusyAction(null);
  }

  // ------------------------------------------------------------- mock branch
  function submitMockSignIn(): void {
    try {
      createLocalSession(email);
      // AUTH-P0-3: the mock session drives the provider via storage; the
      // login navigation happens immediately (local mock needs no events).
      router.push(safeAuthRedirect(next, FALLBACK_NEXT));
    } catch {
      setErrorCategory("generic_auth_error");
    }
  }

  const categoryCopy = (category: AuthErrorCategory): string => {
    switch (category) {
      case "invalid_credentials": return t("errInvalidCredentials");
      case "verification_required": return t("errVerificationRequired");
      case "link_expired": return t("errLinkExpired");
      case "rate_limited": return t("errRateLimited");
      case "email_send_failed": return t("errEmailSendFailed");
      case "password_too_weak": return t("errPasswordTooWeak");
      case "network_unavailable": return t("errNetworkUnavailable");
      case "captcha_failed": return t("errCaptchaFailed");
      default: return t("errGenericAuth");
    }
  };

  const titles: Record<AuthPageMode, string> = {
    signin: t("signInTitle"),
    signup: t("signUpTitle"),
    "forgot-password": t("forgotTitle"),
    "verification-pending": t("verificationPendingTitle"),
  };

  const emailField = (
    <div>
      <label className={styles.srOnly} htmlFor="auth-email">{t("emailLabel")}</label>
      <input
        id="auth-email"
        className={styles.settingsInput}
        type="email"
        autoComplete="email"
        placeholder={t("emailPlaceholder")}
        value={email}
        onChange={(event) => setEmail(event.target.value)}
        disabled={busyAction !== null}
      />
    </div>
  );

  const passwordField = mode === "signin" || mode === "signup" ? (
    <div>
      <label className={styles.srOnly} htmlFor="auth-password">{t("passwordLabel")}</label>
      <input
        id="auth-password"
        className={styles.settingsInput}
        type="password"
        autoComplete={mode === "signup" ? "new-password" : "current-password"}
        placeholder={t("passwordPlaceholder")}
        value={password}
        onChange={(event) => setPassword(event.target.value)}
        disabled={busyAction !== null}
      />
    </div>
  ) : null;

  const submitForMode: Partial<Record<AuthPageMode, () => Promise<void>>> = {
    signin: runSignIn,
    signup: runSignUp,
    "forgot-password": runForgotPassword,
  };

  const submitLabel: Partial<Record<AuthPageMode, string>> = {
    signin: t("signInCta"),
    signup: t("signUpCta"),
    "forgot-password": t("forgotCta"),
  };

  return (
    <main className={styles.loginPage}>
      <section className={styles.loginCard}>
        <p className={styles.eyebrow}>{productDisplayName()}</p>
        <h1>{titles[mode]}</h1>

        {errorCategory ? (
          <p className={styles.fieldError} role="alert">{categoryCopy(errorCategory)}</p>
        ) : null}
        {neutralNotice ? (
          <p className={styles.notice} role="status">{neutralNotice}</p>
        ) : null}
        {captchaMisconfigured ? (
          <p className={styles.fieldError} role="alert">{t("captchaConfigError")}</p>
        ) : null}

        {mockMode ? (
          <form
            onSubmit={(event) => {
              event.preventDefault();
              submitMockSignIn();
            }}
          >
            <p className={styles.notice}>{t("mockNotice")}</p>
            {emailField}
            <button className={styles.primaryButton} type="submit">
              {t("mockSignInCta")}
            </button>
          </form>
        ) : mode === "verification-pending" ? (
          <div>
            <p className={styles.notice}>{t("verificationPendingBody")}</p>
            {captchaRequired && captcha.required ? (
              <TurnstileChallenge
                siteKey={captcha.siteKey}
                resetSignal={captchaReset}
                onToken={receiveCaptchaToken}
                onError={captchaFailed}
                label={t("captchaLabel")}
                loadingLabel={t("captchaLoading")}
              />
            ) : null}
            <button
              className={styles.primaryButton}
              type="button"
              disabled={busyAction !== null}
              onClick={() => withGuard("resend", runResendVerification)()}
            >
              {busyAction === "resend" ? t("busy") : t("resendVerification")}
            </button>
            <p className={styles.notice}>
              <button type="button" className={styles.linkLike} onClick={() => setMode("signin")}>
                {t("backToSignIn")}
              </button>
            </p>
          </div>
        ) : (
          <form
            onSubmit={(event) => {
              event.preventDefault();
              const run = submitForMode[mode];
              if (run) withGuard(mode, run)();
            }}
          >
            {mode === "signup" ? (
              <p className={styles.notice}>{betaStatus?.enabled && !betaStatus.signup_enabled ? t("publicBetaFull") : t("verificationNotice")}</p>
            ) : null}
            {emailField}
            {passwordField}
            {captchaRequired && captcha.required ? (
              <TurnstileChallenge
                siteKey={captcha.siteKey}
                resetSignal={captchaReset}
                onToken={receiveCaptchaToken}
                onError={captchaFailed}
                label={t("captchaLabel")}
                loadingLabel={t("captchaLoading")}
              />
            ) : null}
            <button className={styles.primaryButton} type="submit" disabled={busyAction !== null || captchaMisconfigured || (mode === "signup" && betaStatus?.enabled === true && !betaStatus.signup_enabled)}>
              {busyAction === mode ? t("busy") : submitLabel[mode]}
            </button>
            <p className={styles.notice}>
              {mode !== "forgot-password" ? (
                <>
                  <button type="button" className={styles.linkLike} onClick={() => setMode("forgot-password")}>
                    {t("forgotLink")}
                  </button>
                  {" · "}
                </>
              ) : null}
              {mode !== "signin" ? (
                <button type="button" className={styles.linkLike} onClick={() => setMode("signin")}>
                  {t("backToSignIn")}
                </button>
              ) : (
                <button type="button" className={styles.linkLike} onClick={() => setMode("signup")}>
                  {t("switchToSignUp")}
                </button>
              )}
            </p>
          </form>
        )}
      </section>
      {/* PUBLIC-SURFACE-01-R1: theme control without requiring sign-in. */}
      <div className={styles.authThemeRow}>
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
      {/* PROD-P0-01/02: discoverable legal + support links adjacent to the
          signup surface. Links only — no consent checkbox, no new sections. */}
      <p className={styles.notice} data-testid="auth-legal-links">
        <Link className={styles.linkLike} href="/privacy">{legalNav("privacyNav")}</Link>
        {" · "}
        <Link className={styles.linkLike} href="/terms">{legalNav("termsNav")}</Link>
        {supportMailto() ? (
          <>
            {" · "}
            <a className={styles.linkLike} href={supportMailto() ?? "#"}>{legalNav("supportHeading")}</a>
          </>
        ) : null}
      </p>
    </main>
  );
}
