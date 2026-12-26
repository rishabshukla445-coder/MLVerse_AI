"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import { ApiError, api } from "@/lib/api/client";
import { useApi } from "@/lib/hooks/useApi";
import { Badge, Button, Card, ErrorState, LoadingState } from "@/components/ui/primitives";
import type { ExplorerInfo, ExplorerResult } from "@/types/api";

const COLORS = ["#7a93ff", "#fbbf24", "#34d399", "#f87171", "#a78bfa", "#22d3ee", "#fb923c", "#e879f9", "#a3e635", "#f472b6"];
const W = 640;
const H = 420;
const PAD = 36;

type Settings = { dataset: string; params: Record<string, number | string>; noise: number; seed: number; n: number };

function Shape({ x, y, i, hollow, r = 4.5 }: { x: number; y: number; i: number; hollow?: boolean; r?: number }) {
  const c = COLORS[i % COLORS.length];
  const common = hollow ? { fill: "none", stroke: c, strokeWidth: 2 } : { fill: c, stroke: "#0b1020", strokeWidth: 1 };
  switch (i % 4) {
    case 1: return <rect x={x - r} y={y - r} width={2 * r} height={2 * r} {...common} />;
    case 2: return <polygon points={`${x},${y - r - 1} ${x - r - 1},${y + r} ${x + r + 1},${y + r}`} {...common} />;
    case 3: return <polygon points={`${x},${y - r - 2} ${x + r + 2},${y} ${x},${y + r + 2} ${x - r - 2},${y}`} {...common} />;
    default: return <circle cx={x} cy={y} r={r} {...common} />;
  }
}

function useScale(points: { x: number; y: number }[], extra: { x: number; y: number }[] = []) {
  return useMemo(() => {
    const all = [...points, ...extra];
    const xs = all.map((p) => p.x), ys = all.map((p) => p.y);
    const x0 = Math.min(...xs), x1 = Math.max(...xs), y0 = Math.min(...ys), y1 = Math.max(...ys);
    const px = (x1 - x0 || 1) * 0.06, py = (y1 - y0 || 1) * 0.06;
    return {
      sx: (v: number) => PAD + ((v - (x0 - px)) / (x1 - x0 + 2 * px)) * (W - 2 * PAD),
      sy: (v: number) => H - PAD - ((v - (y0 - py)) / (y1 - y0 + 2 * py)) * (H - 2 * PAD),
    };
  }, [points, extra]);
}

function ClassificationChart({ r }: { r: ExplorerResult }) {
  const ref = useRef<HTMLCanvasElement>(null);
  const g = r.grid!;
  const sx = (v: number) => ((v - g.x0) / (g.x1 - g.x0)) * W;
  const sy = (v: number) => H - ((v - g.y0) / (g.y1 - g.y0)) * H;
  useEffect(() => {
    const ctx = ref.current?.getContext("2d");
    if (!ctx) return;
    ctx.clearRect(0, 0, W, H);
    const cw = W / g.nx, ch = H / g.ny;
    for (let j = 0; j < g.ny; j++) {
      for (let i = 0; i < g.nx; i++) {
        const k = j * g.nx + i;
        ctx.globalAlpha = 0.18 + 0.32 * (g.confidence ? g.confidence[k] : 0.8);
        ctx.fillStyle = COLORS[g.labels[k] % COLORS.length];
        ctx.fillRect(i * cw, H - (j + 1) * ch, cw + 0.6, ch + 0.6);
      }
    }
    ctx.globalAlpha = 1;
  }, [g]);
  return (
    <div className="relative w-full" style={{ aspectRatio: `${W} / ${H}` }}>
      <canvas ref={ref} width={W} height={H} className="absolute inset-0 h-full w-full rounded-lg" aria-hidden="true" />
      <svg viewBox={`0 0 ${W} ${H}`} className="absolute inset-0 h-full w-full" role="img"
        aria-label={`Decision regions and ${r.points.length} points. Test accuracy ${((r.metrics.test_accuracy ?? 0) * 100).toFixed(0)} percent.`}>
        {r.points.map((p, i) => <Shape key={i} x={sx(p.x)} y={sy(p.y)} i={p.label ?? 0} hollow={p.split === "test"} r={4} />)}
      </svg>
    </div>
  );
}

