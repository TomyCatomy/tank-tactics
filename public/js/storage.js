// Local storage: the device's account session, saved seats and preferences.
// Every access is guarded: storage can be unavailable, and the session still works until reload.

function read(key, fallback) {
  try { return JSON.parse(localStorage.getItem(key)) ?? fallback; } catch { return fallback; }
}
function write(key, value) {
  try {
    if (value === undefined) localStorage.removeItem(key);
    else localStorage.setItem(key, JSON.stringify(value));
  } catch { /* storage unavailable */ }
}

/**
 * Seats saved on this device, by game id: {token, playerId, name, savedAt, seats?, lobbyName?, status?}.
 * With debug "local seats" one browser controls several players of a game: the entry's own
 * token/playerId/name is the active seat, and `seats` holds the others by player id.
 */
export const saved = {
  all: () => read('tt.games', {}),
  get(gid) { return this.all()[gid] || null; },
  set(gid, v) { write('tt.games', { ...this.all(), [gid]: { ...v, savedAt: Date.now() } }); },
  del(gid) {
    const all = this.all();
    delete all[gid];
    write('tt.games', all);
  },

  /** Remember the game's name and status, without moving it up the list as set() would. */
  setSummary(gid, lobbyName, status) {
    const v = this.get(gid);
    if (v && ((v.lobbyName ?? null) !== lobbyName || v.status !== status)) {
      write('tt.games', { ...this.all(), [gid]: { ...v, lobbyName, status } });
    }
  },

  /** Every seat in `gid` controlled from here, the active one included: [{playerId, token, name}]. */
  seats(gid) {
    const v = this.get(gid);
    if (!v?.token) return [];
    const seats = { ...v.seats };
    if (v.playerId) seats[v.playerId] = { token: v.token, name: v.name };
    return Object.entries(seats).map(([playerId, s]) => ({ playerId, ...s }));
  },
  addSeat(gid, seat) {
    const v = this.get(gid) || {};
    const seats = { ...v.seats };
    if (v.playerId) seats[v.playerId] = { token: v.token, name: v.name };
    seats[seat.playerId] = { token: seat.token, name: seat.name };
    this.set(gid, { ...v, seats });
  },
  /**
   * Forget the seat with this token (idempotent: the WebSocket "you're out" message and the
   * Leave button can both report the same departure). If it was the active seat, another
   * local seat becomes active. Returns true if any seat for this game remains.
   */
  dropSeat(gid, token) {
    const v = this.get(gid);
    if (!v) return false;
    const rest = this.seats(gid).filter((x) => x.token !== token);
    if (!rest.length) { this.del(gid); return false; }
    const seats = Object.fromEntries(rest.map((x) => [x.playerId, { token: x.token, name: x.name }]));
    const active = rest.find((x) => x.token === v.token) || rest[0];
    this.set(gid, { ...v, seats, token: active.token, playerId: active.playerId, name: active.name });
    return true;
  },
  /** Swap one of this game's seat tokens for a new one (after a link reset). */
  replaceToken(gid, oldToken, token) {
    const v = this.get(gid);
    if (!v) return;
    const seats = Object.fromEntries(Object.entries(v.seats || {})
      .map(([pid, s]) => [pid, s.token === oldToken ? { ...s, token } : s]));
    this.set(gid, { ...v, seats, token: v.token === oldToken ? token : v.token });
  },
  /**
   * Make the seat a rejoin link opened (`token`) the active one, keeping any other seats this device holds in
   * the game. Its player isn't known until the game loads (see onState).
   */
  openToken(gid, token) {
    const v = this.get(gid);
    if (!v?.token) { this.set(gid, { token }); return; }
    const seats = { ...v.seats };
    if (v.playerId) seats[v.playerId] = { token: v.token, name: v.name };
    this.set(gid, { ...v, seats, token, playerId: undefined, name: undefined });
  },
  /** Make another of this game's seats the active one; the one it replaces stays among the seats. */
  useSeat(gid, playerId) {
    const v = this.get(gid), all = this.seats(gid);
    const seat = all.find((x) => x.playerId === playerId);
    if (!v || !seat) return;
    const seats = Object.fromEntries(all.map((x) => [x.playerId, { token: x.token, name: x.name }]));
    this.set(gid, { ...v, seats, token: seat.token, playerId, name: seat.name });
  },
};

/**
 * The optional Google sign-in session: {token, user}. A seat on the Google account only opens
 * with it; the account endpoints (list and claim seats) take it too.
 */
export const account = {
  get: () => read('tt.session', null),
  set: (v) => write('tt.session', v),
  clear: () => write('tt.session', undefined),
  token() { return this.get()?.token || null; },
};

/**
 * This device's own anonymous account: {token, user}. Every seat belongs to an account, and a
 * seat token only works together with a session of the account that owns it. Seats made while
 * not signed in are on this one; signing in moves them to the Google account.
 */
export const device = {
  get: () => read('tt.device', null),
  set: (v) => write('tt.device', v),
  token() { return this.get()?.token || null; },
};

/** The session tokens to send with every seat request (X-Session): the device's and, if signed in, Google's. */
export const sessionTokens = () => [account.token(), device.token()].filter(Boolean);

/**
 * Forget everything this site stored on the device (signing out): saved seats, the session and
 * preferences. Nothing of the player's may be left behind for the next person using the browser.
 */
export function wipeDevice() {
  for (const store of ['localStorage', 'sessionStorage']) {
    try { window[store].clear(); } catch { /* storage unavailable */ }
  }
}

/** Small per-device UI preferences, such as which home cards are folded. */
export const prefs = {
  get: (key) => read('tt.prefs', {})[key],
  set: (key, value) => write('tt.prefs', { ...read('tt.prefs', {}), [key]: value }),
};
