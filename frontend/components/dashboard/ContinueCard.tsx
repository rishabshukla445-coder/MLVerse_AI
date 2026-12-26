"use client";

import { useProgress } from "@/lib/progress";
import { ButtonLink, Card, EmptyState } from "@/components/ui/primitives";

export function ContinueCard() {
  const { last, completed } = useProgress();
  return (
    <Card className="lg:col-span-3">
      <h2 className="text-sm font-semibold uppercase tracking-wide text-muted">Continue learning</h2>
      <div className="mt-3">
        {last ? (
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <p className="text-lg font-semibold">{last.title}</p>
              <p className="text-sm text-muted">{completed.length} lessons completed so far</p>
            </div>
            <ButtonLink href={`/learn/${last.section}/${last.slug}`}>Resume lesson</ButtonLink>
          </div>
        ) : (
          <EmptyState
            title="No lessons opened yet"
            description="Start with the machine learning foundations. Your last opened lesson will appear here."
            action={<ButtonLink href="/learn/machine-learning/simple-linear-regression">Start with Linear Regression</ButtonLink>}
          />
        )}
      </div>
    </Card>
  );
}