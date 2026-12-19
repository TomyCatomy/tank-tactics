// The match screen (active or finished game): board on one side, tabs on the other.
import { $, h, morphChildren, tabButtons } from '../dom.js';
import { renderBoard } from './board.js';
import { chatPanel, renderChat, unreadTotal } from './chat.js';
import { renderGameOver } from './game-over.js';
import { G, me, updateCountdowns } from './session.js';
import { juryTab, logTab, meTab, playersTab } from './tabs.js';

function buildMatch() {
  const st = G.state, my = me();
  // A dead juror lands on the jury tab.
  if (my && !my.alive && st.game.config.jury.enabled && st.game.status === 'active') G.tab = 'jury';
  const n = G.nodes = {
    banner: h('div'),
    over: h('div'),
    board: h('div', { class: 'board-wrap', id: 'board' }),
    tabs: h('div', { class: 'tabs', role: 'tablist', 'aria-label': 'Game panels' }),
    body: h('div', { class: 'tab-body', id: 'game-panel', role: 'tabpanel', tabindex: '0' }),
    chat: chatPanel(),
    logFilter: h('select', { onchange: (e) => { G.logFilter = e.target.value; renderTab(); } }),
    logList: h('ul', { class: 'log' }),
  };
  const name = st.game.config.lobby_name; // fixed once the game starts
  $('#app').replaceChildren(h('div', { class: 'game' },
    h('div', {}, name ? h('h2', { class: 'lobby-name', dir: 'auto' }, name) : null, n.over, n.banner, n.board),
    h('aside', { class: 'side' }, n.tabs, n.body)));
}

export function renderMatch() {
  if (G.layout !== 'match') {
    G.layout = 'match';
    buildMatch();
  }
  renderBanner();
  renderGameOver();
  renderBoard();
  renderTabs();
  renderTab();
}

function renderBanner() {
  const st = G.state, my = me();
  let banner = null;
  if (!my) {
    banner = h('div', { class: 'banner' }, 'You are watching this game.');
  } else if (st.game.status === 'active' && !my.alive) {
    banner = h('div', { class: 'banner dead' },
      h('b', {}, 'Your tank was destroyed. '),
      st.game.config.jury.enabled
        ? 'You are now a juror: vote each cycle to give a living player +1 AP (see the Jury tab).'
        : 'You are a spectator: you can watch the board and log, and use the public chat.');
  }
  G.nodes.banner.replaceChildren(...(banner ? [banner] : []));
}

const TABS = { me: meTab, players: playersTab, log: logTab, jury: juryTab };

function tabList() {
  const tabs = [['me', 'Me'], ['players', 'Players'], ['log', 'Log'], ['chat', 'Chat']];
  if (G.state.game.config.jury.enabled) tabs.push(['jury', 'Jury']);
  return tabs;
}

export function renderTabs() {
  const tabs = tabList();
  if (!tabs.some(([k]) => k === G.tab)) G.tab = 'me';
  morphChildren(G.nodes.tabs, tabButtons(tabs, G.tab, showTab, unreadTotal(), { prefix: 'game', panelId: () => 'game-panel' }));
  G.nodes.body.setAttribute('aria-labelledby', `game-tab-${G.tab}`);
}

/**
 * Draw the open tab. A state push while it stays open updates it in place, so what has the
 * focus keeps it. The chat and log panels are long-lived nodes, updated by their own code:
 * re-inserting them would blur the message box (and close a phone's keyboard) or the filter.
 */
export function renderTab() {
  const body = G.nodes.body, shown = body.firstElementChild;
  let panel;
  if (G.tab === 'chat') {
    panel = G.nodes.chat;
    if (shown !== panel) body.replaceChildren(panel);
    renderChat();
  } else {
    panel = (TABS[G.tab] || meTab)();
    if (panel === shown) { /* a long-lived panel, already updated */ }
    else if (G.nodes.shownTab === G.tab && shown && !shown.contains(G.nodes.logList)) morphChildren(body, panel);
    else body.replaceChildren(panel);
  }
  G.nodes.shownTab = G.tab;
  updateCountdowns();
}

/** Phones: the tabs sit in a bar at the bottom of the screen, and their panel below the board. */
const phoneMatch = window.matchMedia('(max-width: 899px)');

export function showTab(tab) {
  G.tab = tab;
  renderTabs();
  renderTab();
  // Bring the panel into view, or a tap on the bottom bar would seem to do nothing.
  const panel = G.nodes.body, top = panel.getBoundingClientRect().top;
  if (phoneMatch.matches && (top > innerHeight * 0.6 || top < 0)) {
    const smooth = !window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    panel.scrollIntoView({ block: 'start', behavior: smooth ? 'smooth' : 'auto' });
  }
}

/** Open the DM channel with player `id` in the chat tab. */
export function openDm(id) {
  G.chat = id;
  showTab('chat');
}
