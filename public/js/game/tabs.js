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
  return h('button', { class: 'small shrink', onclick: ask }, 'Enable notifications');
}

/** "Next AP in 9s", and a bar of how much of the wait has gone by (session.js keeps both ticking). */
function nextAp(game) {
  const from = game.last_ap_tick_at ?? game.started_at, to = game.next_ap_tick_at;
  return h('div', { class: 'next-ap' },
    h('p', {}, 'Next AP in ', h('b', { class: 'until', 'data-until': to }, '…'),
      game.ends_at ? [' · game ends in ', h('b', { 'data-until': game.ends_at }, '…')] : null),
    to && from ? h('div', {
      class: 'bar', role: 'progressbar', 'aria-label': 'Time until the next AP', 'aria-valuemin': 0, 'aria-valuemax': 100,
      'data-progress-from': from, 'data-progress-to': to,
    }, h('i')) : null);
}

export function meTab() {
  const st = G.state, my = me(), c = st.game.config, active = st.game.status === 'active';
  if (!my) return h('p', { class: 'empty-note' }, 'Spectating: you can watch the board, the players and the log.');
  const targets = st.players.filter((p) => p.alive && p.id !== my.id && inRange(my, p, my.action_range)).length;
  const canMove = freeNeighbours(my, st.players, st.game.board_size, c).length > 0;
  const upgradeCost = my.upgrade_cost, maxRange = c.actions.max_range;
  const capped = maxRange !== null && my.action_range >= maxRange;
  // An action you can't take right now is greyed out and says why, after how you'd do it.
  const item = (label, cost, how, why, btn = null) => h('li', { class: why ? 'act off' : 'act', 'aria-disabled': why ? 'true' : null },
    h('div', { class: 'act-text' }, h('div', { class: 'an' }, label), h('div', { class: 'why' }, why ? [how, how ? ' · ' : '', h('span', { class: 'blocker' }, why)] : how)),
    h('div', { class: 'act-side' }, h('span', { class: 'cost' }, cost), btn));
  const stat = (value, label, cls) => h('div', { class: `stat ${cls}` }, h('b', {}, value), h('span', {}, label));
  const hpWhy = !c.actions.allow_give_hp ? 'Disabled in this game.' : blockers() || (my.hp <= 1 ? 'You must keep at least 1 HP.' : null);
  const upgradeWhy = capped ? `At max range (${maxRange}).` : blockers({ cost: upgradeCost });

  return h('div', { class: 'me-tab' },
    h('div', { class: 'who' }, dot(my.color), h('h2', {}, nameEl(my.name)), notificationsButton()),
    h('div', { class: 'stats' }, stat(my.hp, 'HP', 'hp'), stat(my.ap, 'AP', 'ap'), stat(my.action_range, 'Range', 'rng')),
    active && my.alive ? nextAp(st.game) : null,
    scheduleSummary() ? h('p', { class: 'muted small sched-line' }, 'AP schedule: ', scheduleSummary()) : null,
    active && my.alive ? [h('h3', { class: 'sub' }, 'Actions'), h('ul', { class: 'actions-list' },
      item('Move', '1 AP', canMove ? 'Tap a highlighted tile next to your tank.' : 'No free adjacent tiles.', blockers({ cost: 1 })),
      item('Shoot', '1 AP', targets ? `${targets} tank(s) in range: tap one.` : 'No tanks in range.', blockers({ cost: 1 })),
      item('Give AP', 'the AP given', 'Tap a tank in range.', blockers({ cost: 1 })),
      item('Give HP', 'the HP given', hpWhy && !c.actions.allow_give_hp ? '' : 'Tap a tank in range.', hpWhy),
      item('Upgrade range', `${upgradeCost} AP`, capped ? '' : `Range ${my.action_range} → ${my.action_range + 1}`, upgradeWhy,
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
  // Sorted by alive then name; never by AP (it may be hidden).
  const list = [...G.state.players].sort((a, b) => (b.alive - a.alive) || a.name.localeCompare(b.name));
  return h('ul', { class: 'plist' }, list.map((p) => h('li', {
    class: p.alive ? 'clickable' : 'dead', // living tanks open their action sheet
    onclick: () => { if (p.alive) selectPlayer(p); },
  },
    dot(p.color, initials(p.name)),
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
      dot(p.color, initials(p.name)),
      h('span', { class: 'pname' }, nameEl(p.name), p.id === my?.id ? ' (you)' : ''),
      h('span', { class: 'pstats' }, tally[p.id] ? `${tally[p.id]} vote(s)` : ''),
      isJuror ? voteButton(p) : null))),
    h('p', { class: 'muted small' }, isJuror ? 'You can change your vote until the cycle closes.' : my?.alive ? 'You can vote once your tank is destroyed.' : ''));
}
