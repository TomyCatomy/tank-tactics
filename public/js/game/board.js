// The SVG board. Tap a tank to open its action sheet, or a free tile next to yours to move.
import { h, sv } from '../dom.js';
import { adjacent, initials, neighbours } from '../format.js';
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

/** An octagon (the other tanks' hull) centred on (cx, cy) with half-width r. */
function octagon(cx, cy, r) {
  const k = r * 0.42;
  return [[-k, -r], [k, -r], [r, -k], [r, k], [k, r], [-k, r], [-r, k], [-r, -k]].map(([dx, dy]) => `${cx + dx},${cy + dy}`).join(' ');
}

/** Corner brackets around a tile: the target lock on a selected tank. */
function brackets(p) {
  const a = 0.05, b = 0.95, l = 0.22, x = p.x, y = p.y;
  return sv('path', {
    class: 'sel-ring',
    d: `M${x + a} ${y + a + l}V${y + a}H${x + a + l}M${x + b - l} ${y + a}H${x + b}V${y + a + l}`
      + `M${x + b} ${y + b - l}V${y + b}H${x + b - l}M${x + a + l} ${y + b}H${x + a}V${y + b - l}`,
  });
}

/** What a tank's button says to a screen reader: the numbers the board only shows as marks. */
const tankLabel = (p, maxHp, isMine) => `${p.name}${isMine ? ' (you)' : ''}, ${p.hp} of ${Math.max(p.hp, maxHp)} HP, `
  + `range ${p.action_range}${p.ap !== undefined ? `, ${p.ap} AP` : ''}, at ${p.x},${p.y}`;

function tankShape(p, { maxHp, isMine, isSelected, live }) {
  const cx = p.x + 0.5, cy = p.y + 0.47;
  if (!p.alive) {
    return sv('g', { class: 'tank dead' }, sv('path', {
      class: 'wreck', d: `M${p.x + 0.28} ${p.y + 0.28}L${p.x + 0.72} ${p.y + 0.72}M${p.x + 0.72} ${p.y + 0.28}L${p.x + 0.28} ${p.y + 0.72}`,
    }));
  }
  // HP pips (at most 10; above that the number shows underneath). Lost HP shows as empty rings.
  const pips = Math.max(p.hp, maxHp), shown = Math.min(pips, 10), step = Math.min(0.13, 0.76 / shown), r = Math.min(0.045, step * 0.36);
  const pipDots = Array.from({ length: shown }, (_, i) => sv('circle', {
    class: i < p.hp ? 'hp-pip' : 'hp-pip empty', cx: cx - ((shown - 1) * step) / 2 + i * step, cy: p.y + 0.86, r,
  }));
  const hull = isMine
    ? sv('rect', { class: 'tank-body', x: cx - 0.23, y: cy - 0.23, width: 0.46, height: 0.46, fill: p.color })
    : sv('polygon', { class: 'tank-body', points: octagon(cx, cy, 0.25), fill: p.color });
  const label = `R${p.action_range}${p.ap !== undefined ? `·⚡${p.ap}` : ''}`;
  const g = sv('g', live ? { class: isMine ? 'tank me' : 'tank', role: 'button', tabindex: 0, 'data-key': `tank-${p.id}`, 'aria-label': tankLabel(p, maxHp, isMine) } : { class: 'tank' },
    sv('title', {}, tankLabel(p, maxHp, isMine)),
    isMine ? sv('rect', { class: 'me-ring', x: cx - 0.31, y: cy - 0.31, width: 0.62, height: 0.62 }) : null,
    hull,
    sv('text', { class: 'tank-label', x: cx, y: cy + 0.1, 'text-anchor': 'middle' }, initials(p.name)),
    pipDots,
    p.hp > 10 ? sv('text', { class: 'ap-tag hp-tag', x: cx, y: p.y + 0.99, 'text-anchor': 'middle' }, `${p.hp}♥`) : null,
    sv('text', { class: 'ap-tag', x: cx, y: p.y + 0.12, 'text-anchor': 'middle' }, label),
    isSelected ? brackets(p) : null);
  if (live) g.addEventListener('keydown', (e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); selectPlayer(p); } });
  return g;
}

export function renderBoard() {
  const st = G.state, config = st.game.config, { size: N, players } = boardModel(), my = me();
  const live = !G.replay?.frame;
  const onBoard = players.filter((p) => blocksTile(p, config));
  const sel = live ? (byId(G.selected) || (my?.alive ? my : null)) : null;

  const svg = sv('svg', { class: 'board', id: 'board', viewBox: `-0.6 -0.6 ${N + 0.7} ${N + 0.7}`, role: 'group', 'aria-label': `Board, ${N} by ${N}` });
  const tiles = sv('g', { class: 'tiles' }), hl = sv('g', { class: 'hl' }), tanks = sv('g', { class: 'tanks' }), hits = sv('g', { class: 'hits' });

  for (let y = 0; y < N; y++) {
    for (let x = 0; x < N; x++) {
      tiles.append(sv('rect', { class: (x + y) % 2 ? 'tile alt' : 'tile', x: x + 0.02, y: y + 0.02, width: 0.96, height: 0.96 }));
    }
  }
  for (let i = 0; i < N; i++) {
    tiles.append(sv('text', { class: 'coord', x: i + 0.5, y: -0.18, 'text-anchor': 'middle' }, i),
      sv('text', { class: 'coord', x: -0.3, y: i + 0.6, 'text-anchor': 'middle' }, i));
  }

  // Range highlight of the selected tank; move targets for my own tank.
  if (sel?.alive) {
    // Range is straight-line distance, so the reach is a disc of tiles: one strip per row.
    const r = sel.action_range, mine = sel.id === my?.id;
    for (let y = Math.max(0, sel.y - r); y <= Math.min(N - 1, sel.y + r); y++) {
      const reach = Math.floor(Math.sqrt(r * r - (y - sel.y) ** 2));
      const x0 = Math.max(0, sel.x - reach), x1 = Math.min(N - 1, sel.x + reach);
      hl.append(sv('rect', { class: mine ? 'range' : 'range other', x: x0, y, width: x1 - x0 + 1, height: 1 }));
    }
    if (mine && st.game.status === 'active') {
      for (const { x, y } of freeNeighbours(sel, players, N, config)) {
        const target = sv('rect', {
          class: 'move-target', x: x + 0.06, y: y + 0.06, width: 0.88, height: 0.88,
          role: 'button', tabindex: 0, 'data-key': `move-${x}-${y}`, 'aria-label': `Move to ${x},${y} for 1 AP`,
        });
        target.addEventListener('keydown', (e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); openMoveSheet(x, y); } });
        hl.append(target);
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
  svg.append(tiles, hl, tanks, hits);

  const swatch = (cls) => h('i', { class: cls, 'aria-hidden': 'true' });
  const legend = h('div', { class: 'board-legend' },
    h('span', {}, swatch('key-range'), 'Your range'),
    h('span', {}, swatch('key-move'), 'Tap to move (1 AP)'),
    h('span', {}, swatch('key-other'), 'Selected tank’s range'),
    h('span', { class: 'key-marks' }, 'R range · ⚡ AP · pips HP'));
  // Keep the keyboard focus on the same tank or tile across redraws.
  const focused = G.nodes.board.contains(document.activeElement) ? document.activeElement.dataset?.key : null;
  G.nodes.board.replaceChildren(svg, legend);
  if (focused) svg.querySelector(`[data-key="${CSS.escape(focused)}"]`)?.focus();
}
