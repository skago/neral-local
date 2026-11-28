// @vitest-environment jsdom
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { act, fireEvent } from "@testing-library/react";
import { createRoot, type Root } from "react-dom/client";
import { Settings } from "./Settings";
import { LocalIntlProvider } from "../i18n";
import { localApi } from "../local-api";

// LOCAL-P1-KEYSET-01: the provider key form is the product surface for
// BYOK setup — no terminal, no Keychain Access app. These tests prove:
// the form is ALWAYS visible, the key is sent exactly once and never
// re-displayed, an omitted key keeps the stored one, and keychain
// problems surface as actionable status (never a crash).
vi.mock("../local-api", () => ({
  localApi: {
    settings: vi.fn(),
    saveProvider: vi.fn(),
  },
}));

const settingsMock = vi.mocked(localApi.settings);
const saveMock = vi.mocked(localApi.saveProvider);

const DOCTOR_READY = {
  healthy: true,
  vault: { ok: true, root: "/tmp/Neral", detail: "" },
  provider: {
    configured: true,
    provider_type: "openai-compat",
    base_url: "https://api.example.test",
    model: "test-model",
    key_present: true,
    key_error: null,
    ready: true,
  },
  permissions: {
    vault_root: "0o700",
    vault_json: "0o600",
    ok: true,
    baseline: {},
  },
};

let container: HTMLElement | null = null;
let root: Root | null = null;

function mount() {
  container = document.body.appendChild(document.createElement("div"));
  root = createRoot(container);
  act(() => {
    root!.render(
      <LocalIntlProvider initialLocale="en">
        <Settings />
      </LocalIntlProvider>,
    );
  });
}

async function flush() {
  await act(async () => {
    await Promise.resolve();
  });
}

function input(id: string): HTMLInputElement {
  const el = container!.querySelector(`#${id}`);
  if (!(el instanceof HTMLInputElement)) throw new Error(`missing #${id}`);
  return el;
}

function saveForm(): HTMLFormElement {
  const el = container!.querySelector("form");
  if (!(el instanceof HTMLFormElement)) throw new Error("form not found");
  return el;
}

beforeEach(() => {
  settingsMock.mockReset();
  saveMock.mockReset();
  settingsMock.mockResolvedValue({
    vault: "v",
    provider: "ready",
    status: "ready",
    doctor: DOCTOR_READY,
  });
  saveMock.mockResolvedValue({
    ok: true,
    provider: {
      provider_type: "openai-compat",
      base_url: "https://api.example.test",
      model: "test-model",
      key_present: true,
      ready: true,
    },
  });
});

afterEach(() => {
  act(() => {
    root?.unmount();
  });
  container?.remove();
  container = null;
  root = null;
});

describe("Settings provider key form", () => {
  it("is always visible and prefilled from the stored entry", async () => {
    mount();
    await flush();
    expect(input("provider-base-url").value).toBe("https://api.example.test");
    expect(input("provider-model").value).toBe("test-model");
    expect(input("provider-key").placeholder)
      .toBe("Leave empty to keep the stored key");
    expect(container!.textContent).toContain("API key stored");
    // saving is possible without typing a key (endpoint/model update)
    expect(saveForm().querySelector("button[type=submit]"))
      .not.toHaveProperty("disabled", true);
  });

  it("sends the key once, never redisplays it, and reloads status", async () => {
    mount();
    await flush();
    act(() => {
      fireEvent.change(input("provider-key"), {
        target: { value: "sk-test-123" },
      });
    });
    await act(async () => {
      fireEvent.submit(saveForm());
    });
    expect(saveMock).toHaveBeenCalledTimes(1);
    expect(saveMock).toHaveBeenCalledWith({
      base_url: "https://api.example.test",
      model: "test-model",
      key: "sk-test-123",
    });
    // the key field is cleared and nothing echoes it back
    expect(input("provider-key").value).toBe("");
    expect(container!.textContent).not.toContain("sk-test-123");
    expect(container!.textContent)
      .toContain("Saved. The key is stored in the macOS Keychain.");
    // the doctor status was reloaded after the save
    expect(settingsMock).toHaveBeenCalledTimes(2);
  });

  it("omits the key field entirely when saving without one", async () => {
    mount();
    await flush();
    act(() => {
      fireEvent.change(input("provider-base-url"), {
        target: { value: "https://other.example.test" },
      });
    });
    await act(async () => {
      fireEvent.submit(saveForm());
    });
    expect(saveMock).toHaveBeenCalledTimes(1);
    expect(saveMock).toHaveBeenCalledWith({
      base_url: "https://other.example.test",
      model: "test-model",
    });
    const body = JSON.stringify(saveMock.mock.calls[0][0]);
    expect(body).not.toContain("key");
  });

  it("surfaces a missing or unreadable key as actionable status", async () => {
    settingsMock.mockResolvedValue({
      vault: "v",
      provider: "action needed",
      status: "action needed",
      doctor: {
        ...DOCTOR_READY,
        provider: {
          ...DOCTOR_READY.provider,
          key_present: false,
          key_error: "keychain.read_failed",
          ready: false,
        },
      },
    });
    mount();
    await flush();
    expect(input("provider-key").placeholder).toBe("Paste your API key");
    expect(container!.textContent)
      .toContain("Keychain problem (keychain.read_failed)");
    act(() => {
      root?.unmount();
    });
    container?.remove();
    // no key_error: the plain "missing" state
    settingsMock.mockResolvedValue({
      vault: "v",
      provider: "action needed",
      status: "action needed",
      doctor: {
        ...DOCTOR_READY,
        provider: {
          ...DOCTOR_READY.provider,
          key_present: false,
          key_error: null,
          ready: false,
        },
      },
    });
    mount();
    await flush();
    expect(container!.textContent).toContain("API key missing");
  });

  it("keeps the typed key in the field and shows the error when the save fails", async () => {
    saveMock.mockRejectedValue(
      new Error("keychain.write_failed (osstatus=-25299)"),
    );
    mount();
    await flush();
    act(() => {
      fireEvent.change(input("provider-key"), {
        target: { value: "sk-test-123" },
      });
    });
    await act(async () => {
      fireEvent.submit(saveForm());
    });
    expect(container!.textContent)
      .toContain("keychain.write_failed (osstatus=-25299)");
    // failure keeps the key in the field so the user can retry
    expect(input("provider-key").value).toBe("sk-test-123");
    expect(container!.textContent).not.toContain("Saved.");
  });
});
