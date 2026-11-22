"use client";

import { useEffect, useMemo, useState } from "react";
import type { PromptTemplate } from "../../../types";
import styles from "../../../PcosMvp.module.css";

export type PromptDraftInput = {
  version: string;
  template: string;
  variables: Record<string, unknown>;
  description: string | null;
  model_hint: string | null;
};

function placeholders(template: string) {
  return [...template.matchAll(/\{([a-zA-Z_][a-zA-Z0-9_]*)\}/g)].map((match) => match[1]);
}

export function PromptVersionEditor({ promptKey, source, mode, busy, onSave, onCancel, onDirtyChange }: {
  promptKey: string;
  source: PromptTemplate | null;
  mode: "create" | "edit" | "clone";
  busy: boolean;
  onSave: (value: PromptDraftInput) => Promise<void>;
  onCancel: () => void;
  onDirtyChange: (dirty: boolean) => void;
}) {
  const initial = useMemo(() => ({
    version: mode === "edit" ? source?.version ?? "" : "",
    template: source?.template ?? "",
    variables: JSON.stringify(source?.variables ?? {}, null, 2),
    description: source?.description ?? "",
    model_hint: source?.model_hint ?? "",
  }), [mode, source]);
  const [form, setForm] = useState(initial);
  const [error, setError] = useState("");
  const dirty = JSON.stringify(form) !== JSON.stringify(initial);

  useEffect(() => { setForm(initial); setError(""); }, [initial]);
  useEffect(() => { onDirtyChange(dirty); }, [dirty, onDirtyChange]);
  useEffect(() => {
    const warn = (event: BeforeUnloadEvent) => { if (dirty) event.preventDefault(); };
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, [dirty]);

  async function submit(event: React.FormEvent) {
    event.preventDefault(); setError("");
    try {
      const variables = JSON.parse(form.variables) as unknown;
      if (!variables || Array.isArray(variables) || typeof variables !== "object") throw new Error("Variables must be a JSON object. / 变量必须是 JSON 对象。");
      const keys = new Set(Object.keys(variables as Record<string, unknown>));
      const unknown = [...new Set(placeholders(form.template))].filter((name) => !keys.has(name));
      if (unknown.length) throw new Error(`Template variables are not declared: ${unknown.join(", ")} / 模板变量未声明: ${unknown.join(", ")}`);
      await onSave({
        version: form.version.trim(), template: form.template,
        variables: variables as Record<string, unknown>,
        description: form.description.trim() || null,
        model_hint: form.model_hint.trim() || null,
      });
    } catch (caught) { setError(caught instanceof Error ? caught.message : "Draft is invalid. / 草稿无效。"); }
  }

  return <section className={styles.adminPanel} aria-label="Prompt version editor">
    <div className={styles.adminPanelHeader}><div><h2>{mode === "edit" ? `Edit ${source?.version} / 编辑 ${source?.version}` : mode === "clone" ? `Clone ${source?.version} / 克隆 ${source?.version}` : "Create a new version / 创建新版本"}</h2><p>{promptKey} · Saving never overwrites the active Prompt. · 保存不会覆盖活跃 Prompt。</p></div></div>
    {error ? <p className={styles.fieldError} role="alert">{error}</p> : null}
    <form className={styles.adminEditor} onSubmit={submit}>
      <div className={styles.formGroup}>
        <label>Version / 版本号<input required disabled={mode === "edit"} placeholder="v1.2.0" value={form.version} onChange={(event) => setForm({ ...form, version: event.target.value })} /></label>
        <label>Model hint / 模型提示<input value={form.model_hint} onChange={(event) => setForm({ ...form, model_hint: event.target.value })} /></label>
      </div>
      <label>Description / 描述<input value={form.description} onChange={(event) => setForm({ ...form, description: event.target.value })} /></label>
      <label>Prompt template / Prompt 模板<textarea required rows={18} value={form.template} onChange={(event) => setForm({ ...form, template: event.target.value })} /></label>
      <label>Variables (JSON) / 变量 (JSON)<textarea rows={7} value={form.variables} onChange={(event) => setForm({ ...form, variables: event.target.value })} /></label>
      <div className={styles.buttonRow}>
        <button className={styles.primaryButton} disabled={busy || !dirty} type="submit">{busy ? "Saving… / 保存中…" : mode === "edit" ? "Save changes / 保存修改" : "Save new draft / 保存新草稿"}</button>
        <button type="button" disabled={busy} onClick={() => setForm(initial)}>Reset / 重置</button>
        <button type="button" disabled={busy} onClick={onCancel}>Cancel / 取消</button>
      </div>
    </form>
  </section>;
}
