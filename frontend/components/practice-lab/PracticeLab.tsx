"use client";

import { useMemo, useRef, useState } from "react";
import { ApiError, api } from "@/lib/api/client";
import { useApi } from "@/lib/hooks/useApi";
import { Badge, Button, Card, ErrorState, LoadingState } from "@/components/ui/primitives";
import type { AlgorithmInfo, DatasetSummary, Experiment, ExperimentRequest, SampleInfo, Task } from "@/types/api";
import { ExperimentResults } from "./ExperimentResults";
import { TunePanel } from "./TunePanel";

const TASKS: { id: Task; label: string; help: string }[] = [
  { id: "regression", label: "Regression", help: "Predict a number" },
  { id: "classification", label: "Classification", help: "Predict a category" },
  { id: "clustering", label: "Clustering", help: "Find groups, no target" },
];

interface Config {
  task: Task;
  algorithm: string;
  target: string;
  features: string[];
  params: Record<string, string>;
  testPct: number;
  seed: number;
  missing: "mean" | "median" | "drop";
  scale: boolean;
}

const inputCls = "mt-1 w-full rounded-lg border border-line bg-bg px-3 py-2 text-sm";

function toError(e: unknown): ApiError {
  return e instanceof ApiError ? e : new ApiError("Something went wrong.", "unknown", null);
}

function defaultsFor(algo: AlgorithmInfo | undefined): Record<string, string> {
  return Object.fromEntries((algo?.params ?? []).map((p) => [p.name, String(p.default)]));
}

