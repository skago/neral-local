"use client";

import { useEffect, useRef, useState } from "react";

declare global {
  interface Window {
    turnstile?: {
      render: (container: HTMLElement, options: Record<string, unknown>) => string;
      reset: (widgetId: string) => void;
      remove: (widgetId: string) => void;
    };
  }
}

const SCRIPT_ID = "pcos-turnstile-script";
const SCRIPT_URL = "https://challenges.cloudflare.com/turnstile/v0/api.js?render=explicit";

export function TurnstileChallenge({
  siteKey,
  resetSignal,
  onToken,
  onError,
  label,
  loadingLabel,
}: {
  siteKey: string;
  resetSignal: number;
  onToken: (token: string | null) => void;
  onError: () => void;
  label: string;
  loadingLabel: string;
}) {
  const containerRef = useRef<HTMLDivElement>(null);
  const widgetRef = useRef<string | null>(null);
  const [ready, setReady] = useState(Boolean(globalThis.window?.turnstile));

  useEffect(() => {
    if (window.turnstile) {
      setReady(true);
      return;
    }
    let script = document.getElementById(SCRIPT_ID) as HTMLScriptElement | null;
    if (!script) {
      script = document.createElement("script");
      script.id = SCRIPT_ID;
      script.src = SCRIPT_URL;
      script.async = true;
      script.defer = true;
      document.head.appendChild(script);
    }
    const loaded = () => setReady(true);
    const failed = () => onError();
    script.addEventListener("load", loaded);
    script.addEventListener("error", failed);
    return () => {
      script?.removeEventListener("load", loaded);
      script?.removeEventListener("error", failed);
    };
  }, [onError]);

  useEffect(() => {
    if (!ready || !containerRef.current || !window.turnstile || widgetRef.current) return;
    widgetRef.current = window.turnstile.render(containerRef.current, {
      sitekey: siteKey,
      callback: (token: string) => onToken(token),
      "expired-callback": () => onToken(null),
      "error-callback": () => {
        onToken(null);
        onError();
      },
    });
    return () => {
      if (widgetRef.current && window.turnstile) window.turnstile.remove(widgetRef.current);
      widgetRef.current = null;
    };
  }, [onError, onToken, ready, siteKey]);

  useEffect(() => {
    if (resetSignal > 0 && widgetRef.current && window.turnstile) {
      window.turnstile.reset(widgetRef.current);
      onToken(null);
    }
  }, [onToken, resetSignal]);

  return (
    <div aria-label={label}>
      {!ready ? <p role="status">{loadingLabel}</p> : null}
      <div ref={containerRef} />
    </div>
  );
}
