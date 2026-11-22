import { useCallback } from "react";
export function useRouter() {
  return {
    push: (path: string) => { window.history.pushState({}, "", path); window.dispatchEvent(new PopStateEvent("popstate")); },
    replace: (path: string) => { window.history.replaceState({}, "", path); window.dispatchEvent(new PopStateEvent("popstate")); },
    back: () => window.history.back(),
    refresh: () => window.dispatchEvent(new PopStateEvent("popstate")),
    prefetch: () => undefined,
  };
}
export function usePathname(): string { return window.location.pathname; }
export function useSearchParams(): URLSearchParams { return new URLSearchParams(window.location.search); }
export function useParams<T = Record<string, string>>(): T { return {} as T; }
