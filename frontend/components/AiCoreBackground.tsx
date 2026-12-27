"use client";

import { useEffect, useRef } from "react";

type Props = {
  opacity?: number;
  sidebarWidth?: number; // px covered by the sidebar (only on screens >= 1024px wide)
  contentWidth?: number; // max px width of the centered page content
  // Must match the NeuralBackground on the right so the streams land on its surface
  sphereX?: number;
  sphereY?: number;
  sphereScale?: number;
};

type Pt = { x: number; y: number };

const bezier = (a: Pt, b: Pt, c: Pt, d: Pt, k: number): Pt => {
  const u = 1 - k;
  const w0 = u * u * u;
  const w1 = 3 * u * u * k;
  const w2 = 3 * u * k * k;
  const w3 = k * k * k;
  return { x: w0 * a.x + w1 * b.x + w2 * c.x + w3 * d.x, y: w0 * a.y + w1 * b.y + w2 * c.y + w3 * d.y };
};

export default function AiCoreBackground({
  opacity = 0.8,
  sidebarWidth = 256,
  contentWidth = 1152,
  sphereX = 0.82,
  sphereY = 0.5,
  sphereScale = 0.38,
}: Props) {
  const ref = useRef<HTMLCanvasElement>(null);

  useEffect(() => {
    const canvas = ref.current;
    const ctx = canvas?.getContext("2d");
    if (!canvas || !ctx) return;

    // two lobes of particles that read as a brain
    const brain = Array.from({ length: 520 }, (_, i) => {
      const side = i % 2 ? 1 : -1;
      const a = Math.random() * Math.PI * 2;
      const r = Math.sqrt(Math.random());
      return { x: side * (0.22 + Math.cos(a) * r * 0.25), y: Math.sin(a) * r * 0.36, phase: Math.random() * 6.28 };
    });

    // drifting constellation that fills the whole screen
    const nodes = Array.from({ length: 95 }, () => ({
      x: Math.random(),
      y: Math.random(),
      phase: Math.random() * 6.28,
      speed: 0.15 + Math.random() * 0.25,
    }));

    // satellites orbiting the AI core
    const sats = Array.from({ length: 11 }, (_, i) => ({
      angle: (i / 11) * Math.PI * 2,
      radius: 1.45 + (i % 3) * 0.14,
      speed: (i % 2 ? 1 : -1) * (0.12 + (i % 4) * 0.03),
    }));

    // number tags that travel along the streams
    const tags = Array.from({ length: 16 }, (_, i) => ({
      stream: i % 7,
      offset: Math.random(),
      speed: 0.035 + Math.random() * 0.03,
      text: String(Math.floor(100000 + Math.random() * 900000)),
      pink: i % 4 === 0,
    }));

    let w = 0;
    let h = 0;
    let frame = 0;
    const still = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

    const draw = (ms: number) => {
      const t = ms / 1000;
      ctx.clearRect(0, 0, w, h);

      // Real layout: sidebar, then centered content. The free space on the left holds the core.
      const collapsed = document.documentElement.dataset.sidebar === "collapsed";
      const sb = collapsed || w < 1024 ? 0 : sidebarWidth;
      const cwMax = collapsed ? 1536 : contentWidth;
      const gap = Math.max(0, (w - sb - Math.min(cwMax, w - sb)) / 2);
      // Roomy layout: the core sits in the free space beside the content.
      // Tight layout (narrow window or no free space): a smaller, fainter core sits behind the content.
      const roomy = gap >= 150;
      const avail = Math.max(0, w - sb);
      const cx = roomy ? sb + gap / 2 : sb + avail * 0.16;
      const cy = h * 0.5;
      const R = roomy
        ? Math.max(70, Math.min(gap * 0.44, h * 0.32))
        : Math.max(40, Math.min(avail * 0.14, h * 0.2));
      const coreAlpha = roomy ? 1 : 0.55;

      // sphere on the right (same maths as NeuralBackground)
      const sx = w * sphereX;
      const sy = h * sphereY;
      const SR = Math.min(w, h) * sphereScale;

      // --- constellation: fills every empty corner
      const pos = nodes.map((n) => ({
        x: (n.x + Math.sin(t * n.speed * 0.4 + n.phase) * 0.018) * w,
        y: (n.y + Math.cos(t * n.speed * 0.35 + n.phase) * 0.018) * h,
      }));
      ctx.lineWidth = 0.6;
      const link = Math.max(120, Math.min(w, h) * 0.16);
      for (let i = 0; i < pos.length; i++) {
        for (let j = i + 1; j < pos.length; j++) {
          const d = Math.hypot(pos[i].x - pos[j].x, pos[i].y - pos[j].y);
          if (d < link) {
            ctx.strokeStyle = `rgba(110,140,255,${(1 - d / link) * 0.22})`;
            ctx.beginPath();
            ctx.moveTo(pos[i].x, pos[i].y);
            ctx.lineTo(pos[j].x, pos[j].y);
            ctx.stroke();
          }
        }
      }
      for (let i = 0; i < pos.length; i++) {
        ctx.fillStyle = `rgba(190,205,255,${0.3 + 0.3 * Math.sin(t * 1.2 + nodes[i].phase)})`;
        ctx.beginPath();
        ctx.arc(pos[i].x, pos[i].y, 1.3, 0, Math.PI * 2);
        ctx.fill();
      }

      // --- data streams from the core's circuit traces to the sphere surface
      const streams: { a: Pt; b: Pt; c: Pt; d: Pt }[] = [];
      for (let i = -3; i <= 3; i++) {
        const a = { x: cx + R * 1.9, y: cy + i * R * 0.18 + i * 14 };
        const theta = Math.PI + i * 0.2;
        const d = { x: sx + Math.cos(theta) * SR * 0.98, y: sy + Math.sin(theta) * SR * 0.98 };
        const dx = d.x - a.x;
        if (dx < 60) continue;
        streams.push({ a, b: { x: a.x + dx * 0.4, y: a.y }, c: { x: d.x - dx * 0.4, y: d.y }, d });
      }
      ctx.setLineDash([6, 10]);
      ctx.lineDashOffset = -t * 18;
      ctx.lineWidth = 1;
      streams.forEach((s, idx) => {
        ctx.strokeStyle = "rgba(100,160,255,0.22)";
        ctx.beginPath();
        ctx.moveTo(s.a.x, s.a.y);
        ctx.bezierCurveTo(s.b.x, s.b.y, s.c.x, s.c.y, s.d.x, s.d.y);
        ctx.stroke();
        void idx;
      });
      ctx.setLineDash([]);

      streams.forEach((s, idx) => {
        for (let p = 0; p < 2; p++) {
          const k = (t * 0.16 + idx * 0.13 + p * 0.5) % 1;
          // comet trail
          for (let q = 0; q < 12; q++) {
            const k0 = Math.max(0, k - q * 0.006);
            const k1 = Math.max(0, k - (q + 1) * 0.006);
            const p0 = bezier(s.a, s.b, s.c, s.d, k0);
            const p1 = bezier(s.a, s.b, s.c, s.d, k1);
            ctx.strokeStyle = `rgba(110,215,255,${0.9 * (1 - q / 12)})`;
            ctx.lineWidth = 1.8;
            ctx.beginPath();
            ctx.moveTo(p0.x, p0.y);
            ctx.lineTo(p1.x, p1.y);
            ctx.stroke();
          }
          const head = bezier(s.a, s.b, s.c, s.d, k);
          ctx.fillStyle = "#9fe9ff";
          ctx.beginPath();
          ctx.arc(head.x, head.y, 2.3, 0, Math.PI * 2);
          ctx.fill();
          if (k > 0.96) {
            ctx.fillStyle = `rgba(143,227,255,${(1 - k) * 12})`;
            ctx.beginPath();
            ctx.arc(s.d.x, s.d.y, 7, 0, Math.PI * 2);
            ctx.fill();
          }
        }
      });
      ctx.lineWidth = 1;

      // number tags drifting along the streams
      ctx.font = "10px ui-monospace, monospace";
      ctx.textAlign = "left";
      ctx.textBaseline = "middle";
      for (const tag of tags) {
        const s = streams[tag.stream % Math.max(1, streams.length)];
        if (!s) continue;
        const k = (tag.offset + t * tag.speed) % 1;
        const q = bezier(s.a, s.b, s.c, s.d, k);
        const fade = Math.sin(k * Math.PI);
        const c = tag.pink ? "255,70,170" : "160,185,255";
        ctx.strokeStyle = `rgba(${c},${0.65 * fade})`;
        ctx.strokeRect(q.x - 24, q.y - 18, 48, 16);
        ctx.fillStyle = `rgba(${c},${0.8 * fade})`;
        ctx.fillText(tag.text, q.x - 18, q.y - 10);
      }

      {
        ctx.save();
        ctx.globalAlpha = coreAlpha;
        const glow = ctx.createRadialGradient(cx, cy, 0, cx, cy, R * 1.6);
        glow.addColorStop(0, "rgba(120,60,255,0.55)");
        glow.addColorStop(0.5, "rgba(50,20,140,0.25)");
        glow.addColorStop(1, "rgba(50,20,140,0)");
        ctx.fillStyle = glow;
        ctx.fillRect(cx - R * 1.6, cy - R * 1.6, R * 3.2, R * 3.2);

        // circuit traces on both sides of the core
        for (let i = -3; i <= 3; i++) {
          for (const dir of [-1, 1]) {
            const y = cy + i * R * 0.18;
            const x0 = cx + dir * R * 1.05;
            const x1 = cx + dir * R * 1.3;
            const x2 = cx + dir * R * 1.9;
            const y2 = y + i * 14;
            ctx.strokeStyle = "rgba(80,130,255,0.3)";
            ctx.beginPath();
            ctx.moveTo(x0, y);
            ctx.lineTo(x1, y);
            ctx.lineTo(x1 + dir * 14, y2);
            ctx.lineTo(x2, y2);
            ctx.stroke();
            const k = (t * 0.35 + i * 0.17 + 1) % 1;
            ctx.fillStyle = "#7fd4ff";
            ctx.fillRect(x2 + (x1 - x2) * k, y2 - 1, 8, 2);
          }
        }

        // orbiting satellites linked to the core
        for (const sat of sats) {
          const a = sat.angle + t * sat.speed;
          const x = cx + Math.cos(a) * R * sat.radius;
          const y = cy + Math.sin(a) * R * sat.radius * 0.8;
          ctx.strokeStyle = "rgba(150,140,255,0.16)";
          ctx.beginPath();
          ctx.moveTo(cx, cy);
          ctx.lineTo(x, y);
          ctx.stroke();
          ctx.fillStyle = "#b9b0ff";
          ctx.beginPath();
          ctx.arc(x, y, 2.4, 0, Math.PI * 2);
          ctx.fill();
        }

        // wavy energy rings
        for (let n = 0; n < 9; n++) {
          ctx.strokeStyle = `rgba(${170 + n * 8},${160 + n * 8},255,${0.5 - n * 0.04})`;
          ctx.beginPath();
          for (let s = 0; s <= 180; s++) {
            const a = (s / 180) * Math.PI * 2;
            const wave =
              Math.sin(a * 3 + t * 0.9 + n * 0.35) * 0.04 + Math.sin(a * 7 - t * 1.3 + n * 0.2) * 0.025;
            const r = R * (0.95 + n * 0.022 + wave);
            ctx.lineTo(cx + Math.cos(a) * r, cy + Math.sin(a) * r);
          }
          ctx.stroke();
        }

        const pulse = 1 + Math.sin(t * 1.5) * 0.025;
        for (const p of brain) {
          ctx.fillStyle = `rgba(200,160,255,${0.45 + 0.4 * Math.sin(t * 2 + p.phase)})`;
          ctx.fillRect(cx + p.x * R * 1.25 * pulse, cy + p.y * R * 1.25 * pulse, 1.6, 1.6);
        }

        ctx.font = `600 ${R * 0.42}px system-ui, sans-serif`;
        ctx.textAlign = "center";
        ctx.textBaseline = "middle";
        ctx.shadowColor = "#2f9bff";
        ctx.shadowBlur = 24;
        ctx.fillStyle = "#e6f4ff";
        ctx.fillText("AI", cx, cy);
        ctx.shadowBlur = 0;
        ctx.restore();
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
  }, [sidebarWidth, contentWidth, sphereX, sphereY, sphereScale]);

  return (
    <canvas
      ref={ref}
      aria-hidden="true"
      style={{ position: "fixed", inset: 0, width: "100%", height: "100%", zIndex: 0, pointerEvents: "none", opacity }}
    />
  );
}