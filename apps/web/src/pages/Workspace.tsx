import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { localApi, type ReadView, type StructuredRead, type ThreadView } from "../local-api";
import { useLocale, useTranslations } from "../i18n";
import { statusKey, formatNaturalDate, PROBLEM_COLLAPSE_LENGTH } from "../lib/lifecycle";
import { workspaceContentLanguage } from "../lib/content-lang";
import { linkHandler } from "../app-navigation";
import { Shell, ErrorNote, WorkingLine } from "../shell";
import { RecoveryBanners } from "./RecoveryBanners";
import { confirmAnalyzeRequest } from "../local-api";

type ActionPanel = null | "recommendation" | "different" | "newInfo" | "angle";

function ModeChip({ read, t }: { read: StructuredRead; t: (key: string) => string }) {
  const label = read.mode === "direct" ? t("read.modeDirect")
    : read.mode === "consultative" ? t("read.modeConsultative")
    : t("read.modeConditional");
  return <span className="badge">{label}</span>;
}

function ProblemBlock({ problem, t }: { problem: string; t: (key: string) => string }) {
  if (!problem) return null;
  const long = problem.length > PROBLEM_COLLAPSE_LENGTH;
  if (!long) return <p className="problem-text">{problem}</p>;
  // Long descriptions start collapsed (UI-PARITY-007); <details> keeps it
  // keyboard-accessible without custom state.
  return (
    <details className="problem-disclosure">
      <summary>{t("read.showFullProblem")}</summary>
      <p className="problem-text">{problem}</p>
    </details>
  );
}

function BasisList({ read, t }: { read: StructuredRead; t: (key: string) => string }) {
  if (read.known_basis.length === 0) return null;
  return (
    <ul className="basis-list">
      {read.known_basis.map((item, index) => (
        <li key={index} className={`basis-item basis-${item.kind}`}>
          <span className="badge badge-kind">{t(item.kind === "user_fact" ? "read.basisUserFact"
            : item.kind === "model_inference" ? "read.basisInference"
            : "read.basisUnverified")}</span>
          <span>{item.text}</span>
        </li>
      ))}
    </ul>
  );
}

function WhyThisRead({ read, t }: { read: StructuredRead; t: (key: string) => string }) {
  const usage = Object.entries(read.provenance.usage);
  return (
    <details className="why-details">
      <summary>{t("read.whyShow")}</summary>
      <dl className="provenance-list">
        <dt>{t("read.provenanceContext")}</dt>
        <dd>{read.provenance.long_term_context_used ? t("read.provenanceUsed")
          : t("read.provenanceNone")}</dd>
        {read.provenance.prompt_sha256 ? (
          <>
            <dt>{t("read.provenancePrompt")}</dt>
            <dd><code>{read.provenance.prompt_sha256.slice(0, 12)}…</code></dd>
          </>
        ) : null}
        {usage.length > 0 ? (
          <>
            <dt>{t("read.provenanceUsage")}</dt>
            <dd>{usage.map(([key, value]) => `${key}: ${value}${key.includes("tokens") ? ` ${t("read.tokens")}` : ""}`).join(" · ")}</dd>
          </>
        ) : null}
      </dl>
    </details>
  );
}

