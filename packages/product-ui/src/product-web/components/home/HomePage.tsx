"use client";

import { usePcosDemo } from "../../context/PcosDemoContext";
import {
  activePresetOf,
  type DemoWorkspacePreset,
} from "../../lib/demo/scenarioPresets";
import { presetLoader } from "../../lib/demo/presetLoader";
// S4-R4B §bundle: Demo presentation loads ONLY through a build-flag-gated
// dynamic import. The guard repeats the single authority expression from
// lib/demo/demoMode.ts INLINE so webpack folds it at parse time and a
// Demo-disabled production build never creates or fetches this chunk.
const HomeDemoSurface = process.env.NEXT_PUBLIC_DEMO_MODE === "true"
  ? dynamic(() => import("../demo/HomeDemoSurface").then((m) => m.HomeDemoSurface), {
      ssr: false,
      loading: () => null,
    })
  : null;

import { useEffect, useMemo, useRef, useState } from "react";
import dynamic from "next/dynamic";
import { useLocale, useTranslations } from "next-intl";
import { contentLocaleForUiLocale, type UiLocale } from "../../i18n/locale";
import { useRouter } from "next/navigation";
import { threadService, type ThreadSummary } from "../../services/threadService";
import { aboutMeService } from "../../services/aboutMeService";
import { ErrorState, LoadingState } from "../ui/AsyncState";
import { DeleteConfirmPanel, CONFIRM_WORD } from "../ui/DeleteConfirmPanel";
import { relativeTimeLabel } from "../../lib/relativeTime";
import styles from "../../PcosMvp.module.css";
import { analytics } from "@web-analytics";

import { consumerStatusKey, type ConsumerStatusKey } from "../../services/consumerStatus";

function groupOf(t: ThreadSummary): ConsumerStatusKey {
  return consumerStatusKey(t);
}

function titlePreview(t: ThreadSummary): string {
  // Priority: the user's own problem text > sparse title field > last resort.
  return t.title_preview || t.title || "";
}

function hashId(id: string): string {
  // Non-reversible, stable-per-session analytics id (djb2). Not a security
  // boundary — raw ids are simply never sent; hash avoids casual reversal.
  let h = 5381;
  for (let i = 0; i < id.length; i += 1) h = ((h << 5) + h + id.charCodeAt(i)) >>> 0;
  return h.toString(36);
}

// ----------------------------- P0-C「它在积累」 selection (pure) -----------

/** ONE thing worth continuing. Natural copy only — the internal category
 *  is never shown. Priority follows the approved semantic order. */
interface Continuation {
  thread: ThreadSummary;
  /** Catalog leaf under `home.continuation` (PX-4A: copy resolves in render). */
  copyName: string;
  journey: ConsumerStatusKey;
}

/** Summary-supported continuation names by status key. */
const CONTINUATION_NAMES: Partial<Record<ConsumerStatusKey, string>> = {
  needs_info: "needs_info",
  judgment_ready: "judgment_ready",
  waiting_outcome: "waiting",
  observing: "waiting",
  draft: "unfinished",
  thinking: "unfinished",
};

/** Detail-confirmed semantics outrank every summary-supported one. */
const PENDING_ADOPTION_NAME = "pendingAdoption";
const REVIEW_ELIGIBLE_NAME = "reviewEligible";

/** Summary classification: lower number = higher continuation priority.
 *  outcome_recorded (0) needs a bounded detail read to confirm pending
 *  adoption / review eligibility — anything it cannot PROVE is dropped
 *  (never surfaced as false pending work). paused never continues. */
function summaryPriority(t: ThreadSummary): number | null {
  switch (consumerStatusKey(t)) {
    case "outcome_recorded":
      return 0; // detail-confirmed buckets 1 (adoption) / 2 (review) only
    case "waiting_outcome":
    case "observing":
      return 3;
    case "judgment_ready":
      return 4;
    case "needs_info":
      return 5;
    case "draft":
    case "thinking":
      return 6;
    default:
      return null; // paused — excluded
  }
}

/** Bounded detail reads: at most this many outcome_recorded threads are
 *  inspected to distinguish pending adoption / review eligibility. O(1)
 *  w.r.t. total thread count. */
const DETAIL_READ_LIMIT = 3;

