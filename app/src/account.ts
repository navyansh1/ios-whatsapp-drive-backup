// Signing in, once. Afterwards the phone talks to Google Drive directly and Firebase isn't loaded.
import { driveSource } from './source';
import { useSource } from './store';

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
    if (!key) throw new Error('Please sign in.');
    const answer = await fetch('https://oauth2.googleapis.com/token', {
      method: 'POST',
      body: new URLSearchParams({ client_id: key.client_id, client_secret: key.client_secret,
        refresh_token: key.refresh_token, grant_type: 'refresh_token' }),
    });
    const body = await answer.json();
    if (!answer.ok) {
      if (body.error === 'invalid_grant') { forget(); throw new Error('Access to Google Drive has ended. Please sign in again.'); }
      throw new Error('Google Drive could not be reached.');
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

export const connected = () => key !== null;
export function connect() {
  if (key) useSource(driveSource(() => driveToken(), key.index_id));
}

async function firebase() {
  const [{ initializeApp, getApps }, auth, config] = await Promise.all([
    import('firebase/app'), import('firebase/auth'),
    fetch('/__/firebase/init.json').then(r => r.json()),       // provided by Firebase Hosting
  ]);
  // Google's sign-in page returns to this address, so the app has to be opened from it.
  if (location.host !== config.authDomain) { location.replace(`https://${config.authDomain}/`); throw new Error('Opening the right address…'); }
  const app = getApps()[0] ?? initializeApp(config);
  return { auth, instance: auth.getAuth(app), project: config.projectId as string };
}

export async function signIn() {
  const { auth, instance } = await firebase();
  const provider = new auth.GoogleAuthProvider();
  provider.setCustomParameters({ prompt: 'select_account' });
  sessionStorage.setItem(RETURNING, '1');
  await auth.signInWithRedirect(instance, provider);
}

/** Runs when Google sends the browser back. Returns true once the archive can be opened. */
export async function finishSignIn(): Promise<boolean> {
  if (!sessionStorage.getItem(RETURNING)) return false;
  sessionStorage.removeItem(RETURNING);
  const { auth, instance, project } = await firebase();
  const user = (await auth.getRedirectResult(instance))?.user ?? instance.currentUser;
  if (!user) return false;
  const answer = await fetch(
    `https://firestore.googleapis.com/v1/projects/${project}/databases/(default)/documents/private/drive`,
    { headers: { Authorization: `Bearer ${await user.getIdToken()}` } });
  await auth.signOut(instance);                                 // only needed for that one read
  if (answer.status === 403) throw new Error('This Google account does not own this archive.');
  if (!answer.ok) throw new Error('The archive is not ready yet. Run a backup on your Mac first.');
  const { fields } = await answer.json();
  key = Object.fromEntries(['client_id', 'client_secret', 'refresh_token', 'index_id']
    .map(name => [name, fields[name].stringValue])) as unknown as Key;
  localStorage.setItem(STORED, JSON.stringify(key));
  connect();
  return true;
}

/** Remove the chats, media and Drive key from this phone. The archive in Drive is not touched. */
export async function signOut() {
  forget();
  localStorage.clear();
  for (const name of await caches.keys()) if (!name.startsWith('shell-')) await caches.delete(name);
  const root = await navigator.storage.getDirectory();
  for await (const name of (root as any).keys()) await root.removeEntry(name, { recursive: true }).catch(() => {});
  location.replace('/');
}

// The service worker asks for a pass whenever it streams a photo or video from Drive.
navigator.serviceWorker?.addEventListener('message', event => {
  if (event.data?.type !== 'drive-token') return;
  driveToken(event.data.fresh).then(() => event.ports[0].postMessage(pass), () => event.ports[0].postMessage(null));
});
