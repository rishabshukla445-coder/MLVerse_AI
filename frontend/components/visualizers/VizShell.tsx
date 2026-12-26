import type { ReactNode } from "react";
import { Badge, Card } from "@/components/ui/primitives";

export function VizShell({
  title,
  intro,
  controls,
  chart,
  readout,
  explanation,
}: {
  title: string;
  intro: string;
  controls: ReactNode;
  chart: ReactNode;
  readout: ReactNode;
  explanation: ReactNode;
}) {
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-3">
        <h2 className="text-lg font-semibold">{title}</h2>
        <Badge tone="warn">Illustrative demonstration</Badge>
      </div>
      <p className="max-w-3xl text-sm text-muted">{intro} Calculations run in your browser on the
        sample data shown. Real model training happens in the Practice Lab.</p>
      <div className="grid gap-4 lg:grid-cols-[1fr_20rem]">
        <Card>{chart}</Card>
        <div className="space-y-4">
          <Card><div className="space-y-3 text-sm">{controls}</div></Card>
          <Card><div className="space-y-2 text-sm">{readout}</div></Card>
        </div>
      </div>
      <Card><div className="space-y-2 text-sm leading-relaxed">{explanation}</div></Card>
    </div>
  );
}

export function Slider({
  label,
  value,
  min,
  max,
  step,
  onChange,
  display,
}: {
  label: string;
  value: number;
  min: number;
  max: number;
  step: number;
  onChange: (v: number) => void;
  display?: string;
}) {
  return (
    <label className="block">
      <span className="flex justify-between">
        <span>{label}</span>
        <span className="font-mono text-accent">{display ?? value}</span>
      </span>
      <input
        type="range"
        min={min}
        max={max}
        step={step}
        value={value}
        onChange={(e) => onChange(Number(e.target.value))}
        className="mt-1 w-full accent-accent"
      />
    </label>
  );
}