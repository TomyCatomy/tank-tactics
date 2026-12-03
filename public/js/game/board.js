// The SVG board. Tap a tank to open its action sheet, or a free tile next to yours to move.
import { h, sv } from '../dom.js';
import { adjacent, initials, inkOn, isolate, neighbours } from '../format.js';
import { G, byId, me } from './session.js';
import { openMoveSheet, openSelfSheet, openTargetSheet } from './sheets.js';

/** Whether tank `p` takes up its tile (a wreck only does if the game says so). */
export const blocksTile = (p, config) => p.x >= 0 && (p.alive || config.board.wreckage_blocks_tile);

/** The tiles next to `p` that it could move onto. */
export function freeNeighbours(p, players, size, config) {
  return neighbours(p, size).filter(({ x, y }) => !players.some((q) => q.x === x && q.y === y && blocksTile(q, config)));
}

/** Select a living tank on the board and open its action sheet. */
export function selectPlayer(p) {
  G.selected = p.id;
  renderBoard();
  if (p.id === me()?.id) openSelfSheet(); else openTargetSheet(p.id);
}

function onTileTap(x, y) {
  const st = G.state, my = me();
  const tank = st.players.find((p) => p.alive && p.x === x && p.y === y);
  if (tank) return selectPlayer(tank);
  const free = !st.players.some((p) => p.x === x && p.y === y && blocksTile(p, st.game.config));
  if (my?.alive && st.game.status === 'active' && free && adjacent(my, { x, y })) return openMoveSheet(x, y);
  G.selected = null;
  renderBoard();
}

/** Live state, or a replay frame while the replay slider is away from the end. */
const boardModel = () => G.replay?.frame || { size: G.state.game.board_size, players: G.state.players };

const MASK_ID = 'tt-tile-mask';

/** Keyboard use of the board: Enter or Space on a tank or a move tile does what a tap does. */
const pressable = (key, label, onPress) => ({
  role: 'button', tabindex: '0', 'aria-label': label, 'data-k': key,
  onkeydown: (e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); onPress(); } },
});

function tankShape(p, { maxHp, isMine, isSelected, live }) {
  const cx = p.x + 0.5;
  if (!p.alive) {
    return sv('g', { class: 'tank dead' },
      sv('rect', { class: 'wreck-body', x: p.x + 0.2, y: p.y + 0.24, width: 0.6, height: 0.46, rx: 0.12 }),
      sv('path', {
        class: 'wreck', d: `M${p.x + 0.34} ${p.y + 0.34}L${p.x + 0.66} ${p.y + 0.6}M${p.x + 0.66} ${p.y + 0.34}L${p.x + 0.34} ${p.y + 0.6}`,
      }));
  }
  // HP pips (at most 10; above that the number shows underneath). Lost HP shows as empty pips.
  const pips = Math.max(p.hp, maxHp), shown = Math.min(pips, 10), step = Math.min(0.13, 0.72 / shown), r = Math.min(0.045, step * 0.38);
  const pipDots = Array.from({ length: shown }, (_, i) => sv('circle', {
    class: i < p.hp ? 'hp-pip' : 'hp-pip empty', cx: cx - ((shown - 1) * step) / 2 + i * step, cy: p.y + 0.83, r,
  }));
  const tagText = `R${p.action_range}${p.ap !== undefined ? ` ⚡${p.ap}` : ''}`, tagW = 0.12 + tagText.length * 0.085;
  const name = isolate(p.name), apText = p.ap !== undefined ? `, ${p.ap} AP` : '';
  const label = `${name}${isMine ? ' (you)' : ''}, ${p.hp} of ${maxHp} HP, range ${p.action_range}${apText}, at ${p.x},${p.y}`;
  const body = sv('g', { class: 'tank-body' },
    isMine ? sv('rect', { class: 'me-ring', x: p.x + 0.09, y: p.y + 0.16, width: 0.82, height: 0.62, rx: 0.2 }) : null,
    sv('rect', { class: 'tank-shadow', x: p.x + 0.2, y: p.y + 0.27, width: 0.64, height: 0.46, rx: 0.13 }),
    sv('rect', { class: 'tank-hull', x: p.x + 0.17, y: p.y + 0.23, width: 0.64, height: 0.46, rx: 0.13, fill: p.color }),
    sv('text', { class: 'tank-label', x: cx - 0.01, y: p.y + 0.56, 'text-anchor': 'middle', fill: inkOn(p.color) }, initials(p.name)));
  return sv('g', {
    class: `tank${isMine ? ' me' : ''}${isSelected ? ' selected' : ''}`,
    ...(live ? pressable(`t${p.id}`, label, () => onTileTap(p.x, p.y)) : {}),
  },
  sv('title', {}, `${name}: ${p.hp} HP, range ${p.action_range}${apText}`),
  isSelected ? sv('rect', { class: 'sel-ring', x: p.x + 0.04, y: p.y + 0.04, width: 0.92, height: 0.92, rx: 0.18 }) : null,
  body,
  pipDots,
  p.hp > 10 ? sv('text', { class: 'hp-count', x: cx, y: p.y + 0.99, 'text-anchor': 'middle' }, `${p.hp}♥`) : null,
  sv('g', { class: 'tag' },
    sv('rect', { x: cx - tagW / 2, y: p.y + 0.01, width: tagW, height: 0.19, rx: 0.06 }),
    sv('text', { x: cx, y: p.y + 0.155, 'text-anchor': 'middle' }, tagText)));
}

