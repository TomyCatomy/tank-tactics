// The open game: its WebSocket, the latest per-viewer state from the server, and UI state.
// The server is the source of truth: the client only renders what it sends and posts intents.
import { api, ensureDevice } from '../api.js';
import { $, h, messageCard } from '../dom.js';
import { fmtDur, isolate, last } from '../format.js';
import { notify, toast } from '../notify.js';
import { route } from '../router.js';
import { saved, sessionTokens } from '../storage.js';
import { cachedView, forgetOtherSeats, forgetView, isOlder, rememberView } from '../views.js';
import { trackUnread } from './chat.js';
import { isOwnerError, showElsewhere } from './elsewhere.js';
import { notificationFor } from './events.js';
import { render, renderConnectionBadge } from './view.js';

/** The current game session, or null outside a game page. Other modules read it, only this one replaces it. */
export let G = null;

export function startGame(gid) {
  const creds = saved.get(gid);
  if (!creds?.token) { location.hash = `#/join/${gid}`; return; }
  G = {
    gid, token: creds.token,
    state: null,        // the latest view from the server
    offset: 0,          // server clock minus ours, in seconds
    ws: null, retry: 0, reconnecting: false, stopped: false,
    syncing: false,     // showing a cached view until the server sends a live one
    syncSlow: false,    // ...and it has taken long enough to say so
    resetting: false,   // a link reset is in flight: the server is about to drop this socket
    layout: null,       // 'lobby' | 'match' | 'closed': which screen is built
    nodes: null,        // that screen's long-lived elements
    tab: 'me', lobbyTab: 'overview', selected: null, logFilter: '', replay: null,
    chat: 'public', unread: {}, lastLogId: null, lastMsgId: null,
    configDirty: false, configKey: null,
  };
  const cached = cachedView(G.token);
  if (cached) {
    // Draw the last view at once (with its own clock offset); the socket's first push replaces it.
    G.syncing = true;
    onState(cached.state, cached.offset);
    // Normally the live view lands within a moment; say so only if it's taking a while.
    const session = G;
    setTimeout(() => {
      if (session !== G || !session.syncing) return;
      session.syncSlow = true;
      renderConnectionBadge();
    }, 1000);
  } else {
    $('#app').replaceChildren(h('div', { class: 'spinner' }, 'Connecting…'));
  }
  connect(G);
  G.timer = setInterval(updateCountdowns, 1000);
}

export function stopGame() {
  if (!G) return;
  G.stopped = true;
  clearInterval(G.timer);
  clearInterval(G.replay?.timer);
  try { G.ws?.close(); } catch { }
  G = null;
}

function connect(session) {
  const proto = location.protocol === 'https:' ? 'wss' : 'ws';
  const ws = new WebSocket(`${proto}://${location.host}/ws/${encodeURIComponent(session.gid)}`);
  session.ws = ws;
  // The seat token, and this device's sessions: a seat only opens for the account that owns it.
  ws.onopen = async () => {
    await ensureDevice().catch(() => { });
    if (ws.readyState === WebSocket.OPEN) ws.send(JSON.stringify({ type: 'auth', token: session.token, sessions: sessionTokens() }));
  };
  ws.onmessage = (ev) => {
    if (session.stopped || session.ws !== ws) return;
    let msg;
    try { msg = JSON.parse(ev.data); } catch { return; }
    if (msg.type === 'state') {
      session.retry = 0;
      session.reconnecting = false;
      onState(msg.state);
      renderConnectionBadge();
    } else if (msg.type === 'error') {
      if (session.resetting) return; // our own reset closing this socket; replaceToken reconnects
      session.stopped = true;
      forgetView(session.token);
      if (isOwnerError(msg.error.code)) { showElsewhere(session.gid, session.token, msg.error); return; }
      if (saved.dropSeat(session.gid, session.token)) { route(); return; } // continue as another local seat
      $('#topbar-game').replaceChildren();
      $('#topbar-info').replaceChildren();
      $('#app').replaceChildren(messageCard('Can’t open this game', h('p', {}, msg.error.message), { back: 'Back to start' }));
    }
  };
  ws.onclose = () => {
    if (session.stopped || session.ws !== ws || session.resetting) return;
    const wait = Math.min(15000, 500 * 2 ** session.retry++);
    session.reconnecting = true;
    renderConnectionBadge();
    setTimeout(() => { if (!session.stopped) connect(session); }, wait);
  };
}

