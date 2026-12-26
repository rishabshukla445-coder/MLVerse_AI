"use client";

import { useMemo, useState } from "react";
import { Math as Latex } from "@/components/ui/Math";
import { Button } from "@/components/ui/primitives";
import { gaussian, mulberry32 } from "@/lib/random";
import { Slider, VizShell } from "./VizShell";

type S = { score: number; actual: 0 | 1 };
const clamp01 = (v: number) => Math.min(0.99, Math.max(0.01, v));

function makeSamples(seed: number): S[] {
  const r = mulberry32(seed);
  const out: S[] = [];
  for (let i = 0; i < 10; i++) out.push({ score: clamp01(0.68 + gaussian(r) * 0.18), actual: 1 });
  for (let i = 0; i < 12; i++) out.push({ score: clamp01(0.35 + gaussian(r) * 0.18), actual: 0 });
  return out;
}

const W = 600;
const H = 220;
const PAD = 30;
const sx = (v: number) => PAD + v * (W - 2 * PAD);

export function ThresholdViz() {
  const [seed, setSeed] = useState(3);
  const [t, setT] = useState(0.5);
  const samples = useMemo(() => makeSamples(seed), [seed]);

  const c = useMemo(() => {
    let tp = 0, fp = 0, tn = 0, fn = 0;
    for (const s of samples) {
      const pred = s.score >= t ? 1 : 0;
      if (pred && s.actual) tp++;
      else if (pred && !s.actual) fp++;
      else if (!pred && !s.actual) tn++;
      else fn++;
    }
    const precision = tp + fp ? tp / (tp + fp) : null;
    const recall = tp + fn ? tp / (tp + fn) : null;
    const f1 = precision !== null && recall !== null && precision + recall > 0 ? (2 * precision * recall) / (precision + recall) : null;
    return { tp, fp, tn, fn, precision, recall, f1, accuracy: (tp + tn) / samples.length };
  }, [samples, t]);

  const pct = (v: number | null) => (v === null ? "undefined" : `${(v * 100).toFixed(0)}%`);

  // Stack points vertically to avoid overlap
  const placed = useMemo(() => {
    const sorted = [...samples].sort((a, b) => a.score - b.score);
    const rows: Record<string, number> = {};
    return sorted.map((s) => {
      const key = `${s.actual}-${Math.round(s.score * 25)}`;
      rows[key] = (rows[key] ?? 0) + 1;
      return { ...s, row: rows[key] - 1 };
    });
  }, [samples]);

  return (
    <VizShell
      title="Classification threshold"
      intro="Each marker is an example with a model score between 0 and 1. Move the threshold and see how precision, recall and the confusion matrix change."
      chart={
        <svg viewBox={`0 0 ${W} ${H}`} className="w-full" role="img"
          aria-label={`Threshold ${t.toFixed(2)}: ${c.tp} true positives, ${c.fp} false positives, ${c.tn} true negatives, ${c.fn} false negatives.`}>
          <rect x={sx(t)} y={10} width={sx(1) - sx(t)} height={H - 50} fill="#7a93ff" opacity="0.1" />
          <text x={sx(t) + 6} y={24} fill="#7a93ff" fontSize="11">Predicted positive</text>
          <text x={sx(t) - 6} y={24} fill="#a3afcb" fontSize="11" textAnchor="end">Predicted negative</text>
          <line x1={PAD} x2={W - PAD} y1={H - 30} y2={H - 30} stroke="#26324f" />
          {[0, 0.25, 0.5, 0.75, 1].map((v) => (
            <text key={v} x={sx(v)} y={H - 12} fill="#a3afcb" fontSize="11" textAnchor="middle">{v}</text>
          ))}
          <line x1={sx(t)} x2={sx(t)} y1={10} y2={H - 30} stroke="#fbbf24" strokeWidth="2" />
          {placed.map((s, i) =>
            s.actual ? (
              <circle key={i} cx={sx(s.score)} cy={H - 44 - s.row * 16} r={6} fill="#34d399" stroke="#e6eaf5" />
            ) : (
              <rect key={i} x={sx(s.score) - 6} y={H - 50 - s.row * 16} width={12} height={12} fill="#f87171" stroke="#e6eaf5" />
            ),
          )}
        </svg>
      }
      controls={
        <>
          <Slider label="Threshold" value={t} min={0} max={1} step={0.01} onChange={setT} display={t.toFixed(2)} />
          <Button onClick={() => setSeed((s) => s + 1)}>Generate new samples</Button>
          <p className="text-xs text-muted">Green circles are actual positives. Red squares are actual negatives.</p>
        </>
      }
      readout={
        <>
          <table className="w-full text-center">
            <caption className="sr-only">Confusion matrix</caption>
            <thead><tr className="text-muted"><th></th><th>Actual +</th><th>Actual −</th></tr></thead>
            <tbody>
              <tr><th className="text-left text-muted">Pred +</th><td className="font-mono">TP {c.tp}</td><td className="font-mono">FP {c.fp}</td></tr>
              <tr><th className="text-left text-muted">Pred −</th><td className="font-mono">FN {c.fn}</td><td className="font-mono">TN {c.tn}</td></tr>
            </tbody>
          </table>
          <Latex latex={`\\text{Precision}=\\frac{${c.tp}}{${c.tp}+${c.fp}}=${pct(c.precision)}`} block />
          <Latex latex={`\\text{Recall}=\\frac{${c.tp}}{${c.tp}+${c.fn}}=${pct(c.recall)}`} block />
          <p>F1: <b className="font-mono">{pct(c.f1)}</b> · Accuracy: <b className="font-mono">{pct(c.accuracy)}</b></p>
        </>
      }
      explanation={
        <>
          <p>Raise the threshold: fewer examples are flagged positive, so false positives fall and precision usually rises, but more real positives are missed and recall falls. Lower it and the trade-off reverses.</p>
          <p>Pick the threshold from the cost of each mistake. Screening for disease favours recall. Blocking a payment favours precision.</p>
        </>
      }
    />
  );
}