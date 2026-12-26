"use client";

import Link from "next/link";
import { api } from "@/lib/api/client";
import { useApi } from "@/lib/hooks/useApi";
import { visualizers } from "@/components/visualizers/registry";
import { Badge, Card, ErrorState, LoadingState } from "@/components/ui/primitives";

const GROUPS: { kind: string; title: string }[] = [
  { kind: "regression", title: "Regression" },
  { kind: "classification", title: "Classification" },
  { kind: "clustering", title: "Clustering" },
  { kind: "projection", title: "Dimensionality reduction" },
];

export function ExplorerIndex() {
  const { state, retry } = useApi((s) => api.explorerAlgorithms(s));
  return (
    <div className="space-y-8">
      <section aria-labelledby="demos">
        <h2 id="demos" className="mb-1 text-lg font-semibold">Step-by-step demonstrations</h2>
        <p className="mb-3 text-sm text-muted">Interactive demos that run in your browser. Illustrative.</p>
        <ul className="grid gap-4 md:grid-cols-2">
          {visualizers.map((v) => (
            <li key={v.id}>
              <Link href={`/visualize/${v.id}`} className="block h-full rounded-xl">
                <Card as="div" className="h-full transition-colors hover:border-accent/60">
                  <div className="flex items-start justify-between gap-3"><h3 className="font-semibold">{v.title}</h3><Badge tone="warn">Illustrative</Badge></div>
                  <p className="mt-2 text-sm text-muted">{v.description}</p>
                </Card>
              </Link>
            </li>
          ))}
        </ul>
      </section>
      <section aria-labelledby="explorers">
        <h2 id="explorers" className="mb-1 text-lg font-semibold">Algorithm explorers</h2>
        <p className="mb-3 text-sm text-muted">Every explorer fits a real scikit-learn model each time you change a control.</p>
        {state.status === "loading" && <LoadingState label="Loading explorers" />}
        {state.status === "error" && <ErrorState message={state.error.message} onRetry={retry} requestId={state.error.requestId} />}
        {state.status === "success" && GROUPS.map((g) => (
          <div key={g.kind} className="mb-6">
            <h3 className="mb-2 text-sm font-semibold uppercase tracking-wide text-muted">{g.title}</h3>
            <ul className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
              {state.data.filter((a) => a.kind === g.kind).map((a) => (
                <li key={a.id}>
                  <Link href={`/visualize/explore/${a.id}`} className="block h-full rounded-xl">
                    <Card as="div" className="h-full !p-4 transition-colors hover:border-accent/60">
                      <div className="flex items-start justify-between gap-2"><h4 className="font-medium">{a.label}</h4><Badge tone="ok">Real model</Badge></div>
                      <p className="mt-1 text-xs text-muted">{a.description}</p>
                    </Card>
                  </Link>
                </li>
              ))}
            </ul>
          </div>
        ))}
      </section>
    </div>
  );
}