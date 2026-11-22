"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { pcosService } from "../../../services/pcosService";
import type { EvaluationCase, EvaluationDatasetDetail, EvaluationDatasetSummary } from "../../../types";
import { LoadingState } from "../../ui/AsyncState";
import styles from "../../../PcosMvp.module.css";

const supportedAgents = new Set(["experience_discovery", "pattern_discovery", "input_understanding", "insight_explore", "decision_evaluate"]);

type EditableCase = EvaluationCase & { inputText: string; expectedText: string };
const editable = (item: EvaluationCase): EditableCase => ({ ...item, inputText: JSON.stringify(item.input_json, null, 2), expectedText: JSON.stringify(item.expected_json, null, 2) });

export function PromptDatasetManager({ agent, onDirtyChange }: { agent: string; onDirtyChange?: (dirty: boolean) => void }) {
  const [datasets, setDatasets] = useState<EvaluationDatasetSummary[]>([]);
  const [detail, setDetail] = useState<EvaluationDatasetDetail | null>(null);
  const [cases, setCases] = useState<EditableCase[]>([]);
  const [query, setQuery] = useState("");
  const [newVersion, setNewVersion] = useState("");
  const [loading, setLoading] = useState(false);
  const [busy, setBusy] = useState(false);
  const [dirty, setDirty] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  const load = useCallback(async () => {
    if (!supportedAgents.has(agent)) return;
    setLoading(true); setError("");
    try {
      const rows = await pcosService.listEvaluationDatasets(agent);
      setDatasets(rows);
      const current = rows.find((item) => item.dataset_id === detail?.dataset_id) ?? rows[0];
      if (current) {
        const loaded = await pcosService.getEvaluationDataset(current.dataset_id);
        setDetail(loaded); setCases(loaded.cases.map(editable)); setDirty(false);
      } else { setDetail(null); setCases([]); }
    } catch (caught) { setError(caught instanceof Error ? caught.message : "Could not load datasets"); }
    finally { setLoading(false); }
  }, [agent, detail?.dataset_id]);

  useEffect(() => { setDetail(null); setCases([]); setDirty(false); void load(); }, [agent]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => {
    const warn = (event: BeforeUnloadEvent) => { if (dirty) event.preventDefault(); };
    window.addEventListener("beforeunload", warn); return () => window.removeEventListener("beforeunload", warn);
  }, [dirty]);
  useEffect(() => { onDirtyChange?.(dirty); return () => onDirtyChange?.(false); }, [dirty, onDirtyChange]);

  async function select(item: EvaluationDatasetSummary) {
    if (dirty && !window.confirm("Discard unsaved dataset changes? / 放弃未保存的数据集修改？")) return;
    setLoading(true); setError("");
    try { const loaded = await pcosService.getEvaluationDataset(item.dataset_id); setDetail(loaded); setCases(loaded.cases.map(editable)); setDirty(false); }
    catch (caught) { setError(caught instanceof Error ? caught.message : "Could not load dataset"); }
    finally { setLoading(false); }
  }

  async function clone() {
    if (!detail || !newVersion.trim()) return;
    setBusy(true); setError(""); setNotice("");
    try { const created = await pcosService.createEvaluationDataset(agent, newVersion.trim(), detail.dataset_id); setNewVersion(""); setNotice(`Draft dataset ${created.version} created.`); setDetail(created); setCases(created.cases.map(editable)); setDirty(false); setDatasets(await pcosService.listEvaluationDatasets(agent)); }
    catch (caught) { setError(caught instanceof Error ? caught.message : "Could not clone dataset"); }
    finally { setBusy(false); }
  }

  function parsedCases() {
    return cases.map((item) => {
      const input = JSON.parse(item.inputText) as unknown; const expected = JSON.parse(item.expectedText) as unknown;
      if (!input || Array.isArray(input) || typeof input !== "object") throw new Error(`${item.case_key}: input must be a JSON object`);
      if (!expected || Array.isArray(expected) || typeof expected !== "object") throw new Error(`${item.case_key}: expected must be a JSON object`);
      return { ...item, input_json: input as Record<string, unknown>, expected_json: expected as Record<string, unknown> };
    });
  }

  async function save() {
    if (!detail) return;
    setBusy(true); setError(""); setNotice("");
    try { const saved = await pcosService.updateEvaluationDataset(detail.dataset_id, detail.updated_at, parsedCases()); setDetail(saved); setCases(saved.cases.map(editable)); setDirty(false); setNotice(`${saved.version} saved.`); setDatasets(await pcosService.listEvaluationDatasets(agent)); }
    catch (caught) { setError(caught instanceof Error ? caught.message : "Could not save dataset"); }
    finally { setBusy(false); }
  }

  async function publish() {
    if (!detail || !window.confirm(`Publish dataset ${detail.version}? Published cases become immutable. / 发布数据集 ${detail.version}？发布后用例不可变。`)) return;
    setBusy(true); setError(""); setNotice("");
    try { if (dirty) { setError("Save Draft changes before publishing. / 发布前请先保存草稿修改。"); return; } const saved = await pcosService.publishEvaluationDataset(detail.dataset_id, detail.updated_at); setDetail(saved); setNotice(`${saved.version} published with fingerprint ${saved.fingerprint?.slice(0, 12)}. / 已发布`); setDatasets(await pcosService.listEvaluationDatasets(agent)); }
    catch (caught) { setError(caught instanceof Error ? caught.message : "Could not publish dataset"); }
    finally { setBusy(false); }
  }

  async function remove() {
    if (!detail || !window.confirm(`Delete Draft dataset ${detail.version}? / 删除草稿数据集 ${detail.version}？`)) return;
    setBusy(true); setError("");
    try { await pcosService.deleteEvaluationDataset(detail.dataset_id); setNotice(`${detail.version} deleted.`); setDetail(null); setCases([]); setDirty(false); await load(); }
    catch (caught) { setError(caught instanceof Error ? caught.message : "Could not delete dataset"); }
    finally { setBusy(false); }
  }

  const filtered = useMemo(() => cases.filter((item) => item.case_key.toLowerCase().includes(query.toLowerCase()) || item.inputText.toLowerCase().includes(query.toLowerCase())), [cases, query]);
  if (!supportedAgents.has(agent)) return <section className={styles.adminPanel}><h2>Datasets / 数据集</h2><p>Versioned evaluation datasets are available for the five core Agents. This Prompt does not map to a core Agent. / 版本化评估数据集仅支持五个核心 Agent。此 Prompt 未映射到核心 Agent。</p></section>;
  if (loading && !detail) return <LoadingState label="Loading evaluation datasets… / 加载评估数据集…" />;

  return <div className={styles.adminDatasetLayout}>
    <section className={styles.adminPanel}>
      <div className={styles.adminPanelHeader}><div><h2>Evaluation datasets / 评估数据集</h2><p>Published versions are immutable inputs to reproducible regression runs. / 已发布版本是不可变输入，用于可复现的回归运行。</p></div></div>
      {error ? <p className={styles.fieldError} role="alert">{error}</p> : null}{notice ? <p className={styles.notice} role="status">{notice}</p> : null}
      <div className={styles.adminDatasetVersions}>{datasets.map((item) => <button type="button" key={item.dataset_id} className={detail?.dataset_id === item.dataset_id ? styles.adminDatasetActive : ""} onClick={() => void select(item)}><strong>{item.version}</strong><span>{item.status} · {item.case_count} cases / 个用例</span><small>{item.is_builtin ? "Built-in / 内置" : "Managed / 托管"} · {item.fingerprint?.slice(0, 12) ?? "No fingerprint / 无指纹"}</small></button>)}</div>
      <div className={styles.adminCloneRow}><input aria-label="New dataset version / 新数据集版本" placeholder="1.1.0" value={newVersion} onChange={(event) => setNewVersion(event.target.value)} /><button type="button" disabled={!detail || !newVersion.trim() || busy} onClick={() => void clone()}>Clone as Draft / 克隆为草稿</button></div>
    </section>
    {detail ? <section className={styles.adminPanel}>
      <div className={styles.adminPanelHeader}><div><h2>{detail.version}</h2><p>{detail.contract_version} · {detail.status} · {detail.case_count} cases / 个用例</p></div><div className={styles.buttonRow}>{detail.status === "draft" ? <><button className={styles.primaryButton} disabled={!dirty || busy} type="button" onClick={() => void save()}>{busy ? "Saving… / 保存中…" : "Save Draft / 保存草稿"}</button><button type="button" disabled={busy} onClick={() => void publish()}>Publish / 发布</button><button className={styles.dangerButton} type="button" disabled={busy} onClick={() => void remove()}>Delete / 删除</button></> : null}</div></div>
      <div className={styles.adminDatasetToolbar}><input aria-label="Search dataset cases / 搜索数据集用例" placeholder="Search case id or input / 搜索用例 ID 或输入" value={query} onChange={(event) => setQuery(event.target.value)} />{detail.status === "draft" ? <button type="button" onClick={() => { setCases([...cases, editable({ case_key: `case-${cases.length + 1}`, input_json: {}, expected_json: {} })]); setDirty(true); }}>Add case / 添加用例</button> : null}</div>
      <div className={styles.adminCaseList}>{filtered.map((item) => { const index = cases.indexOf(item); return <details key={`${item.case_id ?? "new"}-${index}`}><summary><strong>{item.case_key}</strong><span>{Object.keys(item.input_json).join(", ") || "New case / 新用例"}</span></summary><div className={styles.adminCaseEditor}><label>Case ID / 用例 ID<input disabled={detail.status !== "draft"} value={item.case_key} onChange={(event) => { const next = [...cases]; next[index] = { ...item, case_key: event.target.value }; setCases(next); setDirty(true); }} /></label><label>Input JSON / 输入 JSON<textarea disabled={detail.status !== "draft"} rows={8} value={item.inputText} onChange={(event) => { const next = [...cases]; next[index] = { ...item, inputText: event.target.value }; setCases(next); setDirty(true); }} /></label><label>Expected JSON / 期望 JSON<textarea disabled={detail.status !== "draft"} rows={5} value={item.expectedText} onChange={(event) => { const next = [...cases]; next[index] = { ...item, expectedText: event.target.value }; setCases(next); setDirty(true); }} /></label>{detail.status === "draft" ? <button className={styles.dangerButton} type="button" onClick={() => { setCases(cases.filter((_, caseIndex) => caseIndex !== index)); setDirty(true); }}>Remove case / 移除用例</button> : null}</div></details>; })}</div>
    </section> : null}
  </div>;
}
