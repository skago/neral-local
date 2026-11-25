import { afterEach, describe, expect, it, vi } from "vitest";

// local-api mappers under a stubbed fetch (no DOM, no server): the UI
// must degrade unknown read shapes to the legacy path, never fabricate
// structured fields.
const { localApi } = await import("./local-api");

function jsonResponse(payload: unknown, ok = true, status = 200): Response {
  return {
    ok,
    status,
    headers: { get: (name: string) => (name === "content-type" ? "application/json" : null) },
    json: async () => payload,
  } as unknown as Response;
}

// Route-aware stub: mutations first hit /api/local/session for the CSRF
// token, then the action endpoint. Returns the spy so tests can inspect
// the ACTION call (the last one for the endpoint under test).
function stubFetch(routes: Record<string, { payload: unknown; ok?: boolean; status?: number }>) {
  return vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
    const url = typeof input === "string" ? input : (input as Request).url;
    const path = url.replace(/^https?:\/\/[^/]+/, "").split("?")[0];
    const route = routes[path] ?? { payload: { csrf: "tok-test" } };
    return jsonResponse(route.payload, route.ok ?? true, route.status ?? 200);
  });
}

function lastCallTo(
  spy: { mock: { calls: unknown[][] } },
  path: string,
): [string, RequestInit] {
  const calls = (spy.mock.calls as unknown as [string, RequestInit][]).filter(
    ([url]) => url.replace(/^https?:\/\/[^/]+/, "").split("?")[0] === path,
  );
  expect(calls.length, `expected a call to ${path}`).toBeGreaterThan(0);
  return calls[calls.length - 1];
}

afterEach(() => {
  vi.restoreAllMocks();
});

const STRUCTURED_THREAD_STATE = {
  thread_id: "d-1",
  title: "重返职场",
  phase: "analysis_ready",
  updated_at: "2026-11-25T08:00:00.000Z",
  problem: "我已经离职有 1 年半了……",
  paused: false,
  reads: [
    {
      legacy: false,
      sequence: 2,
      occurred_at: "2026-11-25T08:05:00.000Z",
      revision: 1,
      usage: { total_tokens: 42 },
      prompt_sha256: "a".repeat(64),
      read: {
        schema: "local.read.v1",
        readiness: "ready",
        mode: "conditional",
        judgment: "若家人照护需求已稳定，方向可行。",
        premise: "家人状态稳定。",
        known_basis: [
          { text: "已离职 1 年半", kind: "user_fact" },
          { text: "家庭压力可能降低", kind: "model_inference" },
        ],
        unknowns: ["目标行业"],
        change_conditions: ["家人再次需要照护"],
        next_steps: ["写下两个方向"],
        recommendation_summary: "先以兼职试水。",
        cautions: ["仅基于本次描述"],
        language: "zh-CN",
        provenance: { long_term_context_used: false, prompt_sha256: "a".repeat(64), usage: { total_tokens: 42 } },
      },
    },
  ],
  supplements: [{ sequence: 4, occurred_at: "2026-11-25T09:00:00.000Z", text: "住家帮手已到位。" }],
  decision: { choice: "先接兼职", rationale: "" },
  outcome: null,
  review: null,
};

