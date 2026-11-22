/** S4-R4A §3 — PURE snapshot validator for the sandbox header emission.
 *
 *  This module contains ZERO I/O: no sessionStorage reads, no accessor
 *  calls, no React state, no environment reads. Every value comes from the
 *  frozen request snapshot constructed by client.ts after token acquisition.
 *  The emitter validates and returns — it never fetches, never mutates,
 *  never throws.
 *
 *  §1 URL canonicalization lives here too (pure), but the same-origin /
 *  root-relative path gate is in client.ts BEFORE any header derivation. */

import {
  findCompactScenario,
  DEMO_IDENTITY_EMAILS,
  type DemoActionKind,
} from "./allowlist";

const RESERVED_SANDBOX_HEADER = "x-neral-sandbox-fixture-key";
const CANONICAL_LOCALES = ["en", "zh-CN"] as const;
type CanonicalLocale = (typeof CANONICAL_LOCALES)[number];

function isCanonicalLocale(value: unknown): value is CanonicalLocale {
  return typeof value === "string" && (CANONICAL_LOCALES as readonly string[]).includes(value);
}

function localeSuffix(locale: CanonicalLocale): "_en" | "_zh_cn" {
  return locale === "en" ? "_en" : "_zh_cn";
}

// ---------------------------------------------------------------------------
// §1: URL canonicalization (pure — no I/O)
// ---------------------------------------------------------------------------

/** Canonicalize a ROOT-RELATIVE path to its URL components.
 *  Returns null for hazards: dot segments, encoded dots/slashes/backslashes.
 *  §一 (R4A-R4): ALL hazard checks apply to the PATHNAME only — the string is
 *  split at the first '?', and the query travels verbatim to the URL parser.
 *  Legal query percent-encoding (%2F, %2E, %5C, %25, UTF-8) and literal
 *  path-like query fragments (?q=/../) are NOT pathname hazards. The
 *  pathname itself keeps the full ban: dot segments, encoded separators,
 *  backslashes, and (enforced by the caller) any percent escape.
 *  NOTE: same-origin/root-relative validation happens in client.ts BEFORE
 *  this function is called. */
export function canonicalizePath(
  rootRelativePath: string,
  baseOrigin: string,
): { pathname: string; search: string; canonicalUrl: string } | null {
  try {
    const queryStart = rootRelativePath.indexOf("?");
    const rawPathname = queryStart === -1
      ? rootRelativePath
      : rootRelativePath.slice(0, queryStart);
    if (rawPathname.includes("/../") || rawPathname.includes("/./")) return null;
    const lower = rawPathname.toLowerCase();
    if (lower.includes("%2e") || lower.includes("%2f") || lower.includes("%5c")) return null;
    if (rawPathname.includes("\\")) return null;

    // the FULL string (pathname + verbatim query) goes to the URL parser —
    // the query cannot alter the resulting pathname
    const url = new URL(rootRelativePath, baseOrigin);
    return {
      pathname: url.pathname,
      search: url.search,
      canonicalUrl: url.toString(),
    };
  } catch {
    return null;
  }
}

// ---------------------------------------------------------------------------
// §1.3: action query contract (separate from generic query compatibility)
// ---------------------------------------------------------------------------

/** The sandbox action layer's frozen query contract — ONLY ?retry=true
 *  is legal for ANALYSIS_RETRY on the run shape. All other actions must
 *  have an empty query. Generic API queries (admin/history/pagination)
 *  are NOT affected — they simply don't participate in sandbox validation. */
export function actionQueryMatches(
  action: DemoActionKind,
  search: string,
): boolean {
  if (!search) return true;
  if (search === "?retry=true" && action === "ANALYSIS_RETRY") return true;
  return false;
}

// ---------------------------------------------------------------------------
// Action rules: the closed action→method/path/body contract
// ---------------------------------------------------------------------------

interface ActionRule {
  method: string;
  path: RegExp;
  bodyDiscriminator?: (body: unknown) => boolean;
  /** §3.6: exact operation candidates for this action — locale-suffixed
   *  first, unsuffixed fallback. No prefix matching. */
  operationCandidates: (locale: CanonicalLocale) => readonly string[];
}

const coreCandidates = (base: string) => (locale: CanonicalLocale) =>
  [`${base}${localeSuffix(locale)}`, base] as const;

