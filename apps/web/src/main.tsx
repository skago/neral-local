import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import App from "./App";
import { LocalIntlProvider } from "./i18n";

// LOCAL-P1-UX-PARITY-01: the production entry renders only the Local-owned
// surface. The POC real-smoke composition (product-ui) is no longer part
// of the Local bundle.
createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <LocalIntlProvider>
      <App />
    </LocalIntlProvider>
  </StrictMode>,
);
