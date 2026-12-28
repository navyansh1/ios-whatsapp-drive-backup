// App state, first download, updates and thumbnails.
import { signal } from '@preact/signals';
import { installArchive, installNative, listChats, openArchive, type Chat } from './db';
import { native, news } from './native';
import { t } from './words';
import { BASE, sampleSource, type PackageIndex, type Source } from './source';

export const chats = signal<Chat[]>([]);
export const phase = signal<'starting' | 'empty' | 'downloading' | 'ready' | 'failed'>('starting');
export const progress = signal(0);
export const problem = signal('');
export const rev = signal(0);
export const updating = signal(false);
export let source: Source = sampleSource;
export const useSource = (next: Source) => { source = next; };

let index: PackageIndex | null = null;
const stamp = (i: PackageIndex) => `${i.database.id ?? ''}:${i.database.size}`;
const INDEX_KEY = 'package-index';

export async function start() {
  try {
    const saved = localStorage.getItem(INDEX_KEY);
    if (saved) index = JSON.parse(saved);
    rev.value = await openArchive();
    if (rev.value) {
      chats.value = await listChats();
      phase.value = 'ready';
      if (source.awake?.() !== false) void update();                     // quietly look for a newer backup
    } else {
      phase.value = 'empty';
    }
  } catch (error) {
    fail(error);
  }
}

function fail(error: unknown) {
  const text = String((error as Error)?.message ?? error);
  // Private windows have nowhere to keep the chats, and Safari reports that very vaguely.
  problem.value = /transient reason|SecurityError|not allowed|opfs/i.test(text)
    ? t('My Attic cannot keep your chats in a private window. Please open it in a normal one.') : t(text);
  if (phase.value !== 'ready') phase.value = 'failed';
}

/** Some servers unpack .gz files on the way, others don't. The first two bytes tell which happened. */
async function unpacked(stream: ReadableStream<Uint8Array>): Promise<ReadableStream<Uint8Array>> {
  const reader = stream.getReader();
  const first = await reader.read();
  const whole = new ReadableStream<Uint8Array>({
    start(controller) { if (first.value) controller.enqueue(first.value); if (first.done) controller.close(); },
    async pull(controller) {
      const { done, value } = await reader.read();
      if (done) controller.close(); else controller.enqueue(value);
    },
    cancel: reason => reader.cancel(reason),
  });
  const zipped = first.value?.[0] === 0x1f && first.value[1] === 0x8b;
  return zipped ? whole.pipeThrough(new DecompressionStream('gzip') as any) as ReadableStream<Uint8Array> : whole;
}

let checked = 0;
const EVERY = 10 * 60e3;
// An app on the Home Screen can stay open for days, so look again when it is opened from the background.
document.addEventListener('visibilitychange', () => {
  if (!document.hidden && phase.value === 'ready' && Date.now() - checked > EVERY && source.awake?.() !== false) void update();
});

/** Download the chats if Drive has a newer backup than this phone. Returns true when something changed. */
export async function update(): Promise<boolean> {
  if (updating.value) return false;
  checked = Date.now();
  updating.value = true;
  problem.value = '';
  try {
    const latest = await source.index();
    // The revision alone is not enough: an archive rebuilt from scratch starts counting again.
    const changed = latest.rev !== rev.value || stamp(latest) !== (index && stamp(index));
    if (changed) {
      if (phase.value !== 'ready') phase.value = 'downloading';
      progress.value = 0.001;
      if (native) {
        news.progress = part => { progress.value = Math.min(0.99, part); };
        rev.value = await installNative(latest.database);
      } else {
      const response = await source.open(latest.database);
      let received = 0;
      const counted = response.body!.pipeThrough(new TransformStream<Uint8Array, Uint8Array>({
        transform(chunk, controller) {
          received += chunk.length;
          progress.value = Math.min(0.99, received / latest.database.size);
          controller.enqueue(chunk);
        },
      }));
      rev.value = await installArchive(latest.rev, await unpacked(counted));
      void navigator.storage?.persist?.();
      }
    }
    index = latest;
    localStorage.setItem(INDEX_KEY, JSON.stringify(latest));
    if (changed) {
      packs.clear();
      urls.clear();
      chats.value = await listChats();
      phase.value = 'ready';
    }
    return changed;
  } catch (error) {
    fail(error);
    return false;
  } finally {
    progress.value = 0;
    updating.value = false;
  }
}

// --- thumbnails ---------------------------------------------------------------------------------
// A pack is one file holding many thumbnails. Slicing it costs nothing and needs no network.
const packs = new Map<number, Promise<Blob>>();
const urls = new Map<string, string>();
const MAX_URLS = 1500;

function pack(number: number): Promise<Blob> {
  let blob = packs.get(number);
  if (!blob) {
    blob = (async () => {
      if (native) {                       // the app keeps these files itself
        const wanted = index?.packs.find(p => p.pack === number);
        if (!wanted) throw new Error('Thumbnail pack is not listed');
        return (await source.open(wanted)).blob();
      }
      const cache = await caches.open('thumbs');
      const entry = index?.packs.find(p => p.pack === number);
      if (!entry) throw new Error('Thumbnail pack is not listed');
      const key = `${BASE}thumbs/${entry.id ?? entry.file}-${entry.size}`;
      const cached = await cache.match(key);
      if (cached) return cached.blob();
      const data = await (await source.open(entry)).blob();
      await cache.put(key, new Response(data)).catch(() => {});
      return data;
    })();
    packs.set(number, blob);
    blob.catch(() => packs.delete(number));
  }
  return blob;
}

export interface Thumbed { pack: number | null; pack_offset: number | null; pack_length: number | null }
const keyOf = (t: Thumbed) => `${t.pack}:${t.pack_offset}`;
export const thumbNow = (t: Thumbed) => urls.get(keyOf(t));
export async function thumb(t: Thumbed): Promise<string | undefined> {
  if (t.pack == null) return undefined;
  const key = keyOf(t);
  const known = urls.get(key);
  if (known) return known;
  const start = t.pack_offset!;
  const url = URL.createObjectURL((await pack(t.pack)).slice(start, start + t.pack_length!, 'image/webp'));
  urls.set(key, url);
  if (urls.size > MAX_URLS) {
    const [oldest, oldUrl] = urls.entries().next().value!;
    urls.delete(oldest);
    setTimeout(() => URL.revokeObjectURL(oldUrl), 5000);
  }
  return url;
}
