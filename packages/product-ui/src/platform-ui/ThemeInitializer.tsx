"use client";

import { useLayoutEffect } from "react";
import { applyTheme, readStoredTheme } from "../../lib/theme";

/**
 * Applies the persisted preference before the hydrated UI is painted without
 * rendering a script element inside React. System remains CSS-owned.
 */
export function ThemeInitializer() {
  useLayoutEffect(() => {
    applyTheme(readStoredTheme());
  }, []);

  return null;
}
