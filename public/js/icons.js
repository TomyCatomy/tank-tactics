// Small line icons (24×24, drawn in currentColor) for the tab bars. Decorative: always aria-hidden.
import { sv } from './dom.js';

const PATHS = {
  // Me: a little tank.
  me: ['M4 15h16a2 2 0 0 1 0 4H4a2 2 0 0 1 0-4z', 'M7 15v-3a2 2 0 0 1 2-2h5a2 2 0 0 1 2 2v3', 'M16 11.5h5'],
  players: ['M9 11a3 3 0 1 0 0-6 3 3 0 0 0 0 6z', 'M3 20c0-3.3 2.7-6 6-6s6 2.7 6 6', 'M16 5.2a3 3 0 0 1 0 5.6', 'M18 14.4c1.8.9 3 2.9 3 5.6'],
  log: ['M8 6h12', 'M8 12h12', 'M8 18h12', 'M4 6h.01', 'M4 12h.01', 'M4 18h.01'],
  chat: ['M4 5h16v11H9l-5 4z'],
  jury: ['M12 4v16', 'M7 20h10', 'M5 7h14', 'M5 7l-3 6a3 3 0 0 0 6 0z', 'M19 7l-3 6a3 3 0 0 0 6 0z'],
  overview: ['M4 11l8-7 8 7', 'M6 9.5V20h12V9.5', 'M10 20v-5h4v5'],
  settings: ['M4 7h10', 'M18 7h2', 'M4 17h2', 'M10 17h10', 'M16 5v4', 'M8 15v4'],
};

/** An icon by name, or null if there is none. */
export function icon(name) {
  const paths = PATHS[name];
  if (!paths) return null;
  return sv('svg', { class: 'ico', viewBox: '0 0 24 24', 'aria-hidden': 'true', focusable: 'false' },
    paths.map((d) => sv('path', { d })));
}
