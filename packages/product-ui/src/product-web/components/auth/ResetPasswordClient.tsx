"use client";

/**
 * AUTH-P0-4 §11 — canonical password-reset completion.
 *
 * Requires a valid Supabase recovery session (established by the
 * /auth/callback exchange with flow=recovery). Missing/expired recovery →
 * safe invalid-link UX with a path back to Forgot Password. Provider
 * password policy stays authoritative: provider rejections normalize to
 * stable, actionable categories. After a successful reset the user signs in FRESH with
 * the new password: local authenticated state is cleared, ordinary
 * local-scope logout runs, and the browser lands on the canonical sign-in.
 * Global device/session revocation remains out of scope.
 */

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { useTranslations } from "next-intl";
import { createSupabaseBrowserClient } from "../../../../../platform/runtime/web/lib/supabase";
import { logoutLocal } from "../../lib/auth/session";
import {
  normalizeSupabaseAuthError,
  type AuthErrorCategory,
} from "../../lib/auth/authErrors";
// PUBLIC-SURFACE-01-R1: theme control reachable before sign-in.
import { ThemeToggle } from "../../../../../platform/runtime/web/components/ui/ThemeToggle";
import styles from "../../PcosMvp.module.css";
import { productDisplayName } from "@web-ui/branding";

type ResetState = "checking" | "ready" | "invalid" | "success";
type ResetErrorCategory = AuthErrorCategory | "password_mismatch";

export function ResetPasswordClient() {
  const t = useTranslations("authPage");
  const themeT = useTranslations("shell");
  const router = useRouter();
  const [state, setState] = useState<ResetState>("checking");
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [errorCategory, setErrorCategory] = useState<ResetErrorCategory | null>(null);

  useEffect(() => {
    let active = true;
    const supabase = createSupabaseBrowserClient();
    if (!supabase) {
      setState("invalid");
      return () => { active = false; };
    }
    supabase.auth
      .getSession()
      .then(({ data }: { data: { session: unknown } }) => {
        if (!active) return;
        // a recovery (or any fresh) session must exist to authorize the
        // password update; nothing here bootstraps an account
        setState(data.session ? "ready" : "invalid");
      })
      .catch(() => {
        if (active) setState("invalid");
      });
    return () => { active = false; };
  }, []);

  async function submitReset(): Promise<void> {
    if (password !== confirmPassword) {
      setErrorCategory("password_mismatch");
      return;
    }
    const supabase = createSupabaseBrowserClient();
    if (!supabase) return;
    setBusy(true);
    setErrorCategory(null);
    try {
      const { error } = await supabase.auth.updateUser({ password });
      if (error) {
        const category = normalizeSupabaseAuthError(error);
        if (category === "link_expired") {
          setState("invalid");
          setBusy(false);
          return;
        }
        setErrorCategory(category);
        setBusy(false);
        return;
      }
      // §11: success → notice → clear local authenticated state → ordinary
      // LOCAL logout → fresh sign-in with the new password. No global
      // device/session revocation here.
      setState("success");
      await logoutLocal();
      setBusy(false);
    } catch {
      setErrorCategory("network_unavailable");
      setBusy(false);
    }
  }

  function resetErrorCopy(category: ResetErrorCategory): string {
    switch (category) {
      case "password_mismatch": return t("errPasswordMismatch");
      case "password_reused": return t("errPasswordReused");
      case "password_too_weak": return t("errPasswordTooWeak");
      case "rate_limited": return t("errRateLimited");
      case "network_unavailable": return t("errNetworkUnavailable");
      default: return t("errGenericAuth");
    }
  }

  if (state === "checking") {
    return (
      <main className={styles.loginPage}>
        <section className={styles.loginCard}>
          <p className={styles.eyebrow}>{productDisplayName()}</p>
          <h1>{t("resetTitle")}</h1>
          <p className={styles.notice}>{t("callbackWorkingBody")}</p>
        </section>
      </main>
    );
  }

  if (state === "invalid") {
    return (
      <main className={styles.loginPage}>
        <section className={styles.loginCard}>
          <p className={styles.eyebrow}>{productDisplayName()}</p>
          <h1>{t("invalidLinkTitle")}</h1>
          <p className={styles.notice}>{t("invalidLinkBody")}</p>
          <a className={styles.primaryLink} href="/auth?mode=forgot-password">
            {t("requestNewLink")}
          </a>
        </section>
      </main>
    );
  }

  if (state === "success") {
    return (
      <main className={styles.loginPage}>
        <section className={styles.loginCard}>
          <p className={styles.eyebrow}>{productDisplayName()}</p>
          <h1>{t("resetSuccessTitle")}</h1>
          <p className={styles.notice}>{t("resetSuccessBody")}</p>
          <a className={styles.primaryLink} href="/auth">{t("resetBackToSignIn")}</a>
        </section>
      </main>
    );
  }

  return (
    <main className={styles.loginPage}>
      <section className={styles.loginCard}>
        <p className={styles.eyebrow}>{productDisplayName()}</p>
        <h1>{t("resetTitle")}</h1>
        {errorCategory ? (
          <p className={styles.fieldError} role="alert">
            {resetErrorCopy(errorCategory)}
          </p>
        ) : null}
        <form
          onSubmit={(event) => {
            event.preventDefault();
            void submitReset();
          }}
        >
          <label className={styles.srOnly} htmlFor="new-password">{t("newPasswordLabel")}</label>
          <input
            id="new-password"
            className={styles.settingsInput}
            type="password"
            autoComplete="new-password"
            placeholder={t("newPasswordPlaceholder")}
            value={password}
            onChange={(event) => {
              setPassword(event.target.value);
              setErrorCategory(null);
            }}
            disabled={busy}
            required
          />
          <label className={styles.srOnly} htmlFor="confirm-password">
            {t("confirmPasswordLabel")}
          </label>
          <input
            id="confirm-password"
            className={styles.settingsInput}
            type="password"
            autoComplete="new-password"
            placeholder={t("confirmPasswordPlaceholder")}
            value={confirmPassword}
            onChange={(event) => {
              setConfirmPassword(event.target.value);
              setErrorCategory(null);
            }}
            disabled={busy}
            required
          />
          <button
            className={styles.primaryButton}
            type="submit"
            disabled={busy || !password || !confirmPassword}
          >
            {busy ? t("busy") : t("resetCta")}
          </button>
        </form>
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
    </main>
  );
}
