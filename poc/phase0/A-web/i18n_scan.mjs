#!/usr/bin/env node
// LOCAL-P0-A static i18n scanner (POC-only; not a runtime import).
import { build } from "esbuild";
import { readFile } from "node:fs/promises";
import { pathToFileURL } from "node:url";
import { resolve } from "node:path";

const root = resolve(import.meta.dirname, "../../..");
const msgDir = resolve(root, "packages/product-ui/src/product-web/i18n/messages");
const source = await readFile(resolve(root, "packages/product-ui/src/product-web/components/workspace/DecisionWorkspace.tsx"), "utf8");

async function loadCatalog(file, exportName) {
  const out = `data:text/javascript;base64,${Buffer.from(await bundle(file)).toString("base64")}`;
  return (await import(out))[exportName];
}
async function bundle(file) {
  const result = await build({
    entryPoints: [file], bundle: true, write: false, format: "esm", platform: "node",
    alias: { "@web-ui/branding": resolve(root, "apps/web/src/shims/branding.ts") },
  });
  return result.outputFiles[0].text;
}
function flatten(value, prefix = "", out = new Map()) {
  if (value && typeof value === "object" && !Array.isArray(value)) {
    for (const [k, v] of Object.entries(value)) flatten(v, prefix ? `${prefix}.${k}` : k, out);
  } else if (typeof value === "string") out.set(prefix, value);
  return out;
}
const catalogs = {
  en: flatten(await loadCatalog(resolve(msgDir, "en.ts"), "en")),
  "zh-CN": flatten(await loadCatalog(resolve(msgDir, "zh-CN.ts"), "zhCN")),
  "zh-TW": flatten(await loadCatalog(resolve(msgDir, "zh-TW.ts"), "zhTW")),
};
const literal = [...source.matchAll(/\bt(?:\.has)?\("([^"]+)"/g)].map((m) => m[1]);
const missing = [];
for (const key of new Set(literal)) {
  // The component uses useTranslations("workspace") in the main surfaces.
  const full = key.includes(".") && catalogs.en.has(key) ? key : `workspace.${key}`;
  if (!catalogs.en.has(full)) missing.push({ key, full });
}
const keyParity = [...catalogs.en.keys()].filter((k) => !catalogs["zh-CN"].has(k) || !catalogs["zh-TW"].has(k));
const dynamicPrefixes = [...source.matchAll(/t\(`workspace\.([^`$]*)\$\{/g)].map((m) => `workspace.${m[1]}`);
const dynamic = [...new Set(dynamicPrefixes)].map((prefix) => {
  const count = dynamicPrefixes.filter((x) => x === prefix).length;
  return { prefix, callsites: count, catalogKeys: [...catalogs.en.keys()].filter((k) => k.startsWith(prefix)).length };
});
const paramCalls = [...source.matchAll(/\bt\(\"([^\"]+)\"\s*,\s*\{([^}]*)\}/g)].map((m) => {
  const key = m[1];
  const full = key.includes(".") && catalogs.en.has(key) ? key : `workspace.${key}`;
  const message = catalogs.en.get(full) || "";
  const placeholders = [...message.matchAll(/\{([A-Za-z0-9_]+)\}/g)].map((x) => x[1]);
  const provided = [...m[2].matchAll(/\b([A-Za-z0-9_]+)\b/g)].map((x) => x[1]);
  const missingParams = placeholders.filter((x) => !provided.includes(x));
  return { key, full, placeholders, provided, missingParams };
}).filter((x) => x.placeholders.length || x.missingParams.length);
const phaseBlock = source.match(/type WorkspacePhase =([\s\S]*?);/);
const phaseValues = phaseBlock ? [...phaseBlock[1].matchAll(/"([^"]+)"/g)].map((m) => m[1]) : [];
const phaseMissing = phaseValues.filter((v) => !catalogs.en.has(`workspace.phase.${v}`));
const quotaCombos = ["ThinkingFree","ThinkingPro","PatternFree","PatternPro"].map((suffix) => {
  const key = `workspace.quotaExhausted${suffix}`;
  return { key, en: catalogs.en.has(key), zhCN: catalogs["zh-CN"].has(key), zhTW: catalogs["zh-TW"].has(key) };
});
const prefixParity = ["workspace.element.", "workspace.sectionKind.", "workspace.evolutionChange.", "workspace.evolutionStatus.", "workspace.evolutionValue."].map((prefix) => {
  const keys = [...catalogs.en.keys()].filter((k) => k.startsWith(prefix));
  const missing = keys.filter((k) => !catalogs["zh-CN"].has(k) || !catalogs["zh-TW"].has(k));
  return { prefix, keys: keys.length, missingInOtherLocales: missing };
});
const unsupported = {
  tRich: /\bt\.rich\b/.test(source),
  useFormatter: /\buseFormatter\b/.test(source),
  useMessages: /\buseMessages\b/.test(source),
};

console.log(JSON.stringify({
  source: "components/workspace/DecisionWorkspace.tsx",
  literal_calls: literal.length,
  unique_literal_keys: new Set(literal).size,
  missing_literal_keys: missing,
  catalog_key_parity_missing: keyParity,
  dynamic_prefixes: dynamic,
  parameter_calls: paramCalls,
  unsupported_apis_present: unsupported,
  workspace_phase_values: phaseValues,
  workspace_phase_missing: phaseMissing,
  quota_exhausted_keys: quotaCombos,
  dynamic_prefix_parity: prefixParity,
  catalogs: Object.fromEntries(Object.entries(catalogs).map(([k, v]) => [k, v.size])),
}, null, 2));
