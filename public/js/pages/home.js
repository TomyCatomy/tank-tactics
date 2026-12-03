// The start page: sign-in, your games, join by code, create a game.
import { accountApi, authConfig, browserZone, serverDefaults } from '../api.js';
import { claimSeat, forgetOtherAccountsSeats, linkSavedSeats, mountGoogleButton, signOut } from '../auth.js';
import { configForm } from '../config-form.js';
import { $, fill, h, nameEl, sv } from '../dom.js';
import { toast } from '../notify.js';
import { account, prefs, saved } from '../storage.js';
import { prefetchView } from '../views.js';
import { friendlyWarning, nameInput, spinner } from './shared.js';

export async function renderHome() {
  document.title = 'Tank Tactics';
  const app = $('#app');
  app.replaceChildren(spinner());
  let defaults, allowDebug, auth;
  try {
    let timezones;
    [{ config: defaults, allow_debug: allowDebug, timezones }, auth] = await Promise.all([serverDefaults(), authConfig()]);
    // A new game's schedule starts in this browser's time zone (the server default is UTC).
    defaults = structuredClone(defaults);
    const zone = browserZone();
    if (zone && timezones?.includes(zone)) defaults.ap.timezone = zone;
  } catch (e) {
    app.replaceChildren(h('div', { class: 'card' }, e.message));
    return;
  }
  const signInOn = !!auth.google_client_id;
  const user = signInOn ? account.get()?.user : null;
  const gButton = signInOn && !user ? h('div', { class: 'gsi-button' }) : null;
  // The games saved here show at once; the account's other seats are added when they arrive.
  const games = h('div', { class: 'home-games-slot' }, myGamesCard([], user));
  const home = h('div', { class: 'home' },
    h('section', { class: 'hero' }, h('h1', {}, 'Tank Tactics'), heroArt(),
      h('p', {}, 'Everyone gets one tank and one action point a day. Spend AP to move, shoot, upgrade range or gift it to a friend. Make alliances. Break them. Last tank standing wins.')),
    signInOn ? accountCard(user, gButton) : null,
    games,
    joinCard(),
    createCard(defaults, allowDebug, user));
  app.replaceChildren(home);
  if (gButton) mountGoogleButton(gButton, auth.google_client_id);
  whenIdle(prefetchLiveGames);
  if (signInOn && account.token()) {
    // Runs right after signing in too (that re-renders this page), so seats joined before then get
    // linked. Those are saved here already, so listing the account's seats needn't wait for it.
    const [linked, listed] = await Promise.allSettled([linkSavedSeats(), accountApi('GET', '/api/me/games')]);
    if (!account.token()) {
      // The sign-in expired: say so once, and the account's games leave the device with it.
      const why = listed.reason || linked.reason;
      if (why) toast(why.message, 'error');
      await forgetOtherAccountsSeats().catch(() => { });
      if (home.isConnected) renderHome();
      return;
    }
    if (listed.status === 'fulfilled' && home.isConnected) fill(games, myGamesCard(listed.value, user));
  }
}

/** A toy tank on a tile of the board, for the start page. Decorative. */
function heroArt() {
  const ink = '#1b1b1b', line = { stroke: ink, 'stroke-width': 4 };
  return sv('svg', { class: 'hero-art', viewBox: '0 0 124 92', 'aria-hidden': 'true', focusable: 'false' },
    sv('rect', { x: 12, y: 66, width: 108, height: 22, rx: 10, fill: ink }),
    sv('rect', { x: 6, y: 60, width: 108, height: 22, rx: 10, fill: '#86efac', ...line }),
    sv('g', { class: 'bob' },
      sv('path', { d: 'M68 26H106', stroke: ink, 'stroke-width': 10, 'stroke-linecap': 'round' }),
      sv('path', { d: 'M70 26H104', stroke: '#fff', 'stroke-width': 3, 'stroke-linecap': 'round' }),
      sv('rect', { x: 34, y: 12, width: 42, height: 28, rx: 10, fill: '#7dd3fc', ...line }),
      sv('rect', { x: 14, y: 34, width: 84, height: 24, rx: 10, fill: '#fca5a5', ...line }),
      sv('rect', { x: 10, y: 52, width: 92, height: 18, rx: 9, fill: ink }),
      [22, 38, 54, 70, 86].map((cx) => sv('circle', { cx, cy: 61, r: 4, fill: '#fde047' }))));
}

/** Games worth opening instantly: the most recent few on this device that aren't over. */
const PREFETCH_COUNT = 6;
function prefetchLiveGames() {
  Object.entries(saved.all())
    .filter(([, v]) => v.token && v.status !== 'finished' && v.status !== 'closed')
    .sort((a, b) => (b[1].savedAt || 0) - (a[1].savedAt || 0))
    .slice(0, PREFETCH_COUNT)
    .forEach(([gid]) => prefetchGame(gid));
}

