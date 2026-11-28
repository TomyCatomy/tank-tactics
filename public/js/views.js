// The last view the server sent for each seat, so reopening a game draws it at once while the
// WebSocket catches up. In memory only: a view holds private messages and log entries, so it
// never goes to disk, and a reload starts empty. Keyed by seat token (debug local seats share a game).
import { api } from './api.js';

const FRESH_MS = 60_000; // a prefetch skips views cached more recently than this
const cache = new Map(); // token -> {gid, state, offset, at} (offset: server clock minus ours, in seconds)
const inflight = new Map(); // token -> promise of a prefetch

/** The cached view for this seat, or null: {state, offset}. */
export function cachedView(token) {
  return cache.get(token) || null;
}

/** Remember a view just received from the server. */
export function rememberView(token, state) {
  if (lastLogId(cache.get(token)?.state) > lastLogId(state)) return; // a newer one arrived meanwhile
  const at = Date.now();
  cache.set(token, { gid: state.game.id, state, offset: state.server_now - at / 1000, at });
}

const lastLogId = (st) => st?.log?.at(-1)?.id ?? -1;

/** Forget a seat's view (it was removed, or its token replaced). */
export function forgetView(token) {
  cache.delete(token);
}

/** Forget the views of this game's other seats here (debug local seats): one of them just acted. */
export function forgetOtherSeats(gid, token) {
  for (const [t, v] of cache) if (v.gid === gid && t !== token) cache.delete(t);
}

/**
 * Fetch and cache a seat's view unless a recent one is cached or on its way. Resolves to the
 * fetched view, or null if it skipped or failed; never rejects.
 */
export function prefetchView(gid, token) {
  if (!token || inflight.has(token) || Date.now() - (cache.get(token)?.at ?? -Infinity) < FRESH_MS) {
    return Promise.resolve(null);
  }
  const p = api('GET', `/api/games/${encodeURIComponent(gid)}/state`, undefined, token)
    .then((st) => { rememberView(token, st); return st; })
    .catch(() => null)
    .finally(() => inflight.delete(token));
  inflight.set(token, p);
  return p;
}
