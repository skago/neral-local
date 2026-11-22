"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { pcosService } from "../../services/pcosService";
import type { AdminAnalytics, AgentTraceDetail, AgentTraceSummary, PromptFeedbackStats, PromptOverview, PromptReleaseReadiness, PromptTemplate, RegressionAnalytics, RegressionRun } from "../../types";
import { EmptyState, ErrorState, LoadingState } from "../ui/AsyncState";
import { PromptNavigation } from "./prompt/PromptNavigation";
import { PromptDatasetManager } from "./prompt/PromptDatasetManager";
import { PromptVersionCompare } from "./prompt/PromptVersionCompare";
import { PromptVersionEditor, type PromptDraftInput } from "./prompt/PromptVersionEditor";
import { PromptVersionList } from "./prompt/PromptVersionList";
import { PromptRegressionRunner } from "./prompt/PromptRegressionRunner";
import { PromptHumanReview } from "./prompt/PromptHumanReview";
import styles from "../../PcosMvp.module.css";

type AdminTab = "versions" | "compare" | "datasets" | "quality" | "feedback" | "usage" | "traces";
type EditorState = { mode: "create" | "edit" | "clone"; source: PromptTemplate | null } | null;
const tabs: Array<{ id: AdminTab; label: string }> = [
  { id: "versions", label: "Versions / 版本" }, { id: "compare", label: "Compare / 对比" },
  { id: "datasets", label: "Datasets / 数据集" },
  { id: "quality", label: "Quality / 质量" }, { id: "feedback", label: "Feedback / 反馈" },
  { id: "usage", label: "Usage / 用量" }, { id: "traces", label: "Traces / 追踪" },
];

