"use client";

import Link from "next/link";
import { useState } from "react";
import { ApiError, api } from "@/lib/api/client";
import { Badge, Button, Card, ErrorState } from "@/components/ui/primitives";
import type { Experiment, PredictOut } from "@/types/api";

const METRIC_LABELS: Record<string, { label: string; help: string }> = {
  mae: { label: "MAE", help: "Mean absolute error, in target units. Lower is better." },
  mse: { label: "MSE", help: "Mean squared error. Lower is better." },
  rmse: { label: "RMSE", help: "Root mean squared error, in target units. Lower is better." },
  r2: { label: "R²", help: "Share of variance explained on the test set. Higher is better." },
  train_r2: { label: "Train R²", help: "R² on training data. A large gap to test R² suggests overfitting." },
  accuracy: { label: "Accuracy", help: "Share of correct predictions. Misleading on imbalanced data." },
  precision: { label: "Precision", help: "Of predicted positives, the share that are correct." },
  recall: { label: "Recall", help: "Of actual positives, the share that were found." },
  f1: { label: "F1", help: "Harmonic mean of precision and recall." },
  roc_auc: { label: "ROC-AUC", help: "Ranking quality across all thresholds. 0.5 is chance." },
  train_accuracy: { label: "Train accuracy", help: "Accuracy on training data. A large gap to test accuracy suggests overfitting." },
  silhouette: { label: "Silhouette", help: "Cluster separation from -1 to 1. Higher is better." },
  davies_bouldin: { label: "Davies-Bouldin", help: "Cluster overlap. Lower is better." },
  inertia: { label: "Inertia", help: "Sum of squared distances to centroids. Lower is better." },
};

const COLORS = ["#7a93ff", "#34d399", "#fbbf24", "#f87171", "#a78bfa", "#22d3ee", "#fb923c", "#e879f9"];

const fmt = (v: number | null | undefined) =>
  v === null || v === undefined ? "n/a" : Math.abs(v) >= 1000 ? v.toFixed(1) : v.toFixed(4);

function Scatter({
  points,
  xLabel,
  yLabel,
  diagonal,
  centroids,
}: {
  points: { x: number; y: number; c?: number }[];
  xLabel: string;
  yLabel: string;
  diagonal?: boolean;
  centroids?: { x: number; y: number }[];
}) {
  const W = 420, H = 300, P = 34;
  const all = [...points, ...(centroids ?? [])];
  const xs = all.map((p) => p.x), ys = all.map((p) => p.y);
  let x0 = Math.min(...xs), x1 = Math.max(...xs), y0 = Math.min(...ys), y1 = Math.max(...ys);
  if (diagonal) { x0 = y0 = Math.min(x0, y0); x1 = y1 = Math.max(x1, y1); }
  const padX = (x1 - x0 || 1) * 0.05, padY = (y1 - y0 || 1) * 0.05;
  x0 -= padX; x1 += padX; y0 -= padY; y1 += padY;
  const sx = (v: number) => P + ((v - x0) / (x1 - x0)) * (W - 2 * P);
  const sy = (v: number) => H - P - ((v - y0) / (y1 - y0)) * (H - 2 * P);
  return (
    <svg viewBox={`0 0 ${W} ${H}`} className="w-full max-w-md" role="img" aria-label={`${yLabel} against ${xLabel}`}>
      <rect x={P} y={P / 2} width={W - 2 * P} height={H - P - P / 2} fill="none" stroke="#26324f" />
      {diagonal && <line x1={sx(x0)} y1={sy(y0)} x2={sx(x1)} y2={sy(y1)} stroke="#34d399" strokeDasharray="4 4" />}
      {points.map((p, i) => (
        <circle key={i} cx={sx(p.x)} cy={sy(p.y)} r={3.5} fill={COLORS[(p.c ?? 0) % COLORS.length]} opacity="0.8" />
      ))}
      {centroids?.map((c, i) => (
        <g key={i}>
          <circle cx={sx(c.x)} cy={sy(c.y)} r={9} fill="none" stroke="#e6eaf5" strokeWidth="2" />
          <text x={sx(c.x)} y={sy(c.y) + 4} fontSize="10" fontWeight="700" textAnchor="middle" fill="#e6eaf5">{i + 1}</text>
        </g>
      ))}
      <text x={W / 2} y={H - 6} fill="#a3afcb" fontSize="11" textAnchor="middle">{xLabel}</text>
      <text x={10} y={H / 2} fill="#a3afcb" fontSize="11" transform={`rotate(-90 10 ${H / 2})`} textAnchor="middle">{yLabel}</text>
    </svg>
  );
}

