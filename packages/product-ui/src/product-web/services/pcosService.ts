import { request } from "../lib/api/client";
import type { ConfirmLongTermResult, ConnectionFeedbackResult, RelevantPast, RelevantPastHideResult, SituationPairPatternDiscoveryResult, SuggestionCalibrateResult } from "../types";
import type { CommercialAllowances, CommercialQuotaSummary, Situation, SituationUnderstanding, AdminAnalytics, AgentTraceDetail, AgentTraceSummary, AIModelInfo, AIModelPreference, AIUsageSummary, AssetSummary, Capability, CapabilityEvidence, CapabilityExperience, CapabilityProfile, CapabilityUpdateInput, CapabilityVersion, CapabilityVersionDiff, DecisionComparisonRequest, DecisionComparisonResponse, DecisionCreateRequest, DecisionEvaluationRequest, DecisionEvaluationResponse, DecisionRecord, DeleteMyDataResult, DiscoveryStatus, DomainAgent, DomainAgentResult, EvaluationCase, EvaluationDatasetDetail, EvaluationDatasetSummary, EvidenceCreate, Experience, ExperienceAnalyzeResponse, ExperienceCapability, ExperienceCreateInput, ExperienceDuplicateCandidate, ExperienceList, Experiment, ExperimentCreateInput, ExperimentMetric, ExperimentResult, ExperimentUpdateInput, FeedbackCategory, FeedbackTicket, InputAnalyzeResponse, InsightExploreInput, InsightExploreResult, Pattern, PatternCreate, PatternDiscoverResponse, PatternDiscoveryEligibility, PatternEvidence, PatternList, PatternSuggestion, PatternUpdate, PlatformAdminAudit, PlatformAdminSubscription, PlatformAdminSummary, PlatformAdminUser, PlatformAdminWorkspace, PlatformPlan, PlatformQuota, PlatformSubscription, PlatformUsage, PlatformUser, PlatformWorkspace, PromptFeedbackStats, PromptOverview, PromptReleaseReadiness, PromptTemplate, PromptTemplateUpdate, RegressionAnalytics, RegressionHumanReview, RegressionJob, RegressionResult, RegressionRun, WorkspaceData } from "../types";

