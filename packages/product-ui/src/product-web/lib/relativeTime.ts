/**
 * PX-4A — frontend-owned relative activity time.
 *
 * Replaces the hard-coded zh-CN relative-time suffixes that used to live in
 * Home/History: ranges come from the native Intl.RelativeTimeFormat, the
 * far past falls back to a locale date, and only the sub-minute case is
 * product copy (catalogued). `now` is injectable for deterministic tests.
 */
import type { UiLocale } from "../i18n/locale";

const MINUTE = 60_000;
const HOUR = 60 * MINUTE;
const DAY = 24 * HOUR;

export function relativeTimeLabel(value: string, locale: UiLocale, now: number = Date.now()): string {
  const elapsed = Math.max(0, now - new Date(value).getTime());
  const minutes = Math.floor(elapsed / MINUTE);
  if (minutes < 1) {
    if (locale === "zh-TW") return "剛剛更新";
    return locale === "zh-CN" ? "刚刚更新" : "just now";
  }
  if (minutes < 60) {
    return new Intl.RelativeTimeFormat(locale, { numeric: "always" }).format(-minutes, "minute");
  }
  const hours = Math.floor(minutes / 60);
  if (hours < 24) {
    return new Intl.RelativeTimeFormat(locale, { numeric: "always" }).format(-hours, "hour");
  }
  const days = Math.floor(hours / 24);
  if (days < 7) {
    return new Intl.RelativeTimeFormat(locale, { numeric: "always" }).format(-days, "day");
  }
  return new Intl.DateTimeFormat(locale, { dateStyle: "medium" }).format(new Date(value));
}
