import type { ReactNode } from "react";
import { useLocale as useLocalLocale, useTranslations as useLocalTranslations } from "../i18n";
export function NextIntlClientProvider({ children }: { children: ReactNode; [key: string]: unknown }) { return <>{children}</>; }
export function useTranslations(namespace?: string) { return useLocalTranslations(namespace); }
export function useLocale() { return useLocalLocale(); }
export function useMessages() { throw new Error("useMessages is not implemented by the LOCAL-P0-A shim"); }
export function useFormatter() { throw new Error("useFormatter is not implemented by the LOCAL-P0-A shim"); }
