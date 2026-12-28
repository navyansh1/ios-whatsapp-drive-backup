// Keeps the app working offline, and streams photos, videos and files from Google Drive.
const BASE = new URL(self.registration.scope).pathname;      // such as /app/
const SHELL = 'shell-v21';
const LOOKS = ['grain.png', 'skies.webp', 'my-attic-display.woff2', 'icon-192.png', 'google-drive.png', ...['pool', 'home', 'glass'].map(name => [`icon-${name}.png`, `logo-${name}.webp`]).flat(),
  ...['sky', 'water', 'cloud'].flatMap(name => [`look-${name}-light.webp`, `look-${name}-dark.webp`])].map(name => BASE + name);
const MEDIA = 'media';
const KEEP_WHOLE = 12e6;        // files up to this size are saved after the first open
const KEEP_CLIP = 1.5e6;
const MEDIA_LIMIT = 400e6;      // oldest saved files are dropped above this

self.addEventListener('install', event => {
  event.waitUntil(caches.open(SHELL).then(cache => cache.addAll([BASE, `${BASE}manifest.webmanifest`, ...LOOKS])));
  self.skipWaiting();
});
self.addEventListener('activate', event => {
  event.waitUntil((async () => {
    for (const name of await caches.keys()) if (name.startsWith('shell-') && name !== SHELL) await caches.delete(name);
    await self.clients.claim();
  })());
});

self.addEventListener('fetch', event => {
  const url = new URL(event.request.url);
  if (event.request.method !== 'GET' || url.origin !== location.origin) return;
  if (url.pathname.startsWith(`${BASE}m/`)) event.respondWith(media(event.request, url));
  else if (event.request.mode === 'navigate') event.respondWith(page(event.request));
  else if (url.pathname.startsWith(`${BASE}assets/`) || url.pathname.startsWith(`${BASE}pdf/`) || LOOKS.includes(url.pathname)) event.respondWith(asset(event.request));
});

// Newest app when online, last known one when offline or on a very slow connection.
async function page(request) {
  const cache = await caches.open(SHELL);
  const saved = await cache.match(BASE);
  const fresh = fetch(request).then(response => {
    if (response.ok) cache.put(BASE, response.clone());
    return response;
  });
  if (!saved) return fresh;
  const wait = new Promise(resolve => setTimeout(resolve, 1500, saved));
  return Promise.race([fresh.catch(() => saved), wait]);
}
// Asset names change with their content, so a saved copy is always right.
async function asset(request) {
  const cache = await caches.open(SHELL);
  const saved = await cache.match(request);
  if (saved) return saved;
  const response = await fetch(request);
  if (response.ok) await cache.put(request, response.clone());
  return response;
}

// --- Drive ---------------------------------------------------------------------------------------
let held = { token: '', until: 0 };
async function token(fresh = false) {
  if (!fresh && held.token && Date.now() < held.until) return held.token;
  const windows = await self.clients.matchAll({ type: 'window' });
  for (const client of windows) {
    const answer = await new Promise(resolve => {
      const channel = new MessageChannel();
      const timer = setTimeout(resolve, 10000, null);
      channel.port1.onmessage = event => { clearTimeout(timer); resolve(event.data); };
      client.postMessage({ type: 'drive-token', fresh }, [channel.port2]);
    });
    if (answer?.token) { held = answer; return held.token; }
  }
  throw new Error('Not signed in');
}

async function fromDrive(id, range) {
  const ask = async fresh => fetch(`https://www.googleapis.com/drive/v3/files/${id}?alt=media`, {
    headers: { Authorization: `Bearer ${await token(fresh)}`, ...(range ? { Range: range } : {}) },
  });
  const response = await ask(false);
  return response.status === 401 ? ask(true) : response;
}

function parseRange(header, size) {
  const match = /^bytes=(\d*)-(\d*)$/.exec(header ?? '');
  if (!match || (!match[1] && !match[2])) return null;
  const start = match[1] ? Number(match[1]) : Math.max(0, size - Number(match[2]));
  const end = match[1] && match[2] ? Math.min(Number(match[2]), size - 1) : size - 1;
  return start <= end && start < size ? { start, end } : null;
}
const partial = (body, { start, end }, size, type) => new Response(body, {
  status: 206,
  headers: { 'Content-Type': type, 'Content-Range': `bytes ${start}-${end}/${size}`,
    'Content-Length': String(end - start + 1), 'Accept-Ranges': 'bytes' },
});

const loading = new Map();
function whole(key, id, size, type) {
  let job = loading.get(key);
  if (!job) {
    job = (async () => {
      const response = await fromDrive(id);
      if (!response.ok) throw new Error(String(response.status));
      const blob = new Blob([await response.arrayBuffer()], { type });
      const cache = await caches.open(MEDIA);
      await cache.put(key, new Response(blob, { headers: { 'Content-Type': type, 'X-Size': String(blob.size) } })).catch(() => {});
      void trim(cache);
      return blob;
    })().finally(() => loading.delete(key));
    loading.set(key, job);
  }
  return job;
}
async function trim(cache) {
  const entries = await Promise.all((await cache.keys()).map(async request => (
    { request, size: Number((await cache.match(request))?.headers.get('X-Size') ?? 0) })));
  let total = entries.reduce((sum, entry) => sum + entry.size, 0);
  for (const entry of entries) {
    if (total <= MEDIA_LIMIT) break;
    await cache.delete(entry.request);
    total -= entry.size;
  }
}

// Address: /app/m/<Drive file>/<size>/<type>
async function media(request, url) {
  const [id, sizeText, typeText] = url.pathname.slice(`${BASE}m/`.length).split('/');
  const size = Number(sizeText), type = decodeURIComponent(typeText), key = url.pathname;
  const range = parseRange(request.headers.get('Range'), size);
  try {
    const saved = await (await caches.open(MEDIA)).match(key);
    // Videos and recordings start much sooner when they are streamed, so only short ones are fetched whole.
    if (saved || size <= (/^(video|audio)\//.test(type) ? KEEP_CLIP : KEEP_WHOLE)) {
      const blob = saved ? await saved.blob() : await whole(key, id, size, type);
      return range ? partial(blob.slice(range.start, range.end + 1, type), range, blob.size, type)
        : new Response(blob, { headers: { 'Content-Type': type, 'Content-Length': String(blob.size), 'Accept-Ranges': 'bytes' } });
    }
    const response = await fromDrive(id, range && `bytes=${range.start}-${range.end}`);
    if (!response.ok) return new Response('', { status: response.status });
    return range ? partial(response.body, range, size, type)
      : new Response(response.body, { headers: { 'Content-Type': type, 'Content-Length': String(size), 'Accept-Ranges': 'bytes' } });
  } catch (error) {
    return new Response(String(error?.message ?? error), { status: 503 });
  }
}
