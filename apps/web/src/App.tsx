import { useEffect, useState } from "react";
import { routeFromPath, type Route } from "./lib/routes";
import { Home } from "./pages/Home";
import { Workspace } from "./pages/Workspace";
import { Settings } from "./pages/Settings";
import { NotFound } from "./shell";
import "./styles.css";

export default function App() {
  const [route, setRoute] = useState<Route>(() => routeFromPath(window.location.pathname));
  useEffect(() => {
    const onPop = () => setRoute(routeFromPath(window.location.pathname));
    window.addEventListener("popstate", onPop);
    return () => window.removeEventListener("popstate", onPop);
  }, []);
  // The Local production surface (LOCAL-P1-UX-PARITY-01): Local-owned
  // Home/Workspace/Settings over the local API. The POC demo-mode surfaces
  // (product-ui) are not reachable from this dispatch.
  if (route.kind === "home") return <Home />;
  if (route.kind === "workspace") return <Workspace id={route.id} />;
  if (route.kind === "settings") return <Settings />;
  return <NotFound />;
}
