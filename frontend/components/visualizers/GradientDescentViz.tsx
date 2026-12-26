"use client";

import { useState } from "react";
import { Math as Latex } from "@/components/ui/Math";
import { Button } from "@/components/ui/primitives";
import { Slider, VizShell } from "./VizShell";

const W = 600;
const H = 320;
const PAD = 36;
const XMIN = -2;
const XMAX = 8;
const YMAX = 40;
const sx = (w: number) => PAD + ((w - XMIN) / (XMAX - XMIN)) * (W - 2 * PAD);
const sy = (j: number) => H - PAD - (Math.min(j, YMAX) / YMAX) * (H - 2 * PAD);
const loss = (w: number) => (w - 3) ** 2 + 1;
const grad = (w: number) => 2 * (w - 3);

export function GradientDescentViz() {
  const [lr, setLr] = useState(0.1);
  const [start, setStart] = useState(-1);
  const [path, setPath] = useState<number[]>([-1]);

  const w = path[path.length - 1];
  const diverged = !Number.isFinite(w) || Math.abs(w) > 1e6 || loss(w) > 1e6;
  const converged = Math.abs(grad(w)) < 1e-3;

  const doSteps = (n: number) =>
    setPath((p) => {
      const next = [...p];
      for (let i = 0; i < n; i++) {
        const cur = next[next.length - 1];
        if (!Number.isFinite(cur) || Math.abs(cur) > 1e6 || Math.abs(grad(cur)) < 1e-3) break;
        next.push(cur - lr * grad(cur));
      }
      return next;
    });

  const reset = (s = start) => setPath([s]);
  const curve = Array.from({ length: 101 }, (_, i) => {
    const x = XMIN + (i / 100) * (XMAX - XMIN);
    return `${sx(x)},${sy(loss(x))}`;
  }).join(" ");
  const shown = path.slice(-40);

  return (
    <VizShell
      title="Gradient descent"
      intro="Minimise the loss J(w) = (w − 3)² + 1 by repeatedly stepping against the gradient. Change the learning rate to see slow convergence, fast convergence and divergence."
      chart={
        <svg viewBox={`0 0 ${W} ${H}`} className="w-full" role="img"
          aria-label={`Loss curve with current weight ${Number.isFinite(w) ? w.toFixed(3) : "undefined"} and loss ${Number.isFinite(w) ? loss(w).toFixed(3) : "undefined"}.`}>
          <line x1={PAD} x2={W - PAD} y1={H - PAD} y2={H - PAD} stroke="#26324f" />
          {[-2, 0, 2, 4, 6, 8].map((t) => (
            <text key={t} x={sx(t)} y={H - PAD + 16} fill="#a3afcb" fontSize="11" textAnchor="middle">{t}</text>
          ))}
          <text x={W / 2} y={H - 4} fill="#a3afcb" fontSize="12" textAnchor="middle">weight w</text>
          <text x={12} y={H / 2} fill="#a3afcb" fontSize="12" transform={`rotate(-90 12 ${H / 2})`} textAnchor="middle">loss J(w)</text>
          <polyline points={curve} fill="none" stroke="#7a93ff" strokeWidth="2.5" />
          <line x1={sx(3)} x2={sx(3)} y1={PAD} y2={H - PAD} stroke="#34d399" strokeDasharray="4 4" />
          <text x={sx(3) + 6} y={PAD + 10} fill="#34d399" fontSize="11">minimum at w = 3</text>
          {shown.map((v, i) =>
            Math.abs(v) <= 20 ? (
              <circle key={i} cx={sx(v)} cy={sy(loss(v))} r={i === shown.length - 1 ? 8 : 4} fill={i === shown.length - 1 ? "#fbbf24" : "#a78bfa"} opacity={i === shown.length - 1 ? 1 : 0.6} stroke="#0b1020" />
            ) : null,
          )}
        </svg>
      }
      controls={
        <>
          <Slider label="Learning rate (α)" value={lr} min={0.01} max={1.2} step={0.01} onChange={setLr} />
          <Slider label="Starting weight" value={start} min={-2} max={8} step={0.5} onChange={(v) => { setStart(v); reset(v); }} />
          <div className="flex flex-wrap gap-2">
            <Button tone="primary" onClick={() => doSteps(1)} disabled={converged || diverged}>Step</Button>
            <Button onClick={() => doSteps(20)} disabled={converged || diverged}>Run 20 steps</Button>
            <Button onClick={() => reset()}>Reset</Button>
          </div>
          <p className="text-xs text-muted">Try α = 0.01 (slow), 0.5 (jumps straight to the minimum) and 1.1 (diverges).</p>
        </>
      }
      readout={
        <>
          <Latex latex={"w \\leftarrow w - \\alpha \\cdot 2(w-3)"} block />
          <p>Step: <b className="font-mono">{path.length - 1}</b></p>
          <p>w: <b className="font-mono">{Number.isFinite(w) ? (Math.abs(w) > 1e6 ? w.toExponential(2) : w.toFixed(4)) : "overflow"}</b></p>
          <p>Loss: <b className="font-mono">{Number.isFinite(w) ? (loss(w) > 1e6 ? loss(w).toExponential(2) : loss(w).toFixed(4)) : "overflow"}</b></p>
          {converged && <p className="text-ok">Converged: the gradient is almost zero.</p>}
          {diverged && <p className="text-danger" role="alert">Diverged: the learning rate is too large. Each step overshoots further.</p>}
        </>
      }
      explanation={
        <>
          <p>For this loss the update multiplies the distance to the minimum by (1 − 2α) each step. When |1 − 2α| is below 1 the weight converges. At α = 0.5 it lands on the minimum in one step. Above α = 1 the distance grows each step, so the method diverges.</p>
          <p>The same idea trains logistic regression and neural networks, except the loss has many weights and the gradient is computed on data.</p>
        </>
      }
    />
  );
}