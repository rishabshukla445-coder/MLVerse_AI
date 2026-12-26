"use client";

import { useRef, useState } from "react";
import { Math } from "@/components/ui/Math";
import { Button } from "@/components/ui/primitives";
import { gaussian, mulberry32 } from "@/lib/random";
import { Slider, VizShell } from "./VizShell";

type P = { x: number; y: number };
const W = 600;
const H = 380;
const PAD = 40;
const sx = (x: number) => PAD + (x / 10) * (W - 2 * PAD);
const sy = (y: number) => H - PAD - (y / 10) * (H - 2 * PAD);

function makeData(seed: number, n: number, noise: number): P[] {
  const r = mulberry32(seed);
  return Array.from({ length: n }, () => {
    const x = 0.5 + r() * 9;
    const y = 1.2 + 0.7 * x + gaussian(r) * noise;
    return { x, y: Math_clamp(y) };
  });
}
function Math_clamp(v: number) {
  return v < 0 ? 0 : v > 10 ? 10 : v;
}

function fit(points: P[], intercept: boolean) {
  const n = points.length;
  const mx = points.reduce((s, p) => s + p.x, 0) / n;
  const my = points.reduce((s, p) => s + p.y, 0) / n;
  let b0 = 0;
  let b1 = 0;
  if (intercept) {
    const sxx = points.reduce((s, p) => s + (p.x - mx) ** 2, 0);
    const sxy = points.reduce((s, p) => s + (p.x - mx) * (p.y - my), 0);
    b1 = sxx > 1e-9 ? sxy / sxx : 0;
    b0 = my - b1 * mx;
  } else {
    const sxx = points.reduce((s, p) => s + p.x ** 2, 0);
    const sxy = points.reduce((s, p) => s + p.x * p.y, 0);
    b1 = sxx > 1e-9 ? sxy / sxx : 0;
  }
  const sse = points.reduce((s, p) => s + (p.y - (b0 + b1 * p.x)) ** 2, 0);
  const sst = points.reduce((s, p) => s + (p.y - my) ** 2, 0);
  return { b0, b1, sse, r2: sst > 1e-9 ? 1 - sse / sst : 0 };
}

