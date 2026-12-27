// Documents, opened right here: PDF, Word and PowerPoint (as the PDF copy made on the Mac), spreadsheets,
// text and code, notebooks, archives, pictures and sound. Anything else can be handed to another app.
import type { ComponentChildren } from 'preact';
import 'pdfjs-dist/legacy/web/pdf_viewer.css';
import { useEffect, useRef, useState } from 'preact/hooks';
import { itemById, type Item } from './db';
import { ask, native } from './native';
import { player, sound } from './player';
import { forNative, ShareButton, shareable, type Shareable } from './share';
import { BASE, guessMime } from './source';
import { source } from './store';
import { t } from './words';
import { back, Button, bytes, date, fileName, Glide, go, Icon, Loading, typeOf } from './ui';

interface File { name: string; ext: string; size: number; url: string | null; pdf: string | null; item?: Item }
const SHEETS = ['xlsx', 'xls', 'xlsm', 'xlsb', 'csv', 'tsv', 'ods', 'numbers'];
const TEXT = ['txt', 'md', 'log', 'json', 'xml', 'html', 'htm', 'css', 'js', 'ts', 'jsx', 'tsx', 'py', 'java', 'c', 'h', 'cpp', 'cs', 'go', 'rs', 'rb', 'php',
  'kt', 'swift', 'sql', 'sh', 'bat', 'yml', 'yaml', 'ini', 'cfg', 'conf', 'env', 'srt', 'vtt', 'vcf', 'ics', 'tex', 'r', 'm', 'gradle', 'properties', 'svg'];
const SOUND = ['mp3', 'm4a', 'aac', 'wav', 'ogg', 'opus', 'flac', 'amr'];
const PICTURES = ['jpg', 'jpeg', 'png', 'webp', 'gif', 'heic', 'heif', 'bmp', 'tif', 'tiff', 'avif'];
const VIDEOS = ['mp4', 'mov', 'm4v', 'webm', '3gp'];
const endingOf = (name: string) => (/\.([A-Za-z0-9]{1,9})$/.exec(name)?.[1] ?? '').toLowerCase();

async function contentOf(url: string, onPart: (part: number) => void) {
  const response = await fetch(url);
  if (!response.ok) throw new Error(String(response.status));
  const total = Number(response.headers.get('Content-Length')) || 0;
  if (!response.body || total < 4e5) return response.arrayBuffer();
  const whole = new Uint8Array(total), reader = response.body.getReader();
  for (let got = 0; ;) {
    const { done, value } = await reader.read();
    if (done) return whole.buffer;
    whole.set(value, got);
    got += value.length;
    onPart(got / total);
  }
}
/** Runs a loader for a file and says how it is going. */
function useLoaded<T>(url: string | null, work: (data: ArrayBuffer) => T | Promise<T>): { value?: T; failed: boolean; part?: number } {
  const [state, setState] = useState<{ value?: T; failed: boolean; part?: number }>({ failed: !url });
  useEffect(() => {
    let live = true;
    setState({ failed: !url });
    if (url) contentOf(url, part => { if (live) setState(now => (now.value ? now : { failed: false, part })); }).then(work).then(value => { if (live) setState({ value, failed: false }); }, () => { if (live) setState({ failed: true }); });
    return () => { live = false; };
  }, [url]);
  return state;
}
const Waiting = ({ part }: { part?: number }) => <div class="filewait"><Loading label={part && part > 0.98 ? t('Opening') : t('Loading file')} part={part && part <= 0.98 ? part : undefined} /></div>;

