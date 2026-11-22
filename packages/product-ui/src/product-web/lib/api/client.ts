import type { ApiErrorEnvelope } from "../../types";
import { getAccessToken } from "../auth/session";
import { isSessionInvalidatingAuthError } from "../auth/errorPolicy";
import { notifySessionInvalidated } from "../auth/sessionLifecycle";
import { isSensitivePathBlocked } from "../demo/guard";
import { isDemoModeEnabled } from "../demo/demoMode";
import {
  canonicalizePath,
  emitValidatedSandboxHeader,
  filterReservedHeader,
  getDemoIdentityEmail,
  getLiveLocale,
  getLiveScenarioId,
} from "../demo/emit";
import { readDemoStoreState } from "../demo/demoStore";
import type { DemoActionKind } from "../demo/allowlist";
import { createRequestId } from "../../../platform/runtime/web/lib/monitoring/requestId";

export const apiBase = process.env.NEXT_PUBLIC_API_URL || (typeof window !== "undefined" ? window.location.origin : "http://127.0.0.1");

export class PcosApiError extends Error {
  constructor(
    readonly code: string,
    message: string,
    readonly status: number,
    readonly retryable: boolean,
    readonly requestId: string | null = null,
    readonly dimension: string | null = null,
    readonly planTier: string | null = null,
  ) {
    super(message);
    this.name = "PcosApiError";
  }
}

/** OBS-P0-2 §8: network/DNS/TLS failure with no backend response gets one
 *  bounded frontend operational event; the original error continues. */
function reportFetchTransportFailure(error: unknown): void {
  if (error instanceof TypeError) {
    void import("../../../platform/runtime/web/lib/monitoring/sentry").then(
      ({ reportNetworkFailure }) => reportNetworkFailure(error),
    );
  }
}

/** S4-R2 §2: the request options carry a CLOSED-UNION DemoActionKind —
 *  never a raw sandboxInvocation string. */
export interface DemoRequestOptions {
  demoAction?: DemoActionKind;
}

// ---------------------------------------------------------------------------
// §2 (R4A-R2): canonical path pipeline — the shared pure entry stage used by
// request() AND requestBlob(). It runs BEFORE the token, BEFORE any await,
// BEFORE any header exists, and before any fetch target is derivable:
//   (1) must be a single-slash root-relative path;
//   (2) canonicalize (rejects dot segments, encoded dots/slashes/backslashes);
//   (3) canonicalization failure → fixed PcosApiError;
//   (4) sensitive-path guard on the CANONICAL pathname (URL rewriting cannot
//       normalize a sensitive endpoint into reachability);
//   (5) return the canonical components — the only path material fetch sees.
// Only after this pipeline may getAccessToken() be called. There is no raw
// path fetch anywhere in this module: `${apiBase}${rawPath}` does not exist.
// Every error is fixed and never echoes the input path.
// ---------------------------------------------------------------------------

function isRootRelativeApiPath(path: string): boolean {
  if (!path.startsWith("/")) return false;
  if (path.startsWith("//")) return false;
  const lower = path.toLowerCase();
  if (lower.startsWith("http:") || lower.startsWith("https:")) return false;
  if (lower.startsWith("javascript:") || lower.startsWith("data:")) return false;
  if (path.includes("\\")) return false;
  // userinfo pattern (user:pass@) — the @ in a path after / is suspicious
  if (/^[^/?]*@/.test(path.slice(1))) return false;
  return true;
}

interface CanonicalApiPath {
  canonicalUrl: string;
  pathname: string;
  search: string;
}

