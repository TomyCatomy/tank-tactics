// Optional "Sign in with Google".
import { accountApi, api, ensureDevice, once } from './api.js';
import { fill, h } from './dom.js';
import { toast } from './notify.js';
import { route } from './router.js';
import { account, saved, wipeDevice } from './storage.js';
import { forgetView } from './views.js';
import { GOOGLE_GSI_CLIENT, scriptURL } from './trusted.js';

const loadGoogleScript = once(() => new Promise((resolve, reject) => {
  const s = h('script', { src: scriptURL(GOOGLE_GSI_CLIENT), async: true });
  s.onload = () => resolve(window.google);
  s.onerror = () => reject(new Error('Could not load Google sign-in.'));
  document.head.append(s);
}));

async function onCredential(resp, onSignedIn) {
  let res;
  try {
    // Sent with the device's session, so the server moves the device account's games to the Google account.
    res = await api('POST', '/api/auth/google', { credential: resp.credential });
  } catch (e) { toast(e.message, 'error'); return; }
  account.set({ token: res.token, user: res.user });
  // Games on this device from before device accounts now belong to this account too, and any other
  // account's games leave the device.
  await linkSavedSeats().catch(() => { });
  await forgetOtherAccountsSeats().catch(() => { });
  toast(`Signed in as ${res.user.name}`, 'good');
  await (onSignedIn ? onSignedIn(res.user) : route());
}

/**
 * Render Google's sign-in button into `el`. Signing in stores the session, then runs `onSignedIn(user)`
 * if given, or re-renders the page.
 */
export async function mountGoogleButton(el, clientId, onSignedIn) {
  try {
    const google = await loadGoogleScript();
    google.accounts.id.initialize({ client_id: clientId, callback: (resp) => onCredential(resp, onSignedIn) });
    // The standard dark pill, in English like the rest of the site. `medium` matters: at `large`, Google swaps in its
    // personalized "Sign in as <name>" button whenever the browser has a Google session.
    google.accounts.id.renderButton(el, { type: 'standard', theme: 'filled_black', shape: 'pill', size: 'medium', text: 'signin_with', locale: 'en' });
  } catch (e) { fill(el, h('span', { class: 'muted small' }, e.message)); }
}

/**
 * Sign out and wipe this device: its saved games, both sessions (Google's and the device account's) and
 * preferences all go, and the page reloads so nothing stays in memory either; the device then starts a new
 * device account. The account's games come back on signing in again. Games on this device that the account
 * doesn't hold (a second seat in one of its games, say) would be lost, so ask first.
 */
export async function signOut() {
  const token = account.token();
  const lost = token ? await seatsNotOnAccount() : [];
  if (lost === null && !confirm('Could not check that your games are saved to your account. Signing out removes '
    + 'every game from this device. Sign out anyway?')) return;
  if (lost?.length && !confirm(`${lost.length === 1 ? 'This game isn’t' : 'These games aren’t'} saved to your account: `
    + `${lost.join(', ')}. Signing out removes ${lost.length === 1 ? 'it' : 'them'} from this device, so you’d need `
    + `the rejoin link to play again. Sign out anyway?`)) return;
  if (token) await api('POST', '/api/auth/logout', undefined, token).catch(() => { }); // with X-Session: ends both
  wipeDevice(); // other tabs reload on this (see main.js)
  try { window.google?.accounts.id.disableAutoSelect(); } catch { }
  history.replaceState(null, '', '/');
  location.reload();
}

/**
 * The games saved on this device that the account has no seat for (after linking what can be linked),
 * by name; null if that couldn't be checked. A seat saved from a rejoin link may not know its player
 * yet, so it counts as held when the account has any seat in that game.
 */
async function seatsNotOnAccount() {
  try {
    await linkSavedSeats();
    const held = await accountApi('GET', '/api/me/games');
    const mine = new Set(held.map((g) => `${g.game_id}/${g.player_id}`));
    const games = new Set(held.map((g) => g.game_id));
    return Object.entries(saved.all())
      .filter(([gid, v]) => (v.token && !v.playerId && !games.has(gid))
        || saved.seats(gid).some((s) => !mine.has(`${gid}/${s.playerId}`)))
      .map(([gid, v]) => v.lobbyName || gid);
  } catch { return null; }
}

/** Get a seat token for the account's seat in `gid` and remember it on this device. */
export async function claimSeat(gid, name) {
  const res = await accountApi('POST', `/api/me/games/${encodeURIComponent(gid)}/claim`);
  saved.set(gid, { token: res.token, playerId: res.player_id, name });
  return res;
}

/**
 * Link the seats saved on this device to the account, so seats joined before signing in show up on
 * the account's other devices too. The server skips seats that are already linked, so this is safe to repeat.
 */
export async function linkSavedSeats() {
  const tokens = deviceSeats().map((s) => s.token);
  if (tokens.length) await accountApi('POST', '/api/me/seats/link', { tokens });
}

/**
 * Every seat saved on this device: [{gid, token}]. The seat a rejoin link just opened has only a token until the
 * game loads (saved.seats() leaves it out until then), next to any other seats the device holds in that game.
 */
function deviceSeats() {
  return Object.entries(saved.all())
    .flatMap(([gid, v]) => [...(v.token && !v.playerId ? [{ gid, token: v.token }] : []),
      ...saved.seats(gid).map((s) => ({ gid, token: s.token }))])
    .slice(0, 500);
}

/** Whose seat each token opens, from this device's side: "yours", "other" (another account's), "free" or "unknown". */
export async function seatOwners(tokens) {
  await ensureDevice().catch(() => { });
  return (await api('POST', '/api/seats/owners', { tokens })).owners;
}

/**
 * A game only exists on the devices of the account that holds it: forget every seat on this device that
 * belongs to another account (another device's, or a Google account not signed in here).
 */
export async function forgetOtherAccountsSeats() {
  const seats = deviceSeats();
  if (!seats.length) return;
  const owners = await seatOwners(seats.map((s) => s.token));
  seats.forEach((s, i) => {
    if (owners[i] !== 'other') return;
    saved.dropSeat(s.gid, s.token);
    forgetView(s.token);
  });
}
