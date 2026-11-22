"use client";

/**
 * AUTH-P0-4 §8 — the ONE canonical auth callback (product-owned).
 *
 * Supported flows: signup | magic-link | recovery. The callback parses the
 * query, validates flow/next against the shared contract, exchanges the
 * PKCE code for a session through the existing Supabase singleton, cleans
 * sensitive parameters from browser history, and routes by flow. Every
 * failure lands in one application-owned generic invalid/expired-link
 * experience — provider text, error_description, codes, tokens and PKCE
 * internals are never rendered.
 *
 * Internal PCOS bootstrap deliberately does NOT happen here: the first
 * authenticated API request after the session is established drives the
 * normal JIT identity bootstrap.
 */

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { useTranslations } from "next-intl";
import { analytics } from "@web-analytics";
import { createSupabaseBrowserClient } from "../../../../../platform/runtime/web/lib/supabase";
import { safeAuthRedirect } from "../../lib/auth/sharedRedirect";
import styles from "../../PcosMvp.module.css";
import { productDisplayName } from "@web-ui/branding";
import { usePcosLocale } from "../../i18n/PcosIntlProvider";
import { isUiLocale, type UiLocale } from "../../i18n/locale";

const FLOWS = ["signup", "magic-link", "recovery"] as const;
type Flow = (typeof FLOWS)[number];

const FALLBACK_NEXT = "/pcos";

type CallbackOutcome =
  | { kind: "working" }
  | { kind: "confirm-recovery"; tokenHash: string }
  | { kind: "invalid" };

function readParams(): {
  flow: string | null;
  next: string | null;
  code: string | null;
  tokenHash: string | null;
  type: string | null;
  mailLocale: UiLocale | null;
  hasProviderError: boolean;
} {
  const params = new URLSearchParams(window.location.search);
  const mailLocale = params.get("mail_locale");
  return {
    flow: params.get("flow"),
    next: params.get("next"),
    code: params.get("code"),
    tokenHash: params.get("token_hash"),
    type: params.get("type"),
    mailLocale: isUiLocale(mailLocale) ? mailLocale : null,
    hasProviderError: params.get("error") !== null || params.get("error_description") !== null,
  };
}

/** Remove code/token/error parameters from browser history (§8/§12). */
function cleanCallbackHistory(): void {
  const url = new URL(window.location.href);
  url.searchParams.delete("code");
  url.searchParams.delete("token_hash");
  url.searchParams.delete("type");
  url.searchParams.delete("flow");
  url.searchParams.delete("next");
  url.searchParams.delete("mail_locale");
  url.searchParams.delete("error");
  url.searchParams.delete("error_description");
  url.searchParams.delete("error_code");
  window.history.replaceState(null, "", url.pathname + url.search);
}

