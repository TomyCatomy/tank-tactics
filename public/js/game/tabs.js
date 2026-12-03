// The match screen's tabs (chat lives in chat.js).
import { dot, h, nameEl } from '../dom.js';
import { countBy, fmtTime, inRange, initials, isolate } from '../format.js';
import { freeNeighbours, selectPlayer } from './board.js';
import { describe, involves } from './events.js';
import { renderTab } from './match.js';
import { openRejoinSheet } from './rejoin.js';
import { G, me, postAndRefresh } from './session.js';
import { blockers, doAction } from './sheets.js';

const scheduleSummary = () => G.state.game.schedule?.effective_summary;
const voteTally = () => countBy(G.state.jury?.votes || [], (v) => v.candidate_id);

function notificationsButton() {
  if (!('Notification' in window) || Notification.permission !== 'default') return null;
  const ask = async () => { try { await Notification.requestPermission(); } catch { } renderTab(); };
  return h('div', { class: 'shrink' }, h('button', { class: 'small ghost', onclick: ask }, 'Enable notifications'));
}

/** When the AP countdown started: the last AP tick, or the start of the game. */
function lastTickAt(st) {
  for (let i = st.log.length - 1; i >= 0; i--) if (st.log[i].event_type === 'ap_tick') return st.log[i].ts;
  return st.game.started_at;
}

export function meTab() {
  const st = G.state, my = me(), c = st.game.config, active = st.game.status === 'active';
  if (!my) return h('p', { class: 'muted' }, 'Spectating.');
  const targets = st.players.filter((p) => p.alive && p.id !== my.id && inRange(my, p, my.action_range)).length;
  const canMove = freeNeighbours(my, st.players, st.game.board_size, c).length > 0;
  const upgradeCost = my.upgrade_cost, maxRange = c.actions.max_range;
  const capped = maxRange !== null && my.action_range >= maxRange;
  const noTargets = targets ? null : 'No tanks in range';
  // Each action says how to do it and, when it can't be done right now, why not (and looks disabled).
  const item = (label, cost, how, blocker, btn = null) => h('li', { class: blocker ? 'off' : null },
    h('div', { class: 'act-text' }, h('div', { class: 'act-name' }, label),
      h('div', { class: 'why' }, how, how && blocker ? ' · ' : '', blocker ? h('span', { class: 'why-not' }, blocker) : null)),
    h('div', { class: 'row shrink' }, h('span', { class: 'cost' }, cost), btn));
  const stat = (value, label, cls = '') => h('div', { class: `stat ${cls}` }, h('b', {}, value), h('span', {}, label));
  const next = st.game.next_ap_tick_at, from = lastTickAt(st);

  return h('div', { class: 'me-tab' },
    h('div', { class: 'row who-row' },
      h('h2', { class: 'who-name' }, dot(my.color), ' ', nameEl(my.name)),
      notificationsButton()),
    h('div', { class: 'stats' }, stat(my.hp, 'HP', 'stat-hp'), stat(my.ap, 'AP', 'stat-ap'), stat(my.action_range, 'Range', 'stat-range')),
    active && my.alive ? h('div', { class: 'next-ap' },
      h('p', {}, 'Next AP in ', h('b', { 'data-until': next }, '…'),
        st.game.ends_at ? [' · game ends in ', h('b', { 'data-until': st.game.ends_at }, '…')] : null),
      next && from ? h('div', {
        class: 'ap-bar', role: 'progressbar', 'aria-label': 'Time until the next AP',
        'aria-valuemin': 0, 'aria-valuemax': 100, 'data-from': from, 'data-to': next,
      }, h('i')) : null) : null,
    scheduleSummary() ? h('p', { class: 'muted small sched-line' }, 'AP schedule: ', scheduleSummary()) : null,
    active && my.alive ? [h('h3', { class: 'sub' }, 'Actions'), h('ul', { class: 'actions-list' },
      item('Move', '1 AP', 'Tap a highlighted tile next to your tank', blockers({ cost: 1 }) || (canMove ? null : 'No free adjacent tiles')),
      item('Shoot', '1 AP', targets ? `${targets} tank(s) in range: tap one` : 'Tap a tank in range', blockers({ cost: 1 }) || noTargets),
      item('Give AP', 'AP given', 'Tap a tank in range', blockers({ cost: 1 }) || noTargets),
      item('Give HP', 'HP given', 'Tap a tank in range', !c.actions.allow_give_hp ? 'Disabled in this game'
        : blockers() || (my.hp <= 1 ? 'You must keep at least 1 HP' : noTargets)),
      item('Upgrade range', `${upgradeCost} AP`, capped ? '' : `Range ${my.action_range} → ${my.action_range + 1}`,
        capped ? `At max range (${maxRange})` : blockers({ cost: upgradeCost }),
        h('button', { class: 'small primary', disabled: capped || !!blockers({ cost: upgradeCost }), onclick: () => doAction({ type: 'upgrade' }) }, 'Upgrade')))]
      : null,
    h('p', { class: 'muted small me-help' },
      'AP builds up over time; there are no turns. Spend it whenever you like. ',
      c.fog_of_war === 'alliance' ? 'Fog of war is on: only you can see your AP, and gifts are private.' : 'Everything, including AP and gifts, is public.'),
    h('button', { class: 'small', type: 'button', onclick: openRejoinSheet }, 'Your rejoin link'));
}