export function PracticeLab() {
  const samples = useApi((s) => api.samples(s));
  const algos = useApi((s) => api.algorithms(s));

  const [dataset, setDataset] = useState<DatasetSummary | null>(null);
  const [loadingDs, setLoadingDs] = useState(false);
  const [dsError, setDsError] = useState<ApiError | null>(null);
  const [cfg, setCfg] = useState<Config | null>(null);
  const [training, setTraining] = useState(false);
  const [trainError, setTrainError] = useState<ApiError | null>(null);
  const [result, setResult] = useState<Experiment | null>(null);
  const fileRef = useRef<HTMLInputElement>(null);
  const resultRef = useRef<HTMLDivElement>(null);

  const allAlgos = useMemo(() => (algos.state.status === "success" ? algos.state.data : []), [algos.state]);
  const forTask = (t: Task) => allAlgos.filter((a) => a.task === t);

  const initConfig = (ds: DatasetSummary) => {
    const task: Task = ds.suggested_task ?? "regression";
    const lastCol = ds.columns[ds.columns.length - 1].name;
    const target = task === "clustering" ? "" : (ds.suggested_target ?? lastCol);
    const algo = allAlgos.find((a) => a.task === task);
    setCfg({
      task,
      algorithm: algo?.id ?? "",
      target,
      features: ds.columns.map((c) => c.name).filter((n) => n !== target),
      params: defaultsFor(algo),
      testPct: 20,
      seed: 42,
      missing: "mean",
      scale: true,
    });
  };

  const adopt = (ds: DatasetSummary) => {
    setDataset(ds);
    setResult(null);
    setTrainError(null);
    initConfig(ds);
  };

  const loadSample = async (s: SampleInfo) => {
    setLoadingDs(true); setDsError(null);
    try { adopt((await api.loadSample(s.key)).data); } catch (e) { setDsError(toError(e)); } finally { setLoadingDs(false); }
  };

  const upload = async (file: File | undefined) => {
    if (!file) return;
    setLoadingDs(true); setDsError(null);
    try { adopt((await api.uploadDataset(file)).data); } catch (e) { setDsError(toError(e)); } finally {
      setLoadingDs(false);
      if (fileRef.current) fileRef.current.value = "";
    }
  };

  const setTask = (task: Task) => {
    if (!dataset || !cfg) return;
    const algo = forTask(task)[0];
    const cols = dataset.columns.map((c) => c.name);
    let target = cfg.target;
    if (task === "clustering") target = "";
    else if (!target) target = dataset.suggested_target ?? cols[cols.length - 1];
    setCfg({ ...cfg, task, algorithm: algo?.id ?? "", target, params: defaultsFor(algo), features: cols.filter((n) => n !== target) });
  };

  const setTarget = (target: string) => {
    if (!cfg) return;
    setCfg({ ...cfg, target, features: cfg.features.filter((f) => f !== target) });
  };

  const setAlgorithm = (id: string) => {
    if (!cfg) return;
    setCfg({ ...cfg, algorithm: id, params: defaultsFor(allAlgos.find((a) => a.id === id)) });
  };

  const toggleFeature = (name: string) => {
    if (!cfg) return;
    setCfg({ ...cfg, features: cfg.features.includes(name) ? cfg.features.filter((f) => f !== name) : [...cfg.features, name] });
  };

  const algo = allAlgos.find((a) => a.id === cfg?.algorithm);
  const problem = !cfg ? null
    : cfg.features.length === 0 ? "Select at least one feature."
    : cfg.task !== "clustering" && !cfg.target ? "Choose a target column."
    : !algo ? "Choose an algorithm."
    : null;

  const buildRequest = (): ExperimentRequest | null => {
    if (!dataset || !cfg || problem) return null;
    const params: Record<string, number | string> = {};
    for (const spec of algo?.params ?? []) {
      const raw = cfg.params[spec.name];
      params[spec.name] = spec.type === "choice" ? raw : Number(raw);
    }
    return {
      dataset_id: dataset.id, task: cfg.task, algorithm: cfg.algorithm,
      features: cfg.features, target: cfg.task === "clustering" ? null : cfg.target,
      params, test_size: cfg.testPct / 100, seed: cfg.seed, missing_numeric: cfg.missing, scale: cfg.scale,
    };
  };

  const showResult = (e: Experiment) => {
    setResult(e);
    setTimeout(() => resultRef.current?.scrollIntoView({ behavior: "smooth", block: "start" }), 50);
  };

  const train = async () => {
    if (!dataset || !cfg || problem) return;
    setTraining(true); setTrainError(null);
    try {
      const params: Record<string, number | string> = {};
      for (const spec of algo?.params ?? []) {
        const raw = cfg.params[spec.name];
        params[spec.name] = spec.type === "choice" ? raw : Number(raw);
      }
      const res = await api.train({
        dataset_id: dataset.id, task: cfg.task, algorithm: cfg.algorithm,
        features: cfg.features, target: cfg.task === "clustering" ? null : cfg.target,
        params, test_size: cfg.testPct / 100, seed: cfg.seed, missing_numeric: cfg.missing, scale: cfg.scale,
      });
      setResult(res.data);
      setTimeout(() => resultRef.current?.scrollIntoView({ behavior: "smooth", block: "start" }), 50);
    } catch (e) { setTrainError(toError(e)); } finally { setTraining(false); }
  };

  const columns = dataset?.columns ?? [];

  return (
    <div className="space-y-6">
      <Card>
        <h2 className="text-lg font-semibold">1. Choose a dataset</h2>
        <p className="mt-1 text-sm text-muted">Pick a sample dataset or upload your own CSV. Your uploaded file is used only for your experiments and is removed automatically after a day.</p>
        <div className="mt-4">
          {samples.state.status === "loading" && <LoadingState label="Loading samples" />}
          {samples.state.status === "error" && <ErrorState message={samples.state.error.message} onRetry={samples.retry} requestId={samples.state.error.requestId} />}
          {samples.state.status === "success" && (
            <ul className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
              {samples.state.data.map((s) => (
                <li key={s.key}>
                  <button type="button" onClick={() => loadSample(s)} disabled={loadingDs}
                    className="h-full w-full rounded-xl border border-line bg-surface-2 p-4 text-left transition-colors hover:border-accent/60 disabled:opacity-60">
                    <span className="flex items-start justify-between gap-2"><b className="text-sm">{s.title}</b><Badge tone="accent">{s.task}</Badge></span>
                    <span className="mt-1 block text-xs text-muted">{s.description}</span>
                  </button>
                </li>
              ))}
            </ul>
          )}
          <div className="mt-4 flex flex-wrap items-center gap-3">
            <label className="inline-flex cursor-pointer items-center rounded-lg border border-line bg-surface-2 px-3.5 py-2 text-sm font-medium hover:border-accent/60 focus-within:outline-2">
              Upload CSV
              <input ref={fileRef} type="file" accept=".csv,text/csv" className="sr-only" onChange={(e) => upload(e.target.files?.[0])} />
            </label>
            <span className="text-xs text-muted">CSV with a header row, at least 10 rows.</span>
            {loadingDs && <span role="status" className="text-sm text-muted">Loading dataset…</span>}
          </div>
          {dsError && <div className="mt-3"><ErrorState message={dsError.message} requestId={dsError.requestId} /></div>}
        </div>
      </Card>

      {dataset && cfg && (
        <>
          <Card>
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h2 className="text-lg font-semibold">2. Review the data</h2>
              <Badge>{dataset.name} · {dataset.rows} rows · {columns.length} columns</Badge>
            </div>
            <div className="mt-3 overflow-x-auto rounded-lg bg-bg/90">
              <table className="w-full text-sm">
                <caption className="sr-only">First rows of the dataset</caption>
                <thead>
                  <tr className="border-b border-line text-left">
                    {columns.map((c) => (
                      <th key={c.name} scope="col" className="whitespace-nowrap p-2 align-bottom">
                        <span className="block font-medium">{c.name}</span>
                        <span className="block text-xs font-normal text-muted">{c.kind}, {c.unique} unique{c.missing ? `, ${c.missing} missing` : ""}</span>
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {dataset.preview.map((row, i) => (
                    <tr key={i} className="border-b border-line/50">
                      {columns.map((c) => <td key={c.name} className="whitespace-nowrap p-2 font-mono text-xs">{row[c.name] === null ? <span className="text-warn">missing</span> : String(row[c.name])}</td>)}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <p className="mt-2 text-xs text-muted">Showing the first {dataset.preview.length} rows.</p>
          </Card>

          <Card>
            <h2 className="text-lg font-semibold">3. Configure the experiment</h2>
            <fieldset className="mt-3">
              <legend className="text-sm font-medium">Problem type</legend>
              <div className="mt-2 flex flex-wrap gap-2">
                {TASKS.map((t) => (
                  <label key={t.id} className={`cursor-pointer rounded-lg border px-3 py-2 text-sm ${cfg.task === t.id ? "border-accent bg-accent-strong/20" : "border-line bg-surface-2"}`}>
                    <input type="radio" name="task" className="sr-only" checked={cfg.task === t.id} onChange={() => setTask(t.id)} />
                    <b>{t.label}</b> <span className="text-muted">· {t.help}</span>
                  </label>
                ))}
              </div>
            </fieldset>

            <div className="mt-4 grid gap-4 md:grid-cols-2">
              {cfg.task !== "clustering" && (
                <label className="block text-sm">
                  <span className="font-medium">Target column</span>
                  <select className={inputCls} value={cfg.target} onChange={(e) => setTarget(e.target.value)}>
                    <option value="" disabled>Choose…</option>
                    {columns.filter((c) => cfg.task !== "regression" || c.kind === "numeric").map((c) => <option key={c.name}>{c.name}</option>)}
                  </select>
                  {cfg.task === "regression" && <span className="mt-1 block text-xs text-muted">Only numeric columns can be regression targets.</span>}
                </label>
              )}
              <label className="block text-sm">
                <span className="font-medium">Algorithm</span>
                <select className={inputCls} value={cfg.algorithm} onChange={(e) => setAlgorithm(e.target.value)}>
                  {forTask(cfg.task).map((a) => <option key={a.id} value={a.id}>{a.label}</option>)}
                </select>
                <span className="mt-1 block text-xs text-muted">{algo?.description}</span>
              </label>
            </div>

            <fieldset className="mt-4">
              <legend className="flex w-full items-center justify-between text-sm font-medium">
                <span>Feature columns ({cfg.features.length} selected)</span>
                <span className="flex gap-3 text-xs">
                  <button type="button" className="text-accent underline" onClick={() => setCfg({ ...cfg, features: columns.map((c) => c.name).filter((n) => n !== cfg.target) })}>All</button>
                  <button type="button" className="text-accent underline" onClick={() => setCfg({ ...cfg, features: [] })}>None</button>
                </span>
              </legend>
              <div className="mt-2 grid max-h-52 gap-1 overflow-auto rounded-lg border border-line p-3 sm:grid-cols-2 lg:grid-cols-3">
                {columns.filter((c) => c.name !== cfg.target).map((c) => (
                  <label key={c.name} className="flex items-center gap-2 text-sm">
                    <input type="checkbox" className="accent-accent" checked={cfg.features.includes(c.name)} onChange={() => toggleFeature(c.name)} />
                    <span className="truncate" title={c.name}>{c.name}</span>
                    <span className="text-xs text-muted">{c.kind === "numeric" ? "num" : "cat"}</span>
                  </label>
                ))}
              </div>
            </fieldset>

            {(algo?.params.length ?? 0) > 0 && (
              <div className="mt-4 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
                {algo!.params.map((p) => (
                  <label key={p.name} className="block text-sm">
                    <span className="font-medium">{p.label}</span>
                    {p.type === "choice" ? (
                      <select className={inputCls} value={cfg.params[p.name]} onChange={(e) => setCfg({ ...cfg, params: { ...cfg.params, [p.name]: e.target.value } })}>
                        {p.options?.map((o) => <option key={o}>{o}</option>)}
                      </select>
                    ) : (
                      <input className={inputCls} type="number" step={p.type === "int" ? 1 : "any"} min={p.min ?? undefined} max={p.max ?? undefined}
                        value={cfg.params[p.name]} onChange={(e) => setCfg({ ...cfg, params: { ...cfg.params, [p.name]: e.target.value } })} />
                    )}
                    <span className="mt-1 block text-xs text-muted">{p.help}{p.min !== null && p.max !== null ? ` Range ${p.min} to ${p.max}.` : ""}</span>
                  </label>
                ))}
              </div>
            )}

            <div className="mt-4 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
              {cfg.task !== "clustering" && (
                <label className="block text-sm">
                  <span className="flex justify-between font-medium"><span>Test split</span><span className="font-mono text-accent">{cfg.testPct}%</span></span>
                  <input type="range" min={10} max={50} step={5} value={cfg.testPct} onChange={(e) => setCfg({ ...cfg, testPct: Number(e.target.value) })} className="mt-2 w-full accent-accent" />
                  <span className="text-xs text-muted">Train {100 - cfg.testPct}% / test {cfg.testPct}%</span>
                </label>
              )}
              <label className="block text-sm">
                <span className="font-medium">Random seed</span>
                <input className={inputCls} type="number" min={0} value={cfg.seed} onChange={(e) => setCfg({ ...cfg, seed: Math.max(0, Math.floor(Number(e.target.value) || 0)) })} />
                <span className="text-xs text-muted">Same seed, same result.</span>
              </label>
              <label className="block text-sm">
                <span className="font-medium">Missing numeric values</span>
                <select className={inputCls} value={cfg.missing} onChange={(e) => setCfg({ ...cfg, missing: e.target.value as Config["missing"] })}>
                  <option value="mean">Fill with mean</option>
                  <option value="median">Fill with median</option>
                  <option value="drop">Drop rows</option>
                </select>
                <span className="text-xs text-muted">Categories are filled with the most common value and one-hot encoded.</span>
              </label>
              <label className="flex items-start gap-2 text-sm sm:pt-6">
                <input type="checkbox" className="mt-1 accent-accent" checked={cfg.scale} onChange={(e) => setCfg({ ...cfg, scale: e.target.checked })} />
                <span><span className="font-medium">Standardise numeric features</span><span className="block text-xs text-muted">Fitted on training data only.</span></span>
              </label>
            </div>

            <div className="mt-6 flex flex-wrap items-center gap-3">
              <Button tone="primary" onClick={train} disabled={!!problem || training}>
                {training ? "Training…" : "Train model"}
              </Button>
              {problem && <span className="text-sm text-warn">{problem}</span>}
              {training && <span role="status" className="text-sm text-muted">Training your model. Large datasets can take a little while.</span>}
            </div>
            {trainError && <div className="mt-4"><ErrorState message={trainError.message} requestId={trainError.requestId} onRetry={train} /></div>}
          </Card>
          <TunePanel request={buildRequest()} onResult={showResult} />
        </>
      )}

      <div ref={resultRef} className="scroll-mt-4">
        {result && <ExperimentResults exp={result} />}
      </div>
    </div>
  );
}