export const pcosService = {
  createFeedback: (input: {
    category: FeedbackCategory; subject: string; message: string;
    locale: "en" | "zh-CN" | "zh-TW";
    context: { page_path?: string; request_id?: string; error_code?: string; app_version?: string };
  }) => request<FeedbackTicket>("/api/v1/feedback/tickets", { method: "POST", body: JSON.stringify(input) }),
  listFeedback: () => request<FeedbackTicket[]>("/api/v1/feedback/tickets"),
  getFeedback: (ticketId: string) => request<FeedbackTicket>(`/api/v1/feedback/tickets/${encodeURIComponent(ticketId)}`),
  replyToFeedback: (ticketId: string, message: string) => request<FeedbackTicket>(`/api/v1/feedback/tickets/${encodeURIComponent(ticketId)}/messages`, { method: "POST", body: JSON.stringify({ message }) }),
  confirmFeedbackResolved: (ticketId: string) => request<FeedbackTicket>(`/api/v1/feedback/tickets/${encodeURIComponent(ticketId)}/confirm-resolved`, { method: "POST" }),
  // AUTH-P0-3 §18: uses the shared authenticated transport (token,
  // workspace header, error parsing, auth error policy).
  exportDataBlob: async () => {
    const { requestBlob } = await import("../lib/api/client");
    return await requestBlob("/api/v1/data-control/export");
  },
  deleteAccountData: () =>
    request<{ deleted: boolean }>("/api/v1/data-control/account", { method: "DELETE" }),
  getPlatformUser: () => request<PlatformUser>("/api/me"),
  updatePlatformUser: (input: Pick<PlatformUser, "display_name" | "locale" | "timezone">) =>
    request<PlatformUser>("/api/me", { method: "PATCH", body: JSON.stringify(input) }),
  getPlatformWorkspace: () => request<PlatformWorkspace>("/api/workspaces/current"),
  updatePlatformWorkspace: (input: Pick<PlatformWorkspace, "name" | "default_locale" | "default_currency">) =>
    request<PlatformWorkspace>("/api/workspaces/current", { method: "PATCH", body: JSON.stringify(input) }),
  listPlatformPlans: () => request<PlatformPlan[]>("/api/billing/plans"),
  getPlatformSubscription: () => request<PlatformSubscription>("/api/billing/subscription"),
  getPlatformQuota: () => request<PlatformQuota>("/api/quota"),
  // NCR-06B: the product read model for the two public allowances.
  getCommercialAllowances: () =>
    request<CommercialAllowances>("/api/v1/commercial/allowances"),
  getPlatformRecentUsage: () => request<{ recent: PlatformUsage | null }>("/api/usage/recent"),
  createBillingCheckout: (
    planKey: string,
    billingPeriod: "monthly" = "monthly",
  ) =>
    request<{ provider: string; session_id: string; checkout_url: string }>("/api/billing/checkout", {
      method: "POST",
      body: JSON.stringify({
        plan_key: planKey,
        billing_period: billingPeriod,
      }),
    }),
  createBillingPortal: () =>
    request<{ provider: string; session_id: string; portal_url: string }>("/api/billing/portal", {
      method: "POST", body: JSON.stringify({}),
    }),
  getPromptAdminAccess: () => request<{ allowed: boolean; role: string }>("/api/v1/admin/prompts/access"),
  getPlatformAdminAccess: () => request<{ allowed: boolean; role: string }>("/api/v1/admin/platform/access"),
  getPlatformAdminSummary: () => request<PlatformAdminSummary>("/api/v1/admin/platform/summary"),
  listPlatformAdminUsers: (query = "", status = "") =>
    request<PlatformAdminUser[]>(`/api/v1/admin/platform/users?query=${encodeURIComponent(query)}${status ? `&status=${encodeURIComponent(status)}` : ""}`),
  updatePlatformAdminUser: (id: string, status: "active" | "disabled") =>
    request<PlatformAdminUser>(`/api/v1/admin/platform/users/${encodeURIComponent(id)}`, {
      method: "PATCH", body: JSON.stringify({ status }),
    }),
  listPlatformAdminWorkspaces: (query = "") =>
    request<PlatformAdminWorkspace[]>(`/api/v1/admin/platform/workspaces?query=${encodeURIComponent(query)}`),
  listPlatformAdminSubscriptions: () =>
    request<PlatformAdminSubscription[]>("/api/v1/admin/platform/subscriptions"),
  listPlatformAdminAudit: () =>
    request<PlatformAdminAudit[]>("/api/v1/admin/platform/audit"),
  listPromptOverview: () => request<PromptOverview[]>("/api/v1/admin/prompts/overview"),
  listRegressionRuns: (key?: string, limit = 20) => {
    const params = new URLSearchParams({ limit: String(limit) });
    if (key) params.set("prompt_key", key);
    return request<RegressionRun[]>(`/api/v1/admin/prompts/regression-runs?${params}`);
  },
  getRegressionAnalytics: (key: string, limit = 50) =>
    request<RegressionAnalytics>(`/api/v1/admin/prompts/regression-analytics?prompt_key=${encodeURIComponent(key)}&limit=${limit}`),
  listRegressionResults: (runId: string) =>
    request<RegressionResult[]>(`/api/v1/admin/prompts/regression-runs/${encodeURIComponent(runId)}/results`),
  saveRegressionHumanReview: (resultId: string, input: { verdict: RegressionHumanReview["verdict"]; score: number | null; notes: string | null }) =>
    request<RegressionHumanReview>(`/api/v1/admin/prompts/regression-results/${encodeURIComponent(resultId)}/human-review`, { method: "PUT", body: JSON.stringify(input) }),
  listAgentTraces: (limit = 30) =>
    request<AgentTraceSummary[]>(`/api/v1/admin/prompts/traces?limit=${limit}`),
  getAgentTrace: (traceId: string) =>
    request<AgentTraceDetail>(`/api/v1/admin/prompts/traces/${encodeURIComponent(traceId)}`),
  listPromptVersions: (key: string) => request<PromptTemplate[]>(`/api/v1/admin/prompts/${encodeURIComponent(key)}/versions`),
  createPromptVersion: (input: Omit<PromptTemplate, "prompt_id" | "created_at" | "updated_at">) =>
    request<PromptTemplate>("/api/v1/admin/prompts", { method: "POST", body: JSON.stringify(input) }),
  updatePromptVersion: (id: string, input: PromptTemplateUpdate) =>
    request<PromptTemplate>(`/api/v1/admin/prompts/${encodeURIComponent(id)}`, { method: "PUT", body: JSON.stringify(input) }),
  getPromptReleaseReadiness: (id: string) =>
    request<PromptReleaseReadiness>(`/api/v1/admin/ai/prompts/${encodeURIComponent(id)}/activation-readiness`),
  activatePromptVersion: (item: PromptTemplate, readiness: PromptReleaseReadiness) =>
    request<PromptTemplate>(`/api/v1/admin/ai/prompts/${encodeURIComponent(item.prompt_id)}/activate`, {
      method: "POST", body: JSON.stringify({ run_id: readiness.evidence.run_id, dataset_id: readiness.evidence.dataset_id,
        expected_active_prompt_id: readiness.active_prompt_id, expected_candidate_updated_at: item.updated_at,
        idempotency_key: crypto.randomUUID() }),
    }),
  deletePromptVersion: (id: string) =>
    request<void>(`/api/v1/admin/prompts/${encodeURIComponent(id)}`, { method: "DELETE" }),
  getPromptFeedbackStats: (key: string, version?: string, from?: string, to?: string) => {
    const params = new URLSearchParams();
    if (version) params.set("version", version);
    if (from) params.set("date_from", new Date(`${from}T00:00:00Z`).toISOString());
    if (to) params.set("date_to", new Date(`${to}T23:59:59Z`).toISOString());
    return request<PromptFeedbackStats[]>(`/api/v1/admin/prompts/${encodeURIComponent(key)}/feedback-stats?${params}`);
  },
  getAdminUsageAnalytics: (from?: string, to?: string) => {
    const params = new URLSearchParams();
    if (from) params.set("date_from", new Date(`${from}T00:00:00Z`).toISOString());
    if (to) params.set("date_to", new Date(`${to}T23:59:59Z`).toISOString());
    return request<AdminAnalytics>(`/api/v1/admin/prompts/usage-analytics?${params}`);
  },
  listEvaluationDatasets: (agent: string) =>
    request<EvaluationDatasetSummary[]>(`/api/v1/admin/prompts/datasets?agent=${encodeURIComponent(agent)}`),
  getEvaluationDataset: (id: string) =>
    request<EvaluationDatasetDetail>(`/api/v1/admin/prompts/datasets/${encodeURIComponent(id)}`),
  createEvaluationDataset: (agentType: string, version: string, sourceDatasetId?: string) =>
    request<EvaluationDatasetDetail>("/api/v1/admin/prompts/datasets", { method: "POST", body: JSON.stringify({ agent_type: agentType, version, source_dataset_id: sourceDatasetId }) }),
  updateEvaluationDataset: (id: string, expectedUpdatedAt: string, cases: EvaluationCase[]) =>
    request<EvaluationDatasetDetail>(`/api/v1/admin/prompts/datasets/${encodeURIComponent(id)}`, { method: "PUT", body: JSON.stringify({ expected_updated_at: expectedUpdatedAt, cases: cases.map(({ case_key, input_json, expected_json }) => ({ case_key, input_json, expected_json })) }) }),
  publishEvaluationDataset: (id: string, expectedUpdatedAt: string) =>
    request<EvaluationDatasetDetail>(`/api/v1/admin/prompts/datasets/${encodeURIComponent(id)}/publish`, { method: "POST", body: JSON.stringify({ expected_updated_at: expectedUpdatedAt }) }),
  deleteEvaluationDataset: (id: string) =>
    request<void>(`/api/v1/admin/prompts/datasets/${encodeURIComponent(id)}`, { method: "DELETE" }),
  listRegressionJobs: (key?: string) => request<RegressionJob[]>(`/api/v1/admin/prompts/regression-jobs${key ? `?prompt_key=${encodeURIComponent(key)}` : ""}`),
  getRegressionConfig: () => request<{ cost_limit: number; timeout_seconds: number; models: Array<{ model: string; input_per_million_usd: number; output_per_million_usd: number }> }>("/api/v1/admin/prompts/regression-config"),
  createRegressionJob: (input: { prompt_key: string; baseline_version: string; candidate_version: string; dataset_id: string; model: string; judge_model: string | null; max_cases: number }) => request<RegressionJob>("/api/v1/admin/prompts/regression-jobs", { method: "POST", body: JSON.stringify(input) }),
  cancelRegressionJob: (id: string) => request<RegressionJob>(`/api/v1/admin/prompts/regression-jobs/${id}/cancel`, { method: "POST" }),
  retryRegressionJob: (id: string) => request<RegressionJob>(`/api/v1/admin/prompts/regression-jobs/${id}/retry`, { method: "POST" }),

  listHistory: (page = 1, limit = 20) =>
    request<import("../types").HistoryPage>(`/api/v1/history?page=${page}&limit=${limit}`),

  listPatternSuggestions: (limit?: number) =>
    request<PatternSuggestion[]>(`/api/v1/pattern-suggestions${limit ? `?limit=${limit}` : ""}`),
};
