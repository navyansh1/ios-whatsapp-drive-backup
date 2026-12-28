// Inside the iPhone app these screens are files of the app itself, and the iPhone does the work underneath:
// it keeps the chats, talks to Google Drive, shares files and locks the app. In a browser none of this is used.
const door = (window as any).webkit?.messageHandlers?.attic;
export const native: boolean = !!door && location.protocol === 'attic:';

/** Ask the iPhone to do something. Its answer comes back as a promise. */
export const ask = <T = unknown>(op: string, more: object = {}): Promise<T> => door.postMessage({ op, ...more });

/** Progress of downloads, sent by the iPhone while they run. */
export const news: { progress?: (part: number) => void; share?: (part: number) => void; tab?: (at: number) => void } = {};
if (native) (window as any).atticNews = (data: { progress?: number; share?: number; tab?: number }) => {
  if (data.progress != null) news.progress?.(data.progress);
  if (data.share != null) news.share?.(data.share);
  if (data.tab != null) news.tab?.(data.tab);
};

/** From iOS 26 on, the bar at the bottom is the iPhone's own, made of Liquid Glass. */
export const ownBar: boolean = native && !!(window as any).atticBar;

const SAMPLE = 'sample-chats';
export const sample = { on: native && localStorage.getItem(SAMPLE) === '1', set(on: boolean) { sample.on = on; if (on) localStorage.setItem(SAMPLE, '1'); else localStorage.removeItem(SAMPLE); } };
export interface Facts { lock: boolean; icon: string; version: string }
export const SITE = 'https://myattic.navygeeks.in', MAKER = 'https://navygeeks.in', EMAIL = 'navygeeks@gmail.com';
/** Opens the App Store right where a rating is written. */
export const RATE = 'https://apps.apple.com/app/id6852869037?action=write-review';
/** In a browser: is this already the saved app, and does the browser offer to save it? */
export const saved: boolean = native || matchMedia('(display-mode: standalone)').matches || !!(navigator as any).standalone;
export const offer: { event?: any } = {};
if (!native) addEventListener('beforeinstallprompt', event => { event.preventDefault(); offer.event = event; });
export const PRIVACY = `${SITE}/privacy/`;
export const SUPPORT = `${SITE}/support/`;
