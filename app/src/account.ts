// Signing in, once. Afterwards the phone talks to Google Drive directly and Firebase isn't loaded.
import { ask, native, sample } from './native';
import { BASE, driveSource, nativeSource, sampleSource } from './source';
import { useSource } from './store';
import { t } from './words';

interface Key { client_id: string; client_secret: string; refresh_token: string; index_id: string }
const STORED = 'drive-key';
const RETURNING = 'signing-in';

let key: Key | null = JSON.parse(localStorage.getItem(STORED) ?? 'null');
let pass = { token: '', until: 0 };
let asking: Promise<string> | null = null;

/** A one-hour pass for Drive, renewed when needed. */
export function driveToken(fresh = false): Promise<string> {
  if (!fresh && pass.token && Date.now() < pass.until) return Promise.resolve(pass.token);
  asking ??= (async () => {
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
  pass = { token: '', until: 0 };
  localStorage.removeItem(STORED);
}

let signedIn = false;                      // in the iPhone app, which keeps the key in the Keychain
export const connected = () => (native ? signedIn || sample.on : key !== null);
export async function connect() {
  if (native) {
    signedIn = await ask<boolean>('connected');
    return useSource(sample.on ? sampleSource : nativeSource);
  }
  if (key) useSource(driveSource(() => driveToken(), key.index_id));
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

export async function signIn() {
  if (native) {
    await ask('signin');
    signedIn = true;
    sample.set(false);
    return useSource(nativeSource);
  }
  const { auth, instance } = await firebase();
  const provider = new auth.GoogleAuthProvider();
  provider.setCustomParameters({ prompt: 'select_account' });
  sessionStorage.setItem(RETURNING, '1');
  await auth.signInWithRedirect(instance, provider);
}

/** Runs when Google sends the browser back. Returns true once the archive can be opened. */
export async function finishSignIn(): Promise<boolean> {
  if (native) return false;
  if (!sessionStorage.getItem(RETURNING)) return false;
  sessionStorage.removeItem(RETURNING);
  const { auth, instance, project } = await firebase();
  const user = (await auth.getRedirectResult(instance))?.user ?? instance.currentUser;
  if (!user) return false;
  const answer = await fetch(
    `https://firestore.googleapis.com/v1/projects/${project}/databases/(default)/documents/private/drive`,
    { headers: { Authorization: `Bearer ${await user.getIdToken()}` } });
  await auth.signOut(instance);                                 // only needed for that one read
  if (answer.status === 403) throw new Error(t('This backup belongs to another Google account.'));
  if (!answer.ok) throw new Error(t('There is no backup yet. Make one on your Mac first.'));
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
  for (const name of await caches.keys()) if (!name.startsWith('shell-')) await caches.delete(name);
  const root = await navigator.storage.getDirectory();
  for await (const name of (root as any).keys()) await root.removeEntry(name, { recursive: true }).catch(() => {});
  location.replace(BASE);
}

// The service worker asks for a pass whenever it streams a photo or video from Drive.
navigator.serviceWorker?.addEventListener('message', event => {
  if (event.data?.type !== 'drive-token') return;
  driveToken(event.data.fresh).then(() => event.ports[0].postMessage(pass), () => event.ports[0].postMessage(null));
});
