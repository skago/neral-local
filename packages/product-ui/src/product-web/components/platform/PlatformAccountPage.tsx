"use client";

import { usePcosDemo } from "../../context/PcosDemoContext";

import { useCallback, useEffect, useRef, useState } from "react";
import { useTranslations } from "next-intl";
import { analytics } from "@web-analytics";
import { pcosService } from "../../services/pcosService";
import type { CommercialAllowance, CommercialAllowances, PlatformPlan, PlatformSubscription, PlatformUsage, PlatformUser, PlatformWorkspace } from "../../types";
import { getAccessToken } from "../../lib/auth/session";
import { usePcosLocale } from "../../i18n/PcosIntlProvider";
import { resolveUiLocale } from "../../i18n/locale";
import {
  consumePendingReturnMarker,
  clearPendingReturnMarker,
  normalizeCheckoutErrorCode,
  normalizeProvider,
  storePendingReturnMarker,
} from "../../lib/analytics/commercialFunnel";
import { EmptyState, ErrorState, LoadingState } from "../ui/AsyncState";
import styles from "../../PcosMvp.module.css";

type AccountState = {
  user: PlatformUser; workspace: PlatformWorkspace; plans: PlatformPlan[];
  subscription: PlatformSubscription; allowances: CommercialAllowances; recent: PlatformUsage | null;
};