function PredictForm({ exp }: { exp: Experiment }) {
  const [values, setValues] = useState<Record<string, string>>(() =>
    Object.fromEntries(exp.input_schema.map((f) => [f.name, f.default === null ? "" : String(f.default)])),
  );
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<ApiError | null>(null);
  const [result, setResult] = useState<PredictOut | null>(null);

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      setResult((await api.predict(exp.id, values)).data);
    } catch (err) {
      setError(err instanceof ApiError ? err : new ApiError("Prediction failed.", "unknown", null));
    } finally {
      setBusy(false);
    }
  };

  return (
    <Card>
      <h3 className="font-semibold">Make a prediction</h3>
      <p className="mt-1 text-sm text-muted">Enter values for the features. Empty values are filled the same way as during training.</p>
      <form onSubmit={submit} className="mt-3 space-y-3">
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
          {exp.input_schema.map((f) => (
            <label key={f.name} className="block text-sm">
              <span className="text-muted">{f.name}{f.kind === "numeric" && f.min !== null && f.max !== null ? ` (${fmt(f.min)} to ${fmt(f.max)})` : ""}</span>
              {f.kind === "numeric" ? (
                <input type="number" step="any" value={values[f.name]} onChange={(e) => setValues({ ...values, [f.name]: e.target.value })}
                  className="mt-1 w-full rounded-lg border border-line bg-bg px-3 py-2" />
              ) : (
                <select value={values[f.name]} onChange={(e) => setValues({ ...values, [f.name]: e.target.value })}
                  className="mt-1 w-full rounded-lg border border-line bg-bg px-3 py-2">
                  {f.options?.map((o) => <option key={o}>{o}</option>)}
                </select>
              )}
            </label>
          ))}
        </div>
        <button
          type="submit"
          disabled={busy}
          className="inline-flex items-center justify-center rounded-lg bg-accent-strong px-3.5 py-2 text-sm font-medium text-white hover:bg-accent disabled:cursor-not-allowed disabled:opacity-50"
        >
          {busy ? "Predicting…" : "Predict"}
        </button>
      </form>
      {error && <div className="mt-3"><ErrorState message={error.message} requestId={error.requestId} /></div>}
      {result && (
        <div className="mt-4 rounded-lg border border-line bg-surface-2 p-4" aria-live="polite">
          <p className="text-sm text-muted">
            {exp.task === "clustering" ? "Assigned cluster" : exp.task === "regression" ? `Predicted ${exp.target}` : `Predicted ${exp.target}`}
          </p>
          <p className="text-2xl font-semibold">{typeof result.prediction === "number" ? (exp.task === "clustering" ? `Cluster ${result.prediction + 1}` : fmt(result.prediction)) : result.prediction}</p>
          {result.probabilities && (
            <ul className="mt-3 space-y-1 text-sm">
              {Object.entries(result.probabilities).sort((a, b) => b[1] - a[1]).map(([k, p]) => (
                <li key={k} className="flex items-center gap-2">
                  <span className="w-28 shrink-0 truncate">{k}</span>
                  <span className="h-2 flex-1 rounded bg-bg"><span className="block h-2 rounded bg-accent-strong" style={{ width: `${p * 100}%` }} /></span>
                  <span className="w-12 text-right font-mono">{(p * 100).toFixed(1)}%</span>
                </li>
              ))}
            </ul>
          )}
        </div>
      )}
    </Card>
  );
}

