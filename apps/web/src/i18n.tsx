import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
// LOCAL-P1-UX-PARITY-01: the Local surface owns its copy layer. These are
// Local catalogs (apps/web/src/i18n/messages), not the product-ui POC ones.
import { en } from "./i18n/messages/en";
import { zhCN } from "./i18n/messages/zh-CN";
import { zhTW } from "./i18n/messages/zh-TW";

export type Locale = "en" | "zh-CN" | "zh-TW";
type Catalog = Record<string, unknown>;

const CATALOGS: Record<Locale, Catalog> = { en: en as Catalog, "zh-CN": zhCN as Catalog, "zh-TW": zhTW as Catalog };
const LOCALE_KEY = "neral.a.locale";
const FORBIDDEN = new Set(["__proto__", "prototype", "constructor"]);
const missingKeys = new Set<string>();
const missingParams = new Set<string>();

export function missingDiagnostics(): { keys: string[]; params: string[] } {
  return { keys: [...missingKeys].sort(), params: [...missingParams].sort() };
}

export function resetDiagnostics(): void {
  missingKeys.clear();
  missingParams.clear();
}

function catalogFor(locale: Locale): Catalog {
  return CATALOGS[locale] ?? CATALOGS.en;
}

function splitKey(key: string): string[] {
  const parts = key.split(".");
  if (parts.some((part) => !part || FORBIDDEN.has(part))) {
    throw new Error(`invalid translation key: ${key}`);
  }
  return parts;
}

function lookup(catalog: Catalog, key: string): unknown {
  let current: unknown = catalog;
  for (const part of splitKey(key)) {
    if (typeof current !== "object" || current === null || !(part in current)) return undefined;
    current = (current as Record<string, unknown>)[part];
  }
  return current;
}

function interpolate(message: string, values: Record<string, string | number> | undefined, fullKey: string): string {
  return message.replace(/\{([A-Za-z0-9_]+)\}/g, (whole, name: string) => {
    if (!values || !(name in values)) {
      missingParams.add(`${fullKey}:${name}`);
      return whole;
    }
    return String(values[name]);
  });
}

function resolve(catalog: Catalog, namespace: string | undefined, key: string, values?: Record<string, string | number>): string {
  const fullKey = namespace ? `${namespace}.${key}` : key;
  const value = lookup(catalog, fullKey);
  if (typeof value !== "string") {
    missingKeys.add(fullKey);
    return fullKey;
  }
  return interpolate(value, values, fullKey);
}

type Translator = ((key: string, values?: Record<string, string | number>) => string) & { has: (key: string) => boolean };
type IntlContextValue = { locale: Locale; setLocale: (locale: Locale) => void; messages: Catalog };

const IntlContext = createContext<IntlContextValue | null>(null);

export function LocalIntlProvider({ children, initialLocale = "en" }: { children: ReactNode; initialLocale?: Locale }) {
  const [locale, setLocaleState] = useState<Locale>(() => {
    try {
      const saved = window.localStorage.getItem(LOCALE_KEY);
      return saved === "zh-CN" || saved === "zh-TW" || saved === "en" ? saved : initialLocale;
    } catch {
      return initialLocale;
    }
  });
  const setLocale = useCallback((next: Locale) => {
    setLocaleState(next);
    try { window.localStorage.setItem(LOCALE_KEY, next); } catch { /* storage is optional */ }
    document.documentElement.lang = next;
  }, []);
  const messages = useMemo(() => catalogFor(locale), [locale]);
  useEffect(() => { document.documentElement.lang = locale; }, [locale]);
  useEffect(() => {
    (window as unknown as { __NERAL_A_I18N__?: unknown }).__NERAL_A_I18N__ = {
      locale,
      diagnostics: missingDiagnostics,
      reset: resetDiagnostics,
      supportedApis: ["useTranslations", "t", "t.has", "useLocale"],
      translate: (namespace: string | undefined, key: string, values?: Record<string, string | number>) => resolve(messages, namespace, key, values),
      has: (namespace: string | undefined, key: string) => typeof lookup(messages, namespace ? `${namespace}.${key}` : key) === "string",
    };
  }, [locale]);
  return <IntlContext.Provider value={{ locale, setLocale, messages }}>{children}</IntlContext.Provider>;
}

function useIntl(): IntlContextValue {
  const context = useContext(IntlContext);
  if (!context) throw new Error("Local Intl provider is missing");
  return context;
}

export function useLocale(): Locale {
  return useIntl().locale;
}

export function useSetLocale(): (locale: Locale) => void {
  return useIntl().setLocale;
}

export function useTranslations(namespace?: string): Translator {
  const { messages } = useIntl();
  const t = useCallback(((key: string, values?: Record<string, string | number>) => resolve(messages, namespace, key, values)) as Translator, [messages, namespace]);
  t.has = (key: string) => {
    try { return typeof lookup(messages, namespace ? `${namespace}.${key}` : key) === "string"; } catch { return false; }
  };
  if (!Object.prototype.hasOwnProperty.call(t, "rich")) {
    Object.defineProperty(t, "rich", { configurable: true, get() { throw new Error("t.rich is not implemented by LOCAL-P0-A"); } });
  }
  return t;
}
