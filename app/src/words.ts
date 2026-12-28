// The app's own texts in the phone's language, or the one picked in Settings. Chats are never translated.
import { ask, native } from './native';

export const LANGUAGES = [['en', 'English'], ['es', 'Español'], ['pt', 'Português'], ['de', 'Deutsch'], ['it', 'Italiano'], ['fr', 'Français'], ['tr', 'Türkçe'], ['hi', 'हिन्दी']] as const;
export type Language = (typeof LANGUAGES)[number][0];
const STORED = 'language', known = (code: string | null | undefined) => LANGUAGES.find(([key]) => key === code?.slice(0, 2).toLowerCase())?.[0];

export const chosen = known(localStorage.getItem(STORED)) ?? null;
export const language: Language = chosen ?? ((window as any).atticLanguages as string[] ?? navigator.languages).map(known).find(Boolean) ?? 'en';
export async function choose(next: Language | null, again = true) {
  if (next) localStorage.setItem(STORED, next); else localStorage.removeItem(STORED);
  if (native) await ask('language', { code: next === 'pt' ? 'pt-BR' : next ?? '' }).catch(() => {});
  if (again) location.reload();
}
const files = import.meta.glob<{ default: Record<string, string> }>('./words/??.json');
const table = language === 'en' ? {} : await files[`./words/${language}.json`]().then(file => file.default, () => ({}));

/** A text in the current language. {0}, {1} … are filled in. */
export const t = (text: string, ...values: (string | number)[]) => ((table as Record<string, string>)[text] ?? text).replace(/\{(\d)\}/g, (_, i) => String(values[Number(i)]));
export const locale = { en: 'en-GB', es: 'es', pt: 'pt-BR', de: 'de', it: 'it', fr: 'fr', tr: 'tr', hi: 'hi-IN-u-nu-latn' }[language];
document.documentElement.lang = language;