function prepareApiPath(rawPath: string): CanonicalApiPath {
  if (!isRootRelativeApiPath(rawPath)) {
    throw new PcosApiError(
      "request.path_rejected",
      "Request path is not a valid root-relative API path",
      400,
      false,
    );
  }
  // §一 (R4A-R3): the PATHNAME must be percent-escape-free. WHATWG URL keeps
  // escapes verbatim in pathname (%65xport stays %65xport) while the backend
  // decodes them before routing — an escaped sensitive endpoint would dodge
  // the guard below. Split at the first '?': the query string keeps normal
  // URL encoding; the pathname allows none (single or double encoded alike —
  // no decode rounds, no normalization games).
  const queryStart = rawPath.indexOf("?");
  const rawPathname = queryStart === -1 ? rawPath : rawPath.slice(0, queryStart);
  if (rawPathname.includes("%")) {
    throw new PcosApiError(
      "request.canonicalization_failed",
      "Request path failed canonicalization validation",
      400,
      false,
    );
  }
  const canonical = canonicalizePath(rawPath, apiBase);
  if (!canonical) {
    throw new PcosApiError(
      "request.canonicalization_failed",
      "Request path failed canonicalization validation",
      400,
      false,
    );
  }
  if (isSensitivePathBlocked(canonical.pathname, isDemoModeEnabled())) {
    throw new PcosApiError(
      "demo.sensitive_blocked",
      "Unavailable in the local demo (synthetic data only)",
      403,
      false,
    );
  }
  return canonical;
}

// ---------------------------------------------------------------------------
// §3 (R4A-R2): request snapshots — HONEST definitions.
//
//  • TRANSPORT snapshot (buildTransportSnapshot): the scalar/JSON/header
//    fields are copied ONCE at ENTRY — synchronously, before any await.
//    method, body-text, filtered headers, cache, credentials, redirect,
//    mode, keepalive and the workspace id are entry values. fetch() uses
//    ONLY this copy.
//  • BodyInit and AbortSignal are NOT deep-frozen: the caller's native
//    reference is passed through with the browser's native semantics
//    (mutating an ArrayBuffer the body points at, or aborting the signal,
//    behaves exactly as the platform defines for a direct fetch call).
//    No immutability is claimed for these two fields.
//  • SECURITY snapshot: the live identity/scenario/locale plus the validated
//    store read at ENTRY — re-verified after token acquisition, and again
//    before a workspace retry, for sandbox-participating requests only.
//  • WORKSPACE id: captured once at ENTRY from localStorage; the retry path
//    removes it from storage and from the retry headers only.
//  • RETRY: reuses the transport snapshot verbatim; only the security state
//    is re-verified — transport fields are never re-read from the caller.
// ---------------------------------------------------------------------------

interface FrozenRequest {
  canonicalUrl: string;
  pathname: string;
  search: string;
  method: string;
  body: BodyInit | null | undefined;
  bodyText: string | null;
  filteredHeaders: Record<string, string>;
  overrideAttempt: boolean;
  cache: RequestCache | undefined;
  signal: AbortSignal | null | undefined;
  credentials: RequestCredentials | undefined;
  redirect: RequestRedirect | undefined;
  mode: RequestMode | undefined;
  keepalive: boolean | undefined;
  token: string;
  requestId: string;
  workspaceId: string | null;
  demoAction: DemoActionKind | null;
  liveIdentityEmail: string | null;
  liveScenarioId: string | null;
  locale: string;
  storedIdentityEmail: string | null;
  storedScenarioId: string | null;
  demoEnabled: boolean;
}

/** Everything the request needs, read once at entry — the raw RequestInit
 *  is never touched again after this. */
interface EntryCapture {
  method: RequestInit["method"];
  body: BodyInit | null | undefined;
  cache: RequestInit["cache"];
  signal: AbortSignal | null | undefined;
  credentials: RequestInit["credentials"];
  redirect: RequestInit["redirect"];
  mode: RequestInit["mode"];
  keepalive: RequestInit["keepalive"];
  headers: Record<string, string>;
  requestId: string;
  overrideAttempt: boolean;
  demoAction: DemoActionKind | null;
  liveIdentityEmail: string | null;
  liveScenarioId: string | null;
  liveLocale: string;
  storedIdentityEmail: string | null;
  storedScenarioId: string | null;
  workspaceId: string | null;
  /** §四 (R4A-R3): captured ONCE at entry — never re-read after the token. */
  demoEnabled: boolean;
}