// --- PDF: Mozilla's viewer, so text can be selected, links work and pinching stays sharp -----------
function Pdf({ url, onPages }: { url: string; onPages: (text: string) => void }) {
  const box = useRef<HTMLDivElement>(null);
  const [state, setState] = useState<'loading' | 'ready' | 'failed'>('loading');
  const [part, setPart] = useState(0);
  const [page, setPage] = useState({ at: 1, of: 0 });
  const [moving, setMoving] = useState(false);
  useEffect(() => {
    const stop = new AbortController();
    let close = () => {};
    void (async () => {
      const [pdf, worker] = await Promise.all([import('pdfjs-dist/legacy/build/pdf.mjs'), import('pdfjs-dist/legacy/build/pdf.worker.min.mjs?url')]);
      const view = await import('pdfjs-dist/legacy/web/pdf_viewer.mjs');         // expects the part above to be there
      if (stop.signal.aborted) return;
      pdf.GlobalWorkerOptions.workerSrc = worker.default;
      const parts = new URL(`${BASE}pdf/`, location.href).href;
      const task = pdf.getDocument({ url, cMapUrl: `${parts}cmaps/`, standardFontDataUrl: `${parts}standard_fonts/`, wasmUrl: `${parts}wasm/`, iccUrl: `${parts}iccs/` });
      task.onProgress = ({ loaded, total }: { loaded: number; total: number }) => { if (total && !stop.signal.aborted) setPart(loaded / total); };
      close = () => { void task.destroy(); };
      const file = await task.promise;
      if (stop.signal.aborted) return;
      const container = box.current!, eventBus = new view.EventBus();
      const links = new view.PDFLinkService({ eventBus, externalLinkTarget: view.LinkTarget.BLANK, externalLinkRel: 'noopener noreferrer' });
      const pages = new view.PDFViewer({ container, viewer: container.firstElementChild as HTMLDivElement, eventBus, linkService: links, removePageBorders: true });
      links.setViewer(pages);
      let fit = 1, timer = 0;
      eventBus.on('pagesinit', () => {
        pages.currentScaleValue = 'page-width';
        fit = pages.currentScale;
        setState('ready');
        setPage({ at: 1, of: file.numPages });
        onPages(file.numPages === 1 ? t('1 page') : t('{0} pages', file.numPages));
      });
      eventBus.on('pagechanging', ({ pageNumber }: { pageNumber: number }) => setPage({ at: pageNumber, of: file.numPages }));
      pages.setDocument(file);
      links.setDocument(file);
      const zoom = (factor: number, origin: number[], soon: boolean) => {
        const next = Math.min(fit * 6, Math.max(fit, pages.currentScale * factor));
        if (Math.abs(next - pages.currentScale) > 1e-4) pages.updateScale({ scaleFactor: next / pages.currentScale, origin, drawingDelay: soon ? 0 : 300 });
      };
      new pdf.TouchManager({ container, signal: stop.signal, onPinching: (origin: number[], before: number, now: number) => zoom(now / before, origin, false) });
      let last = 0;
      container.addEventListener('click', event => {
        if (event.timeStamp - last < 300) { zoom(pages.currentScale > fit * 1.1 ? fit / pages.currentScale : 2.2, [event.clientX, event.clientY], true); last = 0; } else last = event.timeStamp;
      }, { signal: stop.signal });
      container.addEventListener('scroll', () => { setMoving(true); clearTimeout(timer); timer = window.setTimeout(() => setMoving(false), 1100); }, { signal: stop.signal, passive: true });
      let width = container.clientWidth;
      const watch = new ResizeObserver(() => {
        if (container.clientWidth === width || !pages.pagesCount) return;
        width = container.clientWidth;
        pages.currentScaleValue = 'page-width';
        fit = pages.currentScale;
      });
      watch.observe(container);
      close = () => { watch.disconnect(); clearTimeout(timer); pages.setDocument(null as never); void task.destroy(); };
      if (stop.signal.aborted) close();
    })().catch(() => { if (!stop.signal.aborted) setState('failed'); });
    return () => { stop.abort(); close(); };
  }, [url]);
  return (
    <div class="pdf">
      <div class="pdfscroll" ref={box}><div class="pdfViewer" /></div>
      {state === 'loading' && <Waiting part={part} />}
      {state === 'failed' && <p class="empty over">{t('This PDF could not be opened. It may need a password, or the phone is offline. You can still share it to another app.')}</p>}
      {page.of > 1 && <span class={`pagecount ${moving ? 'on' : ''}`}>{t('{0} of {1}', page.at, page.of)}</span>}
    </div>
  );
}