export function LinearRegressionViz() {
  const [seed, setSeed] = useState(7);
  const [noise, setNoise] = useState(1.2);
  const [points, setPoints] = useState<P[]>(() => makeData(7, 14, 1.2));
  const [intercept, setIntercept] = useState(true);
  const [showResiduals, setShowResiduals] = useState(true);
  const [drag, setDrag] = useState<number | null>(null);
  const svg = useRef<SVGSVGElement>(null);

  const m = fit(points, intercept);

  const regenerate = (nextSeed: number, nextNoise: number) => {
    setSeed(nextSeed);
    setNoise(nextNoise);
    setPoints(makeData(nextSeed, 14, nextNoise));
  };

  const move = (i: number, x: number, y: number) =>
    setPoints((ps) =>
      ps.map((p, k) => (k === i ? { x: Math_clamp(x), y: Math_clamp(y) } : p)),
    );

  const onPointerMove = (e: React.PointerEvent) => {
    if (drag === null || !svg.current) return;
    const r = svg.current.getBoundingClientRect();
    const px = ((e.clientX - r.left) / r.width) * W;
    const py = ((e.clientY - r.top) / r.height) * H;
    move(drag, ((px - PAD) / (W - 2 * PAD)) * 10, ((H - PAD - py) / (H - 2 * PAD)) * 10);
  };

  const onKey = (i: number, e: React.KeyboardEvent) => {
    const d = e.shiftKey ? 0.5 : 0.1;
    const p = points[i];
    if (e.key === "ArrowLeft") move(i, p.x - d, p.y);
    else if (e.key === "ArrowRight") move(i, p.x + d, p.y);
    else if (e.key === "ArrowUp") move(i, p.x, p.y + d);
    else if (e.key === "ArrowDown") move(i, p.x, p.y - d);
    else return;
    e.preventDefault();
  };

  const f = (x: number) => m.b0 + m.b1 * x;
  const sign = m.b1 >= 0 ? "+" : "-";

  return (
    <VizShell
      title="Linear Regression"
      intro="Drag any point, or focus it and use the arrow keys, and watch the least-squares line refit."
      chart={
        <svg
          ref={svg}
          viewBox={`0 0 ${W} ${H}`}
          className="w-full touch-none select-none"
          role="img"
          aria-label={`Scatter plot with ${points.length} points and a fitted line y = ${m.b0.toFixed(2)} ${sign} ${Math_abs(m.b1).toFixed(2)}x. R squared ${m.r2.toFixed(2)}.`}
          onPointerMove={onPointerMove}
          onPointerUp={() => setDrag(null)}
          onPointerLeave={() => setDrag(null)}
        >
          {[0, 2, 4, 6, 8, 10].map((t) => (
            <g key={t} className="text-muted" fill="currentColor" fontSize="11">
              <line x1={sx(t)} x2={sx(t)} y1={PAD} y2={H - PAD} stroke="#26324f" />
              <line x1={PAD} x2={W - PAD} y1={sy(t)} y2={sy(t)} stroke="#26324f" />
              <text x={sx(t)} y={H - PAD + 16} textAnchor="middle">{t}</text>
              <text x={PAD - 8} y={sy(t) + 4} textAnchor="end">{t}</text>
            </g>
          ))}
          <text x={W / 2} y={H - 6} textAnchor="middle" fill="#a3afcb" fontSize="12">Predictor (x)</text>
          <text x={12} y={H / 2} fill="#a3afcb" fontSize="12" transform={`rotate(-90 12 ${H / 2})`} textAnchor="middle">Response (y)</text>
          {showResiduals &&
            points.map((p, i) => (
              <line key={i} x1={sx(p.x)} x2={sx(p.x)} y1={sy(p.y)} y2={sy(Math_clamp(f(p.x)))} stroke="#fbbf24" strokeDasharray="3 3" />
            ))}
          <line x1={sx(0)} y1={sy(Math_clamp(f(0)))} x2={sx(10)} y2={sy(Math_clamp(f(10)))} stroke="#7a93ff" strokeWidth="2.5" />
          {points.map((p, i) => (
            <circle
              key={i}
              cx={sx(p.x)}
              cy={sy(p.y)}
              r={drag === i ? 9 : 7}
              fill="#a78bfa"
              stroke="#e6eaf5"
              strokeWidth="1.5"
              tabIndex={0}
              role="slider"
              aria-label={`Point ${i + 1}: x ${p.x.toFixed(1)}, y ${p.y.toFixed(1)}`}
              aria-valuenow={Number(p.y.toFixed(1))}
              aria-valuemin={0}
              aria-valuemax={10}
              className="cursor-grab"
              onPointerDown={(e) => {
                (e.target as Element).setPointerCapture(e.pointerId);
                setDrag(i);
              }}
              onKeyDown={(e) => onKey(i, e)}
            />
          ))}
        </svg>
      }
      controls={
        <>
          <Slider label="Noise" value={noise} min={0.2} max={3} step={0.1} onChange={(v) => regenerate(seed, v)} />
          <label className="flex items-center gap-2">
            <input type="checkbox" checked={intercept} onChange={(e) => setIntercept(e.target.checked)} className="accent-accent" />
            Fit an intercept (uncheck for line through origin)
          </label>
          <label className="flex items-center gap-2">
            <input type="checkbox" checked={showResiduals} onChange={(e) => setShowResiduals(e.target.checked)} className="accent-accent" />
            Show residuals
          </label>
          <Button onClick={() => regenerate(seed + 1, noise)}>Generate new data</Button>
        </>
      }
      readout={
        <>
          <Math latex={`\\hat{y} = ${m.b0.toFixed(2)} ${sign} ${Math_abs(m.b1).toFixed(2)}\\,x`} block />
          <p>R-squared: <b className="font-mono">{m.r2.toFixed(3)}</b></p>
          <p>Sum of squared errors: <b className="font-mono">{m.sse.toFixed(2)}</b></p>
          <p>Points: {points.length}</p>
        </>
      }
      explanation={
        <>
          <p>The line minimises the sum of the squared vertical gaps (the dashed residuals). Move one point far from the others and the line tilts toward it, which shows why linear regression is sensitive to outliers.</p>
          <p>Without an intercept the line is forced through the origin. R-squared is still measured against the mean of y, so it can drop sharply or go negative when the data does not pass near the origin.</p>
        </>
      }
    />
  );
}

function Math_abs(v: number) {
  return v < 0 ? -v : v;
}