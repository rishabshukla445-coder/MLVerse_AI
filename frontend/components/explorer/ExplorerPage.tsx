"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { api } from "@/lib/api/client";
import { useApi } from "@/lib/hooks/useApi";
import { ErrorState, LoadingState, PageHeader } from "@/components/ui/primitives";
import { ExplorerPanel } from "./ExplorerPanel";

export function ExplorerPage() {
  const { id } = useParams<{ id: string }>();
  const { state, retry } = useApi((s) => api.explorerAlgorithms(s));
  if (state.status === "loading") return <LoadingState label="Loading" />;
  if (state.status === "error") return <ErrorState message={state.error.message} onRetry={retry} requestId={state.error.requestId} />;
  const spec = state.data.find((a) => a.id === id);
  if (!spec) return <ErrorState message="This explorer does not exist." />;
  return (
    <>
      <nav aria-label="Breadcrumb" className="mb-3 text-sm text-muted">
        <Link href="/visualize" className="hover:text-fg">Visualize</Link> / <span className="text-fg">{spec.label}</span>
      </nav>
      <PageHeader title={spec.label} description={`${spec.description} Change the controls and the model is refitted instantly.`} />
      <ExplorerPanel id={id} />
    </>
  );
}