describe("getThread mapping", () => {
  it("maps a structured thread state into the UI view", async () => {
    stubFetch({ "/api/v1/threads/d-1": { payload: STRUCTURED_THREAD_STATE } });
    const { thread } = await localApi.getThread("d-1");
    expect(thread.reads).toHaveLength(1);
    const read = thread.reads[0];
    expect(read.legacy).toBe(false);
    if (!read.legacy) {
      expect(read.read.schema).toBe("local.read.v1");
      expect(read.read.provenance.long_term_context_used).toBe(false);
      expect(read.read.mode).toBe("conditional");
      expect(read.revision).toBe(1);
      expect(read.angle).toBeUndefined();
    }
    expect(thread.supplements).toEqual([
      { sequence: 4, occurred_at: "2026-11-25T09:00:00.000Z", text: "住家帮手已到位。" },
    ]);
    expect(thread.decision?.choice).toBe("先接兼职");
    expect(thread.paused).toBe(false);
  });

  it("degrades a broken structured read to the legacy path", async () => {
    stubFetch({
      "/api/v1/threads/d-1": {
        payload: {
          ...STRUCTURED_THREAD_STATE,
          reads: [{ legacy: false, sequence: 2, occurred_at: "", revision: 1, read: { schema: "something.else" } }],
        },
      },
    });
    const { thread } = await localApi.getThread("d-1");
    expect(thread.reads[0].legacy).toBe(true);
  });

  // R1 trust boundary: invalid values are NEVER guessed into enums —
  // the whole read degrades to an explicit corrupt view.
  describe("corrupt structured reads degrade without guessing", () => {
    const validRead = (): Record<string, unknown> => ({
      ...(STRUCTURED_THREAD_STATE.reads[0] as { read: unknown }).read as Record<string, unknown>,
    });

    async function readWith(badRead: unknown) {
      stubFetch({
        "/api/v1/threads/d-1": {
          payload: {
            ...STRUCTURED_THREAD_STATE,
            reads: [{ legacy: false, sequence: 2, occurred_at: "", revision: 1, read: badRead }],
          },
        },
      });
      const { thread } = await localApi.getThread("d-1");
      return thread.reads[0];
    }

    it("rejects an invalid mode instead of guessing conditional", async () => {
      const bad = { ...validRead(), mode: "definitive" };
      const read = await readWith(bad);
      expect(read.legacy).toBe(true);
      if (read.legacy) expect(read.corrupt).toBe(true);
    });

    it("rejects an invalid readiness instead of guessing ready", async () => {
      const read = await readWith({ ...validRead(), readiness: "sure" });
      expect(read.legacy).toBe(true);
      if (read.legacy) expect(read.corrupt).toBe(true);
    });

    it("rejects an invalid basis kind instead of guessing model_inference", async () => {
      const base = validRead();
      const read = await readWith({
        ...base,
        known_basis: [{ text: "x", kind: "expert_opinion" }],
      });
      expect(read.legacy).toBe(true);
      if (read.legacy) expect(read.corrupt).toBe(true);
    });

    it("rejects missing fields", async () => {
      const partial = validRead();
      delete (partial as Record<string, unknown>).premise;
      const read = await readWith(partial);
      expect(read.legacy).toBe(true);
      if (read.legacy) expect(read.corrupt).toBe(true);
    });

    it("rejects bad provenance (missing digest / wrong keys)", async () => {
      const noDigest = validRead();
      (noDigest as Record<string, unknown>).provenance = {
        long_term_context_used: false, usage: {},
      };
      expect((await readWith(noDigest)).legacy).toBe(true);
      const shortDigest = validRead();
      (shortDigest as Record<string, unknown>).provenance = {
        long_term_context_used: false,
        prompt_sha256: "abc",
        usage: {},
      };
      const read = await readWith(shortDigest);
      expect(read.legacy).toBe(true);
      if (read.legacy) expect(read.corrupt).toBe(true);
    });

    it("passes a fully valid read with exact values preserved", async () => {
      const read = await readWith(validRead());
      expect(read.legacy).toBe(false);
      if (!read.legacy) {
        expect(read.read.mode).toBe("conditional");
        expect(read.read.readiness).toBe("ready");
        expect(read.read.provenance.prompt_sha256).toMatch(/^[0-9a-f]{64}$/);
        expect(read.read.known_basis[0].kind).toBe("user_fact");
      }
    });

    // R2 parity degradations: extra fields, over-long strings,
    // over-limit arrays, malformed usage
    it("rejects an extra top-level field", async () => {
      const bad: Record<string, unknown> = { ...validRead(), confidence: 0.75 };
      const read = await readWith(bad);
      expect(read.legacy).toBe(true);
      if (read.legacy) expect(read.corrupt).toBe(true);
    });

    it("rejects an extra basis-item field", async () => {
      const bad = validRead() as Record<string, unknown>;
      bad.known_basis = [{ text: "x", kind: "user_fact", source: "memo" }];
      const read = await readWith(bad);
      expect(read.legacy).toBe(true);
      if (read.legacy) expect(read.corrupt).toBe(true);
    });

    it("rejects an over-long judgment", async () => {
      const bad = { ...validRead(), judgment: "长".repeat(4001) };
      const read = await readWith(bad);
      expect(read.legacy).toBe(true);
      if (read.legacy) expect(read.corrupt).toBe(true);
    });

    it("rejects an over-limit next_steps array", async () => {
      const bad = { ...validRead(), next_steps: ["一", "二", "三", "四", "五", "六"] };
      const read = await readWith(bad);
      expect(read.legacy).toBe(true);
      if (read.legacy) expect(read.corrupt).toBe(true);
    });

    it("rejects an over-limit unknowns array", async () => {
      const bad = { ...validRead(), unknowns: Array.from({ length: 21 }, (_, i) => `u${i}`) };
      const read = await readWith(bad);
      expect(read.legacy).toBe(true);
      if (read.legacy) expect(read.corrupt).toBe(true);
    });

    it("rejects an over-limit cautions array", async () => {
      const bad = { ...validRead(), cautions: Array.from({ length: 11 }, (_, i) => `c${i}`) };
      const read = await readWith(bad);
      expect(read.legacy).toBe(true);
      if (read.legacy) expect(read.corrupt).toBe(true);
    });

    it("rejects usage as an array (must be a non-array object)", async () => {
      const bad = validRead() as Record<string, unknown>;
      const prov = { ...(bad.provenance as Record<string, unknown>) };
      prov.usage = [];
      bad.provenance = prov;
      const read = await readWith(bad);
      expect(read.legacy).toBe(true);
      if (read.legacy) expect(read.corrupt).toBe(true);
    });

    it("rejects a too-long or malformed language tag", async () => {
      const longTag = { ...validRead(), language: "x".repeat(36) };
      expect((await readWith(longTag)).legacy).toBe(true);
      const badTag = { ...validRead(), language: "not a tag!" };
      expect((await readWith(badTag)).legacy).toBe(true);
    });
  });

  it("flags legacy summaries and preserves their text verbatim", async () => {
    stubFetch({
      "/api/v1/threads/d-1": {
        payload: {
          ...STRUCTURED_THREAD_STATE,
          reads: [{ legacy: true, sequence: 2, occurred_at: "2026-11-24T08:00:00.000Z", summary: "第一行\n第二行" }],
        },
      },
    });
    const { thread } = await localApi.getThread("d-1");
    expect(thread.reads[0]).toMatchObject({ legacy: true, summary: "第一行\n第二行" });
  });
});

