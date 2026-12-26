"use client";

import { useMemo, useState } from "react";
import { Button } from "@/components/ui/primitives";
import { gaussian, mulberry32 } from "@/lib/random";
import { Slider, VizShell } from "./VizShell";

type P = { x: number; y: number };
const W = 600;
const H = 380;
const PAD = 30;
const COLORS = ["#7a93ff", "#34d399", "#fbbf24", "#f87171", "#a78bfa", "#22d3ee"];
const SHAPES = ["circle", "square", "triangle", "diamond", "cross", "star"];

const sx = (x: number) => PAD + (x / 10) * (W - 2 * PAD);
const sy = (y: number) => H - PAD - (y / 10) * (H - 2 * PAD);

function makeData(seed: number): P[] {
  const r = mulberry32(seed);
  const centers = [[2.5, 2.5], [7.5, 3], [5, 7.5]];
  const pts: P[] = [];
  for (const [cx, cy] of centers)
    for (let i = 0; i < 25; i++) pts.push({ x: cx + gaussian(r) * 0.9, y: cy + gaussian(r) * 0.9 });
  return pts;
}

const d2 = (a: P, b: P) => (a.x - b.x) ** 2 + (a.y - b.y) ** 2;

interface State {
  centroids: P[];
  labels: number[] | null;
  phase: "assign" | "update";
  iteration: number;
  converged: boolean;
}

function init(points: P[], k: number, seed: number): State {
  const r = mulberry32(seed * 31 + k);
  const idx = new Set<number>();
  while (idx.size < k) idx.add(Math.floor(r() * points.length));
  return { centroids: [...idx].map((i) => ({ ...points[i] })), labels: null, phase: "assign", iteration: 0, converged: false };
}

function step(points: P[], s: State): State {
  if (s.converged) return s;
  if (s.phase === "assign") {
    const labels = points.map((p) => {
      let best = 0;
      let bd = Infinity;
      s.centroids.forEach((c, j) => {
        const d = d2(p, c);
        if (d < bd) { bd = d; best = j; }
      });
      return best;
    });
    const same = s.labels !== null && labels.every((l, i) => l === s.labels![i]);
    return { ...s, labels, phase: "update", converged: same, iteration: s.iteration + (same ? 0 : 1) };
  }
  const centroids = s.centroids.map((c, j) => {
    const members = points.filter((_, i) => s.labels![i] === j);
    if (members.length === 0) return c;
    return { x: members.reduce((a, p) => a + p.x, 0) / members.length, y: members.reduce((a, p) => a + p.y, 0) / members.length };
  });
  return { ...s, centroids, phase: "assign" };
}

function Marker({ x, y, shape, color, size = 6 }: { x: number; y: number; shape: string; color: string; size?: number }) {
  const common = { fill: color, stroke: "#0b1020", strokeWidth: 1 };
  switch (shape) {
    case "square": return <rect x={x - size} y={y - size} width={size * 2} height={size * 2} {...common} />;
    case "triangle": return <polygon points={`${x},${y - size - 1} ${x - size - 1},${y + size} ${x + size + 1},${y + size}`} {...common} />;
    case "diamond": return <polygon points={`${x},${y - size - 2} ${x + size + 2},${y} ${x},${y + size + 2} ${x - size - 2},${y}`} {...common} />;
    case "cross": return <path d={`M${x - size},${y} H${x + size} M${x},${y - size} V${y + size}`} stroke={color} strokeWidth="3" />;
    case "star": return <circle cx={x} cy={y} r={size} fill="none" stroke={color} strokeWidth="2.5" />;
    default: return <circle cx={x} cy={y} r={size} {...common} />;
  }
}

export function KMeansViz() {
  const [seed, setSeed] = useState(1);
  const [k, setK] = useState(3);
  const points = useMemo(() => makeData(seed), [seed]);
  const [s, setS] = useState<State>(() => init(makeData(1), 3, 1));

  const reset = (nextSeed = seed, nextK = k) => setS(init(makeData(nextSeed), nextK, nextSeed));
  const runAll = () => {
    let cur = s;
    for (let i = 0; i < 200 && !cur.converged; i++) cur = step(points, cur);
    setS(cur);
  };

  const inertia = s.labels ? points.reduce((a, p, i) => a + d2(p, s.centroids[s.labels![i]]), 0) : null;

  return (
    <VizShell
      title="K-Means clustering"
      intro="Step through the two phases of k-means: assign every point to its nearest centroid, then move each centroid to the mean of its points."
      chart={
        <svg viewBox={`0 0 ${W} ${H}`} className="w-full" role="img"
          aria-label={`K-means with ${k} clusters, iteration ${s.iteration}. ${s.converged ? "Converged." : "Not converged."}`}>
          <rect x={PAD} y={PAD} width={W - 2 * PAD} height={H - 2 * PAD} fill="none" stroke="#26324f" />
          {points.map((p, i) => {
            const label = s.labels ? s.labels[i] : -1;
            return label < 0 ? (
              <circle key={i} cx={sx(p.x)} cy={sy(p.y)} r={4.5} fill="#a3afcb" opacity="0.7" />
            ) : (
              <Marker key={i} x={sx(p.x)} y={sy(p.y)} shape={SHAPES[label]} color={COLORS[label]} size={4.5} />
            );
          })}
          {s.centroids.map((c, j) => (
            <g key={j}>
              <circle cx={sx(c.x)} cy={sy(c.y)} r={11} fill="none" stroke={COLORS[j]} strokeWidth="3" />
              <text x={sx(c.x)} y={sy(c.y) + 4} textAnchor="middle" fontSize="11" fontWeight="700" fill="#e6eaf5">{j + 1}</text>
            </g>
          ))}
        </svg>
      }
      controls={
        <>
          <Slider label="Number of clusters (k)" value={k} min={2} max={6} step={1} onChange={(v) => { setK(v); reset(seed, v); }} />
          <div className="flex flex-wrap gap-2">
            <Button tone="primary" onClick={() => setS((c) => step(points, c))} disabled={s.converged}>
              {s.phase === "assign" ? "Assign points" : "Update centroids"}
            </Button>
            <Button onClick={runAll} disabled={s.converged}>Run to convergence</Button>
            <Button onClick={() => reset()}>Reset</Button>
            <Button onClick={() => { setSeed((n) => n + 1); reset(seed + 1, k); }}>New data</Button>
          </div>
        </>
      }
      readout={
        <>
          <p>Next step: <b>{s.converged ? "none" : s.phase === "assign" ? "assign points" : "update centroids"}</b></p>
          <p>Iterations: <b className="font-mono">{s.iteration}</b></p>
          <p>Inertia: <b className="font-mono">{inertia === null ? "–" : inertia.toFixed(2)}</b></p>
          {s.converged && <p className="text-ok">Converged: assignments stopped changing.</p>}
        </>
      }
      explanation={
        <>
          <p>Inertia is the sum of squared distances from each point to its centroid. Each assign and update step can only lower it or leave it unchanged, which is why k-means always converges, though only to a local minimum.</p>
          <p>Try Reset with the same k. Because the starting centroids depend on the data and k, different starts can end in different clusterings. Cluster shapes and colours differ so the result is readable without colour.</p>
        </>
      }
    />
  );
}