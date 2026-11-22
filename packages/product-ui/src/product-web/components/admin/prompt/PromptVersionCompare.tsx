import type { PromptTemplate } from "../../../types";
import styles from "../../../PcosMvp.module.css";

type DiffLine = { kind: "same" | "add" | "remove"; value: string };

export function diffLines(before: string, after: string): DiffLine[] {
  const left = before.split("\n"); const right = after.split("\n");
  const table = Array.from({ length: left.length + 1 }, () => Array(right.length + 1).fill(0) as number[]);
  for (let i = left.length - 1; i >= 0; i--) for (let j = right.length - 1; j >= 0; j--)
    table[i][j] = left[i] === right[j] ? table[i + 1][j + 1] + 1 : Math.max(table[i + 1][j], table[i][j + 1]);
  const result: DiffLine[] = []; let i = 0; let j = 0;
  while (i < left.length || j < right.length) {
    if (i < left.length && j < right.length && left[i] === right[j]) { result.push({ kind: "same", value: left[i] }); i++; j++; }
    else if (j < right.length && (i === left.length || table[i][j + 1] >= table[i + 1][j])) { result.push({ kind: "add", value: right[j++] }); }
    else { result.push({ kind: "remove", value: left[i++] }); }
  }
  return result;
}

export function PromptVersionCompare({ versions, baseId, candidateId, changesOnly, onBase, onCandidate, onChangesOnly }: {
  versions: PromptTemplate[]; baseId: string; candidateId: string; changesOnly: boolean;
  onBase: (id: string) => void; onCandidate: (id: string) => void; onChangesOnly: (value: boolean) => void;
}) {
  const base = versions.find((item) => item.prompt_id === baseId);
  const candidate = versions.find((item) => item.prompt_id === candidateId);
  const text = (item?: PromptTemplate) => item ? [
    `description: ${item.description ?? ""}`, `model_hint: ${item.model_hint ?? ""}`,
    `variables: ${JSON.stringify(item.variables, null, 2)}`, "", item.template,
  ].join("\n") : "";
  const lines = diffLines(text(base), text(candidate)).filter((line) => !changesOnly || line.kind !== "same");
  return <section className={styles.adminPanel} aria-label="Version comparison">
    <div className={styles.adminPanelHeader}><div><h2>Compare versions / 对比版本</h2><p>Line-level changes across metadata, variables and template. / 元数据、变量和模板的行级差异。</p></div></div>
    <div className={styles.adminCompareControls}>
      <label>Base / 基准<select value={baseId} onChange={(event) => onBase(event.target.value)}>{versions.map((item) => <option key={item.prompt_id} value={item.prompt_id}>{item.version} ({item.status})</option>)}</select></label>
      <label>Candidate / 候选<select value={candidateId} onChange={(event) => onCandidate(event.target.value)}>{versions.map((item) => <option key={item.prompt_id} value={item.prompt_id}>{item.version} ({item.status})</option>)}</select></label>
      <label className={styles.adminCheck}><input type="checkbox" checked={changesOnly} onChange={(event) => onChangesOnly(event.target.checked)} /> Changes only / 仅显示变更</label>
    </div>
    <pre className={styles.adminDiff}>{lines.map((line, index) => <span key={`${index}-${line.kind}`} data-kind={line.kind}>{line.kind === "add" ? "+ " : line.kind === "remove" ? "- " : "  "}{line.value || " "}</span>)}</pre>
  </section>;
}
