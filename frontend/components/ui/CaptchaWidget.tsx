"use client";

import { useEffect, useRef, useState } from "react";

type Provider = "turnstile" | "hcaptcha" | string;

interface CaptchaApi {
  render: (el: HTMLElement, opts: Record<string, unknown>) => string | number;
  reset: (id?: string | number) => void;
  remove?: (id?: string | number) => void;
}

const SCRIPTS: Record<string, { src: string; global: "turnstile" | "hcaptcha" }> = {
  turnstile: { src: "https://challenges.cloudflare.com/turnstile/v0/api.js?render=explicit", global: "turnstile" },
  hcaptcha: { src: "https://js.hcaptcha.com/1/api.js?render=explicit", global: "hcaptcha" },
};

const loading = new Map<string, Promise<CaptchaApi>>();

function getApi(global: string): CaptchaApi | undefined {
  return (window as unknown as Record<string, CaptchaApi | undefined>)[global];
}

/** Loads the provider script once per page. A failed load is not cached, so Retry can try again. */
export function loadCaptchaScript(provider: Provider): Promise<CaptchaApi> {
  const cfg = SCRIPTS[provider];
  if (!cfg) return Promise.reject(new Error("unknown provider"));
  const existing = getApi(cfg.global);
  if (existing) return Promise.resolve(existing);
  const pending = loading.get(provider);
  if (pending) return pending;

  const p = new Promise<CaptchaApi>((resolve, reject) => {
    const s = document.createElement("script");
    s.src = cfg.src;
    s.async = true;
    s.defer = true;
    s.onload = () => {
      const api = getApi(cfg.global);
      if (api) resolve(api);
      else reject(new Error("captcha api missing"));
    };
    s.onerror = () => {
      s.remove();
      reject(new Error("captcha script failed"));
    };
    document.head.appendChild(s);
  });
  loading.set(provider, p);
  p.catch(() => loading.delete(provider));
  return p;
}

export function CaptchaWidget({
  siteKey,
  provider,
  onToken,
  onExpire,
  onError,
  resetKey = 0,
}: {
  siteKey: string;
  provider: Provider;
  onToken: (token: string) => void;
  onExpire?: () => void;
  onError?: () => void;
  resetKey?: number | string;
}) {
  const host = useRef<HTMLDivElement>(null);
  const widgetId = useRef<string | number | null>(null);
  const apiRef = useRef<CaptchaApi | null>(null);
  const cbs = useRef({ onToken, onExpire, onError });
  const [attempt, setAttempt] = useState(0);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    cbs.current = { onToken, onExpire, onError };
  });

  useEffect(() => {
    let cancelled = false;
    loadCaptchaScript(provider)
      .then((api) => {
        if (cancelled || !host.current) return;
        apiRef.current = api;
        widgetId.current = api.render(host.current, {
          sitekey: siteKey,
          callback: (t: string) => cbs.current.onToken(t),
          "expired-callback": () => cbs.current.onExpire?.(),
          "error-callback": () => cbs.current.onError?.(),
        });
      })
      .catch(() => {
        if (cancelled) return;
        setFailed(true);
        cbs.current.onError?.();
      });
    return () => {
      cancelled = true;
      if (widgetId.current !== null) {
        try { apiRef.current?.remove?.(widgetId.current); } catch { /* widget already gone */ }
      }
      widgetId.current = null;
    };
  }, [siteKey, provider, attempt]);

  // Tokens are single use: reset after each use when the parent bumps resetKey.
  const first = useRef(true);
  useEffect(() => {
    if (first.current) { first.current = false; return; }
    if (widgetId.current !== null) {
      try { apiRef.current?.reset(widgetId.current); } catch { /* ignore */ }
    }
  }, [resetKey]);

  if (failed) {
    return (
      <div role="alert" className="rounded-lg border border-danger/40 bg-danger/10 p-3 text-sm">
        <p>The verification could not be loaded.</p>
        <button type="button" className="mt-2 rounded-lg border border-line bg-surface-2 px-3 py-1.5 text-sm"
          onClick={() => { setFailed(false); setAttempt((a) => a + 1); }}>
          Retry
        </button>
      </div>
    );
  }
  return <div ref={host} data-testid="captcha-widget" />;
}
