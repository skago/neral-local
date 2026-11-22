import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import App from "./App";
import { LocalIntlProvider } from "./i18n";

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <LocalIntlProvider>
      <App />
    </LocalIntlProvider>
  </StrictMode>,
);
