// Runs SQLite off the main thread, on a database file stored privately on the phone.
import sqlite3InitModule from '@sqlite.org/sqlite-wasm';

type Request =
  | { id: number; op: 'open' }
  | { id: number; op: 'install'; rev: number; stream: ReadableStream<Uint8Array> }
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

async function install(rev: number, stream: ReadableStream<Uint8Array>): Promise<number> {
  const p = await getPool();
  const target = nameOf(rev);
  const reader = stream.getReader();
  try {
    // Written piece by piece, so a large archive never has to fit in memory.
    await p.importDb(target, async () => {
      const { done, value } = await reader.read();
      return done ? undefined : value;
    });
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

async function handle(message: Request) {
  if (message.op === 'open') return open();
  if (message.op === 'install') return install(message.rev, message.stream);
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
