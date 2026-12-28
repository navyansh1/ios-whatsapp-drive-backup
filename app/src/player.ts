// The video player: Media Chrome's controls around the phone's own video element.
import 'media-chrome/dist/media-controller.js';
import 'media-chrome/dist/media-loading-indicator.js';
import 'media-chrome/dist/media-play-button.js';
import 'media-chrome/dist/media-seek-backward-button.js';
import 'media-chrome/dist/media-seek-forward-button.js';
import 'media-chrome/dist/media-time-display.js';
import 'media-chrome/dist/media-time-range.js';
import 'media-chrome/dist/media-duration-display.js';
import 'media-chrome/dist/media-mute-button.js';
import 'media-chrome/dist/media-playback-rate-button.js';
import 'media-chrome/dist/media-pip-button.js';
import 'media-chrome/dist/media-fullscreen-button.js';

import { release } from './ui';
import { t } from './words';

export interface Player { element: HTMLElement; video: HTMLVideoElement; start(play: boolean): void; stop(): void }

export function player({ url, poster, gif = false, title }: { url: string; poster?: string; gif?: boolean; title: string }): Player {
  const element = document.createElement('div');
  element.className = `player ${gif ? 'gif' : ''}`;
  element.innerHTML = gif ? '<video playsinline loop muted></video>' : `
    <media-controller autohide="-1" gesturesdisabled nohotkeys>
      <video slot="media" playsinline preload="metadata"></video>
      <media-loading-indicator slot="centered-chrome" noautohide></media-loading-indicator>
      <div slot="centered-chrome" class="mid" noautohide>
        <media-seek-backward-button seekoffset="10" notooltip></media-seek-backward-button>
        <media-play-button notooltip></media-play-button>
        <media-seek-forward-button seekoffset="10" notooltip></media-seek-forward-button></div>
      <div class="playbar" noautohide>
        <media-time-range></media-time-range>
        <div><media-time-display></media-time-display><span>/</span><media-duration-display></media-duration-display><i></i>
          <media-playback-rate-button rates="1 1.5 2 0.5" notooltip></media-playback-rate-button>
          <media-mute-button notooltip></media-mute-button><media-pip-button notooltip></media-pip-button>
          <media-fullscreen-button notooltip></media-fullscreen-button></div></div>
    </media-controller>
    <p class="notice" hidden>${t('This video cannot be played here. Use the share button to open it in another app.')}</p>`;
  const video = element.querySelector('video')!, notice = element.querySelector<HTMLElement>('.notice');
  if (poster) video.poster = poster;
  video.addEventListener('error', () => { if (video.hasAttribute('src') && notice) { notice.hidden = false; element.classList.add('broken'); } });
  const watch = honest(video);
  // Dragging along the time bar must not turn the page.
  const bar = element.querySelector('.playbar');
  for (const name of ['pointerdown', 'touchstart', 'mousedown', 'click']) bar?.addEventListener(name, event => event.stopPropagation(), { passive: true });
  let at = 0;
  return {
    element, video,
    start(play) {
      if (!video.hasAttribute('src')) {
        video.src = url;
        if (at) video.addEventListener('loadedmetadata', () => { video.currentTime = at; }, { once: true });
      }
      if (!play && !gif) return;
      if (!gif && navigator.mediaSession && window.MediaMetadata) navigator.mediaSession.metadata = new MediaMetadata({ title, artist: 'My Attic' });
      video.play().catch(() => {});                    // when the phone refuses, the play button is there
    },
    stop() { at = video.ended ? 0 : video.currentTime; watch.stop(); release(video); },
  };
}

/** An iPhone can say that a video plays while it still waits for data: a pause button at 0:00 and nothing moving. So the clock decides.
    While it stands still the video counts as loading, and a video that stays stuck gets a push. Tells 'moving' and 'stuck'. */
function honest(video: HTMLVideoElement) {
  const own = Object.getOwnPropertyDescriptor(HTMLMediaElement.prototype, 'readyState')!.get!;
  let still = true, last = -1, since = 0, ready = 0, pushes = 0, timer = 0;
  Object.defineProperty(video, 'readyState', { configurable: true, get: () => (still && !video.paused ? Math.min(2, own.call(video)) : own.call(video)) });
  const say = (now: boolean) => {
    still = now;
    video.dispatchEvent(new Event(now ? 'waiting' : 'playing'));       // the controls listen for these two
    video.dispatchEvent(new Event(now ? 'stuck' : 'moving'));
  };
  const look = () => {
    const now = performance.now();
    if (video.paused || video.ended || video.seeking) { last = video.currentTime; since = now; ready = 0; return; }
    if (video.currentTime !== last) {
      last = video.currentTime; since = now; ready = 0; pushes = 0;
      if (still && last > 0) say(false);
      return;
    }
    const waited = now - since;
    if (own.call(video) < 3) ready = 0; else ready ||= now;
    if (!still && waited > 350) say(true);
    // It has what it needs and still does not move: pause and play again. After longer, load it once more from the same place.
    if (pushes === 0 && ready && now - ready > 900) { pushes = 1; video.pause(); void video.play().catch(() => {}); }
    else if (pushes < 2 && waited > 9000 && !video.error) {
      pushes = 2; since = now;
      const back = last;
      video.addEventListener('loadedmetadata', () => { if (back > 0) video.currentTime = back; }, { once: true });
      video.load();
      void video.play().catch(() => {});
    }
  };
  const start = () => { since = performance.now(); last = video.currentTime; still = own.call(video) < 3 || !last; clearInterval(timer); timer = window.setInterval(look, 120); };
  const stop = () => { clearInterval(timer); still = true; pushes = 0; };
  video.addEventListener('play', start);
  for (const name of ['pause', 'ended']) video.addEventListener(name, () => { clearInterval(timer); });
  return { stop };
}

/** The same controls for a sound file. */
export function sound(url: string, title: string): { element: HTMLElement; stop(): void } {
  const element = document.createElement('div');
  element.className = 'soundbar';
  element.innerHTML = `<media-controller audio nohotkeys><audio slot="media" preload="metadata"></audio>
    <div><media-play-button notooltip></media-play-button><media-time-display></media-time-display><media-time-range></media-time-range><media-duration-display></media-duration-display>
      <media-playback-rate-button rates="1 1.5 2 0.5" notooltip></media-playback-rate-button></div></media-controller>`;
  const audio = element.querySelector('audio')!;
  audio.src = url;
  audio.addEventListener('play', () => { if (window.MediaMetadata) navigator.mediaSession.metadata = new MediaMetadata({ title, artist: 'My Attic' }); });
  return { element, stop: () => release(audio) };
}
