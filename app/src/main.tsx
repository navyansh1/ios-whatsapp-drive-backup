import { effect, signal } from '@preact/signals';
import { ask, EMAIL, MAKER, native, news, ownBar, RATE, sample, saved, SITE, SUPPORT, type Facts } from './native';
import { render } from 'preact';
import type { ComponentChildren } from 'preact';
import { useEffect, useLayoutEffect, useRef, useState } from 'preact/hooks';
import { search, starred, type Chat, type Item, type Tab } from './db';
import { ChatScreen } from './chat';
import { GalleryScreen, InfoScreen } from './gallery';
import { chats, phase, problem, progress, rev, start, update, updating } from './store';
import { Avatar, bytes, describe, Glide, go, Icon, iconFor, leaving, listDate, Loading, mark, route, Skeleton, Spinner } from './ui';
import { ShareSheet } from './share';
import { orderFor, SizeGrid, StorageScreen } from './storage';
import { BASE } from './source';
import { choose, chosen, LANGUAGES, language, locale, t, type Language } from './words';
import { connect, connected, expired, finishSignIn, signIn, signOut } from './account';
import { Flow } from './flow';
import { Aid, aid, Guide, prepare, save, send } from './guide';
import { PrivacyScreen } from './privacy';
import { change, ICONS, look, MODES, THEMES } from './look';
import './screen';
import './style.css';

/** The viewers are fetched right after the chats are on screen, so the app itself opens faster. */
const viewers = signal<{ Viewer: typeof import('./viewer').Viewer; FileScreen: typeof import('./files').FileScreen } | null>(null);
const loadViewers = () => Promise.all([import('./viewer'), import('./files')]).then(
  ([{ Viewer }, { FileScreen }]) => { viewers.value = { Viewer, FileScreen }; }, () => { setTimeout(loadViewers, 4000); });

type Filter = 'all' | 'people' | 'groups' | 'archived';

function MessageHits({ items, query }: { items: Item[]; query: string }) {
  return <>{items.map(item => (
    <button key={item.id} class="chatrow hit" onClick={() => go(`/chat/${item.chat}?at=${item.pos}${query ? `&q=${encodeURIComponent(query)}` : ''}`)}>
      <span class="grow"><span class="top"><b>{item.chat_name}</b><time>{listDate(item.ts)}</time></span>
        <span class="last two">{item.from_me ? t('You: ') : item.sender_name && item.sender_name !== item.chat_name ? `${item.sender_name}: ` : ''}{mark(describe(item.kind, item.text || item.media_name || ''), query)}</span></span>
    </button>))}</>;
}

function ChatList() {
  const [filter, setFilter] = useState<Filter>('all');
  const [query, setQuery] = useState('');
  const [hits, setHits] = useState<Item[]>([]);
  const [more, setMore] = useState(false);
  const [seeking, setSeeking] = useState(false);
  const term = query.trim();
  useEffect(() => {
    if (term.length < 2) { setHits([]); setSeeking(false); return; }
    let live = true;
    setSeeking(true);
    const timer = setTimeout(async () => {
      const found = await search(term, null);
      if (live) { setHits(found); setMore(found.length === 60); setSeeking(false); }
    }, 120);
    return () => { live = false; clearTimeout(timer); };
  }, [term]);
  const lower = term.toLocaleLowerCase();
  const shown = chats.value.filter(c => (term ? c.name.toLocaleLowerCase().includes(lower)
    : filter === 'archived' ? c.archived : !c.archived && (filter === 'all' || (filter === 'groups') === !!c.is_group)));
  const archived = chats.value.some(c => c.archived);
  const span = Math.round((Date.now() / 1000 - Math.min(...chats.value.map(c => c.first_ts).filter(ts => ts > 1.2e9))) / 31557600);
  const hint = span > 1 ? t('Search {0} years of chats', span) : t('Search all messages and files');
  return (
    <section class="screen root list">
      <div class="scroll" onScroll={() => (document.activeElement as HTMLElement)?.blur?.()}>
        <header class="bar big"><h1>My Attic</h1><Updating /></header>
        <label class="searchbox">{seeking ? <Spinner label={t('Searching')} /> : <Icon name="search" size={18} />}<input type="search" value={query} placeholder={hint} enterkeyhint="search" autocomplete="off"
          onInput={e => setQuery(e.currentTarget.value)} /></label>
        {!term && <Glide class="pills" label={t('Filter')} value={filter} onPick={setFilter}
          items={(['all', 'people', 'groups', ...(archived ? ['archived'] : [])] as Filter[]).map(key => ({ key, body: t(key[0].toUpperCase() + key.slice(1)) }))} />}
        {term && !!shown.length && <h3 class="group">{t('Chats')}</h3>}
        {shown.map(c => <Row key={c.id} chat={c} query={term} />)}
        {term && <h3 class="group">{t('Messages')}</h3>}
        {term && <MessageHits items={hits} query={term} />}
        {term && more && <button class="textbutton" onClick={async () => {
          const next = await search(term, null, 60, hits.length);
          setHits([...hits, ...next]); setMore(next.length === 60);
        }}>{t('Show more')}</button>}
        {seeking && !hits.length && <Skeleton kind="rows" count={5} />}
        {term.length >= 2 && !seeking && !hits.length && <p class="empty">{t('No messages match “{0}”.', term)}</p>}
      </div>
    </section>
  );
}

