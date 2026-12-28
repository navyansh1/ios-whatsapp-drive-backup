// How a backup is made, in three small pictures. Shown on the very first start, and again from Settings.
import { signal } from '@preact/signals';
import type { ComponentChildren } from 'preact';
import { useRef, useState } from 'preact/hooks';
import { signIn, signOut } from './account';
import { ask, native, offer, SITE } from './native';
import { look } from './look';
import { BASE } from './source';
import { Icon } from './ui';
import { t } from './words';

/** The small sheet that is open right now. The iPhone's own bar steps aside for it. */
export const aid = signal<'guide' | 'missing' | 'again' | 'save' | 'bye' | null>(null);
/** Saving the web version as an app: the browser's own question where there is one, otherwise how to do it. */
export const save = () => { if (offer.event) { offer.event.prompt(); offer.event = undefined; } else aid.value = 'save'; };

const icon = () => `${BASE}logo-${look.value.icon}.webp`, sky = () => `${BASE}look-${look.value.theme}-light.webp`;
// The pictures are 320 by 262 units large. What stands still is drawn once. What moves is a layer of its own, and only its transform and
// opacity change, so the graphics chip does all the moving.
const Art = ({ children, class: name = '' }: { children: ComponentChildren; class?: string }) => <svg class={`art ${name}`} viewBox="0 0 320 262" aria-hidden="true">{children}</svg>;
const at = (x: number, y: number, w: number, h: number) => ({ left: `${x / 3.2}%`, top: `${y / 2.62}%`, width: `${w / 3.2}%`, height: `${h / 2.62}%` });
const Dots = ({ x, y, long, up }: { x: number; y: number; long: number; up?: boolean }) => <i class={`way ${up ? 'up' : ''}`} style={at(x, y - 4, long, 8)}><b /></i>;
const Bubbles = ({ all, h }: { all: number[][]; h: number }) => <>{all.map(([x, y, w, mine], i) => <i key={y} class={`says${mine ? ' mine' : ''}`} style={{ ...at(x, y, w, h), '--n': i } as any} />)}</>;
/** What a thing is called, right below it. */
const Name = ({ x, y, children, note }: { x: number; y: number; children: string; note?: string }) => <span class="name" style={{ left: `${x / 3.2}%`, top: `${y / 2.62}%` }}>{children}{note && <small>{note}</small>}</span>;
const Drive = ({ x, y, size }: { x: number; y: number; size: number }) => <i class="plate" style={at(x - size * .3, y - size * .3, size * 1.6, size * 1.6)}><img src={`${BASE}google-drive.png`} alt="" /></i>;
const Phone = ({ x, y, w }: { x: number; y: number; w: number }) => {
  const h = w * 2.05, r = w * .2, e = w * .05;
  return <g><rect x={x} y={y} width={w} height={h} rx={r} class="case" /><rect x={x + e} y={y + e} width={w - 2 * e} height={h - 2 * e} rx={r - e} class="glass" /><rect x={x + w * .36} y={y + w * .11} width={w * .28} height={w * .075} rx={w * .04} class="case" /></g>;
};
const Mac = ({ x, y, w, id }: { x: number; y: number; w: number; id: string }) => {
  const h = w * .64, e = w * .03;
  return <g><clipPath id={id}><rect x={x + e} y={y + e} width={w - 2 * e} height={h - 2 * e} rx={w * .035} /></clipPath>
    <rect x={x} y={y} width={w} height={h} rx={w * .06} class="case" /><image href={sky()} x={x} y={y - w * .1} width={w} height={w * 1.16} preserveAspectRatio="xMidYMid slice" clip-path={`url(#${id})`} />
    <path class="base" d={`M${x - w * .1} ${y + h} h${w * 1.2} v${w * .02} a${w * .045} ${w * .045} 0 0 1 ${-w * .045} ${w * .045} h${-w * 1.11} a${w * .045} ${w * .045} 0 0 1 ${-w * .045} ${-w * .045} Z`} /></g>;
};

/** A hard disk with its lid off: the round platter, and the arm that reads it. */
const Disk = ({ x, y }: { x: number; y: number }) => <g transform={`translate(${x} ${y})`}>
  <rect width={54} height={77} rx={8} class="shell" /><rect x={3.500} y={3.500} width={47} height={70} rx={5.500} class="inside" />
  {[[8, 8], [46, 8], [8, 69], [46, 69]].map(([cx, cy]) => <circle key={`${cx}${cy}`} cx={cx} cy={cy} r={1.700} class="shell" />)}
  <circle cx={27} cy={30} r={20.500} class="platter" /><circle cx={27} cy={30} r={14.500} class="ring1" /><circle cx={27} cy={30} r={9.500} class="ring1" /><circle cx={27} cy={30} r={5.500} class="inside" /><circle cx={27} cy={30} r={2} class="platter" />
  <path d="M39.500 60 28.500 40.500" class="arm" /><circle cx={40} cy={61} r={6} class="shell" /><circle cx={40} cy={61} r={2.200} class="inside" /></g>;

const Get = () => <div class="pic"><Art><Mac x={45} y={36} w={230} id="mac1" /></Art><img class="appicon logo-in-mac" src={icon()} alt="" style={at(121, 66, 78, 78)} />
  <Art class="bob"><circle cx={204} cy={142} r={19} class="badge" /><path class="sign" d="M204 133v17M197 144l7 7 7-7" /></Art><Name x={160} y={208}>Mac</Name></div>;
