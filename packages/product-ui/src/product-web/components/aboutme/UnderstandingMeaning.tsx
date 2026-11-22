"use client";

import { usePcosDemo } from "../../context/PcosDemoContext";
import type { DemoActionKind } from "../../lib/demo/allowlist";

import { useTranslations } from "next-intl";
import { useRef, useState } from "react";
import { usePcosLocale } from "../../i18n/PcosIntlProvider";
import { contentLocaleForUiLocale } from "../../i18n/locale";
import {
  aboutMeService,
  type MeaningPackagePayload,
  type MeaningView,
} from "../../services/aboutMeService";
import styles from "../../PcosMvp.module.css";
import { analytics } from "@web-analytics";

// PX-4A: feedback labels resolve from the meaning catalog; codes stay stable.
const FEEDBACK_OPTIONS = [
  { code: "meaning_too_far", labelKey: "feedbackTooFar" },
  { code: "help_context_wrong", labelKey: "feedbackContextWrong" },
  { code: "watch_out_wrong", labelKey: "feedbackWatchWrong" },
  { code: "understanding_itself_wrong", labelKey: "feedbackUnderstandingWrong" },
] as const;

const EMPTY_PACKAGE: MeaningPackagePayload = {
  core_implication: "",
  helps_when: "",
  watch_out_when: "",
  observe_next: { cue: "", reflection_question: "" },
  possible_explanation: { enabled: false, text: "", epistemic_note: "" },
};

function ExplanationBlock({ pkg }: { pkg: MeaningPackagePayload }) {
  const t = useTranslations("meaning");
  const [open, setOpen] = useState(false);
  const explanation = pkg.possible_explanation;
  if (!explanation?.enabled || !explanation.text?.trim()) return null;
  return (
    <div className={styles.meaningExplanation}>
      <button
        type="button"
        className={styles.linkBtn}
        aria-expanded={open}
        onClick={() => setOpen((v) => !v)}
      >
        {t("explanationToggle")}
      </button>
      {open ? (
        <div className={styles.meaningExplanationBody}>
          <p className={styles.meaningText}>{explanation.text}</p>
          {explanation.epistemic_note ? (
            <p className={styles.meaningNote}>{explanation.epistemic_note}</p>
          ) : null}
        </div>
      ) : null}
    </div>
  );
}

/**
 * Meaning Layer v1 — the "What might this mean for me?" panel. Strictly
 * separate from the Evidence panel ("Why does PCOS think this fits me?"):
 * Meaning answers "when is this useful", Evidence answers "why believe
 * this". Lazy: the Meaning is only fetched when the user expands this
 * panel — the About Me page load itself performs zero Meaning requests.
 *
 * When feedback says the UNDERSTANDING itself is wrong, the panel routes
 * the user into the existing Understanding review/edit flow via
 * `onReviewUnderstanding` (the feedback API never mutates the
 * Understanding — the two stay separated).
 *
 * PX-4A: only the UI FRAMING localizes — the persisted Meaning payload and
 * its zh-CN generation contract render verbatim and are untouched.
 */
