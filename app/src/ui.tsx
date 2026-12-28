// Small shared pieces: icons, dates, text formatting, avatars, thumbnails, navigation.
import type { ComponentChildren, JSX } from 'preact';
import { signal } from '@preact/signals';
import { useEffect, useLayoutEffect, useRef, useState } from 'preact/hooks';
import type { Item } from './db';
import { thumb, thumbNow, type Thumbed } from './store';
import { language, locale, t } from './words';

const PATHS: Record<string, string> = {
  chat: 'M20 11.5a8 8 0 0 1-8.5 8H4l1.8-4A8 8 0 1 1 20 11.5Z',
  image: 'M3 6a3 3 0 0 1 3-3h12a3 3 0 0 1 3 3v12a3 3 0 0 1-3 3H6a3 3 0 0 1-3-3ZM8 9.5a1.5 1.5 0 1 0 0-3 1.5 1.5 0 0 0 0 3ZM3 16l5-5 4 4 4-6 5 7',
  video: 'M3 7a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v10a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2ZM16 10l5-3v10l-5-3',
  audio: 'M12 3a3 3 0 0 1 3 3v5a3 3 0 0 1-6 0V6a3 3 0 0 1 3-3ZM5 11a7 7 0 0 0 14 0M12 18v3',
  document: 'M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8ZM14 3v5h5M9 13h6M9 17h4',
  link: 'M10 14a4 4 0 0 0 6 0l3-3a4 4 0 0 0-6-6l-1 1M14 10a4 4 0 0 0-6 0l-3 3a4 4 0 0 0 6 6l1-1',
  search: 'M11 18a7 7 0 1 0 0-14 7 7 0 0 0 0 14ZM16 16l5 5',
  back: 'M15 5l-7 7 7 7', right: 'M9 5l7 7-7 7', up: 'M6 15l6-6 6 6', down: 'M6 9l6 6 6-6',
  close: 'M6 6l12 12M18 6 6 18', lock: 'M7 11V8a5 5 0 0 1 10 0v3M6 11h12a2 2 0 0 1 2 2v6a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2v-6a2 2 0 0 1 2-2ZM12 15v2', sort: 'M8 19V5M4.500 8.500 8 5l3.500 3.500M16 5v14M12.500 15.500 16 19l3.500-3.500', globe: 'M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18ZM3 12h18M12 3c5 5.500 5 12.500 0 18M12 3c-5 5.500-5 12.500 0 18', disk: 'M5 5h14a2 2 0 0 1 2 2v3a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V7a2 2 0 0 1 2-2ZM5 12h14a2 2 0 0 1 2 2v3a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-3a2 2 0 0 1 2-2ZM7 8.500h.01M7 15.500h.01', check: 'M5 12.500l4.500 4.500L19 7.500', star: 'm12 4 2.5 5 5.5.8-4 3.9 1 5.5-5-2.6-5 2.6 1-5.5-4-3.9 5.5-.8Z',
  settings: 'M4 7h10M18 7h2M4 17h2M10 17h10M16 9.5a2.5 2.5 0 1 0 0-5 2.5 2.5 0 0 0 0 5ZM8 19.5a2.5 2.5 0 1 0 0-5 2.5 2.5 0 0 0 0 5Z',
  calendar: 'M5 5h14a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V7a2 2 0 0 1 2-2ZM3 10h18M8 3v4M16 3v4',
  share: 'M12 15V4M8 7l4-4 4 4M6 11H5v9h14v-9h-1', pin: 'M12 21s7-6.2 7-11a7 7 0 1 0-14 0c0 4.8 7 11 7 11ZM12 12a2 2 0 1 0 0-4 2 2 0 0 0 0 4Z',
  phone: 'M6.5 3h3l1.5 4.5-2 1.5a12 12 0 0 0 6 6l1.5-2 4.5 1.5v3a2.5 2.5 0 0 1-2.7 2.5A17 17 0 0 1 4 5.7 2.5 2.5 0 0 1 6.5 3Z',
  out: 'M8 16 16.500 7.500M9.500 7H17v7.500',
  mail: 'M5 5.500h14a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-9a2 2 0 0 1 2-2ZM3.500 7.500l8.500 6.200 8.500-6.200',
  help: 'M9 9.500a3 3 0 1 1 4.300 2.700c-.9.45-1.300 1-1.300 2M12 17.500h.01M12 21.500a9.500 9.500 0 1 0 0-19 9.500 9.500 0 0 0 0 19Z',
  person: 'M12 12a4 4 0 1 0 0-8 4 4 0 0 0 0 8ZM4 21a8 8 0 0 1 16 0',
};
export const Icon = ({ name, size = 22 }: { name: string; size?: number }) => (
  <svg class="icon" width={size} height={size} viewBox="0 0 24 24" aria-hidden="true"><path d={PATHS[name] ?? PATHS.document} /></svg>
);
export const PlayIcon = ({ paused = true, size = 22 }) => (
  <svg width={size} height={size} viewBox="0 0 24 24" fill="currentColor" aria-hidden="true">
    <path d={paused ? 'M8 5v14l11-7Z' : 'M7 5h4v14H7zM13 5h4v14h-4z'} />
  </svg>
);