/** Shown beside the title while the phone looks for, or fetches, a newer backup. */
const Updating = () => (updating.value ? <span class="updating" role="status"><Spinner size={15} label="" />{progress.value ? t('New messages {0}%', Math.round(progress.value * 100)) : t('Checking for new messages')}</span> : null);

const Row = ({ chat, query }: { chat: Chat; query: string }) => (
  <button class="chatrow" onClick={() => go(`/chat/${chat.id}`)}>
    <Avatar name={chat.name} picture={chat} id={chat.id} />
    <span class="grow"><span class="top"><b>{mark(chat.name, query)}</b><time>{listDate(chat.last_ts)}</time></span>
      <span class="last">{chat.last_from_me ? t('You: ') : chat.is_group && chat.last_sender ? `${chat.last_sender}: ` : ''}
        {iconFor(chat.last_kind) && <Icon name={iconFor(chat.last_kind)} size={14} />} {describe(chat.last_kind, chat.last_text)}</span></span>
  </button>
);

function Starred() {
  const [items, setItems] = useState<Item[] | null>(null);
  useEffect(() => { void starred().then(setItems); }, [rev.value]);
  return <section class="screen root"><header class="bar big"><h1>{t('Starred')}</h1></header><div class="scroll">
    {!items && <Skeleton kind="rows" />}
    {items && (items.length ? <MessageHits items={items} query="" /> : <p class="empty">{t('No starred messages.')}</p>)}</div></section>;
}

