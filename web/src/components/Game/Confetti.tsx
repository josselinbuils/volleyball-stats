import { useEffect, useRef } from 'react';
import { calm } from '@/components/Game/helpers/motion';

const PIECES = 130;
const FALL_S = 4;
const COLORS = ['#fbbf24', '#ef4444', '#22c55e', '#3b82f6', '#ec4899', '#ffffff'];

/** Paper falling over its parent for a match won; nothing when motion is reduced. */
export function Confetti() {
  const canvas = useRef<HTMLCanvasElement>(null);
  useEffect(() => {
    const el = canvas.current;
    const g = el?.getContext('2d');
    if (!el || !g || calm()) {
      return;
    }
    const scale = Math.min(devicePixelRatio, 2);
    const [width, height] = [el.clientWidth, el.clientHeight];
    el.width = width * scale;
    el.height = height * scale;
    const pieces = Array.from({ length: PIECES }, (_, k) => ({
      x: Math.random() * width,
      wait: Math.random() * 1.2,
      speed: height * (0.35 + 0.35 * Math.random()),
      sway: 10 + 25 * Math.random(),
      turn: 2 + 5 * Math.random(),
      size: 6 + 6 * Math.random(),
      phase: Math.random() * 2 * Math.PI,
      color: COLORS[k % COLORS.length],
    }));
    const from = performance.now();
    let id = 0;
    const draw = (now: number) => {
      const s = (now - from) / 1000;
      g.setTransform(scale, 0, 0, scale, 0, 0);
      g.clearRect(0, 0, width, height);
      g.globalAlpha = Math.min(1, Math.max(0, FALL_S - s));
      for (const p of pieces) {
        const t = s - p.wait;
        if (t > 0) {
          const angle = p.phase + p.turn * t;
          g.save();
          g.translate(p.x + p.sway * Math.sin(angle * 0.6), p.speed * t - 20);
          g.rotate(angle * 0.5);
          // Seen flat then edge on as it turns over.
          g.scale(1, Math.cos(angle));
          g.fillStyle = p.color;
          g.fillRect(-p.size / 2, -p.size / 3, p.size, p.size * 0.66);
          g.restore();
        }
      }
      if (s < FALL_S) {
        id = requestAnimationFrame(draw);
      }
    };
    id = requestAnimationFrame(draw);
    return () => cancelAnimationFrame(id);
  }, []);
  return <canvas ref={canvas} aria-hidden className="pointer-events-none absolute inset-0 size-full" />;
}