export function UnderstandingMeaning({
  assetId,
  evidenceMaturity,
  ownershipState,
  onReviewUnderstanding,
}: {
  assetId: string;
  evidenceMaturity: string;
  ownershipState: string;
  onReviewUnderstanding?: () => void;
}) {
  const t = useTranslations("meaning");
  const tc = useTranslations("common");
  // PX-4B: the active UI locale selects WHICH persisted Meaning row the
  // user's explicit operations act on. The locale value is captured at call
  // time only — a UI switch alone triggers zero Meaning requests.
  const { locale: uiLocale } = usePcosLocale();
  const contentLocale = contentLocaleForUiLocale(uiLocale);
  const [view, setView] = useState<MeaningView | null>(null);
  const [loading, setLoading] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState<MeaningPackagePayload>(EMPTY_PACKAGE);
  const [confirmRegen, setConfirmRegen] = useState(false);
  const [confirmUpdate, setConfirmUpdate] = useState(false);
  const [feedbackDone, setFeedbackDone] = useState(false);
  const [routedToReview, setRoutedToReview] = useState(false);
  const [explanationAware, setExplanationAware] = useState(false);
  // B8 验收 R2：展开/生成代次——收起面板即代次+1，晚到的 GET/生成结果
  // 不再应用到 UI（不得自行重开面板）；再次主动打开走全新 GET。
  const openEpochRef = useRef(0);

  const axes = { e_level: evidenceMaturity, u_level: ownershipState };

  const trackGenerated = (result: MeaningView) => {
    analytics.track("understanding_meaning_generated", {
      status: result.status,
      e_level: evidenceMaturity,
      u_level: ownershipState,
      cache_hit: Boolean(result.cache_hit),
      explanation_present: Boolean(result.meaning?.possible_explanation?.enabled),
    });
  };

  const open = async () => {
    if (view !== null) {
      // 折叠立即生效：同步清 loading，面板不被在途请求顶回展开态；
      // 代次+1 使晚到的 GET/生成结果全部过期（完成照常，不再应用）。
      openEpochRef.current += 1;
      setView(null);
      setLoading(false);
      setError(""); // 折叠即收起：错误提示不得在 aria-expanded=false 下残留
      return;
    }
    // B8 验收 R1：挂起期间重复点击不发重复请求。
    if (loading) return;
    analytics.track("understanding_meaning_opened", axes);
    const epoch = ++openEpochRef.current;
    setLoading(true);
    setError("");
    try {
      const result = await aboutMeService.meaning(assetId, contentLocale);
      if (epoch !== openEpochRef.current) return; // 晚到：面板已收起，不再应用
      setView(result);
      // PX-3.1 one-intent interaction: the first click on
      // 「这对我意味着什么？」already expresses explicit user intent — a
      // MISSING meaning generates immediately (exactly once, via the same
      // governed generate path). STALE keeps its explicit 「更新解释」;
      // U3 never generates; fresh/other states just display.
      if (result.status === "NOT_GENERATED" && result.generation_disabled !== true) {
        await generate(false, epoch); // 一意图子调用沿用同一代次（否则 loading 永不清除）
      }
    } catch {
      if (epoch === openEpochRef.current) setError(t("openFailed"));
    } finally {
      if (epoch === openEpochRef.current) setLoading(false);
    }
  };

  const demo = usePcosDemo();
  const demoRegenerateDisabled = demo.enabled;
  const generate = async (regenerate = false, inheritedEpoch?: number) => {
    if (demo.enabled && regenerate) return; // §13.3: no scripted operation
    const epoch = inheritedEpoch ?? ++openEpochRef.current;
    setBusy(true);
    setError("");
    setConfirmRegen(false);
    analytics.track("understanding_meaning_generation_requested", {
      ...axes,
      regenerate,
    });
    if (regenerate) {
      analytics.track("understanding_meaning_regenerated", axes);
    }
    try {
      const result = await aboutMeService.generateMeaning(
        assetId,
        regenerate,
        contentLocale,
        ...(demo.enabled && !regenerate
          ? [("MEANING_GENERATE" as DemoActionKind)]
          : []),
      );
      if (result.status === "FAILED") {
        analytics.track("understanding_meaning_generation_failed", {
          error_code: result.error_code || "UNKNOWN",
          ...axes,
        });
      } else {
        trackGenerated(result);
      }
      if (epoch !== openEpochRef.current) return; // 晚到：面板已收起，不再应用
      setView(result);
    } catch {
      analytics.track("understanding_meaning_generation_failed", {
        error_code: "request_failed",
        ...axes,
      });
      if (epoch === openEpochRef.current) setError(t("generateFailed"));
    } finally {
      setBusy(false);
    }
  };

  const startEdit = () => {
    setDraft(view?.meaning ? { ...view.meaning } : EMPTY_PACKAGE);
    setEditing(true);
  };

  const saveEdit = async () => {
    setBusy(true);
    setError("");
    try {
      const result = await aboutMeService.editMeaning(assetId, draft, contentLocale);
      setView(result);
      setEditing(false);
      analytics.track("understanding_meaning_edited", axes);
    } catch {
      setError(tc("saveFailed"));
    } finally {
      setBusy(false);
    }
  };

  const sendFeedback = async (code: string) => {
    setBusy(true);
    try {
      const result = await aboutMeService.feedbackMeaning(
        assetId,
        code as (typeof FEEDBACK_OPTIONS)[number]["code"],
        contentLocale,
      );
      setFeedbackDone(code !== "understanding_itself_wrong");
      analytics.track("understanding_meaning_feedback_submitted", {
        feedback_code: code,
      });
      // SF2: the Understanding itself being wrong routes into the
      // EXISTING Understanding review/edit flow — feedback stays read-only.
      if (result?.next_action === "review_understanding") {
        setRoutedToReview(true);
        onReviewUnderstanding?.();
      }
    } catch {
      setError(t("feedbackFailed"));
    } finally {
      setBusy(false);
    }
  };

  const pkg = view?.meaning ?? null;
  const u3 = view?.generation_disabled ?? false;
  const userEdited = view?.content_origin === "user_edited";

  return (
    <div className={styles.meaningPanel}>
      <button
        type="button"
        className={styles.linkBtn}
        aria-expanded={view !== null || loading}
        aria-busy={loading}
        onClick={() => void open()}
      >
        {t("toggle")}
      </button>

      {/* B8 验收 R1：首开的挂起与失败必须立即可见——容器在 loading/error
          期间就渲染，不等成功返回；失败附重试路径。 */}
      {view !== null || loading || error ? (
        <div className={styles.meaningBody}>
          {loading && view === null ? (
            <p className={styles.meaningNote} role="status">{tc("opening")}</p>
          ) : null}
          {error ? <p className={styles.aboutActionError} role="alert">{error}</p> : null}
          {error && !loading && view === null ? (
            <button
              type="button"
              className={styles.aboutChip}
              onClick={() => void open()}
            >
              {t("retryCta")}
            </button>
          ) : null}

          {u3 ? (
            <p className={styles.meaningNote}>
              {t("u3Note")}
              {pkg ? t("u3Suffix") : ""}
            </p>
          ) : null}

          {view?.status === "NOT_GENERATED" && !u3 ? (
            busy ? (
              /* PX-3.1: the one-intent flow replaces the second-confirmation
                 step with the natural loading state */
              <p className={styles.meaningNote} role="status">{t("oneIntentLoading")}</p>
            ) : (
              <div className={styles.meaningIntro}>
                <p className={styles.meaningNote}>{t("intro")}</p>
                <button
                  type="button"
                  className={styles.primaryBtn}
                  disabled={busy}
                  onClick={() => void generate(false)}
                >
                  {busy ? t("generating") : t("generateCta")}
                </button>
              </div>
            )
          ) : null}

          {view?.status === "GENERATING" ? (
            <p className={styles.meaningNote}>{t("generatingWait")}</p>
          ) : null}

          {view?.status === "FAILED" ? (
            <div className={styles.meaningIntro}>
              <p className={styles.meaningNote}>{t("failedTitle")}</p>
              {!u3 ? (
                <button
                  type="button"
                  className={styles.aboutChip}
                  disabled={busy}
                  onClick={() => void generate(false)}
                >
                  {t("retryCta")}
                </button>
              ) : null}
            </div>
          ) : null}

          {view?.status === "STALE" ? (
            <div className={styles.meaningIntro}>
              <p className={styles.meaningStaleNote}>{t("staleHint")}</p>
              {!u3 ? (
                confirmUpdate ? (
                  <span className={styles.meaningNote}>
                    {userEdited ? t("confirmUpdateEdited") : t("confirmUpdatePlain")}
                    <button
                      type="button"
                      className={styles.aboutChipDanger}
                      disabled={busy || demoRegenerateDisabled}
                      onClick={() => void generate(true)}
                      title={demo.enabled ? t("meaningRegenerateDisabled") : undefined}
                    >
                      {t("confirmUpdateCta")}
                    </button>
                    <button
                      type="button"
                      className={styles.ghostBtn}
                      disabled={busy}
                      onClick={() => setConfirmUpdate(false)}
                    >
                      {t("declineCta")}
                    </button>
                  </span>
                ) : (
                  <button
                    type="button"
                    className={styles.aboutChip}
                    disabled={busy}
                    onClick={() => {
                      // user-edited content is never silently replaced —
                      // the overwrite confirmation opens first (cancel = zero calls)
                      if (userEdited) {
                        setConfirmUpdate(true);
                      } else {
                        void generate(true);
                      }
                    }}
                  >
                    {t("updateCta")}
                  </button>
                )
              ) : null}
            </div>
          ) : null}

          {pkg ? (
            <>
              {userEdited ? (
                <p className={styles.meaningNote}>{t("userEditedNote")}</p>
              ) : null}
              <p className={styles.meaningSectionTitle}>{t("sectionMeaning")}</p>
              <p className={styles.meaningText}>{pkg.core_implication}</p>
              <p className={styles.meaningSectionTitle}>{t("sectionHelps")}</p>
              <p className={styles.meaningText}>{pkg.helps_when}</p>
              <p className={styles.meaningSectionTitle}>{t("sectionWatch")}</p>
              <p className={styles.meaningText}>{pkg.watch_out_when}</p>
              <p className={styles.meaningSectionTitle}>{t("sectionObserve")}</p>
              <p className={styles.meaningText}>{pkg.observe_next?.cue}</p>
              {pkg.observe_next?.reflection_question ? (
                <p className={styles.meaningNote}>
                  {t("askYourself", { question: pkg.observe_next.reflection_question })}
                </p>
              ) : null}
              {explanationAware ? (
                <ExplanationBlock pkg={pkg} />
              ) : pkg.possible_explanation?.enabled ? (
                <button
                  type="button"
                  className={styles.linkBtn}
                  onClick={() => setExplanationAware(true)}
                >
                  {t("explanationToggle")}
                </button>
              ) : null}
              {!u3 ? (
                <div className={styles.meaningActionRow}>
                  <button
                    type="button"
                    className={styles.aboutChip}
                    disabled={busy || editing}
                    onClick={startEdit}
                  >
                    {t("editCta")}
                  </button>
                  {/* PX-3: fresh Meaning is a persisted explanation — the
                      regenerate action is demoted out of the normal action
                      row (it lives inside the edit flow as a demoted
                      secondary) so persistence is the default experience */}
                </div>
              ) : null}
              {!u3 && !feedbackDone && !routedToReview ? (
                <div className={styles.meaningFeedback}>
                  <p className={styles.meaningSectionTitle}>{t("feedbackTitle")}</p>
                  <div className={styles.meaningActionRow}>
                    {FEEDBACK_OPTIONS.map((option) => (
                      <button
                        key={option.code}
                        type="button"
                        className={styles.aboutChip}
                        disabled={busy}
                        onClick={() => void sendFeedback(option.code)}
                      >
                        {t(option.labelKey)}
                      </button>
                    ))}
                  </div>
                </div>
              ) : null}
              {feedbackDone ? (
                <p className={styles.meaningNote}>{t("feedbackDone")}</p>
              ) : null}
              {routedToReview ? (
                <p className={styles.meaningNote}>{t("feedbackRouted")}</p>
              ) : null}
            </>
          ) : null}

          {editing ? (
            <div className={styles.meaningEditBox}>
              <label className={styles.srOnly} htmlFor={`meaning-core-${assetId}`}>
                {t("editMeaningAria")}
              </label>
              <textarea
                id={`meaning-core-${assetId}`}
                className={styles.aboutEditText}
                value={draft.core_implication}
                onChange={(e) =>
                  setDraft({ ...draft, core_implication: e.target.value })
                }
                rows={2}
                placeholder={t("editMeaningAria")}
              />
              <label className={styles.srOnly} htmlFor={`meaning-helps-${assetId}`}>
                {t("editHelpsAria")}
              </label>
              <textarea
                id={`meaning-helps-${assetId}`}
                className={styles.aboutEditText}
                value={draft.helps_when}
                onChange={(e) => setDraft({ ...draft, helps_when: e.target.value })}
                rows={2}
                placeholder={t("editHelpsAria")}
              />
              <label className={styles.srOnly} htmlFor={`meaning-watch-${assetId}`}>
                {t("editWatchAria")}
              </label>
              <textarea
                id={`meaning-watch-${assetId}`}
                className={styles.aboutEditText}
                value={draft.watch_out_when}
                onChange={(e) =>
                  setDraft({ ...draft, watch_out_when: e.target.value })
                }
                rows={2}
                placeholder={t("editWatchAria")}
              />
              <label className={styles.srOnly} htmlFor={`meaning-cue-${assetId}`}>
                {t("editObserveAria")}
              </label>
              <textarea
                id={`meaning-cue-${assetId}`}
                className={styles.aboutEditText}
                value={draft.observe_next.cue}
                onChange={(e) =>
                  setDraft({
                    ...draft,
                    observe_next: { ...draft.observe_next, cue: e.target.value },
                  })
                }
                rows={2}
                placeholder={t("editObserveAria")}
              />
              <label className={styles.srOnly} htmlFor={`meaning-ask-${assetId}`}>
                {t("editAskAria")}
              </label>
              <textarea
                id={`meaning-ask-${assetId}`}
                className={styles.aboutEditText}
                value={draft.observe_next.reflection_question}
                onChange={(e) =>
                  setDraft({
                    ...draft,
                    observe_next: {
                      ...draft.observe_next,
                      reflection_question: e.target.value,
                    },
                  })
                }
                rows={2}
                placeholder={t("editAskPlaceholder")}
              />
              <div className={styles.aboutActionRow}>
                <button
                  type="button"
                  className={styles.primaryBtn}
                  disabled={busy || !draft.core_implication.trim() || !draft.helps_when.trim() || !draft.watch_out_when.trim()}
                  onClick={() => void saveEdit()}
                >
                  {t("saveEditCta")}
                </button>
                <button
                  type="button"
                  className={styles.ghostBtn}
                  disabled={busy}
                  onClick={() => setEditing(false)}
                >
                  {tc("cancel")}
                </button>
                {confirmRegen ? (
                  <span className={styles.meaningNote}>
                    {userEdited ? t("regenConfirmEdited") : t("regenConfirmPlain")}
                    <button
                      type="button"
                      className={styles.aboutChipDanger}
                      disabled={busy || demoRegenerateDisabled}
                      onClick={() => void generate(true)}
                      title={demo.enabled ? t("meaningRegenerateDisabled") : undefined}
                    >
                      {t("confirmRegenCta")}
                    </button>
                    <button
                      type="button"
                      className={styles.ghostBtn}
                      disabled={busy}
                      onClick={() => setConfirmRegen(false)}
                    >
                      {t("declineCta")}
                    </button>
                  </span>
                ) : (
                  <button
                    type="button"
                    className={styles.linkBtn}
                    disabled={busy}
                    onClick={() => setConfirmRegen(true)}
                  >
                    {t("discardAndRegen")}
                  </button>
                )}
              </div>
            </div>
          ) : null}
        </div>
      ) : null}
    </div>
  );
}
