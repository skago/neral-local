"use client";

import { useCallback, useEffect, useState } from "react";
import type { ReactNode } from "react";
import { pcosService } from "../../services/pcosService";
import type { PlatformAdminAudit, PlatformAdminSubscription, PlatformAdminSummary, PlatformAdminUser, PlatformAdminWorkspace } from "../../types";
import { ErrorState, LoadingState } from "../ui/AsyncState";
import styles from "../../PcosMvp.module.css";

type Tab = "users" | "workspaces" | "subscriptions" | "audit";

const tabLabels: Record<Tab, string> = {
  users: "Users / 用户",
  workspaces: "Workspaces / 工作区",
  subscriptions: "Subscriptions / 订阅",
  audit: "Audit / 审计",
};

export function PlatformOperationsPage() {
  const [summary, setSummary] = useState<PlatformAdminSummary | null>(null);
  const [users, setUsers] = useState<PlatformAdminUser[]>([]);
  const [workspaces, setWorkspaces] = useState<PlatformAdminWorkspace[]>([]);
  const [subscriptions, setSubscriptions] = useState<PlatformAdminSubscription[]>([]);
  const [audit, setAudit] = useState<PlatformAdminAudit[]>([]);
  const [tab, setTab] = useState<Tab>("users");
  const [query, setQuery] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState("");

  const load = useCallback(async () => {
    try {
      await pcosService.getPlatformAdminAccess();
      const [overview, userRows, workspaceRows, subscriptionRows, auditRows] = await Promise.all([
        pcosService.getPlatformAdminSummary(), pcosService.listPlatformAdminUsers(),
        pcosService.listPlatformAdminWorkspaces(), pcosService.listPlatformAdminSubscriptions(),
        pcosService.listPlatformAdminAudit(),
      ]);
      setSummary(overview); setUsers(userRows); setWorkspaces(workspaceRows);
      setSubscriptions(subscriptionRows); setAudit(auditRows);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Platform operations could not be loaded / 无法加载平台运营数据");
    }
  }, []);

  useEffect(() => { void load(); }, [load]);

  async function search() {
    setBusy("search");
    try {
      const [userRows, workspaceRows] = await Promise.all([
        pcosService.listPlatformAdminUsers(query),
        pcosService.listPlatformAdminWorkspaces(query),
      ]);
      setUsers(userRows); setWorkspaces(workspaceRows);
    } catch (caught) { setError(caught instanceof Error ? caught.message : "Search failed / 搜索失败"); }
    finally { setBusy(""); }
  }

  async function toggleUser(user: PlatformAdminUser) {
    setBusy(user.user_id); setError("");
    try {
      const updated = await pcosService.updatePlatformAdminUser(
        user.user_id, user.status === "active" ? "disabled" : "active",
      );
      setUsers((current) => current.map((item) => item.user_id === user.user_id ? { ...item, ...updated } : item));
      setSummary((current) => current ? {
        ...current, active_users: current.active_users + (updated.status === "active" ? 1 : -1),
      } : current);
    } catch (caught) { setError(caught instanceof Error ? caught.message : "User status update failed / 用户状态更新失败"); }
    finally { setBusy(""); }
  }

  if (error && !summary) return <ErrorState message={`Platform owner access required. / 需要 Platform Owner 权限。 ${error}`} />;
  if (!summary) return <LoadingState label="Loading platform operations… / 加载平台运营数据…" />;

  return <div className={styles.adminConsole}>
    <header className={styles.pageHeader}><div><p className={styles.eyebrow}>Platform Admin / 平台管理</p><h1>Operations / 运营</h1><p>Users, personal accounts, entitlements and audit evidence in one trusted console. / 用户、个人账户、权益和审计证据集中在可信控制台。</p></div></header>
    {error ? <p className={styles.errorBanner} role="alert">{error}</p> : null}
    <section className={styles.adminMetrics}>
      <Metric label="Users / 用户" value={`${summary.active_users}/${summary.users}`}/>
      <Metric label="Workspaces / 工作区" value={summary.workspaces}/>
      <Metric label="Subscriptions / 订阅" value={summary.active_subscriptions}/>
      <Metric label="Usage events / 用量事件" value={summary.usage_events}/>
      <Metric label="Pending webhooks / 待处理 Webhook" value={summary.pending_webhooks}/>
      <Metric label="Estimated cost / 预估成本" value={`$${summary.estimated_cost.toFixed(4)}`}/>
    </section>
    <section className={styles.adminPanel}>
      <div className={styles.adminOperationsToolbar}>
        <nav aria-label="Operations sections">{(["users", "workspaces", "subscriptions", "audit"] as Tab[]).map((item) => <button className={tab === item ? styles.adminPromptActive : ""} key={item} onClick={() => setTab(item)}>{tabLabels[item]}</button>)}</nav>
        {(tab === "users" || tab === "workspaces") ? <div><input aria-label="Operations search / 运营搜索" placeholder="Search email or Workspace / 搜索邮箱或工作区" value={query} onChange={(event) => setQuery(event.target.value)} onKeyDown={(event) => { if (event.key === "Enter") void search(); }}/><button disabled={busy === "search"} onClick={() => void search()}>Search / 搜索</button></div> : null}
      </div>
      {tab === "users" ? <Table headers={["User / 用户", "Status / 状态", "Workspaces / 工作区", "Last usage / 最近用量", "Action / 操作"]} rows={users.map((user) => [
        <span key="user"><strong>{user.display_name || user.email}</strong><small>{user.email}</small></span>,
        user.status, user.workspace_count, formatDate(user.last_usage_at),
        <button key="action" disabled={busy === user.user_id} onClick={() => void toggleUser(user)}>{user.status === "active" ? "Disable / 禁用" : "Restore / 恢复"}</button>,
      ])}/> : null}
      {tab === "workspaces" ? <Table headers={["Workspace / 工作区", "Type / 类型", "Owner / 所有者", "Members / 成员", "Plan / 套餐"]} rows={workspaces.map((workspace) => [
        <span key="workspace"><strong>{workspace.name}</strong><small>{workspace.slug}</small></span>,
        workspace.type, workspace.owner_email,
        `${workspace.active_members}${workspace.seat_limit ? `/${workspace.seat_limit}` : ""}`,
        workspace.plan_key || "none / 无",
      ])}/> : null}
      {tab === "subscriptions" ? <Table headers={["Workspace / 工作区", "Plan / 套餐", "Provider / 提供商", "Status / 状态", "AI quota / AI 配额"]} rows={subscriptions.map((subscription) => [
        subscription.workspace_name, subscription.plan_key, subscription.provider,
        subscription.status, `${subscription.ai_used}/${subscription.ai_limit}`,
      ])}/> : null}
      {tab === "audit" ? <Table headers={["Time / 时间", "Actor / 操作者", "Action / 动作", "Resource / 资源", "ID / 标识"]} rows={audit.map((event) => [
        formatDate(event.created_at), event.actor_email || "system / 系统", event.action,
        event.resource_type, event.resource_id || "—",
      ])}/> : null}
    </section>
  </div>;
}

function Metric({ label, value }: { label: string; value: string | number }) {
  return <div><span>{label}</span><strong>{value}</strong></div>;
}
function formatDate(value: string | null) {
  return value ? new Date(value).toLocaleString() : "—";
}
function Table({ headers, rows }: { headers: string[]; rows: Array<Array<ReactNode>> }) {
  return <div className={styles.adminTableWrap}><table><thead><tr>{headers.map((header) => <th key={header}>{header}</th>)}</tr></thead><tbody>{rows.map((row, index) => <tr key={index}>{row.map((cell, cellIndex) => <td key={cellIndex}>{cell}</td>)}</tr>)}</tbody></table></div>;
}