// --- spreadsheets --------------------------------------------------------------------------------
const ROWS = 200;
function Sheet({ url, onPages }: { url: string; onPages: (text: string) => void }) {
  const { value, failed, part } = useLoaded(url, async data => {
    const xlsx = await import('xlsx');
    const book = xlsx.read(data, { dense: true, cellDates: true });
    return book.SheetNames.map(name => ({ name, rows: xlsx.utils.sheet_to_json<string[]>(book.Sheets[name], { header: 1, raw: false, defval: '', blankrows: true }) }));
  });
  const [open, setOpen] = useState('');
  const [shown, setShown] = useState(ROWS);
  useEffect(() => { if (value) { setOpen(value[0]?.name ?? ''); onPages(value.length === 1 ? t('1 sheet') : t('{0} sheets', value.length)); } }, [value]);
  if (failed) return <p class="empty">{t('This spreadsheet could not be read. You can still share it to another app.')}</p>;
  if (!value) return <Waiting part={part} />;
  const sheet = value.find(s => s.name === open) ?? value[0];
  if (!sheet) return <p class="empty">{t('This spreadsheet is empty.')}</p>;
  const columns = Math.min(100, sheet.rows.reduce((most, row) => Math.max(most, row.length), 1));
  const letter = (n: number): string => (n >= 26 ? letter(Math.floor(n / 26) - 1) : '') + String.fromCharCode(65 + (n % 26));
  return (
    <>
      {value.length > 1 && <Glide class="pills" label={t('Sheets')} value={sheet.name} items={value.map(s => ({ key: s.name, body: s.name }))}
        onPick={name => { setOpen(name); setShown(ROWS); }} />}
      <div class="sheet" key={sheet.name} onScroll={event => { const el = event.currentTarget; if (shown < sheet.rows.length && el.scrollHeight - el.scrollTop - el.clientHeight < 900) setShown(shown + ROWS); }}>
        <table><thead><tr><th />{Array.from({ length: columns }, (_, i) => <th key={i}>{letter(i)}</th>)}</tr></thead>
          <tbody>{sheet.rows.slice(0, shown).map((row, r) => <tr key={r}><th>{r + 1}</th>{Array.from({ length: columns }, (_, c) => {
            const cell = String(row[c] ?? '');
            return <td key={c} class={/^[-+$€£₹]?\s?[\d.,]+%?$/.test(cell) ? 'number' : ''}>{cell}</td>;
          })}</tr>)}</tbody></table></div>
    </>
  );
}

