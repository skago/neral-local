"use client";
import { useCallback, useEffect, useState } from "react";
import type { EvaluationDatasetSummary, PromptTemplate, RegressionJob } from "../../../types";
import { pcosService } from "../../../services/pcosService";
import styles from "../../../PcosMvp.module.css";

const models = ["deepseek-flash", "deepseek-v4-pro", "gpt-4.1-mini"];
export function PromptRegressionRunner({ promptKey, versions, onCompleted }: { promptKey: string; versions: PromptTemplate[]; onCompleted: () => void }) {
  const [datasets, setDatasets] = useState<EvaluationDatasetSummary[]>([]), [jobs, setJobs] = useState<RegressionJob[]>([]);
  const [baseline, setBaseline] = useState(""), [candidate, setCandidate] = useState(""), [dataset, setDataset] = useState("");
  const [model, setModel] = useState(models[0]), [judge, setJudge] = useState(""), [maxCases, setMaxCases] = useState(5);
  const [busy, setBusy] = useState(false), [error, setError] = useState("");
  const [config, setConfig] = useState<{ cost_limit: number; timeout_seconds: number; models: Array<{ model: string; input_per_million_usd: number; output_per_million_usd: number }> } | null>(null);
  const load = useCallback(async () => { const [all, recent, settings] = await Promise.all([pcosService.listEvaluationDatasets(promptKey), pcosService.listRegressionJobs(promptKey), pcosService.getRegressionConfig()]); const published = all.filter((item) => item.status === "published"); setDatasets(published); setJobs(recent); setConfig(settings); setDataset((value) => published.some((item) => item.dataset_id === value) ? value : published[0]?.dataset_id ?? ""); }, [promptKey]);
  useEffect(() => { setBaseline(versions.find((item) => item.status === "active")?.version ?? versions[0]?.version ?? ""); setCandidate(versions.find((item) => item.status === "draft")?.version ?? ""); void load().catch((caught) => setError(caught instanceof Error ? caught.message : "Could not load regression jobs / 无法加载回归任务")); }, [load, versions]);
  useEffect(() => { if (!jobs.some((job) => ["queued", "running"].includes(job.status))) return; const timer = window.setInterval(() => void load().then(onCompleted), 2000); return () => window.clearInterval(timer); }, [jobs, load, onCompleted]);
  const selected = datasets.find((item) => item.dataset_id === dataset), planned = maxCases * 2 * (judge ? 2 : 1);
  const estimate = [model, ...(judge ? [judge] : [])].reduce((total, name) => { const rate = config?.models.find((item) => item.model === name); return total + maxCases * 2 * (((rate?.input_per_million_usd ?? 0) * .002) + ((rate?.output_per_million_usd ?? 0) * .001)); }, 0);
  async function submit() { if (!baseline || !candidate || baseline === candidate || !dataset || !window.confirm(`Queue up to ${planned} paid requests (~$${estimate.toFixed(4)}) using dataset ${selected?.version}? / 将使用数据集 ${selected?.version} 排队最多 ${planned} 次付费请求（约 $${estimate.toFixed(4)}），确认？`)) return; setBusy(true); setError(""); try { await pcosService.createRegressionJob({ prompt_key: promptKey, baseline_version: baseline, candidate_version: candidate, dataset_id: dataset, model, judge_model: judge || null, max_cases: maxCases }); await load(); } catch (caught) { setError(caught instanceof Error ? caught.message : "Could not queue regression / 无法排队回归任务"); } finally { setBusy(false); } }
  return <section className={styles.adminPanel} aria-label="Regression runner"><h2>Run regression / 运行回归</h2><p>Compare stored Prompt versions against an immutable Published dataset. Running jobs cannot be cancelled. / 使用不可变的已发布数据集对比存储的 Prompt 版本。运行中的任务无法取消。</p>{error ? <p className={styles.fieldError} role="alert">{error}</p> : null}<div className={styles.adminRegressionForm}>
    <label>Baseline / 基准<select value={baseline} onChange={(event) => setBaseline(event.target.value)}>{versions.map((item) => <option key={item.prompt_id}>{item.version}</option>)}</select></label>
    <label>Candidate / 候选<select value={candidate} onChange={(event) => setCandidate(event.target.value)}><option value="">Select Draft / 选择草稿</option>{versions.filter((item) => item.status === "draft").map((item) => <option key={item.prompt_id}>{item.version}</option>)}</select></label>
    <label>Published dataset / 已发布数据集<select value={dataset} onChange={(event) => setDataset(event.target.value)}>{datasets.map((item) => <option value={item.dataset_id} key={item.dataset_id}>{item.version} · {item.case_count} cases / 个用例</option>)}</select></label>
    <label>Model / 模型<select value={model} onChange={(event) => setModel(event.target.value)}>{models.map((item) => <option key={item}>{item}</option>)}</select></label>
    <label>Judge / 评判<select value={judge} onChange={(event) => setJudge(event.target.value)}><option value="">Disabled / 禁用</option>{models.map((item) => <option key={item}>{item}</option>)}</select></label>
    <label>Cases / 用例数<input type="number" min={1} max={selected?.case_count ?? 100} value={maxCases} onChange={(event) => setMaxCases(Number(event.target.value))}/></label>
  </div><p>{planned} maximum requests / 最大请求数 · estimated ${estimate.toFixed(4)} / 预估成本 · server ceiling ${(config?.cost_limit ?? 1).toFixed(2)} / 服务端上限 · {Math.round((config?.timeout_seconds ?? 1800) / 60)} minute timeout / 分钟超时</p><button className={styles.primaryButton} disabled={busy || !candidate || baseline === candidate || !dataset} type="button" onClick={() => void submit()}>{busy ? "Queueing… / 排队中…" : "Review cost and queue / 确认成本并排队"}</button>
  <h3>Recent jobs / 最近任务</h3>{jobs.length ? <div className={styles.adminJobList}>{jobs.map((job) => <article key={job.job_id}><div>
          <strong>{job.baseline_version} → {job.candidate_version}</strong>
          <span>{job.status} · {job.progress_completed}/{job.max_cases * 2} outputs / 输出 · {job.api_requests} API · {job.cache_hits} cache / 缓存</span>
          {(() => {
            const total = job.max_cases * 2;
            const percent = total > 0 ? Math.round((job.progress_completed / total) * 100) : 0;
            const barClass = job.status === "completed" ? styles.progressBarCompleted : job.status === "failed" || job.status === "cancelled" || job.status === "interrupted" ? styles.progressBarFailed : job.status === "queued" ? styles.progressBarQueued : "";
            return <div className={styles.adminJobProgress} role="progressbar" aria-valuenow={percent} aria-valuemin={0} aria-valuemax={100}><div className={`${styles.adminJobProgressFill} ${barClass}`} style={{ width: `${percent}%` }} /></div>;
          })()}
          <small>{job.dataset_version} · {job.model} · ${job.actual_cost.toFixed(6)}{job.error_code ? ` · ${job.error_code}` : ""}</small>
        </div>{job.status === "queued" ? <button type="button" onClick={() => void pcosService.cancelRegressionJob(job.job_id).then(load)}>Cancel queued / 取消排队</button> : null}{["failed", "interrupted", "cancelled"].includes(job.status) ? <button type="button" onClick={() => void pcosService.retryRegressionJob(job.job_id).then(load)}>Retry / 重试</button> : null}</article>)}</div> : <p>No regression jobs yet. / 暂无回归任务。</p>}</section>;
}
