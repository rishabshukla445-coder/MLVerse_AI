"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect } from "react";
import { api } from "@/lib/api/client";
import { useApi } from "@/lib/hooks/useApi";
import { markOpened, setCompleted, useProgress } from "@/lib/progress";
import { Math } from "@/components/ui/Math";
import { ExplorerPanel } from "@/components/explorer/ExplorerPanel";
import { Quiz } from "@/components/quiz/Quiz";
import {
  Badge,
  Button,
  ButtonLink,
  Card,
  ErrorState,
  LoadingState,
} from "@/components/ui/primitives";
import type { Difficulty, LessonDetail } from "@/types/api";

const tone: Record<Difficulty, "ok" | "warn" | "danger"> = {
  beginner: "ok",
  intermediate: "warn",
  advanced: "danger",
};

function Bullets({ title, items }: { title: string; items: string[] }) {
  if (items.length === 0) return null;
  return (
    <Card as="article">
      <h2 className="font-semibold">{title}</h2>
      <ul className="mt-2 list-disc space-y-1.5 pl-5 text-sm">
        {items.map((i) => (
          <li key={i}>{i}</li>
        ))}
      </ul>
    </Card>
  );
}

function Block({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <Card as="article">
      <h2 className="font-semibold">{title}</h2>
      <div className="mt-2 space-y-2 text-sm leading-relaxed">{children}</div>
    </Card>
  );
}

