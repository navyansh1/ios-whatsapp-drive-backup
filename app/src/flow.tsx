// The flowing sky or water behind a screen. The still picture in style.css shows until it is ready, or when it cannot run.
import { effect } from '@preact/signals';
import { useEffect, useRef } from 'preact/hooks';
import { look } from './look';
import { BASE } from './source';

const able = typeof HTMLCanvasElement.prototype.transferControlToOffscreen === 'function';
const still = matchMedia('(prefers-reduced-motion: reduce)');
let worker: Worker | null = null, count = 0;

function ready() {
  if (worker) return worker;
  worker = new Worker(new URL('./flow.worker.ts', import.meta.url), { type: 'module' });
  const tell = () => {
    const { theme, mode } = document.documentElement.dataset, paper = getComputedStyle(document.documentElement).getPropertyValue('--paper').trim();
    worker!.postMessage({ still: still.matches, look: { url: `${BASE}look-${theme}-${mode}.webp`, paper: [1, 3, 5].map(i => parseInt(paper.slice(i, i + 2), 16) / 255) } });
  };
  new MutationObserver(tell).observe(document.documentElement, { attributeFilter: ['data-theme', 'data-mode'] });
  still.addEventListener('change', tell);
  document.addEventListener('visibilitychange', () => worker!.postMessage({ asleep: document.hidden }));
  effect(() => { void look.value; queueMicrotask(tell); });
  return worker;
}

export function Flow({ on = true }: { on?: boolean }) {
  const holder = useRef<HTMLDivElement>(null), id = useRef(0), shown = useRef(on);
  shown.current = on;
  useEffect(() => {
    if (!able) return;
    const box = holder.current!, w = ready();
    const size = () => ({ width: Math.max(1, Math.round(box.clientWidth * 1.5)), height: Math.max(1, Math.round(box.clientHeight * 1.5)) });
    let canvas: HTMLCanvasElement, first = true, tries = 5, timer = 0;
    const start = () => {
      canvas = document.createElement('canvas');
      box.append(canvas);
      const off = canvas.transferControlToOffscreen();
      w.postMessage({ id: id.current = ++count, canvas: off, on: shown.current, ...size() }, [off]);
    };
    const heard = ({ data }: MessageEvent) => {
      if (data.id !== id.current) return;
      if (!data.failed) return canvas.classList.add('on');
      canvas.remove();                                   // the still picture behind it stays
      if (data.again && tries-- > 0) timer = window.setTimeout(start, 1200);
    };
    w.addEventListener('message', heard);
    start();
    const watch = new ResizeObserver(() => { if (first) first = false; else w.postMessage({ id: id.current, ...size() }); });
    watch.observe(box);
    return () => { clearTimeout(timer); watch.disconnect(); w.removeEventListener('message', heard); w.postMessage({ gone: id.current }); canvas.remove(); };
  }, []);
  // A covered screen rests, but only once it has slid out of sight.
  useEffect(() => {
    const timer = setTimeout(() => worker?.postMessage({ id: id.current, on }), on ? 0 : 420);
    return () => clearTimeout(timer);
  }, [on]);
  return <div class="flow" aria-hidden="true" ref={holder} />;
}
