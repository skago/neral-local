export type ThreadSummary = {
  thread_id: string;
  title: string;
  title_preview?: string;
  phase: string;
  updated_at: string;
  outcome_summary?: string;
  archived?: boolean;
};

export type ThreadView = ThreadSummary & {
  problem?: string;
  events?: { type: string; sequence: number }[];
  analysis?: { recommendation?: string; summary?: string; usage?: Record<string, number | string> } | null;
  decision?: { choice?: string; rationale?: string } | null;
  outcome?: { summary?: string; review_eligible?: boolean } | null;
  review?: { summary?: string } | null;
};

export type ApiError = Error & { code?: string; status?: number };

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(path, {
    ...init,
    headers: { "content-type": "application/json", ...(init?.headers || {}) },
    credentials: "same-origin",
  });
  const isJson = response.headers.get("content-type")?.includes("application/json");
  const body = isJson ? await response.json() : await response.text();
  if (!response.ok) {
    const error = new Error(
      typeof body === "object" && body && "error" in body
        ? String((body as { error: { message?: string } }).error?.message || "request failed")
        : "request failed",
    ) as ApiError;
    error.status = response.status;
    error.code = typeof body === "object" && body && "error" in body
      ? String((body as { error: { code?: string } }).error?.code || "request.failed")
      : "request.failed";
    throw error;
  }
  return body as T;
}

// Mutations require the bootstrap session + CSRF (C contract). The session
// arrives through the /bootstrap#n=<nonce> exchange; the CSRF token is read
// from /api/local/session once and attached to every mutation.
let csrfToken: string | null = null;

async function csrf(): Promise<string> {
  if (csrfToken) return csrfToken;
  const data = await request<{ csrf: string }>("/api/local/session");
  csrfToken = data.csrf;
  return csrfToken;
}

function toThreadView(raw: Record<string, unknown>): ThreadView {
  // S2/S3 pipeline thread_state is flat; wrap into the UI ThreadView shape.
  const phase = typeof raw.phase === "string" ? raw.phase : "draft";
  return {
    thread_id: String(raw.thread_id),
    title: typeof raw.title === "string" ? raw.title : "",
    phase,
    updated_at: typeof raw.updated_at === "string" ? raw.updated_at : "",
    problem: typeof raw.problem === "string" ? raw.problem : undefined,
    events: Array.isArray(raw.events) ? (raw.events as ThreadView["events"]) : undefined,
    analysis: (raw.analysis as ThreadView["analysis"]) ?? null,
    decision: (raw.decision as ThreadView["decision"]) ?? null,
    outcome: (raw.outcome as ThreadView["outcome"]) ?? null,
    review: (raw.review as ThreadView["review"]) ?? null,
  };
}

async function mutate(path: string, body?: unknown): Promise<Record<string, unknown>> {
  const token = await csrf();
  return request<Record<string, unknown>>(path, {
    method: "POST",
    body: body === undefined ? "{}" : JSON.stringify(body),
    headers: { "X-Neral-CSRF": token },
  });
}

async function mutateThread(path: string, body?: unknown): Promise<{ thread: ThreadView }> {
  // workflow actions return the flat pipeline thread_state; wrap for the UI
  const data = await mutate(path, body);
  return { thread: toThreadView(data) };
}

export const localApi = {
  listThreads: async (): Promise<{ threads: ThreadSummary[] }> => {
    const data = await request<{ threads: Record<string, unknown>[] }>("/api/v1/threads");
    return {
      threads: data.threads.map((row) => ({
        thread_id: String(row.thread_id),
        title: typeof row.title === "string" ? row.title : "",
        phase: typeof row.phase === "string" ? row.phase : "draft",
        updated_at: typeof row.updated_at === "string" ? row.updated_at : "",
        outcome_summary: typeof row.outcome_summary === "string" && row.outcome_summary
          ? row.outcome_summary
          : undefined,
      })),
    };
  },
  createThread: async (title: string, problem: string): Promise<{ thread: ThreadView }> => {
    // S2 production create returns {thread_id, lifecycle_stage:"draft"};
    // wrap into the UI shape.
    const data = await mutate("/api/v1/threads", { title, problem });
    return {
      thread: {
        thread_id: String(data.thread_id),
        title,
        phase: "draft",
        updated_at: "",
      },
    };
  },
  getThread: async (id: string): Promise<{ thread: ThreadView }> => {
    const data = await request<Record<string, unknown>>(`/api/v1/threads/${encodeURIComponent(id)}`);
    return { thread: toThreadView(data) };
  },
  // Real provider-backed flow (S2/S3): create → analyze → decide →
  // outcome → review. There is no client `submit` step: create records
  // the problem directly and analyze runs the real provider call.
  analyze: (id: string) => mutateThread(`/api/v1/threads/${encodeURIComponent(id)}/analyze`),
  decide: (id: string, choice: string) =>
    mutateThread(`/api/v1/threads/${encodeURIComponent(id)}/decide`, { decision: choice }),
  outcome: (id: string, summary: string) =>
    mutateThread(`/api/v1/threads/${encodeURIComponent(id)}/outcome`, { summary }),
  review: (id: string) => mutateThread(`/api/v1/threads/${encodeURIComponent(id)}/review`),
  settings: () =>
    request<{
      vault: string;
      provider: string;
      status: string;
      hint?: string;
      doctor?: {
        healthy: boolean;
        vault: { ok: boolean; root: string; detail: string };
        provider: { configured: boolean; provider_type?: string; base_url?: string; model?: string; key_present: boolean; ready: boolean };
        permissions: { vault_root: string; vault_json: string; ok: boolean; baseline: Record<string, string> };
        hint?: string;
      };
    }>("/api/local/settings"),
};