describe("analyze action contract", () => {
  it("always sends structured:true and carries angle/supplement when given", async () => {
    const spy = stubFetch({ "/api/v1/threads/d-1/analyze": { payload: STRUCTURED_THREAD_STATE } });
    await localApi.analyze("d-1", { angle: "财务角度" });
    const [path, init] = lastCallTo(spy, "/api/v1/threads/d-1/analyze");
    expect(path).toBe("/api/v1/threads/d-1/analyze");
    expect(init.method).toBe("POST");
    const body = JSON.parse(String(init.body));
    expect(body.structured).toBe(true);
    expect(body.angle).toBe("财务角度");
    expect(body.supplement_sequence).toBeUndefined();
  });

  it("sends supplement_sequence for confirmed re-analysis", async () => {
    const spy = stubFetch({ "/api/v1/threads/d-1/analyze": { payload: STRUCTURED_THREAD_STATE } });
    await localApi.analyze("d-1", { supplementSequence: 4 });
    const [, init] = lastCallTo(spy, "/api/v1/threads/d-1/analyze");
    const body = JSON.parse(String(init.body));
    expect(body.structured).toBe(true);
    expect(body.supplement_sequence).toBe(4);
    expect(body.angle).toBeUndefined();
  });
});

describe("pause/supplement/decide", () => {
  it("posts pause with the CSRF header", async () => {
    const spy = stubFetch({ "/api/v1/threads/d-1/pause": { payload: { paused: true } } });
    await localApi.pause("d-1");
    const [, init] = lastCallTo(spy, "/api/v1/threads/d-1/pause");
    expect((init.headers as Record<string, string>)["X-Neral-CSRF"]).toBe("tok-test");
  });

  it("surfaces typed API errors", async () => {
    stubFetch({
      "/api/v1/threads/d-1/analyze": {
        payload: { error: { code: "analysis.reanalysis_reason_required", message: "needs a reason" } },
        ok: false,
        status: 422,
      },
    });
    await expect(localApi.analyze("d-1")).rejects.toMatchObject({
      code: "analysis.reanalysis_reason_required",
      status: 422,
    });
  });
});

describe("listThreads", () => {
  it("carries the paused flag for Home grouping", async () => {
    stubFetch({
      "/api/v1/threads": {
        payload: { threads: [{ thread_id: "d-2", title: "T", phase: "draft", updated_at: "", paused: true }] },
      },
    });
    const { threads } = await localApi.listThreads();
    expect(threads[0].paused).toBe(true);
  });
});