// --- text, code and notebooks --------------------------------------------------------------------
const PIECE = 120_000;
const decode = (data: ArrayBuffer) => { try { return new TextDecoder('utf-8', { fatal: true }).decode(data); } catch { return new TextDecoder('windows-1252').decode(data); } };
function Text({ url, ext }: { url: string; ext: string }) {
  const { value, failed, part } = useLoaded(url, data => {
    const text = decode(data);
    if (ext === 'json' && text.length < 2e6) try { return JSON.stringify(JSON.parse(text), null, 2); } catch { /* shown as it is */ }
    return text;
  });
  const [shown, setShown] = useState(PIECE);
  if (failed) return <p class="empty">{t('This file could not be loaded. Check your connection.')}</p>;
  if (value == null) return <Waiting part={part} />;
  return <div class="scroll plain"><pre class={['txt', 'md', 'log', 'srt', 'vtt'].includes(ext) ? 'prose' : ''}>{value.slice(0, shown) || t('This file is empty.')}</pre>
    {value.length > shown && <button class="textbutton" onClick={() => setShown(shown + PIECE * 3)}>{t('Show more')}</button>}</div>;
}
const joined = (text: unknown) => (Array.isArray(text) ? text.join('') : String(text ?? ''));
function Notebook({ url }: { url: string }) {
  const { value, failed, part } = useLoaded(url, data => (JSON.parse(decode(data)).cells ?? []) as any[]);
  if (failed) return <p class="empty">{t('This notebook could not be read.')}</p>;
  if (!value) return <Waiting part={part} />;
  return <div class="scroll plain">{value.map((cell, i) => <div key={i} class={`cell ${cell.cell_type}`}><pre class={cell.cell_type === 'code' ? '' : 'prose'}>{joined(cell.source)}</pre>
    {(cell.outputs ?? []).map((out: any, n: number) => { const png = out.data?.['image/png'], text = joined(out.text ?? out.data?.['text/plain']);
      return png ? <img key={n} src={`data:image/png;base64,${joined(png).replace(/\s/g, '')}`} alt={t('Result')} /> : text ? <pre key={n} class="result">{text.slice(0, 6000)}</pre> : null; })}</div>)}</div>;
}

// --- archives ------------------------------------------------------------------------------------
const ZIP_LIMIT = 250e6;
function Zip({ file, inside, path, children }: { file: File; inside: string | null; path: string; children: (file: File) => ComponentChildren }) {
  const { value, failed, part } = useLoaded(file.size > ZIP_LIMIT ? null : file.url, async data => {
    const zip = await import('fflate'), whole = new Uint8Array(data), list: { name: string; size: number }[] = [];
    zip.unzipSync(whole, { filter: entry => { if (!/\/$|^__MACOSX|\.DS_Store$/.test(entry.name)) list.push({ name: entry.name, size: entry.originalSize }); return false; } });
    return { list, take: (name: string) => zip.unzipSync(whole, { filter: entry => entry.name === name })[name] };
  });
  const [open, setOpen] = useState<File | null>(null);
  useEffect(() => {
    if (!value || !inside) return setOpen(null);
    let url = '';
    try {
      const ext = endingOf(inside), content = value.take(inside);
      url = URL.createObjectURL(new Blob([content as Uint8Array<ArrayBuffer>], { type: guessMime(ext) }));
      setOpen({ name: inside.split('/').pop()!, ext, size: content.length, url, pdf: ext === 'pdf' ? url : null });
    } catch { setOpen({ name: inside, ext: '', size: 0, url: null, pdf: null }); }
    return () => { if (url) setTimeout(() => URL.revokeObjectURL(url), 2000); };
  }, [value, inside]);
  if (failed) return <Other file={file} note={file.size > ZIP_LIMIT ? t('This archive is too large to open on a phone.') : t('This archive could not be opened. It may have a password.')} />;
  if (!value || (inside && !open)) return <Waiting part={part} />;
  if (open) return <>{children(open)}</>;
  return <div class="scroll"><div class="card">{value.list.map(entry => (
    <button key={entry.name} class="option" onClick={() => go(`${path}?in=${encodeURIComponent(entry.name)}`)}>
      <span class={`fileicon small type-${typeOf(endingOf(entry.name))}`}>{endingOf(entry.name).slice(0, 4) || 'file'}</span>
      <span class="grow"><b>{entry.name.split('/').pop()}</b>{entry.name.includes('/') && <small>{entry.name.split('/').slice(0, -1).join(' / ')}</small>}</span><small>{bytes(entry.size)}</small></button>))}
    {!value.list.length && <p class="empty">{t('This archive is empty.')}</p>}</div></div>;
}