/**
 * Switch a session to a new seat token (after a link reset): remember it on this device, then, if
 * the session is still open, reconnect with it. The old socket is ignored from here on.
 */
export function replaceToken(session, token) {
  saved.replaceToken(session.gid, session.token, token);
  forgetView(session.token);
  session.token = token;
  if (session === G) reconnectNow(session);
}

/** Drop the session's socket (if any) and open a fresh one with its current token. */
export function reconnectNow(session) {
  const old = session.ws;
  session.ws = null;
  session.resetting = false;
  session.retry = 0;
  try { old?.close(); } catch { }
  if (!session.stopped) connect(session);
}

/** Re-fetch over HTTP (used right after an action so the UI never waits on the socket). */
export async function refresh() {
  const session = G;
  if (!session) return;
  let st;
  try { st = await api('GET', `/api/games/${session.gid}/state`, undefined, session.token); } catch { return; }
  if (session === G) onState(st); // not if the player moved on to another page meanwhile
}

/** POST to this game as the current seat; errors become a toast. Returns whether it worked. */
export async function post(path, body) {
  const session = G;
  try {
    const { gid, token } = session; // the session may close while the request is out (leaving does that)
    await api('POST', `/api/games/${gid}/${path}`, body, token);
    forgetOtherSeats(gid, token); // what they last saw no longer holds
    return true;
  } catch (e) {
    if (isOwnerError(e.code) && !session.stopped) { // the seat went to another device meanwhile
      forgetView(session.token);
      stopGame();
      showElsewhere(session.gid, session.token, e);
    } else toast(e.message, 'error');
    return false;
  }
}

/** post(), then refresh() if it worked. */
export async function postAndRefresh(path, body) {
  const ok = await post(path, body);
  if (ok) refresh();
  return ok;
}

// ----- Player lookups (in the latest state)

export const byId = (id) => G.state.players.find((p) => p.id === id);
export const me = () => byId(G.state.viewer_id);
export const nameOf = (id) => { const p = byId(id); return p ? isolate(p.name) : 'someone'; };
export const isMe = (p) => p.id === G.state.viewer_id;

// ----- Incoming state

/** A view arrived (or, with `offset`, a cached one is being shown before the live one arrives). */
function onState(st, offset) {
  if (!G) return;
  const prev = G.state;
  // Ignore stale snapshots (HTTP refresh and socket push can race).
  if (isOlder(st, prev)) return;
  G.state = st;
  G.offset = offset ?? st.server_now - Date.now() / 1000;
  if (offset === undefined) rememberView(G.token, st);
  const creds = saved.get(G.gid) || {};
  if (!creds.playerId || !creds.name) {
    const seats = { ...creds.seats };
    delete seats[st.viewer_id]; // an older token for this same seat (see saved.openToken)
    saved.set(G.gid, { ...creds, seats, token: G.token, playerId: st.viewer_id, name: me()?.name });
  }
  saved.setSummary(G.gid, st.game.config.lobby_name, st.game.status); // for the start page's list of games
  if (prev) {
    // What happened while the cached view was shown happened while we were away: no pop-ups for it.
    if (!G.syncing) for (const e of st.log) {
      const n = e.id > (G.lastLogId ?? Infinity) && notificationFor(e, st.viewer_id);
      if (n) notify(...n);
    }
    trackUnread(st);
  } else {
    G.lastMsgId = st.messages.length ? last(st.messages).id : 0;
  }
  G.lastLogId = st.log.length ? last(st.log).id : 0;
  if (offset === undefined) G.syncing = G.syncSlow = false;
  render();
}

/** Refresh every `data-until` countdown (epoch seconds, in server time). */
export function updateCountdowns() {
  if (!G?.state) return;
  const now = Date.now() / 1000 + G.offset;
  for (const el of document.querySelectorAll('[data-until]')) {
    const t = Number(el.dataset.until);
    el.textContent = t - now > 0 ? fmtDur(t - now) : 'any moment';
  }
  for (const bar of document.querySelectorAll('.ap-bar[data-to]')) {
    const from = Number(bar.dataset.from), to = Number(bar.dataset.to);
    const done = Math.round(100 * Math.min(1, Math.max(0, (now - from) / (to - from))));
    bar.style.setProperty('--done', `${done}%`);
    bar.setAttribute('aria-valuenow', done);
  }
}