const ACTION_RULES = new Map<DemoActionKind, ActionRule>([
  ["INITIAL_ANALYSIS", {
    method: "POST",
    path: /^\/api\/v1\/decision-threads\/[0-9a-f-]+\/analysis\/run$/,
    operationCandidates: coreCandidates("initial_analysis"),
  }],
  ["CLARIFIED_ANALYSIS", {
    method: "POST",
    path: /^\/api\/v1\/decision-threads\/[0-9a-f-]+\/analysis\/run$/,
    operationCandidates: coreCandidates("clarified_analysis"),
  }],
  ["ANALYSIS_RETRY", {
    method: "POST",
    path: /^\/api\/v1\/decision-threads\/[0-9a-f-]+\/analysis\/(retry|run)$/,
    operationCandidates: coreCandidates("analysis_retry"),
  }],
  ["OUTCOME_REVIEW", {
    method: "POST",
    path: /^\/api\/v1\/decision-threads\/[0-9a-f-]+\/outcome\/review$/,
    operationCandidates: coreCandidates("outcome_review"),
  }],
  ["MEANING_GENERATE", {
    method: "POST",
    path: /^\/api\/v1\/patterns\/[0-9a-f-]+\/meaning\/generate$/,
    bodyDiscriminator: (body) => {
      if (body === null || body === undefined) return false;
      if (typeof body !== "object" || Array.isArray(body)) return false;
      const regen = (body as { regenerate?: unknown }).regenerate;
      return regen === undefined || regen === false;
    },
    operationCandidates: coreCandidates("meaning_generate"),
  }],
  ["PATTERN_DISCOVERY", {
    method: "POST",
    path: /^\/api\/v1\/patterns\/discover\/automatic$/,
    bodyDiscriminator: (body) =>
      typeof body === "object" && body !== null && !Array.isArray(body)
      && typeof (body as { ui_locale?: unknown }).ui_locale === "string"
      && isCanonicalLocale((body as { ui_locale?: unknown }).ui_locale),
    operationCandidates: coreCandidates("pattern_discovery"),
  }],
]);

// ---------------------------------------------------------------------------
// §3: PURE snapshot validation — no I/O, no accessors, no storage
// ---------------------------------------------------------------------------

export interface SandboxSnapshot {
  pathname: string;
  search: string;
  method: string;
  bodyText: string | null;
  demoAction: DemoActionKind | null;
  liveIdentityEmail: string | null;
  liveScenarioId: string | null;
  locale: string;
  storedIdentityEmail: string | null;
  storedScenarioId: string | null;
  demoEnabled: boolean;
}

/** §3: the pure validator. All state comes from the snapshot. */
export function emitValidatedSandboxHeader(
  snapshot: SandboxSnapshot,
): string | null {
  try {
    if (!snapshot.demoEnabled) return null;
    if (!snapshot.demoAction) return null;

    const rule = ACTION_RULES.get(snapshot.demoAction);
    if (!rule) return null;

    if (rule.method !== snapshot.method.toUpperCase()) return null;
    if (!rule.path.test(snapshot.pathname)) return null;
    if (!actionQueryMatches(snapshot.demoAction, snapshot.search)) return null;

    // retry on run WITHOUT ?retry=true is the initial/clarified shape
    if (
      snapshot.demoAction === "ANALYSIS_RETRY"
      && snapshot.pathname.endsWith("/analysis/run")
      && snapshot.search !== "?retry=true"
    ) {
      return null;
    }

    let bodyParsed: unknown = null;
    if (snapshot.bodyText) {
      try {
        bodyParsed = JSON.parse(snapshot.bodyText);
      } catch {
        bodyParsed = null;
      }
    }
    if (rule.bodyDiscriminator && !rule.bodyDiscriminator(bodyParsed)) {
      return null;
    }

    let canonicalLocale: CanonicalLocale | null = null;
    if (bodyParsed && typeof bodyParsed === "object") {
      const localeField = bodyParsed as { ui_locale?: unknown; locale?: unknown };
      if (typeof localeField.ui_locale === "string") {
        if (!isCanonicalLocale(localeField.ui_locale)) return null;
        canonicalLocale = localeField.ui_locale;
      } else if (typeof localeField.locale === "string") {
        if (!isCanonicalLocale(localeField.locale)) return null;
        canonicalLocale = localeField.locale;
      }
    }
    if (canonicalLocale === null) {
      if (!isCanonicalLocale(snapshot.locale)) return null;
      canonicalLocale = snapshot.locale;
    }

    // §3.3: live identity allowlisted AND == stored identity
    if (!DEMO_IDENTITY_EMAILS.includes(snapshot.liveIdentityEmail as never)) {
      return null;
    }
    if (snapshot.liveIdentityEmail !== snapshot.storedIdentityEmail) return null;

    // §3.3+§3.4: live scenario allowlisted AND == stored scenario
    // (tampering sessionStorage scenarioId → mismatch → NO header)
    if (snapshot.liveScenarioId === null) return null;
    if (snapshot.liveScenarioId !== snapshot.storedScenarioId) return null;

    const scenario = findCompactScenario(snapshot.liveScenarioId);
    if (!scenario) return null;

    // §3.6: operation from the EXACT candidate set — no prefix matching
    const candidates = rule.operationCandidates(canonicalLocale);
    const operation = candidates.find((c) => scenario.declaredOperations.includes(c));
    if (!operation) return null;

    return `${snapshot.liveScenarioId}::${operation}`;
  } catch {
    return null;
  }
}

