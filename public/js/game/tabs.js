// The match screen's tabs (chat lives in chat.js).
import { dot, h, nameEl, tankChip } from '../dom.js';
import { countBy, fmtTime, inRange, isolate } from '../format.js';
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
  return h('button', { class: 'small shrink', onclick: ask }, 'Enable notifications');
}

/** When the last AP arrived (or the game started): where the progress bar towards the next one starts. */
function lastTickAt() {
  const st = G.state, ticks = st.log.filter((e) => e.event_type === 'ap_tick');
  return ticks.length ? ticks[ticks.length - 1].ts : st.game.started_at;
}

/** "Next AP in …" with a progress bar (updateCountdowns moves it) and the schedule under it. */
function nextAp() {
  const g = G.state.game, from = lastTickAt(), to = g.next_ap_tick_at;
  return h('div', { class: 'next-ap' },
    h('p', { class: 'next-ap-line' }, 'Next AP in ', h('b', { 'data-until': to }, '…'),
      g.ends_at ? [' · game ends in ', h('b', { 'data-until': g.ends_at }, '…')] : null),
    to && from && to > from ? h('div', {
      class: 'ap-bar', role: 'progressbar', 'aria-label': 'Time until the next AP', 'aria-valuemin': 0, 'aria-valuemax': 100,
      'data-from': from, 'data-to': to,
    }, h('i')) : null);
}

/** One row of the actions list: what it is, how to do it, why it can't be done now (if so) and its cost. */
const actionItem = (label, cost, how, why, btn = null) => h('li', { class: why ? 'act off' : 'act', 'aria-disabled': why ? 'true' : null },
  h('div', { class: 'act-text' }, h('div', { class: 'act-name' }, label),
    h('div', { class: 'why' }, how, how && why ? ' · ' : '', why ? h('span', { class: 'why-not' }, why) : null)),
  h('div', { class: 'act-cost' }, h('span', { class: 'cost' }, cost), btn));

export function meTab() {
  const st = G.state, my = me(), c = st.game.config, active = st.game.status === 'active';
  if (!my) return h('p', {}, 'Spectating.');
  const targets = st.players.filter((p) => p.alive && p.id !== my.id && inRange(my, p, my.action_range)).length;
  const canMove = freeNeighbours(my, st.players, st.game.board_size, c).length > 0;
  const upgradeCost = my.upgrade_cost, maxRange = c.actions.max_range;
  const capped = maxRange !== null && my.action_range >= maxRange;
  const upgradeWhy = capped ? `At max range (${maxRange})` : blockers({ cost: upgradeCost });
  const stat = (value, label) => h('div', { class: 'stat' }, h('b', {}, value), h('span', {}, label));
  const inRangeHow = 'Tap a tank in range';

  return h('div', { class: 'me' },
    h('div', { class: 'who' },
      h('h2', {}, dot(my.color), nameEl(my.name)),
      notificationsButton()),
    h('div', { class: 'stats' }, stat(my.hp, 'HP'), stat(my.ap, 'AP'), stat(my.action_range, 'Range')),
    active && my.alive ? nextAp() : null,
    scheduleSummary() ? h('p', { class: 'muted small sched-line' }, 'AP schedule: ', scheduleSummary()) : null,
    active && my.alive ? [h('h3', { class: 'sub' }, 'Actions'), h('ul', { class: 'actions-list' },
      actionItem('Move', '1 AP', 'Tap a highlighted tile next to your tank',
        blockers({ cost: 1 }) || (canMove ? null : 'No free adjacent tiles')),
      actionItem('Shoot', '1 AP', targets ? `${inRangeHow} (${targets} in range)` : inRangeHow,
        blockers({ cost: 1 }) || (targets ? null : 'No tanks in range')),
      actionItem('Give AP', 'AP given', inRangeHow, blockers({ cost: 1 })),
      actionItem('Give HP', 'HP given', inRangeHow, !c.actions.allow_give_hp ? 'Disabled in this game'
        : blockers() || (my.hp <= 1 ? 'You must keep at least 1 HP' : null)),
      actionItem('Upgrade range', `${upgradeCost} AP`, `Range ${my.action_range} → ${my.action_range + 1}`, upgradeWhy,
        h('button', { class: 'small primary', disabled: !!upgradeWhy, onclick: () => doAction({ type: 'upgrade' }) }, 'Upgrade')))]
      : null,
    h('p', { class: 'muted small help' },
      'AP builds up over time; there are no turns. Spend it whenever you like. ',
      c.fog_of_war === 'alliance' ? 'Fog of war is on: only you can see your AP, and gifts are private.' : 'Everything, including AP and gifts, is public.'),
    h('button', { class: 'small', type: 'button', onclick: openRejoinSheet }, 'Your rejoin link'));
}

