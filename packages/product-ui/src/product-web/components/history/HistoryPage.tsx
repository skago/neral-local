"use client";

import Link from "next/link";
import { type FormEvent, useCallback, useEffect, useRef, useState } from "react";
import { useLocale, useTranslations } from "next-intl";
import { threadService, type ThreadSummary } from "../../services/threadService";
import { EmptyState, ErrorState, LoadingState } from "../ui/AsyncState";
import { DeleteConfirmPanel, CONFIRM_WORD } from "../ui/DeleteConfirmPanel";
import { relativeTimeLabel } from "../../lib/relativeTime";
import { localizedErrorKey } from "../../i18n/errors";
import styles from "../../PcosMvp.module.css";
import { analytics } from "@web-analytics";
import { JOURNEY_SUBSTATUS_LABEL_KEYS, consumerStatusKey } from "../../services/consumerStatus";
import type { UiLocale } from "../../i18n/locale";

// P1-017: top-level filters are the four journey stages (detail states stay
// as item-level sub-status, never as tabs). Labels resolve from the catalog.
const FILTER_VALUES = ["all", "in_progress", "judgment_ready", "decided", "ended"] as const;
type HistoryFilter = (typeof FILTER_VALUES)[number];

function stateKeyFor(thread: ThreadSummary): string {
  return JOURNEY_SUBSTATUS_LABEL_KEYS[consumerStatusKey(thread)];
}

function titleFor(thread: ThreadSummary): string {
  return thread.title_preview || thread.title || "";
}

function hashId(id: string): string {
  // Non-reversible, stable-per-session analytics id (djb2). Not a security
  // boundary — raw ids are simply never sent; hash avoids casual reversal.
  let h = 5381;
  for (let i = 0; i < id.length; i += 1) h = ((h << 5) + h + id.charCodeAt(i)) >>> 0;
  return h.toString(36);
}

