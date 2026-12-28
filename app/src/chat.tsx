// One conversation: bubbles, day dividers, replies, search inside the chat, jump to date.
import { signal } from '@preact/signals';
import { memo } from 'preact/compat';
import { useEffect, useLayoutEffect, useRef, useState } from 'preact/hooks';
import { itemById, matchPositions, messagesBetween, posAtDate, type Chat, type Item } from './db';
import { source } from './store';
import { t } from './words';
import { Avatar, back, Button, bytes, clock, dayKey, dayTitle, describe, DocIcon, fileName, go, Icon, iconFor, open, PlayIcon, release, Skeleton, Spinner, rich, time, useThumb } from './ui';

const PAGE = 50;
const FIRST = 22;                 // enough to fill the screen while it slides in; the rest follows

// --- voice messages: one shared player, so starting one stops the other ---------------------------
const player = new Audio();
player.preload = 'none';
const playing = signal<{ id: number; at: number; length: number; paused: boolean; failed?: boolean; waiting?: boolean } | null>(null);
const speed = signal(1);
const sync = () => { if (playing.value && player.hasAttribute('src')) playing.value = { ...playing.value, at: player.currentTime, paused: player.paused, length: Number.isFinite(player.duration) ? player.duration : playing.value.length }; };
for (const name of ['timeupdate', 'play', 'pause', 'loadedmetadata']) player.addEventListener(name, sync);
for (const [name, waiting] of [['loadstart', true], ['waiting', true], ['stalled', true], ['playing', false], ['canplay', false], ['pause', false]] as const)
  player.addEventListener(name, () => { if (playing.value && player.hasAttribute('src')) playing.value = { ...playing.value, waiting }; });
player.addEventListener('ended', () => { playing.value = null; release(player); });
// A paused recording would stay on the lock screen, so it is let go when the app is left, and picked up again from there.
let resume = 0;
document.addEventListener('visibilitychange', () => {
  if (!document.hidden || !player.paused || !player.hasAttribute('src')) return;
  resume = player.currentTime;
  release(player);
});
player.addEventListener('error', () => { if (playing.value && player.hasAttribute('src')) playing.value = { ...playing.value, paused: true, failed: true }; });

export function Voice({ item }: { item: Item }) {
  const now = playing.value?.id === item.id ? playing.value : null;
  const url = source.mediaUrl(item);
  const length = now?.length || item.duration || 0;
  const toggle = () => {
    if (now && !now.failed && player.hasAttribute('src')) return void (player.paused ? player.play() : player.pause());
    const from = now && !now.failed ? resume : 0;
    playing.value = { id: item.id, at: from, length: item.duration, paused: false };
    player.src = url!;
    if (from) player.addEventListener('loadedmetadata', () => { player.currentTime = from; }, { once: true });
    if (window.MediaMetadata) navigator.mediaSession.metadata = new MediaMetadata({ title: t('Voice message'), artist: item.from_me ? t('You') : item.sender_name ?? item.chat_name ?? 'My Attic' });
    player.playbackRate = player.defaultPlaybackRate = speed.value;
    player.play().catch(() => {});
  };
  if (!url) return <Missing item={item} />;
  return (
    <div class="voice">
      <button class="play" onClick={toggle} aria-label={now && !now.paused ? t('Pause') : t('Play')}>{now?.waiting && !now.failed ? <Spinner size={20} label={t('Loading recording')} /> : <PlayIcon paused={!now || now.paused} />}</button>
      <div class="track">
        <input type="range" min={0} max={length || 1} step={0.1} value={now?.at ?? 0} aria-label={t('Position')}
          disabled={!now} onInput={e => { player.currentTime = Number(e.currentTarget.value); }} />
        <small>{now?.failed ? t('Could not play this recording') : clock(now ? now.at : length)}</small>
      </div>
      {now && <button class="speed" aria-label={t('Playback speed')} onClick={() => {
        speed.value = speed.value === 1 ? 1.5 : speed.value === 1.5 ? 2 : 1;
        player.playbackRate = player.defaultPlaybackRate = speed.value;
      }}>{speed.value}×</button>}
    </div>
  );
}

const Missing = ({ item }: { item: Item }) => (
  <div class="missing"><Icon name={iconFor(item.kind) ?? 'document'} size={20} />
    <span>{describe(item.kind, item.media_name ?? '')}<small>{t('Was not on the phone during the backup')}</small></span></div>
);