export function playersTab() {
  const my = me(), votes = voteTally();
  const note = (text) => h('span', { class: 'muted small' }, text);
  // A row outlives the state it was drawn from (renderTab morphs it), so it looks its player up.
  const open = (id) => { const p = G.state.players.find((q) => q.id === id); if (p?.alive) selectPlayer(p); return !!p?.alive; };
  // Sorted by alive then name; never by AP (it may be hidden).
  const list = [...G.state.players].sort((a, b) => (b.alive - a.alive) || a.name.localeCompare(b.name));
  return h('ul', { class: 'plist' }, list.map((p) => h('li', {
    class: p.alive ? 'clickable' : 'dead', // living tanks open their action sheet
    'data-key': `player-${p.id}`,
    onclick: () => open(p.id),
    tabindex: p.alive ? '0' : null,
    'aria-haspopup': p.alive ? 'dialog' : null,
    onkeydown: (e) => { if ((e.key === 'Enter' || e.key === ' ') && open(p.id)) e.preventDefault(); },
  },
    tankChip(p),
    h('span', { class: 'pname' }, nameEl(p.name), p.id === my?.id ? ' (you)' : '',
      p.is_host ? note(' · host') : null,
      p.is_juror ? note(' · juror') : null,
      !p.alive && !p.is_juror ? note(' · destroyed') : null),
    h('span', { class: 'pstats' }, p.alive ? `♥${p.hp} · R${p.action_range}` : '',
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
  // One long-lived panel, so a state push doesn't take the focus off the filter.
  G.nodes.logPanel ||= h('div', { class: 'stack' }, sel, G.nodes.logList);
  return G.nodes.logPanel;
}

export function juryTab() {
  const st = G.state, my = me(), jury = st.jury, rules = st.game.config.jury;
  if (!jury) return h('p', {}, 'The jury is not enabled in this game.');
  const tally = voteTally();
  const myVote = jury.votes.find((v) => v.juror_id === my?.id)?.candidate_id;
  const isJuror = my?.is_juror && st.game.status === 'active';
  const voteButton = (p) => h('button', {
    class: myVote === p.id ? 'small primary' : 'small', 'data-key': `vote-${p.id}`,
    onclick: () => postAndRefresh('vote', { candidate_id: p.id }),
  }, myVote === p.id ? 'Voted ✓' : 'Vote');
  return h('div', { class: 'stack' },
    h('p', {}, 'Each cycle, every juror (destroyed player) may vote for one living player. The most-voted player gets +1 AP',
      rules.tie_rule === 'all' ? ' (ties: everyone tied gets it).' : ' (ties: one random tied player gets it).'),
    st.game.status === 'active' ? h('p', {}, 'This cycle closes in ', h('b', { 'data-until': jury.closes_at }, '…'), '.') : null,
    scheduleSummary() ? h('p', { class: 'muted small' }, 'Cycles close on the AP schedule, right after each AP tick: ', scheduleSummary(), '.') : null,
    !rules.votes_public ? h('p', { class: 'muted small' }, 'Votes are secret in this game: you only see your own.') : null,
    h('ul', { class: 'plist' }, st.players.filter((p) => p.alive).map((p) => h('li', { 'data-key': `candidate-${p.id}` },
      tankChip(p),
      h('span', { class: 'pname' }, nameEl(p.name), p.id === my?.id ? ' (you)' : ''),
      h('span', { class: 'pstats' }, tally[p.id] ? `${tally[p.id]} vote(s)` : ''),
      isJuror ? voteButton(p) : null))),
    h('p', { class: 'muted small' }, isJuror ? 'You can change your vote until the cycle closes.' : my?.alive ? 'You can vote once your tank is destroyed.' : ''));
}