export function StructuredReadBlock({ read, revision, occurredAt, prefix, angle, basedOnSupplement, t, dateLocale }: {
  read: StructuredRead;
  revision: number;
  occurredAt: string;
  // R1: every heading id is prefixed (sequence-based) so multiple reads
  // on one page never produce duplicate DOM ids
  prefix: string;
  // R1: the REAL angle this revision was read from, and the supplement
  // it was confirmed against, surfaced for explainability
  angle?: string;
  basedOnSupplement?: { sequence: number; text: string } | null;
  t: (key: string, values?: Record<string, string | number>) => string;
  dateLocale: string;
}) {
  const hasUnknowns = read.unknowns.length > 0;
  const id = (name: string) => `${prefix}-${name}`;
  const labelled = (name: string) => ({ "aria-labelledby": id(name) });
  return (
    <div className="read-block">
      <div className="read-head">
        <h3 id={id("title")}>{t("read.revisionLabel", { n: revision })}</h3>
        <div className="read-chips">
          <ModeChip read={read} t={t} />
          {read.readiness === "not_ready" ? (
            <span className="badge badge-warn">{t("read.readinessNotReady")}</span>
          ) : null}
        </div>
      </div>
      {occurredAt ? (
        <p className="muted read-date">{formatNaturalDate(occurredAt, dateLocale)}</p>
      ) : null}
      {angle ? (
        <p className="muted read-angle">{t("read.angle")}: {angle}</p>
      ) : null}
      {basedOnSupplement ? (
        <div className="saved-note">
          <p className="muted">{t("read.basedOnNote")} (#{basedOnSupplement.sequence})</p>
          <blockquote>{basedOnSupplement.text}</blockquote>
        </div>
      ) : null}
      {read.readiness === "not_ready" ? (
        <p className="note note-warn" role="note">{t("read.readinessNotReady")}</p>
      ) : null}

      <section className="read-section" {...labelled("judgment-heading")}>
        <h4 id={id("judgment-heading")}>{t("read.judgmentHeading")}</h4>
        <p className="judgment">{read.judgment}</p>
        {read.cautions && read.cautions.length > 0 ? (
          <div className="cautions">
            <h5 id={id("cautions-heading")}>{t("read.cautionsHeading")}</h5>
            <ul>{read.cautions.map((item, index) => <li key={index}>{item}</li>)}</ul>
          </div>
        ) : null}
      </section>

      {read.premise ? (
        <section className="read-section" {...labelled("premise-heading")}>
          <h4 id={id("premise-heading")}>{t("read.premiseHeading")}</h4>
          <p>{read.premise}</p>
        </section>
      ) : null}

      {read.known_basis.length > 0 ? (
        <section className="read-section" {...labelled("basis-heading")}>
          <h4 id={id("basis-heading")}>{t("read.basisHeading")}</h4>
          <BasisList read={read} t={t} />
        </section>
      ) : null}

      <section className="read-section" {...labelled("unknowns-heading")}>
        <h4 id={id("unknowns-heading")}>{t("read.unknownsHeading")}</h4>
        {hasUnknowns ? (
          <ul>{read.unknowns.map((item, index) => <li key={index}>{item}</li>)}</ul>
        ) : (
          <p className="muted">{t("read.unknownsEmpty")}</p>
        )}
      </section>

      {read.change_conditions.length > 0 ? (
        <section className="read-section" {...labelled("changes-heading")}>
          <h4 id={id("changes-heading")}>{t("read.changesHeading")}</h4>
          <ul>{read.change_conditions.map((item, index) => <li key={index}>{item}</li>)}</ul>
        </section>
      ) : null}

      {read.next_steps.length > 0 ? (
        <section className="read-section" {...labelled("steps-heading")}>
          <h4 id={id("steps-heading")}>{t("read.stepsHeading")}</h4>
          <ol>{read.next_steps.map((item, index) => <li key={index}>{item}</li>)}</ol>
        </section>
      ) : null}

      {read.recommendation_summary ? (
        <section className="recommendation" {...labelled("recommendation-heading")}>
          <h4 id={id("recommendation-heading")}>{t("read.recommendationHeading")}</h4>
          <p>{read.recommendation_summary}</p>
          <p className="muted">{t("read.recommendationNote")}</p>
        </section>
      ) : null}

      <WhyThisRead read={read} t={t} />
    </div>
  );
}

function LegacyReadBlock({ read, t, dateLocale }: {
  read: Extract<ReadView, { legacy: true }>;
  t: (key: string) => string;
  dateLocale: string;
}) {
  return (
    <div className="read-block read-legacy">
      <p className="muted read-date">
        <span className="badge badge-muted">
          {read.corrupt ? t("read.corruptBadge") : t("common.legacyBadge")}
        </span>
        {read.occurred_at ? ` ${formatNaturalDate(read.occurred_at, dateLocale)}` : ""}
      </p>
      {read.corrupt ? (
        <>
          <p className="note note-warn" role="note">{t("read.corruptNote")}</p>
        </>
      ) : (
        <>
          <p className="muted">{t("read.legacyNote")}</p>
          {/* legacy free text keeps its newlines (UI-PARITY-001) */}
          <p className="judgment legacy-text">{read.summary}</p>
        </>
      )}
    </div>
  );
}

function ActionPanels({ thread, onAction, busy, t }: {
  thread: ThreadView;
  onAction: (run: () => Promise<{ thread: ThreadView }>) => Promise<void>;
  busy: boolean;
  t: (key: string, values?: Record<string, string | number>) => string;
}) {
  const [panel, setPanel] = useState<ActionPanel>(null);
  const [decision, setDecision] = useState("");
  const [rationale, setRationale] = useState("");
  const [newInfo, setNewInfo] = useState("");
  const [angle, setAngle] = useState("");
  const [savedNote, setSavedNote] = useState<{ sequence: number; text: string } | null>(null);
  const [confirmingReanalyze, setConfirmingReanalyze] = useState(false);
  const [savingNote, setSavingNote] = useState(false);
  const [panelError, setPanelError] = useState("");
  const latest = thread.reads.length > 0 ? thread.reads[thread.reads.length - 1] : null;
  const recommendation = latest && !latest.legacy ? latest.read.recommendation_summary : "";
  const decisionFormRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (panel !== null && decisionFormRef.current) {
      decisionFormRef.current.focus();
    }
  }, [panel]);

  async function saveNote() {
    setPanelError("");
    setSavingNote(true);
    try {
      const data = await localApi.supplement(thread.thread_id, newInfo.trim());
      const last = data.thread.supplements[data.thread.supplements.length - 1];
      setSavedNote(last ? { sequence: last.sequence, text: last.text } : null);
      setNewInfo("");
    } catch (err) {
      setPanelError(err instanceof Error ? err.message : "Action failed");
    } finally {
      setSavingNote(false);
    }
  }

  if (thread.decision?.choice) return null; // decision already recorded

  return (
    <div className="action-area" aria-busy={busy}>
      <div className="action-row">
        <button type="button" className="primary"
          onClick={() => {
            // Record recommendation: prefill the suggestion and open the
            // confirmation — nothing is recorded until explicit confirm.
            setSavedNote(null);
            setConfirmingReanalyze(false);
            setDecision(recommendation);
            setPanel("recommendation");
          }}
          disabled={busy || !recommendation}>
          {t("actions.recordRecommendation")}
        </button>
        <button type="button" onClick={() => { setPanel("different"); }} disabled={busy}>
          {t("actions.differentDecision")}
        </button>
        <button type="button" onClick={() => { setSavedNote(null); setConfirmingReanalyze(false); setPanel("newInfo"); }} disabled={busy}>
          {t("actions.newInfo")}
        </button>
        <button type="button" onClick={() => { setPanel("angle"); }} disabled={busy}>
          {t("actions.anotherAngle")}
        </button>
        <button type="button" className="subtle" disabled={busy}
          onClick={() => { void onAction(() => localApi.pause(thread.thread_id)); }}>
          {t("actions.setAside")}
        </button>
        <span className="muted action-hint">{t("actions.setAsideHint")}</span>
      </div>

      {thread.paused ? (
        <p className="note" role="status">{t("actions.asideDone")}</p>
      ) : null}

      {busy ? <WorkingLine label={t("common.working")} /> : null}

      <div ref={decisionFormRef} tabIndex={-1}>
        {panel === "recommendation" && recommendation ? (
          <form className="action-form" aria-label={t("actions.recordRecommendationTitle")}
            onSubmit={(event) => {
              event.preventDefault();
              void onAction(() => localApi.decide(thread.thread_id, decision.trim(), rationale.trim()));
            }}>
            <h4>{t("actions.recordRecommendationTitle")}</h4>
            <p className="muted">{t("actions.recordRecommendationBody")}</p>
            <label htmlFor="prefill-decision">{t("actions.decisionLabel")}</label>
            <textarea id="prefill-decision" rows={2} value={decision}
              onChange={(e) => setDecision(e.target.value)}
              placeholder={recommendation} />
            <label htmlFor="prefill-rationale">{t("actions.rationaleLabel")}</label>
            <input id="prefill-rationale" value={rationale}
              onChange={(e) => setRationale(e.target.value)}
              placeholder={t("actions.rationalePlaceholder")} />
            <div className="action-row">
              <button type="submit" className="primary" disabled={busy || !decision.trim()}>
                {t("actions.recordCta")}
              </button>
              <button type="button" onClick={() => setPanel(null)} disabled={busy}>
                {t("common.cancel")}
              </button>
            </div>
          </form>
        ) : null}

        {panel === "different" ? (
          <form className="action-form" onSubmit={(event) => {
            event.preventDefault();
            void onAction(() => localApi.decide(thread.thread_id, decision.trim(), rationale.trim()));
          }}>
            <h4>{t("actions.differentDecision")}</h4>
            <label htmlFor="own-decision">{t("actions.decisionLabel")}</label>
            <textarea id="own-decision" rows={2} value={decision} required
              onChange={(e) => setDecision(e.target.value)}
              placeholder={t("actions.decisionPlaceholder")} />
            <label htmlFor="own-rationale">{t("actions.rationaleLabel")}</label>
            <input id="own-rationale" value={rationale}
              onChange={(e) => setRationale(e.target.value)}
              placeholder={t("actions.rationalePlaceholder")} />
            <div className="action-row">
              <button type="submit" className="primary" disabled={busy || !decision.trim()}>
                {t("actions.recordCta")}
              </button>
              <button type="button" onClick={() => setPanel(null)} disabled={busy}>
                {t("common.cancel")}
              </button>
            </div>
          </form>
        ) : null}

        {panel === "newInfo" ? (
          <div className="action-form">
            <h4>{t("actions.newInfo")}</h4>
            {panelError ? <ErrorNote message={panelError} /> : null}
            <form onSubmit={(event) => {
              event.preventDefault();
              void saveNote();
            }}>
              <label htmlFor="new-info">{t("actions.newInfoLabel")}</label>
              <textarea id="new-info" rows={3} value={newInfo} required
                onChange={(e) => setNewInfo(e.target.value)}
                placeholder={t("actions.newInfoPlaceholder")} />
              <div className="action-row">
                <button type="submit" className="primary" disabled={savingNote || !newInfo.trim()}>
                  {t("actions.newInfoSave")}
                </button>
                <button type="button" onClick={() => setPanel(null)} disabled={savingNote}>
                  {t("common.cancel")}
                </button>
              </div>
            </form>
            {savedNote ? (
              <div className="saved-note">
                <p className="note" role="status">{t("actions.newInfoSaveHint")}</p>
                <blockquote>{savedNote.text}</blockquote>
                {confirmingReanalyze ? (
                  <div className="confirm-box" role="alertdialog" aria-label={t("actions.newInfoReanalyze")}>
                    <p>{t("actions.newInfoReanalyzeConfirm")}</p>
                    <div className="action-row">
                      <button type="button" className="primary" disabled={busy}
                        onClick={() => {
                          const sequence = savedNote.sequence;
                          void onAction(() =>
                            localApi.analyze(thread.thread_id, { supplementSequence: sequence }));
                          setConfirmingReanalyze(false);
                        }}>
                        {t("actions.newInfoReanalyzeCta")}
                      </button>
                      <button type="button" onClick={() => setConfirmingReanalyze(false)} disabled={busy}>
                        {t("common.cancel")}
                      </button>
                    </div>
                  </div>
                ) : (
                  <button type="button" onClick={() => setConfirmingReanalyze(true)} disabled={busy}>
                    {t("actions.newInfoReanalyze")}
                  </button>
                )}
              </div>
            ) : null}
          </div>
        ) : null}

        {panel === "angle" ? (
          <form className="action-form" onSubmit={(event) => {
            event.preventDefault();
            void onAction(() => localApi.analyze(thread.thread_id, { angle: angle.trim() }));
          }}>
            <h4>{t("actions.anotherAngle")}</h4>
            <label htmlFor="angle-input">{t("actions.angleLabel")}</label>
            <input id="angle-input" value={angle} required
              onChange={(e) => setAngle(e.target.value)}
              placeholder={t("actions.anglePlaceholder")} />
            <p className="muted">{t("actions.angleHint")}</p>
            <div className="action-row">
              <button type="submit" className="primary" disabled={busy || !angle.trim()}>
                {t("actions.angleCta")}
              </button>
              <button type="button" onClick={() => setPanel(null)} disabled={busy}>
                {t("common.cancel")}
              </button>
            </div>
          </form>
        ) : null}
      </div>
    </div>
  );
}

