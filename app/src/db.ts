// Typed queries over the on-phone database.
import { ask, native, sample } from './native';

export interface Chat {
  id: number; jid: string; name: string; is_group: number; archived: number; last_ts: number;
  last_text: string; last_kind: string; last_from_me: number; last_sender: string; total: number;
  first_ts: number; pack: number | null; pack_offset: number | null; pack_length: number | null;
}
export interface Item {
  id: number; chat: number; pos: number; ts: number; from_me: number; sender: number | null;
  sender_name: string | null; kind: string; text: string; reply: number | null; starred: number;
  edited: number; revoked: number; media: number | null; media_name: string | null; media_size: number;
  duration: number; lat: number | null; lon: number | null; extra: string | null;
  sha: string | null; ext: string | null; mime: string | null; size: number | null; drive_id: string | null;
  w: number | null; h: number | null; pack: number | null; pack_offset: number | null; pack_length: number | null;
  copy_sha?: string | null; copy_size?: number | null; copy_drive?: string | null;
  reply_text: string | null; reply_kind: string | null; reply_sender: string | null; reply_from_me: number | null;
  chat_name?: string; snippet?: string;
}
export type Tab = 'media' | 'docs' | 'links' | 'audio';

// In the browser the database runs in a worker. The iPhone app brings its own.
const worker = native ? null : new Worker(new URL('./db.worker.ts', import.meta.url), { type: 'module' });
const waiting = new Map<number, { resolve: (v: any) => void; reject: (e: Error) => void }>();
let nextId = 0;

if (worker) worker.onmessage = ({ data }) => {
  const call = waiting.get(data.id);
  waiting.delete(data.id);
  if (data.error) call?.reject(new Error(data.error));
  else call?.resolve(data.result);
};
if (worker) worker.onerror = event => {
  for (const call of waiting.values()) call.reject(new Error(event.message || 'The database could not start.'));
  waiting.clear();
};

function call<T>(message: { op: string; sql?: string; bind?: unknown[]; [key: string]: unknown }, transfer: Transferable[] = []): Promise<T> {
  if (native) return message.op === 'query' ? ask<string>('query', { sql: message.sql, bind: message.bind }).then(text => JSON.parse(text)) : ask<T>(message.op);
  return new Promise((resolve, reject) => {
    const id = ++nextId;
    waiting.set(id, { resolve, reject });
    worker!.postMessage({ id, ...message }, transfer);
  });
}

/** Chats from before PDF copies were added have no column for them. */
async function ready(rev: number) {
  const copies = rev && (await query<{ n: number }>(`SELECT ${HAS} AS n`))[0].n;
  ITEM = copies ? `${ITEMS}, k.sha AS copy_sha, k.size AS copy_size, k.drive_id AS copy_drive` : ITEMS;
  JOINS = copies ? `${JOIN} LEFT JOIN media k ON k.id = f.copy` : JOIN;
  everything = null;
  return rev;
}
export const openArchive = () => call<number>({ op: 'open' }).then(ready);
/** In a browser: deletes the chats kept on this device. The iPhone app does this itself. */
export const wipeArchive = () => call<number>({ op: 'wipe' });
/** Safari cannot pass a stream to a worker, so the worker asks for one piece at a time instead. */
/** The iPhone app fetches, unpacks and checks the chats by itself. */
export const installNative = (file: { id?: string; file: string }) => ask<number>('install', { id: file.id, file: file.file, sample: sample.on }).then(ready);

export function installArchive(rev: number, stream: ReadableStream<Uint8Array>): Promise<number> {
  const reader = stream.getReader();
  const { port1, port2 } = new MessageChannel();
  port1.onmessage = async () => {
    try {
      const parts: Uint8Array[] = [];
      let size = 0;
      while (size < PIECE) {
        const { done, value } = await reader.read();
        if (done) break;
        parts.push(value);
        size += value.length;
      }
      if (!size) return port1.postMessage({});
      const chunk = new Uint8Array(size);
      let at = 0;
      for (const part of parts) { chunk.set(part, at); at += part.length; }
      port1.postMessage({ chunk }, [chunk.buffer]);
    } catch (error) {
      port1.postMessage({ error: String((error as Error)?.message ?? error) });
    }
  };
  return call<number>({ op: 'install', rev, feed: port2 }, [port2]).then(ready).finally(() => {
    port1.close();
    reader.cancel().catch(() => {});
  });
}
const PIECE = 1 << 20;
const query = <T>(sql: string, bind: unknown[] = []) => call<T[]>({ op: 'query', sql, bind });

