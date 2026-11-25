export type ReadBasisKind = "user_fact" | "model_inference" | "unverified";

export type ReadBasisItem = { text: string; kind: ReadBasisKind };

export type StructuredRead = {
  schema: "local.read.v1";
  readiness: "ready" | "not_ready";
  mode: "direct" | "conditional" | "consultative";
  judgment: string;
  premise: string;
  known_basis: ReadBasisItem[];
  unknowns: string[];
  change_conditions: string[];
  next_steps: string[];
  recommendation_summary: string;
  cautions?: string[];
  language?: string;
  provenance: {
    long_term_context_used: boolean;
    prompt_sha256: string;
    usage: Record<string, number | string>;
  };
};

// One retained analysis result in history order. Every old free-text
// summary stays readable and is flagged legacy (never rewritten).
export type ReadView = {
  legacy: boolean;
  sequence: number;
  occurred_at: string;
} & (
  | { legacy: true; summary: string }
  | {
      legacy: false;
      revision: number;
      read: StructuredRead;
      angle?: string;
      based_on_supplement_sequence?: number;
    }
) & { usage?: Record<string, number | string>; prompt_sha256?: string };

export type SupplementView = { sequence: number; occurred_at: string; text: string };

export type ThreadSummary = {
  thread_id: string;
  title: string;
  title_preview?: string;
  phase: string;
  updated_at: string;
  outcome_summary?: string;
  paused?: boolean;
  archived?: boolean;
};

