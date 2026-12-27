// Full-screen viewer: swipe between photos and videos, pinch to zoom, PDF pages, save or share.
import { useEffect, useRef, useState } from 'preact/hooks';
import { itemById, tabIndexOf, tabItems, type Item, type Tab } from './db';
import { source } from './store';
import { guessMime } from './source';
import { back, Button, bytes, dateTime, describe, go, Icon, rich, useThumb } from './ui';

function Photo({ item, active, onZoom }: { item: Item; active: boolean; onZoom: (zoomed: boolean) => void }) {
  const small = useThumb(item);
  const [loaded, setLoaded] = useState(false);
  const [failed, setFailed] = useState(false);
  const frame = useRef<HTMLDivElement>(null);
  const zoom = useRef({ scale: 1, x: 0, y: 0 });
  const touches = useRef(new Map<number, { x: number; y: number }>());
  const lastTap = useRef(0);
  const paint = () => {
    const { scale, x, y } = zoom.current;
    frame.current!.style.transform = `translate(${x}px, ${y}px) scale(${scale})`;
    onZoom(scale > 1.02);
  };
  const reset = () => { zoom.current = { scale: 1, x: 0, y: 0 }; if (frame.current) paint(); };
  useEffect(() => { if (!active) reset(); }, [active]);
  const move = (e: PointerEvent) => {
    const known = touches.current.get(e.pointerId);
    if (!known) return;
    const others = [...touches.current].filter(([id]) => id !== e.pointerId).map(([, p]) => p);
    const z = zoom.current;
    if (others.length) {
      const before = Math.hypot(known.x - others[0].x, known.y - others[0].y);
      const after = Math.hypot(e.clientX - others[0].x, e.clientY - others[0].y);
      z.scale = Math.min(6, Math.max(1, z.scale * (after / Math.max(1, before))));
    } else if (z.scale > 1.02) {
      z.x += e.clientX - known.x;
      z.y += e.clientY - known.y;
    }
    if (z.scale <= 1.02) z.x = z.y = 0;
    touches.current.set(e.pointerId, { x: e.clientX, y: e.clientY });
    paint();
  };
  const lift = (e: PointerEvent) => { touches.current.delete(e.pointerId); };
  const url = source.mediaUrl(item);
  return (
    <div class="photo" onPointerDown={e => {
      touches.current.set(e.pointerId, { x: e.clientX, y: e.clientY });
      if (touches.current.size === 1) {
        if (e.timeStamp - lastTap.current < 280) { zoom.current = zoom.current.scale > 1 ? { scale: 1, x: 0, y: 0 } : { scale: 2.5, x: 0, y: 0 }; paint(); }
        lastTap.current = e.timeStamp;
      }
    }} onPointerMove={move} onPointerUp={lift} onPointerCancel={lift}>
      <div class="zoom" ref={frame}>
        {small && !loaded && <img src={small} class="preview" alt="" />}
        {url && !failed && <img src={url} class={loaded ? 'full on' : 'full'} alt={item.text || 'Photo'} onLoad={() => setLoaded(true)} onError={() => setFailed(true)} />}
      </div>
      {failed && <p class="notice">The full photo could not be loaded. Check your connection.</p>}
    </div>
  );
}

function Video({ item, active }: { item: Item; active: boolean }) {
  const poster = useThumb(item);
  const video = useRef<HTMLVideoElement>(null);
  const [failed, setFailed] = useState(false);
  useEffect(() => { if (active) video.current?.play().catch(() => {}); else video.current?.pause(); }, [active]);
  if (!active) return poster ? <img src={poster} class="preview" alt="" /> : null;
  return (
    <>
      <video ref={video} src={source.mediaUrl(item)!} poster={poster} controls playsInline loop={item.kind === 'gif'} preload="metadata" onError={() => setFailed(true)} />
      {failed && <p class="notice">This video could not be played. You can still save it with the share button.</p>}
    </>
  );
}