export function Workspace({ id }: { id: string }) {
  const t = useTranslations();
  const locale = useLocale();
  const [thread, setThread] = useState<ThreadView | null>(null);
  const [error, setError] = useState("");
  const [loadError, setLoadError] = useState("");
  const [busy, setBusy] = useState(false);
  // R6: recovery progress is action-specific — ordinary workspace
  // actions never show a charged-call progress message
  const [recoveryAction, setRecoveryAction] = useState<
    "recovery-confirm" | "recovery-resume" | null>(null);
  const [note, setNote] = useState("");
  const [outcome, setOutcome] = useState("");
  const dateLocale = locale === "en" ? "en-US" : locale;

  const load = useCallback(async () => {
    try {
      const data = await localApi.getThread(id);
      setThread(data.thread);
      setLoadError("");
    } catch (err) {
      setLoadError(err instanceof Error ? err.message : "Unable to load Decision");
    }
  }, [id]);

  useEffect(() => { void load(); }, [load]);

  // html lang follows the CONTENT language, not the UI locale: the
  // structured read declares its language; fall back to script detection
  // over the decision text (UI-PARITY-006).
  const contentLang = useMemo(() => {
    if (!thread) return locale;
    const latest = thread.reads.length > 0 ? thread.reads[thread.reads.length - 1] : null;
    const readLanguage = latest && !latest.legacy ? latest.read.language : undefined;
    return workspaceContentLanguage({
      readLanguage,
      decisionText: `${thread.title ?? ""}\n${thread.problem ?? ""}`,
      uiLocale: locale,
    });
  }, [thread, locale]);

  useEffect(() => {
    const previous = document.documentElement.lang;
    document.documentElement.lang = contentLang;
    return () => { document.documentElement.lang = previous; };
  }, [contentLang]);

  async function action(run: () => Promise<{ thread: ThreadView }>) {
    setBusy(true);
    setError("");
    setNote("");
    try {
      const data = await run();
      setThread(data.thread);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Action failed");
    } finally {
      setBusy(false);
    }
  }

  if (loadError && !thread) {
    return (
      <Shell>
        <div className="panel">
          <h1>{t("common.notFoundTitle")}</h1>
          <ErrorNote message={loadError} />
          <div className="action-row">
            <button type="button" onClick={() => void load()}>{t("common.retry")}</button>
            <a className="button-link" href="/" onClick={(event) => linkHandler(event, "/")}>
              {t("common.backHome")}
            </a>
          </div>
        </div>
      </Shell>
    );
  }
  if (!thread) {
    return (
      <Shell>
        <WorkingLine label={t("common.loading")} />
      </Shell>
    );
  }

  const latest = thread.reads.length > 0 ? thread.reads[thread.reads.length - 1] : null;
  const earlierReads = thread.reads.slice(0, -1);
  const statusLabel = t(statusKey(thread.phase));

  return (
    <Shell>
      <article className="panel workspace" aria-labelledby="workspace-heading">
        <p className="eyebrow">{t("read.heading")}</p>
        <h1 id="workspace-heading">{thread.title || t("common.untitled")}</h1>
        <p className="status-line">
          <span className="status-value">{statusLabel}</span>
          {thread.paused ? <span className="badge badge-muted">{t("status.paused")}</span> : null}
        </p>
        <h2 className="section-title">{t("status.problem")}</h2>
        <ProblemBlock problem={thread.problem ?? ""} t={t} />
        {error ? <ErrorNote message={error} /> : null}
        {note ? <p className="note" role="status">{note}</p> : null}

        {thread.recovered_from_receipt || thread.pending_disclosures?.length
          || thread.pending_request ? (
          <RecoveryBanners
            t={t}
            busy={busy}
            activeAction={recoveryAction}
            disclosures={thread.pending_disclosures ?? []}
            pendingRequest={thread.pending_request ?? null}
            recoveredFromReceipt={thread.recovered_from_receipt}
            onConfirm={(disclosure) => {
              // R5/R6: send the PRESERVED replay context AND the
              // server-returned marker identity together with the
              // strict boolean true; a failure surfaces via error and
              // the marker stays. R7: the Promise is returned so the
              // click guard stays claimed until it settles.
              setRecoveryAction("recovery-confirm");
              return action(() => localApi.analyze(
                id, confirmAnalyzeRequest(disclosure.context,
                                          disclosure.marker)))
                .finally(() => setRecoveryAction(null));
            }}
            onResume={() => {
              const pending = thread.pending_request;
              setRecoveryAction("recovery-resume");
              return action(() => localApi.analyze(id, {
                ...(pending?.angle ? { angle: pending.angle } : {}),
                ...(pending?.supplement_sequence != null
                  ? { supplementSequence: pending.supplement_sequence }
                  : {}),
              }))
                .finally(() => setRecoveryAction(null));
            }}
          />
        ) : null}

        {thread.reads.length === 0 ? (
          <div className="action-area" aria-busy={busy}>
            {thread.phase === "draft" ? (
              <>
                <button type="button" className="primary" disabled={busy}
                  onClick={() => void action(() => localApi.analyze(id))}>
                  {busy ? t("actions.analyzing") : t("actions.analyzeCta")}
                </button>
                {busy ? <WorkingLine label={t("actions.analyzing")} /> : null}
              </>
            ) : null}
          </div>
        ) : null}

        {latest ? (
          <section className="result" aria-labelledby="current-read-heading">
            <h2 id="current-read-heading" className="section-title">{t("read.heading")}</h2>
            {latest.legacy ? (
              <LegacyReadBlock read={latest} t={t} dateLocale={dateLocale} />
            ) : (
              <StructuredReadBlock read={latest.read} revision={latest.revision} occurredAt={latest.occurred_at}
                prefix={`read-${latest.sequence}`}
                angle={latest.angle}
                basedOnSupplement={latest.based_on_supplement_sequence !== undefined
                  ? thread.supplements.find((s) => s.sequence === latest.based_on_supplement_sequence) ?? null
                  : null}
                t={t} dateLocale={dateLocale} />
            )}
          </section>
        ) : null}

        {earlierReads.length > 0 ? (
          <details className="history-details">
            <summary>{t("read.historyHeading")} ({earlierReads.length})</summary>
            {earlierReads.slice().reverse().map((read, index) => (
              read.legacy ? (
                <LegacyReadBlock key={read.sequence} read={read} t={t} dateLocale={dateLocale} />
              ) : (
                <StructuredReadBlock key={read.sequence} read={read.read} revision={read.revision} occurredAt={read.occurred_at}
                  prefix={`read-${read.sequence}`}
                  angle={read.angle}
                  basedOnSupplement={read.based_on_supplement_sequence !== undefined
                    ? thread.supplements.find((s) => s.sequence === read.based_on_supplement_sequence) ?? null
                    : null}
                  t={t} dateLocale={dateLocale} />
              )
            ))}
          </details>
        ) : null}

        <ActionPanels
          thread={thread}
          onAction={action}
          busy={busy}
          t={t}
        />

        {thread.decision?.choice ? (
          <section className="result" aria-labelledby="decision-heading">
            <h2 id="decision-heading" className="section-title">{t("actions.decisionLabel")}</h2>
            <p className="recorded">{thread.decision.choice}</p>
            {thread.decision.rationale ? <p className="muted">{thread.decision.rationale}</p> : null}
            <p className="note" role="status">{t("actions.decideDone")}</p>
            {!thread.outcome?.summary ? (
              <form className="action-form" onSubmit={(event) => {
                event.preventDefault();
                void action(() => localApi.outcome(id, outcome.trim()));
              }}>
                <label htmlFor="outcome-input">{t("actions.outcomeLabel")}</label>
                <textarea id="outcome-input" rows={3} value={outcome} required
                  onChange={(e) => setOutcome(e.target.value)}
                  placeholder={t("actions.outcomePlaceholder")} />
                <button type="submit" className="primary" disabled={busy || !outcome.trim()}>
                  {t("actions.recordOutcomeCta")}
                </button>
              </form>
            ) : null}
          </section>
        ) : null}

        {thread.outcome?.summary ? (
          <section className="result" aria-labelledby="outcome-heading">
            <h2 id="outcome-heading" className="section-title">{t("actions.outcomeLabel")}</h2>
            <p className="recorded">{thread.outcome.summary}</p>
            {!thread.review?.summary ? (
              <button type="button" className="primary" disabled={busy}
                onClick={() => void action(() => localApi.review(id))}>
                {busy ? t("actions.reviewing") : t("actions.reviewCta")}
              </button>
            ) : null}
            {busy && !thread.review?.summary ? <WorkingLine label={t("actions.reviewing")} /> : null}
          </section>
        ) : null}

        {thread.review?.summary ? (
          <section className="result" aria-labelledby="review-heading">
            <h2 id="review-heading" className="section-title">{t("actions.reviewCta")}</h2>
            <p className="muted">
              <span className="badge badge-muted">{t("common.legacyBadge")}</span>
              {" "}
              {t("read.legacyNote")}
            </p>
            <p className="recorded legacy-text">{thread.review.summary}</p>
            <p className="note" role="status">{t("actions.reviewDone")}</p>
          </section>
        ) : null}
      </article>
    </Shell>
  );
}