export function PromptAdminPage() {
  const [allowed, setAllowed] = useState<boolean | null>(null);
  const [prompts, setPrompts] = useState<PromptOverview[]>([]);
  const [selected, setSelected] = useState("");
  const [query, setQuery] = useState("");
  const [tab, setTab] = useState<AdminTab>("versions");
  const [versions, setVersions] = useState<PromptTemplate[]>([]);
  const [selectedVersionId, setSelectedVersionId] = useState<string | null>(null);
  const [editor, setEditor] = useState<EditorState>(null);
  const [editorDirty, setEditorDirty] = useState(false);
  const [datasetDirty, setDatasetDirty] = useState(false);
  const [compareBase, setCompareBase] = useState("");
  const [compareCandidate, setCompareCandidate] = useState("");
  const [changesOnly, setChangesOnly] = useState(true);
  const [feedback, setFeedback] = useState<PromptFeedbackStats[]>([]);
  const [usage, setUsage] = useState<AdminAnalytics | null>(null);
  const [regressionRuns, setRegressionRuns] = useState<RegressionRun[]>([]);
  const [regressionAnalytics, setRegressionAnalytics] = useState<RegressionAnalytics | null>(null);
  const [readiness, setReadiness] = useState<Record<string, PromptReleaseReadiness>>({});
  const [traces, setTraces] = useState<AgentTraceSummary[]>([]);
  const [traceDetail, setTraceDetail] = useState<AgentTraceDetail | null>(null);
  const [dates, setDates] = useState({ from: "", to: "" });
  const [loadingVersions, setLoadingVersions] = useState(false);
  const [loadingPanel, setLoadingPanel] = useState(false);
  const [busyId, setBusyId] = useState<string | null>(null);
  const [error, setError] = useState("");
  const [panelError, setPanelError] = useState("");
  const [notice, setNotice] = useState("");
  const [urlReady, setUrlReady] = useState(false);
  // Guards against stale async completions when the user rapidly switches
  // prompts or changes date filters. Each call increments the counter; only
  // the latest call is allowed to write state. Same pattern as usePcosResource.
  const versionsRequestId = useRef(0);
  const panelRequestId = useRef(0);

  const replaceLocation = useCallback((promptKey: string, nextTab: AdminTab) => {
    if (typeof window === "undefined") return;
    const params = new URLSearchParams(window.location.search);
    if (promptKey) params.set("prompt", promptKey); else params.delete("prompt");
    params.set("tab", nextTab);
    window.history.replaceState(null, "", `${window.location.pathname}?${params}`);
  }, []);

  const loadOverview = useCallback(async () => {
    const rows = await pcosService.listPromptOverview();
    setPrompts(rows);
    setSelected((current) => {
      const requested = typeof window === "undefined" ? "" : new URLSearchParams(window.location.search).get("prompt") ?? "";
      return rows.some((item) => item.prompt_key === current) ? current : rows.some((item) => item.prompt_key === requested) ? requested : rows[0]?.prompt_key ?? "";
    });
  }, []);

  useEffect(() => {
    if (typeof window !== "undefined") {
      const requestedTab = new URLSearchParams(window.location.search).get("tab") as AdminTab | null;
      if (tabs.some((item) => item.id === requestedTab)) setTab(requestedTab as AdminTab);
    }
    void pcosService.getPromptAdminAccess()
      .then((access) => {
        setAllowed(access.allowed);
        return access.allowed ? loadOverview() : undefined;
      })
      .catch(() => setAllowed(false))
      .finally(() => setUrlReady(true));
  }, [loadOverview]);

  const loadVersions = useCallback(async () => {
    if (!selected) return;
    const currentId = ++versionsRequestId.current;
    setLoadingVersions(true); setError("");
    try {
      const history = await pcosService.listPromptVersions(selected);
      if (currentId !== versionsRequestId.current) return;
      setVersions(history);
      const active = history.find((item) => item.status === "active") ?? history[0];
      setSelectedVersionId((current) => history.some((item) => item.prompt_id === current) ? current : active?.prompt_id ?? null);
      setCompareBase((current) => history.some((item) => item.prompt_id === current) ? current : active?.prompt_id ?? "");
      setCompareCandidate((current) => history.some((item) => item.prompt_id === current) ? current : history.find((item) => item.status === "draft")?.prompt_id ?? active?.prompt_id ?? "");
    } catch (caught) {
      if (currentId !== versionsRequestId.current) return;
      setError(message(caught, "Unable to load Prompt versions"));
    } finally {
      if (currentId === versionsRequestId.current) {
        setLoadingVersions(false);
      }
    }
  }, [selected]);

  const loadPanelData = useCallback(async () => {
    if (!selected) return;
    const currentId = ++panelRequestId.current;
    setLoadingPanel(true); setPanelError("");
    const results = await Promise.allSettled([
      pcosService.getPromptFeedbackStats(selected, undefined, dates.from, dates.to),
      pcosService.getAdminUsageAnalytics(dates.from, dates.to),
      pcosService.listRegressionRuns(selected), pcosService.getRegressionAnalytics(selected),
      pcosService.listAgentTraces(),
    ]);
    if (currentId !== panelRequestId.current) return;
    if (results[0].status === "fulfilled") setFeedback(results[0].value);
    if (results[1].status === "fulfilled") setUsage(results[1].value);
    if (results[2].status === "fulfilled") setRegressionRuns(results[2].value);
    if (results[3].status === "fulfilled") setRegressionAnalytics(results[3].value);
    if (results[4].status === "fulfilled") setTraces(results[4].value);
    const failures = results.filter((result) => result.status === "rejected").length;
    if (failures) setPanelError(`${failures} analytics source${failures === 1 ? "" : "s"} could not be loaded. Version operations remain available.`);
    if (currentId === panelRequestId.current) {
      setLoadingPanel(false);
    }
  }, [selected, dates.from, dates.to]);

  useEffect(() => {
    setEditor(null); setEditorDirty(false); setVersions([]); setSelectedVersionId(null);
    void loadVersions();
  }, [selected, loadVersions]);
  useEffect(() => { void loadPanelData(); }, [loadPanelData]);
  useEffect(() => { if (urlReady) replaceLocation(selected, tab); }, [selected, tab, replaceLocation, urlReady]);

  const active = useMemo(() => versions.find((item) => item.status === "active"), [versions]);
  const selectedVersion = versions.find((item) => item.prompt_id === selectedVersionId) ?? null;
  const loadReadiness = useCallback(async () => {
    const drafts = versions.filter((item) => item.status === "draft");
    const results = await Promise.allSettled(
      drafts.map((item) => pcosService.getPromptReleaseReadiness(item.prompt_id)),
    );
    setReadiness(Object.fromEntries(
      results.flatMap((result, index) => (
        result.status === "fulfilled" ? [[drafts[index].prompt_id, result.value]] : []
      )),
    ));
  }, [versions]);

  useEffect(() => {
    void loadReadiness();
  }, [loadReadiness, regressionRuns]);

  function canLeaveEditor() {
    if (!editorDirty && !datasetDirty) return true;
    return window.confirm(datasetDirty ? "Discard unsaved dataset changes? / 放弃未保存的数据集修改？" : "Discard unsaved Prompt changes? / 放弃未保存的 Prompt 修改？");
  }
  function choosePrompt(key: string) { if (key !== selected && canLeaveEditor()) setSelected(key); }
  function chooseTab(next: AdminTab) { if (next === tab || canLeaveEditor()) { setTab(next); replaceLocation(selected, next); } }

  async function saveDraft(value: PromptDraftInput) {
    if (!editor) return;
    setBusyId(editor.source?.prompt_id ?? "new"); setError(""); setNotice("");
    try {
      if (editor.mode === "edit" && editor.source) {
        await pcosService.updatePromptVersion(editor.source.prompt_id, {
          template: value.template, variables: value.variables, description: value.description,
          model_hint: value.model_hint, expected_updated_at: editor.source.updated_at,
        });
        setNotice(`${editor.source.version} saved. / 已保存`);
      } else {
        await pcosService.createPromptVersion({ prompt_key: selected, version: value.version, status: "draft", template: value.template, variables: value.variables, description: value.description, model_hint: value.model_hint });
        setNotice(`Draft ${value.version} created. / 草稿已创建`);
      }
      setEditorDirty(false); setEditor(null); await Promise.all([loadOverview(), loadVersions()]);
    } catch (caught) { setError(message(caught, "Could not save Prompt draft / 无法保存 Prompt 草稿")); throw caught; }
    finally { setBusyId(null); }
  }

  async function transition(item: PromptTemplate, action: "activate" | "archive") {
    const latest = regressionRuns.find((run) => run.candidate_version === item.version);
    const warning = action === "activate" && latest?.status !== "PASS" ? "No recent PASS regression evidence exists for this version. / 该版本没有最近的 PASS 回归证据。 " : "";
    if (!window.confirm(`${warning}${action === "activate" ? `Activate ${item.version} and archive the current active version? / 激活 ${item.version} 并归档当前活跃版本？` : `Archive ${item.version}? / 归档 ${item.version}？`}`)) return;
    setBusyId(item.prompt_id); setError(""); setNotice("");
    try {
      if (action === "activate") {
        const release = readiness[item.prompt_id];
        if (!release?.ready) throw new Error(`Activation blocked: ${(release?.blockers ?? ["release_evidence.loading"]).join(", ")}`);
        await pcosService.activatePromptVersion(item, release);
      }
      else await pcosService.updatePromptVersion(item.prompt_id, { status: "archived", expected_updated_at: item.updated_at });
      setNotice(`${item.version} ${action === "activate" ? "is now active / 已激活" : "was archived / 已归档"}.`);
      await Promise.all([loadOverview(), loadVersions()]);
    } catch (caught) { setError(message(caught, "Lifecycle update failed / 生命周期更新失败")); }
    finally { setBusyId(null); }
  }

  async function deleteVersion(item: PromptTemplate) {
    if (!window.confirm(`Delete ${item.version}? This cannot be undone. / 删除 ${item.version}？此操作不可撤销。`)) return;
    setBusyId(item.prompt_id); setError(""); setNotice("");
    try { await pcosService.deletePromptVersion(item.prompt_id); setNotice(`${item.version} deleted. / 已删除`); await Promise.all([loadOverview(), loadVersions()]); }
    catch (caught) { setError(message(caught, "Could not delete Prompt version / 无法删除 Prompt 版本")); }
    finally { setBusyId(null); }
  }

  async function inspectTrace(traceId: string) {
    setPanelError("");
    try { setTraceDetail(await pcosService.getAgentTrace(traceId)); }
    catch (caught) { setPanelError(message(caught, "Could not load trace / 无法加载追踪")); }
  }

  if (allowed === null) return <LoadingState label="Checking owner access… / 正在校验 Owner 权限…" />;
  if (!allowed) return <ErrorState message="Owner access required. This console is restricted to platform owners. / 需要 Owner 权限。此控制台仅限平台管理员使用。" />;
  if (!prompts.length) return <EmptyState title="No prompts yet / 暂无 Prompt" detail="Seed prompt templates before using this console. / 使用此控制台前请先初始化 Prompt 模板。" />;

  return <div className={styles.adminConsole}>
    <header className={styles.pageHeader}><div><p className={styles.eyebrow}>Platform Admin / 平台管理</p><h1>Prompt operations / Prompt 运维</h1><p>Edit versioned Prompts, compare changes, review evidence, and activate safely. / 编辑版本化 Prompt、对比变更、审查证据并安全激活。</p></div><button type="button" onClick={() => void Promise.all([loadOverview(), loadVersions(), loadPanelData()])}>Refresh / 刷新</button></header>
    {error ? <p className={styles.fieldError} role="alert">{error}</p> : null}
    {notice ? <p className={styles.notice} role="status">{notice}</p> : null}
    <div className={styles.adminLayout}>
      <PromptNavigation prompts={prompts} selected={selected} query={query} onQuery={setQuery} onSelect={choosePrompt} />
      <main className={styles.adminContent}>
        <section className={styles.adminPromptHeader}>
          <div><p className={styles.eyebrow}>Prompt key / Prompt 键</p><h2>{selected}</h2><p>Active: <strong>{active?.version ?? "none / 无"}</strong> · {versions.length} versions / 个版本</p></div>
          <button className={styles.primaryButton} type="button" disabled={loadingVersions || !active} onClick={() => { if (canLeaveEditor()) { setEditor({ mode: "create", source: active ?? null }); setTab("versions"); } }}>{loadingVersions ? "Loading active… / 加载中…" : "New version / 新建版本"}</button>
        </section>
        <nav className={styles.adminTabs} aria-label="Prompt operations sections">{tabs.map((item) => <button key={item.id} type="button" aria-current={tab === item.id ? "page" : undefined} className={tab === item.id ? styles.adminTabActive : ""} onClick={() => chooseTab(item.id)}>{item.label}</button>)}</nav>
        {panelError ? <p className={styles.adminWarning} role="status">{panelError}</p> : null}

        {tab === "versions" ? <>
          <section className={styles.adminPanel}><div className={styles.adminPanelHeader}><div><h2>Version history / 版本历史</h2><p>Active versions are immutable. Clone them to make changes. / 活跃版本不可变。请克隆后再修改。</p></div></div>
            {loadingVersions ? <LoadingState label="Loading versions… / 加载版本中…" /> : <PromptVersionList versions={versions} readiness={readiness} selectedId={selectedVersionId} busyId={busyId} onView={(item) => { setSelectedVersionId(item.prompt_id); setEditor(null); }} onEdit={(item) => setEditor({ mode: "edit", source: item })} onClone={(item) => setEditor({ mode: "clone", source: item })} onCompare={(item) => { setCompareCandidate(item.prompt_id); setCompareBase(active?.prompt_id ?? versions[0]?.prompt_id ?? ""); chooseTab("compare"); }} onActivate={(item) => void transition(item, "activate")} onArchive={(item) => void transition(item, "archive")} onDelete={(item) => void deleteVersion(item)} />}
          </section>
          {editor ? <PromptVersionEditor key={`${editor.mode}-${editor.source?.prompt_id ?? "new"}`} promptKey={selected} source={editor.source} mode={editor.mode} busy={busyId !== null} onSave={saveDraft} onCancel={() => { if (canLeaveEditor()) { setEditorDirty(false); setEditor(null); } }} onDirtyChange={setEditorDirty} /> : selectedVersion ? <VersionDetail item={selectedVersion} /> : null}
        </> : null}

        {tab === "compare" ? <PromptVersionCompare versions={versions} baseId={compareBase} candidateId={compareCandidate} changesOnly={changesOnly} onBase={setCompareBase} onCandidate={setCompareCandidate} onChangesOnly={setChangesOnly} /> : null}
        {tab === "datasets" ? <PromptDatasetManager agent={selected} onDirtyChange={setDatasetDirty} /> : null}
        {tab === "quality" ? <><PromptRegressionRunner promptKey={selected} versions={versions} onCompleted={loadPanelData}/><QualityPanel analytics={regressionAnalytics} runs={regressionRuns} loading={loadingPanel} /><PromptHumanReview runs={regressionRuns} onSaved={loadReadiness}/></> : null}
        {tab === "feedback" ? <FeedbackPanel rows={feedback} dates={dates} setDates={setDates} /> : null}
        {tab === "usage" ? <UsagePanel usage={usage} loading={loadingPanel} /> : null}
        {tab === "traces" ? <TracePanel traces={traces} detail={traceDetail} loading={loadingPanel} inspect={inspectTrace} /> : null}
      </main>
    </div>
  </div>;
}