export const Button = ({ icon, label, size, ...rest }: { icon: string; label: string; size?: number } & JSX.IntrinsicElements['button']) => (
  <button {...rest} class={`iconbutton ${(rest as any).class ?? ''}`} aria-label={label} title={label}><Icon name={icon} size={size} /></button>
);

// --- navigation: every screen is a real history entry, so the iPhone back swipe works ------------
export const route = signal(location.hash.slice(1) || '/');
addEventListener('hashchange', () => { route.value = location.hash.slice(1) || '/'; });
export const go = (to: string, replace = false) => {
  if (replace) { history.replaceState(null, '', `#${to}`); route.value = to; } else location.hash = to;
};
/** True while a back button is being answered. The iPhone's own back swipe already animates, so it must not. */
export const leaving = { byButton: false };
export const back = () => {
  leaving.byButton = true;
  if (history.length > 1) history.back(); else go('/', true);
  setTimeout(() => { leaving.byButton = false; }, 600);
};

/** Go back at once, for screens that have already said goodbye themselves. */
export const leave = () => { leaving.byButton = false; if (history.length > 1) history.back(); else go('/', true); };

// --- files ---------------------------------------------------------------------------------------
const TYPES: [string, string][] = [['pdf', 'pdf'], ['doc docx docm dot dotx odt pages rtf', 'word'], ['ppt pptx pptm pps ppsx pot potx odp key', 'slides'],
  ['xlsx xls xlsm xlsb csv tsv ods numbers', 'sheet'], ['mp3 m4a aac wav ogg opus flac amr', 'sound'], ['zip rar 7z tar gz', 'zip'],
  ['jpg jpeg png webp gif heic heif bmp tif tiff avif', 'image'], ['mp4 mov m4v webm 3gp', 'video']];
export const typeOf = (ext: string | null) => TYPES.find(([list]) => list.split(' ').includes((ext ?? '').toLowerCase()))?.[1] ?? 'plain';
/** A photo or video that was sent as a file is still a photo or video. */
export const looksLike = (item: Item) => (item.kind === 'document' ? typeOf(item.ext) : item.kind === 'gif' ? 'video' : item.kind === 'sticker' ? 'image' : item.kind);
export const open = (base: string, item: Item) => go(`${base}/${['image', 'video'].includes(looksLike(item)) ? 'view' : 'file'}/${item.id}`);

/** A row of choices whose highlight glides to the one that is picked. */
export function Glide<T extends string>({ items, value, onPick, class: name, role = 'group', label }: {
  items: { key: T; body: ComponentChildren }[]; value: T; onPick: (key: T) => void; class: string; role?: 'group' | 'tablist' | 'navigation'; label?: string }) {
  const row = useRef<HTMLDivElement>(null);
  const [mark, setMark] = useState<{ x: number; w: number } | null>(null);
  const [moving, setMoving] = useState(false);
  useLayoutEffect(() => {
    const el = row.current!;
    const measure = () => {
      const on = el.querySelector<HTMLElement>('.on');
      if (on?.offsetWidth) setMark({ x: on.offsetLeft, w: on.offsetWidth });
    };
    measure();
    const watch = new ResizeObserver(measure);
    watch.observe(el);
    return () => watch.disconnect();
  }, [value, items.length]);
  useEffect(() => { const t = requestAnimationFrame(() => setMoving(true)); return () => cancelAnimationFrame(t); }, []);
  return (
    <div class={`glide ${name}`} ref={row} role={role} aria-label={label}>
      {mark && <span class={`mark ${moving ? 'moving' : ''}`} style={{ width: mark.w, transform: `translateX(${mark.x}px)` }} />}
      {items.map(({ key, body }) => (
        <button key={key} class={key === value ? 'on' : ''} role={role === 'tablist' ? 'tab' : undefined}
          aria-selected={role === 'tablist' ? key === value : undefined} aria-pressed={role === 'group' ? key === value : undefined}
          aria-current={role === 'navigation' && key === value ? 'page' : undefined} onClick={() => onPick(key)}>{body}</button>))}
    </div>
  );
}