// R5: the confirm click must send the preserved context plus a LITERAL
// JSON boolean true — never a string/number coercion.
describe("confirmAnalyzeRequest", () => {
  it("builds the exact confirm payload from the replay context + marker", async () => {
    const { confirmAnalyzeRequest } = await import("./local-api");
    const request = confirmAnalyzeRequest(
      {
        schema: "local.read.v1",
        angle: "从财务压力角度",
        supplement_sequence: 4,
        initial: false,
        revision: 2,
      },
      "charged-abc123.json",
    );
    expect(request).toEqual({
      confirmPossiblyCharged: true, // literal boolean
      confirmationMarker: "charged-abc123.json",
      angle: "从财务压力角度",
      supplementSequence: 4,
    });
    expect(typeof request.confirmPossiblyCharged).toBe("boolean");
    expect(request.confirmPossiblyCharged).toBe(true);
  });

  it("always carries the marker identity, even with no context", async () => {
    const { confirmAnalyzeRequest } = await import("./local-api");
    expect(confirmAnalyzeRequest(null, "charged-x.json")).toEqual({
      confirmPossiblyCharged: true,
      confirmationMarker: "charged-x.json",
    });
    expect(confirmAnalyzeRequest(undefined, null)).toEqual({
      confirmPossiblyCharged: true,
      confirmationMarker: "",
    });
    expect(confirmAnalyzeRequest({ schema: "local.read.v1" }, "charged-y.json"))
      .toEqual({ confirmPossiblyCharged: true, confirmationMarker: "charged-y.json" });
  });

  it("the analyze body carries literal true, the marker, and the context", async () => {
    const { confirmAnalyzeRequest } = await import("./local-api");
    const spy = stubFetch({ "/api/v1/threads/d-1/analyze": { payload: STRUCTURED_THREAD_STATE } });
    await localApi.analyze("d-1", confirmAnalyzeRequest(
      {
        schema: "local.read.v1",
        angle: "从财务压力角度",
        supplement_sequence: 4,
      },
      "charged-abc123.json",
    ));
    const [, init] = lastCallTo(spy, "/api/v1/threads/d-1/analyze");
    const body = JSON.parse(String(init.body));
    expect(body.confirm_possibly_charged).toBe(true);
    expect(typeof body.confirm_possibly_charged).toBe("boolean");
    expect(body.confirmation_marker).toBe("charged-abc123.json");
    expect(body.angle).toBe("从财务压力角度");
    expect(body.supplement_sequence).toBe(4);
  });
});

// R6 test 8: malformed marker contexts must never crash React or
// produce an unsafe confirm payload — toThreadView degrades them to
// context: null (generic recovery message) without guessing.
describe("toThreadView pending_disclosures defense", () => {
  async function threadWithDisclosures(entries: unknown[]) {
    stubFetch({
      "/api/v1/threads/d-1": {
        payload: { ...STRUCTURED_THREAD_STATE, pending_disclosures: entries },
      },
    });
    const { thread } = await localApi.getThread("d-1");
    return thread.pending_disclosures ?? [];
  }

  it("degrades an object-valued angle to context null", async () => {
    const out = await threadWithDisclosures([{
      code: "provider.possibly_charged_result_not_saved",
      message: "m",
      marker: "charged-x.json",
      context: {
        schema: "local.read.v1", angle: { text: "x" },
        supplement_sequence: null, revision: 2, initial: false,
        idempotency_key: "d-1-analysis-structured-2",
      },
    }]);
    expect(out).toHaveLength(1);
    expect(out[0].context).toBeNull(); // safe generic message path
  });

  it("degrades an array-valued angle to context null", async () => {
    const out = await threadWithDisclosures([{
      code: "provider.possibly_charged_result_not_saved",
      message: "m",
      marker: "charged-x.json",
      context: {
        schema: "local.read.v1", angle: ["a"],
        supplement_sequence: null, revision: 2, initial: false,
        idempotency_key: "d-1-analysis-structured-2",
      },
    }]);
    expect(out[0].context).toBeNull();
  });

  it("drops entirely malformed entries instead of crashing", async () => {
    const out = await threadWithDisclosures([
      null,
      42,
      "charged-x.json",
      { code: "provider.possibly_charged_result_not_saved", message: "ok", marker: "charged-ok.json" },
    ]);
    expect(out).toHaveLength(1);
    expect(out[0].marker).toBe("charged-ok.json");
  });

  it("keeps a fully valid context intact", async () => {
    const out = await threadWithDisclosures([{
      code: "provider.possibly_charged_result_not_saved",
      message: "m",
      marker: "charged-x.json",
      context: {
        schema: "local.read.v1", angle: "从财务压力角度",
        supplement_sequence: null, revision: 2, initial: false,
        idempotency_key: "d-1-analysis-structured-2",
      },
    }]);
    expect(out[0].context?.angle).toBe("从财务压力角度");
    expect(out[0].context?.initial).toBe(false);
  });
});
