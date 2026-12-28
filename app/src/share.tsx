// Sharing a file. An iPhone opens its share sheet only at the moment of a tap, so the file has to be here before that:
// what is already on screen is prepared quietly, larger files show their progress and then ask for one more tap.
import { signal, type Signal } from '@preact/signals';
import type { ComponentChildren } from 'preact';
import { useEffect, useState } from 'preact/hooks';
import type { Item } from './db';
import { ask, native, news } from './native';
import { guessMime } from './source';
import { source } from './store';
import { t } from './words';
import { bytes, dateTime, Icon, typeOf } from './ui';

export interface Shareable { url: string; name: string; type: string; size: number; drive?: string | null }
interface Job { what: Shareable; part: Signal<number>; file: Signal<File | null>; failed: Signal<boolean>; stop: AbortController; going: boolean }
const jobs = new Map<string, Job>();
const EAGER = 12e6, EAGER_CLIP = 2e6;

export function shareable(item: Item): Shareable | null {
  const url = source.mediaUrl(item);
  if (!url) return null;
  let name = (item.media_name || `WhatsApp ${dateTime(item.ts).replace(/[:,]/g, '')}`).replace(/[\\/:*?"<>|\n]+/g, ' ').trim();
  if (item.ext && !name.toLowerCase().endsWith(`.${item.ext.toLowerCase()}`)) name += `.${item.ext}`;
  return { url, name, type: item.mime?.split(';')[0].trim() || guessMime(item.ext), size: item.size ?? 0, drive: item.drive_id };
}

function jobFor(what: Shareable): Job {
  let job = jobs.get(what.url);
  if (!job) {
    job = { what, part: signal(0), file: signal(null), failed: signal(false), stop: new AbortController(), going: false };
    jobs.set(what.url, job);
    for (const [key, old] of jobs) { if (jobs.size <= 3) break; old.stop.abort(); jobs.delete(key); }     // only the last few stay in memory
  }
  return job;
}
async function fetchFile(job: Job) {
  if (job.going || job.file.value) return;
  job.going = true;
  job.failed.value = false;
  try {
    const answer = await fetch(job.what.url, { signal: job.stop.signal });
    if (!answer.ok || !answer.body) throw new Error(String(answer.status));
    const reader = answer.body.getReader(), parts: Uint8Array<ArrayBuffer>[] = [], total = job.what.size || Number(answer.headers.get('Content-Length')) || 0;
    for (let got = 0; ;) {
      const { done, value } = await reader.read();
      if (done) break;
      parts.push(value);
      got += value.length;
      if (total) job.part.value = Math.min(0.99, got / total);
    }
    job.file.value = new File(parts, job.what.name, { type: job.what.type });
    job.part.value = 1;
  } catch { if (!job.stop.signal.aborted) job.failed.value = true; } finally { job.going = false; }
}

type Sheet = { kind: 'menu' | 'ready' | 'getting' | 'failed' | 'other'; job: Job };
const driveLink = (what: Shareable) => `https://drive.google.com/file/d/${what.drive}/view`;
const sheet = signal<Sheet | null>(null);

/** Must run inside a tap once the file is here. */
function send(job: Job) {
  const files = [job.file.value!];
  if (navigator.canShare?.({ files })) {
    sheet.value = null;
    navigator.share({ files }).catch(error => {
      if (error?.name === 'NotAllowedError') sheet.value = { kind: 'ready', job };       // the tap was too long ago, so ask for a new one
      else if (error?.name !== 'AbortError' && error?.name !== 'InvalidStateError') sheet.value = { kind: 'other', job };
    });
  } else if (!navigator.share) {
    const link = Object.assign(document.createElement('a'), { href: URL.createObjectURL(files[0]), download: files[0].name });
    link.click();
    setTimeout(() => URL.revokeObjectURL(link.href), 30000);
    sheet.value = null;
  } else sheet.value = { kind: 'other', job };
}
/** Files in Drive get a small menu, and are fetched while it is open, so sharing is usually ready by the second tap. */
function press(what: Shareable) {
  if (!what.drive || !what.url.includes('/m/')) return give(what);
  sheet.value = { kind: 'menu', job: jobFor(what) };
  if (!native && what.size < 60e6) void fetchFile(jobFor(what));
}
function give(what: Shareable) {
  const job = jobFor(what);
  if (native) return void giveNative(job);
  if (job.file.value) return send(job);
  sheet.value = { kind: 'getting', job };
  void (async () => { await fetchFile(job); while (job.going) await new Promise(done => setTimeout(done, 80)); })().then(() => {
    if (sheet.value?.job !== job || sheet.value.kind !== 'getting') return;                       // cancelled in the meantime
    if (job.failed.value) sheet.value = { kind: 'failed', job };
    else if (!job.file.value) return;
    else if ((navigator as { userActivation?: { isActive: boolean } }).userActivation?.isActive) send(job);
    else sheet.value = { kind: 'ready', job };
  });
}

/** What the iPhone app needs to find a file: in Drive, among the sample chats, or straight from an opened ZIP. */
export async function forNative(what: Shareable) {
  const facts = { name: what.name, mime: what.type };
  if (what.drive && what.url.includes('/m/')) return { ...facts, drive: what.drive };
  if (!what.url.startsWith('blob:')) return { ...facts, path: decodeURIComponent(what.url.replace(/^\/app\//, '')) };
  const bytes = new Uint8Array(await (await fetch(what.url)).arrayBuffer());
  let text = '';
  for (let i = 0; i < bytes.length; i += 32768) text += String.fromCharCode(...bytes.subarray(i, i + 32768));
  return { ...facts, data: btoa(text) };
}
async function giveNative(job: Job) {
  sheet.value = { kind: 'getting', job };
  job.part.value = 0;
  news.share = part => { job.part.value = part; };
  try { await ask('share', await forNative(job.what)); if (sheet.value?.job === job) sheet.value = null; } catch { if (sheet.value?.job === job) sheet.value = { kind: 'failed', job }; }
}

/** The share button of a viewer. Prepares what is small enough as soon as it is shown. */
export function ShareButton({ what, children }: { what: Shareable | null; children?: ComponentChildren }) {
  const [, redraw] = useState(0);
  useEffect(() => {
    if (!what) return;
    const clip = ['video', 'sound'].includes(typeOf(what.name.split('.').pop()!));
    const timer = setTimeout(() => { if (!native && what.size <= (clip ? EAGER_CLIP : EAGER)) void fetchFile(jobFor(what)); redraw(n => n + 1); }, 700);
    return () => { clearTimeout(timer); if (sheet.value?.job.what.url === what.url) sheet.value = null; };
  }, [what?.url]);
  if (!what) return null;
  const busy = sheet.value?.kind === 'getting' && sheet.value.job.what.url === what.url, part = busy ? sheet.value!.job.part.value : 0;
  if (children) return <button class="primary" onClick={() => press(what)}>{busy ? <Ring part={part} /> : <Icon name="share" size={18} />} {children}</button>;
  return <button class="iconbutton" aria-label={t('Save or share')} onClick={() => press(what)}>{busy ? <Ring part={part} /> : <Icon name="share" />}</button>;
}
export function Ring({ part, size = 24 }: { part?: number; size?: number }) {
  return <svg class={`ring ${part ? '' : 'turning'}`} width={size} height={size} viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="9.500" pathLength={100} />
    <circle class="done" cx="12" cy="12" r="9.500" pathLength={100} stroke-dasharray={`${part ? Math.max(4, part * 100) : 26} 100`} /></svg>;
}

/** What is happening with the file, at the bottom of the screen. */
export function ShareSheet() {
  const [copied, setCopied] = useState('');
  const now = sheet.value;
  useEffect(() => { setCopied(''); }, [now?.job]);
  if (!now) return null;
  const { job, kind } = now, { what } = job, close = () => { if (native && kind === 'getting') void ask('stop'); if (kind === 'getting' || (kind === 'menu' && job.going && what.size > EAGER)) { job.stop.abort(); jobs.delete(what.url); } sheet.value = null; };
  return (
    <div class="sheetback" onClick={event => { if (event.target === event.currentTarget) close(); }}>
      <div class="sharesheet" role="dialog" aria-label={t('Share')}>
        <b>{what.name}</b>
        {kind === 'menu' && <><small>{bytes(what.size)}</small>
          <div class="card">
            <button class="option" onClick={() => give(what)}><Icon name="share" /><span>{t('Share file')}</span>{!job.file.value && !job.failed.value && job.going && <Ring part={job.part.value} size={20} />}</button>
            <button class="option" onClick={() => (native ? ask('copy', { text: driveLink(what) }) : navigator.clipboard.writeText(driveLink(what))).then(() => setCopied('yes'), () => setCopied('no'))}><Icon name={copied === 'yes' ? 'check' : 'link'} /><span>{copied === 'yes' ? t('Link copied') : copied === 'no' ? t('Could not copy the link') : t('Copy Google Drive link')}</span></button>
            <a class="option" href={driveLink(what)} target="_blank" rel="noopener noreferrer" onClick={close}><Icon name="document" /><span>{t('Open in Google Drive')}</span></a>
          </div>
          {copied === 'yes' && <small>{t('Only you can open this link, until you share the file with someone in Google Drive.')}</small>}
          <button class="quiet" onClick={close}>{t('Close')}</button></>}
        {kind === 'getting' && <><small>{t('Getting it from your Google Drive')}{what.size ? `, ${t('{0} of {1}', bytes(job.part.value * what.size), bytes(what.size))}` : ''}</small>
          <div class="progress"><span style={{ width: `${Math.max(3, job.part.value * 100)}%` }} /></div><button class="quiet" onClick={close}>{t('Cancel')}</button></>}
        {kind === 'ready' && <><small>{t('It’s here.')}</small><button class="primary" onClick={() => send(job)}><Icon name="share" size={18} /> {t('Share')}</button><button class="quiet" onClick={close}>{t('Not now')}</button></>}
        {kind === 'failed' && <><small>{t('It could not be loaded. Check your connection.')}</small><button class="primary" onClick={() => give(what)}>{t('Try again')}</button><button class="quiet" onClick={close}>{t('Close')}</button></>}
        {kind === 'other' && <><small>{t('Your iPhone does not share this kind of file from here.')}</small>{what.drive && <a class="primary" href={driveLink(what)} target="_blank" rel="noopener noreferrer">{t('Open in Google Drive')}</a>}<button class="quiet" onClick={close}>{t('Close')}</button></>}
      </div>
    </div>
  );
}