function buildTransportSnapshot(
  canonical: CanonicalApiPath,
  capture: EntryCapture,
  token: string,
): FrozenRequest {
  // non-string body with a demo action → the body contract cannot be
  // verified → the sandbox header is suppressed (the request still proceeds)
  const bodyIsString = typeof capture.body === "string" || capture.body == null;
  return {
    canonicalUrl: canonical.canonicalUrl,
    pathname: canonical.pathname,
    search: canonical.search,
    method: (capture.method ?? "GET").toUpperCase(),
    body: capture.body,
    bodyText: typeof capture.body === "string" ? capture.body : null,
    filteredHeaders: capture.headers,
    overrideAttempt: capture.overrideAttempt,
    cache: capture.cache,
    signal: capture.signal ?? null,
    credentials: capture.credentials,
    redirect: capture.redirect,
    mode: capture.mode,
    keepalive: capture.keepalive,
    token,
    requestId: capture.requestId,
    workspaceId: capture.workspaceId,
    demoAction: capture.demoAction,
    liveIdentityEmail: capture.liveIdentityEmail,
    liveScenarioId: capture.liveScenarioId,
    locale: capture.liveLocale,
    storedIdentityEmail: capture.storedIdentityEmail,
    storedScenarioId: capture.storedScenarioId,
    // §四 (R4A-R3): from the SINGLE entry capture — never a second read
    demoEnabled: capture.demoEnabled && bodyIsString,
  };
}

// ---------------------------------------------------------------------------
// §4 (R4A-R2): security state — read/compare helpers. The gate applies ONLY
// to sandbox-participating requests (Demo precisely enabled AND demoAction
// present). Ordinary requests never fail on demo state changes and never
// carry a sandbox header.
// ---------------------------------------------------------------------------

interface SecurityState {
  identityEmail: string | null;
  scenarioId: string | null;
  locale: string;
  storedIdentityEmail: string | null;
  storedScenarioId: string | null;
}

function readSecurityState(): SecurityState {
  const store = readDemoStoreState();
  return {
    identityEmail: getDemoIdentityEmail(),
    scenarioId: getLiveScenarioId(),
    locale: getLiveLocale(),
    storedIdentityEmail: store.identityEmail,
    storedScenarioId: store.scenarioId,
  };
}

function assertSecurityUnchanged(entry: SecurityState): void {
  const current = readSecurityState();
  const mismatch =
    current.identityEmail !== entry.identityEmail
    || current.scenarioId !== entry.scenarioId
    || current.locale !== entry.locale
    || current.storedIdentityEmail !== entry.storedIdentityEmail
    || current.storedScenarioId !== entry.storedScenarioId;
  if (mismatch) {
    // fixed safe error — never echoes which state drifted
    throw new PcosApiError(
      "demo.state_changed",
      "Demo state changed during request; please retry",
      409,
      false,
    );
  }
}

function buildFetchHeaders(
  frozen: FrozenRequest,
  sandboxHeader: string | null,
  workspaceOverride?: string | null,
): Record<string, string> {
  const workspaceId = workspaceOverride !== undefined ? workspaceOverride : frozen.workspaceId;
  // §二 (R4A-R3): caller headers expand FIRST (trusted authorization/
  // x-workspace-id already stripped at entry), the authoritative token,
  // workspace and sandbox values are written LAST — no caller header can
  // override a trusted value, and a null workspaceOverride (retry) leaves
  // x-workspace-id absent no matter what the caller sent.
  return {
    accept: "application/json",
    ...(frozen.bodyText !== null ? { "content-type": "application/json" } : {}),
    ...frozen.filteredHeaders,
    authorization: `Bearer ${frozen.token}`,
    "x-request-id": frozen.requestId,
    ...(workspaceId ? { "x-workspace-id": workspaceId } : {}),
    ...(sandboxHeader
      ? { "x-neral-sandbox-fixture-key": sandboxHeader }
      : {}),
  };
}

