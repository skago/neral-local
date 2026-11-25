import { useCallback, useEffect, useMemo, useState } from "react";
import { localApi, type ThreadSummary } from "../local-api";
import { useLocale, useTranslations } from "../i18n";
import { formatNaturalDate, lifecycleGroup, statusKey, type LifecycleGroup } from "../lib/lifecycle";
import { navigate, linkHandler } from "../app-navigation";
import { Shell, ErrorNote } from "../shell";

const GROUP_ORDER: LifecycleGroup[] =
  ["thinking", "readReady", "decided", "waiting", "done"];

function ThreadCard({ thread, t, dateLocale }: {
  thread: ThreadSummary;
  t: (key: string, values?: Record<string, string | number>) => string;
  dateLocale: string;
}) {
  const href = `/workspace/${encodeURIComponent(thread.thread_id)}`;
  return (
    <li>
      <a className="thread-card" href={href} onClick={(event) => linkHandler(event, href)}>
        <span className="thread-main">
          <span className="thread-title">{thread.title || thread.title_preview || t("common.untitled")}</span>
          <span className="thread-meta">
            <span className="thread-date">{formatNaturalDate(thread.updated_at, dateLocale)}</span>
            <span className="thread-status">{t(statusKey(thread.phase))}</span>
            {thread.paused ? <span className="badge badge-muted">{t("status.paused")}</span> : null}
          </span>
          {thread.outcome_summary ? (
            <span className="thread-outcome">{thread.outcome_summary}</span>
          ) : null}
        </span>
        <span className="thread-open" aria-hidden="true">{t("home.open")}</span>
      </a>
    </li>
  );
}

export function Home() {
  const t = useTranslations();
  const locale = useLocale();
  const [threads, setThreads] = useState<ThreadSummary[] | null>(null);
  const [title, setTitle] = useState("");
  const [problem, setProblem] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const dateLocale = locale === "en" ? "en-US" : locale;

  const load = useCallback(async () => {
    setError("");
    try {
      const data = await localApi.listThreads();
      setThreads(data.threads);
    } catch (err) {
      setThreads(null);
      setError(err instanceof Error ? err.message : "Unable to load Decisions");
    }
  }, []);

  useEffect(() => { void load(); }, [load]);

  async function create(event: React.FormEvent) {
    event.preventDefault();
    if (!problem.trim()) return;
    setBusy(true);
    setError("");
    try {
      const effectiveTitle = title.trim() || problem.trim().slice(0, 60);
      const data = await localApi.createThread(effectiveTitle, problem.trim());
      navigate(`/workspace/${encodeURIComponent(data.thread.thread_id)}`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to create Decision");
    } finally {
      setBusy(false);
    }
  }

  const groups = useMemo(() => {
    const byGroup: Record<LifecycleGroup, ThreadSummary[]> = {
      thinking: [], readReady: [], decided: [], waiting: [], done: [],
    };
    for (const thread of threads ?? []) {
      byGroup[lifecycleGroup(thread.phase)].push(thread);
    }
    return byGroup;
  }, [threads]);

  const groupTitle: Record<LifecycleGroup, string> = {
    thinking: t("home.groupThinking"),
    readReady: t("home.groupReadReady"),
    decided: t("home.groupDecided"),
    waiting: t("home.groupWaiting"),
    done: t("home.groupDone"),
  };

  return (
    <Shell>
      <section className="hero">
        <p className="eyebrow">{t("home.eyebrow")}</p>
        <h1>{t("home.heroTitle")}</h1>
        <p className="lede">{t("home.heroLede")}</p>
      </section>

      <section className="panel" aria-labelledby="create-heading">
        <h2 id="create-heading">{t("home.startTitle")}</h2>
        <form onSubmit={create} className="create-form">
          <label htmlFor="new-problem">{t("home.problemLabel")}</label>
          <textarea
            id="new-problem"
            value={problem}
            onChange={(e) => setProblem(e.target.value)}
            placeholder={t("home.problemPlaceholder")}
            rows={5}
            required
          />
          <label htmlFor="new-title">
            {t("home.titleLabel")} <span className="muted">({t("common.optional")})</span>
          </label>
          <input
            id="new-title"
            value={title}
            onChange={(e) => setTitle(e.target.value)}
            placeholder={t("home.titlePlaceholder")}
          />
          <button type="submit" className="primary" disabled={busy || !problem.trim()}>
            {busy ? t("home.creating") : t("home.createCta")}
          </button>
        </form>
        {error ? <ErrorNote message={error} /> : null}
      </section>

      <section className="panel" aria-labelledby="recent-heading">
        <h2 id="recent-heading">{t("home.listTitle")}</h2>
        {threads === null && !error ? (
          <p className="muted" role="status" aria-busy="true">
            <progress aria-hidden="true" /> {t("common.loading")}
          </p>
        ) : null}
        {threads !== null && threads.length === 0 ? (
          <div className="empty-state">
            <p className="empty-title">{t("home.emptyTitle")}</p>
            <p className="muted">{t("home.emptyHint")}</p>
          </div>
        ) : null}
        {error && threads === null ? (
          <div>
            <ErrorNote message={error} />
            <button type="button" onClick={() => void load()}>{t("common.retry")}</button>
          </div>
        ) : null}
        {GROUP_ORDER.map((group) => {
          const items = groups[group];
          if (items.length === 0) return null;
          return (
            <section key={group} className="thread-group" aria-label={groupTitle[group]}>
              <h3>{groupTitle[group]}</h3>
              <ul className="threads">
                {items.map((thread) => (
                  <ThreadCard key={thread.thread_id} thread={thread} t={t} dateLocale={dateLocale} />
                ))}
              </ul>
            </section>
          );
        })}
      </section>
    </Shell>
  );
}