function VersionDetail({ item }: { item: PromptTemplate }) { return <section className={styles.adminPanel} aria-label="Prompt version detail"><div className={styles.adminPanelHeader}><div><h2>{item.version}</h2><p><span className={styles.statusPill}>{item.status}</span> · Updated {new Date(item.updated_at).toLocaleString()}</p></div></div><dl className={styles.adminVersionMeta}><dt>Description / 描述</dt><dd>{item.description || "—"}</dd><dt>Model hint / 模型提示</dt><dd>{item.model_hint || "—"}</dd><dt>Variables / 变量</dt><dd><pre>{JSON.stringify(item.variables, null, 2)}</pre></dd></dl><h3>Template / 模板</h3><pre className={styles.adminPromptPreview}>{item.template}</pre></section>; }
function QualityPanel({ analytics, runs, loading }: { analytics: RegressionAnalytics | null; runs: RegressionRun[]; loading: boolean }) { if (loading && !analytics) return <LoadingState label="Loading quality evidence… / 加载质量证据…" />; return <section className={styles.adminPanel}><h2>Quality dashboard / 质量看板</h2><p>Immutable regression evidence. Runs are started outside Slice A. / 不可变回归证据。回归任务从 Quality 面板发起。</p>{analytics ? <><div className={styles.adminMetrics}><Metric label="Runs / 运行次数" value={analytics.total_runs}/><Metric label="Pass rate / 通过率" value={`${analytics.pass_rate}%`}/><Metric label="Candidate quality / 候选质量" value={analytics.average_candidate_score?.toFixed(2) ?? "—"}/><Metric label="Average delta / 平均差异" value={analytics.average_delta === null ? "—" : `${analytics.average_delta >= 0 ? "+" : ""}${analytics.average_delta.toFixed(2)}`}/></div><DataTable headers={["Compared / 对比", "Result / 结果", "Delta / 差异", "Model / 模型", "Cost / 成本", "Created / 创建时间"]} rows={runs.map((run) => [`${run.baseline_version} → ${run.candidate_version}`, run.status, `${run.score_delta >= 0 ? "+" : ""}${run.score_delta.toFixed(2)}`, run.model, `$${run.actual_cost.toFixed(6)}`, new Date(run.created_at).toLocaleString()])}/></> : <p>No regression evidence exists for this Prompt. / 此 Prompt 暂无回归证据。</p>}</section>; }
function FeedbackPanel({ rows, dates, setDates }: { rows: PromptFeedbackStats[]; dates: { from: string; to: string }; setDates: (value: { from: string; to: string }) => void }) { return <section className={styles.adminPanel}><div className={styles.adminPanelHeader}><div><h2>Feedback analytics / 反馈分析</h2><p>Grouped by Prompt version and model. / 按 Prompt 版本和模型分组。</p></div><DateFilter dates={dates} setDates={setDates}/></div>{rows.length ? <DataTable headers={["Version / 版本", "Model / 模型", "Feedback / 反馈数", "Positive / 正面", "Negative / 负面", "Satisfaction / 满意度", "Quality / 质量"]} rows={rows.map((row) => [row.prompt_version, row.model ?? "unknown", row.total_feedback, row.positive, row.negative, `${row.satisfaction_rate}%`, row.average_quality_score ?? "—"])}/> : <p>No feedback in this range. / 此时间范围内无反馈。</p>}</section>; }
function UsagePanel({ usage, loading }: { usage: AdminAnalytics | null; loading: boolean }) { if (loading && !usage) return <LoadingState label="Loading usage… / 加载用量…" />; return <section className={styles.adminPanel}><h2>AI usage / AI 用量</h2>{usage ? <><div className={styles.adminMetrics}><Metric label="Calls / 调用" value={usage.calls}/><Metric label="Tokens / Token" value={(usage.input_tokens + usage.output_tokens).toLocaleString()}/><Metric label="Cost / 成本" value={`$${usage.estimated_cost.toFixed(4)}`}/><Metric label="Degraded / 降级" value={usage.degraded}/></div><DataTable headers={["Agent / 代理", "Calls / 调用", "Success / 成功", "Tokens / Token", "Cost / 成本", "Quality / 质量"]} rows={usage.by_agent.map((row) => [row.label, row.calls, `${row.calls ? Math.round(100 * row.successful / row.calls) : 0}%`, row.input_tokens + row.output_tokens, `$${row.estimated_cost.toFixed(4)}`, row.average_quality_score ?? "—"])}/></> : <p>No usage data available. / 暂无用用量数据。</p>}</section>; }
function TracePanel({ traces, detail, loading, inspect }: { traces: AgentTraceSummary[]; detail: AgentTraceDetail | null; loading: boolean; inspect: (id: string) => Promise<void> }) { return <section className={styles.adminPanel}><h2>Agent traces / Agent 追踪</h2><p>Metadata only. User input and full model output are not stored. / 仅元数据。不存储用户输入和完整模型输出。</p>{loading && !traces.length ? <LoadingState label="Loading traces… / 加载追踪…" /> : traces.length ? <DataTable headers={["Started / 开始", "Root / 根 Agent", "Spans / 跨度", "Duration / 时长", "Status / 状态", "Inspect / 查看"]} rows={traces.map((trace) => [new Date(trace.started_at).toLocaleString(), trace.root_agent.replaceAll("_", " "), trace.span_count, `${trace.total_duration_ms} ms`, trace.status, <button key={trace.trace_id} type="button" onClick={() => void inspect(trace.trace_id)}>View / 查看</button>])}/> : <p>No Agent traces recorded yet. / 暂无 Agent 追踪记录。</p>}{detail ? <div className={styles.adminTraceDetail}><h3>Trace {detail.trace_id.slice(0, 8)}</h3><ol>{detail.spans.map((span) => <li key={span.span_id}><strong>{span.agent_name.replaceAll("_", " ")}</strong><span>{span.span_type} · {span.status} · {span.duration_ms ?? 0} ms</span><small>{span.prompt_version ?? "no prompt"} · {span.model ?? "no model"}</small></li>)}</ol></div> : null}</section>; }
function Metric({ label, value }: { label: string; value: string | number }) { return <div><span>{label}</span><strong>{value}</strong></div>; }
function DateFilter({ dates, setDates }: { dates: { from: string; to: string }; setDates: (value: { from: string; to: string }) => void }) { return <div className={styles.adminDates}><label>From / 起始<input type="date" value={dates.from} onChange={(event) => setDates({ ...dates, from: event.target.value })}/></label><label>To / 结束<input type="date" value={dates.to} onChange={(event) => setDates({ ...dates, to: event.target.value })}/></label></div>; }
function DataTable({ headers, rows }: { headers: string[]; rows: Array<Array<React.ReactNode>> }) { return <div className={styles.adminTableWrap}><table><thead><tr>{headers.map((header) => <th key={header}>{header}</th>)}</tr></thead><tbody>{rows.map((row, index) => <tr key={index}>{row.map((cell, cellIndex) => <td key={cellIndex}>{cell}</td>)}</tr>)}</tbody></table></div>; }
function message(caught: unknown, fallback: string) { return caught instanceof Error ? caught.message : fallback; }
