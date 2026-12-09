// Studio Command background: a field of particle dots that drift in slow waves over the blueprint
// grid (the grid itself is CSS). Kept light for phones:
//  - one canvas, about 30 frames a second, device pixel ratio capped at 1.5;
//  - stops when the tab is hidden, when the hero scrolls out of view, or when the canvas leaves
//    the page (another view was drawn);
//  - with prefers-reduced-motion it draws a single still frame.

const SPACING = 15;
const FRAME_MS = 1000 / 30;
const reduced = () => matchMedia('(prefers-reduced-motion: reduce)').matches;

let canvas = null, ctx = null, raf = 0, last = 0, visible = true, width = 0, height = 0;
let resizeObserver = null, viewObserver = null;

function size() {
  if (!canvas) return;
  const box = canvas.getBoundingClientRect();
  const ratio = Math.min(window.devicePixelRatio || 1, 1.5);
  width = Math.max(1, Math.round(box.width));
  height = Math.max(1, Math.round(box.height));
  canvas.width = Math.round(width * ratio);
  canvas.height = Math.round(height * ratio);
  ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
  draw(performance.now());
}

function draw(now) {
  if (!ctx) return;
  const t = now / 1000;
  ctx.clearRect(0, 0, width, height);
  // Dots fade in toward the core side (left on wide screens, top on phones).
  const wide = width > height;
  for (let y = SPACING / 2; y < height; y += SPACING) {
    for (let x = SPACING / 2; x < width; x += SPACING) {
      const wave = Math.sin(x * 0.016 + t * 0.55) + Math.sin(y * 0.028 - t * 0.35 + x * 0.004);
      const lift = Math.sin(x * 0.01 - t * 0.4) * 5;
      const fade = wide ? 1 - x / width * 0.75 : 1 - y / height * 0.7;
      const alpha = (0.05 + 0.13 * (wave + 2) / 4) * fade;
      if (alpha < 0.03) continue;
      const mix = x / width; // cyan → violet → orange across the field
      ctx.fillStyle = mix < 0.5 ? `rgba(46,230,240,${alpha.toFixed(3)})`
        : mix < 0.82 ? `rgba(138,92,255,${alpha.toFixed(3)})` : `rgba(255,106,61,${(alpha * 0.9).toFixed(3)})`;
      const r = 0.7 + (wave + 2) * 0.22;
      ctx.fillRect(x - r / 2, y + lift - r / 2, r, r);
    }
  }
}

function loop(now) {
  raf = 0;
  if (!canvas || !canvas.isConnected) return stop();
  if (document.hidden || !visible) return; // resumed by visibilitychange / the observer
  if (now - last >= FRAME_MS) { last = now; draw(now); }
  raf = requestAnimationFrame(loop);
}

function start() {
  if (raf || reduced() || !canvas) return;
  raf = requestAnimationFrame(loop);
}

export function stop() {
  if (raf) cancelAnimationFrame(raf);
  raf = 0;
  resizeObserver?.disconnect();
  viewObserver?.disconnect();
  canvas = null; ctx = null;
}

/** Attach the field to a canvas (each Studio render makes a new one); stops the previous one. */
export function mount(element) {
  if (element === canvas) return;
  stop();
  if (!element?.getContext) return;
  canvas = element;
  ctx = canvas.getContext('2d');
  visible = true;
  resizeObserver = new ResizeObserver(size);
  resizeObserver.observe(canvas);
  viewObserver = new IntersectionObserver(([entry]) => { visible = entry.isIntersecting; if (visible) start(); });
  viewObserver.observe(canvas);
  size();
  start();
}

document.addEventListener('visibilitychange', () => { if (!document.hidden) start(); });
matchMedia('(prefers-reduced-motion: reduce)').addEventListener?.('change', () => { if (reduced()) { if (raf) cancelAnimationFrame(raf); raf = 0; draw(performance.now()); } else start(); });

/** For tests and QA: is the field animating right now? */
export const running = () => Boolean(raf);
