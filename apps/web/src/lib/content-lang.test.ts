import { describe, expect, it } from "vitest";
import { detectTextLanguage, workspaceContentLanguage, isUiLocale } from "./content-lang";

describe("detectTextLanguage", () => {
  it("splits simplified and traditional Chinese", () => {
    expect(detectTextLanguage("我已经离职有一年半了，一直在家休息。")).toBe("zh-CN");
    expect(detectTextLanguage("我已經離職一年半了，家裡狀況穩定。")).toBe("zh-TW");
  });

  it("detects kana and hangul scripts", () => {
    expect(detectTextLanguage("転職を考えています")).toBe("ja");
    expect(detectTextLanguage("이직을 고민하고 있습니다")).toBe("ko");
  });

  it("falls back to English for latin text", () => {
    expect(detectTextLanguage("Should I return to work?")).toBe("en");
    expect(detectTextLanguage("")).toBe("en");
  });
});

describe("workspaceContentLanguage", () => {
  it("prefers the provider-declared read language", () => {
    expect(workspaceContentLanguage({ readLanguage: "zh-CN", decisionText: "english", uiLocale: "en" })).toBe("zh-CN");
  });

  it("normalizes case on declared tags", () => {
    expect(workspaceContentLanguage({ readLanguage: "ZH-tw", decisionText: "", uiLocale: "en" })).toBe("zh-TW");
  });

  it("falls back to script detection over the decision text", () => {
    expect(workspaceContentLanguage({ decisionText: "家族が病気で", uiLocale: "en" })).toBe("ja");
    expect(workspaceContentLanguage({ decisionText: "我已经离开岗位", uiLocale: "en" })).toBe("zh-CN");
  });

  it("rejects malformed declared tags and uses the UI locale last", () => {
    expect(workspaceContentLanguage({ readLanguage: "not a tag!", decisionText: "", uiLocale: "zh-TW" })).toBe("zh-TW");
    expect(workspaceContentLanguage({ decisionText: "", uiLocale: "en" })).toBe("en");
  });
});

describe("isUiLocale", () => {
  it("accepts exactly the three Local locales", () => {
    expect(isUiLocale("en")).toBe(true);
    expect(isUiLocale("zh-CN")).toBe(true);
    expect(isUiLocale("zh-TW")).toBe(true);
    expect(isUiLocale("fr")).toBe(false);
    expect(isUiLocale(null)).toBe(false);
  });
});
