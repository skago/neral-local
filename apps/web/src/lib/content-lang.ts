// Content-language detection for the Local workspace (client side).
//
// html lang must reflect the language the page's content is written in,
// not the interface locale. The structured read carries its own language
// tag (the provider was instructed to write in the user's primary
// language); when absent, fall back to script detection over the visible
// decision text. Pure functions — testable without a DOM.

export const UI_LOCALES = ["en", "zh-CN", "zh-TW"] as const;
export type UiLocale = (typeof UI_LOCALES)[number];

export function isUiLocale(value: string | null | undefined): value is UiLocale {
  return value === "en" || value === "zh-CN" || value === "zh-TW";
}

// Traditional-only ideographs: simplified text never contains these.
const TRADITIONAL_ONLY = /[國們來後說話讀書寫語開關長實現對這麼為還無個時間問題飛車馬鳥雲氣樂會裡點頭髮應該轉]/;

export function detectTextLanguage(text: string): string {
  if (/[\u3040-\u30ff]/.test(text)) return "ja";
  if (/[\uac00-\ud7af]/.test(text)) return "ko";
  if (/[\u4e00-\u9fff]/.test(text)) {
    return TRADITIONAL_ONLY.test(text) ? "zh-TW" : "zh-CN";
  }
  return "en";
}

// The language an html element should declare for a workspace page:
// prefer the provider-declared read language, else script detection over
// the decision text. UI locale is used only as a last resort.
export function workspaceContentLanguage(options: {
  readLanguage?: string;
  decisionText: string;
  uiLocale: UiLocale;
}): string {
  const declared = (options.readLanguage || "").trim();
  if (declared) return normalizeTag(declared) ?? options.uiLocale;
  return normalizeTag(detectTextLanguage(options.decisionText)) ?? options.uiLocale;
}

function normalizeTag(tag: string): string | null {
  const trimmed = tag.trim();
  if (!/^[a-zA-Z]{2,8}(-[a-zA-Z0-9]{2,8})*$/.test(trimmed)) return null;
  const [primary, ...rest] = trimmed.split("-");
  const lang = primary.toLowerCase();
  const tail = rest.map((part) =>
    part.length === 4 ? part[0].toUpperCase() + part.slice(1).toLowerCase() : part.toUpperCase(),
  );
  return tail.length ? `${lang}-${tail.join("-")}` : lang;
}