/** A player's colour with their tank's letters on it, as on the board. */
const swatch = (p) => h('span', { class: p.alive ? 'sw' : 'sw dead', style: { background: p.color }, 'aria-hidden': 'true' }, initials(p.name));

export function playersTab() {
  const my = me(), votes = voteTally();
  const note = (text) => h('span', { class: 'muted small' }, text);
  // Sorted by alive then name; never by AP (it may be hidden).
  const list = [...G.state.players].sort((a, b) => (b.alive - a.alive) || a.name.localeCompare(b.name));
  return h('ul', { class: 'plist' }, list.map((p) => h('li', {
    class: p.alive ? 'clickable' : 'dead', // living tanks open their action sheet
    tabindex: p.alive ? 0 : null,
    onclick: () => { if (p.alive) selectPlayer(p); },
    onkeydown: (e) => { if (p.alive && (e.key === 'Enter' || e.key === ' ')) { e.preventDefault(); selectPlayer(p); } },
  },
    swatch(p),
    h('span', { class: 'pname' }, nameEl(p.name), p.id === my?.id ? ' (you)' : '',
      p.is_host ? note(' · host') : null,
      p.is_juror ? note(' · juror') : null,
      !p.alive && !p.is_juror ? note(' · destroyed') : null),
    h('span', { class: 'pstats' }, p.alive ? `${p.hp} HP · R${p.action_range}` : '',
      p.ap !== undefined && p.alive ? ` · ⚡${p.ap}` : '',
      votes[p.id] ? ` · ${votes[p.id]} vote(s)` : ''))));
}

const VISIBILITY_NOTE = { actor_only: 'only you can see this', participants: 'only you and the other player can see this' };

export function logTab() {
  const st = G.state, sel = G.nodes.logFilter;
  sel.replaceChildren(h('option', { value: '' }, 'All players'),
    ...st.players.map((p) => h('option', { value: p.id, selected: G.logFilter === p.id }, isolate(p.name))));
  const entries = st.log.filter((e) => !G.logFilter || involves(e, G.logFilter)).reverse().slice(0, 500);
  const cls = (e) => (e.event_type === 'kill' || e.event_type === 'game_over' ? 'kill' : e.event_type === 'ap_tick' ? 'tick' : '');
  G.nodes.logList.replaceChildren(...entries.map((e) => h('li', { class: cls(e) },
    h('time', {}, fmtTime(e.ts)),
    h('div', {}, describe(e),
      e.visibility !== 'public' ? h('div', { class: 'private' }, VISIBILITY_NOTE[e.visibility] || VISIBILITY_NOTE.participants) : null))));
  return h('div', { class: 'stack' }, sel, G.nodes.logList);
}

export function juryTab() {
  const st = G.state, my = me(), jury = st.jury, rules = st.game.config.jury;
  if (!jury) return h('p', {}, 'The jury is not enabled in this game.');
  const tally = voteTally();
  const myVote = jury.votes.find((v) => v.juror_id === my?.id)?.candidate_id;
  const isJuror = my?.is_juror && st.game.status === 'active';
  const voteButton = (p) => h('button', {
    class: myVote === p.id ? 'small primary' : 'small',
    onclick: () => postAndRefresh('vote', { candidate_id: p.id }),
  }, myVote === p.id ? 'Voted ✓' : 'Vote');
  return h('div', { class: 'stack' },
    h('p', {}, 'Each cycle, every juror (destroyed player) may vote for one living player. The most-voted player gets +1 AP',
      rules.tie_rule === 'all' ? ' (ties: everyone tied gets it).' : ' (ties: one random tied player gets it).'),
    st.game.status === 'active' ? h('p', {}, 'This cycle closes in ', h('b', { 'data-until': jury.closes_at }, '…'), '.') : null,
    scheduleSummary() ? h('p', { class: 'muted small' }, 'Cycles close on the AP schedule, right after each AP tick: ', scheduleSummary(), '.') : null,
    !rules.votes_public ? h('p', { class: 'muted small' }, 'Votes are secret in this game: you only see your own.') : null,
    h('ul', { class: 'plist' }, st.players.filter((p) => p.alive).map((p) => h('li', {},
      swatch(p),
      h('span', { class: 'pname' }, nameEl(p.name), p.id === my?.id ? ' (you)' : ''),
      h('span', { class: 'pstats' }, tally[p.id] ? `${tally[p.id]} vote(s)` : ''),
      isJuror ? voteButton(p) : null))),
    h('p', { class: 'muted small' }, isJuror ? 'You can change your vote until the cycle closes.' : my?.alive ? 'You can vote once your tank is destroyed.' : ''));
}