function Pdf({ item }: { item: Item }) {
  const holder = useRef<HTMLDivElement>(null);
  const [state, setState] = useState('Opening…');
  useEffect(() => {
    let live = true, close = () => {};
    (async () => {
      const [pdfjs, worker] = await Promise.all([import('pdfjs-dist'), import('pdfjs-dist/build/pdf.worker.min.mjs?url')]);
      pdfjs.GlobalWorkerOptions.workerSrc = worker.default;
      const response = await fetch(source.mediaUrl(item)!);
      if (!response.ok) throw new Error(String(response.status));
      const task = pdfjs.getDocument({ data: await response.arrayBuffer() });
      const pdf = await task.promise;
      if (!live) return void task.destroy();
      const first = (await pdf.getPage(1)).getViewport({ scale: 1 });
      const width = holder.current!.clientWidth - 16, dense = Math.min(3, devicePixelRatio);
      const observer = new IntersectionObserver(entries => entries.forEach(async entry => {
        const canvas = entry.target as HTMLCanvasElement;
        if (!entry.isIntersecting) { canvas.width = canvas.height = 0; canvas.dataset.drawn = ''; return; }
        if (canvas.dataset.drawn) return;
        canvas.dataset.drawn = '1';
        const page = await pdf.getPage(Number(canvas.dataset.page));
        const viewport = page.getViewport({ scale: (width / page.getViewport({ scale: 1 }).width) * dense });
        canvas.width = viewport.width;
        canvas.height = viewport.height;
        canvas.style.aspectRatio = `${viewport.width}/${viewport.height}`;
        await page.render({ canvas, viewport } as any).promise.catch(() => {});
      }), { root: holder.current, rootMargin: '600px' });
      for (let n = 1; n <= pdf.numPages; n++) {
        const canvas = document.createElement('canvas');
        canvas.dataset.page = String(n);
        canvas.style.aspectRatio = `${first.width}/${first.height}`;
        holder.current!.append(canvas);
        observer.observe(canvas);
      }
      setState('');
      close = () => { observer.disconnect(); void task.destroy(); };
    })().catch(() => { if (live) setState('This PDF could not be opened here. Use the share button to open it in another app.'); });
    return () => { live = false; close(); };
  }, [item.id]);
  return <div class="pdf" ref={holder}>{state && <p class="notice">{state}</p>}</div>;
}

function Other({ item, onShare }: { item: Item; onShare: () => void }) {
  return <div class="other"><span class={`fileicon big ${item.ext}`}>{(item.ext || 'file').slice(0, 4)}</span><b>{item.media_name || 'Document'}</b>
    <small>{bytes(item.size ?? 0)}</small><button class="primary" onClick={onShare}><Icon name="share" size={18} /> Open in another app</button></div>;
}

async function share(item: Item) {
  const response = await fetch(source.mediaUrl(item)!);
  if (!response.ok) throw new Error('Download failed');
  const name = item.media_name || `WhatsApp ${dateTime(item.ts).replace(/[:,]/g, '')}.${item.ext}`;
  const file = new File([await response.blob()], name, { type: item.mime?.split(';')[0] || guessMime(item.ext) });
  if (navigator.canShare?.({ files: [file] })) return navigator.share({ files: [file] });
  const link = Object.assign(document.createElement('a'), { href: URL.createObjectURL(file), download: name });
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 30000);
}