// --- dates ---------------------------------------------------------------------------------------
const f = (options: Intl.DateTimeFormatOptions) => new Intl.DateTimeFormat(locale, options);
// Hindi speakers write 3:27 PM and whole month names, not the abbreviations a phone would pick.
const timeFormat = new Intl.DateTimeFormat(language === 'hi' ? 'en-US' : locale, { hour: 'numeric', minute: '2-digit', ...(['en', 'hi'].includes(language) ? { hour12: true } : {}) });
const brief = language === 'hi' ? 'long' : 'short';
const dayFormat = f({ day: 'numeric', month: brief, year: 'numeric' });
const longDay = f({ weekday: 'long', day: 'numeric', month: 'long', year: 'numeric' });
const shortDay = f({ day: 'numeric', month: brief });
const monthFormat = f({ month: 'long', year: 'numeric' });
const weekday = f({ weekday: 'long' });
const at = (ts: number) => new Date(ts * 1000);
export const time = (ts: number) => timeFormat.format(at(ts)).toUpperCase();
export const date = (ts: number) => dayFormat.format(at(ts));
export const dateTime = (ts: number) => `${date(ts)}, ${time(ts)}`;
export const tileDate = (ts: number) => `${shortDay.format(at(ts))}, ${time(ts)}`;
export const month = (key: string) => monthFormat.format(new Date(Number(key.slice(0, 4)), Number(key.slice(5)) - 1, 1));
export const dayKey = (ts: number) => at(ts).toDateString();
const daysAgo = (ts: number) => Math.round((new Date().setHours(0, 0, 0, 0) - at(ts).setHours(0, 0, 0, 0)) / 864e5);
export function dayTitle(ts: number) {
  const ago = daysAgo(ts);
  return ago === 0 ? t('Today') : ago === 1 ? t('Yesterday') : longDay.format(at(ts));
}
export function listDate(ts: number) {
  const ago = daysAgo(ts);
  return ago === 0 ? time(ts) : ago === 1 ? t('Yesterday') : ago > 1 && ago < 7 ? weekday.format(at(ts)) : date(ts);
}
export const clock = (s: number) => `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, '0')}`;
export const bytes = (n: number) => {
  const [value, unit, digits] = n < 1e6 ? [Math.max(1, Math.round(n / 1e3)), 'KB', 0] as const : n < 1e9 ? [n / 1e6, 'MB', 1] as const : [n / 1e9, 'GB', 1] as const;
  return `${amount(value, digits)} ${language === 'fr' ? unit.replace('B', 'o') : unit}`;
};
const amount = (n: number, digits: number) => n.toLocaleString(locale, { minimumFractionDigits: digits, maximumFractionDigits: digits });

/** Two decimals from a gigabyte up, the way WhatsApp's own storage page shows it. */
export const gigabytes = (n: number) => (n < 1e9 ? bytes(n) : `${amount(n / 1e9, 2)} ${language === 'fr' ? 'Go' : 'GB'}`);

