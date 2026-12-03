// Formatting and small pure helpers.

/** "2d 3h", "4h 10m", "5m 2s" or "9s". */
export function fmtDur(sec) {
  sec = Math.max(0, Math.floor(sec));
  const d = Math.floor(sec / 86400), hh = Math.floor((sec % 86400) / 3600);
  const m = Math.floor((sec % 3600) / 60), s = sec % 60;
  if (d) return `${d}d ${hh}h`;
  if (hh) return `${hh}h ${m}m`;
  if (m) return `${m}m ${s}s`;
  return `${s}s`;
}

/** Time of day, with the date in front unless it's today. `ts` is epoch seconds. */
export function fmtTime(ts) {
  const d = new Date(ts * 1000);
  const time = d.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
  if (new Date().toDateString() === d.toDateString()) return time;
  return `${d.toLocaleDateString([], { month: 'short', day: 'numeric' })} ${time}`;
}

export const pad2 = (n) => String(n).padStart(2, '0');

/** 1st, 2nd, 3rd, 4th, 11th, 21st, ... */
export const dayOrdinal = (d) => `${d}${(d % 100 >= 11 && d % 100 <= 13) ? 'th' : ({ 1: 'st', 2: 'nd', 3: 'rd' }[d % 10] || 'th')}`;

/**
 * A player-chosen name, isolated from the text around it (Unicode FSI…PDI), so a right-to-left name
 * such as Hebrew keeps its own direction and doesn't reorder the punctuation and numbers beside it.
 */
export const isolate = (name) => `⁨${name}⁩`;

/** The text colour (dark ink or white) that reads best on background `hex` (#rgb or #rrggbb). */
export function inkOn(hex) {
  const m = /^#?([0-9a-f]{3}|[0-9a-f]{6})$/i.exec(hex || '');
  if (!m) return '#1b1b1b';
  const v = m[1].length === 3 ? [...m[1]].map((c) => c + c) : m[1].match(/../g);
  const lin = v.map((c) => { const x = parseInt(c, 16) / 255; return x <= 0.03928 ? x / 12.92 : ((x + 0.055) / 1.055) ** 2.4; });
  const lum = 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2];
  // Contrast with #1b1b1b (luminance ~0.011) against contrast with white.
  return (lum + 0.05) / 0.061 >= 1.05 / (lum + 0.05) ? '#1b1b1b' : '#fff';
}

export const initials = (name) => name.split(/\s+/).map((w) => w[0]).join('').slice(0, 2).toUpperCase() || '?';

/** Whether b is one move from a: up, down, left or right (no diagonals), like the server. */
export const adjacent = (a, b) => Math.abs(a.x - b.x) + Math.abs(a.y - b.y) === 1;

/** Range distance: straight-line distance between tile centres. */
export const rangeDist = (a, b) => Math.hypot(a.x - b.x, a.y - b.y);

/** Whether b is within range r of a (exact, in integers, like the server). */
export const inRange = (a, b, r) => (a.x - b.x) ** 2 + (a.y - b.y) ** 2 <= r * r;

/** A range distance for display: whole numbers as is, others to one decimal. */
export const fmtDist = (d) => (Number.isInteger(d) ? String(d) : d.toFixed(1));

/** The tiles one move from (x, y) (up, down, left, right) that are on an N×N board. */
export function neighbours({ x, y }, N) {
  return [[1, 0], [-1, 0], [0, 1], [0, -1]]
    .map(([dx, dy]) => ({ x: x + dx, y: y + dy }))
    .filter((t) => t.x >= 0 && t.y >= 0 && t.x < N && t.y < N);
}

/** The last element of a list, or undefined. */
export const last = (list) => list[list.length - 1];

/** {key: number of items with that key}. */
export function countBy(list, key) {
  const out = {};
  for (const item of list) out[key(item)] = (out[key(item)] || 0) + 1;
  return out;
}

export const sum = (nums) => nums.reduce((a, b) => a + b, 0);