// ---------------------------------------------------------------------------
// §1: HeadersInit normalization + reserved-header filtering (pure)
// ---------------------------------------------------------------------------

export function normalizeHeadersInit(
  headers: HeadersInit | undefined,
): Record<string, string> {
  const normalized: Record<string, string> = {};
  if (!headers) return normalized;
  if (headers instanceof Headers) {
    headers.forEach((value, key) => {
      normalized[key.toLowerCase()] = value;
    });
    return normalized;
  }
  if (Array.isArray(headers)) {
    for (const entry of headers) {
      if (Array.isArray(entry) && entry.length === 2) {
        normalized[String(entry[0]).toLowerCase()] = String(entry[1]);
      }
    }
    return normalized;
  }
  for (const [key, value] of Object.entries(headers)) {
    normalized[key.toLowerCase()] = String(value);
  }
  return normalized;
}

export function filterReservedHeader(
  headers: HeadersInit | undefined,
): { filtered: Record<string, string>; overrideAttempt: boolean; credentialOverride: boolean } {
  const normalized = normalizeHeadersInit(headers);
  // §二 (R4A-R3): authorization and x-workspace-id are TRUSTED transport
  // values — a caller attempt is stripped at entry; only fixed booleans are
  // recorded, never the injected values.
  const overrideAttempt = RESERVED_SANDBOX_HEADER in normalized;
  const credentialOverride =
    "authorization" in normalized || "x-workspace-id" in normalized;
  delete normalized[RESERVED_SANDBOX_HEADER];
  delete normalized["authorization"];
  delete normalized["x-workspace-id"];
  // Correlation ids are generated by the canonical client; callers cannot
  // inject user-controlled values into logs or cross-request traces.
  delete normalized["x-request-id"];
  return { filtered: normalized, overrideAttempt, credentialOverride };
}

// ---------------------------------------------------------------------------
// §三 (R4A-R3): Live demo state — module-level registry over a STATE GETTER.
// The provider keeps ONE current-state ref, updated synchronously on every
// render; the registered getter returns that ref's live content. The
// authorization contract is evaluated AT READ TIME inside this module —
// there is no render-closure that can go stale in a passive-effect window.
// Exactly ONE registration is live at a time; the opaque disposer only
// takes effect while its registration is the current owner (StrictMode-safe,
// multi-provider-safe). resetLiveAccessors() force-blocks regardless of
// ownership and permanently stales every disposer held before it.
// ---------------------------------------------------------------------------

export type DemoAuthStatus = "loading" | "authenticated" | "unauthenticated" | "session_error";

/** The full live authorization state, read fresh on every getter call. */
export interface LiveDemoState {
  enabled: boolean;
  status: DemoAuthStatus;
  identityEmail: string | null;
  locale: string;
  scenarioId: string | null;
}

// §4.5: locale default must NOT authorize any header — a non-canonical
// sentinel value that fails the canonical locale check
export const BLOCKING_LOCALE = "__unset__";

let currentOwnerToken: symbol | null = null;
let currentStateGetter: (() => LiveDemoState) | null = null;

/** Evaluate the FULL contract at read time. Any unmet condition blocks all
 *  three values together (identity null, scenario null, locale sentinel). */
function authorizedRead(): { identity: string | null; locale: string; scenario: string | null } {
  const getter = currentStateGetter;
  const state = getter ? getter() : null;
  const authorized =
    !!state
    && state.enabled === true
    && state.status === "authenticated"
    && typeof state.identityEmail === "string"
    && (DEMO_IDENTITY_EMAILS as readonly string[]).includes(state.identityEmail)
    && isCanonicalLocale(state.locale)
    && typeof state.scenarioId === "string"
    && findCompactScenario(state.scenarioId) !== null;
  if (!authorized) {
    return { identity: null, locale: BLOCKING_LOCALE, scenario: null };
  }
  return { identity: state.identityEmail, locale: state.locale, scenario: state.scenarioId };
}

/** Register the live state getter for the current Demo provider instance.
 *  Returns an opaque disposer: calling it resets the registry ONLY if this
 *  registration is still the current owner. */
export function registerLiveDemoState(getState: () => LiveDemoState): () => void {
  const ownerToken = Symbol("pcos-demo-state-owner");
  currentOwnerToken = ownerToken;
  currentStateGetter = getState;
  return () => {
    if (currentOwnerToken !== ownerToken) return;
    resetLiveAccessors();
  };
}

/** Force-block: restore the blocking defaults regardless of ownership.
 *  Used by the provider on disable and by test teardown. */
export function resetLiveAccessors(): void {
  currentOwnerToken = null;
  currentStateGetter = null;
}

export function getDemoIdentityEmail(): string | null {
  return authorizedRead().identity;
}

export function getLiveLocale(): string {
  return authorizedRead().locale;
}

export function getLiveScenarioId(): string | null {
  return authorizedRead().scenario;
}
