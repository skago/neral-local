import { describe, expect, it } from "vitest";
import { readFileSync } from "node:fs";
import {
  READ_ENUMS, READ_KEYS, READ_LANGUAGE_PATTERN, READ_LIMITS,
  READ_NON_WHITESPACE_PATTERN, READ_OPTIONAL_KEYS, READ_REQUIRED_KEYS,
  toStructuredRead,
} from "./local-api";

// R2/R3: the frontend contract constants must mirror the canonical JSON
// Schema field by field — this test reads the schema file directly, so
// any drift between packages/contracts and apps/web fails here. R3 also
// drives the RUNTIME mapper (toStructuredRead) against the canonical
// semantics: optional cautions/language, no extras, provenance parity,
// code-point lengths, whitespace rules, and basis source fields.
const SCHEMA_PATH = new URL(
  "../../../packages/contracts/schemas/local-read-v1.schema.json",
  import.meta.url,
);
const schema = JSON.parse(readFileSync(SCHEMA_PATH, "utf8")) as {
  required: string[];
  additionalProperties: boolean;
  properties: Record<string, {
    type?: string; enum?: string[]; const?: string; maxLength?: number;
    maxItems?: number; pattern?: string; minLength?: number; items?: {
      type?: string; minLength?: number; $ref?: string; pattern?: string };
    required?: string[]; additionalProperties?: boolean;
    properties?: Record<string, { additionalProperties?: boolean }>;
  }>;
  $defs: { basis_item: {
    additionalProperties: boolean;
    required: string[];
    properties: Record<string, {
      maxLength?: number; enum?: string[]; minLength?: number;
      type?: string; pattern?: string; minimum?: number }>;
  } };
};

const OPTIONAL = READ_OPTIONAL_KEYS as readonly string[];

describe("frontend read-contract parity with local-read-v1.schema.json", () => {
  it("exact key set matches the schema properties", () => {
    expect([...READ_KEYS].sort()).toEqual(Object.keys(schema.properties).sort());
  });

  it("required keys match the schema required list", () => {
    expect([...READ_REQUIRED_KEYS].sort()).toEqual([...schema.required].sort());
  });

  it("optional keys are exactly cautions and language (absent from required)", () => {
    expect([...OPTIONAL].sort()).toEqual(["cautions", "language"]);
    for (const key of OPTIONAL) {
      expect(schema.required).not.toContain(key);
    }
  });

  it("top level rejects properties outside the canonical set", () => {
    expect(schema.additionalProperties).toBe(false);
  });

  it("enums match (readiness / mode / basis kind)", () => {
    expect(schema.properties.readiness.enum).toEqual([...READ_ENUMS.readiness]);
    expect(schema.properties.mode.enum).toEqual([...READ_ENUMS.mode]);
    expect(schema.$defs.basis_item.properties.kind.enum).toEqual([...READ_ENUMS.basisKind]);
  });

  it("maxLength values match per field", () => {
    expect(schema.properties.judgment.maxLength).toBe(READ_LIMITS.judgment);
    expect(schema.properties.premise.maxLength).toBe(READ_LIMITS.premise);
    expect(schema.properties.recommendation_summary.maxLength).toBe(READ_LIMITS.recommendationSummary);
    expect(schema.$defs.basis_item.properties.text.maxLength).toBe(READ_LIMITS.basisText);
    expect(schema.properties.language.maxLength).toBe(READ_LIMITS.languageTag);
  });

  it("maxItems values match per array", () => {
    expect(schema.properties.known_basis.maxItems).toBe(READ_LIMITS.knownBasis);
    expect(schema.properties.unknowns.maxItems).toBe(READ_LIMITS.unknowns);
    expect(schema.properties.change_conditions.maxItems).toBe(READ_LIMITS.changeConditions);
    expect(schema.properties.next_steps.maxItems).toBe(READ_LIMITS.nextSteps);
    expect(schema.properties.cautions.maxItems).toBe(READ_LIMITS.cautions);
  });

  it("array item shapes match (string, non-empty, non-whitespace)", () => {
    for (const key of ["unknowns", "change_conditions", "next_steps", "cautions"] as const) {
      expect(schema.properties[key].items?.type).toBe("string");
      expect(schema.properties[key].items?.minLength).toBe(1);
      expect(schema.properties[key].items?.pattern).toBe(READ_NON_WHITESPACE_PATTERN);
    }
    expect(schema.$defs.basis_item.properties.text.type).toBe("string");
    expect(schema.$defs.basis_item.properties.text.pattern).toBe(READ_NON_WHITESPACE_PATTERN);
  });

  it("judgment carries the same non-whitespace pattern", () => {
    expect(schema.properties.judgment.pattern).toBe(READ_NON_WHITESPACE_PATTERN);
  });

  it("language pattern matches the schema pattern", () => {
    expect(schema.properties.language.pattern).toBe(READ_LANGUAGE_PATTERN);
  });

  it("provenance parity: required trio, exact properties, closed", () => {
    const prov = schema.properties.provenance;
    expect(prov.type).toBe("object");
    expect(prov.additionalProperties).toBe(false);
    expect([...prov.required!].sort())
      .toEqual(["long_term_context_used", "prompt_sha256", "usage"].sort());
    expect(Object.keys(prov.properties!).sort())
      .toEqual(["long_term_context_used", "prompt_sha256", "usage"].sort());
    // usage is an OPEN object in the canonical schema (additionalProperties true)
    expect(prov.properties!.usage.additionalProperties).toBe(true);
  });

  it("basis_item parity: required text/kind, closed set incl. R3 source fields", () => {
    const basis = schema.$defs.basis_item;
    expect(basis.additionalProperties).toBe(false);
    expect([...basis.required].sort()).toEqual(["kind", "text"]);
    expect(Object.keys(basis.properties).sort()).toEqual([
      "kind", "source_input_sequence", "source_kind", "source_quote", "text",
    ].sort());
    expect(basis.properties.source_kind.enum)
      .toEqual(["problem", "angle", "supplement"]);
    expect(basis.properties.source_input_sequence.minimum).toBe(1);
  });
});

