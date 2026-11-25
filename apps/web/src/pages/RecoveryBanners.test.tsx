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
      busy={false}
      activeAction={null}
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

  // R5: busy is parent-controlled — the confirm button disables while a
  // confirmation runs and RE-ENABLES on failure (busy back to false).
  it("disables the confirm button during a recovery action and re-enables after", () => {
    const busyHtml = render({ disclosures: [charged], activeAction: "recovery-confirm" });
    expect(busyHtml).toMatch(/disabled=""/);
    const idleHtml = render({ disclosures: [charged], activeAction: null });
    expect(idleHtml).not.toMatch(/<button[^>]*disabled=""/);
  });

  it("shows recovery.confirming ONLY for recovery-confirm, not resume or ordinary actions", () => {
    const confirmHtml = render({ disclosures: [charged], activeAction: "recovery-confirm" });
    expect(confirmHtml).toContain("recovery.confirming");
    const resumeHtml = render({ pendingRequest: pending, activeAction: "recovery-resume" });
    expect(resumeHtml).not.toContain("recovery.confirming");
    // ordinary workspace actions keep activeAction null → no progress
    const idleHtml = render({ disclosures: [charged], activeAction: null });
    expect(idleHtml).not.toContain("recovery.confirming");
  });

  it("resume disables during a recovery action and re-enables after", () => {
    const busyHtml = render({ pendingRequest: pending, activeAction: "recovery-resume" });
    expect(busyHtml).toMatch(/disabled=""/);
    const idleHtml = render({ pendingRequest: pending, activeAction: null });
    expect(idleHtml).not.toMatch(/<button[^>]*disabled=""/);
  });

  it("carries the marker identity + preserved context on the confirm button", () => {
    const context = {
      schema: "local.read.v1", angle: "从财务压力角度",
      supplement_sequence: 4, initial: false, revision: 2,
    };
    const html = render({
      disclosures: [{ ...charged, context }],
      activeAction: "recovery-confirm",
    });
    expect(html).toContain('data-confirm-marker="charged-m1.json"');
    expect(html).toContain('data-confirm-angle="从财务压力角度"');
    expect(html).toContain('data-confirm-seq="4"');
  });

  it("omits context attributes when no safe replay exists", () => {
    const html = render({ disclosures: [{ ...charged, context: null }] });
    expect(html).toContain('data-confirm-angle=""');
    expect(html).toContain('data-confirm-seq=""');
    // the marker identity is still bound (the server refuses it as stale)
    expect(html).toContain('data-confirm-marker="charged-m1.json"');
  });
});
