/** NERAL-REVIEW-SANDBOX-01 S4 — exact Demo mode gate.
 *
 * `NEXT_PUBLIC_DEMO_MODE === "true"` is the only browser-visible enable gate.
 * Missing, empty, differently cased, or any other value means disabled.
 * Production/staging rejects Demo mode through the existing build gate; this
 * module adds no second authority. */

export function isDemoModeEnabled(): boolean {
  return process.env.NEXT_PUBLIC_DEMO_MODE === "true";
}

/** S4-R4B §bundle: the SAME single authority as a build-time constant. With
 *  `NEXT_PUBLIC_DEMO_MODE` inlined at build, a Demo-disabled production build
 *  folds this to `false`, statically eliminating the Demo-only dynamic
 *  imports (no Demo presentation module reaches any fetched chunk). */
export const DEMO_MODE_BUILD_ENABLED =
  process.env.NEXT_PUBLIC_DEMO_MODE === "true";
