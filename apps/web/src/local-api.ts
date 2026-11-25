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

// Mirrors packages/contracts/schemas/local-read-v1.schema.json field by
// field; src/local-schema-parity.test.ts asserts the parity by reading
// the canonical schema file (R2).
export const READ_LIMITS = {
  judgment: 4000,
  premise: 2000,
  recommendationSummary: 2000,
  basisText: 1000,
  languageTag: 35,
  knownBasis: 20,
  unknowns: 20,
  changeConditions: 20,
  nextSteps: 5,
  cautions: 10,
} as const;

// Exact key set of one STORED local.read.v1 read (provider fields +
// pipeline-owned provenance). Extra or missing keys degrade the read.
export const READ_KEYS = [
  "schema", "readiness", "mode", "judgment", "premise", "known_basis",
  "unknowns", "change_conditions", "next_steps", "recommendation_summary",
  "cautions", "language", "provenance",
] as const;

export const READ_LANGUAGE_PATTERN = "^[a-zA-Z]{2,8}(-[a-zA-Z0-9]{2,8})*$";
export const READ_ENUMS = {
  readiness: ["ready", "not_ready"],
  mode: ["direct", "conditional", "consultative"],
  basisKind: ["user_fact", "model_inference", "unverified"],
} as const;

// One retained analysis result in history order. Every old free-text
// summary stays readable and is flagged legacy (never rewritten). A
// structured payload that fails contract validation degrades to an
// explicit corrupt-result view — values are NEVER guessed into enums.
export type ReadView = {
  legacy: boolean;
  sequence: number;
  occurred_at: string;
} & (
  | { legacy: true; corrupt?: boolean; summary: string }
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

// Defensive structured-read mapping (R2 schema parity): the read must
// match the FULL stored local.read.v1 shape — exact keys (no extras, no
// missing), exact enums, exact basis-item keys, every maxLength and
// maxItems, language pattern+length, complete provenance, and a usage
// that is a non-null non-array object — or the WHOLE read is rejected.
// No field is ever truncated, filtered, or guessed.
function toStructuredRead(value: unknown): StructuredRead | null {
  if (typeof value !== "object" || value === null || Array.isArray(value)) return null;
  const raw = value as Record<string, unknown>;
  const keys = Object.keys(raw);
  if (keys.length !== READ_KEYS.length
    || !keys.every((key) => (READ_KEYS as readonly string[]).includes(key))) return null;
  if (raw.schema !== "local.read.v1") return null;
  const { readiness, mode } = raw;
  if (!(READ_ENUMS.readiness as readonly string[]).includes(readiness as string)) return null;
  if (!(READ_ENUMS.mode as readonly string[]).includes(mode as string)) return null;
  if (typeof raw.judgment !== "string" || !raw.judgment.trim()
    || raw.judgment.length > READ_LIMITS.judgment) return null;
  if (typeof raw.premise !== "string" || raw.premise.length > READ_LIMITS.premise) return null;
  if (typeof raw.recommendation_summary !== "string"
    || raw.recommendation_summary.length > READ_LIMITS.recommendationSummary) return null;
  for (const key of ["unknowns", "change_conditions"] as const) {
    const list = raw[key];
    if (!Array.isArray(list) || list.length > READ_LIMITS[key === "unknowns" ? "unknowns" : "changeConditions"]
      || !list.every(isNonEmptyString)) return null;
  }
  if (!Array.isArray(raw.next_steps) || raw.next_steps.length > READ_LIMITS.nextSteps
    || !raw.next_steps.every(isNonEmptyString)) return null;
  if (raw.cautions !== undefined
    && (!Array.isArray(raw.cautions) || raw.cautions.length > READ_LIMITS.cautions
      || !raw.cautions.every(isNonEmptyString))) return null;
  if (!Array.isArray(raw.known_basis) || raw.known_basis.length > READ_LIMITS.knownBasis) return null;
  const basis: ReadBasisItem[] = [];
  for (const item of raw.known_basis) {
    if (typeof item !== "object" || item === null || Array.isArray(item)) return null;
    const entryKeys = Object.keys(item as object);
    if (entryKeys.length !== 2 || !entryKeys.includes("text") || !entryKeys.includes("kind")) return null;
    const entry = item as Record<string, unknown>;
    if (typeof entry.text !== "string" || !entry.text.trim()
      || entry.text.length > READ_LIMITS.basisText) return null;
    if (!(READ_ENUMS.basisKind as readonly string[]).includes(entry.kind as string)) return null;
    basis.push({ text: entry.text, kind: entry.kind as ReadBasisKind });
  }
  if (raw.language !== undefined
    && (typeof raw.language !== "string"
      || raw.language.length > READ_LIMITS.languageTag
      || !new RegExp(READ_LANGUAGE_PATTERN).test(raw.language))) return null;
  // provenance: exact keys, real digest, boolean flag, and usage that is
  // a non-null, NON-ARRAY object
  const provRaw = raw.provenance;
  if (typeof provRaw !== "object" || provRaw === null || Array.isArray(provRaw)) return null;
  const prov = provRaw as Record<string, unknown>;
  const provKeys = Object.keys(prov);
  if (provKeys.length !== 3
    || !provKeys.includes("long_term_context_used")
    || !provKeys.includes("prompt_sha256")
    || !provKeys.includes("usage")) return null;
  if (typeof prov.long_term_context_used !== "boolean") return null;
  if (typeof prov.prompt_sha256 !== "string"
    || !/^[0-9a-f]{64}$/.test(prov.prompt_sha256)) return null;
  if (typeof prov.usage !== "object" || prov.usage === null || Array.isArray(prov.usage)) return null;
  return {
    schema: "local.read.v1",
    readiness: readiness as StructuredRead["readiness"],
    mode: mode as StructuredRead["mode"],
    judgment: raw.judgment,
    premise: raw.premise,
    known_basis: basis,
    unknowns: raw.unknowns as string[],
    change_conditions: raw.change_conditions as string[],
    next_steps: raw.next_steps as string[],
    recommendation_summary: raw.recommendation_summary,
    cautions: raw.cautions === undefined ? undefined : (raw.cautions as string[]),
    language: raw.language === undefined ? undefined : (raw.language as string),
    provenance: {
      long_term_context_used: prov.long_term_context_used as boolean,
      prompt_sha256: prov.prompt_sha256 as string,
      usage: asUsage(prov.usage),
    },
  };
}

function isNonEmptyString(value: unknown): value is string {
  return typeof value === "string" && value.trim().length > 0;
}

// Map one persisted read event payload (thread_state `reads` entries) into
// the UI ReadView. A structured payload that fails contract validation
// degrades to an explicit CORRUPT legacy view (never guessed enums); a
// genuine legacy free-text summary keeps its text verbatim.
function toReadView(raw: Record<string, unknown>): ReadView {
  const base = {
    sequence: typeof raw.sequence === "number" ? raw.sequence : 0,
    occurred_at: asString(raw.occurred_at),
    usage: asUsage(raw.usage),
    prompt_sha256: asString(raw.prompt_sha256),
  };
  if (raw.legacy === false) {
    const read = toStructuredRead(raw.read);
    if (read !== null) {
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
    // structured payload failed the contract: degrade explicitly
    return { ...base, legacy: true, corrupt: true, summary: "" };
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
