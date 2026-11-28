// Hash router: #/ (home), #/join/<id>, #/g/<id>[?t=<rejoin token>].
import { seatOwners } from './auth.js';
import { $, messageCard } from './dom.js';
import { startGame, stopGame } from './game/session.js';
import { closeSheet } from './notify.js';
import { renderHome } from './pages/home.js';
import { renderJoin } from './pages/join.js';
import { account, saved } from './storage.js';

/** Render the page for the current URL from scratch (also used to re-render after a change). */
export function route() {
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
      // Rejoin link: drop the token from the URL bar, then store it unless another account owns the seat.
      history.replaceState(null, '', `#/g/${gid}`);
      return openRejoinLink(gid, token);
    }
    return startGame(gid);
  }
  return renderHome();
}

/**
 * A rejoin link for a seat on a Google account only opens on a session signed in to that account. If
 * the check fails, open it anyway: the next start-up check drops it if it belongs elsewhere.
 */
async function openRejoinLink(gid, token) {
  const [owner] = await seatOwners([token]).catch(() => ['unknown']);
  if (owner === 'other') {
    $('#app').replaceChildren(messageCard('This tank is on a Google account', account.token()
      ? 'It belongs to a different Google account from the one signed in here. Sign in with that account to play it.'
      : 'Sign in with the Google account it belongs to, and the game will be in your games.', { back: 'Back to start' }));
    return;
  }
  saved.set(gid, { token });
  return startGame(gid);
}
