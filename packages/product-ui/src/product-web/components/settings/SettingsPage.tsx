"use client";

import Link from "next/link";
import { usePcosDemo } from "../../context/PcosDemoContext";

import { useTranslations } from "next-intl";
import { useEffect, useState } from "react";
import { pcosService } from "../../services/pcosService";
import { usePcosLocale } from "../../i18n/PcosIntlProvider";
import type { UiLocale } from "../../i18n/locale";
import { ErrorState, LoadingState } from "../ui/AsyncState";
import { clearAuthenticatedState } from "../../lib/auth/session";
import { demoIdentityDisplayLabel } from "../../lib/demo/identityLabels";
import styles from "../../PcosMvp.module.css";
import { analytics, resetAnalyticsIdentity } from "@web-analytics";
import { supportEmailAddress, supportMailto } from "../../lib/public/contact";

// PX-4A: stable destructive-confirmation token (never localized).
const DELETE_CONFIRM_TOKEN = "DELETE";

export function SettingsPage() {
  const demo = usePcosDemo();
  const demoSensitiveBlocked = demo.enabled;
  const t = useTranslations("settings");
  const td = useTranslations("demo");
  const legalNav = useTranslations("legal");
  const tc = useTranslations("common");
  const { locale, setLocale } = usePcosLocale();
  const [email, setEmail] = useState<string | null>(null);
  const [error, setError] = useState(false);
  const [busy, setBusy] = useState("");
  const [actionError, setActionError] = useState("");
  const [toast, setToast] = useState("");
  const [confirmDelete, setConfirmDelete] = useState(false);
  const [deleteText, setDeleteText] = useState("");
  // NCR-07A-R: a non-terminal paid subscription refuses durable deletion
  // (409 account.billing_cancellation_required); the UI surfaces one
  // neutral, actionable path — the EXISTING billing portal — and never
  // retries the deletion request on its own.
  const [billingPortalNeeded, setBillingPortalNeeded] = useState(false);

  const load = async () => {
    setError(false);
    try {
      const user = await pcosService.getPlatformUser();
      setEmail(user.email);
    } catch {
      setError(true);
    }
  };

  useEffect(() => {
    analytics.page("settings");
    void load();
  }, []);

  const doExport = async () => {
    if (demoSensitiveBlocked) return;
    setBusy("export");
    setActionError("");
    analytics.track("data_export_started", {});
    try {
      const blob = await pcosService.exportDataBlob();
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      // The payload is a ZIP bundle; a .json name makes it open as binary
      // mojibake in editors. Match the server's pcos-export-<date>.zip name.
      const date = new Date().toISOString().slice(0, 10);
      a.download = `pcos-export-${date}.zip`;
      a.click();
      URL.revokeObjectURL(url);
      analytics.track("data_export_completed", {});
      setToast(t("exportStartedToast"));
      setTimeout(() => setToast(""), 2500);
    } catch {
      analytics.track("data_export_failed", { error_code: "export_failed" });
      setActionError(t("exportFailed"));
    } finally {
      setBusy("");
    }
  };

  const doDeleteAccount = async () => {
    if (busy === "delete") return; // AUTH-P0-2 §16: no repeated active requests
    setBusy("delete");
    setActionError("");
    setBillingPortalNeeded(false);
    // GROWTH-P0-1 §18: the existing registered event, wired at the existing
    // deletion-intent seam (confirm pressed). No identity properties.
    analytics.track("account_deletion_started");
    try {
      const result = await pcosService.deleteAccountData();
      // completed / already-completed both count as durable success
      if (result && result.deleted === false) {
        throw Object.assign(new Error("pending"), { status: 503 });
      }
      setToast(t("deleteSuccessToast"));
      // §19: clear local auth state immediately; Supabase signOut is
      // best-effort and never gates local logout.
      await clearAuthenticatedState();
      // GROWTH-P0-1 §8: the deleted user's analytics identity must not
      // survive durable deletion; the fresh anonymous identity is used.
      await resetAnalyticsIdentity();
      window.location.href = "/";
    } catch (caught) {
      analytics.track("account_deletion_failed", { error_code: "delete_failed" });
      // AUTH-P0-3 §10: ONLY the exact scoped code enters the step-up flow.
      // A bare status === 401 must never globally log out or loop.
      const code = (caught as { code?: string }).code;
      if (code === "auth.reauthentication_required") {
        setActionError(t("reauthenticationRequired"));
        // safe validated return target straight back to the deletion
        // confirmation; the user re-authenticates and retries manually
        window.location.href = "/auth?next=/settings";
        return;
      }
      if (code === "account.billing_cancellation_required") {
        // NCR-07A-R: neutral, actionable state — cancel renewal through the
        // existing billing portal, then retry manually after the paid
        // period ends. Nothing is retried automatically and cancellation
        // is never claimed to be done here.
        setActionError(t("billingCancellationRequired"));
        setBillingPortalNeeded(true);
        setBusy("");
        return;
      }
      const retryable = (caught as { status?: number }).status === 503
        || code === "account.deletion_retryable";
      setActionError(
        retryable ? t("deleteRetryable") : t("deleteFailedLong")
      );
      setBusy("");
    }
  };

  const openBillingPortal = async () => {
    // Same governed portal flow as the account page — no second
    // cancellation mechanism is introduced here.
    if (busy === "portal") return;
    setBusy("portal");
    try {
      const result = await pcosService.createBillingPortal();
      window.location.assign(result.portal_url);
    } catch {
      // The portal itself failed; keep the neutral guidance so the user
      // can retry the portal later. No provider identifiers are shown.
      setActionError(t("billingCancellationRequired"));
    } finally {
      setBusy("");
    }
  };

  if (error) {
    // The feedback entry must not depend on getPlatformUser() succeeding —
    // compose it locally next to the existing retry state.
    return (
      <div className={styles.settingsShell}>
        <ErrorState message={tc("errorRetryHint")} onRetry={() => void load()} />
        <p className={styles.settingsHint}>
          {t("loadFailedFeedbackNote")}{" "}
          <Link className={styles.settingsInlineLink} href="/feedback" data-testid="settings-error-feedback-link">
            {t("loadFailedFeedbackLink")}
          </Link>
        </p>
      </div>
    );
  }
  if (email === null) {
    return <LoadingState label={tc("opening")} />;
  }

  return (
    <div className={styles.settingsShell}>
      <header className={styles.settingsHeader}>
        <h1 className={styles.settingsTitle}>{t("title")}</h1>
      </header>

      {actionError ? <p className={styles.settingsError} role="alert">{actionError}</p> : null}
      {toast ? <p className={styles.settingsToast} role="status">{toast}</p> : null}
      {billingPortalNeeded ? (
        <p>
          <button
            className={styles.ghostBtn}
            onClick={() => void openBillingPortal()}
            disabled={busy === "portal" || busy === "delete"}
          >
            {t("openBillingPortalCta")}
          </button>
        </p>
      ) : null}

      <section className={styles.settingsCard} aria-label={t("languageAria")}>
        <h2 className={styles.settingsSectionTitle}>{t("languageTitle")}</h2>
        <p className={styles.settingsRow}>
          <label className={styles.settingsLabel} htmlFor="ui-language">{t("languageLabel")}</label>
          <select
            id="ui-language"
            className={styles.settingsInput}
            value={locale}
            onChange={(event) => setLocale(event.target.value as UiLocale)}
          >
            <option value="en">{t("languageEnglish")}</option>
            <option value="zh-CN">{t("languageChinese")}</option>
            <option value="zh-TW">繁體中文</option>
          </select>
        </p>
        <p className={styles.settingsHint}>{t("languageHint")}</p>
      </section>

      <section className={styles.settingsCard} aria-label={legalNav("privacyTitle")}>
        <h2 className={styles.settingsSectionTitle}>{legalNav("privacyTitle")}</h2>
        <a className={styles.primaryLink} href="/privacy" target="_blank" rel="noreferrer" data-testid="settings-privacy-link">
          {legalNav("privacyTitle")}
        </a>
      </section>
      <section className={styles.settingsCard} aria-label={t("accountAria")}>
        <h2 className={styles.settingsSectionTitle}>{t("accountTitle")}</h2>
        <p className={styles.settingsRow}>
          <span className={styles.settingsLabel}>{t("emailLabel")}</span>
          {/* S6-R6 §六A: Demo mode renders the localized role label — the
              email is identity truth for auth but never display text. */}
          <span className={styles.settingsValue}>
            {demo.enabled ? (demoIdentityDisplayLabel(email, (k) => td(k)) ?? "") : email}
          </span>
        </p>
        <p className={styles.settingsHint}>{t("accountHint")}</p>
      </section>

      <section className={styles.settingsCard} aria-label={t("privacyAria")}>
        <h2 className={styles.settingsSectionTitle}>{t("privacyTitle")}</h2>
        <ul className={styles.settingsPrivacyList}>
          <li className={styles.settingsPrivacyItem}>
            {t("privacyEncrypted")}
          </li>
          <li className={styles.settingsPrivacyItem}>
            {t("privacyMinimal")}
          </li>
          <li className={styles.settingsPrivacyItem}>
            {t("privacyReuseLead")}
            <a className={styles.settingsInlineLink} href="/about-me" onClick={() => analytics.track("about_me_reuse_control_opened", {})}>{t("privacyReuseLink")}</a>
            {t("privacyReuseTrail")}
          </li>
        </ul>
      </section>

      <section className={styles.settingsCard} aria-label={t("dataAria")}>
        <h2 className={styles.settingsSectionTitle}>{t("dataTitle")}</h2>
        <p className={styles.settingsHint}>
          {t("dataHint")}
        </p>
        <div className={styles.settingsActionRow}>
          {!demoSensitiveBlocked ? (<button className={styles.primaryBtn} onClick={doExport} disabled={busy === "export"}>
            {t("exportCta")}
          </button>) : null}
        </div>
      </section>

      {/* 帮助与反馈 — in-product feedback is the primary channel; the support
          mailbox (when configured) is the low-weight backup in the SAME
          section, never a second parallel card. Unconfigured email must not
          hide the section. */}
      <section className={styles.settingsCard} aria-label={t("helpAria")}>
        <h2 className={styles.settingsSectionTitle}>{t("helpTitle")}</h2>
        <p className={styles.settingsHint}>{t("helpHint")}</p>
        <Link className={styles.primaryLink} href="/feedback" data-testid="settings-help-feedback-link">
          {t("helpEntryCta")}
        </Link>
        {supportMailto() ? (
          <p className={styles.settingsHint}>
            {t("helpEmailLead")}{" "}
            <a className={styles.settingsInlineLink} href={supportMailto() ?? "#"}>{supportEmailAddress()}</a>
          </p>
        ) : null}
      </section>

      <section className={`${styles.settingsCard} ${styles.settingsDangerCard}`} aria-label={t("dangerTitle")}>
        <h2 className={styles.settingsSectionTitle}>{t("dangerTitle")}</h2>
        <p className={styles.settingsHint}>
          {t("dangerHint")}
        </p>
        {!confirmDelete ? (
          <button
            className={styles.settingsDangerBtn}
            onClick={() => { if (!demoSensitiveBlocked) setConfirmDelete(true); }}
            disabled={busy === "delete" || demoSensitiveBlocked}
          >
            {t("dangerTitle")}
          </button>
        ) : (
          <div className={styles.settingsConfirmBox}>
            <p className={styles.settingsWarn}>{t("deleteWarn")}</p>
            <label className={styles.srOnly} htmlFor="confirm-del">{t("deleteInputLabel")}</label>
            <input
              id="confirm-del"
              className={styles.settingsInput}
              value={deleteText}
              onChange={(e) => setDeleteText(e.target.value)}
              placeholder={DELETE_CONFIRM_TOKEN}
            />
            <div className={styles.settingsActionRow}>
              <button
                className={styles.settingsDangerBtn}
                onClick={doDeleteAccount}
                disabled={busy === "delete" || deleteText.trim() !== DELETE_CONFIRM_TOKEN}
              >
                {busy === "delete" ? tc("deleting") : tc("confirmDelete")}
              </button>
              <button
                className={styles.ghostBtn}
                onClick={() => { setConfirmDelete(false); setDeleteText(""); }}
                disabled={busy === "delete"}
              >
                {tc("cancel")}
              </button>
            </div>
          </div>
        )}
      </section>

      <section className={styles.settingsCard} aria-label={t("privacyNoteAria")}>
        <h2 className={styles.settingsSectionTitle}>{t("privacyNoteTitle")}</h2>
        <p className={styles.settingsHint}>
          {t("privacyNoteHint")}
        </p>
      </section>
    </div>
  );
}
