import { describe, expect, it } from "vitest";
import { routeFromPath } from "./routes";

describe("routeFromPath", () => {
  it("maps the Local routes", () => {
    expect(routeFromPath("/")).toEqual({ kind: "home" });
    expect(routeFromPath("")).toEqual({ kind: "home" });
    expect(routeFromPath("/settings")).toEqual({ kind: "settings" });
    expect(routeFromPath("/workspace/d-abc123")).toEqual({ kind: "workspace", id: "d-abc123" });
    expect(routeFromPath("/workspace/d-abc123/")).toEqual({ kind: "workspace", id: "d-abc123" });
  });

  it("decodes encoded thread ids", () => {
    expect(routeFromPath(`/workspace/${encodeURIComponent("d-中")}`)).toEqual({
      kind: "workspace",
      id: "d-中",
    });
  });

  it("retires the /pcos POC route and rejects unknown paths", () => {
    expect(routeFromPath("/pcos").kind).toBe("notfound");
    expect(routeFromPath("/workspace/../etc").kind).toBe("notfound");
    expect(routeFromPath("/workspace/").kind).toBe("notfound");
  });

  it("ignores query strings", () => {
    expect(routeFromPath("/settings?x=1")).toEqual({ kind: "settings" });
  });

  it("survives malformed percent-encoding", () => {
    expect(routeFromPath("/workspace/%zz").kind).toBe("workspace");
  });
});
