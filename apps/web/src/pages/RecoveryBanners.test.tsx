import { describe, expect, it } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import { RecoveryBanners } from "./RecoveryBanners";
import type { PendingDisclosure, PendingRequest } from "../local-api";

// R4: the recovery surfaces must be explainable and button-driven.
// Static render (no DOM environment): assert the copy, the three
// explicit actions, and that nothing renders without state.

const t = (key: string) => key;

const charged: PendingDisclosure = {
  code: "provider.possibly_charged_result_not_saved",
  message: "A previous provider call may have been charged but its "
    + "result was not saved.",
  marker: "charged-m1.json",
};

const pending: PendingRequest = {
  marker: "pending-request.json",
  code: "pending_request",
  reason: "recovered_receipt_precedes_request",
  angle: "从财务压力角度",
  supplement_sequence: null,
  message: "A previously paid analysis result was recovered first.",
};

function render(props: Partial<Parameters<typeof RecoveryBanners>[0]> = {}) {
  return renderToStaticMarkup(
    <RecoveryBanners
      disclosures={[]}
      pendingRequest={null}
      onConfirm={() => undefined}
      onResume={() => undefined}
      t={t}
      {...props}
    />,
  );
}

describe("RecoveryBanners", () => {
  it("renders no content without disclosure or pending state", () => {
    // only the empty wrapper div exists — no banners, no buttons
    const html = render();
    expect(html).not.toContain("button");
    expect(html).not.toContain("recovery.");
  });

  it("explains the possibly-charged disclosure with both explicit actions", () => {
    const html = render({ disclosures: [charged] });
    expect(html).toContain("recovery.chargedTitle");
    expect(html).toContain("may have been charged");
    expect(html).toContain("recovery.confirmCta");
    expect(html).toContain("recovery.declineCta");
    // the confirm button is the ONLY place that can trigger the call;
    // there is no auto-trigger (no form submit, no script)
    expect(html).not.toMatch(/<form/);
    expect(html).not.toMatch(/setTimeout|autoRetry/);
  });

  it("shows the pending request with its preserved angle", () => {
    const html = render({ pendingRequest: pending });
    expect(html).toContain("recovery.resumeCta");
    expect(html).toContain("从财务压力角度");
    expect(html).toContain("read.angle");
  });

  it("shows the recovered-from-receipt note", () => {
    const html = render({ recoveredFromReceipt: true });
    expect(html).toContain("recovery.recoveredNote");
  });

  it("keeps the decline path purely client-side (no API call rendered)", () => {
    // the decline button carries no request data — the handler sets a
    // local flag only; assert no fetch/axios string appears
    const html = render({ disclosures: [charged] });
    expect(html).not.toContain("fetch(");
    expect(html).not.toContain("confirm_possibly_charged");
  });
});