function RegressionChart({ r }: { r: ExplorerResult }) {
  const pts = r.points;
  const all = useMemo(() => [...pts, ...(r.truth ?? [])], [pts, r.truth]);
  const { sx, sy } = useScale(all);
  const path = (d: { x: number; y: number }[]) => d.map((p, i) => `${i ? "L" : "M"}${sx(p.x)},${sy(p.y)}`).join(" ");
  return (
    <svg viewBox={`0 0 ${W} ${H}`} className="w-full" role="img"
      aria-label={`Fitted curve through ${pts.length} points. Test RMSE ${r.metrics.test_rmse?.toFixed(2)}.`}>
      <rect x={PAD} y={PAD / 2} width={W - 2 * PAD} height={H - PAD - PAD / 2} fill="none" stroke="#26324f" />
      {r.truth && <path d={path(r.truth)} fill="none" stroke="#34d399" strokeDasharray="5 4" strokeWidth="2" />}
      {r.curve && <path d={path(r.curve)} fill="none" stroke="#7a93ff" strokeWidth="3" />}
      {pts.map((p, i) => p.split === "test"
        ? <circle key={i} cx={sx(p.x)} cy={sy(p.y)} r={4} fill="none" stroke="#fbbf24" strokeWidth="2" />
        : <circle key={i} cx={sx(p.x)} cy={sy(p.y)} r={4} fill="#a78bfa" stroke="#0b1020" />)}
      <text x={W / 2} y={H - 6} fill="#a3afcb" fontSize="12" textAnchor="middle">x</text>
    </svg>
  );
}

function ScatterChart({ r }: { r: ExplorerResult }) {
  const { sx, sy } = useScale(r.points, r.centroids ?? []);
  return (
    <svg viewBox={`0 0 ${W} ${H}`} className="w-full" role="img" aria-label={`Scatter plot of ${r.points.length} points coloured and shaped by group.`}>
      <rect x={PAD} y={PAD / 2} width={W - 2 * PAD} height={H - PAD - PAD / 2} fill="none" stroke="#26324f" />
      {r.points.map((p, i) => (p.label ?? 0) < 0
        ? <g key={i} stroke="#a3afcb" strokeWidth="1.5"><path d={`M${sx(p.x) - 3},${sy(p.y) - 3} l6,6 M${sx(p.x) + 3},${sy(p.y) - 3} l-6,6`} /></g>
        : <Shape key={i} x={sx(p.x)} y={sy(p.y)} i={p.label ?? 0} r={4} />)}
      {r.centroids?.map((c, i) => (
        <g key={i}><circle cx={sx(c.x)} cy={sy(c.y)} r={11} fill="none" stroke="#e6eaf5" strokeWidth="2.5" />
          <text x={sx(c.x)} y={sy(c.y) + 4} textAnchor="middle" fontSize="11" fontWeight="700" fill="#e6eaf5">{i + 1}</text></g>
      ))}
    </svg>
  );
}

const fmt = (v: unknown) => (typeof v === "number" ? (Math.abs(v) >= 100 ? v.toFixed(1) : v.toFixed(3)) : String(v ?? "n/a"));

function Metrics({ r }: { r: ExplorerResult }) {
  const entries = Object.entries(r.metrics).filter(([, v]) => !Array.isArray(v));
  return (
    <dl className="grid grid-cols-2 gap-2 text-sm">
      {entries.map(([k, v]) => (
        <div key={k} className="rounded-lg bg-bg p-2">
          <dt className="text-xs text-muted">{k.replaceAll("_", " ")}</dt>
          <dd className="font-mono text-base">{fmt(v)}</dd>
        </div>
      ))}
      {Array.isArray(r.metrics.explained_variance) && (
        <div className="col-span-2 rounded-lg bg-bg p-2">
          <dt className="text-xs text-muted">explained variance per component</dt>
          <dd className="font-mono">{(r.metrics.explained_variance as number[]).map((v) => `${(v * 100).toFixed(1)}%`).join(" · ")}</dd>
        </div>
      )}
    </dl>
  );
}

