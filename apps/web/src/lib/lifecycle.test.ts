import { describe, expect, it } from "vitest";
import { formatNaturalDate, lifecycleGroup, PROBLEM_COLLAPSE_LENGTH, statusKey } from "./lifecycle";

describe("lifecycleGroup", () => {
  it("groups the pipeline phases into user-facing lifecycle states", () => {
    expect(lifecycleGroup("draft")).toBe("thinking");
    expect(lifecycleGroup("decided")).toBe("decided");
    expect(lifecycleGroup("outcome_recorded")).toBe("waiting");
    expect(lifecycleGroup("review_ready")).toBe("done");
    expect(lifecycleGroup("anything_else")).toBe("thinking");
  });

  it("R1: analysis_ready owns the read_ready group (not thinking)", () => {
    expect(lifecycleGroup("analysis_ready")).toBe("readReady");
  });

  it("R1: the Home group order is thinking → read ready → decided → waiting → done", () => {
    // lifecycle order must match the user journey; the Home GROUP_ORDER
    // array must follow the same sequence
    const journey: Record<string, string> = {
      draft: "thinking",
      analysis_ready: "readReady",
      decided: "decided",
      outcome_recorded: "waiting",
      review_ready: "done",
    };
    const phases = Object.keys(journey);
    const groups = phases.map((phase) => lifecycleGroup(phase));
    // distinct groups in journey order, no regressions back
    const seen: string[] = [];
    for (const group of groups) {
      if (!seen.includes(group)) seen.push(group);
    }
    expect(seen).toEqual(["thinking", "readReady", "decided", "waiting", "done"]);
  });
});

describe("statusKey", () => {
  it("maps every phase to a product copy key (no raw phases in UI)", () => {
    for (const phase of ["draft", "analysis_ready", "decided", "outcome_recorded", "review_ready"]) {
      expect(statusKey(phase)).toMatch(/^status\./);
    }
    expect(statusKey("mystery")).toBe("status.draft");
  });
});

describe("formatNaturalDate", () => {
  it("renders natural dates per locale", () => {
    const iso = "2026-11-25T08:30:00.000Z";
    expect(formatNaturalDate(iso, "en-US")).toMatch(/2026/);
    expect(formatNaturalDate(iso, "zh-CN")).toMatch(/2026/);
    expect(formatNaturalDate(iso, "zh-TW")).toMatch(/2026/);
  });

  it("never renders 'Invalid Date'", () => {
    expect(formatNaturalDate("", "en")).toBe("—");
    expect(formatNaturalDate("garbage", "en")).toBe("—");
  });
});

describe("PROBLEM_COLLAPSE_LENGTH", () => {
  it("keeps the disclosure threshold bounded for scan-friendly reads", () => {
    expect(PROBLEM_COLLAPSE_LENGTH).toBeGreaterThanOrEqual(200);
    expect(PROBLEM_COLLAPSE_LENGTH).toBeLessThanOrEqual(400);
  });
});