const Press = () => <div class="pic"><Dots x={64} y={176} long={38} /><Dots x={218} y={176} long={36} /><Dots x={146} y={106} long={28} up />
  <Drive x={142} y={11} size={36} /><Name x={160} y={64}>Google Drive</Name>
  <Art><Phone x={18} y={118} w={46} /><Mac x={104} y={133} w={112} id="mac2" /><Disk x={254} y={135} /></Art>
  <Bubbles h={8} all={[[24, 136, 20, 0], [36, 148, 22, 1], [24, 160, 26, 0], [42, 172, 16, 1], [24, 184, 18, 0]]} />
  <Art class="press"><rect x={127} y={157} width={66} height={25} rx={12.500} class="badge" /><path class="sign thin" d="M160 176v-11M155 169l5-5 5 5" /></Art>
  <Name x={41} y={219}>iPhone</Name><Name x={160} y={219}>Mac</Name><Name x={281} y={219} note={t('optional')}>{t('Hard drive')}</Name></div>;
const Read = () => <div class="pic"><Dots x={84} y={112} long={42} /><Drive x={28} y={90} size={44} /><Name x={50} y={154}>Google Drive</Name><Art><Phone x={130} y={4} w={106} /></Art>
  <Bubbles h={20} all={[[144, 48, 52, 0], [170, 76, 54, 1], [144, 104, 66, 0], [188, 132, 36, 1], [144, 160, 46, 0]]} /><Name x={183} y={227}>iPhone</Name></div>;

const STEPS = [[Get, 'Get the Mac app', 'It is free, at myattic.navygeeks.in'], [Press, 'Press one button', 'Connect your iPhone to the Mac.'], [Read, 'Read it here', 'Sign in with the same Google account.']] as const;
/** The pictures are ready before the first page turns, so nothing waits in the middle of a movement. */
export const prepare = () => { for (const src of [sky(), icon(), `${BASE}google-drive.png`]) { const image = new Image(); image.src = src; void image.decode().catch(() => {}); } };
export const send = () => (native ? ask('sendlink', { url: SITE }) : navigator.share ? navigator.share({ title: 'My Attic', url: SITE }) : navigator.clipboard.writeText(SITE)).catch(() => {});

export function Guide({ end, onDone }: { end: string; onDone: () => void }) {
  const track = useRef<HTMLDivElement>(null), [now, setNow] = useState(0), last = now === STEPS.length - 1;
  const next = () => (last ? onDone() : track.current!.scrollTo({ left: (now + 1) * track.current!.clientWidth, behavior: 'smooth' }));
  return <div class="guide">
    <div class="track" ref={track} onScroll={e => setNow(Math.round(e.currentTarget.scrollLeft / Math.max(1, e.currentTarget.clientWidth)))}>
      {STEPS.map(([Picture, title, line], i) => <div key={title} class={`step ${i === now ? 'now' : ''}`} aria-hidden={i !== now}><Picture /><h1>{t(title)}</h1><p>{t(line)}</p>
        {i === 0 && <button class="send" tabIndex={now === 0 ? 0 : -1} onClick={() => void send()}><Icon name="share" size={17} />{t('Send the link to my Mac')}</button>}</div>)}</div>
    <div class="marks" aria-hidden="true">{STEPS.map((_, i) => <i key={i} class={i === now ? 'on' : ''} />)}</div>
    <button class="primary wide" onClick={next}>{last ? end : t('Next')}</button></div>;
}

export function Aid() {
  const close = () => { aid.value = null; };
  if (!aid.value) return null;
  if (aid.value === 'bye') return <div class="sheetback middle" onClick={event => { if (event.target === event.currentTarget) close(); }}>
    <div class="asking" role="alertdialog" aria-label={t('Sign out?')}><h2>{t('Sign out?')}</h2>
      <ul><li>{native ? t('Chats, photos and videos leave this iPhone.') : t('Chats, photos and videos leave this phone.')}</li><li>{t('Your backup in Google Drive stays safe.')}</li></ul>
      <button class="primary wide red" onClick={() => void signOut()}>{t('Sign out and delete')}</button><button class="quiet" onClick={close}>{t('Cancel')}</button></div></div>;
  const [title, points] = ({
    guide: ['How to make a backup', []],
    missing: ['Why are some missing?', [['image', 'WhatsApp had not kept them on your iPhone when you made the backup.'], ['down', 'To add them, open them in WhatsApp, then back up again.'], ['chat', 'Their messages are still in your chats.']]],
    again: ['Continue with Google', [['lock', 'In a browser, Google asks for this every hour.'], ['chat', 'You can read your chats without it.']]],
    save: ['Save as an app', [['share', 'iPhone: tap Share, then “Add to Home Screen”.'], ['down', 'Other devices: open the browser menu, then “Install app”.']]],
  } as const)[aid.value];
  return <div class="sheetback" onClick={event => { if (event.target === event.currentTarget) close(); }}>
    <div class="sharesheet aid" role="dialog" aria-label={t(title)}>
      <button class="iconbutton shut" aria-label={t('Close')} onClick={close}><Icon name="close" size={18} /></button>
      {aid.value === 'guide' ? <Guide end={t('Done')} onDone={close} /> : <><h2>{t(title)}</h2>
        <ul>{points.map(([name, text]) => <li key={name}><Icon name={name} />{t(text)}</li>)}</ul>
        <button class="primary wide" onClick={() => { if (aid.value === 'again') void signIn(true); else close(); }}>{aid.value === 'again' ? t('Continue with Google') : t('Done')}</button></>}
    </div></div>;
}
