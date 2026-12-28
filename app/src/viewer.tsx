// Photos and videos, full screen. PhotoSwipe does the swiping, pinching and opening from the small picture.
import PhotoSwipe, { type SlideData } from 'photoswipe';
import 'photoswipe/style.css';
import { useEffect, useRef, useState } from 'preact/hooks';
import { itemById, itemsByIds, tabIndexOf, tabItems, tabTotal, type Item } from './db';
import { player, type Player } from './player';
import { ShareButton, shareable } from './share';
import { source, thumb, thumbNow } from './store';
import { t } from './words';
import { Button, dateTime, describe, go, leave, Loading, looksLike, rich } from './ui';

const PAGE = 40;
type Slide = SlideData & { item?: Item; pending?: boolean };
const who = (item: Item) => (item.from_me ? t('You') : item.sender_name ?? item.chat_name ?? '');

export function Viewer({ id, chatId, order }: { id: number; chatId: number | null; order?: number[] | null }) {
  const holder = useRef<HTMLDivElement>(null);
  const swipe = useRef<PhotoSwipe | null>(null);
  const [item, setItem] = useState<Item | null>(null);
  const [bare, setBare] = useState(false);
  const [closing, setClosing] = useState(false);
  const [busy, setBusy] = useState(true);

  useEffect(() => {
    let gone = false, quiet = 0;
    const held = new Map<number, Item>(), asked = new Set<number>(), sizes = new Map<number, [number, number]>();
    const players = new Map<unknown, Player>();
    const stopAll = () => { clearTimeout(quiet); players.forEach(p => p.stop()); players.clear(); };

    void (async () => {
      const opened = await itemById(id);
      if (!opened || gone) return;
      // Sent as photos and videos: swipe through all of them, newest first. Anything else stands alone.
      // From the storage screens, swipe in the order shown there.
      const own = order?.includes(id) ? order : null;
      const many = !!own || (['image', 'video', 'gif'].includes(opened.kind) && opened.media != null);
      const [start, total] = own ? [own.indexOf(id), own.length] : many ? await Promise.all([tabIndexOf(opened, chatId), tabTotal(chatId, 'media')]) : [0, 1];
      const load = async (page: number) => {
        if (page < 0 || page * PAGE >= total || asked.has(page)) return;
        asked.add(page);
        const items = own ? await itemsByIds(own.slice(page * PAGE, (page + 1) * PAGE)) : many ? await tabItems(chatId, 'media', page * PAGE, PAGE) : [opened];
        items.forEach((it, i) => held.set(page * PAGE + i, it));
        for (const holderSlide of swipe.current?.mainScroll.itemHolders ?? []) {
          const slide = holderSlide.slide;
          if (slide && (slide.data as Slide).pending && held.has(slide.index)) swipe.current!.refreshSlideContent(slide.index);
        }
        if (swipe.current) setItem(held.get(swipe.current.currIndex) ?? null);
      };
      const around = (index: number) => Promise.all([load(Math.floor((index - 3) / PAGE)), load(Math.floor((index + 3) / PAGE))]);
      await around(start);
      await Promise.race([thumb(opened).catch(() => {}), new Promise(done => setTimeout(done, 250))]);
      if (gone) return;
      held.set(start, opened);

      const slideOf = (index: number): Slide => {
        const it = held.get(index);
        if (!it) return { type: 'pending', pending: true };
        const url = source.mediaUrl(it), msrc = thumbNow(it);
        if (!msrc) void thumb(it).catch(() => {});
        if (!url) return { type: 'missing', item: it, msrc };
        if (looksLike(it) === 'video') return { type: 'video', item: it, msrc };
        const [width, height] = it.w && it.h ? [it.w, it.h] : sizes.get(it.id) ?? [1200, 1600];
        return { type: 'image', src: url, msrc, width, height, alt: it.text || t('Photo'), item: it, thumbCropped: true };
      };
      const mouse = matchMedia('(pointer: fine)').matches;
      const tap = (_: unknown, event: Event) => { if (!(event.target as HTMLElement).closest?.('.mid')) setBare(now => !now); };
      const box = holder.current!;
      const pswp = swipe.current = new PhotoSwipe({
        appendToEl: box, index: start, loop: false, dataSource: [], bgOpacity: 1, spacing: 0.06, preload: [1, 2],
        showHideAnimationType: 'zoom', showAnimationDuration: 330, hideAnimationDuration: 280, zoomAnimationDuration: 300, easing: 'cubic-bezier(.32,.72,0,1)',
        initialZoomLevel: 'fit', secondaryZoomLevel: z => z.fit * 2.5, maxZoomLevel: z => z.fit * 8,
        arrowPrev: mouse, arrowNext: mouse, close: false, zoom: false, counter: false, trapFocus: false, returnFocus: false,
        tapAction: tap, bgClickAction: mouse ? 'close' : tap, doubleTapAction: 'zoom',
        // The holder, not the window: an iPhone reports a window that is too short for a Home Screen app.
        getViewportSizeFn: () => ({ x: box.clientWidth, y: box.clientHeight }),
      });
      pswp.addFilter('numItems', () => total);
      pswp.addFilter('itemData', (_, index) => slideOf(index));
      pswp.addFilter('placeholderSrc', (src, content) => src || (content.data.item && thumbNow(content.data.item)) || false);
      pswp.addFilter('thumbEl', (found, _, index) => {
        const it = held.get(index);
        const all = it ? [...document.querySelectorAll<HTMLElement>(`[data-item="${it.id}"]`)] : [];
        return all.reverse().find(el => !el.closest('.behind, .closing')) ?? found!;
      });
      pswp.addFilter('contentErrorElement', element => {
        element.className = 'notice';
        element.textContent = t('This photo could not be loaded. Check your connection.');
        return element;
      });
      pswp.on('contentLoad', event => {
        const { content } = event, data = content.data as Slide;
        if (content.type === 'image' || !['pending', 'missing', 'video'].includes(content.type)) return;
        event.preventDefault();
        if (content.type === 'video') {
          const made = player({ url: source.mediaUrl(data.item!)!, poster: data.msrc, gif: data.item!.kind === 'gif', title: t('Video from {0}', who(data.item!)) });
          made.video.addEventListener('moving', () => { clearTimeout(quiet); quiet = window.setTimeout(() => setBare(true), 2200); });
          made.video.addEventListener('stuck', () => clearTimeout(quiet));
          for (const name of ['pause', 'ended']) made.video.addEventListener(name, () => { clearTimeout(quiet); if (made.video.hasAttribute('src')) setBare(false); });
          players.set(content, made);
          content.element = made.element as HTMLDivElement;
        } else {
          content.element = document.createElement('div');
          content.element.innerHTML = content.type === 'pending' ? '<span class="waiting"></span>' : '<p class="notice"></p>';
          if (content.type === 'missing') content.element.firstElementChild!.textContent = t('This was not on your iPhone during the backup.');
        }
        content.onLoaded();
      });
      const loading = () => setBusy(!!pswp.currSlide?.content && pswp.currSlide.content.type === 'image' && pswp.currSlide.content.isLoading());
      for (const name of ['change', 'loadComplete', 'loadError', 'afterInit'] as const) pswp.on(name, () => setTimeout(loading));
      let first = true;
      pswp.on('contentActivate', ({ content }) => { players.get(content)?.start(first); first = false; });
      pswp.on('contentDeactivate', ({ content }) => players.get(content)?.stop());
      pswp.on('contentDestroy', ({ content }) => { players.get(content)?.stop(); players.delete(content); });
      pswp.on('loadComplete', ({ slide, content }) => {
        const it = (slide.data as Slide).item, image = content.element as HTMLImageElement;
        if (!it || (it.w && it.h) || sizes.has(it.id) || !image?.naturalWidth) return;
        sizes.set(it.id, [image.naturalWidth, image.naturalHeight]);     // its size was not known, so lay it out again
        pswp.refreshSlideContent(slide.index);
      });
      pswp.on('change', () => {
        const now = held.get(pswp.currIndex) ?? null;
        setItem(now);
        if (!first) setBare(false);
        void around(pswp.currIndex);
      });
      pswp.on('verticalDrag', ({ panY }) => box.parentElement!.style.setProperty('--drag', String(Math.max(0, 1 - Math.abs(panY) / 160))));
      pswp.on('pointerUp', () => box.parentElement?.style.setProperty('--drag', '1'));
      pswp.on('close', () => { setClosing(true); clearTimeout(quiet); });
      pswp.on('destroy', () => { stopAll(); if (!gone) leave(); });
      pswp.init();
      const watch = new ResizeObserver(() => pswp.updateSize());
      watch.observe(box);
      pswp.on('destroy', () => watch.disconnect());
    })();
    return () => { gone = true; stopAll(); swipe.current?.destroy(); swipe.current = null; };
  }, [id, chatId]);

  const words = item?.text;
  return (
    <section class={`screen viewer ${bare ? 'bare' : ''} ${closing ? 'leaving' : ''}`}>
      <div class="swipe" ref={holder} />
      {busy && !closing && <div class="photowait"><Loading label={item ? t('Loading photo') : t('Opening')} /></div>}
      {item && <header class="bar">
        <Button icon="back" label={t('Close')} onClick={() => (swipe.current ? swipe.current.close() : leave())} />
        <div class="title"><span><b>{who(item)}</b><small>{dateTime(item.ts)}</small></span></div>
        <Button icon="chat" label={t('Show in chat')} onClick={() => go(`/chat/${item.chat}?at=${item.pos}`)} />
        <ShareButton what={shareable(item)} />
      </header>}
      {item && words && <footer class={`caption ${looksLike(item) === 'video' && item.kind !== 'gif' ? 'above' : ''}`}><div>{rich(item.text)}</div></footer>}
    </section>
  );
}