function ModelDownload({ exp }: { exp: Experiment }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<ApiError | null>(null);
  const file = `mlverse-model-${exp.id}.joblib`;
  const row = exp.input_schema.map((f) => `    ${JSON.stringify(f.name)}: ${f.kind === "numeric" ? (f.default ?? 0) : JSON.stringify(f.default ?? "")}`).join(",\n");
  const snippet = `import joblib\nimport pandas as pd\n\nmodel = joblib.load("${file}")  # preprocessing + ${exp.algorithm_label}\nrow = pd.DataFrame([{\n${row}\n}])\nprint(model.${exp.task === "clustering" ? "predict" : "predict"}(row))`;
  const download = async () => {
    setBusy(true); setError(null);
    try {
      const blob = await api.downloadModel(exp.id);
      const a = document.createElement("a");
      a.href = URL.createObjectURL(blob);
      a.download = file;
      a.click();
      URL.revokeObjectURL(a.href);
    } catch (e) { setError(e instanceof ApiError ? e : new ApiError("Download failed.", "unknown", null)); } finally { setBusy(false); }
  };
  return (
    <Card>
      <h3 className="font-semibold">Download the trained model</h3>
      <p className="mt-1 text-sm text-muted">A scikit-learn pipeline (preprocessing and model) saved with joblib. Load it only in a trusted environment with a similar scikit-learn version, because joblib files are Python pickles.</p>
      <div className="mt-3"><Button tone="primary" onClick={download} disabled={busy}>{busy ? "Preparing…" : "Download .joblib"}</Button></div>
      {error && <div className="mt-3"><ErrorState message={error.message} /></div>}
      <details className="mt-3"><summary className="cursor-pointer text-sm text-accent">Show Python code to use it</summary>
        <pre className="mt-2 overflow-x-auto rounded-lg bg-bg p-3 text-xs"><code>{snippet}</code></pre></details>
    </Card>
  );
}

