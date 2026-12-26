"use client";

import { useMemo, useState } from "react";
import { api } from "@/lib/api/client";
import { useApi } from "@/lib/hooks/useApi";
import { Quiz } from "./Quiz";
import { Button, Card, EmptyState, ErrorState, LoadingState } from "@/components/ui/primitives";
import type { QuizItem } from "@/types/api";

function shuffle<T>(a: T[]): T[] {
  const r = [...a];
  for (let i = r.length - 1; i > 0; i--) {
    const j = Math.floor(Math.random() * (i + 1));
    [r[i], r[j]] = [r[j], r[i]];
  }
  return r;
}

export function QuizHub() {
  const { state, retry } = useApi((s) => api.quiz(s));
  const [topic, setTopic] = useState("all");
  const [size, setSize] = useState(10);
  const [round, setRound] = useState<{ id: number; items: QuizItem[] } | null>(null);

  const all = useMemo(() => (state.status === "success" ? state.data : []), [state]);
  const topics = useMemo(() => [...new Map(all.map((q) => [q.lesson_slug, q.lesson_title])).entries()], [all]);

  if (state.status === "loading") return <LoadingState label="Loading quiz" />;
  if (state.status === "error") return <ErrorState message={state.error.message} requestId={state.error.requestId} onRetry={retry} />;
  if (all.length === 0) return <EmptyState title="No quiz questions yet" description="Quiz questions are added with each published lesson." />;

  const pool = topic === "all" ? all : all.filter((q) => q.lesson_slug === topic);
  const start = () => setRound({ id: Date.now(), items: shuffle(pool).slice(0, size) });
  const cls = "mt-1 rounded-lg border border-line bg-bg px-3 py-2 text-sm";

  return (
    <div className="space-y-4">
      <Card>
        <div className="flex flex-wrap items-end gap-4">
          <label className="text-sm"><span className="block text-muted">Topic</span>
            <select className={cls} value={topic} onChange={(e) => { setTopic(e.target.value); setRound(null); }}>
              <option value="all">All topics ({all.length} questions)</option>
              {topics.map(([slug, title]) => <option key={slug} value={slug}>{title}</option>)}
            </select></label>
          <label className="text-sm"><span className="block text-muted">Questions</span>
            <select className={cls} value={size} onChange={(e) => { setSize(Number(e.target.value)); setRound(null); }}>
              {[5, 10, 20].map((n) => <option key={n} value={n}>{n}</option>)}
            </select></label>
          <Button tone="primary" onClick={start}>{round ? "New quiz" : "Start quiz"}</Button>
          <span className="text-sm text-muted">{pool.length} questions available.</span>
        </div>
      </Card>
      {round && (
        <Card>
          <Quiz key={round.id} slug="mixed-quiz" questions={round.items} />
          <ul className="mt-4 space-y-1 text-xs text-muted">
            {round.items.map((q, i) => <li key={i}>Q{i + 1} comes from the lesson: {q.lesson_title}</li>)}
          </ul>
        </Card>
      )}
    </div>
  );
}