export function AuthCallbackClient() {
  const t = useTranslations("authPage");
  const router = useRouter();
  const { setLocale } = usePcosLocale();
  const [outcome, setOutcome] = useState<CallbackOutcome>({ kind: "working" });
  const [retryFlow, setRetryFlow] = useState<Flow>("magic-link");

  useEffect(() => {
    const params = readParams();
    const flowValue = params.flow ?? "";
    if (!(FLOWS as readonly string[]).includes(flowValue)) {
      cleanCallbackHistory();
      setOutcome({ kind: "invalid" });
      setRetryFlow("magic-link");
      return;
    }
    const flow = flowValue as Flow;
    // Only password-recovery emails carry this product-owned marker. Ignore
    // it on every other callback so a hand-edited signup URL cannot mutate
    // the user's saved UI preference.
    if (flow === "recovery" && params.mailLocale) setLocale(params.mailLocale);
    setRetryFlow(flow);
    const next = safeAuthRedirect(params.next, FALLBACK_NEXT);

    // provider redirect error (email confirmation failure, banned user, …)
    if (params.hasProviderError) {
      cleanCallbackHistory();
      setOutcome({ kind: "invalid" });
      return;
    }
    // Recovery emails use a product-owned token-hash link. Do not verify on
    // page load: mail security scanners commonly prefetch links and would
    // otherwise consume the one-time token before the user opens the email.
    // The token is removed from browser history immediately and verified only
    // after the explicit button click below. Legacy PKCE recovery links remain
    // supported by the code path that follows.
    if (
      flow === "recovery"
      && params.type === "recovery"
      && params.tokenHash?.trim()
    ) {
      const tokenHash = params.tokenHash.trim();
      cleanCallbackHistory();
      setOutcome({ kind: "confirm-recovery", tokenHash });
      return;
    }
    // PKCE: a usable code is required for every flow we exchange here
    if (!params.code || !params.code.trim()) {
      cleanCallbackHistory();
      setOutcome({ kind: "invalid" });
      return;
    }

    const supabase = createSupabaseBrowserClient();
    if (!supabase) {
      cleanCallbackHistory();
      setOutcome({ kind: "invalid" });
      return;
    }

    let active = true;
    supabase.auth
      .exchangeCodeForSession(params.code)
      .then(({ data, error }) => {
        if (!active) return;
        if (error || !data.session?.access_token) {
          cleanCallbackHistory();
          setOutcome({ kind: "invalid" });
          return;
        }
        // GROWTH-P0-1 §10: emitted only after the callback exchange
        // established the verified authentication result — never from page
        // arrival alone; no code/query/URL in the payload.
        analytics.track("email_verified");
        cleanCallbackHistory();
        const target =
          flow === "recovery" ? "/auth/reset-password" : safeAuthRedirect(next, FALLBACK_NEXT);
        router.replace(target);
      })
      .catch(() => {
        if (!active) return;
        cleanCallbackHistory();
        setOutcome({ kind: "invalid" });
      });
    return () => { active = false; };
  }, [router, setLocale]);

  function verifyRecoveryToken(tokenHash: string): void {
    const supabase = createSupabaseBrowserClient();
    if (!supabase) {
      setOutcome({ kind: "invalid" });
      return;
    }

    setOutcome({ kind: "working" });
    supabase.auth
      .verifyOtp({ token_hash: tokenHash, type: "recovery" })
      .then(({ data, error }) => {
        if (error || !data.session?.access_token) {
          setOutcome({ kind: "invalid" });
          return;
        }
        analytics.track("email_verified");
        router.replace("/auth/reset-password");
      })
      .catch(() => setOutcome({ kind: "invalid" }));
  }

  const retryTarget =
    retryFlow === "recovery" ? "/auth?mode=forgot-password" : "/auth?mode=signup";

  if (outcome.kind === "working") {
    return (
      <main className={styles.loginPage}>
        <section className={styles.loginCard}>
          <p className={styles.eyebrow}>{productDisplayName()}</p>
          <h1>{t("callbackWorkingTitle")}</h1>
          <p className={styles.notice}>{t("callbackWorkingBody")}</p>
        </section>
      </main>
    );
  }

  if (outcome.kind === "confirm-recovery") {
    return (
      <main className={styles.loginPage}>
        <section className={styles.loginCard}>
          <p className={styles.eyebrow}>{productDisplayName()}</p>
          <h1>{t("forgotTitle")}</h1>
          <button
            className={styles.primaryButton}
            type="button"
            onClick={() => verifyRecoveryToken(outcome.tokenHash)}
          >
            {t("resetTitle")}
          </button>
        </section>
      </main>
    );
  }

  return (
    <main className={styles.loginPage}>
      <section className={styles.loginCard}>
        <p className={styles.eyebrow}>{productDisplayName()}</p>
        <h1>{t("invalidLinkTitle")}</h1>
        <p className={styles.notice}>{t("invalidLinkBody")}</p>
        <a className={styles.primaryLink} href={retryTarget}>
          {t("requestNewLink")}
        </a>
      </section>
    </main>
  );
}
