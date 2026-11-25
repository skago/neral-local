// Route parsing for the Local SPA — pure and testable (no window access).
export type Route =
  | { kind: "home" }
  | { kind: "workspace"; id: string }
  | { kind: "settings" }
  | { kind: "notfound" };

export function routeFromPath(pathname: string): Route {
  const path = pathname.split("?")[0];
  if (path === "/" || path === "") return { kind: "home" };
  if (path === "/settings") return { kind: "settings" };
  const match = path.match(/^\/workspace\/([^/]+)\/?$/);
  if (match) return { kind: "workspace", id: safeDecode(match[1]) };
  return { kind: "notfound" };
}

function safeDecode(value: string): string {
  try {
    return decodeURIComponent(value);
  } catch {
    return value;
  }
}

// The "/pcos" POC route is retired from the production Local surface
// (LOCAL-P1-UX-PARITY-01): routeFromPath maps it to notfound.