function Settings() {
  const [used, setUsed] = useState<number | null>(null);
  const [note, setNote] = useState('');
  const [facts, setFacts] = useState<Facts | null>(null);
  const measure = () => (native ? ask<number>('usage').then(setUsed) : navigator.storage?.estimate?.().then(e => setUsed(e.usage ?? 0)));
  useEffect(() => { if (native) void ask<Facts>('facts').then(setFacts); }, []);
  useEffect(() => { void measure(); }, []);
  const total = chats.value.reduce((sum, c) => sum + c.total, 0);
  // Opens a new email. A phone without a mail app gets the address copied instead.
  const write = async () => {
    const link = `mailto:${EMAIL}?subject=${encodeURIComponent(`My Attic ${facts?.version ?? ''}`.trim())}`;
    if (!native) { location.href = link; return; }
    if (await ask<boolean>('openurl', { url: link })) return;
    await ask('copy', { text: EMAIL });
    setNote(t('Write to {0}. The address was copied.', EMAIL));
  };
  return (
    <section class="screen root"><header class="bar big"><h1>{t('Settings')}</h1></header><div class="scroll">
      <div class="card look"><h3>{t('Theme')}</h3>
        <div class="choices">{THEMES.map(([key, label]) => (
          <button key={key} class={`choice ${look.value.theme === key ? 'on' : ''}`} aria-pressed={look.value.theme === key} onClick={() => change({ theme: key })}>
            <span style={{ backgroundImage: `url(${BASE}look-${key}-${document.documentElement.dataset.mode}.webp)` }} />{t(label)}</button>))}</div>
        <Glide class="pills" label={t('Light or dark')} value={look.value.mode} items={MODES.map(([key, body]) => ({ key, body: t(body) }))} onPick={mode => change({ mode })} /></div>
      <div class="card look"><h3>{t('App icon')}</h3>
        <div class="choices">{ICONS.map(([key, label]) => (
          <button key={key} class={`choice ${look.value.icon === key ? 'on' : ''}`} aria-pressed={look.value.icon === key} onClick={() => change({ icon: key })}><img src={`${BASE}icon-${key}.png`} alt="" />{t(label)}</button>))}</div>
        {!native && <p>{t('iPhones only read the icon when a web app is added. To switch it, open My Attic in Safari, choose the icon here, then add it to your Home Screen again.')}</p>}</div>
      <div class="card"><label class="option"><Icon name="globe" /><span>{t('Language')}</span>
        <select value={chosen ?? ''} onChange={e => choose((e.currentTarget.value || null) as Language | null)}><option value="">{t('Automatic')}</option>{LANGUAGES.map(([key, name]) => <option key={key} value={key}>{name}</option>)}</select></label></div>
      <div class="card"><div class="option"><Icon name="chat" /><span>{t('{0} messages in {1} chats', total.toLocaleString(locale), chats.value.length)}</span></div>
        <button class="option" onClick={() => go('/storage')}><Icon name="disk" /><span>{t('Storage by chat')}</span><Icon name="right" size={16} /></button>
        <div class="option"><Icon name="document" /><span>{t('Backup number')}</span><small>{rev}</small></div>
        <div class="option"><Icon name="image" /><span>{t('Stored on this phone')}</span><small>{used == null ? <Spinner /> : bytes(used)}</small></div></div>
      <div class="card">
        <button class="option" disabled={updating.value} onClick={async () => setNote(await update() ? t('Updated to the newest backup.') : problem.value || t('You already have the newest backup.'))}>{updating.value ? <Spinner size={22} /> : <Icon name="down" />}<span>{updating.value ? (progress.value ? t('Getting new messages, {0}%', Math.round(progress.value * 100)) : t('Checking…')) : t('Check for a newer backup')}</span></button>
        <button class="option" onClick={async () => { await (native ? ask('clearmedia') : caches.delete('media')); await measure(); setNote(t('Opened photos and videos were removed from this phone. They are still in your backup.')); }}><Icon name="close" /><span>{t('Free up space on this phone')}</span></button></div>
      {facts && <div class="card"><button class="option" role="switch" aria-checked={facts.lock} onClick={async () => { const lock = await ask<boolean>('lock', { on: !facts.lock }); setFacts({ ...facts, lock }); }}>
        <Icon name="lock" /><span>{t('Lock with Face ID')}</span><i class={`switch ${facts.lock ? 'on' : ''}`} /></button></div>}
      {native && sample.on && <div class="card"><button class="option" onClick={() => void signOut()}><Icon name="close" /><span>{t('Leave the sample chats')}</span></button></div>}
      {!LOCAL && !(native && sample.on) && <div class="card"><button class="option" onClick={() => { if (confirm(native ? t('Sign out and delete all chats, photos and videos from this iPhone? Your backup in Google Drive stays safe.') : t('Remove all chats, photos and videos from this phone? Your backup in Google Drive stays safe.'))) void signOut(); }}><Icon name="person" /><span>{native ? t('Sign out and delete everything here') : t('Sign out and clear this phone')}</span></button></div>}
      <div class="card">
        <button class="option" onClick={() => { aid.value = 'guide'; }}><Icon name="help" /><span>{t('How to make a backup')}</span><Icon name="right" size={16} /></button>
        <a class="option" href={SUPPORT} target="_blank" rel="noopener noreferrer"><Icon name="chat" /><span>{t('Help and support')}</span><Icon name="right" size={16} /></a>
        <button class="option" onClick={() => go('/privacy')}><Icon name="lock" /><span>{t('Privacy policy')}</span><Icon name="right" size={16} /></button>
        </div>
      <div class="card">
        {native && <button class="option" onClick={() => void ask('openurl', { url: RATE })}><Icon name="star" /><span>{t('Rate My Attic')}</span><Icon name="right" size={16} /></button>}
        {!saved && <button class="option" onClick={save}><Icon name="down" /><span>{t('Save as an app')}</span><Icon name="right" size={16} /></button>}
        <button class="option" onClick={() => void write()}><Icon name="mail" /><span>{t('Send feedback')}</span><Icon name="right" size={16} /></button>
        <button class="option" onClick={() => void send()}><Icon name="share" /><span>{t('Share the app')}</span><Icon name="right" size={16} /></button>
        <a class="option" href={SITE} target="_blank" rel="noopener noreferrer"><Icon name="link" /><span>{t('Website')}</span><Icon name="right" size={16} /></a>
        {native && <div class="option"><Icon name="check" /><span>{t('Version')}</span><small>{facts?.version}</small></div>}</div>
      {note && <p class="empty">{note}</p>}
      <a class="maker" href={MAKER} target="_blank" rel="noopener noreferrer">{t('Made by {0}', 'NavyGeeks')}<Icon name="out" size={16} /></a>
    </div></section>
  );
}

