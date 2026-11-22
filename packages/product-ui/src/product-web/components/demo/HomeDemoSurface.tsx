"use client";

/** S4-R4B §bundle — combined Demo surface for Home (scenario selector +
 *  pattern discovery action). Loaded ONLY through a build-flag-gated dynamic
 *  import from HomePage, so a Demo-disabled production build never includes
 *  this module in any fetched chunk. */

import { DemoScenarioSelector } from "./DemoScenarioSelector";
import { DemoPatternDiscoveryAction } from "./DemoPatternDiscoveryAction";

export function HomeDemoSurface() {
  return (
    <>
      <DemoScenarioSelector />
      <DemoPatternDiscoveryAction />
    </>
  );
}