const HAS = `(SELECT count(*) FROM pragma_table_info('media') WHERE name = 'copy')`;
let ITEM = '', JOINS = '';
const ITEMS = `m.*, p.name AS sender_name, f.sha, f.ext, f.mime, f.size, f.drive_id, f.w, f.h, f.pack,
  f.pack_offset, f.pack_length, r.text AS reply_text, r.kind AS reply_kind, r.from_me AS reply_from_me,
  rp.name AS reply_sender`;
const JOIN = `LEFT JOIN people p ON p.id = m.sender LEFT JOIN media f ON f.id = m.media
  LEFT JOIN messages r ON r.id = m.reply LEFT JOIN people rp ON rp.id = r.sender`;

export const listChats = () => query<Chat>(`
  SELECT c.*, f.pack, f.pack_offset, f.pack_length FROM chats c
  LEFT JOIN media f ON f.id = c.picture ORDER BY c.last_ts DESC`);

/** Messages with from <= pos < to, oldest first. */
export const messagesBetween = (chat: number, from: number, to: number) => query<Item>(
  `SELECT ${ITEM} FROM messages m ${JOINS} WHERE m.chat = ? AND m.pos >= ? AND m.pos < ? ORDER BY m.pos`,
  [chat, from, to]);

export const posAtDate = async (chat: number, ts: number) =>
  (await query<{ pos: number }>('SELECT pos FROM messages WHERE chat = ? AND ts >= ? ORDER BY pos LIMIT 1',
    [chat, ts]))[0]?.pos ?? null;

export const tabCounts = (chat: number) => query<{ tab: Tab; n: number }>(
  "SELECT tab, count(*) AS n FROM messages WHERE chat = ? AND tab IS NOT NULL AND (tab <> 'media' OR media IS NOT NULL) GROUP BY tab", [chat]);

/** All photos and videos of all chats, newest first. A file that was sent to several chats is stored once, so it is shown once. */
let everything: Promise<{ id: number; media: number; month: string }[]> | null = null;
const all = () => everything ??= query<{ id: number; media: number; month: string }>(`
  SELECT id, media, month FROM (SELECT m.id, m.media, m.ts, strftime('%Y-%m', m.ts, 'unixepoch', 'localtime') AS month,
    row_number() OVER (PARTITION BY m.media ORDER BY m.ts DESC, m.id DESC) AS n FROM messages m WHERE m.tab = 'media' AND m.media IS NOT NULL)
  WHERE n = 1 ORDER BY ts DESC, id DESC`).catch(error => { everything = null; throw error; });
/** Photos and videos WhatsApp had not kept on the iPhone. Their messages are there, the files are not. */
export const missing = async (chat: number | null) => (await query<{ n: number }>(
  `SELECT count(*) AS n FROM messages m WHERE ${chat == null ? '' : 'm.chat = ? AND '}m.tab = 'media' AND m.media IS NULL`, chat == null ? [] : [chat]))[0].n;

export const tabTotal = async (chat: number | null, tab: Tab) => (chat == null && tab === 'media' ? (await all()).length : (await query<{ n: number }>(
  `SELECT count(*) AS n FROM messages m WHERE ${scope(chat, tab)}`, scoped(chat, tab)))[0].n);

export const groupPeople = (chat: number) => query<{ name: string; n: number }>(`
  SELECT p.name, count(*) AS n FROM messages m JOIN people p ON p.id = m.sender
  WHERE m.chat = ? GROUP BY p.id ORDER BY n DESC LIMIT 200`, [chat]);

const scope = (chat: number | null, tab: Tab) => `${chat == null ? 'm.tab = ?' : 'm.chat = ? AND m.tab = ?'}${tab === 'media' ? ' AND m.media IS NOT NULL' : ''}`;
const scoped = (chat: number | null, tab: Tab) => (chat == null ? [tab] : [chat, tab]);

/** Newest first. Only months and counts, so even a huge gallery lays out instantly. */
export async function tabMonths(chat: number | null, tab: Tab): Promise<{ month: string; n: number }[]> {
  if (chat != null || tab !== 'media') return query(`SELECT strftime('%Y-%m', m.ts, 'unixepoch', 'localtime') AS month, count(*) AS n FROM messages m
    WHERE ${scope(chat, tab)} GROUP BY month ORDER BY month DESC`, scoped(chat, tab));
  const months = new Map<string, number>();
  for (const { month } of await all()) months.set(month, (months.get(month) ?? 0) + 1);
  return [...months].map(([month, n]) => ({ month, n }));
}