const LOCAL = import.meta.env.DEV;                 // development uses the made-up sample chats

function Welcome() {
  const p = phase.value;
  const [busy, setBusy] = useState(false);
  // The very first start: the language, then three pictures of how it works, then signing in.
  const after = () => (localStorage.getItem('guided') ? 'in' : 'guide');
  const [step, setStep] = useState<'language' | 'guide' | 'in'>(chosen ? after : 'language');
  useEffect(() => { if (step === 'language' || step === 'guide') prepare(); }, []);
  // Where the phone can do it, the icon travels from one page into the next. Elsewhere the new page rises in.
  const turn = (to: typeof step) => {
    if (!document.startViewTransition || matchMedia('(prefers-reduced-motion: reduce)').matches) return setStep(to);
    document.startViewTransition(async () => { setStep(to); await new Promise(resolve => setTimeout(resolve)); });
  };
  const guided = () => { localStorage.setItem('guided', '1'); turn('in'); };
  const begin = () => {
    if (LOCAL || connected()) return void update();
    setBusy(true);
    problem.value = '';
    signIn().then(() => { if (native) { setBusy(false); void update(); } }).catch(error => { const text = String(error.message ?? error); problem.value = text === 'cancelled' ? '' : t(text); setBusy(false); });
  };
  // Lets anyone look around before they have an archive of their own.
  const look_around = async () => { sample.set(true); problem.value = ''; await connect(); await update(); };
  if (p === 'empty') return <><section class="screen welcome first"><Flow /><div class="stage" key={step}>
    {step === 'language' && <><div class="head"><img class="logo small" src={`${BASE}icon-${look.value.icon}.png`} alt="My Attic" /><h1>{t('Choose your language')}</h1></div>
      <div class="languages">{[...LANGUAGES].sort((a, b) => Number(b[0] === language) - Number(a[0] === language)).map(([key, name]) =>
        <button key={key} lang={key} class={key === language ? 'on' : ''} onClick={() => { void choose(key, key !== language); if (key === language) turn(after()); }}>{name}{key === language && <Icon name="check" size={18} />}</button>)}</div></>}
    {step === 'guide' && <><button class="skip" onClick={guided}>{t('Skip')}</button><Guide end={t('Start')} onDone={guided} /></>}
    {step === 'in' && <><button class="iconbutton tongue left" aria-label={t('How to make a backup')} onClick={() => turn('guide')}><Icon name="help" /></button>
      <button class="iconbutton tongue" aria-label={t('Language')} onClick={() => turn('language')}><Icon name="globe" /></button>
      <div class="head"><img class="logo" src={`${BASE}icon-${look.value.icon}.png`} alt="My Attic" /><p>{t('Sign in to read your chats')}</p></div>
      <div class="deeds">{problem.value && <p class="error">{problem}</p>}
        <button class="primary wide" disabled={busy} onClick={begin}>{LOCAL || connected() ? t('Get my chats') : busy ? <><Spinner /> {t('Opening Google')}</> : t('Sign in with Google')}</button>
        {native && <button class="quiet" onClick={() => void look_around()}>{t('Look around with sample chats')}</button>}
        {!saved && <button class="quiet" onClick={save}>{t('Save as an app')}</button>}
        <button class="tiny" onClick={() => go('/privacy')}>{t('Privacy policy')}</button></div></>}</div></section>
    <Layer open={route.value === '/privacy'}><PrivacyScreen /></Layer><Aid /></>;
  return <section class="screen welcome"><Flow /><img class="logo" src={`${BASE}icon-${look.value.icon}.png`} alt="My Attic" />
    {p === 'starting' && <Loading label={t('Opening My Attic')} />}
    {p === 'downloading' && <><Loading label={progress.value > 0.98 ? t('Almost ready') : t('Getting your chats')} part={progress.value > 0.98 ? undefined : progress.value} /><div class="progress"><span style={{ width: `${progress.value * 100}%` }} /></div></>}
    {p === 'failed' && <><p class="error">{problem}</p><button class="primary" onClick={() => location.reload()}>{t('Try again')}</button></>}
  </section>;
}

