"use client";

import Link from "next/link";
import { useState } from "react";
import { ApiError, api } from "@/lib/api/client";
import { useApi } from "@/lib/hooks/useApi";
import { Badge, Button, ButtonLink, Card, EmptyState, ErrorState, LoadingState } from "@/components/ui/primitives";
import type { CompareOut } from "@/types/api";

const LABEL: Record<string, string> = {
  mae: "MAE", rmse: "RMSE", r2: "R²", accuracy: "Accuracy", precision: "Precision", recall: "Recall",
  f1: "F1", roc_auc: "ROC-AUC", silhouette: "Silhouette", davies_bouldin: "Davies-Bouldin", inertia: "Inertia",
};

export function CompareView() {
  const { state, retry, refresh, refreshing } = useApi((s) => api.experiments(s));
  const [refreshNote, setRefreshNote] = useState<string | null>(null);
  const [deleting, setDeleting] = useState(false);
  const [selected, setSelected] = useState<string[]>([]);
  const [result, setResult] = useState<CompareOut | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<ApiError | null>(null);

  if (state.status === "loading") return <LoadingState label="Loading experiments" />;
  if (state.status === "error") return <ErrorState message={state.error.message} requestId={state.error.requestId} onRetry={retry} />;

  const exps = state.data;
  if (exps.length === 0)
    return (
      <EmptyState
        title="No experiments yet"
        description="Train at least two models on the same dataset and target in the Practice Lab, then compare them here. Experiments stay available for a limited time after you train them."
        action={<ButtonLink href="/practice-lab">Open Practice Lab</ButtonLink>}
      />
    );

  const toggle = (id: string) => {
    setResult(null);
    setSelected((s) => (s.includes(id) ? s.filter((x) => x !== id) : [...s, id]));
  };

  const onRefresh = async () => {
    setRefreshNote(null);
    try {
      const list = await refresh();
      const ids = new Set(list.map((e) => e.id));
      const kept = selected.filter((id) => ids.has(id));
      if (kept.length !== selected.length) {
        setSelected(kept);
        setResult(null);
      }
      const n = list.length;
      setRefreshNote(`List updated at ${new Date().toLocaleTimeString()}: ${n} experiment${n === 1 ? "" : "s"}.`);
    } catch (e) {
      setRefreshNote(e instanceof ApiError ? e.message : "Could not refresh the list. Try again.");
    }
  };

  const remove = async (ids: string[]) => {
    const n = ids.length;
    if (!window.confirm(`Delete ${n} experiment${n === 1 ? "" : "s"}? This cannot be undone.`)) return;
    setDeleting(true);
    setRefreshNote(null);
    try {
      await api.deleteExperiments(ids);
      setSelected((s) => s.filter((id) => !ids.includes(id)));
      setResult(null);
      await refresh();
      setRefreshNote(`Deleted ${n} experiment${n === 1 ? "" : "s"}.`);
    } catch (e) {
      setRefreshNote(e instanceof ApiError ? e.message : "Could not delete. Try again.");
    } finally {
      setDeleting(false);
    }
  };

  const run = async () => {
    setBusy(true); setError(null);
    try { setResult((await api.compare(selected)).data); }
    catch (e) { setError(e instanceof ApiError ? e : new ApiError("Comparison failed.", "unknown", null)); }
    finally { setBusy(false); }
  };

  return (
    <div className="space-y-6">
      <Card>
        <h2 className="text-lg font-semibold">Your experiments</h2>
        <p className="mt-1 text-sm text-muted">Select two or more to compare. Only experiments on the same dataset, target, features and split can be compared fairly. Your experiments are private to you.</p>
        <div className="mt-3 overflow-x-auto">
          <table className="w-full text-sm">
            <thead><tr className="border-b border-line text-left text-muted">
              <th className="p-2"><span className="sr-only">Select</span></th><th className="p-2">Model</th><th className="p-2">Dataset</th><th className="p-2">Task</th><th className="p-2">Target</th><th className="p-2">Key result</th><th className="p-2">Trained</th><th className="p-2"><span className="sr-only">Delete</span></th>
            </tr></thead>
            <tbody>
              {exps.map((e) => {
                const key = e.task === "regression" ? ["r2", "R²"] : e.task === "classification" ? ["accuracy", "Accuracy"] : ["silhouette", "Silhouette"];
                const v = e.metrics[key[0]];
                return (
                  <tr key={e.id} className="border-b border-line/50">
                    <td className="p-2"><input type="checkbox" aria-label={`Select ${e.algorithm_label} ${e.id}`} className="accent-accent" checked={selected.includes(e.id)} onChange={() => toggle(e.id)} /></td>
                    <td className="p-2 font-medium">{e.algorithm_label}</td>
                    <td className="p-2">{e.dataset_name}</td>
                    <td className="p-2"><Badge>{e.task}</Badge></td>
                    <td className="p-2">{e.target ?? "–"}</td>
                    <td className="p-2 font-mono">{key[1]} {v === null || v === undefined ? "n/a" : v.toFixed(4)}</td>
                    <td className="p-2 text-xs text-muted">{new Date(e.created_at).toLocaleTimeString()}</td>
                    <td className="p-2 text-right">
                      <button
                        type="button"
                        onClick={() => remove([e.id])}
                        disabled={deleting}
                        aria-label={`Delete ${e.algorithm_label} experiment`}
                        title="Delete experiment"
                        className="rounded-md p-1.5 text-muted hover:bg-danger/10 hover:text-danger disabled:opacity-50"
                      >
                        <svg aria-hidden="true" viewBox="0 0 24 24" className="h-4 w-4" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                          <path d="M4 7h16M10 11v6M14 11v6M6 7l1 13h10l1-13M9 7V4h6v3" />
                        </svg>
                      </button>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
        <div className="mt-4 flex flex-wrap items-center gap-3">
          <Button tone="primary" onClick={run} disabled={selected.length < 2 || busy}>
            {busy ? "Comparing…" : `Compare ${selected.length} experiment${selected.length === 1 ? "" : "s"}`}
          </Button>
          <Button onClick={onRefresh} disabled={refreshing}>{refreshing ? "Refreshing…" : "Refresh list"}</Button>
          {selected.length > 0 && (
            <Button onClick={() => remove(selected)} disabled={deleting}>
              {deleting ? "Deleting…" : `Delete selected (${selected.length})`}
            </Button>
          )}
        </div>
        <div className="mt-3 space-y-2 text-sm" aria-live="polite">
          {exps.length < 2 ? (
            <p className="rounded-lg border border-accent/40 bg-accent-strong/10 p-3">
              You have 1 experiment. Comparing needs at least two, so train another model on the same
              dataset and target (for example a different algorithm), then come back.{" "}
              <Link href="/practice-lab" className="font-medium text-accent underline underline-offset-2">Train another model</Link>
            </p>
          ) : (
            selected.length < 2 && (
              <p className="text-muted">
                {selected.length === 0 ? "Tick at least two experiments to compare." : "Tick one more experiment to compare."}
              </p>
            )
          )}
          {refreshNote && <p className="text-muted">{refreshNote}</p>}
        </div>
        {error && <div className="mt-3"><ErrorState message={error.message} requestId={error.requestId} /></div>}
      </Card>

      {result && (
        <Card>
          <h2 className="text-lg font-semibold">Comparison</h2>
          {!result.compatible && (
            <div role="alert" className="mt-3 rounded-lg border border-warn/40 bg-warn/10 p-3 text-sm">
              <p className="font-medium">These experiments cannot be compared fairly:</p>
              <ul className="mt-1 list-disc pl-5">{result.problems.map((p) => <li key={p}>{p}</li>)}</ul>
              <p className="mt-2 text-muted">Train the models again on the same dataset, target, features, split ratio and seed.</p>
            </div>
          )}
          <div className="mt-3 overflow-x-auto">
            <table className="w-full text-sm">
              <caption className="sr-only">Metric comparison</caption>
              <thead><tr className="border-b border-line text-left">
                <th className="p-2">Model</th>
                {Object.keys(result.metric_directions).map((m) => (
                  <th key={m} className="p-2">{LABEL[m] ?? m}<span className="block text-xs font-normal text-muted">{result.metric_directions[m]} is better</span></th>
                ))}
                <th className="p-2">Time</th>
              </tr></thead>
              <tbody>
                {result.rows.map((r) => (
                  <tr key={r.id} className="border-b border-line/50">
                    <td className="p-2 font-medium">{r.algorithm_label}<span className="block text-xs font-normal text-muted">{Object.entries(r.params).map(([k, v]) => `${k}=${v}`).join(", ") || "default"}</span></td>
                    {Object.keys(result.metric_directions).map((m) => {
                      const best = result.best[m] === r.id;
                      const v = r.metrics[m];
                      return (
                        <td key={m} className={`p-2 font-mono ${best ? "font-semibold text-ok" : ""}`}>
                          {v === null || v === undefined ? "n/a" : v.toFixed(4)}{best && <span aria-label="best"> ★</span>}
                        </td>
                      );
                    })}
                    <td className="p-2 font-mono">{r.duration_seconds}s</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {result.compatible && <p className="mt-3 text-xs text-muted">★ marks the best value for each metric on the same test split. Differences on small datasets may not be significant.</p>}
        </Card>
      )}
    </div>
  );
}