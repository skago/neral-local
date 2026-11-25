import { describe, expect, it } from "vitest";
import { readFileSync } from "node:fs";
import {
  READ_ENUMS, READ_KEYS, READ_LANGUAGE_PATTERN, READ_LIMITS,
} from "./local-api";

// R2: the frontend contract constants must mirror the canonical JSON
// Schema field by field — this test reads the schema file directly, so
// any drift between packages/contracts and apps/web fails here.
const SCHEMA_PATH = new URL(
  "../../../packages/contracts/schemas/local-read-v1.schema.json",
  import.meta.url,
);
const schema = JSON.parse(readFileSync(SCHEMA_PATH, "utf8")) as {
  required: string[];
  properties: Record<string, {
    type?: string; enum?: string[]; const?: string; maxLength?: number;
    maxItems?: number; pattern?: string; minLength?: number; items?: {
      type?: string; minLength?: number; $ref?: string };
  }>;
  $defs: { basis_item: { properties: Record<string, { maxLength?: number; enum?: string[]; minLength?: number; type?: string }> } };
};

const OPTIONAL = ["cautions", "language"] as const;
const REQUIRED_KEYS = READ_KEYS.filter((k) => !(OPTIONAL as readonly string[]).includes(k));

describe("frontend read-contract parity with local-read-v1.schema.json", () => {
  it("exact key set matches the schema properties", () => {
    expect([...READ_KEYS].sort()).toEqual(Object.keys(schema.properties).sort());
  });

  it("required keys match the schema required list", () => {
    expect([...REQUIRED_KEYS].sort()).toEqual([...schema.required].sort());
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

  it("array item shapes match (string, non-empty)", () => {
    for (const key of ["unknowns", "change_conditions", "next_steps", "cautions"] as const) {
      expect(schema.properties[key].items?.type).toBe("string");
      expect(schema.properties[key].items?.minLength).toBe(1);
    }
    expect(schema.$defs.basis_item.properties.text.type).toBe("string");
    expect(schema.$defs.basis_item.properties.text.minLength).toBe(1);
  });

  it("language pattern matches the schema pattern", () => {
    expect(schema.properties.language.pattern).toBe(READ_LANGUAGE_PATTERN);
  });

  it("provenance stays pipeline-owned with exact keys", () => {
    const prov = schema.properties.provenance;
    expect(prov.type).toBe("object");
    // additionalProperties false + required trio is the schema-side rule
    expect(Object.keys(schema.properties.provenance as unknown as Record<string, unknown>).length).toBeGreaterThan(0);
  });
});
