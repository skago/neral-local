import type { PromptReleaseReadiness, PromptTemplate } from "../../../types";
import styles from "../../../PcosMvp.module.css";

export function PromptVersionList({ versions, readiness, selectedId, busyId, onView, onEdit, onClone, onCompare, onActivate, onArchive, onDelete }: {
  versions: PromptTemplate[];
  readiness: Record<string, PromptReleaseReadiness>;
  selectedId: string | null;
  busyId: string | null;
  onView: (item: PromptTemplate) => void;
  onEdit: (item: PromptTemplate) => void;
  onClone: (item: PromptTemplate) => void;
  onCompare: (item: PromptTemplate) => void;
  onActivate: (item: PromptTemplate) => void;
  onArchive: (item: PromptTemplate) => void;
  onDelete: (item: PromptTemplate) => void;
}) {
  if (!versions.length) return <p>No versions exist for this Prompt. / 此 Prompt 暂无版本。</p>;
  return <div className={styles.adminVersionList}>
    {versions.map((item) => <article key={item.prompt_id} className={selectedId === item.prompt_id ? styles.adminVersionSelected : ""}>
      <button type="button" className={styles.adminVersionIdentity} onClick={() => onView(item)}>
        <strong>{item.version}</strong><span className={styles.statusPill}>{item.status}</span>
        <small>{new Date(item.updated_at).toLocaleString()}</small>
      </button>
      <div className={styles.buttonRow}>
        <button type="button" onClick={() => onView(item)}>View / 查看</button>
        <button type="button" onClick={() => onCompare(item)}>Compare / 对比</button>
        <button type="button" onClick={() => onClone(item)}>Clone / 克隆</button>
        {item.status === "draft" ? <button type="button" onClick={() => onEdit(item)}>Edit / 编辑</button> : null}
        {item.status === "draft" ? <button type="button" title={(readiness[item.prompt_id]?.blockers ?? ["release_evidence.loading"]).join(", ")} disabled={busyId === item.prompt_id || !readiness[item.prompt_id]?.ready} onClick={() => onActivate(item)}>Activate / 激活</button> : null}
        {item.status === "draft" && readiness[item.prompt_id] && !readiness[item.prompt_id].ready ? <small>Blocked: {readiness[item.prompt_id].blockers.join(", ")}</small> : null}
        {item.status === "draft" ? <button type="button" disabled={busyId === item.prompt_id} onClick={() => onArchive(item)}>Archive / 归档</button> : null}
        {item.status !== "active" ? <button type="button" className={styles.dangerButton} disabled={busyId === item.prompt_id} onClick={() => onDelete(item)}>Delete / 删除</button> : null}
      </div>
    </article>)}
  </div>;
}
