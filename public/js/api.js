// HTTP API. Errors are thrown as Error objects with the server's `code` and the HTTP `status`.
import { account, device, sessionTokens } from './storage.js';

/**
 * Make sure this device has its own account (see `device` in storage.js), creating one if not.
 * Shared, so tabs and requests starting together make one; if another tab saved one first, that one stays.
 */
export const ensureDevice = once(async () => {
  if (device.token()) return;
  const res = await request('POST', '/api/auth/device');
  if (!device.token()) device.set({ token: res.token, user: res.user });
});

// Seat requests (and creating or joining a game) need the device's account.
const needsDevice = (method, path) => path.startsWith('/api/seats/')
  || (path.startsWith('/api/games') && (method !== 'GET' || path.endsWith('/state')));

/** A request with this device's sessions (X-Session) and, if given, `token` as the bearer (a seat or account token). */
export async function api(method, path, body, token) {
  if (!device.token() && needsDevice(method, path)) await ensureDevice().catch(() => { });
  const data = await request(method, path, body, token);
  // A game made without a device session comes with a new device account: keep it.
  if (typeof data?.session === 'string' && !device.token()) device.set({ token: data.session, user: null });
  return data;
}

async function request(method, path, body, token) {
  const headers = {};
  if (body !== undefined) headers['Content-Type'] = 'application/json';
  if (token) headers.Authorization = `Bearer ${token}`;
  const sessions = sessionTokens();
  if (sessions.length) headers['X-Session'] = sessions.join(', ');
  let res;
  try {
    res = await fetch(path, { method, headers, body: body === undefined ? undefined : JSON.stringify(body) });
  } catch {
    throw Object.assign(new Error('Network error. Is the server running?'), { code: 'network' });
  }
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    const e = data.error || {};
    throw Object.assign(new Error(e.message || `Request failed (${res.status})`), { code: e.code, status: res.status });
  }
  return data;
}

/** api() with the account's session token. An expired session signs you out and rethrows. */
export async function accountApi(method, path, body) {
  try {
    return await api(method, path, body, account.token());
  } catch (e) {
    if (e.status === 401 && account.token()) {
      account.clear();
      e.message = 'Your sign-in has expired. Sign in again.';
    }
    throw e;
  }
}

/** Run `load` once and share its promise; a failure is forgotten so the next call retries. */
export function once(load) {
  let promise = null;
  return () => (promise ||= load().catch((e) => { promise = null; throw e; }));
}

/** GET /api/defaults: {config, allow_debug, timezones}. */
export const serverDefaults = once(() => api('GET', '/api/defaults'));

/** GET /api/auth/config: {google_client_id, discord_connect} (null / false when off or the request failed). */
const loadAuthConfig = once(() => api('GET', '/api/auth/config'));
export const authConfig = () => loadAuthConfig().catch(() => ({ google_client_id: null, discord_connect: false }));

/** The browser's IANA time zone, or null if it has none. */
export function browserZone() {
  try { return Intl.DateTimeFormat().resolvedOptions().timeZone || null; } catch { return null; }
}
