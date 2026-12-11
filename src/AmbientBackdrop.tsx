import { useEffect, useRef } from "react";
import { ambientLevel } from "./ambientAudio";
import "./AmbientBackdrop.css";

export default function AmbientBackdrop() {
  const surface = useRef<HTMLCanvasElement>(null);

  useEffect(() => {
    const canvas = surface.current;
    const paint = canvas?.getContext("2d");
    if (!canvas || !paint) return;
    const reduced = matchMedia("(prefers-reduced-motion: reduce)");
    let clock = 0;
    let level = 0;
    let last = performance.now();
    let timer = 0;

    function draw() {
      if (!canvas || !paint || document.hidden) return;
      const width = canvas.width, height = canvas.height;
      const now = performance.now();
      const dt = Math.min((now - last) / 1000, 0.2);
      last = now;
      const signal = reduced.matches ? 0 : ambientLevel();
      level += (signal - level) * (1 - Math.exp(-dt * (signal > level ? 9 : 2.8)));
      if (!reduced.matches) clock += dt * (0.15 + level * 0.6);
      paint.clearRect(0, 0, width, height);

      for (let ribbon = 0; ribbon < 2; ribbon++) {
        const top = ribbon === 0;
        const rgb = top ? "56,204,213" : "146,100,244";
        const phase = clock + ribbon * 2.1;
        const center = (top ? 0.8 : 0.18) + Math.sin(phase * 0.52) * 0.11;
        const y = (top ? 0.21 : 0.82) + Math.cos(phase * 0.42) * 0.05;
        const glow = paint.createRadialGradient(center * width, y * height, 0, center * width, y * height, width * 0.46);
        glow.addColorStop(0, `rgba(${rgb},${0.1 + level * 0.12})`);
        glow.addColorStop(1, `rgba(${rgb},0)`);
        paint.fillStyle = glow;
        paint.fillRect(0, 0, width, height);

        const ink = paint.createLinearGradient(0, 0, width, 0);
        ink.addColorStop(0, `rgba(${rgb},0.45)`);
        ink.addColorStop(0.48, `rgba(${rgb},0.12)`);
        ink.addColorStop(1, `rgba(${rgb},0.6)`);
        paint.strokeStyle = ink;
        paint.lineWidth = 0.8;
        for (let line = 0; line < 14; line++) {
          const position = line / 13;
          paint.globalAlpha = (0.13 + 0.28 * Math.sin(Math.PI * position)) * (0.86 + level * 0.8);
          paint.beginPath();
          for (let i = 0; i <= 64; i++) {
            const x = i / 64;
            const bend = Math.sin(x * 5.3 + phase * 0.7 + position * 0.75);
            const fold = Math.cos(x * 8.8 - phase * 0.55 - position * 1.6);
            const wave = y + bend * (0.105 + level * 0.065) + fold * (0.055 + level * 0.024)
              + (position - 0.5) * 0.09;
            if (i === 0) paint.moveTo(0, wave * height);
            else paint.lineTo(x * width, wave * height);
          }
          paint.stroke();
        }
        paint.globalAlpha = 1;
      }
      if (!reduced.matches) timer = window.setTimeout(draw, level > 0.03 ? 42 : 85);
    }

    function refresh() {
      window.clearTimeout(timer);
      if (!canvas || document.hidden) return;
      // Soft contours need little resolution, even on a large 4K monitor.
      const scale = Math.min(1, 1000 / Math.max(canvas.clientWidth, 1));
      canvas.width = Math.max(1, Math.round(canvas.clientWidth * scale));
      canvas.height = Math.max(1, Math.round(canvas.clientHeight * scale));
      if (reduced.matches) level = 0;
      last = performance.now();
      draw();
    }
    const resize = new ResizeObserver(refresh);
    resize.observe(canvas);
    document.addEventListener("visibilitychange", refresh);
    reduced.addEventListener("change", refresh);
    return () => {
      window.clearTimeout(timer);
      resize.disconnect();
      document.removeEventListener("visibilitychange", refresh);
      reduced.removeEventListener("change", refresh);
    };
  }, []);

  return <canvas ref={surface} aria-hidden="true" className="ambient-backdrop" />;
}
