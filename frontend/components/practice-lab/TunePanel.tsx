"use client";

import { useState } from "react";
import { ApiError, api } from "@/lib/api/client";
import { Badge, Button, Card, ErrorState } from "@/components/ui/primitives";
import type { Experiment, ExperimentRequest, SearchOut } from "@/types/api";

export function TunePanel({ request, onResult }: { request: ExperimentRequest | null; onResult: (e: Experiment) => void }) {
  const [method, setMethod] = useState<"random" | "grid">("random");
  const [nIter, setNIter] = useState(12);
  const [cv, setCv] = useState(3);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<ApiError | null>(null);
  const [out, setOut] = useState<SearchOut | null>(null);

  const run = async () => {
    if (!request) return;
    setBusy(true); setError(null); setOut(null);
    try {
      const res = (await api.search({ ...request, method, n_iter: nIter, cv })).data;
      setOut(res);
      onResult(res.experiment);
    } catch (e) {
      setError(e instanceof ApiError ? e : new ApiError("The search failed.", "unknown", null));
    } finally { setBusy(false); }
  };

  const cls = "mt-1 rounded-lg border border-line bg-bg px-3 py-2 text-sm";
  const fmt = (v: number | null) => (v === null ? "n/a" : v.toFixed(4));

  return (
    <Card>
      <h2 className="text-lg font-semibold">Tune hyperparameters</h2>
      <p className="mt-1 text-sm text-muted">
        Try preset parameter combinations with cross-validation on the training split, then train the best one. The test split is never used to choose parameters.
      </p>
      <div className="mt-3 flex flex-wrap items-end gap-4">
        <label className="text-sm"><span className="block text-muted">Method</span>
          <select className={cls} value={method} onChange={(e) => setMethod(e.target.value as typeof method)}>
            <option value="random">Random search</option><option value="grid">Grid search (all combinations)</option>
          </select></label>
        {method === "random" && (
          <label className="text-sm"><span className="block text-muted">Combinations to try</span>
            <input className={`${cls} w-24`} type="number" min={2} max={30} value={nIter} onChange={(e) => setNIter(Math.min(30, Math.max(2, Number(e.target.value) || 2)))} /></label>
        )}
        <label className="text-sm"><span className="block text-muted">CV folds</span>
          <select className={cls} value={cv} onChange={(e) => setCv(Number(e.target.value))}>{[2, 3, 4, 5].map((n) => <option key={n}>{n}</option>)}</select></label>
        <Button tone="primary" onClick={run} disabled={!request || busy}>{busy ? "Searching…" : "Search best parameters"}</Button>
      </div>
      {busy && <p role="status" className="mt-3 text-sm text-muted">Running cross-validation. This can take a minute for larger models.</p>}
      {error && <div className="mt-3"><ErrorState message={error.message} requestId={error.requestId} /></div>}
      {out && (
        <div className="mt-4" aria-live="polite">
          <p className="text-sm">
            <Badge tone="ok">Best</Badge>{" "}
            {Object.entries(out.best_params).map(([k, v]) => `${k} = ${v}`).join(", ")} · {out.metric} {fmt(out.candidates[0].mean_score)}
            {out.default_score !== null && <span className="text-muted"> (your previous settings: {fmt(out.default_score)})</span>}
          </p>
          <div className="mt-3 overflow-x-auto">
            <table className="w-full text-sm">
              <caption className="sr-only">Search candidates ranked by cross-validated {out.metric}</caption>
              <thead><tr className="border-b border-line text-left text-muted"><th className="p-2">Rank</th><th className="p-2">Parameters</th><th className="p-2">{out.metric} ({out.direction} is better)</th><th className="p-2">± std</th></tr></thead>
              <tbody>
                {out.candidates.map((c) => (
                  <tr key={c.rank} className={`border-b border-line/50 ${c.rank === 1 ? "bg-ok/10" : ""}`}>
                    <td className="p-2">{c.rank}{c.rank === 1 && " ★"}</td>
                    <td className="p-2 font-mono text-xs">{Object.entries(c.params).map(([k, v]) => `${k}=${v}`).join(", ")}</td>
                    <td className="p-2 font-mono">{fmt(c.mean_score)}</td><td className="p-2 font-mono">{fmt(c.std_score)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <ul className="mt-2 list-disc pl-5 text-xs text-muted">
            <li>{out.n_candidates} combinations evaluated with {out.cv}-fold cross-validation.</li>
            {out.notes.map((n) => <li key={n}>{n}</li>)}
            <li>A model with the best parameters was trained and is shown in the results below.</li>
          </ul>
        </div>
      )}
    </Card>
  );
}