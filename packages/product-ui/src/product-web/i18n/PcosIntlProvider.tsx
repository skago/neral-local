"use client";

import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { NextIntlClientProvider } from "next-intl";
import {
  DEFAULT_UI_LOCALE,
  persistUiLocale,
  resolveUiLocale,
  setActiveLocale,
  type UiLocale,
} from "./locale";
import { en } from "./messages/en";
import { zhCN } from "./messages/zh-CN";
import { zhTW } from "./messages/zh-TW";

export interface PcosLocaleController {
  locale: UiLocale;
  setLocale: (locale: UiLocale) => void;
}

const PcosLocaleContext = createContext<PcosLocaleController | null>(null);

/** Context scope for the UI locale controller; also publishes the active
 *  locale mirror and keeps document.documentElement.lang in sync. Exported so
 *  tests (and future shells) can compose the scope with an explicit locale. */
export function PcosLocaleScope({
  locale,
  setLocale,
  children,
}: PcosLocaleController & { children: ReactNode }) {
  const controller = useMemo(() => ({ locale, setLocale }), [locale, setLocale]);

  useEffect(() => {
    setActiveLocale(locale);
    document.documentElement.lang = locale;
  }, [locale]);

  return <PcosLocaleContext.Provider value={controller}>{children}</PcosLocaleContext.Provider>;
}

/** Locale switcher for product UI (Settings). Never touches generated-content
 *  services — switching rerenders the UI in place, persists locally, and
 *  performs no network or cognition calls. */
export function usePcosLocale(): PcosLocaleController {
  const controller = useContext(PcosLocaleContext);
  if (!controller) {
    throw new Error("usePcosLocale must be used inside PcosIntlProvider");
  }
  return controller;
}

export function catalogFor(locale: UiLocale) {
  if (locale === "zh-CN") return zhCN;
  if (locale === "zh-TW") return zhTW;
  return en;
}

/**
 * Client-side UI locale provider. The initial render always uses the default
 * locale (matching the server-prerendered markup, so hydration is safe and
 * deterministic); the saved/browser preference is resolved right after mount
 * and switching rerenders immediately, in place — no locale routes, no
 * navigation. Also keeps document.documentElement.lang in sync.
 */
export function PcosIntlProvider({ children }: { children: ReactNode }) {
  const [locale, setLocaleState] = useState<UiLocale>(DEFAULT_UI_LOCALE);

  useEffect(() => {
    setLocaleState(resolveUiLocale());
  }, []);

  const setLocale = useCallback((next: UiLocale) => {
    persistUiLocale(next);
    setLocaleState(next);
  }, []);

  const messages = useMemo(() => catalogFor(locale), [locale]);

  return (
    <PcosLocaleScope locale={locale} setLocale={setLocale}>
      <NextIntlClientProvider locale={locale} messages={messages}>
        {children}
      </NextIntlClientProvider>
    </PcosLocaleScope>
  );
}
