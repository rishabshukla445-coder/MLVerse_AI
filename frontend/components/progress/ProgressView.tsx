"use client";

import Link from "next/link";
import { api } from "@/lib/api/client";
import { useApi } from "@/lib/hooks/useApi";
import { resetProgress, useProgress } from "@/lib/progress";
import { Badge, Button, ButtonLink, Card, EmptyState, ErrorState, LoadingState } from "@/components/ui/primitives";

export function ProgressView() {
  const { state, retry } = useApi((s) => api.syllabus(s));
  const progress = useProgress();

  if (state.status === "loading") return <LoadingState label="Loading progress" />;
  if (state.status === "error") return <ErrorState message={state.error.message} requestId={state.error.requestId} onRetry={retry} />;

  const done = new Set(progress.completed);
  const published = state.data.sections.flatMap((s) => s.modules.flatMap((m) => m.lessons.filter((l) => l.status === "published").map((l) => ({ ...l, section: s.slug }))));
  const completedCount = published.filter((l) => done.has(l.slug)).length;

  return (
    <div className="space-y-4">
      <Card>
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <p className="text-3xl font-semibold">{completedCount}<span className="text-lg text-muted"> / {published.length}</span></p>
            <p className="text-sm text-muted">published lessons completed</p>
          </div>
          <Badge tone="accent">Saved in this browser</Badge>
        </div>
        <div className="mt-3 h-2 rounded bg-bg" role="progressbar" aria-valuemin={0} aria-valuemax={published.length} aria-valuenow={completedCount} aria-label="Lessons completed">
          <div className="h-2 rounded bg-accent-strong" style={{ width: `${published.length ? (completedCount / published.length) * 100 : 0}%` }} />
        </div>
      </Card>

      {completedCount === 0 && (
        <EmptyState title="No lessons completed yet" description="Open a lesson and choose Mark as complete. Your progress is stored in this browser until accounts are available."
          action={<ButtonLink href="/learn/machine-learning">Start learning</ButtonLink>} />
      )}

      <div className="grid gap-4 md:grid-cols-2">
        {state.data.sections.map((s) => {
          const lessons = s.modules.flatMap((m) => m.lessons).filter((l) => l.status === "published");
          const n = lessons.filter((l) => done.has(l.slug)).length;
          return (
            <Card key={s.slug} as="article">
              <div className="flex items-center justify-between gap-2">
                <h2 className="font-semibold"><Link href={`/learn/${s.slug}`} className="hover:text-accent">{s.title}</Link></h2>
                <Badge>{s.lesson_count} topics</Badge>
              </div>
              <p className="mt-1 text-sm text-muted">{lessons.length === 0 ? "No published lessons yet." : `${n} of ${lessons.length} published lessons completed`}</p>
              {lessons.length > 0 && (
                <ul className="mt-3 space-y-1 text-sm">
                  {lessons.map((l) => (
                    <li key={l.slug} className="flex items-center justify-between gap-2">
                      <Link href={`/learn/${s.slug}/${l.slug}`} className="hover:text-accent">{l.title}</Link>
                      {done.has(l.slug) ? <Badge tone="ok">Completed</Badge> : <Badge>Not started</Badge>}
                    </li>
                  ))}
                </ul>
              )}
            </Card>
          );
        })}
      </div>
      {completedCount > 0 && <Button onClick={() => { if (window.confirm("Reset all progress saved in this browser?")) resetProgress(); }}>Reset progress</Button>}
    </div>
  );
}