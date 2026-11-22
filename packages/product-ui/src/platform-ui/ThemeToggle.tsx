"use client";

import { useEffect, useState } from "react";
import styles from "./ThemeToggle.module.css";
import {
  applyTheme,
  nextThemePreference,
  persistTheme,
  readStoredTheme,
  type ThemePreference,
} from "../../lib/theme";

/**
 * PUBLIC-SURFACE-01 Phase B — accessible 3-state theme cycle
 * (Light → Dark → System). Platform-level primitive: product surfaces pass
 * their own translated labels so this component stays i18n-agnostic.
 *
 * Accessibility contract: real <button> (native keyboard), aria-label states
 * the current theme and the next one, visible :focus-visible ring from the
 * shared tokens, and the only animation is a CSS color transition (disabled
 * under prefers-reduced-motion by the shared stylesheet).
 */
export interface ThemeToggleLabels {
  light: string;
  dark: string;
  system: string;
  ariaPrefix: string;
  ariaNext: string;
}

export function ThemeToggle({ labels }: { labels: ThemeToggleLabels }) {
  const [preference, setPreference] = useState<ThemePreference>("system");

  useEffect(() => {
    setPreference(readStoredTheme());
  }, []);

  const label = labels[preference];
  const next = nextThemePreference(preference);
  const ariaLabel = `${labels.ariaPrefix} ${label}. ${labels.ariaNext} ${labels[next]}`;

  function onClick() {
    const target = nextThemePreference(preference);
    setPreference(target);
    applyTheme(target);
    persistTheme(target);
  }

  return (
    <button
      type="button"
      className={styles.themeToggle}
      onClick={onClick}
      aria-label={ariaLabel}
      title={ariaLabel}
    >
      <span aria-hidden="true" className={styles.themeIcon}>
        {preference === "light" ? "☀" : preference === "dark" ? "☾" : "◐"}
      </span>
      <span>{label}</span>
    </button>
  );
}