export function PlatformAccountPage() {
  const demo = usePcosDemo();
  const demoT = useTranslations("demo");
  const demoSensitiveBlocked = demo.enabled;
  const t = useTranslations("settings");
  const { locale: uiLocale } = usePcosLocale();
  const [state, setState] = useState<AccountState | null>(null);
  const [error, setError] = useState("");
  const [action, setAction] = useState("");
  const [editing, setEditing] = useState<"profile" | "workspace" | null>(null);
  const [profileForm, setProfileForm] = useState({ display_name: "", locale: "en", timezone: "UTC" });
  const [workspaceForm, setWorkspaceForm] = useState({ name: "", default_locale: "en", default_currency: "USD" });
  // Per-mount emission guards: rerenders never re-emit an exposure, and
  // Strict Mode double-mounts cannot double-fire checkout_returned (the
  // marker is deleted during consumption).
  const emittedRef = useRef({ planGrid: false, quotaExhausted: false, returned: false });

  useEffect(() => {
    // The first authenticated request bootstraps a personal workspace. Keep it
    // ahead of the parallel reads so a brand-new identity cannot race itself.
    void pcosService.getPlatformUser().then(async (user) => {
      const [workspace, plans, subscription, allowances, usage] = await Promise.all([
        pcosService.getPlatformWorkspace(),
        pcosService.listPlatformPlans(),
        pcosService.getPlatformSubscription(),
        pcosService.getCommercialAllowances(),
        pcosService.getPlatformRecentUsage(),
      ]);
      setState({ user, workspace, plans, subscription, allowances, recent: usage.recent });
      setProfileForm({ display_name: user.display_name, locale: user.locale, timezone: user.timezone });
      setWorkspaceForm({ name: workspace.name, default_locale: workspace.default_locale, default_currency: workspace.default_currency });
    }).catch((caught) => setError(caught instanceof Error ? caught.message : "Could not load account"));
  }, []);

  // PB-01E-2B §二: offer exposures — once per mount per surface, only after
  // account/allowance data has loaded, only for a Free user with an
  // actionable Pro CTA actually rendered. Plain rerenders never re-emit;
  // plan-grid and quota-exhausted are two real surfaces and may both emit.
  // (Lives BEFORE the early returns so hook order stays stable.)
  useEffect(() => {
    if (!state) return;
    if (!state.allowances.billing_enabled) return;
    const isFree = state.allowances.effective_plan === "free";
    const proPlan = state.plans.find(
      (plan) => plan.key === "pro" && plan.is_active && plan.key !== state.subscription.plan_key,
    );
    if (!isFree || !proPlan) return;
    if (!emittedRef.current.planGrid) {
      emittedRef.current.planGrid = true;
      analytics.track("pro_offer_viewed", {
        surface: "account_plan_grid",
        ui_locale: uiLocale,
        current_plan: "free",
        offered_plan: "pro",
      });
    }
    const cards = [
      state.allowances.allowances.thinking_credits,
      state.allowances.allowances.pattern_discovery,
    ];
    const freeExhausted = cards.some(
      (data) => data.plan_tier === "free" && data.remaining === 0,
    );
    if (freeExhausted && !emittedRef.current.quotaExhausted) {
      emittedRef.current.quotaExhausted = true;
      analytics.track("pro_offer_viewed", {
        surface: "account_quota_exhausted",
        ui_locale: uiLocale,
        current_plan: "free",
        offered_plan: "pro",
      });
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [state]);

  // PB-01E-2B §四: consume the pending-return marker on mount (once per
  // mount; consumption deletes it first). Nothing here infers payment state —
  // return_state is always returned_unknown.
  useEffect(() => {
    if (emittedRef.current.returned) return;
    emittedRef.current.returned = true;
    const marker = consumePendingReturnMarker();
    if (!marker) return;
    analytics.track("checkout_returned", {
      // The locale provider intentionally hydrates from English. Resolve the
      // persisted/browser preference here so an immediate return event is not
      // mislabeled before the provider's first client effect completes.
      ui_locale: resolveUiLocale(),
      offered_plan: "pro",
      provider: marker.provider,
      return_state: "returned_unknown",
    });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const exportData = async () => {
    // S4-R4B §sensitive: the export endpoint is blocked while Demo mode is
    // enabled (synthetic data only) — the UI never attempts the request;
    // the client-side sensitive-path guard remains as defense in depth.
    if (demoSensitiveBlocked) return;
    setAction("export"); setError("");
    try {
      const blob = await pcosService.exportDataBlob();
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `pcos-export-${new Date().toISOString().slice(0, 10)}.zip`;
      a.click();
      URL.revokeObjectURL(url);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Export failed");
    } finally {
      setAction("");
    }
  }

  // PB-01E-2B §三: strict commercial-funnel ordering on checkout.
  // 1. pro_upgrade_selected BEFORE the API request;
  // 2. createBillingCheckout;
  // 3. success ONLY on 2xx semantics + non-empty checkout_url;
  // 4a. write the pending-return marker (creem/mock only);
  // 4b. await trackBeforeNavigation("checkout_created") — failures/250ms cap
  //     never block navigation;
  // 4c. navigate. stripe/unknown providers skip marker+event but still
  //     navigate to a legitimate URL. Failures emit checkout_create_failed
  //     with the normalized enum code and do NOT navigate.
  const startCheckout = async (
    surface: "account_plan_grid" | "account_quota_exhausted",
    plan: PlatformPlan,
    billingPeriod: "monthly",
  ) => {
    // S4-R4B-R1 §二: function-ENTRY fail-closed — Demo mode can never reach
    // the checkout service, regardless of which handler invoked it.
    if (demoSensitiveBlocked || !state?.allowances.billing_enabled) return;
    if (plan.key !== "pro" || state?.allowances.effective_plan !== "free") return;
    const actionKey = `${plan.key}-${billingPeriod}`;
    setAction(actionKey); setError("");
    analytics.track("pro_upgrade_selected", {
      surface,
      ui_locale: uiLocale,
      offered_plan: "pro",
    });
    let checkoutUrl: string;
    let provider: ReturnType<typeof normalizeProvider>;
    try {
      const result = await pcosService.createBillingCheckout(
        plan.key, billingPeriod
      );
      if (typeof result.checkout_url !== "string" || !result.checkout_url.trim()) {
        throw new Error("Checkout URL missing");
      }
      checkoutUrl = result.checkout_url.trim();
      provider = normalizeProvider(result.provider);
    } catch (caught) {
      analytics.track("checkout_create_failed", {
        surface,
        ui_locale: uiLocale,
        offered_plan: "pro",
        error_code: normalizeCheckoutErrorCode(caught),
      });
      setError(caught instanceof Error ? caught.message : "Checkout could not be started");
      setAction("");
      return;
    }

    if (provider) {
      storePendingReturnMarker(provider);
      try {
        // Contract §7.2: analytics failure/timeout/blocking must NEVER
        // prevent navigation — so the handoff gets its own guard and a
        // rejection here still falls through to location.assign below.
        await analytics.trackBeforeNavigation("checkout_created", {
          surface,
          ui_locale: uiLocale,
          offered_plan: "pro",
          provider,
        });
      } catch {
        /* analytics unavailable — navigate anyway */
      }
    }

    try {
      window.location.assign(checkoutUrl);
    } catch {
      // Checkout creation already succeeded, so this is not a creation
      // failure. Remove the return marker and report only a local navigation
      // problem; never emit a contradictory checkout_create_failed event.
      clearPendingReturnMarker();
      setError("Checkout was created, but the payment page could not be opened");
      setAction("");
    }
  };

  // Preserve the existing non-Pro plan action without polluting the governed
  // Pro funnel. This path is intentionally outside PB-01E metrics.
  const openNonProCheckout = async (plan: PlatformPlan, billingPeriod: "monthly") => {
    // S4-R4B-R1 §二: function-ENTRY fail-closed under Demo.
    if (demoSensitiveBlocked) return;
    const actionKey = `${plan.key}-${billingPeriod}`;
    setAction(actionKey); setError("");
    try {
      const result = await pcosService.createBillingCheckout(plan.key, billingPeriod);
      if (typeof result.checkout_url !== "string" || !result.checkout_url.trim()) {
        throw new Error("Checkout URL missing");
      }
      window.location.assign(result.checkout_url.trim());
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Checkout could not be started");
      setAction("");
    }
  };

  async function openPortal() {
    // S4-R4B-R1 §二: function-ENTRY fail-closed under Demo.
    if (demoSensitiveBlocked) return;
    setAction("portal"); setError("");
    try {
      const result = await pcosService.createBillingPortal();
      window.location.assign(result.portal_url);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Billing portal could not be opened");
      setAction("");
    }
  }

  async function saveProfile(event: React.FormEvent) {
    event.preventDefault(); setAction("profile"); setError("");
    try {
      const user = await pcosService.updatePlatformUser(profileForm);
      setState((current) => current ? { ...current, user } : current);
      setEditing(null);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Profile could not be saved");
    } finally { setAction(""); }
  }

  async function saveWorkspace(event: React.FormEvent) {
    event.preventDefault(); setAction("workspace"); setError("");
    try {
      const workspace = await pcosService.updatePlatformWorkspace(workspaceForm);
      setState((current) => current ? { ...current, workspace } : current);
      setEditing(null);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Workspace could not be saved");
    } finally { setAction(""); }
  }

  if (error && !state) return <ErrorState message={error} />;
  if (!state) return <LoadingState label="Loading account and billing…" />;
  const billingEnabled = state.allowances.billing_enabled;
  const selectablePlans = state.plans.filter(
    (plan) => plan.is_active && (billingEnabled || plan.key === state.subscription.plan_key),
  );
  const showBillingPortal = billingEnabled || state.subscription.plan_key !== "free";
  const allowanceCards: Array<{ key: string; data: CommercialAllowance }> = [
    { key: "thinking", data: state.allowances.allowances.thinking_credits },
    { key: "pattern", data: state.allowances.allowances.pattern_discovery },
  ];
  const percentFor = (data: CommercialAllowance) =>
    data.limit ? Math.min(100, Math.round(100 * data.used / data.limit)) : 0;

  return <div className={styles.platformAccount}>
    <header className={styles.pageHeader}><div><p className={styles.eyebrow}>{t("pageEyebrow")}</p><h1>{t("platformTitle")}</h1><p>{t("platformIntro")}</p></div></header>
    {error ? <p className={styles.errorBanner} role="alert">{error}</p> : null}

    <section className={styles.platformAccountGrid}>
      <article className={styles.adminPanel}>
        <div className={styles.adminPanelHeader}><div><p className={styles.eyebrow}>{t("accountInfo")}</p><h2>{state.user.display_name}</h2></div><button onClick={() => setEditing(editing === "profile" ? null : "profile")}>{editing === "profile" ? t("cancelEdit") : t("edit")}</button></div>
        {editing === "profile" ? <form className={styles.platformSettingsForm} onSubmit={saveProfile}>
          <label>{t("displayName")}<input aria-label={t("displayName")} required value={profileForm.display_name} onChange={(event) => setProfileForm((current) => ({ ...current, display_name: event.target.value }))}/></label>
          <label>{t("languageLabel")}<input aria-label={t("languageLabel")} required value={profileForm.locale} onChange={(event) => setProfileForm((current) => ({ ...current, locale: event.target.value }))}/></label>
          <label>{t("timezoneLabel")}<input aria-label={t("timezoneLabel")} required value={profileForm.timezone} onChange={(event) => setProfileForm((current) => ({ ...current, timezone: event.target.value }))}/></label>
          <button className={styles.primaryButton} disabled={action === "profile"} type="submit">{action === "profile" ? t("saving") : t("saveProfile")}</button>
        </form> : <dl className={styles.platformDetails}><dt>{t("emailLabel")}</dt><dd>{state.user.email}</dd><dt>{t("languageLabel")}</dt><dd>{state.user.locale}</dd><dt>{t("timezoneLabel")}</dt><dd>{state.user.timezone}</dd><dt>{t("accountType")}</dt><dd>{t("authenticatedUser")}</dd></dl>}
      </article>
      <article className={styles.adminPanel}>
        <div className={styles.adminPanelHeader}><div><p className={styles.eyebrow}>{t("workspaceSettings")}</p><h2>{state.workspace.name}</h2></div><button onClick={() => setEditing(editing === "workspace" ? null : "workspace")}>{editing === "workspace" ? t("cancelEdit") : t("edit")}</button></div>
        {editing === "workspace" ? <form className={styles.platformSettingsForm} onSubmit={saveWorkspace}>
          <label>{t("personalSpaceName")}<input aria-label={t("personalSpaceName")} required value={workspaceForm.name} onChange={(event) => setWorkspaceForm((current) => ({ ...current, name: event.target.value }))}/></label>
          <label>{t("defaultLocale")}<input aria-label={t("defaultLocale")} required value={workspaceForm.default_locale} onChange={(event) => setWorkspaceForm((current) => ({ ...current, default_locale: event.target.value }))}/></label>
          <label>{t("currency")}<input aria-label={t("currency")} required maxLength={3} value={workspaceForm.default_currency} onChange={(event) => setWorkspaceForm((current) => ({ ...current, default_currency: event.target.value.toUpperCase() }))}/></label>
          <button className={styles.primaryButton} disabled={action === "workspace"} type="submit">{action === "workspace" ? t("saving") : t("saveSettings")}</button>
        </form> : <dl className={styles.platformDetails}><dt>{t("defaultLocale")}</dt><dd>{state.workspace.default_locale}</dd><dt>{t("defaultCurrency")}</dt><dd>{state.workspace.default_currency}</dd></dl>}
      </article>
    </section>

    <section className={styles.adminPanel}>
      <div className={styles.adminPanelHeader}><div><p className={styles.eyebrow}>{t("currentPlan")}</p><h2>{state.subscription.plan_name}</h2><p>{t("statusProvider", { status: state.subscription.status, provider: state.subscription.provider })}</p></div>
        {showBillingPortal ? (demoSensitiveBlocked ? <span>{demoT("sensitiveBlocked")}</span> : <button disabled={action === "portal"} onClick={() => void openPortal()}>{action === "portal" ? t("opening") : t("manageBilling")}</button>) : null}
      </div>
      {!billingEnabled ? <p className={styles.help}>{t("publicBetaNote")}</p> : null}
      <div className={styles.quotaSummary}>
        <p className={styles.eyebrow}>{t("allowancesTitle")}</p>
        {allowanceCards.map(({ key, data }) => {
          const percent = percentFor(data);
          const exhausted = data.remaining === 0;
          const pro = data.plan_tier === "pro";
          const allowanceLabel = data.key === "thinking_credits"
            ? t("thinkingCreditsLabel")
            : data.key === "pattern_discovery"
              ? t("patternDiscoveriesLabel")
              : data.label;
          return (
            <div key={key} data-testid={`allowance-${data.key}`}>
              <span>{allowanceLabel}</span>
              <strong>{t("allowanceUsedOf", { used: data.used, limit: data.limit })}</strong>
              <div className={styles.quotaTrack} role="progressbar" aria-valuenow={percent} aria-valuemin={0} aria-valuemax={100} aria-label={allowanceLabel}>
                <i style={{ width: `${percent}%` }} />
              </div>
              {exhausted ? (
                pro ? (
                  <p>{t("exhaustedProHint", { name: allowanceLabel })}</p>
                ) : (
                  <>
                    <p>{t(billingEnabled ? "exhaustedFreeHint" : "exhaustedBetaHint", { name: allowanceLabel })}</p>
                    {/* PB-01E-2B: real, actionable upgrade CTA for the
                        exhausted Free allowance — same checkout method, with
                        surface=account_quota_exhausted. */}
                    {billingEnabled && state.allowances.effective_plan === "free"
                    && selectablePlans.some((plan) => plan.key === "pro") ? (
                      <button
                        className={styles.primaryButton}
                        disabled={Boolean(action) || demoSensitiveBlocked}
                        onClick={() => {
                          const proPlan = selectablePlans.find((plan) => plan.key === "pro");
                          if (demoSensitiveBlocked) return;
                          if (proPlan) void startCheckout("account_quota_exhausted", proPlan, "monthly");
                        }}
                      >
                        {action === `pro-monthly` ? t("openingUpgrade") : demoSensitiveBlocked ? demoT("sensitiveBlocked") : t("upgradeToPro")}
                      </button>
                    ) : null}
                  </>
                )
              ) : (
                <p>{t("allowanceRemaining", { count: data.remaining })}</p>
              )}
            </div>
          );
        })}
        <p className={styles.help}>{t("allowanceResets")}</p>
      </div>
      {state.recent ? <p className={styles.help}>{t("recentUsage", { model: state.recent.model ?? t("unknownModel"), date: new Date(state.recent.created_at).toLocaleString(uiLocale), cost: state.recent.cost_usd == null ? t("costUnavailable") : `$${state.recent.cost_usd.toFixed(4)}` })}</p> : <p className={styles.help}>{t("noMeteredUsage")}</p>}
    </section>

    <section className={styles.adminPanel}>
      <p className={styles.eyebrow}>{t("plansEyebrow")}</p><h2>{billingEnabled ? t("choosePlan") : t("publicBetaPlanTitle")}</h2>
      {!selectablePlans.length ? <EmptyState title={t("noPlansTitle")} detail={t("noPlansDetail")} /> :
        <div className={styles.planGrid}>{selectablePlans.map((plan) => {
            const period = "monthly" as const;
            const current = plan.key === state.subscription.plan_key;
            const actionKey = `${plan.key}-${period}`;
            const price = plan.monthly_price;
            const description = plan.key === "free"
              ? t("freePlanDescription")
              : plan.key === "pro"
                ? t("proPlanDescription")
                : plan.description;
            return <article className={current ? styles.currentPlan : ""} key={actionKey}>
              <div>
                <span className={styles.statusPill}>{current ? t("currentLabel") : plan.key}</span>
                <h3>{plan.name}</h3>
                <p>{description}</p>
              </div>
              <p className={styles.planPrice}><strong>${price.toFixed(2)}</strong><span>{t("perMonth")}</span></p>
              <button
                className={current ? "" : styles.primaryButton}
                disabled={current || Boolean(action) || demoSensitiveBlocked}
                onClick={() => {
                  if (demoSensitiveBlocked) return;
                  if (plan.key === "pro" && state.allowances.effective_plan === "free") {
                    void startCheckout("account_plan_grid", plan, period);
                  } else {
                    void openNonProCheckout(plan, period);
                  }
                }}
              >
                {current ? t("currentPlanCta") : action === actionKey ? t("opening") : demoSensitiveBlocked ? demoT("sensitiveBlocked") : t("choosePlanCta", { name: plan.name })}
              </button>
            </article>;
        })}</div>}
      <p className={styles.help}>{billingEnabled ? t("monthlyOnlyHint") : t("publicBetaPlanHint")}</p>
    </section>

    <section className={styles.adminPanel}>
      <p className={styles.eyebrow}>{t("securityEyebrow")}</p><h2>{t("securityTitle")}</h2>
      <p>{t("securityBody")}</p>
    </section>
    <div className={styles.card} aria-label={t("dataControlAria")} data-testid="data-control">
      <p className={styles.eyebrow}>{t("dataControlTitle")}</p>
      <div className={styles.buttonRow}>
        {demoSensitiveBlocked
          ? <span>{demoT("sensitiveBlocked")}</span>
          : <button className={styles.secondaryButton} type="button" disabled={action === "export"} onClick={() => { void exportData(); }} data-testid="export-data">{t("exportCta")}</button>}
      </div>
      <p className={styles.help}>{t("exportNote")}</p>
    </div>
  </div>;
}
