// Runs SQLite off the main thread, on a database file stored privately on the phone.
import sqlite3InitModule from '@sqlite.org/sqlite-wasm';

type Request =
  | { id: number; op: 'open' }
  | { id: number; op: 'wipe' }
  | { id: number; op: 'install'; rev: number; feed: MessagePort }
  | { id: number; op: 'query'; sql: string; bind?: unknown[] };

let pool: any;
let db: any;
const nameOf = (rev: number) => `/chats-${rev}.db`;

async function getPool() {
  if (!pool) {
    const sqlite3 = await (sqlite3InitModule as any)({ print: () => {}, printErr: console.error });
    pool = await sqlite3.installOpfsSAHPoolVfs({ name: 'chat-archive', initialCapacity: 6 });
  }
  return pool;
}

const revOf = (file: string) => Number(file.match(/chats-(\d+)\.db$/)?.[1] ?? 0);

async function open(): Promise<number> {
  const p = await getPool();
  const newest = p.getFileNames().map(revOf).sort((a: number, b: number) => b - a)[0];
  if (!newest) return 0;
  db?.close();
  db = new p.OpfsSAHPoolDb(nameOf(newest));
  db.exec('PRAGMA query_only = 1; PRAGMA cache_size = -16000; PRAGMA temp_store = MEMORY;');
  return newest;
}

async function install(rev: number, feed: MessagePort): Promise<number> {
  const p = await getPool();
  const target = nameOf(rev);
  const next = () => new Promise<Uint8Array | undefined>((resolve, reject) => {
    feed.onmessage = ({ data }) => (data.error ? reject(new Error(data.error)) : resolve(data.chunk));
    feed.postMessage('next');
  });
  try {
    // Written piece by piece, so a large archive never has to fit in memory.
    await p.importDb(target, next);
    const check = new p.OpfsSAHPoolDb(target);
    const good = check.selectValue('SELECT count(*) FROM chats') > 0
      && Number(check.selectValue("SELECT value FROM meta WHERE key = 'rev'")) === rev;
    check.close();
    if (!good) throw new Error('The downloaded archive is incomplete.');
  } catch (error) {
    if (p.getFileNames().includes(target)) p.unlink(target);
    throw error;                       // the previous archive on the phone stays in use
  }
  const opened = await open();
  for (const file of p.getFileNames()) if (revOf(file) !== opened) p.unlink(file);
  return opened;
}

/** Everything goes. The files can only be deleted once the database has let go of them. */
async function wipe(): Promise<number> {
  const p = await getPool();
  db?.close();
  db = null;
  await p.wipeFiles();
  await p.removeVfs();
  pool = null;
  return 0;
}

async function handle(message: Request) {
  if (message.op === 'open') return open();
  if (message.op === 'wipe') return wipe();
  if (message.op === 'install') return install(message.rev, message.feed);
  if (!db) throw new Error('No archive on this phone yet.');
  return db.exec({ sql: message.sql, bind: message.bind?.length ? message.bind : undefined,
    rowMode: 'object', returnValue: 'resultRows' });
}

// One request at a time keeps an update from closing the database under a running query.
let queue: Promise<unknown> = Promise.resolve();
self.onmessage = (event: MessageEvent<Request>) => {
  queue = queue.then(async () => {
    try {
      self.postMessage({ id: event.data.id, result: await handle(event.data) });
    } catch (error) {
      self.postMessage({ id: event.data.id, error: String((error as Error)?.message ?? error) });
    }
  });
};
