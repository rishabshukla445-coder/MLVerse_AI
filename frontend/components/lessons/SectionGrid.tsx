"use client";

import Link from "next/link";
import { api } from "@/lib/api/client";
import { useApi } from "@/lib/hooks/useApi";
import { Badge, Card, EmptyState, ErrorState, LoadingState } from "@/components/ui/primitives";

export function SectionGrid({ compact = false }: { compact?: boolean }) {
  const { state, retry } = useApi((signal) => api.syllabus(signal));

  if (state.status === "loading") return <LoadingState label="Loading syllabus" />;
  if (state.status === "error")
    return (
      <ErrorState
        message={state.error.message}
        requestId={state.error.requestId}
        onRetry={retry}
      />
    );
  const { sections } = state.data;
  if (sections.length === 0)
    return (
      <EmptyState
        title="No topics yet"
        description="The topics are not available right now. Please try again later."
      />
    );

  return (
    <ul className={`grid gap-4 ${compact ? "sm:grid-cols-2 xl:grid-cols-3" : "md:grid-cols-2"}`}>
      {sections.map((s) => (
        <li key={s.slug}>
          <Link
            href={`/learn/${s.slug}`}
            className="block h-full rounded-xl focus-visible:outline-offset-4"
          >
            <Card as="div" className="h-full transition-colors hover:border-accent/60">
              <h3 className="text-base font-semibold">{s.title}</h3>
              <p className="mt-1 text-sm text-muted">{s.description}</p>
              <div className="mt-4 flex flex-wrap gap-2">
                <Badge tone="accent">{s.module_count} modules</Badge>
                <Badge>{s.lesson_count} topics</Badge>
              </div>
            </Card>
          </Link>
        </li>
      ))}
    </ul>
  );
}
