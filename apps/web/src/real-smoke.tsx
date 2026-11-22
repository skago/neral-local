import { PcosIntlProvider } from "../../../packages/product-ui/src/product-web/i18n/PcosIntlProvider";
import { PcosDemoProvider } from "../../../packages/product-ui/src/product-web/context/PcosDemoContext";
import { HomePage } from "../../../packages/product-ui/src/product-web/components/home/HomePage";
import { DecisionWorkspace } from "../../../packages/product-ui/src/product-web/components/workspace/DecisionWorkspace";

export function RealHome() {
  return <PcosIntlProvider><PcosDemoProvider><HomePage /></PcosDemoProvider></PcosIntlProvider>;
}
export function RealWorkspace({ threadId }: { threadId: string }) {
  return <PcosIntlProvider><PcosDemoProvider><DecisionWorkspace threadId={threadId} /></PcosDemoProvider></PcosIntlProvider>;
}