const NAV = [['/', t('Chats'), 'chat'], ['/media/media', t('Media'), 'image'], ['/starred', t('Starred'), 'star'], ['/settings', t('Settings'), 'settings']] as const;

/** Lower screens stay in place underneath, so going back is instant and keeps its scroll position. */
function App() {
  useEffect(() => { setTimeout(loadViewers, 300); }, []);
  if (phase.value !== 'ready') return <Welcome />;
  const { Viewer, FileScreen } = viewers.value ?? {};
  const [path, queryString] = route.value.split('?');
  const params = new URLSearchParams(queryString);
  const parts = path.split('/').filter(Boolean);
  const chat = parts[0] === 'chat' ? chats.value.find(c => c.id === Number(parts[1])) : undefined;
  const section = parts[0] === 'chat' ? '' : parts[0] ?? '';
  const storage = section === 'storage', privacy = section === 'privacy', under = useRef({ section: 'settings', tab: undefined as string | undefined });
  const viewAt = parts.findIndex(part => part === 'view' || part === 'file');
  const photo = parts[viewAt] === 'view', file = parts[viewAt] === 'file';
  const inner = chat ? parts.slice(2, viewAt < 0 ? undefined : viewAt) : [];
  const tab = (chat ? inner[1] : storage ? undefined : parts[1]) as Tab | 'sizes' | undefined;
  // Storage slides over the screen it was opened from.
  if (!storage && !privacy && !chat) under.current = { section, tab };
  const base = storage || privacy ? under.current : { section, tab };
  const scope = storage && parts[1] && viewAt !== 1 ? parts[1] : tab === 'sizes' ? String(chat?.id) : null;
  const weighed = scope ? chats.value.find(c => c.id === Number(scope)) ?? null : null;
  const here = Math.max(0, NAV.findIndex(([to]) => base.section === to.split('/')[1]));
  const deep = !!chat || file || storage || privacy;               // photos open over the screen they came from, which stays in view
  return (
    <div class={`app ${deep ? 'deep' : ''}`}>
      <div class={`layer base ${deep ? 'behind' : ''}`} inert={deep || photo}><Flow on={!deep && !photo} />
        <div class="page" key={base.section}>{base.section === 'media' ? <GalleryScreen chat={null} tab={(base.tab as Tab) ?? 'media'} /> : base.section === 'starred' ? <Starred /> : base.section === 'settings' ? <Settings /> : <ChatList />}</div>
        {!ownBar && <Glide class="tabbar" role="navigation" label={t('Main')} onPick={to => go(to, true)} value={NAV[here][0]}
          items={NAV.map(([key, label, icon]) => ({ key, body: <><Icon name={icon} size={24} />{label}</> }))} />}
      </div>
      <Layer open={!!chat} covered={inner.length > 0 || file}>{chat && <ChatLayer chat={chat} params={params} active={!inner.length && viewAt < 0} />}</Layer>
      <Layer open={!!chat && inner[0] === 'info'} covered={!!tab || file}>{chat && <InfoScreen chat={chat} />}</Layer>
      <Layer open={!!chat && !!tab} covered={file}>{chat && tab && (tab === 'sizes' ? <SizeGrid scope={String(chat.id)} chat={chat} base={`/chat/${chat.id}/info/sizes`} /> : <GalleryScreen chat={chat} tab={tab} />)}</Layer>
      <Layer open={storage} covered={!!scope || file}><StorageScreen /></Layer>
      <Layer open={storage && !!scope} covered={file}>{storage && scope && <SizeGrid key={scope} scope={scope} chat={weighed} base={`/storage/${scope}`} />}</Layer>
      <Layer open={privacy}><PrivacyScreen /></Layer>
      <Layer open={file}>{file && (!FileScreen ? <section class="screen"><Loading /></section> : <FileScreen id={Number(parts[viewAt + 1])} inside={params.get('in')} path={path} />)}</Layer>
      <Layer open={photo} kind="top">{photo && (!Viewer ? <section class="screen viewer early"><Loading label={t('Opening')} /></section> : <Viewer id={Number(parts[viewAt + 1])} chatId={chat?.id ?? null} order={scope ? orderFor(scope) : null} />)}</Layer>
      <ShareSheet /><Aid />
      {ownBar && <OwnBar at={here} shown={!deep && !photo && !aid.value} />}
    </div>
  );
}

