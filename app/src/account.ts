// Signing in. Afterwards the app talks to Google Drive directly and Firebase isn't loaded.
// In a browser there are two ways. Whoever runs their own project has a lasting key, which only they can read. Everybody else gets
// a pass from Google for one hour, for the files My Attic made in their own Drive. No server of ours is involved in either.
import { signal } from '@preact/signals';
import { wipeArchive } from './db';
import { ask, native, sample } from './native';
import { BASE, driveSource, nativeSource, NEWEST, sampleSource } from './source';
import { useSource } from './store';
import { t } from './words';

interface Key { client_id: string; client_secret: string; refresh_token: string; index_id: string }
interface Visit { token: string; until: number; email: string }
const STORED = 'drive-key', VISIT = 'drive-pass';
const FILES = 'https://www.googleapis.com/auth/drive.file';
const RETURNING = 'signing-in';

let key: Key | null = JSON.parse(localStorage.getItem(STORED) ?? 'null');
let visit: Visit | null = JSON.parse(localStorage.getItem(VISIT) ?? 'null');
let pass = { token: '', until: 0 };
if (visit) pass = { token: visit.token, until: visit.until };
/** The hour is over. One tap brings the next one. The chats themselves stay readable. */
export const expired = signal(false);
let asking: Promise<string> | null = null;

/** A one-hour pass for Drive, renewed when needed. */
export function driveToken(fresh = false): Promise<string> {
  if (!fresh && pass.token && Date.now() < pass.until) return Promise.resolve(pass.token);
  asking ??= (async () => {
    if (visit) { expired.value = true; throw new Error(t('Please sign in.')); }
    if (!key) throw new Error(t('Please sign in.'));
    const answer = await fetch('https://oauth2.googleapis.com/token', {
      method: 'POST',
      body: new URLSearchParams({ client_id: key.client_id, client_secret: key.client_secret,
        refresh_token: key.refresh_token, grant_type: 'refresh_token' }),
    });
    const body = await answer.json();
    if (!answer.ok) {
      if (body.error === 'invalid_grant') { forget(); throw new Error(t('You were signed out of Google Drive. Please sign in again.')); }
      throw new Error(t('Google Drive could not be reached.'));
    }
    pass = { token: body.access_token, until: Date.now() + (body.expires_in - 300) * 1000 };
    return pass.token;
  })().finally(() => { asking = null; });
  return asking;
}

function forget() {
  key = null;
  visit = null;
  localStorage.removeItem(VISIT);
  pass = { token: '', until: 0 };
  localStorage.removeItem(STORED);
}

let signedIn = false;                      // in the iPhone app, which keeps the key in the Keychain
export const connected = () => (native ? signedIn || sample.on : key !== null || visit !== null);
export async function connect() {
  if (native) {
    signedIn = await ask<boolean>('connected');
    return useSource(sample.on ? sampleSource : nativeSource);
  }
  if (key) useSource(driveSource(() => driveToken(), key.index_id));
  else if (visit) useSource({ ...driveSource(() => driveToken(), null), awake: () => Date.now() < pass.until });
}

async function firebase() {
  const [{ initializeApp, getApps }, auth, config] = await Promise.all([
    import('firebase/app'), import('firebase/auth'),
    fetch('/__/firebase/init.json').then(r => r.json()),       // provided by Firebase Hosting
  ]);
  // Firebase Hosting serves the sign-in helper on every address. Using our own one matters: Safari
  // blocks sign-in helpers that live on a different site.
  const app = getApps()[0] ?? initializeApp({ ...config, authDomain: location.host });
  return { auth, instance: auth.getAuth(app), project: config.projectId as string };
}

/** With an address, Google goes on with that account, usually without asking anything. */
export async function signIn(again = false) {
  if (native) {
    await ask('signin');
    signedIn = true;
    sample.set(false);
    return useSource(nativeSource);
  }
  const { auth, instance } = await firebase();
  const provider = new auth.GoogleAuthProvider();
  provider.addScope(FILES);
  provider.setCustomParameters(again && visit?.email ? { login_hint: visit.email } : { prompt: 'select_account' });
  sessionStorage.setItem(RETURNING, '1');
  await auth.signInWithRedirect(instance, provider);
}

/** Runs when Google sends the browser back. Returns true once the archive can be opened. */
export async function finishSignIn(): Promise<boolean> {
  if (native) return false;
  if (!sessionStorage.getItem(RETURNING)) return false;
  sessionStorage.removeItem(RETURNING);
  const { auth, instance, project } = await firebase();
  const result = await auth.getRedirectResult(instance), user = result?.user ?? instance.currentUser;
  if (!user) return false;
  const answer = await fetch(
    `https://firestore.googleapis.com/v1/projects/${project}/databases/(default)/documents/private/drive`,
    { headers: { Authorization: `Bearer ${await user.getIdToken()}` } });
  if (!answer.ok) {                                             // not the owner of this project, so an hourly pass for their own Drive
    const token = result && auth.GoogleAuthProvider.credentialFromResult(result)?.accessToken, email = user.email ?? '';
    await auth.deleteUser(user).catch(() => auth.signOut(instance));       // the project keeps no list of people
    if (!token) return false;
    const found = await fetch(`https://www.googleapis.com/drive/v3/files?${NEWEST}`, { headers: { Authorization: `Bearer ${token}` } });
    if (found.status === 403) throw new Error(t('Please tick the Google Drive box, so My Attic can open its own files.'));
    if (!found.ok) throw new Error(t('Google Drive could not be reached.'));
    if (!(await found.json()).files?.length) throw new Error(t('There is no backup in this Google Drive yet. Make one with the free My Attic app for Mac, then come back.'));
    if (visit?.email && visit.email !== email) { await clear(); localStorage.removeItem('package-index'); }             // another person's chats are never mixed in
    visit = { token, until: Date.now() + 55 * 60000, email };
    pass = { token, until: visit.until };
    localStorage.setItem(VISIT, JSON.stringify(visit));
    connect();
    return true;
  }
  await auth.signOut(instance);                                 // only needed for that one read
  const { fields } = await answer.json();
  key = Object.fromEntries(['client_id', 'client_secret', 'refresh_token', 'index_id']
    .map(name => [name, fields[name].stringValue])) as unknown as Key;
  localStorage.setItem(STORED, JSON.stringify(key));
  connect();
  return true;
}

/** Remove the chats, media and Drive key from this phone. The archive in Drive is not touched. */
export async function signOut() {
  if (native) {
    const keep = sample.on ? ['language', 'guided', 'look'].map(name => [name, localStorage.getItem(name)] as const) : [];      // only looking around: no need to ask everything again
    await ask('signout');                  // also ends the access at Google
    localStorage.clear();
    for (const [name, value] of keep) if (value) localStorage.setItem(name, value);
    return location.reload();
  }
  forget();
  localStorage.clear();
  await clear();
  location.replace(BASE);
}
async function clear() {
  await Promise.race([wipeArchive(), new Promise((_, no) => setTimeout(no, 5000, new Error('busy')))]).catch(() => {});
  for (const name of await caches.keys()) if (!name.startsWith('shell-')) await caches.delete(name);
  const root = await navigator.storage.getDirectory();
  for await (const name of (root as any).keys()) await root.removeEntry(name, { recursive: true }).catch(() => {});
}

// The service worker asks for a pass whenever it streams a photo or video from Drive.
navigator.serviceWorker?.addEventListener('message', event => {
  if (event.data?.type !== 'drive-token') return;
  driveToken(event.data.fresh).then(() => event.ports[0].postMessage(pass), () => event.ports[0].postMessage(null));
});
