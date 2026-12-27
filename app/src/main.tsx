import { render } from 'preact';
import { useEffect, useState } from 'preact/hooks';
import { search, starred, type Chat, type Item, type Tab } from './db';
import { ChatScreen } from './chat';
import { GalleryScreen, InfoScreen } from './gallery';
import { Viewer } from './viewer';
import { chats, phase, problem, progress, rev, start, update, updating } from './store';
import { Avatar, bytes, describe, go, Icon, iconFor, listDate, mark, route } from './ui';
import { connect, connected, finishSignIn, signIn, signOut } from './account';
import './style.css';

type Filter = 'all' | 'people' | 'groups' | 'archived';

function MessageHits({ items, query }: { items: Item[]; query: string }) {
  return <>{items.map(item => (
    <button key={item.id} class="chatrow hit" onClick={() => go(`/chat/${item.chat}?at=${item.pos}${query ? `&q=${encodeURIComponent(query)}` : ''}`)}>
      <span class="grow"><span class="top"><b>{item.chat_name}</b><time>{listDate(item.ts)}</time></span>
        <span class="last two">{item.from_me ? 'You: ' : item.sender_name && item.sender_name !== item.chat_name ? `${item.sender_name}: ` : ''}{mark(describe(item.kind, item.text || item.media_name || ''), query)}</span></span>
    </button>))}</>;
}

function ChatList() {
  const [filter, setFilter] = useState<Filter>('all');
  const [query, setQuery] = useState('');
  const [hits, setHits] = useState<Item[]>([]);
  const [more, setMore] = useState(false);
  const term = query.trim();
  useEffect(() => {
    if (term.length < 2) { setHits([]); return; }
    let live = true;
    const timer = setTimeout(async () => {
      const found = await search(term, null);
      if (live) { setHits(found); setMore(found.length === 60); }
    }, 120);
    return () => { live = false; clearTimeout(timer); };
  }, [term]);
  const lower = term.toLocaleLowerCase();
  const shown = chats.value.filter(c => (term ? c.name.toLocaleLowerCase().includes(lower)
    : filter === 'archived' ? c.archived : !c.archived && (filter === 'all' || (filter === 'groups') === !!c.is_group)));
  const archived = chats.value.some(c => c.archived);
  return (
    <section class="screen root list">
      <header class="bar big"><h1>Chats</h1></header>
      <div class="scroll" onScroll={() => (document.activeElement as HTMLElement)?.blur?.()}>
        <label class="searchbox"><Icon name="search" size={18} /><input type="search" value={query} placeholder="Search all messages and files" enterkeyhint="search" autocomplete="off"
          onInput={e => setQuery(e.currentTarget.value)} /></label>
        {!term && <div class="pills">{(['all', 'people', 'groups', ...(archived ? ['archived'] : [])] as Filter[]).map(f => (
          <button key={f} class={f === filter ? 'on' : ''} onClick={() => setFilter(f)}>{f[0].toUpperCase() + f.slice(1)}</button>))}</div>}
        {term && !!shown.length && <h3 class="group">Chats</h3>}
        {shown.map(c => <Row key={c.id} chat={c} query={term} />)}
        {term && <h3 class="group">Messages</h3>}
        {term && <MessageHits items={hits} query={term} />}
        {term && more && <button class="textbutton" onClick={async () => {
          const next = await search(term, null, 60, hits.length);
          setHits([...hits, ...next]); setMore(next.length === 60);
        }}>Show more</button>}
        {term.length >= 2 && !hits.length && <p class="empty">No messages match “{term}”.</p>}
      </div>
    </section>
  );
}

const Row = ({ chat, query }: { chat: Chat; query: string }) => (
  <button class="chatrow" onClick={() => go(`/chat/${chat.id}`)}>
    <Avatar name={chat.name} picture={chat} id={chat.id} />
    <span class="grow"><span class="top"><b>{mark(chat.name, query)}</b><time>{listDate(chat.last_ts)}</time></span>
      <span class="last">{chat.last_from_me ? 'You: ' : chat.is_group && chat.last_sender ? `${chat.last_sender}: ` : ''}
        {iconFor(chat.last_kind) && <Icon name={iconFor(chat.last_kind)} size={14} />} {describe(chat.last_kind, chat.last_text)}</span></span>
  </button>
);

function Starred() {
  const [items, setItems] = useState<Item[] | null>(null);
  useEffect(() => { void starred().then(setItems); }, [rev.value]);
  return <section class="screen root"><header class="bar big"><h1>Starred</h1></header><div class="scroll">
    {items && (items.length ? <MessageHits items={items} query="" /> : <p class="empty">No starred messages.</p>)}</div></section>;
}

function Settings() {
  const [used, setUsed] = useState<number | null>(null);
  const [note, setNote] = useState('');
  const measure = () => navigator.storage?.estimate?.().then(e => setUsed(e.usage ?? 0));
  useEffect(() => { void measure(); }, []);
  const total = chats.value.reduce((sum, c) => sum + c.total, 0);
  return (
    <section class="screen root"><header class="bar big"><h1>Archive</h1></header><div class="scroll">
      <div class="card"><div class="option"><Icon name="chat" /><span>{total.toLocaleString()} messages in {chats.value.length} chats</span></div>
        <div class="option"><Icon name="document" /><span>Backup number</span><small>{rev}</small></div>
        <div class="option"><Icon name="image" /><span>Stored on this phone</span><small>{used == null ? '…' : bytes(used)}</small></div></div>
      <div class="card">
        <button class="option" disabled={updating.value} onClick={async () => setNote(await update() ? 'Updated to the newest backup.' : problem.value || 'You already have the newest backup.')}><Icon name="down" /><span>{updating.value ? 'Checking…' : 'Check for a newer backup'}</span></button>
        <button class="option" onClick={async () => { await caches.delete('media'); await measure(); setNote('Opened photos and videos were cleared from this phone. They are still in your archive.'); }}><Icon name="close" /><span>Free up space on this phone</span></button></div>
      {!LOCAL && <div class="card"><button class="option" onClick={() => { if (confirm('Remove all chats and media from this phone? Your archive in Google Drive stays as it is.')) void signOut(); }}><Icon name="person" /><span>Sign out and clear this phone</span></button></div>}
      {note && <p class="empty">{note}</p>}
    </div></section>
  );
}

