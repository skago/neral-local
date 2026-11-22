"use client";

import { useState } from "react";
import type { RegressionResult, RegressionRun } from "../../../types";
import { pcosService } from "../../../services/pcosService";
import styles from "../../../PcosMvp.module.css";

type DraftReview = { verdict: "approved" | "needs_revision" | "rejected"; score: string; notes: string };

export function PromptHumanReview({ runs, onSaved }: { runs: RegressionRun[]; onSaved?: () => void | Promise<void> }) {
  const [runId, setRunId] = useState("");
  const [results, setResults] = useState<RegressionResult[]>([]);
  const [drafts, setDrafts] = useState<Record<string, DraftReview>>({});
  const [busyId, setBusyId] = useState<string | null>(null);
  const [error, setError] = useState("");

  async function inspect(selected: string) {
    setRunId(selected); setError("");
    if (!selected) { setResults([]); return; }
    try {
      const rows = await pcosService.listRegressionResults(selected);
      setResults(rows);
      setDrafts(Object.fromEntries(rows.map((row) => [row.result_id, {
        verdict: row.human_review?.verdict ?? "approved",
        score: row.human_review?.score === null || row.human_review?.score === undefined ? "" : String(row.human_review.score),
        notes: row.human_review?.notes ?? "",
      }])));
    } catch (caught) { setError(caught instanceof Error ? caught.message : "Could not load results / 无法加载逐条结果"); }
  }

  async function save(row: RegressionResult) {
    const draft = drafts[row.result_id];
    if (!draft) return;
    setBusyId(row.result_id); setError("");
    try {
      const score = draft.score.trim() === "" ? null : Number(draft.score);
      const review = await pcosService.saveRegressionHumanReview(row.result_id, {
        verdict: draft.verdict, score, notes: draft.notes.trim() || null,
      });
      setResults((current) => current.map((item) => item.result_id === row.result_id ? { ...item, human_review: review } : item));
      await onSaved?.();
    } catch (caught) { setError(caught instanceof Error ? caught.message : "Could not save review / 无法保存人工评审"); }
    finally { setBusyId(null); }
  }

  return <section className={styles.adminPanel} aria-label="Human regression review">
    <h2>Human review / 人工评审</h2>
    <p>Review every case output independently. Human decisions are stored beside, and never replace, automated evidence. / 对每个用例输出独立评审。人工结论与自动证据并列保存，不会覆盖自动证据。</p>
    <label className={styles.adminReviewRunPicker}>Regression run / 回归运行
      <select value={runId} onChange={(event) => void inspect(event.target.value)}>
        <option value="">Select a run / 选择运行</option>
        {runs.map((run) => <option key={run.run_id} value={run.run_id}>{new Date(run.created_at).toLocaleString()} · {run.baseline_version} → {run.candidate_version} · {run.status}</option>)}
      </select>
    </label>
    {error ? <p className={styles.fieldError} role="alert">{error}</p> : null}
    {runId && !results.length ? <p>No persisted case results. Runs created before human-review support contain aggregate evidence only. / 没有已持久化的逐条结果；人工评审功能上线前创建的运行仅有汇总证据。</p> : null}
    <div className={styles.adminReviewList}>{results.map((row) => {
      const draft = drafts[row.result_id] ?? { verdict: "approved", score: "", notes: "" };
      return <article key={row.result_id}>
        <header><div><strong>{row.case_key}</strong><span>{row.prompt_version} · auto {row.final_score.toFixed(2)} · {row.format_valid ? "format valid / 格式有效" : "format invalid / 格式无效"}</span></div>{row.human_review ? <span className={styles.statusPill}>Reviewed / 已评审</span> : <span>Pending / 待评审</span>}</header>
        {row.error_code ? <p className={styles.fieldError}>{row.error_code}</p> : null}
        <details><summary>Output and automatic evidence / 输出与自动证据</summary><pre>{JSON.stringify(row.output_json, null, 2)}</pre><small>{row.issues_json.length ? row.issues_json.join(", ") : "No automatic issues / 无自动问题"}</small></details>
        <div className={styles.adminReviewForm}>
          <label>Verdict / 结论<select value={draft.verdict} onChange={(event) => setDrafts({ ...drafts, [row.result_id]: { ...draft, verdict: event.target.value as DraftReview["verdict"] } })}><option value="approved">Approved / 通过</option><option value="needs_revision">Needs revision / 需修改</option><option value="rejected">Rejected / 拒绝</option></select></label>
          <label>Score 0–100 / 评分<input type="number" min={0} max={100} value={draft.score} onChange={(event) => setDrafts({ ...drafts, [row.result_id]: { ...draft, score: event.target.value } })}/></label>
          <label>Notes / 备注<textarea maxLength={4000} value={draft.notes} onChange={(event) => setDrafts({ ...drafts, [row.result_id]: { ...draft, notes: event.target.value } })}/></label>
          <button type="button" disabled={busyId === row.result_id || (draft.score !== "" && (Number(draft.score) < 0 || Number(draft.score) > 100))} onClick={() => void save(row)}>{busyId === row.result_id ? "Saving… / 保存中…" : "Save review / 保存评审"}</button>
        </div>
      </article>;
    })}</div>
  </section>;
}