async function doFetch(
  frozen: FrozenRequest,
  workspaceOverride?: string | null,
): Promise<Response> {
  // §1.3: caller reserved-header override → NO sandbox header for this
  // request (the caller's value is stripped, the request continues)
  const sandboxHeader = frozen.overrideAttempt
    ? null
    : emitValidatedSandboxHeader({
    pathname: frozen.pathname,
    search: frozen.search,
    method: frozen.method,
    bodyText: frozen.bodyText,
    demoAction: frozen.demoAction,
    liveIdentityEmail: frozen.liveIdentityEmail,
    liveScenarioId: frozen.liveScenarioId,
    locale: frozen.locale,
    storedIdentityEmail: frozen.storedIdentityEmail,
    storedScenarioId: frozen.storedScenarioId,
    demoEnabled: frozen.demoEnabled,
  });
  const headers = buildFetchHeaders(frozen, sandboxHeader, workspaceOverride);
  try {
    return await fetch(frozen.canonicalUrl, {
      method: frozen.method,
      body: frozen.body ?? undefined,
      cache: frozen.cache ?? "no-store",
      signal: frozen.signal ?? undefined,
      credentials: frozen.credentials,
      redirect: frozen.redirect,
      mode: frozen.mode,
      keepalive: frozen.keepalive,
      headers,
    });
  } catch (error) {
    reportFetchTransportFailure(error);
    throw error;
  }
}

export async function request<T>(
  path: string,
  init: RequestInit = {},
  retrySelectedWorkspace = true,
  demoOptions: DemoRequestOptions = {},
): Promise<T> {
  // §2: canonical path pipeline BEFORE token/fetch/headers — dangerous paths
  // can never reach a token call, a fetch, or header derivation
  const canonical = prepareApiPath(path);

  // §3: entry capture — read EVERYTHING once, synchronously, before any
  // await. Caller mutations during the token gap are invisible.
  const { filtered, overrideAttempt } = filterReservedHeader(init.headers);
  const entryStoreRead = readDemoStoreState();
  const entryDemoEnabled = isDemoModeEnabled();
  const capture: EntryCapture = {
    method: init.method,
    body: init.body,
    cache: init.cache,
    signal: init.signal,
    credentials: init.credentials,
    redirect: init.redirect,
    mode: init.mode,
    keepalive: init.keepalive,
    headers: filtered,
    requestId: createRequestId(),
    overrideAttempt,
    demoAction: demoOptions.demoAction ?? null,
    liveIdentityEmail: getDemoIdentityEmail(),
    liveScenarioId: getLiveScenarioId(),
    liveLocale: getLiveLocale(),
    // single validated store read — never two reads that could straddle a
    // mid-entry tamper and mix identity/scenario from different states
    storedIdentityEmail: entryStoreRead.identityEmail,
    storedScenarioId: entryStoreRead.scenarioId,
    workspaceId: typeof window === "undefined"
      ? null
      : window.localStorage.getItem("platform.workspace_id"),
    demoEnabled: entryDemoEnabled,
  };
  const entrySecurity: SecurityState = {
    identityEmail: capture.liveIdentityEmail,
    scenarioId: capture.liveScenarioId,
    locale: capture.liveLocale,
    storedIdentityEmail: capture.storedIdentityEmail,
    storedScenarioId: capture.storedScenarioId,
  };
  // §4: sandbox-participating = Demo precisely enabled (single entry
  // capture) AND a demoAction was declared at the call site. Only these
  // requests are gated.
  const sandboxParticipating = capture.demoEnabled && capture.demoAction !== null;

  const token = await getAccessToken();
  if (!token) {
    const error = new PcosApiError("auth.unauthenticated", "Authentication required", 401, false);
    if (isSessionInvalidatingAuthError(error)) notifySessionInvalidated();
    throw error;
  }

  // §4: security gate — ONLY for sandbox-participating requests
  if (sandboxParticipating) assertSecurityUnchanged(entrySecurity);

  // §3: transport snapshot — init/demoOptions are never read again
  const frozen = buildTransportSnapshot(canonical, capture, token);

  // §2.5: workspace-not_found retry — reuses the transport snapshot verbatim
  // (does NOT recursively call request()); retries at most once; the only
  // header change is x-workspace-id removal. §5: the security state is
  // re-verified before the second fetch — never the transport fields.
  let response: Response;
  if (retrySelectedWorkspace && frozen.workspaceId) {
    const first = await doFetch(frozen);
    if (
      first.status === 404
      && first.ok === false
    ) {
      const body = (await first.json().catch(() => ({}))) as ApiErrorEnvelope;
      if (body.error?.code === "workspace.not_found") {
        // §5: re-verify the security state against the ENTRY snapshot —
        // a logout/loading/identity switch after the first response must
        // NOT resend the old token or the old sandbox header
        if (sandboxParticipating) assertSecurityUnchanged(entrySecurity);
        if (typeof window !== "undefined") {
          window.localStorage.removeItem("platform.workspace_id");
        }
        const retryResponse = await doFetch(frozen, null);
        return processResponse<T>(retryResponse);
      }
    }
    response = first;
  } else {
    response = await doFetch(frozen);
  }

  return processResponse<T>(response);
}

