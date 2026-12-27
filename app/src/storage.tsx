// What takes up the space: chats from large to small, everything over 5 MB, and a grid with the size on each file.
import { signal } from '@preact/signals';
import { useEffect, useLayoutEffect, useRef, useState } from 'preact/hooks';
import { driveSize, itemsByIds, weights, type Chat, type Item, type Weight } from './db';
import { chats } from './store';
import { locale, t } from './words';
import { Avatar, back, Button, clock, fileName, gigabytes, Glide, go, Icon, looksLike, open, PlayIcon, Skeleton, typeOf, useThumb } from './ui';

export const LARGE = 5e6;
const SORTS = [['size', 'Largest first'], ['new', 'Newest first'], ['old', 'Oldest first']] as const;
type Sort = (typeof SORTS)[number][0];
const sort = signal<Sort>('size');
const all = signal<Weight[] | null>(null);
let loadedFor: Chat[] | null = null, version = 0;

/** One small row per kept file, read again after every new backup. Everything on these screens is worked out from it. */
function useWeights() {
  useEffect(() => {
    const now = chats.value;                    // a new list arrives with every new backup
    if (loadedFor === now) return;
    loadedFor = now;
    weights().then(rows => { if (loadedFor === now) { version++; all.value = rows; } }, () => { loadedFor = null; });
  }, [chats.value]);
  return all.value;
}
/** The files of a chat, or everything large, in the chosen order. */
function listFor(scope: string): Weight[] {
  const picked = (all.value ?? []).filter(scope === 'large' ? w => w.size >= LARGE : w => w.chat === Number(scope));
  const by = sort.value;
  return picked.sort((a, b) => (by === 'size' ? b.size - a.size : by === 'new' ? b.ts - a.ts : a.ts - b.ts) || b.id - a.id);
}
/** The same order for swiping through photos and videos. Empty when the sizes are not here yet. */
export const orderFor = (scope: string) => listFor(scope).filter(w => ['image', 'video'].includes(looksLike(w as unknown as Item))).map(w => w.id);
const sum = (list: Weight[]) => list.reduce((total, w) => total + w.size, 0);

function Small({ item }: { item: Item }) {
  const url = useThumb(item);
  return <span class={`tile ${!url && item.pack != null ? 'shimmer' : ''}`}>{url ? <img src={url} alt="" decoding="async" /> : <Icon name={looksLike(item) === 'video' ? 'video' : 'document'} />}</span>;
}

type Who = 'all' | 'people' | 'groups';
export function StorageScreen() {
  const list = useWeights();
  const [who, setWho] = useState<Who>('all');
  const [kept, setKept] = useState<number | null>(null);
  const [biggest, setBiggest] = useState<Item[]>([]);
  useEffect(() => { void driveSize().then(setKept); }, [chats.value]);
  useEffect(() => { if (list) void itemsByIds(list.filter(w => w.size >= LARGE).sort((a, b) => b.size - a.size).slice(0, 4).map(w => w.id)).then(setBiggest); }, [list]);
  const sizes = new Map<number, number>();
  for (const w of list ?? []) sizes.set(w.chat, (sizes.get(w.chat) ?? 0) + w.size);
  const rows = chats.value.filter(c => sizes.has(c.id) && (who === 'all' || (who === 'groups') === !!c.is_group)).sort((a, b) => sizes.get(b.id)! - sizes.get(a.id)!);
  const large = (list ?? []).filter(w => w.size >= LARGE);
  return (
    <section class="screen storage">
      <header class="bar"><Button icon="back" label={t('Back')} onClick={back} /><div class="title"><span><b>{t('Storage')}</b><small>{t('In your Google Drive')}</small></span></div></header>
      <div class="scroll">
        {!list ? <Skeleton kind="rows" count={10} /> : <>
          <div class="card total"><b>{gigabytes(sum(list))}</b><p>{t('{0} files in {1} chats', list.length.toLocaleString(locale), sizes.size.toLocaleString(locale))}</p>
            {kept != null && kept < sum(list) * 0.99 && <small>{t('They take up {0} in your Google Drive, because a file sent to several chats is kept once.', gigabytes(kept))}</small>}</div>
          {!!large.length && <button class="card big" onClick={() => go('/storage/large')}>
            <span class="option"><span>{t('Larger than 5 MB')}</span><small>{gigabytes(sum(large))}</small><Icon name="right" size={16} /></span>
            <span class="four">{biggest.map(item => <Small key={item.id} item={item} />)}</span></button>}
          <Glide class="pills" label={t('Which chats')} value={who} onPick={setWho} items={[{ key: 'all', body: t('All') }, { key: 'people', body: t('People') }, { key: 'groups', body: t('Groups') }]} />
          <div class="card chats">{rows.map(c => (
            <button key={c.id} class="option" onClick={() => go(`/storage/${c.id}`)}><Avatar name={c.name} picture={c} size={42} id={c.id} /><span>{c.name}</span><small>{gigabytes(sizes.get(c.id)!)}</small><Icon name="right" size={16} /></button>))}
            {!rows.length && <p class="empty">{t('No files here.')}</p>}</div></>}
      </div>
    </section>
  );
}