export type ThreadView = ThreadSummary & {
  problem?: string;
  events?: { type: string; sequence: number }[];
  reads: ReadView[];
  supplements: SupplementView[];
  paused: boolean;
  decision?: { choice?: string; rationale?: string } | null;
  outcome?: { summary?: string; review_eligible?: boolean } | null;
  review?: { summary?: string; legacy?: boolean } | null;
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

function asString(value: unknown): string {
  return typeof value === "string" ? value : "";
}

function asStringArray(value: unknown): string[] {
  return Array.isArray(value) ? value.filter((item): item is string => typeof item === "string") : [];
}

function asUsage(value: unknown): Record<string, number | string> {
  if (typeof value !== "object" || value === null) return {};
  const out: Record<string, number | string> = {};
  for (const [key, item] of Object.entries(value as Record<string, unknown>)) {
    if (typeof item === "number" || typeof item === "string") out[key] = item;
  }
  return out;
}

// Defensive structured-read mapping: a read that does not match the
// contract degrades to null (the UI then shows the legacy path), never to
// fabricated fields.
function toStructuredRead(value: unknown): StructuredRead | null {
  if (typeof value !== "object" || value === null) return null;
  const raw = value as Record<string, unknown>;
  if (raw.schema !== "local.read.v1") return null;
  const provenanceRaw = (typeof raw.provenance === "object" && raw.provenance !== null
    ? raw.provenance
    : {}) as Record<string, unknown>;
  const basis = Array.isArray(raw.known_basis)
    ? raw.known_basis
        .filter((item): item is Record<string, unknown> => typeof item === "object" && item !== null)
        .map((item) => ({
          text: asString(item.text),
          kind: (item.kind === "user_fact" || item.kind === "unverified"
            ? item.kind
            : "model_inference") as ReadBasisKind,
        }))
        .filter((item) => item.text)
    : [];
  const mode = raw.mode;
  const readiness = raw.readiness;
  return {
    schema: "local.read.v1",
    readiness: readiness === "not_ready" ? "not_ready" : "ready",
    mode: mode === "direct" || mode === "consultative" ? mode : "conditional",
    judgment: asString(raw.judgment),
    premise: asString(raw.premise),
    known_basis: basis,
    unknowns: asStringArray(raw.unknowns),
    change_conditions: asStringArray(raw.change_conditions),
    next_steps: asStringArray(raw.next_steps),
    recommendation_summary: asString(raw.recommendation_summary),
    cautions: asStringArray(raw.cautions),
    language: asString(raw.language) || undefined,
    provenance: {
      long_term_context_used: provenanceRaw.long_term_context_used === true,
      prompt_sha256: asString(provenanceRaw.prompt_sha256),
      usage: asUsage(provenanceRaw.usage),
    },
  };
}

// Map one persisted read event payload (thread_state `reads` entries) into
// the UI ReadView. Unknown shapes degrade to a legacy text view so history
// is never dropped.
function toReadView(raw: Record<string, unknown>): ReadView {
  const base = {
    sequence: typeof raw.sequence === "number" ? raw.sequence : 0,
    occurred_at: asString(raw.occurred_at),
    usage: asUsage(raw.usage),
    prompt_sha256: asString(raw.prompt_sha256),
  };
  const read = toStructuredRead(raw.read);
  if (raw.legacy === false && read !== null) {
    return {
      ...base,
      legacy: false,
      revision: typeof raw.revision === "number" ? raw.revision : 0,
      read,
      ...(asString(raw.angle) ? { angle: asString(raw.angle) } : {}),
      ...(typeof raw.based_on_supplement_sequence === "number"
        ? { based_on_supplement_sequence: raw.based_on_supplement_sequence }
        : {}),
    };
  }
  // legacy free-text summary (kept verbatim, newlines preserved by CSS)
  const summary = asString(raw.summary) || asString((raw.read as Record<string, unknown> | undefined)?.judgment);
  return { ...base, legacy: true, summary };
}

function toThreadView(raw: Record<string, unknown>): ThreadView {
  // pipeline thread_state is flat; wrap into the UI ThreadView shape.
  const phase = typeof raw.phase === "string" ? raw.phase : "draft";
  const reads = Array.isArray(raw.reads)
    ? (raw.reads as Record<string, unknown>[]).map(toReadView)
    : [];
  return {
    thread_id: String(raw.thread_id),
    title: typeof raw.title === "string" ? raw.title : "",
    phase,
    updated_at: typeof raw.updated_at === "string" ? raw.updated_at : "",
    paused: raw.paused === true,
    problem: typeof raw.problem === "string" ? raw.problem : undefined,
    events: Array.isArray(raw.events) ? (raw.events as ThreadView["events"]) : undefined,
    reads,
    supplements: Array.isArray(raw.supplements)
      ? (raw.supplements as Record<string, unknown>[])
          .map((item, index) => ({
            sequence: typeof item.sequence === "number" ? item.sequence : index + 1,
            occurred_at: asString(item.occurred_at),
            text: asString(item.text),
          }))
          .filter((item) => item.text)
      : [],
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
        paused: row.paused === true,
      })),
    };
  },
  createThread: async (title: string, problem: string): Promise<{ thread: ThreadView }> => {
    // create returns {thread_id, lifecycle_stage:"draft"}; wrap for the UI.
    const data = await mutate("/api/v1/threads", { title, problem });
    return {
      thread: {
        thread_id: String(data.thread_id),
        title,
        phase: "draft",
        updated_at: "",
        reads: [],
        supplements: [],
        paused: false,
      },
    };
  },
  getThread: async (id: string): Promise<{ thread: ThreadView }> => {
    const data = await request<Record<string, unknown>>(`/api/v1/threads/${encodeURIComponent(id)}`);
    return { thread: toThreadView(data) };
  },
  // The analyze action carries the contract choice: structured:true runs
  // the local.read.v1 path (typed schema errors; zero partial persistence).
  // Re-analysis requires an explicit angle or a confirmed supplement.
  analyze: (id: string, options?: { angle?: string; supplementSequence?: number }) =>
    mutateThread(`/api/v1/threads/${encodeURIComponent(id)}/analyze`, {
      structured: true,
      ...(options?.angle ? { angle: options.angle } : {}),
      ...(options?.supplementSequence !== undefined
        ? { supplement_sequence: options.supplementSequence }
        : {}),
    }),
  decide: (id: string, choice: string, rationale?: string) =>
    mutateThread(`/api/v1/threads/${encodeURIComponent(id)}/decide`,
      rationale ? { decision: choice, rationale } : { decision: choice }),
  outcome: (id: string, summary: string) =>
    mutateThread(`/api/v1/threads/${encodeURIComponent(id)}/outcome`, { summary }),
  review: (id: string) => mutateThread(`/api/v1/threads/${encodeURIComponent(id)}/review`),
  supplement: (id: string, text: string) =>
    mutateThread(`/api/v1/threads/${encodeURIComponent(id)}/supplement`, { text }),
  pause: (id: string) => mutateThread(`/api/v1/threads/${encodeURIComponent(id)}/pause`),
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