function Picture({ item, base }: { item: Item; base: string }) {
  const url = useThumb(item);
  if (!item.media) return <Missing item={item} />;
  const ratio = item.w && item.h ? Math.min(1.9, Math.max(0.62, item.w / item.h)) : 1;
  return (
    <button class={`picture ${item.kind} ${!url && item.pack != null ? 'shimmer' : ''}`} style={{ aspectRatio: String(ratio), width: ratio < 1 ? 220 : 270 }}
      data-item={item.id} onClick={() => open(base, item)} aria-label={describe(item.kind, '')}>
      {url && <img src={url} alt="" decoding="async" />}
      {item.kind !== 'image' && item.kind !== 'sticker' && <span class="playbadge"><PlayIcon size={26} /></span>}
      {item.kind === 'video' && <span class="length">{clock(item.duration)}</span>}
    </button>
  );
}

interface Extra { reactions?: [string, string][]; poll?: { q: string; options: [string, number][] } | null; call?: { video: boolean; answered: boolean; seconds: number } | null }
const extraOf = (item: Item): Extra => { try { return item.extra ? JSON.parse(item.extra) : {}; } catch { return {}; } };

function Reactions({ list }: { list: [string, string][] }) {
  const [open, setOpen] = useState(false);
  const kinds = [...new Set(list.map(([emoji]) => emoji))];
  return (
    <button class={`reactions ${open ? 'open' : ''}`} onClick={() => setOpen(!open)} aria-label={`${list.length} reactions`}>
      {open ? list.map(([emoji, who], i) => <span key={i}>{emoji} {who}</span>) : <>{kinds.slice(0, 4).join('')}{list.length > 1 && <small>{list.length}</small>}</>}
    </button>
  );
}

function Poll({ poll }: { poll: NonNullable<Extra['poll']> }) {
  const most = Math.max(1, ...poll.options.map(([, votes]) => votes));
  return <div class="votes">{poll.options.map(([name, votes], i) => (
    <div key={i}><span>{name}<b>{votes}</b></span><i><u style={{ width: `${(votes / most) * 100}%` }} /></i></div>))}</div>;
}

function Call({ call, mine }: { call: NonNullable<Extra['call']>; mine: boolean }) {
  const what = call.video ? 'Video call' : t('Voice call');
  return <div class="missing"><Icon name={call.video ? 'video' : 'phone'} size={20} />
    <span>{t(call.answered ? what : mine ? `${what}, no answer` : `Missed ${what.toLowerCase()}`)}{call.answered && <small>{clock(call.seconds)}</small>}</span></div>;
}

function Body({ item, base, query }: { item: Item; base: string; query: string }) {
  switch (item.kind) {
    case 'image': case 'video': case 'gif': case 'sticker': return <Picture item={item} base={base} />;
    case 'audio': return <Voice item={item} />;
    case 'document': return item.media ? (
      <button class="file doc" onClick={() => open(base, item)}><DocIcon item={item} />
        <span><b>{fileName(item)}</b><small>{(item.ext || 'file').toUpperCase()} · {bytes(item.size ?? 0)}</small></span></button>) : <Missing item={item} />;
    case 'location': return (
      <a class="file" href={`https://maps.apple.com/?ll=${item.lat},${item.lon}&q=Location`} target="_blank" rel="noopener noreferrer">
        <span class="fileicon"><Icon name="pin" /></span><span><b>{t('Location')}</b><small>{item.lat?.toFixed(4)}, {item.lon?.toFixed(4)}</small></span></a>);
    case 'poll': { const { poll } = extraOf(item); return poll ? <Poll poll={poll} /> : null; }
    case 'call': { const { call } = extraOf(item); if (call) return <Call call={call} mine={!!item.from_me} />; break; }
    case 'text': case 'deleted': case 'system': return null;
  }
  return <div class="missing"><Icon name={iconFor(item.kind) ?? 'document'} size={20} /><span>{describe(item.kind, '')}</span></div>;
}

