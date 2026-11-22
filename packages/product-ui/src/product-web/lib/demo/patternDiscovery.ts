/** S4 §13.2 — Demo-gated preset Pattern Discovery action.
 *
 * Invokes the EXISTING endpoint with the active ui_locale and the exact
 * declared locale-specific descriptor. No new backend endpoint, no
 * manufactured results: the response is the API's own truth. */

import { request } from "../../lib/api/client";
import {
  resolveSandboxInvocation,
  type DemoResolutionState,
} from "./invocation";

export interface DemoPatternDiscoveryResult {
  status: string;
  message: string | null;
  count: number | null;
}

export function canRunDemoPatternDiscovery(
  state: DemoResolutionState,
  locale: "en" | "zh-CN",
): boolean {
  return (
    resolveSandboxInvocation("PATTERN_DISCOVERY", locale, state) !== null
  );
}

export function runDemoPatternDiscovery(
  state: DemoResolutionState,
  locale: "en" | "zh-CN",
): Promise<DemoPatternDiscoveryResult> {
  const invocation = resolveSandboxInvocation(
    "PATTERN_DISCOVERY",
    locale,
    state,
  );
  if (!invocation) {
    return Promise.reject(
      new Error("pattern discovery is not declared by the selected scenario"),
    );
  }
  return request<DemoPatternDiscoveryResult>(
    "/api/v1/patterns/discover/automatic",
    {
      method: "POST",
      body: JSON.stringify({ ui_locale: locale }),
    },
    true,
    { demoAction: "PATTERN_DISCOVERY" },
  );
}
