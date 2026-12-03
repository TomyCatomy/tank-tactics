// Tank Tactics client entry point. Plain JS modules, no build step.
// The server is the source of truth: the client only renders the per-viewer state the server
// sends and posts intents back. Never trust anything here.
import { ensureDevice } from './api.js';
import { forgetOtherAccountsSeats } from './auth.js';
import { $ } from './dom.js';
import { chatOnScreen, phoneLobby, renderChat } from './game/chat.js';
import { G } from './game/session.js';
import { toast } from './notify.js';
import { route } from './router.js';

// ----- Rules modal
// Lives outside #app and the top-bar slots, so state pushes never close or reset it.
const rulesModal = $('#rules-modal');
let pressedBackdrop = false;
$('#rules-open').addEventListener('click', () => {
  rulesModal.showModal();
  $('#rules-body').scrollTop = 0;
});
$('#rules-close').addEventListener('click', () => rulesModal.close());
// Require press and release on the backdrop, so dragging a text selection out doesn't close it.
rulesModal.addEventListener('pointerdown', (e) => { pressedBackdrop = e.target === rulesModal; });
rulesModal.addEventListener('click', (e) => {
  if (e.target === rulesModal && pressedBackdrop) rulesModal.close();
  pressedBackdrop = false;
});

// ----- "Skip to the board" (a button: a #fragment link would change the route): the first tank or tile you
// can focus on the board, else the page's content.
$('#skip-link').addEventListener('click', () => ($('#board [tabindex]') || $('#app')).focus());

// ----- Chat visibility: coming back to the tab, or rotating / resizing into the lobby's
// side-by-side layout, can bring the chat into view (and clear its unread count).
document.addEventListener('visibilitychange', () => {
  if (!document.hidden && G?.state && G.nodes?.chat && chatOnScreen()) renderChat();
});
phoneLobby.addEventListener('change', () => { if (G?.state && G.layout === 'lobby') renderChat(); });

// ----- Back from "Connect to Discord" (see game/lobby.js): the server redirects to
// /?discord=<outcome>#/g/<id>. Say how it went, then drop the query from the URL.
const DISCORD_OUTCOMES = {
  connected: ['Connected! Game updates will be posted in that Discord channel.', 'good'],
  cancelled: ['Discord connection cancelled.', 'info'],
  failed: ['Couldn’t connect to Discord. Try again.', 'error'],
  expired: ['That Discord connection took too long. Start again from the lobby.', 'error'],
};
const discordOutcome = DISCORD_OUTCOMES[new URLSearchParams(location.search).get('discord')];
if (location.search) history.replaceState(null, '', location.pathname + location.hash);

// ----- Another tab signed in or out (signing out clears all storage), or replaced this device's account:
// what this tab holds belongs to the old sessions, so start again with the new ones. A first device account
// (no old value) changes nothing here: this tab simply uses it from now on.
window.addEventListener('storage', (e) => {
  if (e.storageArea !== localStorage) return;
  if (e.key === null || e.key === 'tt.session' || (e.key === 'tt.device' && e.oldValue !== null)) location.reload();
});

// Before showing anything: this device needs its own account to play, and games on another account (another
// device's, or a Google account not signed in here) leave the device.
await ensureDevice().catch(() => { });
await forgetOtherAccountsSeats().catch(() => { });
window.addEventListener('hashchange', route);
route();
if (discordOutcome) toast(...discordOutcome);
