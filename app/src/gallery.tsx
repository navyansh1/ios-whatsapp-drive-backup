// Contact info and the media gallery: months, dates, and a scrubber to jump through years quickly.
import { useEffect, useLayoutEffect, useMemo, useRef, useState } from 'preact/hooks';
import { chatSize, groupPeople, missing, tabCounts, tabItems, tabMonths, type Chat, type Item, type Tab } from './db';
import { Voice } from './chat';
import { aid } from './guide';
import { locale, t } from './words';
import { Avatar, back, Button, bytes, clock, date, dateTime, DocIcon, fileName, gigabytes, Glide, go, Icon, month, open, PlayIcon, Skeleton, Spinner, tileDate, useThumb } from './ui';

const TABS: [Tab, string][] = [['media', 'Media'], ['docs', 'Docs'], ['links', 'Links'], ['audio', 'Audio']];
const PAGE = 60, HEADER = 44, GAP = 2;
const ROW_HEIGHT: Record<Tab, number> = { media: 0, docs: 78, links: 84, audio: 96 };
const LINK = /https?:\/\/[^\s<>"]+/;

function Tile({ item, base }: { item: Item; base: string }) {
  const url = useThumb(item);
  return (
    <button class={`tile ${!url && item.pack != null ? 'shimmer' : ''}`} data-item={item.id} onClick={() => open(base, item)} aria-label={`${item.kind}, ${dateTime(item.ts)}`}>
      {url ? <img src={url} alt="" decoding="async" /> : <Icon name={item.kind === 'image' ? 'image' : 'video'} />}
      {item.kind !== 'image' && <span class="tilevideo"><PlayIcon size={12} />{clock(item.duration)}</span>}
      <span class="tiledate">{item.media ? tileDate(item.ts) : t('Not backed up')}</span>
    </button>
  );
}

function Line({ item, tab, base, showChat }: { item: Item; tab: Tab; base: string; showChat: boolean }) {
  const who = `${showChat ? `${item.chat_name} · ` : ''}${item.from_me ? t('You') : item.sender_name ?? ''}`;
  const inChat = () => go(`/chat/${item.chat}?at=${item.pos}`);
  if (tab === 'audio') return (
    <div class="line audio"><div class="grow"><small>{who} · {dateTime(item.ts)}</small><Voice item={item} /></div>
      <Button icon="chat" label={t('Show in chat')} onClick={inChat} /></div>);
  if (tab === 'links') {
    const link = item.text.match(LINK)?.[0] ?? '';
    return (
      <div class="line"><span class="fileicon"><Icon name="link" /></span>
        <a class="grow" href={link} target="_blank" rel="noopener noreferrer"><b>{link.replace(/^https?:\/\/(www\.)?/, '')}</b><small>{who} · {dateTime(item.ts)}</small></a>
        <Button icon="chat" label={t('Show in chat')} onClick={inChat} /></div>);
  }
  return (
    <button class="line" onClick={() => (item.media ? open(base, item) : inChat())}>
      <DocIcon item={item} />
      <span class="grow"><b>{fileName(item)}</b>
        <small>{item.media ? bytes(item.size ?? 0) : t('Not backed up')} · {who} · {dateTime(item.ts)}</small></span></button>);
}

/** Draws only the rows on screen, whatever the size of the collection. */
export function Gallery({ chat, tab, base }: { chat: Chat | null; tab: Tab; base: string }) {
  const box = useRef<HTMLDivElement>(null);
  const [months, setMonths] = useState<{ month: string; n: number }[] | null>(null);
  const [view, setView] = useState({ top: 0, height: 0, width: 0 });
  const [, redraw] = useState(0);
  const [scrub, setScrub] = useState<string | null>(null);
  const [absent, setAbsent] = useState(0);
  const pages = useRef(new Map<number, Item[] | 'loading'>());
  const chatId = chat?.id ?? null;

  useEffect(() => {
    let live = true;
    pages.current = new Map();
    setMonths(null);
    box.current?.scrollTo(0, 0);
    tabMonths(chatId, tab).then(m => { if (live) setMonths(m); });
    if (tab === 'media') missing(chatId).then(n => { if (live) setAbsent(n); }, () => {});
    return () => { live = false; };
  }, [chatId, tab]);

  useLayoutEffect(() => {
    const el = box.current!;
    const measure = () => setView({ top: el.scrollTop, height: el.clientHeight, width: el.clientWidth });
    const observer = new ResizeObserver(measure);
    observer.observe(el);
    measure();
    return () => observer.disconnect();
  }, []);

  const columns = tab === 'media' ? Math.max(3, Math.floor(view.width / 150)) : 1;
  const cell = tab === 'media' ? (view.width - GAP * (columns - 1)) / columns : ROW_HEIGHT[tab];
  const rowHeight = tab === 'media' ? cell + GAP : cell;
  const layout = useMemo(() => {
    let top = 0, start = 0;
    return (months ?? []).map(m => {
      const section = { ...m, top, start, height: HEADER + Math.ceil(m.n / columns) * rowHeight };
      top += section.height;
      start += m.n;
      return section;
    });
  }, [months, columns, rowHeight]);
  const total = layout.length ? layout[layout.length - 1].top + layout[layout.length - 1].height : 0;

  const need = (index: number): Item | null => {
    const page = Math.floor(index / PAGE);
    const held = pages.current.get(page);
    if (!held) {
      pages.current.set(page, 'loading');
      const store = pages.current;
      tabItems(chatId, tab, page * PAGE, PAGE).then(
        items => { store.set(page, items); redraw(n => n + 1); }, () => store.delete(page));
    }
    return Array.isArray(held) ? held[index % PAGE] ?? null : null;
  };

  const from = view.top - 500, to = view.top + view.height + 700;
  const drawn = [];
  if (view.width) for (const section of layout) {
    if (section.top > to || section.top + section.height < from) continue;
    drawn.push(<h3 key={section.month} style={{ top: section.top, height: HEADER }}>{month(section.month)}<small>{section.n.toLocaleString(locale)}</small></h3>);
    const firstRow = Math.max(0, Math.floor((from - section.top - HEADER) / rowHeight));
    const lastRow = Math.min(Math.ceil(section.n / columns), Math.ceil((to - section.top - HEADER) / rowHeight));
    for (let i = firstRow * columns; i < Math.min(section.n, lastRow * columns); i++) {
      const item = need(section.start + i);
      const style = { top: section.top + HEADER + Math.floor(i / columns) * rowHeight, left: (i % columns) * (cell + GAP),
        width: tab === 'media' ? cell : '100%', height: cell };
      drawn.push(<div key={`${section.month}-${i}`} class="slot" style={style}>
        {!item ? <span class={`shimmer ${tab === 'media' ? 'tile' : 'blank'}`} /> : (tab === 'media' ? <Tile item={item} base={base} /> : <Line item={item} tab={tab} base={base} showChat={!chat} />)}</div>);
    }
  }

  const span = Math.max(1, total - view.height);
  const drag = (event: PointerEvent) => {
    const rail = (event.currentTarget as HTMLElement).getBoundingClientRect();
    const y = Math.min(1, Math.max(0, (event.clientY - rail.top) / rail.height)) * span;
    box.current!.scrollTop = y;
    const section = layout.find(s => y < s.top + s.height) ?? layout[layout.length - 1];
    if (section) setScrub(month(section.month));
  };

  return (
    <div class="gallerywrap">
      <div class="gallery" ref={box} onScroll={e => { const el = e.currentTarget; setView(v => ({ ...v, top: el.scrollTop })); }}>
        <div class="canvas" style={{ height: total }}>{drawn}</div>
        {!months && <Skeleton kind={tab === 'media' ? 'tiles' : 'lines'} count={tab === 'media' ? 18 : 9} />}
        {months && !months.length && <p class="empty">{t('Nothing here.')}</p>}
        {months && !!absent && <button class="absent" onClick={() => { aid.value = 'missing'; }}>{t('{0} photos and videos are missing', absent.toLocaleString(locale))}<b>{t('Why?')}</b></button>}
      </div>
      {total > view.height * 2.5 && (
        <div class="scrubber" role="slider" aria-label={t('Jump through dates')} aria-valuenow={Math.round((view.top / span) * 100)}
          onPointerDown={e => { e.currentTarget.setPointerCapture(e.pointerId); drag(e); }}
          onPointerMove={e => { if (scrub) drag(e); }} onPointerUp={() => setScrub(null)} onPointerCancel={() => setScrub(null)}>
          <span class="thumb" style={{ top: `${Math.min(1, view.top / span) * 100}%` }}>{scrub && <b>{scrub}</b>}</span>
        </div>)}
    </div>
  );
}

export function GalleryScreen({ chat, tab }: { chat: Chat | null; tab: Tab }) {
  const base = chat ? `/chat/${chat.id}/info/${tab}` : `/media/${tab}`;
  return (
    <section class={`screen gallery-screen ${chat ? '' : 'root'}`}>
      <header class="bar">
        {chat && <Button icon="back" label={t('Back')} onClick={back} />}
        <div class="title"><span><b>{chat ? chat.name : t('All media')}</b>{chat && <small>{t('Media, docs, links and audio')}</small>}</span></div>
        <Button icon="sort" label={t('Sort by size')} onClick={() => go(chat ? `/chat/${chat.id}/info/sizes` : '/storage')} />
      </header>
      <Glide class="tabs" role="tablist" value={tab} items={TABS.map(([key, body]) => ({ key, body: t(body) }))}
        onPick={key => go(chat ? `/chat/${chat.id}/info/${key}` : `/media/${key}`, true)} />
      <Gallery key={tab} chat={chat} tab={tab} base={base} />
    </section>
  );
}

export function InfoScreen({ chat }: { chat: Chat }) {
  const [counts, setCounts] = useState<Partial<Record<Tab, number>> | null>(null);
  const [recent, setRecent] = useState<Item[]>([]);
  const [people, setPeople] = useState<{ name: string; n: number }[]>([]);
  const [size, setSize] = useState<number | null>(null);
  const base = `/chat/${chat.id}/info`;
  useEffect(() => {
    let live = true;
    tabCounts(chat.id).then(rows => { if (live) setCounts(Object.fromEntries(rows.map(r => [r.tab, r.n]))); });
    tabItems(chat.id, 'media', 0, 8).then(items => { if (live) setRecent(items); });
    chatSize(chat.id).then(n => { if (live) setSize(n); });
    if (chat.is_group) groupPeople(chat.id).then(p => { if (live) setPeople(p); });
    return () => { live = false; };
  }, [chat.id]);
  return (
    <section class="screen info">
      <header class="bar"><Button icon="back" label={t('Back')} onClick={back} /><div class="title"><span><b>{chat.is_group ? t('Group info') : t('Contact info')}</b></span></div></header>
      <div class="scroll">
        <div class="card person"><Avatar name={chat.name} picture={chat} size={104} id={chat.id} />
          <h2>{chat.name}</h2><p>{chat.is_group ? t('Group') : chat.jid.endsWith('@s.whatsapp.net') ? `+${chat.jid.split('@')[0]}` : t('Contact')}</p>
          <p>{t('{0} messages · {1} to {2}', chat.total.toLocaleString(locale), date(chat.first_ts), date(chat.last_ts))}</p></div>
        <div class="card">
          <button class="option" onClick={() => go(`${base}/media`)}><Icon name="image" /><span>{t('Photos and videos')}</span><small>{counts ? (counts.media ?? 0).toLocaleString(locale) : <Spinner />}</small><Icon name="right" size={16} /></button>
          {!!recent.length && <div class="strip">{recent.map(item => <div key={item.id} class="stripcell"><Tile item={item} base={`${base}/media`} /></div>)}</div>}
        </div>
        <div class="card">{([['docs', t('Documents'), 'document'], ['links', t('Links'), 'link'], ['audio', t('Voice messages and audio'), 'audio']] as const).map(([key, label, icon]) => (
          <button key={key} class="option" onClick={() => go(`${base}/${key}`)}><Icon name={icon} /><span>{t(label)}</span><small>{counts ? (counts[key] ?? 0).toLocaleString(locale) : <Spinner />}</small><Icon name="right" size={16} /></button>))}</div>
        <div class="card"><button class="option" onClick={() => go(`${base}/sizes`)}><Icon name="disk" /><span>{t('Storage, large to small')}</span><small>{size == null ? <Spinner /> : gigabytes(size)}</small><Icon name="right" size={16} /></button></div>
        <div class="card"><button class="option" onClick={() => go(`/chat/${chat.id}?find=1`)}><Icon name="search" /><span>{t('Search in this chat, or jump to a date')}</span><Icon name="right" size={16} /></button></div>
        {!!people.length && <div class="card"><h3>{t('{0} people who wrote here', people.length)}</h3>{people.map(p => <div class="option" key={p.name}><Icon name="person" /><span>{p.name}</span><small>{p.n.toLocaleString(locale)}</small></div>)}</div>}
      </div>
    </section>
  );
}