/** Keeps the iPhone's own Liquid Glass bar in step with the screens. */
function OwnBar({ at, shown }: { at: number; shown: boolean }) {
  const { theme, mode } = look.value, dark = document.documentElement.dataset.mode;
  const tell = (visible: boolean) => ask('bar', { names: NAV.map(([, label]) => label), at, shown: visible, accent: getComputedStyle(document.documentElement).getPropertyValue('--accent').trim() }).catch(() => {});
  useEffect(() => void tell(shown), [at, shown, theme, mode, dark]);
  useEffect(() => {
    news.tab = to => go(NAV[to][0], true);
    return () => { news.tab = undefined; void tell(false); };
  }, []);
  return null;
}

/** One screen in the stack. Slides in, and stays just long enough to slide out again. */
function Layer({ open, covered = false, kind = '', children }: { open: boolean; covered?: boolean; kind?: string; children: ComponentChildren }) {
  const [state, setState] = useState<'closed' | 'open' | 'closing'>(open ? 'open' : 'closed');
  const held = useRef(children);
  if (open) held.current = children;
  useLayoutEffect(() => {
    if (open) return setState('open');
    if (state !== 'open') return;
    if (!leaving.byButton) return setState('closed');
    setState('closing');
    const timer = setTimeout(() => { leaving.byButton = false; setState('closed'); }, 300);
    return () => clearTimeout(timer);
  }, [open]);
  if (!open && state === 'closed') return null;
  return <div class={`layer ${kind} ${covered ? 'behind' : ''} ${!open && state === 'closing' ? 'closing' : ''}`} inert={!open || covered}>{kind !== 'top' && <Flow on={!covered} />}{held.current}</div>;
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

effect(() => { if (expired.value) { expired.value = false; aid.value = 'again'; } });
if ('serviceWorker' in navigator && import.meta.env.PROD && !native) void navigator.serviceWorker.register(`${BASE}sw.js`);
void (async () => {
  if (!LOCAL) await connect();
  try {
    if (!LOCAL && await finishSignIn()) { await start(); if (phase.value === 'empty') void update(); return; }
  } catch (error) {
    problem.value = String((error as Error)?.message ?? error);
  }
  await start();
})();
render(<App />, document.getElementById('app')!);