export function renderBoard() {
  const st = G.state, config = st.game.config, { size: N, players } = boardModel(), my = me();
  const live = !G.replay?.frame;
  const onBoard = players.filter((p) => blocksTile(p, config));
  const sel = live ? (byId(G.selected) || (my?.alive ? my : null)) : null;
  const focused = G.nodes.board.contains(document.activeElement) ? document.activeElement.dataset?.k : null;

  const svg = sv('svg', { class: 'board', viewBox: `-0.6 -0.6 ${N + 0.7} ${N + 0.7}`, role: 'group', 'aria-label': `Board ${N} by ${N}` });
  const tiles = sv('g', { class: 'tiles' }), hl = sv('g', { class: 'hl' }), tanks = sv('g', { class: 'tanks' }), hits = sv('g', { class: 'hits' });
  // The range area is drawn through a mask of the tiles, so it tints them and leaves the gaps between them.
  const mask = sv('mask', { id: MASK_ID, maskUnits: 'userSpaceOnUse', x: 0, y: 0, width: N, height: N });
  const area = sv('g', { class: 'range-area', mask: `url(#${MASK_ID})` });

  for (let y = 0; y < N; y++) {
    for (let x = 0; x < N; x++) {
      const tile = { x: x + 0.04, y: y + 0.04, width: 0.92, height: 0.92, rx: 0.16 };
      tiles.append(sv('rect', { class: (x + y) % 2 ? 'tile alt' : 'tile', ...tile }));
      mask.append(sv('rect', { ...tile, fill: '#fff' }));
    }
  }
  for (let i = 0; i < N; i++) {
    tiles.append(sv('text', { class: 'coord', x: i + 0.5, y: -0.18, 'text-anchor': 'middle' }, i),
      sv('text', { class: 'coord', x: -0.3, y: i + 0.6, 'text-anchor': 'middle' }, i));
  }
  hl.append(area);

  // Range highlight of the selected tank; move targets for my own tank.
  if (sel?.alive) {
    // Range is straight-line distance, so the reach is a disc of tiles: one strip per row.
    const r = sel.action_range, mine = sel.id === my?.id;
    for (let y = Math.max(0, sel.y - r); y <= Math.min(N - 1, sel.y + r); y++) {
      const reach = Math.floor(Math.sqrt(r * r - (y - sel.y) ** 2));
      const x0 = Math.max(0, sel.x - reach), x1 = Math.min(N - 1, sel.x + reach);
      area.append(sv('rect', { class: mine ? 'range' : 'range other', x: x0, y, width: x1 - x0 + 1, height: 1 }));
    }
    if (mine && st.game.status === 'active') {
      for (const { x, y } of freeNeighbours(sel, players, N, config)) {
        hl.append(sv('rect', {
          class: 'move-target', x: x + 0.08, y: y + 0.08, width: 0.84, height: 0.84, rx: 0.16,
          ...pressable(`m${x},${y}`, `Move to ${x},${y} for 1 AP`, () => openMoveSheet(x, y)),
        }));
      }
    }
  }

  for (const p of onBoard) {
    tanks.append(tankShape(p, {
      maxHp: config.start.hp,
      isMine: live && p.id === my?.id,
      isSelected: live && sel && p.id === sel.id && p.id !== my?.id,
      live,
    }));
  }

  // One transparent hit target for the whole board: simple, touch friendly, no hover needed.
  if (live) {
    hits.append(sv('rect', { class: 'tile-hit', x: 0, y: 0, width: N, height: N }));
    svg.addEventListener('click', (ev) => {
      const pt = svg.createSVGPoint();
      pt.x = ev.clientX; pt.y = ev.clientY;
      const loc = pt.matrixTransform(svg.getScreenCTM().inverse());
      const x = Math.floor(loc.x), y = Math.floor(loc.y);
      if (x >= 0 && y >= 0 && x < N && y < N) onTileTap(x, y);
    });
  }
  svg.append(sv('defs', {}, mask), tiles, hl, tanks, hits);

  const key = (cls, text) => h('span', {}, h('i', { class: cls }), text);
  const legend = h('div', { class: 'board-legend' },
    key('k-range', 'Your range'),
    key('k-move', 'Tap to move (1 AP)'),
    key('k-other', 'Selected tank’s range'),
    h('span', { class: 'key-tags' }, 'R range · ⚡ AP · pips HP'));
  G.nodes.board.replaceChildren(svg, legend);
  if (focused) svg.querySelector(`[data-k="${focused}"]`)?.focus({ preventScroll: true });
}