function Panel({ spec, compact }: { spec: ExplorerInfo; compact: boolean }) {
  const [s, setS] = useState<Settings>(() => ({
    dataset: spec.datasets[0],
    params: Object.fromEntries(spec.params.map((p) => [p.name, p.default])),
    noise: 0.3, seed: 7, n: 200,
  }));
  const key = JSON.stringify(s);
  const [res, setRes] = useState<{ key: string; data?: ExplorerResult; error?: ApiError } | null>(null);
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    const ctl = new AbortController();
    const t = setTimeout(() => {
      api.explorerRun({ algorithm: spec.id, dataset: s.dataset, params: s.params, seed: s.seed, noise: s.noise, n_samples: s.n }, ctl.signal)
        .then((r) => setRes({ key, data: r.data }))
        .catch((e: unknown) => { if (!ctl.signal.aborted) setRes({ key, error: e instanceof ApiError ? e : new ApiError("Request failed.", "unknown", null) }); });
    }, 200);
    return () => { clearTimeout(t); ctl.abort(); };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key, attempt, spec.id]);

  const busy = res?.key !== key;
  const set = (patch: Partial<Settings>) => setS((p) => ({ ...p, ...patch }));
  const data = res?.data;
  const inputCls = "mt-1 w-full rounded-lg border border-line bg-bg px-3 py-2 text-sm";

  return (
    <div className="grid gap-4 lg:grid-cols-[1fr_19rem]">
      <Card>
        <div className="mb-2 flex flex-wrap items-center gap-2">
          <Badge tone="ok">Real trained model</Badge>
          {busy && <span role="status" className="text-xs text-muted">Updating…</span>}
        </div>
        {res?.error && <ErrorState message={res.error.message} requestId={res.error.requestId} onRetry={() => { setRes(null); setAttempt((a) => a + 1); }} />}
        {!res?.error && !data && <LoadingState label="Fitting model" />}
        {data && !res?.error && (
          <div className={busy ? "opacity-60 transition-opacity" : "transition-opacity"}>
            {data.kind === "classification" && <ClassificationChart r={data} />}
            {data.kind === "regression" && <RegressionChart r={data} />}
            {(data.kind === "clustering" || data.kind === "projection") && <ScatterChart r={data} />}
            <p className="mt-2 text-xs text-muted">
              {data.kind === "classification" && "Shaded regions show the prediction for every location. Filled markers are training points, outlined markers are test points. Colour and shape both encode the class."}
              {data.kind === "regression" && "Blue: fitted model. Green dashed: true underlying function. Purple: training points. Yellow rings: test points."}
              {data.kind === "clustering" && "Colour and shape show the cluster. Grey crosses are noise. Numbered rings are centres."}
              {data.kind === "projection" && "Each point is projected to two dimensions. Colour and shape show the known class."}
            </p>
          </div>
        )}
      </Card>
      <div className="space-y-4">
        <Card>
          <div className="space-y-3 text-sm">
            <label className="block"><span className="font-medium">Dataset</span>
              <select className={inputCls} value={s.dataset} onChange={(e) => set({ dataset: e.target.value })}>
                {spec.datasets.map((d) => <option key={d}>{d}</option>)}
              </select></label>
            {spec.params.map((p) => p.type === "choice" ? (
              <label key={p.name} className="block"><span className="font-medium">{p.label}</span>
                <select className={inputCls} value={String(s.params[p.name])} onChange={(e) => set({ params: { ...s.params, [p.name]: e.target.value } })}>
                  {p.options?.map((o) => <option key={o}>{o}</option>)}
                </select></label>
            ) : (
              <label key={p.name} className="block">
                <span className="flex justify-between"><span className="font-medium">{p.label}</span><span className="font-mono text-accent">{String(s.params[p.name])}</span></span>
                <input type="range" min={p.min ?? 0} max={p.max ?? 1} step={p.type === "int" ? 1 : ((p.max ?? 1) - (p.min ?? 0)) / 100}
                  value={Number(s.params[p.name])} onChange={(e) => set({ params: { ...s.params, [p.name]: p.type === "int" ? Math.round(Number(e.target.value)) : Number(Number(e.target.value).toPrecision(3)) } })}
                  className="mt-1 w-full accent-accent" />
                {p.help && <span className="text-xs text-muted">{p.help}</span>}
              </label>
            ))}
            {spec.kind !== "projection" && (
              <label className="block"><span className="flex justify-between"><span className="font-medium">Noise</span><span className="font-mono text-accent">{s.noise.toFixed(2)}</span></span>
                <input type="range" min={0} max={1} step={0.05} value={s.noise} onChange={(e) => set({ noise: Number(e.target.value) })} className="mt-1 w-full accent-accent" /></label>
            )}
            {spec.kind !== "projection" && (
              <label className="block"><span className="flex justify-between"><span className="font-medium">Samples</span><span className="font-mono text-accent">{s.n}</span></span>
                <input type="range" min={40} max={600} step={20} value={s.n} onChange={(e) => set({ n: Number(e.target.value) })} className="mt-1 w-full accent-accent" /></label>
            )}
            <div className="flex gap-2">
              <Button onClick={() => set({ seed: s.seed + 1 })}>New random data</Button>
              <Button onClick={() => setS({ dataset: spec.datasets[0], params: Object.fromEntries(spec.params.map((p) => [p.name, p.default])), noise: 0.3, seed: 7, n: 200 })}>Reset</Button>
            </div>
          </div>
        </Card>
        {data && !compact && (
          <Card><h3 className="mb-2 text-sm font-semibold">Results</h3><Metrics r={data} /></Card>
        )}
        {data && compact && <Card><Metrics r={data} /></Card>}
        {data?.coefficients && (
          <Card>
            <h3 className="mb-2 text-sm font-semibold">Coefficients</h3>
            <ul className="space-y-1 text-xs">
              {data.coefficients.map((c) => {
                const max = Math.max(...data.coefficients!.map((x) => Math.abs(x.value))) || 1;
                return (<li key={c.name} className="flex items-center gap-2"><span className="w-8 font-mono">{c.name}</span>
                  <span className="h-2 flex-1 rounded bg-bg"><span className={`block h-2 rounded ${c.value < 0 ? "bg-danger" : "bg-accent-strong"}`} style={{ width: `${(Math.abs(c.value) / max) * 100}%` }} /></span>
                  <span className="w-14 text-right font-mono">{c.value.toFixed(2)}</span></li>);
              })}
            </ul>
          </Card>
        )}
        {data?.loadings && (
          <Card>
            <h3 className="mb-2 text-sm font-semibold">Top loadings</h3>
            <table className="w-full text-xs"><thead><tr className="text-left text-muted"><th>Feature</th><th>PC1</th><th>PC2</th></tr></thead>
              <tbody>{data.loadings.map((l) => <tr key={l.feature}><td className="truncate pr-2">{l.feature}</td><td className="font-mono">{l.pc1.toFixed(2)}</td><td className="font-mono">{l.pc2.toFixed(2)}</td></tr>)}</tbody></table>
          </Card>
        )}
      </div>
    </div>
  );
}

export function ExplorerPanel({ id, compact = false }: { id: string; compact?: boolean }) {
  const { state, retry } = useApi((s) => api.explorerAlgorithms(s));
  if (state.status === "loading") return <LoadingState label="Loading explorer" />;
  if (state.status === "error") return <ErrorState message={state.error.message} requestId={state.error.requestId} onRetry={retry} />;
  const spec = state.data.find((a) => a.id === id);
  if (!spec) return <ErrorState message="This explorer does not exist." />;
  return <Panel key={id} spec={spec} compact={compact} />;
}