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
  const holder = useRef<HTMLDivElement>(null), id = useRef(0);
  useEffect(() => {
    if (!able) return;
    const box = holder.current!, canvas = document.createElement('canvas'), mine = id.current = ++count, w = ready();
    const size = () => ({ width: Math.max(1, Math.round(box.clientWidth * 1.5)), height: Math.max(1, Math.round(box.clientHeight * 1.5)) });
    const heard = ({ data }: MessageEvent) => { if (data.id === mine) { if (data.failed) canvas.remove(); else canvas.classList.add('on'); } };
    w.addEventListener('message', heard);
    box.append(canvas);
    const off = canvas.transferControlToOffscreen();
    w.postMessage({ id: mine, canvas: off, on: true, ...size() }, [off]);
    let first = true;
    const watch = new ResizeObserver(() => { if (first) first = false; else w.postMessage({ id: mine, ...size() }); });
    watch.observe(box);
    return () => { watch.disconnect(); w.removeEventListener('message', heard); w.postMessage({ gone: mine }); canvas.remove(); };
  }, []);
  // A covered screen rests, but only once it has slid out of sight.
  useEffect(() => {
    const timer = setTimeout(() => worker?.postMessage({ id: id.current, on }), on ? 0 : 420);
    return () => clearTimeout(timer);
  }, [on]);
  return <div class="flow" aria-hidden="true" ref={holder} />;
}