function SizeTile({ item, base }: { item: Item; base: string }) {
  const url = useThumb(item), look = looksLike(item), paper = item.kind === 'document' && !url;
  return (
    <button class={`tile sized ${paper ? 'paper' : ''} ${!url && item.pack != null ? 'shimmer' : ''}`} data-item={item.id} onClick={() => open(base, item)}
      aria-label={`${item.kind === 'document' ? fileName(item) : look}, ${gigabytes(item.size ?? 0)}`}>
      {url ? <img src={url} alt="" decoding="async" /> : paper ? <span class={`fileicon type-${typeOf(item.ext)}`}>{(item.ext || 'file').slice(0, 5)}</span> : <Icon name={item.kind === 'audio' ? 'audio' : look === 'video' ? 'video' : 'image'} size={30} />}
      <b class="size">{gigabytes(item.size ?? 0)}</b>
      <span class="foot">{item.kind === 'document' ? <em>{fileName(item)}</em> : ['video', 'audio'].includes(look) ? <><PlayIcon size={13} /><i>{clock(item.duration)}</i></> : null}</span>
    </button>
  );
}

const PAGE = 60, GAP = 2;
export function SizeGrid({ scope, chat, base }: { scope: string; chat: Chat | null; base: string }) {
  const list = useWeights(), box = useRef<HTMLDivElement>(null);
  const [view, setView] = useState({ top: 0, height: 0, width: 0 });
  const [, redraw] = useState(0);
  const [choosing, setChoosing] = useState(false);
  const order = useRef<{ key: string; rows: Weight[]; pages: Map<number, Item[] | 'loading'> }>({ key: '', rows: [], pages: new Map() });
  const key = `${scope}:${sort.value}:${version}:${!!list}`;
  if (order.current.key !== key) order.current = { key, rows: listFor(scope), pages: new Map() };
  const { rows, pages } = order.current;
  useLayoutEffect(() => {
    const el = box.current!, measure = () => setView({ top: el.scrollTop, height: el.clientHeight, width: el.clientWidth }), watch = new ResizeObserver(measure);
    watch.observe(el);
    measure();
    return () => watch.disconnect();
  }, []);
  useLayoutEffect(() => { box.current?.scrollTo(0, 0); }, [sort.value]);
  const need = (index: number): Item | null => {
    const page = Math.floor(index / PAGE), held = pages.get(page);
    if (!held) {
      pages.set(page, 'loading');
      itemsByIds(rows.slice(page * PAGE, (page + 1) * PAGE).map(w => w.id)).then(items => { pages.set(page, items); redraw(n => n + 1); }, () => pages.delete(page));
    }
    return Array.isArray(held) ? held[index % PAGE] ?? null : null;
  };
  const columns = Math.max(3, Math.floor(view.width / 150)), cell = (view.width - GAP * (columns - 1)) / columns, step = cell + GAP;
  const first = Math.max(0, Math.floor((view.top - 500) / step)), last = Math.min(Math.ceil(rows.length / columns), Math.ceil((view.top + view.height + 700) / step));
  const tiles = [];
  if (view.width) for (let i = first * columns; i < Math.min(rows.length, last * columns); i++) {
    const item = need(i);
    tiles.push(<div key={rows[i].id} class="slot" style={{ top: Math.floor(i / columns) * step, left: (i % columns) * step, width: cell, height: cell }}>{item ? <SizeTile item={item} base={base} /> : <span class="tile shimmer" />}</div>);
  }
  return (
    <section class="screen sizes">
      <header class="bar"><Button icon="back" label={t('Back')} onClick={back} />
        <div class="title"><span><b>{chat ? chat.name : t('Larger than 5 MB')}</b><small>{list ? `${rows.length === 1 ? t('1 file') : t('{0} files', rows.length.toLocaleString(locale))} · ${t(SORTS.find(([k]) => k === sort.value)![1])}` : t('Adding up the sizes')}</small></span></div></header>
      <div class="gallerywrap">
        <div class="gallery" ref={box} onScroll={event => { const top = event.currentTarget.scrollTop; setView(v => ({ ...v, top })); }}>
          {!list ? <Skeleton kind="tiles" count={18} /> : <div class="canvas" style={{ height: Math.ceil(rows.length / columns) * step + 96 }}>{tiles}</div>}
          {list && !rows.length && <p class="empty">{t('No files here.')}</p>}
        </div>
        {!!rows.length && <><button class="float round" aria-label={t('Sort')} aria-expanded={choosing} onClick={() => setChoosing(!choosing)}><Icon name="sort" /></button>
          <span class="float sum">{gigabytes(sum(rows))}</span></>}
        {choosing && <><button class="shade" aria-label={t('Close')} onClick={() => setChoosing(false)} /><div class="sortmenu" role="menu">{SORTS.map(([k, label]) => (
          <button key={k} class="option" role="menuitemradio" aria-checked={sort.value === k} onClick={() => { sort.value = k; setChoosing(false); }}><span>{t(label)}</span>{sort.value === k && <Icon name="check" size={18} />}</button>))}</div></>}
      </div>
    </section>
  );
}
