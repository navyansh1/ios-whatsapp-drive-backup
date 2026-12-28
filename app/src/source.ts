// Where the archive comes from: made-up sample files during development, Google Drive for real use.
import type { Item } from './db';
import { ask } from './native';
import { language } from './words';

/** The folder this app is served from, such as /app/. */
export const BASE = import.meta.env.BASE_URL;

export interface PackageIndex {
  format: number; rev: number; messages: number; created?: number;
  database: { file: string; id?: string; size: number; unpacked: number };
  packs: { pack: number; file: string; id?: string; size: number }[];
}
export interface Source {
  index(): Promise<PackageIndex>;
  open(file: { file: string; id?: string }): Promise<Response>;
  mediaUrl(item: Item): string | null;
  /** The PDF made on the Mac for a Word or PowerPoint file. */
  copyUrl(item: Item): string | null;
}

async function ok(response: Response): Promise<Response> {
  if (!response.ok) throw new Error('Google Drive could not be reached.');
  return response;
}

export const sampleSource: Source = {
  index: async () => {                    // the made-up chats exist in every language of the app
    const own = language === 'en' ? null : await fetch(`${BASE}sample/index-${language}.json`, { cache: 'no-store' }).then(r => (r.ok ? r.json() : null)).catch(() => null);
    return own ?? (await ok(await fetch(`${BASE}sample/index.json`, { cache: 'no-store' }))).json();
  },
  open: async ({ file }) => ok(await fetch(`${BASE}sample/${file}`)),
  mediaUrl: item => (item.sha ? `${BASE}sample/media/${item.sha}.${item.ext}` : null),
  copyUrl: item => (item.copy_sha ? `${BASE}sample/media/${item.copy_sha}.pdf` : null),
};

export function driveSource(token: () => Promise<string>, indexId: string): Source {
  const get = async (id: string) => ok(await fetch(
    `https://www.googleapis.com/drive/v3/files/${id}?alt=media`,
    { headers: { Authorization: `Bearer ${await token()}` } }));
  return {
    index: async () => (await get(indexId)).json(),
    open: ({ id }) => get(id!),
    // The service worker answers this address by streaming the file from Drive.
    mediaUrl: item => (item.drive_id
      ? `${BASE}m/${item.drive_id}/${item.size ?? 0}/${encodeURIComponent(item.mime || guessMime(item.ext))}`
      : null),
    copyUrl: item => (item.copy_drive ? `${BASE}m/${item.copy_drive}/${item.copy_size ?? 0}/application%2Fpdf` : null),
  };
}

/** In the iPhone app: the same addresses, answered by the app, which keeps the Google key to itself. */
export const nativeSource: Source = {
  index: async () => JSON.parse(await ask<string>('index')),
  open: async ({ id }) => ok(await fetch(`${BASE}pack/${id}/0`)),
  mediaUrl: item => (item.drive_id ? `${BASE}m/${item.drive_id}/${item.size ?? 0}/${encodeURIComponent(item.mime || guessMime(item.ext))}` : null),
  copyUrl: item => (item.copy_drive ? `${BASE}m/${item.copy_drive}/${item.copy_size ?? 0}/application%2Fpdf` : null),
};

const MIMES: Record<string, string> = {
  jpg: 'image/jpeg', jpeg: 'image/jpeg', png: 'image/png', webp: 'image/webp', gif: 'image/gif',
  heic: 'image/heic', mp4: 'video/mp4', mov: 'video/quicktime', opus: 'audio/ogg', m4a: 'audio/mp4',
  mp3: 'audio/mpeg', aac: 'audio/aac', wav: 'audio/wav', pdf: 'application/pdf', m4v: 'video/mp4', webm: 'video/webm',
  txt: 'text/plain', csv: 'text/csv', svg: 'image/svg+xml', zip: 'application/zip',
};
export const guessMime = (ext: string | null) => MIMES[(ext ?? '').toLowerCase()] ?? 'application/octet-stream';