/** Fetch a saved game's view for the game page to show at once, noting its name and status. */
function prefetchGame(gid) {
  const v = saved.get(gid);
  if (!v?.token) return;
  prefetchView(gid, v.token).then((st) => { if (st) saved.setSummary(gid, st.game.config.lobby_name, st.game.status); });
}

function whenIdle(fn) {
  if (window.requestIdleCallback) requestIdleCallback(fn, { timeout: 2000 });
  else setTimeout(fn, 200);
}

function accountCard(user, gButton) {
  if (user) {
    return h('div', { class: 'card row account' },
      h('span', {}, 'Signed in as ', h('b', {}, nameEl(user.name))),
      h('button', { class: 'shrink', onclick: signOut }, 'Sign out'));
  }
  return h('div', { class: 'account account-signin' },
    h('p', { class: 'muted small' }, 'Optional: sign in to keep your games across devices.'), gButton);
}

/** Games saved on this device (newest first), then any other seats linked to the signed-in account. */
function myGamesCard(remote, user) {
  const local = saved.all();
  const games = Object.entries(local)
    .sort((a, b) => (b[1].savedAt || 0) - (a[1].savedAt || 0))
    .map(([gid, v]) => {
      const r = remote.find((g) => g.game_id === gid); // the server's lobby name is newer than the saved one
      return { gid, name: v.name, status: r ? r.status : v.status, lobbyName: r ? r.lobby_name : v.lobbyName };
    });
  for (const g of remote) {
    if (!local[g.game_id]) games.push({ gid: g.game_id, name: g.name, status: g.status, lobbyName: g.lobby_name, remote: true });
  }
  if (!games.length) return null;

  const open = async (g) => {
    if (g.remote) {
      try { await claimSeat(g.gid, g.name); } catch (e) { toast(e.message, 'error'); return; }
    }
    location.hash = `#/g/${g.gid}`;
  };
  // Open by default; folding it is remembered on this device.
  const fold = h('details', { class: 'fold games-fold', open: !prefs.get('gamesFolded') },
    h('summary', {}, h('h2', {}, user ? 'Your games' : 'Your games on this device'),
      h('span', { class: 'muted small' }, `(${games.length})`)),
    // Pointing at a game (or touching it) starts loading it, so opening it shows it at once.
    h('ul', { class: 'plist' }, games.map((g) => h('li', {
      class: 'clickable', onclick: () => open(g),
      onpointerenter: g.remote ? null : () => prefetchGame(g.gid), onpointerdown: g.remote ? null : () => prefetchGame(g.gid),
    },
      h('span', { class: 'pname' },
        g.lobbyName ? [nameEl(g.lobbyName), h('span', { class: 'muted small' }, ` · ${g.gid}`)] : g.gid,
        g.name ? h('span', { class: 'muted' }, ' · ', nameEl(g.name)) : null,
        g.status ? h('span', { class: 'muted small' }, ` · ${g.status}`) : null),
      h('span', { class: 'pstats' }, 'Open ›')))));
  fold.addEventListener('toggle', () => prefs.set('gamesFolded', !fold.open));
  return h('div', { class: 'card home-games' }, fold);
}

function joinCard() {
  const codeIn = h('input', { placeholder: 'Game code, e.g. k7mq2x', autocapitalize: 'off', autocomplete: 'off' });
  const onsubmit = (ev) => {
    ev.preventDefault();
    // Accept a bare code or a pasted invite link.
    const code = codeIn.value.trim().replace(/^.*\/join\//, '').replace(/[^a-z0-9]/gi, '').toLowerCase();
    if (code) location.hash = `#/join/${code}`;
  };
  return h('form', { class: 'card stack home-join', onsubmit },
    h('h2', {}, 'Join a game'), h('div', { class: 'row' }, codeIn, h('button', { class: 'shrink', type: 'submit' }, 'Join')));
}

function createCard(defaults, allowDebug, user) {
  const nameIn = nameInput(user);
  const form = configForm(defaults, { allowDebug });
  const err = h('div', { class: 'error-text' });
  const createBtn = h('button', { class: 'primary', type: 'submit' }, 'Create game');
  const onsubmit = async (ev) => {
    ev.preventDefault();
    err.textContent = '';
    createBtn.disabled = true;
    try {
      const res = await accountApi('POST', '/api/games', { name: nameIn.value, config: form.getValues() });
      saved.set(res.game_id, { token: res.token, playerId: res.player_id, name: nameIn.value.trim() });
      location.hash = `#/g/${res.game_id}`;
    } catch (e) { err.textContent = e.message; } finally { createBtn.disabled = false; }
  };
  return h('form', { class: 'card home-create', onsubmit },
    // Folded by default: most visitors come to join or reopen a game, and the form is long.
    h('details', { class: 'stack fold create-fold' },
      h('summary', {}, h('h2', {}, 'Create a game')),
      friendlyWarning(),
      h('label', {}, h('span', { class: 'muted small' }, 'Your name'), nameIn),
      form, h('div', { class: 'home-create-actions' }, err, createBtn)));
}
