import { describe, expect, it } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import { StructuredReadBlock } from "./Workspace";
import type { StructuredRead } from "../local-api";

// R1 workspace explainability/a11y tests, rendered statically (no DOM
// environment needed): multiple revisions on one page must never emit
// duplicate heading ids, and each revision must show its real angle and
// the supplement it was confirmed against.

const t = (key: string, values?: Record<string, string | number>) =>
  values && "n" in values ? `${key}:${values.n}` : key;

function makeRead(overrides: Partial<StructuredRead> = {}): StructuredRead {
  return {
    schema: "local.read.v1",
    readiness: "ready",
    mode: "conditional",
    judgment: "如果家人不再需要随时照护，方向可行。",
    premise: "家里帮手能稳定分担照护。",
    known_basis: [
      { text: "已离职 1 年半", kind: "user_fact" },
      { text: "照护压力可能下降", kind: "model_inference" },
    ],
    unknowns: ["目标行业态度"],
    change_conditions: ["家人再次需要照护"],
    next_steps: ["写下两个方向"],
    recommendation_summary: "先以兼职试水。",
    cautions: ["仅基于本次描述"],
    language: "zh-CN",
    provenance: {
      long_term_context_used: false,
      prompt_sha256: "a".repeat(64),
      usage: { total_tokens: 42 },
    },
    ...overrides,
  };
}

function renderBlock(props: Partial<Parameters<typeof StructuredReadBlock>[0]> = {}) {
  return renderToStaticMarkup(
    <StructuredReadBlock
      read={makeRead()}
      revision={1}
      occurredAt="2026-11-25T08:05:00.000Z"
      prefix="read-2"
      t={t}
      dateLocale="zh-CN"
      {...props}
    />,
  );
}

describe("StructuredReadBlock DOM hygiene", () => {
  it("prefixes every heading id with the read sequence", () => {
    const html = renderBlock({ prefix: "read-2" });
    expect(html).toContain('id="read-2-judgment-heading"');
    expect(html).toContain('id="read-2-premise-heading"');
    expect(html).toContain('id="read-2-unknowns-heading"');
    expect(html).toContain('id="read-2-changes-heading"');
    expect(html).toContain('id="read-2-steps-heading"');
    expect(html).toContain('id="read-2-recommendation-heading"');
    expect(html).not.toMatch(/id="(judgment|premise|basis|unknowns|changes|steps|recommendation)-heading"/);
  });

  it("two revisions on one page produce NO duplicate ids", () => {
    const page =
      renderBlock({ prefix: "read-2", revision: 1 })
      + renderBlock({ prefix: "read-5", revision: 2, angle: "从财务压力角度" });
    const ids = [...page.matchAll(/id="([^"]+)"/g)].map((m) => m[1]);
    expect(ids.length).toBeGreaterThan(8);
    expect(new Set(ids).size).toBe(ids.length);
  });

  it("shows the REAL angle the revision was read from", () => {
    const html = renderBlock({ prefix: "read-5", angle: "从财务压力角度" });
    expect(html).toContain("read.angle");
    expect(html).toContain("从财务压力角度");
  });

  it("links based_on_supplement_sequence to its supplement text", () => {
    const html = renderBlock({
      prefix: "read-5",
      basedOnSupplement: { sequence: 4, text: "住家帮手已到位。" },
    });
    expect(html).toContain("read.basedOnNote");
    expect(html).toContain("#4");
    expect(html).toContain("住家帮手已到位。");
  });

  it("omits angle/supplement rows when absent", () => {
    const html = renderBlock({ prefix: "read-1" });
    expect(html).not.toContain("read.basedOnNote");
    expect(html).not.toContain("read.angle");
  });
});