// --- text ----------------------------------------------------------------------------------------
const escapeRegex = (s: string) => s.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
export function mark(text: string, query: string): ComponentChildren {
  const words = query.normalize('NFC').match(/[\p{L}\p{N}\p{M}]+/gu);
  if (!words) return text;
  return text.split(new RegExp(`(${words.map(escapeRegex).join('|')})`, 'giu'))
    .map((part, i) => (i % 2 ? <mark key={i}>{part}</mark> : part));
}
/** WhatsApp's own formatting: links, *bold*, _italic_, ~strike~, ```code```. */
export function rich(text: string, query = ''): ComponentChildren {
  return text.split(/(https?:\/\/[^\s<>"]+|```[\s\S]+?```|(?<![\p{L}\p{N}])\*[^\s*](?:[^*\n]*[^\s*])?\*(?![\p{L}\p{N}])|(?<![\p{L}\p{N}])_[^\s_](?:[^_\n]*[^\s_])?_(?![\p{L}\p{N}])|(?<![\p{L}\p{N}])~[^\s~](?:[^~\n]*[^\s~])?~(?![\p{L}\p{N}]))/u)
    .map((part, i) => {
      if (i % 2 === 0) return part && mark(part, query);
      if (part.startsWith('http')) return <a key={i} href={part} target="_blank" rel="noopener noreferrer">{mark(part, query)}</a>;
      if (part.startsWith('```')) return <code key={i}>{part.slice(3, -3)}</code>;
      const inner = mark(part.slice(1, -1), query);
      return part[0] === '*' ? <b key={i}>{inner}</b> : part[0] === '_' ? <i key={i}>{inner}</i> : <s key={i}>{inner}</s>;
    });
}
const LABELS: Record<string, string> = { image: t('Photo'), video: t('Video'), gif: 'GIF', audio: t('Voice message'),
  document: t('Document'), sticker: t('Sticker'), contact: t('Contact'), location: t('Location'), poll: t('Poll'), call: t('Call'),
  deleted: t('This message was deleted'), system: t('Group update'), other: t('Unsupported message') };
export const describe = (kind: string, text: string) => text || LABELS[kind] || '';
export const iconFor = (kind: string) => ({ image: 'image', gif: 'video', video: 'video', audio: 'audio',
  document: 'document', location: 'pin', contact: 'person', call: 'phone' } as Record<string, string>)[kind];

// --- pictures ------------------------------------------------------------------------------------
export function useThumb(item: Thumbed): string | undefined {
  const [url, setUrl] = useState(() => thumbNow(item));
  useEffect(() => {
    let live = true;
    setUrl(thumbNow(item));
    thumb(item).then(u => { if (live) setUrl(u); }, () => {});
    return () => { live = false; };
  }, [item.pack, item.pack_offset]);
  return url;
}
export function Avatar({ name, picture, size = 50, id = 0 }: { name: string; picture: Thumbed; size?: number; id?: number }) {
  const url = useThumb(picture);
  // Without a profile photo, everyone gets a small sky of their own. It stays the same every time.
  let n = id;
  for (const letter of name) n = (n * 31 + letter.codePointAt(0)!) % 9973;
  const place = `${((n % 4) / 3) * 100}% ${((Math.floor(n / 4) % 4) / 3) * 100}%`;
  return (
    <span class="avatar" style={{ width: size, height: size, backgroundPosition: place }}>
      {url && <img src={url} alt="" decoding="async" />}
    </span>
  );
}

/** A document's own first page, or a coloured label with its type. */
export function DocIcon({ item }: { item: Item }) {
  const url = useThumb(item), type = typeOf(item.ext);
  if (url) return <span class={`page-icon type-${type}`} data-item={item.id}><img src={url} alt="" decoding="async" /><i>{(item.ext || 'file').slice(0, 4)}</i></span>;
  return <span class={`fileicon type-${type} ${item.pack != null ? 'shimmer' : ''}`} data-item={item.id}>{(item.ext || 'file').slice(0, 5)}</span>;
}
/** Older backups have no name for some files, but the text beside them often is one. */
export const fileName = (item: Item) => item.media_name || (item.kind === 'audio' ? t('Voice message') : '') || (item.text && item.text.length < 120 && !item.text.includes('\n') ? item.text : t('Document'));

/** Let go of a video or recording completely. Only pausing it would leave it on the iPhone's lock screen. */
export function release(media: HTMLMediaElement) {
  media.pause();
  if (media.hasAttribute('src')) { media.removeAttribute('src'); media.load(); }
  if (navigator.mediaSession) navigator.mediaSession.metadata = null;
}

/** The roof of the attic, drawn again and again while something is on its way. */
export const Loading = ({ label, part }: { label?: string; part?: number }) => (
  <div class="loading" role="status"><i class="roof" aria-hidden="true"><b /></i>
    <span>{label ?? t('Loading')}{part ? ` ${Math.round(part * 100)}%` : ''}</span></div>);
export const Spinner = ({ size = 18, label = t('Loading') }: { size?: number; label?: string }) => <span class="spinner" role="status" aria-label={label} style={{ width: size, height: size }} />;
/** Grey shapes where rows are about to be. */
export const Skeleton = ({ kind, count = 9 }: { kind: 'rows' | 'lines' | 'tiles' | 'bubbles'; count?: number }) => (
  <div class={`skeleton ${kind}`} role="status" aria-label={t('Loading')}>{Array.from({ length: count }, (_, i) => <i key={i} style={{ '--n': i } as any}><u /><s /><s /></i>)}</div>);