const LOCAL = import.meta.env.DEV;                 // development uses the made-up sample chats

function Welcome() {
  const p = phase.value;
  const [busy, setBusy] = useState(false);
  const begin = () => {
    if (LOCAL || connected()) return void update();
    setBusy(true);
    signIn().catch(error => { problem.value = String(error.message ?? error); setBusy(false); });
  };
  return <section class="screen welcome"><div class="logo"><Icon name="chat" size={44} /></div><h1>Chat Archive</h1>
    {p === 'starting' && <p>Opening…</p>}
    {p === 'empty' && <><p>Your chats are downloaded once and then open instantly, even without internet.</p>{problem.value && <p class="error">{problem}</p>}
      <button class="primary" disabled={busy} onClick={begin}>{LOCAL || connected() ? 'Get my chats' : busy ? 'Opening Google…' : 'Sign in with Google'}</button></>}
    {p === 'downloading' && <><p>Getting your chats…</p><div class="progress"><span style={{ width: `${progress.value * 100}%` }} /></div></>}
    {p === 'failed' && <><p class="error">{problem}</p><button class="primary" onClick={() => location.reload()}>Try again</button></>}
  </section>;
}

const NAV = [['/', 'Chats', 'chat'], ['/media/media', 'Media', 'image'], ['/starred', 'Starred', 'star'], ['/settings', 'Archive', 'settings']] as const;

/** Lower screens stay in place underneath, so going back is instant and keeps its scroll position. */
function App() {
  if (phase.value !== 'ready') return <Welcome />;
  const [path, queryString] = route.value.split('?');
  const params = new URLSearchParams(queryString);
  const parts = path.split('/').filter(Boolean);
  const chat = parts[0] === 'chat' ? chats.value.find(c => c.id === Number(parts[1])) : undefined;
  const section = parts[0] === 'chat' ? '' : parts[0] ?? '';
  const viewAt = parts.indexOf('view');
  const inner = chat ? parts.slice(2, viewAt < 0 ? undefined : viewAt) : [];
  const tab = (chat ? inner[1] : parts[1]) as Tab | undefined;
  const depth = viewAt >= 0 ? 9 : chat ? 1 + inner.length : 0;
  return (
    <div class={`app ${depth ? 'deep' : ''}`}>
      <div class="layer base">
        {section === 'media' ? <GalleryScreen chat={null} tab={tab ?? 'media'} /> : section === 'starred' ? <Starred /> : section === 'settings' ? <Settings /> : <ChatList />}
        <nav class="tabbar">{NAV.map(([to, label, icon]) => { const on = to === '/' ? !section : section === to.split('/')[1];
          return <button key={to} class={on ? 'on' : ''} aria-current={on ? 'page' : undefined} onClick={() => go(to, true)}><Icon name={icon} size={24} />{label}</button>; })}</nav>
      </div>
      {chat && <div class={`layer ${inner.length ? 'under' : ''}`}><ChatLayer chat={chat} params={params} active={!inner.length && viewAt < 0} /></div>}
      {chat && inner[0] === 'info' && <div class={`layer ${tab ? 'under' : ''}`}><InfoScreen chat={chat} /></div>}
      {chat && tab && <div class="layer"><GalleryScreen chat={chat} tab={tab} /></div>}
      {viewAt >= 0 && <div class="layer top"><Viewer id={Number(parts[viewAt + 1])} chatId={chat?.id ?? null} /></div>}
      {!chat && !viewAt && <div class="layer blank" />}
    </div>
  );
}

function ChatLayer({ chat, params, active }: { chat: Chat; params: URLSearchParams; active: boolean }) {
  // While info or a photo is open on top, keep showing the place the chat was opened at.
  const [held, setHeld] = useState({ at: null as number | null, q: '', find: false, id: 0 });
  const at = params.get('at'), q = params.get('q') ?? '', find = params.has('find'), id = params.get('id');
  useEffect(() => {
    if (active && (at || q || find || id)) setHeld({ at: at ? Number(at) : null, q, find, id: Number(id ?? 0) });
  }, [active, at, q, find, id]);
  return <ChatScreen key={chat.id} chat={chat} at={active && at ? Number(at) : held.at} jumpId={active && id ? Number(id) : 0} initialQuery={q} find={active && find} />;
}

if ('serviceWorker' in navigator && import.meta.env.PROD) void navigator.serviceWorker.register('/sw.js');
void (async () => {
  if (!LOCAL) connect();
  try {
    if (!LOCAL && await finishSignIn()) { await start(); if (phase.value === 'empty') void update(); return; }
  } catch (error) {
    problem.value = String((error as Error)?.message ?? error);
  }
  await start();
})();
render(<App />, document.getElementById('app')!);
