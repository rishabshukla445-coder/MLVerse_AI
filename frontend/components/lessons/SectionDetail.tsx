"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { api } from "@/lib/api/client";
import { useApi } from "@/lib/hooks/useApi";
import {
  Badge,
  Card,
  EmptyState,
  ErrorState,
  LoadingState,
  PageHeader,
} from "@/components/ui/primitives";
import type { Difficulty } from "@/types/api";

const difficultyTone: Record<Difficulty, "ok" | "warn" | "danger"> = {
  beginner: "ok",
  intermediate: "warn",
  advanced: "danger",
};

export function SectionDetail() {
  const params = useParams<{ section: string }>();
  const { state, retry } = useApi((signal) => api.syllabus(signal));

  if (state.status === "loading") return <LoadingState label="Loading section" />;
  if (state.status === "error")
    return (
      <ErrorState
        message={state.error.message}
        requestId={state.error.requestId}
        onRetry={retry}
      />
    );

  const section = state.data.sections.find((s) => s.slug === params.section);
  if (!section)
    return (
      <EmptyState
        title="Section not found"
        description="This learning section does not exist."
        action={
          <Link href="/learn" className="text-sm text-accent underline underline-offset-2">
            Back to Learn
          </Link>
        }
      />
    );

  return (
    <>
      <nav aria-label="Breadcrumb" className="mb-3 text-sm text-muted">
        <Link href="/learn" className="hover:text-fg">
          Learn
        </Link>{" "}
        / <span className="text-fg">{section.title}</span>
      </nav>
      <PageHeader
        title={section.title}
        description={`${section.description} ${section.module_count} modules, ${section.lesson_count} topics.`}
      />
      <div className="grid gap-4 md:grid-cols-2">
        {section.modules.map((m) => (
          <Card key={m.slug} as="article">
            <div className="flex items-start justify-between gap-3">
              <h2 className="font-semibold">{m.title}</h2>
              <Badge tone={difficultyTone[m.difficulty]}>{m.difficulty}</Badge>
            </div>
            <ul className="mt-3 space-y-1.5 text-sm">
              {m.lessons.map((l) => (
                <li key={l.slug} className="flex items-center justify-between gap-3">
                  <Link
                    href={`/learn/${section.slug}/${l.slug}`}
                    className="text-fg underline-offset-2 hover:text-accent hover:underline"
                  >
                    {l.title}
                  </Link>
                  {l.status === "published" ? (
                    <Badge tone="ok">Available</Badge>
                  ) : (
                    <Badge>In progress</Badge>
                  )}
                </li>
              ))}
            </ul>
          </Card>
        ))}
      </div>
    </>
  );
}
