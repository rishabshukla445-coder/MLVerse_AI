"use client";

import Link from "next/link";
import { useMemo, useState } from "react";
import { api } from "@/lib/api/client";
import { useApi } from "@/lib/hooks/useApi";
import { Badge, Card, EmptyState, ErrorState, LoadingState } from "@/components/ui/primitives";
import type { Difficulty } from "@/types/api";

const tone: Record<Difficulty, "ok" | "warn" | "danger"> = { beginner: "ok", intermediate: "warn", advanced: "danger" };

export function InterviewView() {
  const { state, retry } = useApi((s) => api.interview(s));
  const [level, setLevel] = useState<"all" | Difficulty>("all");
  const [topic, setTopic] = useState("all");
  const [query, setQuery] = useState("");
  const [open, setOpen] = useState<Set<string>>(new Set());

  const items = useMemo(() => (state.status === "success" ? state.data : []), [state]);
  const topics = useMemo(() => [...new Map(items.map((i) => [i.lesson_slug, i.lesson_title])).entries()], [items]);
  const shown = items.filter(
    (i) =>
      (level === "all" || i.level === level) &&
      (topic === "all" || i.lesson_slug === topic) &&
      (!query || (i.q + i.a).toLowerCase().includes(query.toLowerCase())),
  );

  if (state.status === "loading") return <LoadingState label="Loading questions" />;
  if (state.status === "error") return <ErrorState message={state.error.message} requestId={state.error.requestId} onRetry={retry} />;

  const cls = "mt-1 rounded-lg border border-line bg-bg px-3 py-2 text-sm";
  const key = (i: { lesson_slug: string; q: string }) => `${i.lesson_slug}:${i.q}`;
  const toggle = (k: string) => setOpen((s) => { const n = new Set(s); if (n.has(k)) n.delete(k); else n.add(k); return n; });

  return (
    <div className="space-y-4">
      <Card>
        <div className="flex flex-wrap gap-4">
          <label className="text-sm"><span className="block text-muted">Topic</span>
            <select className={cls} value={topic} onChange={(e) => setTopic(e.target.value)}>
              <option value="all">All topics</option>
              {topics.map(([slug, title]) => <option key={slug} value={slug}>{title}</option>)}
            </select></label>
          <label className="text-sm"><span className="block text-muted">Difficulty</span>
            <select className={cls} value={level} onChange={(e) => setLevel(e.target.value as typeof level)}>
              <option value="all">All levels</option><option value="beginner">Beginner</option><option value="intermediate">Intermediate</option><option value="advanced">Advanced</option>
            </select></label>
          <label className="min-w-48 flex-1 text-sm"><span className="block text-muted">Search</span>
            <input className={`${cls} w-full`} value={query} onChange={(e) => setQuery(e.target.value)} placeholder="e.g. overfitting" /></label>
        </div>
        <p className="mt-3 text-sm text-muted">{shown.length} of {items.length} questions. Try to answer before revealing.</p>
      </Card>
      {shown.length === 0 ? (
        <EmptyState title="No questions match" description="Change the filters or search term." />
      ) : (
        <ul className="space-y-3">
          {shown.map((i) => {
            const k = key(i);
            const isOpen = open.has(k);
            return (
              <li key={k}>
                <Card as="article">
                  <div className="flex flex-wrap items-center gap-2">
                    <Badge tone={tone[i.level]}>{i.level}</Badge>
                    <Link href={`/learn/${i.section_slug}/${i.lesson_slug}`} className="text-xs text-accent underline underline-offset-2">{i.lesson_title}</Link>
                  </div>
                  <h2 className="mt-2 font-medium">{i.q}</h2>
                  <button type="button" onClick={() => toggle(k)} aria-expanded={isOpen}
                    className="mt-3 rounded-lg border border-line bg-surface-2 px-3 py-1.5 text-sm hover:border-accent/60">
                    {isOpen ? "Hide answer" : "Show answer"}
                  </button>
                  {isOpen && <p className="mt-3 text-sm leading-relaxed text-muted">{i.a}</p>}
                </Card>
              </li>
            );
          })}
        </ul>
      )}
    </div>
  );
}