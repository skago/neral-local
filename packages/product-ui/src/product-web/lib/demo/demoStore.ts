/** S4-R4A §6 — product-scoped Demo store backing PcosDemoContext.
 *
 *  Single authority: imports ONLY from allowlist.ts (DEMO_IDENTITY_EMAILS,
 *  findCompactScenario, DemoIdentityEmail). No catalog.ts import, no
 *  duplicate identity array. Session-scoped, schema-versioned, validated
 *  against allowlists on read — tampered storage falls back to disabled
 *  defaults. */

import {
  DEMO_IDENTITY_EMAILS,
  findCompactScenario,
  type DemoIdentityEmail,
} from "./allowlist";

const STORAGE_KEY = "pcos.demo.state.v1";
const SCHEMA_VERSION = 1;

export interface DemoStoreState {
  identityEmail: DemoIdentityEmail | null;
  scenarioId: string | null;
}

export function defaultDemoStoreState(): DemoStoreState {
  return { identityEmail: null, scenarioId: null };
}

function isValidIdentity(value: unknown): value is DemoIdentityEmail {
  return typeof value === "string" && (DEMO_IDENTITY_EMAILS as readonly string[]).includes(value);
}

function isValidScenarioId(value: unknown): value is string {
  return (
    typeof value === "string"
    && findCompactScenario(value) !== null
  );
}

export function readDemoStoreState(): DemoStoreState {
  if (typeof window === "undefined") return defaultDemoStoreState();
  let raw: string | null = null;
  try {
    raw = window.sessionStorage.getItem(STORAGE_KEY);
  } catch {
    return defaultDemoStoreState();
  }
  if (!raw) return defaultDemoStoreState();
  try {
    const parsed = JSON.parse(raw) as {
      schema_version?: unknown;
      identityEmail?: unknown;
      scenarioId?: unknown;
    };
    if (parsed.schema_version !== SCHEMA_VERSION) return defaultDemoStoreState();
    const identityEmail = isValidIdentity(parsed.identityEmail)
      ? parsed.identityEmail
      : null;
    const scenarioId = isValidScenarioId(parsed.scenarioId)
      ? parsed.scenarioId
      : null;
    return { identityEmail, scenarioId };
  } catch {
    return defaultDemoStoreState();
  }
}

export function writeDemoStoreState(state: DemoStoreState): void {
  if (typeof window === "undefined") return;
  try {
    window.sessionStorage.setItem(
      STORAGE_KEY,
      JSON.stringify({
        schema_version: SCHEMA_VERSION,
        identityEmail: state.identityEmail,
        scenarioId: state.scenarioId,
      }),
    );
  } catch {
    // storage unavailable → state stays in memory for this page only
  }
}

export function clearDemoStoreState(): void {
  if (typeof window === "undefined") return;
  try {
    window.sessionStorage.removeItem(STORAGE_KEY);
  } catch {
    // ignore
  }
}

export function selectIdentity(state: DemoStoreState, email: DemoIdentityEmail): DemoStoreState {
  const next: DemoStoreState = { identityEmail: email, scenarioId: null };
  writeDemoStoreState(next);
  return next;
}

export function selectScenario(state: DemoStoreState, scenarioId: string): DemoStoreState {
  if (!state.identityEmail || !isValidScenarioId(scenarioId)) return state;
  const next: DemoStoreState = { ...state, scenarioId };
  writeDemoStoreState(next);
  return next;
}