async function selectContinuation(
  threads: ThreadSummary[],
): Promise<Continuation | null> {
  const bestByPriority = new Map<number, ThreadSummary>();
  const maybeOutcomeRecorded: ThreadSummary[] = [];
  for (const t of threads) {
    if (t.archived) continue;
    const priority = summaryPriority(t);
    if (priority === null) continue;
    if (priority === 0) {
      maybeOutcomeRecorded.push(t);
      continue;
    }
    const current = bestByPriority.get(priority);
    if (!current || t.updated_at > current.updated_at) {
      bestByPriority.set(priority, t);
    }
  }

  // bounded detail confirmation for the two highest-value, detail-only
  // semantics; a failed/unconfirmable read drops the thread honestly
  for (const t of maybeOutcomeRecorded.slice(0, DETAIL_READ_LIMIT)) {
    let detail: Awaited<ReturnType<typeof threadService.getThread>> | null = null;
    try {
      detail = await threadService.getThread(t.thread_id);
    } catch {
      detail = null; // never fabricate pending state from a failed read
    }
    if (!detail?.outcome) continue;
    const review = detail.outcome.review;
    const proposalPending = !!review?.learning_proposal
      && review.learning_proposal.proposal_type !== "NO_LEARNING_YET"
      && (!review.adoption || review.adoption.status === "DEFERRED");
    const priority = proposalPending ? 1 : detail.outcome.review_eligible ? 2 : null;
    if (priority === null) continue;
    const current = bestByPriority.get(priority);
    if (!current || t.updated_at > current.updated_at) {
      bestByPriority.set(priority, t);
    }
  }

  const priorities = [...bestByPriority.keys()].sort((a, b) => a - b);
  const top = priorities[0];
  if (top === undefined) return null;
  const thread = bestByPriority.get(top)!;
  const journey = consumerStatusKey(thread);
  const copyName = top === 1
    ? PENDING_ADOPTION_NAME
    : top === 2
      ? REVIEW_ELIGIBLE_NAME
      : CONTINUATION_NAMES[journey] ?? "unfinished";
  return { thread, copyName, journey };
}

/** ONE accumulated cognition signal from the About Me read model: first
 *  confirmed understanding, else first tentative, else none — existing
 *  ordering, no invented recency claims. */
interface CognitionSignal {
  meaning: string;
  tentative: boolean;
}

function selectCognition(view: {
  understandings?: { meaning?: string | null }[];
  tentative?: { meaning?: string | null }[];
}): CognitionSignal | null {
  const confirmed = (view.understandings ?? []).find((u) => (u.meaning ?? "").trim());
  if (confirmed) return { meaning: confirmed.meaning!.trim(), tentative: false };
  const tentative = (view.tentative ?? []).find((u) => (u.meaning ?? "").trim());
  if (tentative) return { meaning: tentative.meaning!.trim(), tentative: true };
  return null;
}

