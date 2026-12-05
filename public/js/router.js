// Hash router: #/ (home), #/join/<id>, #/g/<id>[?t=<rejoin token>].
import { api } from './api.js';
import { $, h } from './dom.js';
import { googleSeatCard } from './game/elsewhere.js';
import { startGame, stopGame } from './game/session.js';
import { closeSheet, toast } from './notify.js';
import { renderHome } from './pages/home.js';
import { renderJoin } from './pages/join.js';
import { saved } from './storage.js';

let nav = 0;
/** Which navigation is current: take it before an `await`, and check it with `stillOn` after. */
export const currentNav = () => nav;
/** Whether no other page has been opened since `n` was taken. */
export const stillOn = (n) => n === nav;

/** Render the page for the current URL from scratch (also used to re-render after a change). */
export function route() {
  nav++;
  stopGame();
  closeSheet();
  $('#topbar-info').replaceChildren();
  $('#topbar-game').replaceChildren();
  window.scrollTo(0, 0); // a new page starts at the top, not wherever the last one was scrolled to
  const [path, query] = (location.hash.slice(1) || '/').split('?');
  const [page, gid] = path.split('/').filter(Boolean);
  if (page === 'join' && gid) return renderJoin(gid);
  if (page === 'g' && gid) {
    const token = new URLSearchParams(query || '').get('t');
    if (token) {
      // Rejoin link: drop the token from the URL bar, then move the tank to this device.
      history.replaceState(null, '', `#/g/${gid}`);
      return openRejoinLink(gid, token);
    }
    return startGame(gid);
  }
  return renderHome();
}

/**
 * Opening a rejoin link moves the tank to this device's account: the device that had it loses it. A tank on a
 * Google account doesn't move; it only opens on a session signed in to that account. Any other failure (a
 * reset link, the network) opens the game anyway, which then says what is wrong. The device keeps the other
 * seats it holds in the game, and a dead link never replaces them.
 */
async function openRejoinLink(gid, token) {
  const n = nav;
  $('#app').replaceChildren(h('div', { class: 'spinner' }, 'Connecting…'));
  let refused = false;
  try {
    await api('POST', `/api/games/${encodeURIComponent(gid)}/take`, undefined, token);
  } catch (e) {
    if (n !== nav) return;
    if (e.code === 'google_account_required') { $('#app').replaceChildren(googleSeatCard()); return; }
    refused = e.status === 401; // a link that was reset (or never existed)
  }
  if (n !== nav) return;
  if (!saved.seats(gid).some((s) => s.token === token)) {
    // A dead link (an old copy from before a reset, say) mustn't replace a seat that works here.
    if (refused && saved.get(gid)?.token) {
      toast('That rejoin link no longer works (it was reset). Opening the game as saved on this device.', 'error');
      return startGame(gid);
    }
    saved.openToken(gid, token);
  }
  return startGame(gid);
}
