export type ThreadSummary = {
  thread_id: string;
  title: string;
  title_preview?: string;
  phase: string;
  updated_at: string;
  archived?: boolean;
};

export type ThreadView = ThreadSummary & {
  problem?: string;
  analysis?: { recommendation?: string; summary?: string } | null;
  decision?: { choice?: string } | null;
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

export const localApi = {
  listThreads: () => request<{ threads: ThreadSummary[] }>("/api/v1/threads"),
  createThread: (title: string, problem: string) =>
    request<{ thread: ThreadView }>("/api/v1/threads", {
      method: "POST",
      body: JSON.stringify({ title, problem }),
    }),
  getThread: (id: string) => request<{ thread: ThreadView }>(`/api/v1/threads/${encodeURIComponent(id)}`),
  submit: (id: string) =>
    request<{ thread: ThreadView }>(`/api/v1/threads/${encodeURIComponent(id)}/submit`, { method: "POST" }),
  analyze: (id: string) =>
    request<{ thread: ThreadView }>(`/api/v1/threads/${encodeURIComponent(id)}/analysis`, { method: "POST" }),
  decide: (id: string, choice: string) =>
    request<{ thread: ThreadView }>(`/api/v1/threads/${encodeURIComponent(id)}/decision`, {
      method: "POST",
      body: JSON.stringify({ choice }),
    }),
  outcome: (id: string, summary: string) =>
    request<{ thread: ThreadView }>(`/api/v1/threads/${encodeURIComponent(id)}/outcome`, {
      method: "POST",
      body: JSON.stringify({ summary }),
    }),
  review: (id: string) =>
    request<{ thread: ThreadView }>(`/api/v1/threads/${encodeURIComponent(id)}/review`, { method: "POST" }),
  settings: () => request<{ vault: string; provider: string; status: string }>("/api/local/settings"),
};