function Lesson({ lesson }: { lesson: LessonDetail }) {
  const progress = useProgress();
  const done = progress.completed.includes(lesson.slug);
  const c = lesson.content;

  useEffect(() => {
    markOpened({ slug: lesson.slug, title: lesson.title, section: lesson.section_slug });
  }, [lesson.slug, lesson.title, lesson.section_slug]);

  return (
    <>
      <nav aria-label="Breadcrumb" className="mb-3 text-sm text-muted">
        <Link href="/learn" className="hover:text-fg">Learn</Link> /{" "}
        <Link href={`/learn/${lesson.section_slug}`} className="hover:text-fg">
          {lesson.section_title}
        </Link>{" "}
        / <span className="text-fg">{lesson.title}</span>
      </nav>

      <header className="mb-6 flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">{lesson.title}</h1>
          <div className="mt-2 flex flex-wrap gap-2">
            <Badge tone={tone[lesson.difficulty]}>{lesson.difficulty}</Badge>
            <Badge>{lesson.module_title}</Badge>
            <Badge>{lesson.estimated_minutes} min</Badge>
          </div>
        </div>
        {c && (
          <Button
            tone={done ? "secondary" : "primary"}
            onClick={() => setCompleted(lesson.slug, !done)}
          >
            {done ? "Completed ✓ (undo)" : "Mark as complete"}
          </Button>
        )}
      </header>

      {!c ? (
        <Card>
          <h2 className="font-semibold">This lesson is being written</h2>
          <p className="mt-2 text-sm text-muted">
            The full lesson for {lesson.title} is not published yet. You can ask the AI Tutor about
            it now, or start with a published lesson.
          </p>
          <div className="mt-4 flex flex-wrap gap-3">
            <ButtonLink href={`/tutor?topic=${encodeURIComponent(lesson.title)}`}>
              Ask the AI Tutor about this
            </ButtonLink>
            <ButtonLink href={`/learn/${lesson.section_slug}`} tone="secondary">
              Back to {lesson.section_title}
            </ButtonLink>
          </div>
        </Card>
      ) : (
        <div className="space-y-4">
          <Card>
            <p className="text-base leading-relaxed">{c.summary}</p>
            <div className="mt-4 flex flex-wrap gap-3">
              {c.visualizer && (
                <ButtonLink href={`/visualize/${c.visualizer}`}>Open the interactive visualizer</ButtonLink>
              )}
              <ButtonLink href="/practice-lab" tone="secondary">Try it in the Practice Lab</ButtonLink>
              <ButtonLink href={`/tutor?topic=${encodeURIComponent(lesson.title)}`} tone="secondary">
                Ask the AI Tutor
              </ButtonLink>
            </div>
          </Card>

          {c.ai_generated && (
            <div role="note" className="rounded-lg border border-warn/40 bg-warn/10 p-3 text-sm">
              <b>AI-drafted lesson.</b> This lesson was drafted by an AI model and checked for structure, not line by line by an expert. Verify important details, and use the Practice Lab and explorer to test the ideas yourself.
            </div>
          )}
          <Block title="Why it matters"><p>{c.why}</p></Block>
          <Block title="Intuition"><p>{c.intuition}</p></Block>

          {c.math.length > 0 && (
            <Card as="article">
              <h2 className="font-semibold">The mathematics</h2>
              <div className="mt-3 space-y-5">
                {c.math.map((m) => (
                  <div key={m.title}>
                    <h3 className="text-sm font-medium text-accent">{m.title}</h3>
                    <Math latex={m.latex} block />
                    <p className="text-sm text-muted">{m.explanation}</p>
                  </div>
                ))}
              </div>
            </Card>
          )}

          {c.explorer && (
            <Card as="article">
              <h2 className="font-semibold">See it work</h2>
              <p className="mb-3 mt-1 text-sm text-muted">A real model fitted on a toy dataset. Change the controls to see how the result responds.</p>
              <ExplorerPanel id={c.explorer} compact />
            </Card>
          )}

          {c.steps.length > 0 && (
            <Card as="article">
              <h2 className="font-semibold">How it works, step by step</h2>
              <ol className="mt-2 list-decimal space-y-1.5 pl-5 text-sm">
                {c.steps.map((s) => (
                  <li key={s}>{s}</li>
                ))}
              </ol>
            </Card>
          )}

          {c.example && <Block title="Worked example"><p>{c.example}</p></Block>}

          {c.code && (
            <Card as="article">
              <h2 className="font-semibold">Python example</h2>
              <pre className="mt-2 overflow-x-auto rounded-lg bg-bg p-4 text-xs leading-relaxed">
                <code>{c.code}</code>
              </pre>
            </Card>
          )}

          <div className="grid gap-4 md:grid-cols-2">
            <Bullets title="Assumptions" items={c.assumptions} />
            <Bullets title="Real-world use cases" items={c.use_cases} />
            <Bullets title="Advantages" items={c.advantages} />
            <Bullets title="Limitations" items={c.limitations} />
          </div>
          <Bullets title="Common mistakes" items={c.mistakes} />

          {c.quiz.length > 0 && (
            <Card as="article">
              <h2 className="font-semibold">Check your understanding</h2>
              <p className="mb-3 mt-1 text-sm text-muted">{c.quiz.length} multiple-choice questions.</p>
              <Quiz slug={lesson.slug} questions={c.quiz} />
            </Card>
          )}

          {c.interview.length > 0 && (
            <Card as="article">
              <h2 className="font-semibold">Interview questions</h2>
              <div className="mt-3 space-y-2">
                {c.interview.map((q) => (
                  <details key={q.q} className="rounded-lg border border-line bg-surface-2 p-3">
                    <summary className="cursor-pointer text-sm font-medium">
                      <Badge tone={tone[q.level]}>{q.level}</Badge> <span className="ml-2">{q.q}</span>
                    </summary>
                    <p className="mt-2 text-sm text-muted">{q.a}</p>
                  </details>
                ))}
              </div>
            </Card>
          )}
        </div>
      )}
    </>
  );
}

function LessonLoader({ slug }: { slug: string }) {
  const { state, retry } = useApi((signal) => api.lesson(slug, signal));
  if (state.status === "loading") return <LoadingState label="Loading lesson" />;
  if (state.status === "error")
    return (
      <ErrorState
        message={
          state.error.status === 404 ? "This lesson does not exist." : state.error.message
        }
        requestId={state.error.requestId}
        onRetry={state.error.status === 404 ? undefined : retry}
      />
    );
  return <Lesson lesson={state.data} />;
}

export function LessonView() {
  const params = useParams<{ lesson: string }>();
  return <LessonLoader key={params.lesson} slug={params.lesson} />;
}