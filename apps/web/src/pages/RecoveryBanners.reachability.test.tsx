// @vitest-environment jsdom
import { afterEach, describe, expect, it, vi } from "vitest";
import { act, fireEvent } from "@testing-library/react";
import { createRoot, type Root } from "react-dom/client";
import { RecoveryBanners } from "./RecoveryBanners";
import { confirmAnalyzeRequest } from "../local-api";
import type { PendingDisclosure } from "../local-api";

// R11 (OD-P1-UX-01-R11 clause 4): REAL click reachability. When active
// and corrupt/context_null disclosures coexist and the CORRUPT marker's
// filename sorts FIRST (the server returns that order), the user who
// clicks the visible confirm button must send the ACTIVE marker —
// never the corrupt one. On R10 the banner bound itself to the FIRST
// charged disclosure (disclosures.find), so this test FAILS there.

const t = (key: string) => key;

const corrupt: PendingDisclosure = {
  code: "provider.possibly_charged_result_not_saved",
  message: "corrupt",
  marker: "charged-aaa-corrupt.json",
  context: null, // corrupt → degraded to null by toPendingDisclosure
};

const contextNull: PendingDisclosure = {
  code: "provider.possibly_charged_result_not_saved",
  message: "no context",
  marker: "charged-bbb-null.json",
  context: null,
};

const active: PendingDisclosure = {
  code: "provider.possibly_charged_result_not_saved",
  message: "active",
  marker: "charged-zzz-active.json",
  context: {
    schema: "local.read.v1",
    angle: "从财务压力角度",
    supplement_sequence: null,
    revision: 2,
    initial: false,
    idempotency_key: "d-1-analysis-structured-2",
  },
};

let container: HTMLElement | null = null;
let root: Root | null = null;

function mount(ui: React.ReactElement) {
  container = document.body.appendChild(document.createElement("div"));
  root = createRoot(container);
  act(() => { root!.render(ui); });
}

afterEach(() => {
  act(() => { root?.unmount(); });
  container?.remove();
  container = null;
  root = null;
  document.body.innerHTML = "";
});

function banners(disclosures: PendingDisclosure[],
                onConfirm: (d: PendingDisclosure) => Promise<unknown> | void) {
  return (
    <RecoveryBanners
      disclosures={disclosures}
      pendingRequest={null}
      busy={false}
      activeAction={null}
      onConfirm={onConfirm}
      onResume={() => undefined}
      t={t}
    />
  );
}

describe("RecoveryBanners reachability (corrupt sorts first)", () => {
  it("the visible confirm button is bound to the ACTIVE marker and clicking sends it", async () => {
    const onConfirm = vi.fn((d: PendingDisclosure) =>
      new Promise<unknown>(() => undefined)); // never settles
    // input order exactly as the directive requires:
    // 1. corrupt marker  2. context_null marker  3. active marker
    mount(banners([corrupt, contextNull, active], onConfirm));
    const confirmButtons = [...container!.querySelectorAll("button")]
      .filter((b) => b.textContent === "recovery.confirmCta");
    expect(confirmButtons.length).toBe(1); // exactly ONE confirmable banner
    // it is bound to the ACTIVE marker, not the corrupt one that sorts first
    expect(confirmButtons[0].getAttribute("data-confirm-marker"))
      .toBe("charged-zzz-active.json");
    expect(confirmButtons[0].getAttribute("data-confirm-angle"))
      .toBe("从财务压力角度");
    // the deferred corrupt/context_null markers are not rendered while
    // the active disclosure awaits handling
    expect(container!.innerHTML).not.toContain("charged-aaa-corrupt.json");
    expect(container!.innerHTML).not.toContain("charged-bbb-null.json");
    fireEvent.click(confirmButtons[0]);
    expect(onConfirm).toHaveBeenCalledTimes(1);
    const sent = onConfirm.mock.calls[0][0];
    expect(sent.marker).toBe("charged-zzz-active.json");
    // the request the parent builds from the clicked disclosure binds
    // the ACTIVE identity (exactly one request per click — the fake
    // provider-once proof runs end-to-end in the browser QA)
    const body = confirmAnalyzeRequest(sent.context, sent.marker);
    expect(body.confirmPossiblyCharged).toBe(true);
    expect(body.confirmationMarker).toBe("charged-zzz-active.json");
    expect(body.angle).toBe("从财务压力角度");
  });

  it("after the active disclosure is handled, the deferred corrupt one renders", () => {
    // simulate "active handled": only corrupt/context_null remain —
    // they surface now (never deleted or hidden forever), with the
    // context-less note instead of a fabricated replay
    mount(banners([corrupt, contextNull], () => undefined));
    const confirmButtons = [...container!.querySelectorAll("button")]
      .filter((b) => b.textContent === "recovery.confirmCta");
    expect(confirmButtons.length).toBe(1);
    expect(confirmButtons[0].getAttribute("data-confirm-marker"))
      .toBe("charged-aaa-corrupt.json");
    expect(container!.textContent).toContain("recovery.noContextNote");
  });
});
