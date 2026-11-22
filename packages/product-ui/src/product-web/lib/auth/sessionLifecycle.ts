/**
 * AUTH-P0-3 §8 — session lifecycle notification seam.

 * The generic API client must not depend on React context (circular
 * imports, untestable rendering). This module is the smallest
 * repo-consistent seam: a module-level listener set. The API client calls
 * `notifySessionInvalidated` after a classified session-invalidating auth
 * failure; the mounted PcosAuthProvider subscribed via
 * `onSessionInvalidated` clears local authenticated state and transitions
 * to unauthenticated. No event-bus
 * framework, no global state library; listeners are invoked synchronously
 * and failures are isolated. Testable without rendering the whole app.
 */

export type SessionLifecycleListener = () => void;

const listeners = new Set<SessionLifecycleListener>();

/** Subscribe; returns an unsubscribe function (Strict Mode safe). */
export function onSessionInvalidated(listener: SessionLifecycleListener): () => void {
  listeners.add(listener);
  return () => {
    listeners.delete(listener);
  };
}

/** API client signals a classified session-invalidating auth failure. */
export function notifySessionInvalidated(): void {
  for (const listener of [...listeners]) {
    try {
      listener();
    } catch {
      // one broken listener must not break the others or the request path
    }
  }
}