export function HistoryPage() {
  const t = useTranslations("history");
  const tStatus = useTranslations("status");
  const tc = useTranslations("common");
  const locale = useLocale() as UiLocale;
  const [queryInput, setQueryInput] = useState("");
  const [query, setQuery] = useState("");
  const [filter, setFilter] = useState<HistoryFilter>("all");
  const [threads, setThreads] = useState<ThreadSummary[] | null>(null);
  const [cursor, setCursor] = useState<string | null>(null);
  const [hasMore, setHasMore] = useState(false);
  const [loadingMore, setLoadingMore] = useState(false);
  const [error, setError] = useState("");
  const [menuOpen, setMenuOpen] = useState<string | null>(null);
  const [confirmFor, setConfirmFor] = useState<string | null>(null);
  const [confirmText, setConfirmText] = useState("");
  const [deleteError, setDeleteError] = useState("");
  const [archiving, setArchiving] = useState<string | null>(null);
  const [deleting, setDeleting] = useState<string | null>(null);
  const menuRef = useRef<HTMLDivElement | null>(null);

  const load = useCallback(async (append = false) => {
    setError("");
    if (append) setLoadingMore(true);
    else setThreads(null);
    try {
      const result = await threadService.searchThreads({ query, status: filter, cursor: append ? cursor ?? undefined : undefined, pageSize: 20, includeArchived: true });
      setThreads((current) => append ? [...(current ?? []), ...result.threads] : result.threads);
      setCursor(result.next_cursor);
      setHasMore(result.has_more);
    } catch (caught) {
      // PX-4A: stable signals localize; unknown backend text never renders.
      setError(tc(localizedErrorKey(caught)));
    } finally {
      setLoadingMore(false);
    }
  }, [cursor, filter, query, tc]);

  useEffect(() => { analytics.page("history"); }, []);
  useEffect(() => {
    void load(false);
    // Cursor changes result from loading and must not restart the first page.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [filter, query]);

  // Live search: typing filters within a beat, so the box visibly responds
  // without needing the search button.
  useEffect(() => {
    const timer = setTimeout(() => {
      setCursor(null);
      setQuery(queryInput.trim());
    }, 300);
    return () => clearTimeout(timer);
  }, [queryInput]);

  // Clicking outside an open card menu/confirm closes it (kept open while a
  // delete request is in flight so the failure message stays readable).
  useEffect(() => {
    if (menuOpen === null && confirmFor === null) return;
    const onPointerDown = (event: PointerEvent) => {
      if (menuRef.current && !menuRef.current.contains(event.target as Node)) {
        setMenuOpen(null);
        if (deleting === null) {
          setConfirmFor(null);
          setConfirmText("");
          setDeleteError("");
        }
      }
    };
    document.addEventListener("pointerdown", onPointerDown);
    return () => document.removeEventListener("pointerdown", onPointerDown);
  }, [menuOpen, confirmFor, deleting]);

  const submitSearch = (event: FormEvent) => {
    event.preventDefault();
    analytics.track("history_searched", { has_query: queryInput.trim().length > 0 });
    setCursor(null);
    setQuery(queryInput.trim());
  };

  const removeLocally = (threadId: string) => {
    setThreads((current) => current ? current.filter((t) => t.thread_id !== threadId) : current);
  };

  const doArchive = async (thread: ThreadSummary) => {
    setMenuOpen(null);
    setArchiving(thread.thread_id);
    try {
      await threadService.archiveThread(thread.thread_id);
      removeLocally(thread.thread_id);
    } catch {
      setError(t("archiveFailed"));
    } finally {
      setArchiving(null);
    }
  };

  const doDelete = async (thread: ThreadSummary) => {
    if (confirmText.trim() !== CONFIRM_WORD) return;
    setDeleting(thread.thread_id);
    setDeleteError("");
    try {
      await threadService.deleteThread(thread.thread_id);
      analytics.track("history_thread_deleted", { thread_id_hash: hashId(thread.thread_id) });
      removeLocally(thread.thread_id);
      setConfirmFor(null);
      setConfirmText("");
    } catch {
      setDeleteError(tc("deleteFailed"));
    } finally {
      setDeleting(null);
    }
  };

  const closeConfirm = () => {
    setConfirmFor(null);
    setConfirmText("");
    setDeleteError("");
  };

  const emptyTitleFor = (f: HistoryFilter): string =>
    f === "all" ? t("emptyAllTitle") : t(`emptyFilteredTitle.${f}`);

  // B7-R1: the true-empty case (all, no query) gets its own detail copy —
  // "try a different keyword" is meaningless when there is no query.
  const emptyDetailFor = (f: HistoryFilter): string =>
    f === "all" ? t("emptyAllDetail") : t("emptyDetailOther");

  return <div className={styles.historyPage}>
    <header className={styles.pageHeader}><div><p className={styles.eyebrow}>{t("eyebrow")}</p><h1>{t("title")}</h1><p>{t("sub")}</p></div></header>
    <form className={styles.historySearch} role="search" onSubmit={submitSearch}>
      <label className={styles.srOnly} htmlFor="history-query">{t("searchAria")}</label>
      <input id="history-query" value={queryInput} onChange={(event) => setQueryInput(event.target.value)} placeholder={t("searchPlaceholder")} />
      <button className={styles.secondaryButton} type="submit">{t("searchCta")}</button>
    </form>
    <div className={styles.historyFilters} aria-label={t("filtersAria")}>
      {FILTER_VALUES.map((value) => <button key={value} type="button" className={styles.historyFilter} aria-pressed={filter === value} onClick={() => {
        analytics.track("history_filter_changed", { status_filter: value });
        setCursor(null);
        setFilter(value);
      }}>{t(`filter.${value}`)}</button>)}
    </div>
    {error ? <ErrorState message={error} onRetry={() => void load(false)} /> : null}
    {!error && threads === null ? <LoadingState label={t("loading")} /> : null}
    {/* NAE-01 B7: empty states distinguish three cases — genuine no-history
        (all, no query) vs stage-filtered empty vs search miss. A search miss
        must never claim "your records will start here". */}
    {threads && !threads.length ? <EmptyState title={query ? t("emptyGenericTitle") : emptyTitleFor(filter)} detail={query ? t("emptyDetailAll") : emptyDetailFor(filter)} action={<Link className={styles.primaryLink} href="/pcos">{t("backHome")}</Link>} /> : null}
    {threads?.length ? <>
      <ol className={styles.historyTimeline} aria-label={t("searchAria")}>
        {threads.map((thread) => <li key={thread.thread_id} className={styles.historyItem}>
          <Link href={`/workspace/${thread.thread_id}`} className={styles.historyCard}>
            <div><span className={styles.statusPill}>{tStatus(stateKeyFor(thread).replace("status.", ""))}</span><h2>{titleFor(thread) || tc("fallbackThreadTitle")}</h2>{thread.archived ? <p>{t("archivedNote")}</p> : null}</div>
            <time dateTime={thread.updated_at}>{relativeTimeLabel(thread.updated_at, locale)}</time>
          </Link>
          <div className={styles.homeItemMenu} ref={menuOpen === thread.thread_id || confirmFor === thread.thread_id ? menuRef : undefined}>
            <button className={styles.homeMenuBtn} type="button" aria-label={t("menuMoreAria", { title: titleFor(thread) || tc("fallbackThreadTitle") })} aria-haspopup="menu" aria-expanded={menuOpen === thread.thread_id}
              disabled={archiving === thread.thread_id || deleting === thread.thread_id}
              onClick={() => {
                closeConfirm();
                setMenuOpen(menuOpen === thread.thread_id ? null : thread.thread_id);
              }}>
              ⋯
            </button>
            {menuOpen === thread.thread_id ? (
              <div className={styles.homeMenu} role="menu">
                <button className={styles.homeMenuItem} role="menuitem" disabled={archiving === thread.thread_id}
                  onClick={() => { void doArchive(thread); }}>
                  {archiving === thread.thread_id ? t("archiving") : t("archiveLabel")}
                </button>
                <button className={`${styles.homeMenuItem} ${styles.historyMenuDanger}`} role="menuitem" disabled={deleting === thread.thread_id}
                  onClick={() => {
                    setMenuOpen(null);
                    setConfirmText("");
                    setDeleteError("");
                    setConfirmFor(thread.thread_id);
                  }}>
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
        </li>)}
      </ol>
      {hasMore ? <div className={styles.historyPagination}><button className={styles.secondaryButton} disabled={loadingMore} onClick={() => {
        analytics.track("history_load_more", { status_filter: filter });
        void load(true);
      }}>{loadingMore ? t("loadingMore") : t("loadMore")}</button></div> : null}
    </> : null}
  </div>;
}