/** Shared response processing — extracted so the workspace retry path and
 *  the normal path have identical error handling. */
async function processResponse<T>(response: Response): Promise<T> {
  if (!response.ok) {
    const body = (await response.json().catch(() => ({}))) as ApiErrorEnvelope;
    const error = new PcosApiError(
      body.error?.code ?? "request_failed",
      body.error?.message ?? "Request failed",
      response.status,
      body.error?.retryable ?? response.status >= 500,
      response.headers.get("x-request-id"),
      (body.error as { dimension?: string } | undefined)?.dimension ?? null,
      (body.error as { plan_tier?: string } | undefined)?.plan_tier ?? null,
    );
    if (isSessionInvalidatingAuthError(error)) notifySessionInvalidated();
    throw error;
  }
  if (response.status === 204) return undefined as T;
  return response.json() as Promise<T>;
}

/** AUTH-P0-3 §18: blob-capable sibling of request(). S4-R4A-R2 §3: identical
 *  entry discipline — canonical path pipeline BEFORE the token, every
 *  transport field captured at entry, fetch ONLY the canonical URL, reserved
 *  sandbox header stripped at entry, and the Blob transport NEVER emits a
 *  sandbox fixture header. No workspace retry (single-shot export). */
export async function requestBlob(
  path: string,
  init: RequestInit = {},
): Promise<Blob> {
  const canonical = prepareApiPath(path);

  // §3: entry capture — method/headers/cache/credentials/redirect/mode/
  // signal/body + workspace are read ONCE, synchronously; the raw init is
  // never read again after the token gap
  const { filtered } = filterReservedHeader(init.headers);
  const capture = {
    method: init.method,
    body: init.body,
    cache: init.cache,
    signal: init.signal,
    credentials: init.credentials,
    redirect: init.redirect,
    mode: init.mode,
    headers: filtered,
    requestId: createRequestId(),
    workspaceId: typeof window === "undefined"
      ? null
      : window.localStorage.getItem("platform.workspace_id"),
  };

  const token = await getAccessToken();
  if (!token) {
    const error = new PcosApiError("auth.unauthenticated", "Authentication required", 401, false);
    if (isSessionInvalidatingAuthError(error)) notifySessionInvalidated();
    throw error;
  }

  let response: Response;
  try {
    response = await fetch(canonical.canonicalUrl, {
      method: capture.method ?? "GET",
      body: capture.body,
      cache: capture.cache ?? "no-store",
      signal: capture.signal,
      credentials: capture.credentials,
      redirect: capture.redirect,
      mode: capture.mode,
      // §二 (R4A-R3): caller headers first (trusted values stripped at
      // entry), authoritative token/workspace written last
      headers: {
        accept: "application/json",
        ...capture.headers,
        authorization: `Bearer ${token}`,
        "x-request-id": capture.requestId,
        ...(capture.workspaceId ? { "x-workspace-id": capture.workspaceId } : {}),
      },
    });
  } catch (error) {
    reportFetchTransportFailure(error);
    throw error;
  }
  if (!response.ok) {
    const body = (await response.json().catch(() => ({}))) as ApiErrorEnvelope;
    const error = new PcosApiError(
      body.error?.code ?? "request_failed",
      body.error?.message ?? "Request failed",
      response.status,
      body.error?.retryable ?? response.status >= 500,
    );
    if (isSessionInvalidatingAuthError(error)) notifySessionInvalidated();
    throw error;
  }
  return response.blob();
}
