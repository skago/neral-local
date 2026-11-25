// @vitest-environment jsdom
import { afterEach, describe, expect, it, vi } from "vitest";
import { act, fireEvent } from "@testing-library/react";
import { createRoot, type Root } from "react-dom/client";
import { RecoveryBanners } from "./RecoveryBanners";
import type { PendingDisclosure } from "../local-api";

// R7: INTERACTION tests — real click handlers on a real DOM (jsdom).
// Static HTML rendering cannot prove double-click suppression; these
// tests actually invoke the click handlers and observe how many times
// the confirm/resume callbacks fire while their Promise is pending.

const t = (key: string) => key;

const charged: PendingDisclosure = {
  code: "provider.possibly_charged_result_not_saved",
  message: "m",
  marker: "charged-live.json",
  context: {
    schema: "local.read.v1", angle: "从财务压力角度",
    supplement_sequence: null, revision: 2, initial: false,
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

function confirmButton(): HTMLButtonElement {
  const buttons = [...container!.querySelectorAll("button")];
  const btn = buttons.find((b) => b.textContent === "recovery.confirmCta");
  if (!btn) throw new Error("confirm button not found");
  return btn;
}

function resumeButton(): HTMLButtonElement {
  const buttons = [...container!.querySelectorAll("button")];
  const btn = buttons.find((b) => b.textContent === "recovery.resumeCta");
  if (!btn) throw new Error("resume button not found");
  return btn;
}

afterEach(() => {
  act(() => { root?.unmount(); });
  container?.remove();
  container = null;
  root = null;
  document.body.innerHTML = "";
});

function banners(props: Partial<Parameters<typeof RecoveryBanners>[0]>) {
  return (
    <RecoveryBanners
      disclosures={[charged]}
      pendingRequest={null}
      busy={false}
      activeAction={null}
      onConfirm={() => undefined}
      onResume={() => undefined}
      t={t}
      {...props}
    />
  );
}

describe("RecoveryBanners interaction (real clicks)", () => {
  it("one-tab rapid double-click sends exactly ONE confirm request", async () => {
    const onConfirm = vi.fn(() => new Promise(() => undefined)); // never settles
    mount(banners({ onConfirm }));
    const btn = confirmButton();
    expect(btn.disabled).toBe(false);
    fireEvent.click(btn);
    fireEvent.click(btn); // rapid second click in the same tab
    expect(onConfirm).toHaveBeenCalledTimes(1);
  });

  it("the guard stays claimed until the Promise settles, then releases", async () => {
    let settle: (v: unknown) => void = () => undefined;
    const onConfirm = vi.fn(() => new Promise((resolve) => { settle = resolve; }));
    mount(banners({ onConfirm }));
    const btn = confirmButton();
    await act(async () => { fireEvent.click(btn); });
    expect(onConfirm).toHaveBeenCalledTimes(1);
    // while the Promise is pending the guard is CLAIMED: another click
    // (even after re-renders) does not fire the request again
    await act(async () => { fireEvent.click(btn); });
    expect(onConfirm).toHaveBeenCalledTimes(1);
    await act(async () => { settle(undefined); await Promise.resolve(); });
    // a settled request frees the guard: the next explicit click fires
    await act(async () => { fireEvent.click(btn); });
    expect(onConfirm).toHaveBeenCalledTimes(2);
  });

  it("a FAILING confirm settles the Promise and re-enables the control", async () => {
    const onConfirm = vi.fn(() => Promise.reject(new Error("stale")));
    mount(banners({ onConfirm }));
    const btn = confirmButton();
    await act(async () => { fireEvent.click(btn); });
    expect(onConfirm).toHaveBeenCalledTimes(1);
    expect(btn.disabled).toBe(false); // failure re-enables
  });

  it("rapid double-click on resume sends exactly ONE request", async () => {
    const pending = {
      code: "pending_request", reason: "r", angle: "从家庭角度",
      supplement_sequence: null, message: "m",
    };
    const onResume = vi.fn(() => new Promise(() => undefined));
    mount(banners({ pendingRequest: pending, onResume }));
    const btn = resumeButton();
    fireEvent.click(btn);
    fireEvent.click(btn);
    expect(onResume).toHaveBeenCalledTimes(1);
  });

  it("ordinary busy disables recovery controls but NEVER shows charged progress", () => {
    const onConfirm = vi.fn();
    mount(banners({ onConfirm, busy: true }));
    expect(confirmButton().disabled).toBe(true);
    expect(container!.textContent).not.toContain("recovery.confirming");
    expect(onConfirm).not.toHaveBeenCalled();
  });

  it("recovery-confirm shows charged progress; recovery-resume does not", () => {
    const pending = {
      code: "pending_request", reason: "r", angle: "x",
      supplement_sequence: null, message: "m",
    };
    mount(banners({ activeAction: "recovery-confirm" }));
    expect(container!.textContent).toContain("recovery.confirming");
    act(() => { root!.unmount(); });
    container!.remove();
    mount(banners({ pendingRequest: pending, activeAction: "recovery-resume" }));
    expect(container!.textContent).not.toContain("recovery.confirming");
    const buttons = [...container!.querySelectorAll("button")];
    expect(buttons.every((b) => b.disabled)).toBe(true);
  });
});
