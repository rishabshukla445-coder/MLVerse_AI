"use client";

import { useEffect, useRef } from "react";

type P = [number, number, number];

// Evenly spread points on a sphere, with a little jitter so the mesh looks organic
function sphere(count: number, radius: number, jitter: number): P[] {
  return Array.from({ length: count }, (_, i) => {
    const y = 1 - (2 * (i + 0.5)) / count;
    const s = Math.sqrt(1 - y * y);
    const a = i * 2.39996;
    const r = radius * (1 + (Math.random() - 0.5) * jitter);
    return [Math.cos(a) * s * r, y * r, Math.sin(a) * s * r];
  });
}

// Connect each point to its nearest neighbours
function mesh(pts: P[], k: number): [number, number][] {
  return pts.flatMap((p, i) =>
    pts
      .map((q, j) => [j, Math.hypot(p[0] - q[0], p[1] - q[1], p[2] - q[2])])
      .sort((a, b) => a[1] - b[1])
      .slice(1, k + 1)
      .filter(([j]) => j > i)
      .map(([j]) => [i, j] as [number, number])
  );
}

type Props = {
  opacity?: number; // overall strength, 0 to 1
  centerX?: number; // sphere position as a fraction of the screen width
  centerY?: number;
  speed?: number;
  scale?: number; // sphere size multiplier
  backdrop?: boolean; // paint the dark gradient behind the canvas
};

export default function NeuralBackground({
  opacity = 0.7,
  centerX = 0.82,
  centerY = 0.5,
  speed = 1,
  scale = 1,
  backdrop = true,
}: Props) {
  const ref = useRef<HTMLCanvasElement>(null);

  useEffect(() => {
    const canvas = ref.current;
    const ctx = canvas?.getContext("2d");
    if (!canvas || !ctx) return;

    const outer = sphere(230, 1, 0.14);
    const inner = sphere(130, 0.45, 0.2);
    const layers = [
      { pts: outer, edges: mesh(outer, 5), color: "150,140,255", spin: 1, alpha: 0.45 },
      { pts: inner, edges: mesh(inner, 6), color: "205,195,255", spin: -1.6, alpha: 0.6 },
    ];
    const tags = sphere(34, 1.3, 0.5).map((p, i) => ({
      p,
      text: String(Math.floor(100000 + Math.random() * 900000)),
      pink: i % 5 === 0,
    }));
    const stars = Array.from({ length: 110 }, () => [Math.random(), Math.random(), Math.random()]);

    let w = 0;
    let h = 0;
    let frame = 0;
    const still = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

    const draw = (ms: number) => {
      const t = (ms / 1000) * speed;
      const R = Math.min(w, h) * 0.38 * scale;
      const cx = w * centerX;
      const cy = h * centerY;

      const project = ([x, y, z]: P, spin: number) => {
        const a = t * 0.09 * spin;
        const rx = x * Math.cos(a) - z * Math.sin(a);
        const rz = x * Math.sin(a) + z * Math.cos(a);
        const ry = y * Math.cos(0.3) - rz * Math.sin(0.3);
        const d = y * Math.sin(0.3) + rz * Math.cos(0.3);
        const s = 3 / (3 - d);
        return { x: cx + rx * R * s, y: cy + ry * R * s, d: Math.max(0, Math.min(1, (d + 1) / 2)) };
      };

      const line = (a: { x: number; y: number }, b: { x: number; y: number }, style: string) => {
        ctx.strokeStyle = style;
        ctx.beginPath();
        ctx.moveTo(a.x, a.y);
        ctx.lineTo(b.x, b.y);
        ctx.stroke();
      };

      const dot = (x: number, y: number, r: number, style: string | CanvasGradient) => {
        ctx.fillStyle = style;
        ctx.beginPath();
        ctx.arc(x, y, r, 0, Math.PI * 2);
        ctx.fill();
      };

      ctx.clearRect(0, 0, w, h);
      ctx.lineWidth = 0.7;

      for (const [x, y, z] of stars) {
        dot(x * w, ((((y - t * 0.004 * (z + 0.3)) % 1) + 1) % 1) * h, z * 1.4, "rgba(170,190,255,0.5)");
      }

      const glow = ctx.createRadialGradient(cx, cy, 0, cx, cy, R);
      glow.addColorStop(0, "rgba(110,100,255,0.28)");
      glow.addColorStop(1, "rgba(110,100,255,0)");
      dot(cx, cy, R, glow);

      for (const { pts, edges, color, spin, alpha } of layers) {
        const v = pts.map((p) => project(p, spin));
        for (const [i, j] of edges) {
          line(v[i], v[j], `rgba(${color},${alpha * (0.2 + 0.8 * v[i].d)})`);
        }
        for (const p of v) dot(p.x, p.y, 0.6 + p.d * 1.4, `rgba(235,235,255,${0.25 + 0.7 * p.d})`);

        // light pulses travelling along a few edges
        for (let n = 0; n < 14; n++) {
          const [i, j] = edges[(n * 47) % edges.length];
          const k = (t * 0.45 + n / 14) % 1;
          const x = v[i].x + (v[j].x - v[i].x) * k;
          const y = v[i].y + (v[j].y - v[i].y) * k;
          line(v[i], { x, y }, "rgba(60,190,255,0.9)");
          dot(x, y, 1.8, "#8fe3ff");
        }
      }

      ctx.font = "10px ui-monospace, monospace";
      ctx.textBaseline = "middle";
      for (const { p, text, pink } of tags) {
        const q = project(p, 0.6);
        const c = pink ? "255,50,160" : "170,185,255";
        const a = 0.15 + 0.6 * q.d;
        ctx.strokeStyle = `rgba(${c},${a})`;
        ctx.strokeRect(q.x, q.y - 8, 48, 16);
        ctx.fillStyle = `rgba(${c},${a})`;
        ctx.fillText(text, q.x + 6, q.y);
      }
    };

    const loop = (ms: number) => {
      draw(ms);
      frame = requestAnimationFrame(loop);
    };

    const resize = () => {
      const dpr = Math.min(window.devicePixelRatio || 1, 2);
      w = window.innerWidth;
      h = window.innerHeight;
      canvas.width = w * dpr;
      canvas.height = h * dpr;
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      if (still) draw(0);
    };

    resize();
    window.addEventListener("resize", resize);
    if (!still) frame = requestAnimationFrame(loop);

    return () => {
      cancelAnimationFrame(frame);
      window.removeEventListener("resize", resize);
    };
  }, [centerX, centerY, speed, scale]);

  return (
    <canvas
      ref={ref}
      aria-hidden="true"
      style={{
        position: "fixed",
        inset: 0,
        width: "100%",
        height: "100%",
        zIndex: 0,
        pointerEvents: "none",
        opacity,
        background: backdrop ? "radial-gradient(ellipse at top left, #0a0f45, #050714 65%)" : "transparent",
      }}
    />
  );
}