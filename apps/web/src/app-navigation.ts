// SPA navigation helper shared by the Shell links and pages.
export function navigate(path: string): void {
  if (window.location.pathname !== path) {
    window.history.pushState({}, "", path);
  }
  window.dispatchEvent(new PopStateEvent("popstate"));
}

// A semantic link that keeps SPA behavior for plain clicks and lets the
// browser handle modified clicks (new tab/window) natively (UI-PARITY-009).
export function linkHandler(event: React.MouseEvent<HTMLAnchorElement>, href: string): void {
  if (event.defaultPrevented) return;
  if (event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
  event.preventDefault();
  navigate(href);
}