// ---- R3: the RUNTIME mapper must execute the canonical semantics -----
// (not just compare constants: these cases call toStructuredRead itself)

function makeRead(): Record<string, unknown> {
  return {
    schema: "local.read.v1",
    readiness: "ready",
    mode: "conditional",
    judgment: "若前提成立，方向可行。",
    premise: "前提是家人状态稳定。",
    known_basis: [
      { text: "你已经离职约 1 年半", kind: "user_fact",
        source_quote: "我已经离职有 1 年半了", source_kind: "problem" },
      { text: "职场态度因行业而异", kind: "unverified" },
    ],
    unknowns: ["目标行业"],
    change_conditions: ["若需要密集照护"],
    next_steps: ["写下两个方向"],
    recommendation_summary: "先试水。",
    cautions: ["仅基于本次描述"],
    language: "zh-CN",
    provenance: {
      long_term_context_used: false,
      prompt_sha256: "a".repeat(64),
      usage: { total_tokens: 42 },
    },
  };
}

describe("toStructuredRead executes the canonical schema semantics", () => {
  it("accepts a complete read", () => {
    expect(toStructuredRead(makeRead())).not.toBeNull();
  });

  it("allows cautions to be missing", () => {
    const read = makeRead();
    delete read.cautions;
    expect(toStructuredRead(read)).not.toBeNull();
  });

  it("allows language to be missing", () => {
    const read = makeRead();
    delete read.language;
    expect(toStructuredRead(read)).not.toBeNull();
  });

  it("allows cautions and language to be missing together", () => {
    const read = makeRead();
    delete read.cautions;
    delete read.language;
    expect(toStructuredRead(read)).not.toBeNull();
  });

  it("rejects a missing REQUIRED field", () => {
    const read = makeRead();
    delete read.premise;
    expect(toStructuredRead(read)).toBeNull();
  });

  it("rejects a field outside the canonical properties", () => {
    const read = makeRead();
    read.confidence = 0.75;
    expect(toStructuredRead(read)).toBeNull();
  });

  it("rejects an extra provenance key (degrades the whole read)", () => {
    const read = makeRead();
    (read.provenance as Record<string, unknown>).extra = "no";
    expect(toStructuredRead(read)).toBeNull();
  });

  it("rejects a missing provenance key", () => {
    const read = makeRead();
    delete (read.provenance as Record<string, unknown>).usage;
    expect(toStructuredRead(read)).toBeNull();
  });

  it("preserves usage values verbatim (boolean/null/array/nested)", () => {
    const read = makeRead();
    (read.provenance as Record<string, unknown>).usage = {
      total_tokens: 42,
      cached: true,
      detail: null,
      tags: ["a", "b"],
      nested: { inner: 1 },
    };
    const mapped = toStructuredRead(read);
    expect(mapped).not.toBeNull();
    expect(mapped!.provenance.usage).toEqual({
      total_tokens: 42,
      cached: true,
      detail: null,
      tags: ["a", "b"],
      nested: { inner: 1 },
    });
  });

  it("measures maxLength in code points, not UTF-16 units", () => {
    const read = makeRead();
    // 3999 astral code points = 7998 UTF-16 units: legal at 4000 by code
    // points, illegal by UTF-16 counting — the schema semantics win
    read.judgment = "𝐀".repeat(3999);
    expect(toStructuredRead(read)).not.toBeNull();
    read.judgment = "𝐀".repeat(4001);
    expect(toStructuredRead(read)).toBeNull();
  });

  it("rejects whitespace-only strings where the schema pattern \\S applies", () => {
    const read = makeRead();
    read.judgment = "   ";
    expect(toStructuredRead(read)).toBeNull();
    const read2 = makeRead();
    read2.known_basis = [{ text: " ", kind: "user_fact" }];
    expect(toStructuredRead(read2)).toBeNull();
    const read3 = makeRead();
    read3.unknowns = ["  "];
    expect(toStructuredRead(read3)).toBeNull();
  });

  it("accepts R3 basis source fields on user_fact items", () => {
    const read = makeRead();
    read.known_basis = [{
      text: "住家帮手已到位", kind: "user_fact",
      source_quote: "住家帮手已到位", source_kind: "supplement",
      source_input_sequence: 1,
    }];
    const mapped = toStructuredRead(read);
    expect(mapped).not.toBeNull();
    expect(mapped!.known_basis[0].source_kind).toBe("supplement");
    expect(mapped!.known_basis[0].source_input_sequence).toBe(1);
  });

  it("rejects source fields on non-user_fact basis items", () => {
    const read = makeRead();
    read.known_basis = [{
      text: "市场波动可能加大", kind: "model_inference",
      source_quote: "市场", source_kind: "problem",
    }];
    expect(toStructuredRead(read)).toBeNull();
  });

  it("rejects malformed source field shapes", () => {
    const read = makeRead();
    read.known_basis = [{
      text: "x", kind: "user_fact", source_kind: "nowhere",
      source_quote: "y",
    }];
    expect(toStructuredRead(read)).toBeNull();
    const read2 = makeRead();
    read2.known_basis = [{
      text: "x", kind: "user_fact", source_input_sequence: 0,
      source_quote: "y", source_kind: "supplement",
    }];
    expect(toStructuredRead(read2)).toBeNull();
  });
});
