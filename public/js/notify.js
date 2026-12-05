// Toasts, browser notifications and the bottom action sheet.
import { $, h, morph } from './dom.js';

export function toast(text, kind = 'info', ms = 4000) {
  const el = h('div', { class: `toast ${kind}` }, text);
  $('#toasts').append(el);
  setTimeout(() => el.remove(), ms);
}

/** A toast, plus a system notification when the tab is in the background and they're allowed. */
export function notify(text, kind) {
  toast(text, kind);
  try {
    if ('Notification' in window && Notification.permission === 'granted' && document.hidden) {
      new Notification('Tank Tactics', { body: text, tag: 'tt-' + Date.now() });
    }
  } catch { /* some mobile browsers only allow notifications from a service worker */ }
}

/** Copy `text` to the clipboard; on failure run `fallback` (if any). Returns whether it worked. */
export async function copyText(text, fallback) {
  try { await navigator.clipboard.writeText(text); return true; } catch { fallback?.(); return false; }
}

/** A read-only field with a Copy button. */
export function copyRow(label, value) {
  const input = h('input', { readonly: true, value });
  const copy = async () => { if (await copyText(value, () => input.select())) toast('Copied.', 'good', 1500); };
  return h('label', {}, h('span', { class: 'muted small' }, label),
    h('div', { class: 'copy-row' }, input, h('button', { class: 'shrink', type: 'button', onclick: copy }, 'Copy')));
}

// ----- Action sheet (one at a time, in #sheet-root) -----

const escClose = (e) => { if (e.key === 'Escape') closeSheet(); };

/** The open sheet's content builder, when it was opened with one (see refreshSheet). */
let build = null;
/** The open sheet (its backdrop), or null. */
let current = null;

/** The sheet open now, to pass to closeSheetIf() once something it started has finished. */
export const openSheetNow = () => current;

/** Close `sheet` if it is still open: not one opened since (or nothing, if it was null). */
export function closeSheetIf(sheet) {
  if (sheet && sheet === current) closeSheet();
}

export function closeSheet() {
  build = null;
  current = null;
  $('#sheet-root')?.replaceChildren();
  document.removeEventListener('keydown', escClose);
}

/**
 * Open the sheet. `content` is its nodes, or a single function returning them: such a sheet is
 * rebuilt by refreshSheet() whenever the game state changes, so it never shows stale AP or buttons.
 */
export function openSheet(...content) {
  build = content.length === 1 && typeof content[0] === 'function' ? content[0] : null;
  const sheet = sheetEl(build ? build() : content);
  const backdrop = h('div', { class: 'sheet-backdrop', onclick: (e) => { if (e.target === backdrop) closeSheet(); } }, sheet);
  $('#sheet-root').replaceChildren(backdrop);
  current = backdrop;
  document.addEventListener('keydown', escClose);
  sheet.querySelector('button:not(:disabled), input')?.focus();
}

const sheetEl = (content) => h('div', { class: 'sheet', role: 'dialog', 'aria-modal': 'true' }, content,
  h('div', { style: { marginTop: '12px' } }, h('button', { class: 'ghost', style: { width: '100%' }, onclick: closeSheet }, 'Close')));

/**
 * Update a sheet opened with a builder to the latest state. It is morphed in place rather than
 * replaced, so what was typed, the focus (and a phone's keyboard) and the scroll position survive.
 */
export function refreshSheet() {
  const sheet = $('#sheet-root .sheet');
  if (!build || !sheet) return;
  morph(sheet, sheetEl(build()));
}
