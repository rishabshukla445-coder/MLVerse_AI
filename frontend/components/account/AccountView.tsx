"use client";

import { useEffect, useState } from "react";
import { ApiError, api, getPublicConfig } from "@/lib/api/client";
import { CaptchaWidget } from "@/components/ui/CaptchaWidget";
import type { PublicConfig } from "@/types/api";
import { clearAuth, setAuth, useAuth } from "@/lib/auth";
import { clearLocalProgress, syncWithServer, useProgress } from "@/lib/progress";
import { Badge, Button, Card } from "@/components/ui/primitives";

export function AccountView() {
  const auth = useAuth();
  const progress = useProgress();
  const [mode, setMode] = useState<"login" | "register">("login");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [name, setName] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<ApiError | null>(null);
  const [config, setConfig] = useState<PublicConfig | null>(null);
  const [captchaToken, setCaptchaToken] = useState<string | null>(null);
  const [captchaKey, setCaptchaKey] = useState(0);
  const [loginChallenge, setLoginChallenge] = useState(false);

  useEffect(() => {
    let alive = true;
    getPublicConfig().then((c) => { if (alive) setConfig(c); }).catch(() => { /* no widget; the server decides */ });
    return () => { alive = false; };
  }, []);

  const captchaOn = !!config?.captcha_enabled && !!config.captcha_site_key;
  const showCaptcha = captchaOn && (mode === "register" || loginChallenge);

  const errorText = (err: ApiError): string => {
    if (err.code === "captcha_required") return "Please complete the verification below and try again.";
    if (err.code === "captcha_invalid") return "Verification failed or expired. Please try again.";
    if (err.code === "captcha_unavailable" || (err.status === 503 && err.retryAfter !== undefined))
      return `Verification is temporarily unavailable. Please try again in ${err.retryAfter ?? 30} seconds.`;
    return err.message;
  };

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const tok = showCaptcha ? captchaToken ?? undefined : undefined;
      const res = mode === "login" ? await api.login(email, password, tok) : await api.register(email, password, name, tok);
      setAuth(res.data);
      setPassword("");
      await syncWithServer();
    } catch (err) {
      const apiErr = err instanceof ApiError ? err : new ApiError("Could not sign in.", "unknown", null);
      if (apiErr.code === "captcha_required" && mode === "login") setLoginChallenge(true);
      setError(apiErr);
    } finally {
      // Tokens are single use: always clear and reset the widget after a submit.
      setCaptchaToken(null);
      setCaptchaKey((k) => k + 1);
      setBusy(false);
    }
  };

  const signOut = () => {
    clearAuth();
    clearLocalProgress();
    setMode("login");
    setPassword("");
    setError(null);
  };

  const input = "mt-1 w-full rounded-lg border border-line bg-bg px-3 py-2 text-sm";

  if (auth) {
    return (
      <Card>
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <h2 className="text-lg font-semibold">{auth.user.display_name}</h2>
            <p className="text-sm text-muted">{auth.user.email}</p>
          </div>
          <Badge tone="ok">Signed in</Badge>
        </div>
        <p className="mt-4 text-sm text-muted">
          {progress.completed.length} lessons completed and {Object.keys(progress.quiz).length} quizzes taken are saved to your account and follow you across devices.
        </p>
        <div className="mt-4"><Button onClick={signOut}>Sign out</Button></div>
      </Card>
    );
  }

  return (
    <Card className="max-w-md">
      <div role="tablist" aria-label="Account" className="mb-4 flex gap-4 border-b border-line text-sm">
        {(["login", "register"] as const).map((m) => (
          <button key={m} role="tab" aria-selected={mode === m} type="button"
            onClick={() => { setMode(m); setError(null); setCaptchaToken(null); }}
            className={`-mb-px border-b-2 pb-2 ${mode === m ? "border-accent text-fg" : "border-transparent text-muted"}`}>
            {m === "login" ? "Sign in" : "Create account"}
          </button>
        ))}
      </div>
      <form onSubmit={submit} className="space-y-3">
        {mode === "register" && (
          <label className="block text-sm"><span className="font-medium">Name (optional)</span>
            <input className={input} value={name} onChange={(e) => setName(e.target.value)} autoComplete="name" maxLength={120} /></label>
        )}
        <label className="block text-sm"><span className="font-medium">Email</span>
          <input className={input} type="email" required value={email} onChange={(e) => setEmail(e.target.value)} autoComplete="email" /></label>
        <label className="block text-sm"><span className="font-medium">Password</span>
          <input className={input} type="password" required minLength={mode === "register" ? 10 : 1} value={password} onChange={(e) => setPassword(e.target.value)}
            autoComplete={mode === "login" ? "current-password" : "new-password"} />
          {mode === "register" && <span className="text-xs text-muted">At least 10 characters, with a letter and a digit.</span>}</label>
        {showCaptcha && config && (
          <CaptchaWidget siteKey={config.captcha_site_key} provider={config.captcha_provider} resetKey={captchaKey}
            onToken={setCaptchaToken} onExpire={() => setCaptchaToken(null)} onError={() => setCaptchaToken(null)} />
        )}
        <button type="submit" disabled={busy || (showCaptcha && !captchaToken)} className="w-full rounded-lg bg-accent-strong px-3.5 py-2 text-sm font-medium text-white hover:bg-accent disabled:opacity-50">
          {busy ? "Please wait…" : mode === "login" ? "Sign in" : "Create account"}
        </button>
      </form>
      {error && (
        <p role="alert" className="mt-3 rounded-lg border border-danger/40 bg-danger/10 p-3 text-sm text-danger">
          {errorText(error)}
        </p>
      )}
      <p className="mt-4 text-xs text-muted">
        An account saves your lesson progress and quiz scores across devices. Progress you made as a guest is merged into your account when you sign in.
      </p>
    </Card>
  );
}