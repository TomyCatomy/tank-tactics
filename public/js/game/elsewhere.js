// Screens for a seat this device can't play: it belongs to another account (the server's
// `account_required` / `google_account_required`), or was just moved away (`seat_moved`).
import { api } from '../api.js';
import { $, h, messageCard } from '../dom.js';
import { toast } from '../notify.js';
import { route } from '../router.js';
import { account, saved } from '../storage.js';

const OWNER_CODES = new Set(['account_required', 'google_account_required', 'seat_moved']);

/** Whether an error from the server means this device doesn't hold the seat. */
export const isOwnerError = (code) => OWNER_CODES.has(code);

/** A seat on a Google account this device isn't signed in to. */
export const googleSeatCard = () => messageCard('This tank is on a Google account', account.token()
  ? 'It belongs to a different Google account from the one signed in here. Sign in with that account to play it.'
  : 'Sign in with the Google account it belongs to, and the game will be in your games.', { back: 'Back to start' });

/**
 * Show why this device can't play the seat with `token` in `gid`. A seat on another device's account can be
 * moved here (as opening its rejoin link would); otherwise the seat is forgotten here.
 */
export function showElsewhere(gid, token, error) {
  $('#topbar-game').replaceChildren();
  $('#topbar-info').replaceChildren();
  if (error.code !== 'account_required') {
    if (saved.dropSeat(gid, token)) { route(); return; } // continue as another local seat
    $('#app').replaceChildren(error.code === 'google_account_required' ? googleSeatCard()
      : messageCard('This tank moved to another device', error.message, { back: 'Back to start' }));
    return;
  }
  const move = h('button', { class: 'primary', type: 'button' }, 'Move it to this device');
  move.onclick = async () => {
    move.disabled = true;
    try {
      await api('POST', `/api/games/${encodeURIComponent(gid)}/take`, undefined, token);
    } catch (e) {
      move.disabled = false;
      if (e.code === 'google_account_required') { saved.dropSeat(gid, token); $('#app').replaceChildren(googleSeatCard()); return; }
      toast(e.message, 'error');
      return;
    }
    route();
  };
  const back = h('a', { href: '#/', onclick: () => saved.dropSeat(gid, token) }, 'Remove it from this device');
  $('#app').replaceChildren(h('div', { class: 'card stack elsewhere', style: { maxWidth: '520px', margin: '0 auto' } },
    h('h2', {}, 'This tank is played on another device'),
    h('p', { class: 'muted' }, 'Another device has this tank now. Move it here to play it on this device: the other '
      + 'device loses it.'),
    h('div', { class: 'row' }, move, back)));
}
