import { useCallback, useEffect, useState } from "react";
import { localApi, type ThreadSummary, type ThreadView } from "./local-api";
import "./styles.css";

type Route =
  | { kind: "home" }
  | { kind: "pcos" }
  | { kind: "workspace"; id: string }
  | { kind: "settings" }
  | { kind: "notfound" };

function routeFromPath(pathname: string): Route {
  if (pathname === "/" || pathname === "") return { kind: "home" };
  if (pathname === "/pcos") return { kind: "pcos" };
  if (pathname === "/settings") return { kind: "settings" };
  const match = pathname.match(/^\/workspace\/([^/]+)\/?$/);
  if (match) return { kind: "workspace", id: decodeURIComponent(match[1]) };
  return { kind: "notfound" };
}

export function navigate(path: string): void {
  if (window.location.pathname !== path) {
    window.history.pushState({}, "", path);
  }
  window.dispatchEvent(new PopStateEvent("popstate"));
}

function Shell({ children }: { children: React.ReactNode }) {
  return (
    <div className="shell">
      <header className="topbar">
        <button className="brand" onClick={() => navigate("/")} aria-label="Neral Local home">
          Neral <span>Local</span>
        </button>
        <nav aria-label="Primary">
          <button onClick={() => navigate("/")}>Home</button>
          <button onClick={() => navigate("/settings")}>Settings</button>
        </nav>
      </header>
      <main>{children}</main>
    </div>
  );
}

function ErrorNote({ message }: { message: string }) {
  return <p className="error" role="alert">{message}</p>;
}

function Home() {
  const [threads, setThreads] = useState<ThreadSummary[]>([]);
  const [title, setTitle] = useState("");
  const [problem, setProblem] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    try {
      const data = await localApi.listThreads();
      setThreads(data.threads);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to load Decisions");
    }
  }, []);

  useEffect(() => { void load(); }, [load]);

  async function create(event: React.FormEvent) {
    event.preventDefault();
    if (!title.trim() || !problem.trim()) return;
    setBusy(true);
    setError("");
    try {
      const data = await localApi.createThread(title.trim(), problem.trim());
      navigate(`/workspace/${encodeURIComponent(data.thread.thread_id)}`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to create Decision");
    } finally {
      setBusy(false);
    }
  }

  return (
    <Shell>
      <section className="hero">
        <p className="eyebrow">Local decisions</p>
        <h1>Think clearly. Decide deliberately.</h1>
        <p className="lede">A private, local workspace for decisions that matter.</p>
      </section>
      <section className="panel" aria-labelledby="create-heading">
        <h2 id="create-heading">Start a Decision</h2>
        <form onSubmit={create} className="create-form">
          <label>
            What are you deciding?
            <input value={title} onChange={(e) => setTitle(e.target.value)} placeholder="A short title" />
          </label>
          <label>
            What is the situation?
            <textarea value={problem} onChange={(e) => setProblem(e.target.value)} placeholder="Describe the decision you face" rows={3} />
          </label>
          <button type="submit" className="primary" disabled={busy}>{busy ? "Creating…" : "Create Decision"}</button>
        </form>
        {error ? <ErrorNote message={error} /> : null}
      </section>
      <section className="panel" aria-labelledby="recent-heading">
        <h2 id="recent-heading">Recent Decisions</h2>
        {threads.length === 0 ? <p className="muted">No Decisions yet. Start with one above.</p> : (
          <ul className="threads">
            {threads.map((thread) => (
              <li key={thread.thread_id}>
                <button onClick={() => navigate(`/workspace/${encodeURIComponent(thread.thread_id)}`)}>
                  <span className="thread-title">{thread.title || thread.title_preview || "Untitled Decision"}</span>
                  <span className="thread-phase">{thread.phase.replaceAll("_", " ")}</span>
                  {thread.outcome_summary ? (
                    <span className="thread-outcome">{thread.outcome_summary}</span>
                  ) : null}
                </button>
              </li>
            ))}
          </ul>
        )}
      </section>
    </Shell>
  );
}