/** WhatsApp stores most notices as a number only, so just the ones with words can say what happened. */
function notice(item: Item, group: boolean) {
  const words = /^[{\d]|@(s\.whatsapp\.net|g\.us|lid)/.test(item.text) ? '' : item.text;
  if (!words) return group ? t('Group update') : t('Chat notice');
  return group && (extraOf(item) as { event?: number }).event === 1 ? t('Group renamed to “{0}”', words) : words;
}

const Bubble = memo(({ item, group, first, base, query, flash }: { item: Item; group: boolean; first: boolean; base: string; query: string; flash: boolean }) => {
  if (item.kind === 'system') return <div class="system" data-pos={item.pos}>{notice(item, group)}</div>;
  const deleted = item.kind === 'deleted';
  const reactions = item.extra?.includes('"reactions"') ? extraOf(item).reactions : undefined;
  const said = item.text && !(item.kind === 'document' && fileName(item) === item.text) && <span class="text">{rich(item.text, query)}</span>;
  return (
    <div class={`row ${reactions ? 'reacted' : ''} ${item.from_me ? 'me' : ''} ${first ? 'first' : ''} ${flash ? 'flash' : ''}`} data-pos={item.pos}>
      <div class={`bubble ${item.kind}`}>
        {group && first && !item.from_me && <div class="sender" style={{ color: `var(--name-${(item.sender ?? 0) % 6})` }}>{item.sender_name}</div>}
        {item.reply != null && (
          <button class="quote" onClick={() => go(`/chat/${item.chat}?id=${item.reply}`)}>
            <b>{item.reply_from_me ? t('You') : item.reply_sender || t('Reply')}</b><span>{describe(item.reply_kind ?? '', item.reply_text ?? '')}</span>
          </button>)}
        {item.kind === 'poll' && said}
        <Body item={item} base={base} query={query} />
        {deleted ? <span class="text gone">{describe('deleted', '')}</span> : item.kind !== 'poll' && said}
        <span class="stamp">{item.revoked && !deleted ? `${t('Deleted later')} · ` : ''}{item.edited ? `${t('Edited')} · ` : ''}{item.starred ? '★ ' : ''}{time(item.ts)}</span>
        {reactions && <Reactions list={reactions} />}
      </div>
    </div>
  );
});

export function ChatScreen({ chat, at, jumpId, initialQuery, find }: { chat: Chat; at: number | null; jumpId: number; initialQuery: string; find: boolean }) {
  const scroller = useRef<HTMLDivElement>(null);
  const [items, setItems] = useState<Item[]>([]);
  const [loaded, setLoaded] = useState(false);
  const [seeking, setSeeking] = useState(false);
  const [flash, setFlash] = useState<number | null>(null);
  const [searching, setSearching] = useState(!!initialQuery || find);
  const [query, setQuery] = useState(initialQuery);
  const [matches, setMatches] = useState<number[]>([]);
  const [current, setCurrent] = useState(0);
  const range = useRef({ from: 0, to: 0, busy: false, token: 0 });
  const adjust = useRef<{ height: number; top: number } | null>(null);
  const target = useRef<number | null>(null);
  const base = `/chat/${chat.id}`;

  async function show(pos: number | null) {
    const token = ++range.current.token;
    const from = Math.max(0, pos == null ? chat.total - FIRST : pos - PAGE);
    const to = pos == null ? chat.total : Math.min(chat.total, pos + PAGE);
    const found = await messagesBetween(chat.id, from, to);
    if (token !== range.current.token) return;
    range.current = { from, to, busy: false, token };
    target.current = pos;
    setItems(found);
    setLoaded(true);
    if (pos == null) { scroller.current?.scrollTo(0, 0); setTimeout(() => { if (token === range.current.token) void more(true); }, 380); }
    else { setFlash(pos); setTimeout(() => setFlash(null), 1800); }
  }
  useEffect(() => { void show(at); }, [chat.id, at]);
  useEffect(() => { if (jumpId) void itemById(jumpId).then(item => item && show(item.pos)); }, [jumpId]);
  useEffect(() => { if (find) setSearching(true); }, [find]);

  async function more(older: boolean) {
    const r = range.current;
    if (r.busy || (older ? r.from === 0 : r.to >= chat.total)) return;
    r.busy = true;
    const { token } = r;
    const [from, to] = older ? [Math.max(0, r.from - PAGE), r.from] : [r.to, Math.min(chat.total, r.to + PAGE)];
    const extra = await messagesBetween(chat.id, from, to);
    if (token !== range.current.token) return;
    const box = scroller.current!;
    if (older) r.from = from;
    else { r.to = to; adjust.current = { height: box.scrollHeight, top: box.scrollTop }; }
    setItems(now => (older ? [...extra, ...now] : [...now, ...extra]));
    r.busy = false;
  }

  // The list is laid out bottom-up, so loading older messages never moves what you are reading.
  // Loading newer ones would, so that is corrected before the screen is painted.
  useLayoutEffect(() => {
    const box = scroller.current!;
    if (target.current != null) {
      box.querySelector(`[data-pos="${target.current}"]`)?.scrollIntoView({ block: 'center' });
      target.current = null;
    } else if (adjust.current) {
      box.scrollTop = adjust.current.top - (box.scrollHeight - adjust.current.height);
    }
    adjust.current = null;
  }, [items]);

  const onScroll = () => {
    const box = scroller.current!;
    if (box.scrollHeight - box.clientHeight + box.scrollTop < 1400) void more(true);
    if (-box.scrollTop < 900) void more(false);
  };

  useEffect(() => {
    if (!searching || query.trim().length < 2) { setMatches([]); setSeeking(false); return; }
    let live = true;
    setSeeking(true);
    const timer = setTimeout(async () => {
      const found = (await matchPositions(query, chat.id)).map(m => m.pos);
      if (!live) return;
      setSeeking(false);
      setMatches(found);
      const start = at != null ? Math.max(0, found.indexOf(at)) : 0;
      setCurrent(start);
      if (found.length) void show(found[start]);
    }, 160);
    return () => { live = false; clearTimeout(timer); };
  }, [query, searching]);
  const step = (by: number) => {
    if (!matches.length) return;
    const next = (current + by + matches.length) % matches.length;
    setCurrent(next);
    void show(matches[next]);
  };

  const rows = [];
  for (let i = items.length - 1; i >= 0; i--) {
    const item = items[i], before = items[i - 1];
    const newDay = before ? dayKey(before.ts) !== dayKey(item.ts) : item.pos === 0;
    const first = newDay || !before || before.sender !== item.sender || before.from_me !== item.from_me || before.kind === 'system';
    // Several notices in a row that say the same are shown once.
    if (!newDay && item.kind === 'system' && before?.kind === 'system' && notice(before, !!chat.is_group) === notice(item, !!chat.is_group)) continue;
    rows.push(<Bubble key={item.id} item={item} group={!!chat.is_group} first={first} base={base}
      query={searching ? query : ''} flash={flash === item.pos} />);
    if (newDay) rows.push(<div key={`d${item.id}`} class="day"><span>{dayTitle(item.ts)}</span></div>);
  }

  return (
    <section class="screen chat">
      <header class="bar">
        <Button icon="back" label={t('Back')} onClick={back} />
        {searching ? (
          <input class="field" type="search" autofocus value={query} placeholder={t('Search in this chat')} enterkeyhint="search"
            onInput={e => setQuery(e.currentTarget.value)} />
        ) : (
          <button class="title" onClick={() => go(`${base}/info`)} aria-label={t('Contact info')}>
            <Avatar name={chat.name} picture={chat} size={38} id={chat.id} />
            <span><b>{chat.name}</b><small>{t('Tap for info and media')}</small></span>
          </button>
        )}
        <Button icon={searching ? 'close' : 'search'} label={searching ? t('Close search') : t('Search')} onClick={() => { setSearching(!searching); setQuery(''); }} />
      </header>
      <div class="messages" ref={scroller} onScroll={onScroll}>{loaded ? rows : <Skeleton kind="bubbles" />}
        {loaded && range.current.from > 0 && <div class="older"><Spinner size={22} label={t('Loading older messages')} /></div>}</div>
      {searching ? (
        <footer class="findbar">
          <label class="datejump" title={t('Jump to date')}><Icon name="calendar" />
            <input type="date" aria-label={t('Jump to date')} onChange={async e => {
              const day = new Date(`${e.currentTarget.value}T00:00`).getTime() / 1000;
              if (Number.isFinite(day)) void show(await posAtDate(chat.id, day));
            }} /></label>
          <span>{seeking ? <Spinner label={t('Searching')} /> : matches.length ? t('{0} of {1}', current + 1, matches.length) : query.trim().length > 1 ? t('No matches') : t('Search, or pick a date')}</span>
          <Button icon="up" label={t('Older match')} onClick={() => step(1)} disabled={!matches.length} />
          <Button icon="down" label={t('Newer match')} onClick={() => step(-1)} disabled={!matches.length} />
        </footer>
      ) : <footer class="readonly">{t('You can read and search here, not write')}</footer>}
    </section>
  );
}