export function HomePage() {
  const demo = usePcosDemo();
  // S4-R4B-R2 §一: the loaded preset carries its SOURCE IDENTITY; the
  // activePreset is derived DURING RENDER by exact (scenarioId, locale)
  // comparison, so a scenario/locale switch invalidates the old preset
  // immediately — never a passive-effect frame later. While no matching
  // preset is active the input is readonly AND the CTA is disabled (0
  // requests possible in the window).
  const [loadedPreset, setLoadedPreset] = useState<DemoWorkspacePreset | null>(null);
  useEffect(() => {
    if (process.env.NEXT_PUBLIC_DEMO_MODE !== "true" || !demo.enabled || !demo.scenarioId) {
      setLoadedPreset(null);
      return;
    }
    let active = true;
    // §二 (R4B-R3): the loader seam — production dynamic import, tests a
    // controlled promise. Rejection is handled: fail closed, no unhandled.
    presetLoader()(demo.scenarioId, demo.locale)
      .then((preset) => {
        if (active) setLoadedPreset(preset);
      })
      .catch(() => {
        if (active) setLoadedPreset(null);
      });
    return () => { active = false; };
  }, [demo.enabled, demo.scenarioId, demo.locale]);
  const demoPreset = activePresetOf(loadedPreset, demo.scenarioId, demo.locale)?.initial_situation ?? null;
  const demoPresetPending = demo.enabled && !!demo.scenarioId && demoPreset === null;
  const demoSurface = demo.enabled && HomeDemoSurface ? (
    <HomeDemoSurface />
  ) : null;
  const t = useTranslations("home");
  const tStatus = useTranslations("status");
  const tc = useTranslations("common");
  const locale = useLocale() as UiLocale;
  const router = useRouter();
  const [threads, setThreads] = useState<ThreadSummary[] | null>(null);
  const [error, setError] = useState(false);
  const [creating, setCreating] = useState(false);
  const [continuation, setContinuation] = useState<Continuation | null>(null);
  const [cognition, setCognition] = useState<CognitionSignal | null>(null);
  const [newText, setNewText] = useState("");
  const [menuOpen, setMenuOpen] = useState<string | null>(null);
  const [archiving, setArchiving] = useState<string | null>(null);
  const [confirmFor, setConfirmFor] = useState<string | null>(null);
  const [confirmText, setConfirmText] = useState("");
  const [deleteError, setDeleteError] = useState("");
  const [deleting, setDeleting] = useState<string | null>(null);
  const menuRef = useRef<HTMLDivElement | null>(null);

  // Close on outside pointerdown; clicks inside the open menu/confirm
  // container are exempt (a bare document listener races the item's own
  // click). The confirm panel stays put while its request is in flight.
  useEffect(() => {
    if (menuOpen === null && confirmFor === null) return;
    const onDown = (e: PointerEvent) => {
      if (menuRef.current?.contains(e.target as Node)) return;
      setMenuOpen(null);
      if (deleting === null) {
        setConfirmFor(null);
        setConfirmText("");
        setDeleteError("");
      }
    };
    document.addEventListener("pointerdown", onDown);
    return () => document.removeEventListener("pointerdown", onDown);
  }, [menuOpen, confirmFor, deleting]);

  const load = async () => {
    setError(false);
    try {
      // Primary surface first: thread summaries drive everything core.
      // Both secondary signals are fail-soft — an auxiliary read failure
      // never breaks the Home experience, the signal just disappears.
      const list = await threadService.listThreads();
      setThreads(list.threads);
      const [picked, about] = await Promise.all([
        selectContinuation(list.threads).catch(() => null),
        aboutMeService.list().then(selectCognition).catch(() => null),
      ]);
      setContinuation(picked);
      setCognition(about);
    } catch {
      setError(true);
    }
  };

  useEffect(() => {
    analytics.page("home");
    void load();
  }, []);

  const grouped = useMemo(() => {
    const g: Record<string, ThreadSummary[]> = {};
    for (const t of threads ?? []) {
      const key = groupOf(t);
      (g[key] ??= []).push(t);
    }
    return g;
  }, [threads]);

  const doArchive = async (t: ThreadSummary) => {
    setMenuOpen(null);
    setArchiving(t.thread_id);
    analytics.track("home_thread_archive_clicked", { thread_id_hash: hashId(t.thread_id) });
    try {
      await threadService.archiveThread(t.thread_id);
      analytics.track("home_thread_archived", { thread_id_hash: hashId(t.thread_id) });
      setThreads((prev) => (prev ? prev.filter((x) => x.thread_id !== t.thread_id) : prev));
      // the highlighted continuation must never linger on a removed thread
      setContinuation((prev) => (prev?.thread.thread_id === t.thread_id ? null : prev));
    } catch {
      setError(true);
    } finally {
      setArchiving(null);
    }
  };

  const closeConfirm = () => {
    setConfirmFor(null);
    setConfirmText("");
    setDeleteError("");
  };

  const doDelete = async (t: ThreadSummary) => {
    if (confirmText.trim() !== CONFIRM_WORD) return;
    setDeleting(t.thread_id);
    setDeleteError("");
    try {
      await threadService.deleteThread(t.thread_id);
      analytics.track("home_thread_deleted", { thread_id_hash: hashId(t.thread_id) });
      setThreads((prev) => (prev ? prev.filter((x) => x.thread_id !== t.thread_id) : prev));
      // the highlighted continuation must never linger on a removed thread
      setContinuation((prev) => (prev?.thread.thread_id === t.thread_id ? null : prev));
      setConfirmFor(null);
      setConfirmText("");
    } catch {
      setDeleteError(tc("deleteFailed"));
    } finally {
      setDeleting(null);
    }
  };

  const startNew = async () => {
    // §14.1.2: in demo the preset IS the approved input — free text is never
    // read while a demo scenario is selected.
    const effectiveText = demoPreset ?? newText;
    if (effectiveText.trim()) {
      setCreating(true);
      let threadId: string | null = null;
      try {
        analytics.track("decision_started", { source: "home_input" });
        const created = await threadService.createThread({ current_problem: effectiveText.trim() });
        threadId = created.thread_id;
        analytics.track("decision_submit_started", { thread_id_hash: hashId(threadId) });
        await threadService.submit(threadId);
        analytics.track("decision_submitted", { thread_id_hash: hashId(threadId) });
        await threadService.runAnalysis(
          threadId,
          false,
          contentLocaleForUiLocale(locale),
          ...(demo.enabled ? [undefined, "INITIAL_ANALYSIS" as const] : []),
        );
        router.push(`/workspace/${threadId}`);
        return;
      } catch {
        // Creation/submission may already be durable even if analysis or the
        // network response failed. Take the user to the saved workspace so
        // they see the honest failed/retryable state without retyping input.
        if (threadId) {
          analytics.track("decision_submit_failed", {
            thread_id_hash: hashId(threadId), error_code: "submit_failed",
          });
          setCreating(false);
          router.push(`/workspace/${threadId}`);
          return;
        }
        setError(true);
        setCreating(false);
        return;
      }
    }
    setCreating(true);
    try {
      const { thread_id } = await threadService.createThread({});
      router.push(`/workspace/${thread_id}`);
    } catch {
      setError(true);
      setCreating(false);
    }
  };

  if (error) {
    return <ErrorState message={tc("errorRetryHint")} onRetry={() => void load()} />;
  }
  if (threads === null) {
    return <LoadingState label={tc("opening")} />;
  }

  const isEmpty = threads.length === 0;
  const order: ConsumerStatusKey[] = [
    "draft",
    "thinking",
    "needs_info",
    "judgment_ready",
    "waiting_outcome",
    "observing",
    "outcome_recorded",
    "paused",
  ];

  return (
    <div className={styles.homeShell}>
      <header className={styles.homeHeader}>
        <h1 className={styles.homeTitle}>{t("title")}</h1>
        <p className={styles.homeSub}>
          {isEmpty ? t("subEmpty") : t("subContinue")}
        </p>
      </header>

      <section className={styles.homeStartCard} aria-label={t("startAria")}>
        {demoSurface}
        <textarea
          className={styles.homeStartInput}
          value={demoPreset ?? newText}
          readOnly={demo.enabled}
          onChange={(e) => { if (demoPreset === null) setNewText(e.target.value); }}
          placeholder={demoPresetPending ? t("presetPending") : t("inputPlaceholder")}
          rows={2}
        />
        <button
          className={styles.homePrimaryCta}
          onClick={startNew}
          disabled={creating || (demo.enabled && !demoPreset)}
        >
          {demoPresetPending
            ? t("presetPending")
            : creating && (demoPreset ?? newText).trim()
              ? t("analyzing")
              : (demoPreset ?? newText).trim()
                ? t("ctaWithText")
                : t("ctaEmpty")}
        </button>
        {isEmpty ? (
          <p className={styles.trustCue}>{tc("trustCue")}</p>
        ) : null}
      </section>

      {/* P0-C: at most TWO secondary value signals — one continuation, one
          accumulated cognition. Both are pure presentation over existing
          read models; either disappears entirely when it has no safe data. */}
      {continuation ? (
        <section className={styles.homeContinue} aria-label={t("continueAria")}>
          <button
            className={styles.homeContinueBtn}
            onClick={() => {
              analytics.track("decision_resumed", {
                thread_id_hash: hashId(continuation.thread.thread_id),
                journey_state: continuation.journey,
              });
              router.push(`/workspace/${continuation.thread.thread_id}`);
            }}
          >
            <span className={styles.homeContinueCopy}>{t(`continuation.${continuation.copyName}`)}</span>
            <span className={styles.homeContinueTitle}>{titlePreview(continuation.thread) || tc("fallbackThreadTitle")}</span>
            {/* B8 验收 R1：待采纳续接卡必须读作「可点、回去决定」，不是被动通知；
                整卡按钮、路由与数据来源保持不变。 */}
            {continuation.copyName === PENDING_ADOPTION_NAME ? (
              <span className={styles.homeContinueAction}>{t("continuation.continuationAction")}</span>
            ) : null}
          </button>
        </section>
      ) : null}

      {cognition ? (
        <section className={styles.homeCognition} aria-label={t("cognitionAria")}>
          <a
            className={styles.homeCognitionLink}
            href="/about-me"
            onClick={() => analytics.track("about_me_opened", {})}
          >
            <span className={styles.homeCognitionLabel}>
              {cognition.tentative ? t("cognitionTentativeLabel") : t("cognitionLabel")}
            </span>
            <span className={styles.homeCognitionMeaning}>「{cognition.meaning}」</span>
            <span className={styles.homeCognitionAction}>{t("cognitionAction")}</span>
          </a>
        </section>
      ) : null}

      {order.map((key) => {
        const items = grouped[key] ?? [];
        if (!items.length) return null;
        const shown = items.slice(0, key === "draft" ? 5 : 3);
        return (
          <section key={key} className={styles.homeGroup} aria-label={t(`groupAria.${key}`)}>
            <h2 className={styles.homeGroupTitle}>{t(`groupAria.${key}`)}</h2>
            <ul className={styles.homeList}>
              {shown.map((thread) => (
                <li key={thread.thread_id} className={styles.homeItemWrap}>
                  <button
                    className={styles.homeItem}
                    onClick={() => {
                      analytics.track("decision_resumed", {
                        thread_id_hash: hashId(thread.thread_id),
                        journey_state: key,
                      });
                      router.push(`/workspace/${thread.thread_id}`);
                    }}
                  >
                    <span className={styles.homeItemTitle}>{titlePreview(thread) || tc("fallbackThreadTitle")}</span>
                    <span className={styles.homeItemMeta}>
                      <span className={styles.homeItemStatus}>{tStatus(key)}</span>
                      <time dateTime={thread.updated_at}>{relativeTimeLabel(thread.updated_at, locale)}</time>
                    </span>
                  </button>
                  <div
                    className={styles.homeItemMenu}
                    ref={menuOpen === thread.thread_id || confirmFor === thread.thread_id ? menuRef : undefined}
                  >
                    <button
                      className={styles.homeMenuBtn}
                      aria-label={t("menuMoreAria")}
                      aria-haspopup="menu"
                      aria-expanded={menuOpen === thread.thread_id}
                      disabled={archiving === thread.thread_id || deleting === thread.thread_id}
                      onClick={(e) => {
                        e.stopPropagation();
                        analytics.track("home_thread_menu_opened", {
                          thread_id_hash: hashId(thread.thread_id),
                        });
                        closeConfirm();
                        setMenuOpen(menuOpen === thread.thread_id ? null : thread.thread_id);
                      }}
                    >
                      ⋯
                    </button>
                    {menuOpen === thread.thread_id ? (
                      <div className={styles.homeMenu} role="menu">
                        <button
                          className={styles.homeMenuItem}
                          role="menuitem"
                          disabled={archiving === thread.thread_id}
                          onClick={(e) => {
                            e.stopPropagation();
                            void doArchive(thread);
                          }}
                        >
                          {archiving === thread.thread_id ? t("archiving") : t("archive")}
                        </button>
                        <button
                          className={`${styles.homeMenuItem} ${styles.historyMenuDanger}`}
                          role="menuitem"
                          disabled={deleting === thread.thread_id}
                          onClick={(e) => {
                            e.stopPropagation();
                            setMenuOpen(null);
                            setConfirmText("");
                            setDeleteError("");
                            setConfirmFor(thread.thread_id);
                          }}
                        >
                          {t("deleteCta")}
                        </button>
                      </div>
                    ) : null}
                    {confirmFor === thread.thread_id ? (
                      <DeleteConfirmPanel
                        threadId={thread.thread_id}
                        text={confirmText}
                        busy={deleting !== null}
                        error={deleteError}
                        onTextChange={setConfirmText}
                        onConfirm={() => { void doDelete(thread); }}
                        onCancel={closeConfirm}
                      />
                    ) : null}
                  </div>
                </li>
              ))}
            </ul>
            {items.length > shown.length ? (
              <a className={styles.homeViewAll} href="/history" onClick={() => analytics.track("history_opened", {})}>
                {t("viewAll")}
              </a>
            ) : null}
          </section>
        );
      })}

      <nav className={styles.homeNav} aria-label={t("otherNavAria")}>
        <a
          className={styles.homeNavLink}
          href="/about-me"
          onClick={() => analytics.track("about_me_opened", {})}
        >
          {t("navAbout")}
        </a>
        <a
          className={styles.homeNavLink}
          href="/settings"
          onClick={() => analytics.track("settings_opened", {})}
        >
          {t("navSettings")}
        </a>
      </nav>
    </div>
  );
}