function Workspace({ id }: { id: string }) {
  const [thread, setThread] = useState<ThreadView | null>(null);
  const [error, setError] = useState("");
  const [choice, setChoice] = useState("");
  const [outcome, setOutcome] = useState("");
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    try {
      const data = await localApi.getThread(id);
      setThread(data.thread);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to load Decision");
    }
  }, [id]);

  useEffect(() => { void load(); }, [load]);

  async function action(run: () => Promise<{ thread: ThreadView }>) {
    setBusy(true);
    setError("");
    try {
      const data = await run();
      setThread(data.thread);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Action failed");
    } finally {
      setBusy(false);
    }
  }

  if (error && !thread) return <Shell><div className="panel"><h1>Decision not found</h1><p>{error}</p><button onClick={() => navigate("/")}>Back home</button></div></Shell>;
  if (!thread) return <Shell><p className="muted">Loading Decision…</p></Shell>;

  const phase = thread.phase;
  return (
    <Shell>
      <article className="panel workspace" aria-labelledby="workspace-heading">
        <p className="eyebrow">Decision workspace</p>
        <h1 id="workspace-heading">{thread.title}</h1>
        <p className="phase">Status: {phase.replaceAll("_", " ")}</p>
        {thread.problem ? <p>{thread.problem}</p> : null}
        {error ? <ErrorNote message={error} /> : null}
        <div className="actions">
          {phase === "draft" ? <button className="primary" disabled={busy} onClick={() => void action(() => localApi.analyze(id))}>{busy ? "Analyzing…" : "Run analysis"}</button> : null}
          {phase === "analysis_ready" ? (
            <div className="decision-form">
              <label>Your decision<input value={choice} onChange={(e) => setChoice(e.target.value)} placeholder="What will you do?" /></label>
              <button className="primary" disabled={busy || !choice.trim()} onClick={() => void action(() => localApi.decide(id, choice.trim()))}>Record decision</button>
            </div>
          ) : null}
          {phase === "decided" ? (
            <div className="decision-form">
              <label>What happened?<textarea value={outcome} onChange={(e) => setOutcome(e.target.value)} rows={3} /></label>
              <button className="primary" disabled={busy || !outcome.trim()} onClick={() => void action(() => localApi.outcome(id, outcome.trim()))}>Record Outcome</button>
            </div>
          ) : null}
          {phase === "outcome_recorded" ? <button className="primary" disabled={busy} onClick={() => void action(() => localApi.review(id))}>{busy ? "Reviewing…" : "Run review"}</button> : null}
          {phase === "review_ready" ? <p className="success">Review ready. Your Decision is complete.</p> : null}
        </div>
        {thread.analysis ? <section className="result"><h2>Judgment</h2><p>{thread.analysis.summary || thread.analysis.recommendation}</p></section> : null}
        {thread.decision?.choice ? <section className="result"><h2>Decision</h2><p>{thread.decision.choice}</p></section> : null}
        {thread.outcome?.summary ? <section className="result"><h2>Outcome</h2><p>{thread.outcome.summary}</p></section> : null}
        {thread.review?.summary ? <section className="result"><h2>Review</h2><p>{thread.review.summary}</p></section> : null}
      </article>
    </Shell>
  );
}

function Settings() {
  const [data, setData] = useState<{
    vault: string;
    provider: string;
    status: string;
    hint?: string;
    doctor?: {
      healthy: boolean;
      vault: { ok: boolean; root: string; detail: string };
      provider: { configured: boolean; base_url?: string; model?: string; key_present: boolean; ready: boolean };
      permissions: { vault_root: string; vault_json: string; ok: boolean; baseline: Record<string, string> };
      hint?: string;
    };
  } | null>(null);
  const [error, setError] = useState("");
  useEffect(() => {
    localApi.settings().then(setData).catch((err) => setError(err instanceof Error ? err.message : "Unable to load settings"));
  }, []);
  return (
    <Shell>
      <section className="panel">
        <p className="eyebrow">Local settings</p>
        <h1>Settings</h1>
        {error ? <ErrorNote message={error} /> : null}
        {data ? (
          <>
            <dl className="settings"><dt>Vault</dt><dd>{data.vault}</dd><dt>Provider</dt><dd>{data.provider}</dd><dt>Status</dt><dd>{data.status}</dd></dl>
            {data.doctor?.permissions ? (
              <p className="muted">Permissions: vault {data.doctor.permissions.vault_root}, vault.json {data.doctor.permissions.vault_json}{data.doctor.permissions.ok ? " (baseline met)" : " (baseline 0700/0600 not met)"}</p>
            ) : null}
            {data.hint ? <p className="hint" role="note">{data.hint}</p> : null}
          </>
        ) : <p className="muted">Loading…</p>}
      </section>
    </Shell>
  );
}

function NotFound() {
  return <Shell><section className="panel"><p className="eyebrow">404</p><h1>Page not found</h1><p>This Local page does not exist.</p><button onClick={() => navigate("/")}>Back home</button></section></Shell>;
}

export default function App() {
  const [route, setRoute] = useState<Route>(() => routeFromPath(window.location.pathname));
  useEffect(() => {
    const onPop = () => setRoute(routeFromPath(window.location.pathname));
    window.addEventListener("popstate", onPop);
    return () => window.removeEventListener("popstate", onPop);
  }, []);
  // S3 production path: the LOCAL Home/Workspace over the local API,
  // driven by the S2 provider-backed pipeline. The demo-mode surfaces
  // (product-ui via PcosDemoProvider) stay POC/fixture-only and are not
  // reachable from the production dispatch.
  if (route.kind === "home" || route.kind === "pcos") return <Home />;
  if (route.kind === "workspace") return <Workspace id={route.id} />;
  if (route.kind === "settings") return <Settings />;
  return <NotFound />;
}
