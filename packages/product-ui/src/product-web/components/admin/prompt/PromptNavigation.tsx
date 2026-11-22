import type { PromptOverview } from "../../../types";
import styles from "../../../PcosMvp.module.css";

export function PromptNavigation({ prompts, selected, query, onQuery, onSelect }: {
  prompts: PromptOverview[];
  selected: string;
  query: string;
  onQuery: (value: string) => void;
  onSelect: (key: string) => void;
}) {
  const filtered = prompts.filter((item) => item.prompt_key.toLowerCase().includes(query.trim().toLowerCase()));
  return <aside className={styles.adminPromptList} aria-label="Prompt templates">
    <label className={styles.adminPromptSearch}>Find Prompt / 查找 Prompt
      <input value={query} onChange={(event) => onQuery(event.target.value)} placeholder="Search by key / 按键名搜索" />
    </label>
    {!filtered.length ? <p className={styles.adminEmptyHint}>No matching Prompts. / 没有匹配的 Prompt。</p> : filtered.map((item) =>
      <button key={item.prompt_key} type="button" className={selected === item.prompt_key ? styles.adminPromptActive : ""} onClick={() => onSelect(item.prompt_key)}>
        <strong>{item.prompt_key.replaceAll("_", " ")}</strong>
        <span>{item.active_version ?? "No active version / 无活跃版本"} · {item.version_count} versions / 个版本</span>
        <small>{item.updated_at ? new Date(item.updated_at).toLocaleString() : "Never updated / 从未更新"}</small>
      </button>) }
  </aside>;
}