export const tabItems = async (chat: number | null, tab: Tab, offset: number, limit: number): Promise<Item[]> => (chat == null && tab === 'media'
  ? itemsByIds((await all()).slice(offset, offset + limit).map(row => row.id)) : query<Item>(`
  SELECT ${ITEM}, c.name AS chat_name FROM messages m ${JOINS} JOIN chats c ON c.id = m.chat
  WHERE ${scope(chat, tab)} ORDER BY m.ts DESC, m.id DESC LIMIT ? OFFSET ?`, [...scoped(chat, tab), limit, offset]));

/** Every typed word must match; the last one also matches as a beginning, so results appear while typing. */
export function searchTerms(input: string): string {
  const words = input.normalize('NFC').match(/[\p{L}\p{N}\p{M}]+/gu) ?? [];
  return words.map((word, i) => `"${word}"${i === words.length - 1 ? '*' : ''}`).join(' ');
}

export async function search(input: string, chat: number | null, limit = 60, offset = 0): Promise<Item[]> {
  const terms = searchTerms(input);
  if (!terms) return [];
  return query<Item>(`
    WITH hits AS (SELECT s.rowid AS id FROM search s ${chat == null ? '' : 'JOIN messages x ON x.id = s.rowid'}
      WHERE search MATCH ? ${chat == null ? '' : 'AND x.chat = ?'})
    SELECT ${ITEM}, c.name AS chat_name FROM hits JOIN messages m ON m.id = hits.id ${JOINS}
    JOIN chats c ON c.id = m.chat ORDER BY m.ts DESC LIMIT ? OFFSET ?`,
    chat == null ? [terms, limit, offset] : [terms, chat, limit, offset]);
}

export const matchPositions = (input: string, chat: number) => query<{ pos: number; id: number }>(`
  SELECT m.pos, m.id FROM search s JOIN messages m ON m.id = s.rowid
  WHERE search MATCH ? AND m.chat = ? ORDER BY m.pos DESC`, [searchTerms(input), chat]);

export const starred = () => query<Item>(`SELECT ${ITEM}, c.name AS chat_name FROM messages m ${JOINS}
  JOIN chats c ON c.id = m.chat WHERE m.starred = 1 ORDER BY m.ts DESC LIMIT 500`);

export const itemById = async (id: number) => (await query<Item>(
  `SELECT ${ITEM}, c.name AS chat_name FROM messages m ${JOINS} JOIN chats c ON c.id = m.chat WHERE m.id = ?`, [id]))[0];

/** One light row for every kept file, for the storage screens. */
export interface Weight { id: number; chat: number; size: number; ts: number; kind: string; ext: string | null }
export const weights = () => query<Weight>(`SELECT m.id, m.chat, f.size, m.ts, m.kind, f.ext FROM messages m
  JOIN media f ON f.id = m.media WHERE m.tab IN ('media', 'docs', 'audio')`);
export const chatSize = async (chat: number) => (await query<{ n: number | null }>(`SELECT sum(f.size) AS n FROM messages m
  JOIN media f ON f.id = m.media WHERE m.chat = ? AND m.tab IN ('media', 'docs', 'audio')`, [chat]))[0].n ?? 0;
/** What the archive really takes up: the same file in several chats is kept once. */
export const driveSize = async () => (await query<{ n: number | null }>('SELECT sum(size) AS n FROM media'))[0].n ?? 0;
/** These messages, in the order they were asked for. */
export async function itemsByIds(ids: number[]): Promise<Item[]> {
  if (!ids.length) return [];
  const found = new Map((await query<Item>(`SELECT ${ITEM}, c.name AS chat_name FROM messages m ${JOINS} JOIN chats c ON c.id = m.chat
    WHERE m.id IN (${ids.map(Number).join(',')})`)).map(item => [item.id, item]));
  return ids.map(id => found.get(id)!).filter(Boolean);
}

/** Where an item sits in its gallery, counting from the newest. */
export const tabIndexOf = async (item: Item, chat: number | null) => (chat == null ? (await all()).findIndex(row => row.media === item.media) : (await query<{ n: number }>(
  `SELECT count(*) AS n FROM messages m WHERE ${scope(chat, 'media')} AND (m.ts > ? OR (m.ts = ? AND m.id > ?))`,
  [...scoped(chat, 'media'), item.ts, item.ts, item.id]))[0].n);