export function Viewer({ id, chatId }: { id: number; chatId: number | null }) {
  const [opened, setOpened] = useState<Item | null>(null);
  const [place, setPlace] = useState<{ index: number; tab: Tab } | null>(null);
  const [around, setAround] = useState<Record<number, Item>>({});
  const [zoomed, setZoomed] = useState(false);
  const [bare, setBare] = useState(false);
  const [message, setMessage] = useState('');
  const strip = useRef<HTMLDivElement>(null);
  const swipe = useRef<{ x: number; y: number; dx: number; dy: number; axis: '' | 'x' | 'y' } | null>(null);

  useEffect(() => { void (async () => {
    const found = await itemById(id);
    if (!found) return;
    setOpened(found);
    if (['image', 'video', 'gif'].includes(found.kind)) setPlace({ index: await tabIndexOf(found, chatId), tab: 'media' });
  })(); }, [id, chatId]);

  useEffect(() => {
    if (!place) return;
    const start = Math.max(0, place.index - 2);
    let live = true;
    tabItems(chatId, place.tab, start, 5).then(items => {
      if (!live) return;
      setAround(Object.fromEntries(items.map((it, i) => [start + i, it])));
    });
    return () => { live = false; };
  }, [place]);

  const item = (place && around[place.index]) || opened;
  if (!item) return <section class="screen viewer" />;
  const visual = ['image', 'video', 'gif', 'sticker'].includes(item.kind);
  // Newest first in the gallery, so swiping left goes back in time, as in WhatsApp's media view.
  const slide = (by: number) => { if (place && around[place.index + by]) { setZoomed(false); setPlace({ ...place, index: place.index + by }); } };
  const shift = (x: number, y = 0, animate = false) => {
    strip.current!.style.transition = animate ? 'transform .22s ease-out' : 'none';
    strip.current!.style.transform = `translate(${x}px, ${y}px)`;
  };
  const doShare = () => { setMessage('Preparing…'); share(item).then(() => setMessage(''), e => setMessage(e?.name === 'AbortError' ? '' : 'Could not get this file. Check your connection.')); };

  return (
    <section class={`screen viewer ${bare ? 'bare' : ''}`}>
      <header class="bar">
        <Button icon="back" label="Close" onClick={back} />
        <div class="title"><span><b>{item.from_me ? 'You' : item.sender_name ?? item.chat_name}</b><small>{dateTime(item.ts)}</small></span></div>
        <Button icon="chat" label="Show in chat" onClick={() => go(`/chat/${item.chat}?at=${item.pos}`)} />
        {item.media && <Button icon="share" label="Save or share" onClick={doShare} />}
      </header>
      {visual ? (
        <div class="stage"
          onPointerDown={e => { if (!zoomed && e.isPrimary && !(e.target as HTMLElement).closest('video')) swipe.current = { x: e.clientX, y: e.clientY, dx: 0, dy: 0, axis: '' }; }}
          onPointerMove={e => {
            const s = swipe.current;
            if (!s || zoomed || !e.isPrimary) return;
            s.dx = e.clientX - s.x; s.dy = e.clientY - s.y;
            if (!s.axis && Math.hypot(s.dx, s.dy) > 8) s.axis = Math.abs(s.dx) > Math.abs(s.dy) ? 'x' : 'y';
            if (s.axis === 'x') shift(place && around[place.index + (s.dx < 0 ? 1 : -1)] ? s.dx : s.dx / 4);
            else if (s.axis === 'y' && s.dy > 0) shift(0, s.dy);
          }}
          onPointerUp={() => {
            const s = swipe.current;
            swipe.current = null;
            if (!s) return;
            if (!s.axis) return void (item.kind === 'image' && setTimeout(() => setBare(b => !b), 0));
            if (s.axis === 'y') return s.dy > 110 ? back() : shift(0, 0, true);
            const by = s.dx < -60 ? 1 : s.dx > 60 ? -1 : 0;
            shift(0, 0, !by);
            if (by) slide(by);
          }}
          onPointerCancel={() => { swipe.current = null; shift(0, 0, true); }}>
          <div class="strip" ref={strip}>
            {(place ? [-1, 0, 1] : [0]).map(offset => {
              const it = offset === 0 ? item : place && around[place.index + offset];
              return it && <div key={(place?.index ?? 0) + offset} class="slide" style={{ left: `${offset * 100}%` }}>
                {!it.media ? <p class="notice">{describe(it.kind, '')} was not on the phone at backup time.</p>
                  : it.kind === 'image' || it.kind === 'sticker' ? <Photo item={it} active={offset === 0} onZoom={setZoomed} />
                    : <Video item={it} active={offset === 0} />}</div>;
            })}
          </div>
          <button class="step prev" aria-label="Newer" onClick={() => slide(-1)}><Icon name="back" /></button>
          <button class="step next" aria-label="Older" onClick={() => slide(1)}><Icon name="right" /></button>
        </div>
      ) : item.ext === 'pdf' ? <Pdf item={item} /> : <Other item={item} onShare={doShare} />}
      {(item.text || message) && <footer class="caption">{message || rich(item.text)}</footer>}
    </section>
  );
}
