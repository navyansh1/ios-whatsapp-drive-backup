// Theme, light or dark, and the Home Screen icon. Remembered on this phone.
import { effect, signal } from '@preact/signals';
import { ask, native } from './native';

export const THEMES = [['sky', 'Blue sky'], ['water', 'Clear water'], ['cloud', 'Pastel']] as const;
export const MODES = [['auto', 'Auto'], ['light', 'Light'], ['dark', 'Dark']] as const;
export const ICONS = [['pool', 'Pool'], ['home', 'Home bubble'], ['glass', 'Glass home']] as const;
type Key<T extends readonly (readonly [string, string])[]> = T[number][0];
interface Look { theme: Key<typeof THEMES>; mode: Key<typeof MODES>; icon: Key<typeof ICONS> }

const STORED = 'look';
const usual: Look = { theme: 'sky', mode: 'auto', icon: 'pool' };
function saved(): Look {
  try { return { ...usual, ...JSON.parse(localStorage.getItem(STORED) ?? '{}') }; } catch { return usual; }
}
export const look = signal<Look>(saved());
const phoneIsDark = matchMedia('(prefers-color-scheme: dark)');
const night = signal(phoneIsDark.matches);
phoneIsDark.addEventListener('change', event => { night.value = event.matches; });

export const change = (next: Partial<Look>) => {
  const apply = async () => {
    look.value = { ...look.value, ...next };
    await new Promise(resolve => setTimeout(resolve));      // let the screen redraw before the fade starts
  };
  // Themes cross-fade where the browser can do it; elsewhere they simply switch.
  if ((next.theme || next.mode) && document.startViewTransition && !matchMedia('(prefers-reduced-motion: reduce)').matches) {
    const { theme, mode } = { ...look.value, ...next }, dark = mode === 'auto' ? night.value : mode === 'dark';
    const sky = new Image();
    sky.src = `${import.meta.env.BASE_URL}look-${theme}-${dark ? 'dark' : 'light'}.webp`;
    void sky.decode().catch(() => {}).then(() => document.startViewTransition(apply));    // the new sky is ready first, so nothing flashes
  } else void apply();
  localStorage.setItem(STORED, JSON.stringify({ ...look.value, ...next }));
  if (native && next.icon) void ask('icon', { name: next.icon }).catch(() => {});
};

effect(() => {
  const { theme, mode, icon } = look.value;
  const root = document.documentElement;
  root.dataset.theme = theme;
  root.dataset.mode = mode === 'auto' ? (night.value ? 'dark' : 'light') : mode;
  if (native) void ask('look', { mode, theme }).catch(() => {});
  document.querySelector('meta[name=theme-color]')?.setAttribute('content', getComputedStyle(root).getPropertyValue('--paper').trim());
  document.querySelector('link[rel=apple-touch-icon]')?.setAttribute('href', `${import.meta.env.BASE_URL}icon-${icon}.png`);
});