// --- the rest ------------------------------------------------------------------------------------
function Clip({ file }: { file: File }) {
  const box = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const made = player({ url: file.url!, title: file.name });
    box.current!.append(made.element);
    made.start(false);
    return () => { made.stop(); made.element.remove(); };
  }, [file.url]);
  return <div class="clip" ref={box} />;
}
function Sound({ file }: { file: File }) {
  const box = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const made = sound(file.url!, file.name);
    box.current!.append(made.element);
    return () => { made.stop(); made.element.remove(); };
  }, [file.url]);
  return <div class="other"><span class="fileicon big type-sound"><Icon name="audio" size={34} /></span><b>{file.name}</b><div ref={box} /></div>;
}
const toShare = (file: File): Shareable | null => (file.item ? shareable(file.item) : file.url ? { url: file.url, name: file.name, type: guessMime(file.ext), size: file.size } : null);
function Other({ file, note }: { file: File; note?: string }) {
  return <div class="other"><span class={`fileicon big type-${typeOf(file.ext)}`}>{(file.ext || 'file').slice(0, 5)}</span><b>{file.name}</b><small>{bytes(file.size)}</small>
    <p>{note ?? t('This kind of file needs its own app.')}</p>{native && file.url && <button class="primary" onClick={async () => { await ask('preview', await forNative(toShare(file)!)).catch(() => {}); }}><Icon name="document" size={18} /> {t('Quick Look')}</button>}<ShareButton what={toShare(file)}>{t('Open in another app')}</ShareButton></div>;
}

function Body({ file, inside, path, onPages }: { file: File; inside: string | null; path: string; onPages: (text: string) => void }) {
  const { ext, url } = file;
  if (!url) return <Other file={file} note="This file was not on your iPhone when it was backed up." />;
  if (file.pdf) return <Pdf url={file.pdf} onPages={onPages} />;
  if (SHEETS.includes(ext)) return <Sheet url={url} onPages={onPages} />;
  if (ext === 'ipynb') return <Notebook url={url} />;
  if (PICTURES.includes(ext)) return <div class="onepicture"><img src={url} alt={file.name} /></div>;
  if (VIDEOS.includes(ext)) return <Clip file={file} />;
  if (SOUND.includes(ext)) return <Sound file={file} />;
  if (TEXT.includes(ext)) return <Text url={url} ext={ext} />;
  if (ext === 'zip') return <Zip file={file} inside={inside} path={path}>{found => <Body file={found} inside={null} path={path} onPages={onPages} />}</Zip>;
  return <Other file={file} note={typeOf(ext) === 'word' || typeOf(ext) === 'slides' ? t('There is no preview of this file yet. The next backup on your Mac makes one.') : undefined} />;
}

export function FileScreen({ id, inside, path }: { id: number; inside: string | null; path: string }) {
  const [item, setItem] = useState<Item | null>(null);
  const [pages, setPages] = useState('');
  useEffect(() => { void itemById(id).then(found => setItem(found ?? null)); }, [id]);
  useEffect(() => { setPages(''); }, [inside]);
  if (!item) return <section class="screen filescreen"><Waiting /></section>;
  const ext = (item.ext || endingOf(item.media_name ?? '')).toLowerCase(), url = source.mediaUrl(item);
  const file: File = { name: fileName(item), ext, size: item.size ?? 0, url, pdf: ext === 'pdf' ? url : source.copyUrl(item), item };
  return (
    <section class="screen filescreen">
      <header class="bar">
        <Button icon="back" label={t('Back')} onClick={back} />
        <div class="title"><span><b>{inside?.split('/').pop() ?? file.name}</b>
          <small>{[pages, inside ? file.name : bytes(file.size), item.from_me ? t('You') : item.sender_name ?? item.chat_name, date(item.ts)].filter(Boolean).join(' · ')}</small></span></div>
        <Button icon="chat" label={t('Show in chat')} onClick={() => go(`/chat/${item.chat}?at=${item.pos}`)} />
        <ShareButton what={shareable(item)} />
      </header>
      <div class="filebody" key={inside ?? ''}><Body file={file} inside={inside} path={path} onPages={setPages} /></div>
    </section>
  );
}
