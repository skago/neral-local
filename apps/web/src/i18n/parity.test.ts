import { describe, expect, it } from "vitest";
import { en } from "./messages/en";
import { zhCN } from "./messages/zh-CN";
import { zhTW } from "./messages/zh-TW";

// The Local copy layer must offer complete zh-CN / zh-TW / en coverage:
// every catalog shares exactly the same key tree (parity is the contract).
function keyTree(obj: unknown, prefix = ""): string[] {
  if (typeof obj !== "object" || obj === null) return [prefix];
  return Object.entries(obj as Record<string, unknown>).flatMap(([key, value]) =>
    keyTree(value, prefix ? `${prefix}.${key}` : key),
  );
}

const CATALOGS: Record<string, unknown> = { en, "zh-CN": zhCN, "zh-TW": zhTW };

describe("local catalog parity", () => {
  it("en / zh-CN / zh-TW expose exactly the same key tree", () => {
    const enKeys = keyTree(en).sort();
    for (const [name, catalog] of Object.entries(CATALOGS)) {
      expect(keyTree(catalog).sort(), `catalog ${name}`).toEqual(enKeys);
    }
  });

  it("every leaf is a non-empty string", () => {
    for (const [name, catalog] of Object.entries(CATALOGS)) {
      for (const key of keyTree(catalog)) {
        const value = key.split(".").reduce<unknown>((acc, part) => {
          if (typeof acc !== "object" || acc === null) return undefined;
          return (acc as Record<string, unknown>)[part];
        }, catalog);
        expect(typeof value, `${name}:${key}`).toBe("string");
        expect((value as string).length, `${name}:${key}`).toBeGreaterThan(0);
      }
    }
  });

  it("interpolation placeholders match across locales", () => {
    const placeholder = /\{[A-Za-z0-9_]+\}/g;
    for (const key of keyTree(en)) {
      const enValue = key.split(".").reduce<unknown>((acc, part) => {
        if (typeof acc !== "object" || acc === null) return undefined;
        return (acc as Record<string, unknown>)[part];
      }, en);
      if (typeof enValue !== "string") continue;
      const expected = (enValue.match(placeholder) || []).sort();
      for (const name of ["zh-CN", "zh-TW"]) {
        const value = key.split(".").reduce<unknown>((acc, part) => {
          if (typeof acc !== "object" || acc === null) return undefined;
          return (acc as Record<string, unknown>)[part];
        }, CATALOGS[name]);
        expect((typeof value === "string" ? value.match(placeholder) || [] : []).sort(), `${name}:${key}`)
          .toEqual(expected);
      }
    }
  });
});
