// Decision lifecycle mapping for the Local Home/Workspace — pure logic.
//
// Product copy comes from the i18n layer; this module only maps pipeline
// phases to (a) a lifecycle group for Home and (b) a status copy key.
// Raw phase values are never rendered (UI-PARITY-006).
// R1: analysis_ready gets its own read_ready group — a decision with a
// ready read is "There's a read ready", NOT "still thinking".

export type LifecycleGroup =
  | "thinking"
  | "readReady"
  | "decided"
  | "waiting"
  | "done";

export function lifecycleGroup(phase: string): LifecycleGroup {
  switch (phase) {
    case "analysis_ready":
      return "readReady";
    case "decided":
      return "decided";
    case "outcome_recorded":
      return "waiting";
    case "review_ready":
      return "done";
    default:
      // draft — still forming the decision
      return "thinking";
  }
}

export function statusKey(phase: string): string {
  switch (phase) {
    case "draft":
      return "status.draft";
    case "analysis_ready":
      return "status.analysis_ready";
    case "decided":
      return "status.decided";
    case "outcome_recorded":
      return "status.outcome_recorded";
    case "review_ready":
      return "status.review_ready";
    default:
      return "status.draft";
  }
}

// Natural-language date for list rows (e.g. 2026年11月25日 / Nov 25, 2026).
// Invalid or empty input renders as an em dash, never as "Invalid Date".
export function formatNaturalDate(iso: string, locale: string): string {
  if (!iso) return "—";
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return "—";
  try {
    return new Intl.DateTimeFormat(locale, {
      year: "numeric",
      month: "long",
      day: "numeric",
    }).format(date);
  } catch {
    return "—";
  }
}

// Long problems start collapsed (UI-PARITY-007); this threshold decides
// when the "view full description" disclosure appears.
export const PROBLEM_COLLAPSE_LENGTH = 280;
