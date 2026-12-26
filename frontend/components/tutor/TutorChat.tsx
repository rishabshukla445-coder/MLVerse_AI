"use client";

import { useSearchParams } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { ApiError, api, getPublicConfig, verifyCaptcha } from "@/lib/api/client";
import { clearVerified, setVerified } from "@/lib/captcha";
import { CaptchaWidget } from "@/components/ui/CaptchaWidget";
import type { PublicConfig } from "@/types/api";
import { useApi } from "@/lib/hooks/useApi";
import { Badge, Button, Card, ErrorState } from "@/components/ui/primitives";
import { Markdown } from "@/components/ui/Markdown";
import type { ChatMessage } from "@/types/api";

const SUGGESTIONS = [
  "Explain the bias-variance trade-off with a simple example.",
  "When should I use a random forest instead of logistic regression?",
  "How do I know if my model is overfitting?",
  "Walk me through how gradient descent updates weights.",
];

export function TutorChat() {
  const params = useSearchParams();
  const topic = params.get("topic") ?? undefined;
  const ready = useApi((s) => api.ready(s));
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<ApiError | null>(null);
  const [lastSent, setLastSent] = useState<ChatMessage[] | null>(null);
  const endRef = useRef<HTMLDivElement>(null);
  const [challenge, setChallenge] = useState<ChatMessage[] | null>(null);
  const [captchaKey, setCaptchaKey] = useState(0);
  const [captchaMsg, setCaptchaMsg] = useState<string | null>(null);
  const [config, setConfig] = useState<PublicConfig | null>(null);
  const verifying = useRef(false);

  const unavailableText = (e: ApiError) =>
    `Verification is temporarily unavailable. Please try again in ${e.retryAfter ?? 30} seconds.`;

  useEffect(() => { endRef.current?.scrollIntoView({ behavior: "smooth", block: "end" }); }, [messages, busy]);

  const enabled = ready.state.status === "success" && ready.state.data.ai_tutor_enabled;

  const send = async (history: ChatMessage[]) => {
    setBusy(true); setError(null); setLastSent(history);
    try {
      const res = await api.chat(history.slice(-12), topic);
      setMessages([...history, { role: "assistant", content: res.data.reply }]);
    } catch (e) {
      if (e instanceof ApiError && e.code === "captcha_required") {
        // Stale or missing verified status: drop it and ask for a fresh challenge.
        clearVerified();
        setChallenge(history);
        setCaptchaMsg(null);
        setCaptchaKey((k) => k + 1);
        getPublicConfig().then(setConfig).catch(() => setCaptchaMsg("Verification could not be loaded. Your message is kept. Please try again."));
      } else if (e instanceof ApiError && (e.code === "captcha_unavailable" || (e.status === 503 && e.retryAfter !== undefined))) {
        setError(new ApiError(unavailableText(e), e.code, e.status, e.requestId, e.retryAfter));
      } else {
        setError(e instanceof ApiError ? e : new ApiError("The tutor could not answer.", "unknown", null));
      }
    } finally { setBusy(false); }
  };

  const onCaptchaToken = async (token: string) => {
    if (!challenge || verifying.current) return;
    verifying.current = true;
    const pending = challenge;
    try {
      const res = await verifyCaptcha(token);
      setVerified(res.data.verified_token, res.data.expires_in);
      setChallenge(null);
      setCaptchaMsg(null);
      await send(pending); // single retry; a new challenge is shown if the server asks again
    } catch (e) {
      setCaptchaKey((k) => k + 1);
      if (e instanceof ApiError && (e.code === "captcha_unavailable" || e.status === 503)) setCaptchaMsg(unavailableText(e));
      else if (e instanceof ApiError && e.code === "captcha_invalid") setCaptchaMsg("Verification failed or expired. Please try again.");
      else setCaptchaMsg("Verification could not be completed. Please try again.");
    } finally { verifying.current = false; }
  };

  const submit = (text: string) => {
    const t = text.trim();
    if (!t || busy) return;
    const next = [...messages, { role: "user" as const, content: t }];
    setMessages(next);
    setInput("");
    void send(next);
  };

  if (ready.state.status === "error")
    return <ErrorState message={ready.state.error.message} requestId={ready.state.error.requestId} onRetry={ready.retry} />;

  if (ready.state.status === "success" && !enabled)
    return (
      <Card>
        <h2 className="font-semibold">The AI Tutor is not available right now</h2>
        <p className="mt-2 text-sm text-muted">Please check back later. Lessons, visualizers, quizzes and the Practice Lab all work without it.</p>
      </Card>
    );

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-2 text-sm text-muted">
        <Badge tone="warn">AI-generated</Badge>
        <span>Answers may contain mistakes. Check important details against the lessons and your own results.</span>
        {topic && <Badge tone="accent">Topic: {topic}</Badge>}
      </div>
      <Card className="flex h-[60vh] min-h-96 flex-col !p-0">
        <div className="flex-1 space-y-4 overflow-y-auto p-4" aria-live="polite">
          {messages.length === 0 && (
            <div>
              <p className="text-sm text-muted">{topic ? `Ask anything about ${topic}.` : "Ask a question about machine learning, deep learning, NLP, transformers, GenAI or agents."}</p>
              <div className="mt-3 flex flex-wrap gap-2">
                {(topic ? [`Explain ${topic} in simple terms.`, `Give me a Python example of ${topic}.`, `What are common interview questions on ${topic}?`] : SUGGESTIONS).map((s) => (
                  <button key={s} type="button" onClick={() => submit(s)} className="rounded-lg border border-line bg-surface-2 px-3 py-1.5 text-left text-sm hover:border-accent/60">{s}</button>
                ))}
              </div>
            </div>
          )}
          {messages.map((m, i) => (
            <div key={i} className={m.role === "user" ? "ml-auto max-w-[85%] rounded-xl bg-accent-strong/25 p-3" : "max-w-[95%] rounded-xl border border-line bg-surface-2 px-4 py-3"}>
              <p className="mb-1 text-xs text-muted">{m.role === "user" ? "You" : "MLVerse Tutor (AI)"}</p>
              {m.role === "user" ? <p className="whitespace-pre-wrap text-sm leading-relaxed">{m.content}</p> : <Markdown>{m.content}</Markdown>}
            </div>
          ))}
          {busy && <p role="status" className="text-sm text-muted">The tutor is thinking…</p>}
          {error && <ErrorState message={error.message} requestId={error.requestId} onRetry={lastSent ? () => send(lastSent) : undefined} />}
          {challenge && (
            <div className="space-y-2 rounded-lg border border-line p-3">
              <p className="text-sm">Please complete this quick check to continue.</p>
              {config?.captcha_site_key && (
                <CaptchaWidget siteKey={config.captcha_site_key} provider={config.captcha_provider} resetKey={captchaKey}
                  onToken={(t) => void onCaptchaToken(t)} onExpire={() => undefined}
                  onError={() => setCaptchaMsg("Verification could not be loaded. Your message is kept. Please try again.")} />
              )}
              {captchaMsg && <p role="alert" className="text-sm text-danger">{captchaMsg}</p>}
            </div>
          )}
          <div ref={endRef} />
        </div>
        <form className="flex gap-2 border-t border-line p-3" onSubmit={(e) => { e.preventDefault(); submit(input); }}>
          <label className="sr-only" htmlFor="tutor-input">Your question</label>
          <textarea id="tutor-input" rows={2} maxLength={4000} value={input} onChange={(e) => setInput(e.target.value)}
            onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); submit(input); } }}
            placeholder="Ask a question. Enter to send, Shift+Enter for a new line."
            className="flex-1 resize-none rounded-lg border border-line bg-bg px-3 py-2 text-sm" />
          <div className="flex flex-col gap-2">
            <button type="submit" disabled={busy || !input.trim()} className="rounded-lg bg-accent-strong px-4 py-2 text-sm font-medium text-white hover:bg-accent disabled:opacity-50">Send</button>
            <Button onClick={() => { setMessages([]); setError(null); }} disabled={busy || messages.length === 0}>Clear</Button>
          </div>
        </form>
      </Card>
    </div>
  );
}