export function ExperimentResults({ exp }: { exp: Experiment }) {
  const d = exp.details;
  const download = () => {
    const { input_schema: _schema, ...rest } = exp;
    void _schema;
    const blob = new Blob([JSON.stringify(rest, null, 2)], { type: "application/json" });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = `mlverse-experiment-${exp.id}.json`;
    a.click();
    URL.revokeObjectURL(a.href);
  };
  const metricEntries = Object.entries(exp.metrics);

  return (
    <div className="space-y-4" aria-live="polite">
      <Card>
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <h2 className="text-lg font-semibold">{exp.algorithm_label}</h2>
            <p className="text-sm text-muted">
              {exp.dataset_name} · {exp.task}{exp.target ? ` · target: ${exp.target}` : ""} · {exp.features.length} features
            </p>
            <p className="mt-1 text-sm text-muted">
              {exp.task === "clustering" ? `${exp.n_train} rows clustered` : `${exp.n_train} training rows, ${exp.n_test} test rows`} · seed {exp.seed} · trained in {exp.duration_seconds}s
            </p>
          </div>
          <div className="flex flex-wrap gap-2">
            <Badge tone="ok">Real trained model</Badge>
            <Button onClick={download}>Download JSON</Button>
          </div>
        </div>
        {exp.warnings.length > 0 && (
          <ul className="mt-3 space-y-1 rounded-lg border border-warn/40 bg-warn/10 p-3 text-sm">
            {exp.warnings.map((w) => <li key={w}>⚠ {w}</li>)}
          </ul>
        )}
      </Card>

      <section aria-label="Metrics" className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        {metricEntries.map(([k, v]) => (
          <Card key={k} as="div" className="!p-4">
            <p className="text-xs uppercase tracking-wide text-muted">{METRIC_LABELS[k]?.label ?? k}</p>
            <p className="mt-1 text-2xl font-semibold font-mono">{fmt(v)}</p>
            <p className="mt-1 text-xs text-muted">{METRIC_LABELS[k]?.help}</p>
          </Card>
        ))}
      </section>

      {exp.task === "classification" && (
        <Card>
          <h3 className="font-semibold">Confusion matrix</h3>
          <p className="text-sm text-muted">Rows are actual classes, columns are predicted. Scores use {d.average} averaging.</p>
          <div className="mt-3 overflow-x-auto">
            <table className="text-sm">
              <thead>
                <tr><th className="p-2 text-left text-muted">actual \ predicted</th>
                  {(d.classes as string[]).map((c) => <th key={c} className="p-2 font-medium">{c}</th>)}</tr>
              </thead>
              <tbody>
                {(d.confusion_matrix as number[][]).map((row, i) => {
                  const total = row.reduce((a, b) => a + b, 0) || 1;
                  return (
                    <tr key={i}>
                      <th className="p-2 text-left font-medium">{(d.classes as string[])[i]}</th>
                      {row.map((n, j) => (
                        <td key={j} className="p-2 text-center font-mono"
                          style={{ background: `rgba(122,147,255,${(n / total) * (i === j ? 0.6 : 0.9)})`, outline: i === j ? "2px solid #34d399" : undefined }}>
                          {n}
                        </td>
                      ))}
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
          <p className="mt-2 text-xs text-muted">Correct predictions are on the diagonal and outlined in green.</p>
        </Card>
      )}

      {exp.task === "regression" && d.predictions && (
        <Card>
          <h3 className="font-semibold">Actual vs predicted (test set sample)</h3>
          <p className="text-sm text-muted">Points on the dashed line are perfect predictions.</p>
          <div className="mt-3 grid gap-4 md:grid-cols-2">
            <Scatter diagonal xLabel="Actual" yLabel="Predicted"
              points={(d.predictions as { actual: number; predicted: number }[]).map((p) => ({ x: p.actual, y: p.predicted }))} />
            <div className="max-h-72 overflow-auto">
              <table className="w-full text-sm">
                <thead><tr className="text-left text-muted"><th className="p-1">Actual</th><th className="p-1">Predicted</th></tr></thead>
                <tbody>
                  {(d.predictions as { actual: number; predicted: number }[]).map((p, i) => (
                    <tr key={i}><td className="p-1 font-mono">{fmt(p.actual)}</td><td className="p-1 font-mono">{fmt(p.predicted)}</td></tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </Card>
      )}

      {exp.task === "clustering" && (
        <Card>
          <h3 className="font-semibold">Clusters (projected to 2 dimensions with PCA)</h3>
          <p className="text-sm text-muted">
            The projection keeps {(((d.explained_variance as number[]).reduce((a, b) => a + b, 0)) * 100).toFixed(0)}% of the variance.
            Cluster sizes: {Object.entries(d.cluster_sizes as Record<string, number>).map(([k, v]) => `${Number(k) + 1}: ${v}`).join(", ")}.
          </p>
          <div className="mt-3">
            <Scatter xLabel="Component 1" yLabel="Component 2"
              points={(d.points as { x: number; y: number; cluster: number }[]).map((p) => ({ x: p.x, y: p.y, c: p.cluster }))}
              centroids={d.centroids as { x: number; y: number }[]} />
          </div>
        </Card>
      )}

      {d.importances && (
        <Card>
          <h3 className="font-semibold">{d.importances.kind === "importance" ? "Feature importance" : `Feature ${d.importances.kind}s`}</h3>
          <ul className="mt-3 space-y-1.5 text-sm">
            {(d.importances.items as { name: string; value: number }[]).map((it) => {
              const max = Math.max(...(d.importances.items as { value: number }[]).map((x) => Math.abs(x.value))) || 1;
              return (
                <li key={it.name} className="flex items-center gap-2">
                  <span className="w-40 shrink-0 truncate" title={it.name}>{it.name}</span>
                  <span className="h-2.5 flex-1 rounded bg-bg">
                    <span className={`block h-2.5 rounded ${it.value < 0 ? "bg-danger" : "bg-accent-strong"}`} style={{ width: `${(Math.abs(it.value) / max) * 100}%` }} />
                  </span>
                  <span className="w-20 text-right font-mono">{it.value.toFixed(3)}</span>
                </li>
              );
            })}
          </ul>
          {d.importances.kind === "coefficient" && <p className="mt-2 text-xs text-muted">Red bars are negative coefficients. Features were scaled, so sizes are comparable only if scaling was on.</p>}
        </Card>
      )}

      <PredictForm key={exp.id} exp={exp} />
      <ModelDownload key={`dl-${exp.id}`} exp={exp} />

      <p className="text-sm text-muted">
        Train another model on the same dataset, then <Link href="/compare" className="text-accent underline underline-offset-2">compare the results</Link>.
      </p>
    </div>
  );
}