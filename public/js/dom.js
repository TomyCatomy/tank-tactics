// Tiny DOM helpers. Never use innerHTML with user data: build nodes with h() / sv().
import { inkOn } from './format.js';
import { icon } from './icons.js';

export const $ = (sel, root = document) => root.querySelector(sel);

const SVGNS = 'http://www.w3.org/2000/svg';
const isEmpty = (v) => v === null || v === undefined || v === false;

function build(el, attrs, kids) {
  for (const [k, v] of Object.entries(attrs || {})) {
    if (isEmpty(v)) continue;
    if (k.startsWith('on') && typeof v === 'function') el.addEventListener(k.slice(2), v);
    else if (k === 'class') el.setAttribute('class', v);
    else if (k === 'style' && typeof v === 'object') Object.assign(el.style, v);
    else if (k in el && !(el instanceof SVGElement) && typeof v !== 'string') el[k] = v;
    else el.setAttribute(k, v === true ? '' : String(v));
  }
  for (const kid of kids.flat(Infinity)) {
    if (!isEmpty(kid)) el.append(kid instanceof Node ? kid : document.createTextNode(String(kid)));
  }
  return el;
}

/** An HTML element. Attributes `on*` add listeners; null/false attributes and children are skipped. */
export const h = (tag, attrs, ...kids) => build(document.createElement(tag), attrs, kids);

/** An SVG element, same rules as h(). */
export const sv = (tag, attrs, ...kids) => build(document.createElementNS(SVGNS, tag), attrs, kids);

/** Like el.replaceChildren(), but skips null/false (replaceChildren would render them as text). */
export const fill = (el, ...kids) => { el.replaceChildren(); return build(el, {}, kids); };

const CONTROLS = new Set(['BUTTON', 'INPUT', 'SELECT', 'TEXTAREA']);
/** A control's identity: its label, or failing that its text. Controls only morph into the same control. */
const sameControl = (a, b) => !CONTROLS.has(a.nodeName)
  || (a.getAttribute('aria-label') || a.textContent) === (b.getAttribute('aria-label') || b.textContent);

/**
 * Make `el` look like `next` (a freshly built copy of it), changing as little of the DOM as
 * possible: matching elements keep their identity, focus, typed value and listeners, so `next`
 * must come from the same builder. A control whose label changed is replaced, listeners and all.
 */
export function morph(el, next) {
  if (el.nodeName !== next.nodeName || (el.nodeType === Node.ELEMENT_NODE && !sameControl(el, next))) { el.replaceWith(next); return; }
  if (el.nodeType !== Node.ELEMENT_NODE) { if (el.nodeValue !== next.nodeValue) el.nodeValue = next.nodeValue; return; }
  for (const { name } of [...el.attributes]) if (!next.hasAttribute(name)) el.removeAttribute(name);
  for (const { name, value } of next.attributes) if (el.getAttribute(name) !== value) el.setAttribute(name, value);
  const kids = [...el.childNodes], nextKids = [...next.childNodes];
  nextKids.forEach((n, i) => (i < kids.length ? morph(kids[i], n) : el.append(n)));
  for (const k of kids.slice(nextKids.length)) k.remove();
}

/**
 * A whole-number <input type=number> that never holds a negative: '-', '+', 'e' and '.' can't be
 * typed, and a pasted or autofilled value is turned into a whole, non-negative number.
 */
export function wholeNumberInput(attrs) {
  const input = h('input', { type: 'number', inputmode: 'numeric', min: 0, step: 1, ...attrs });
  input.addEventListener('keydown', (e) => { if (['-', '+', 'e', 'E', '.', ','].includes(e.key)) e.preventDefault(); });
  input.addEventListener('input', () => {
    if (input.value === '' || /^\d+$/.test(input.value)) return;
    const n = Math.trunc(Math.abs(Number(input.value)));
    input.value = Number.isFinite(n) ? String(n) : '';
  });
  return input;
}

/** A player-chosen name, isolated (<bdi>) so a right-to-left name keeps its direction beside other text. */
export const nameEl = (name) => h('bdi', {}, name);

/** A colour dot for a player; with `text` (their initials), a bigger chip that shows it in a readable ink. */
export const dot = (color, text = null) => h('span', {
  class: text ? 'dot chip-initials' : 'dot', style: { background: color, color: text ? inkOn(color) : null }, 'aria-hidden': text ? 'true' : null,
}, text);

/** A card with a heading, a paragraph (a string shows muted) and a link back to the start page. */
export const messageCard = (title, text, { back = 'Back', narrow = false } = {}) =>
  h('div', { class: narrow ? 'card stack' : 'card', style: narrow ? { maxWidth: '520px', margin: '0 auto' } : null },
    h('h2', {}, title), typeof text === 'string' ? h('p', { class: 'muted' }, text) : text, h('a', { href: '#/' }, back));

/**
 * A row of tab buttons; `tabs` is [[key, label], ...]. Each gets its icon (shown in the phone tab bars)
 * and the chat tab an unread badge. `panel` is the id of the panel they control, if any. The arrow keys,
 * Home and End move between the tabs (only the selected one is in the Tab order), as for any tab list.
 */
export function tabButtons(tabs, active, onSelect, unread = 0, panel = null) {
  const keys = tabs.map(([k]) => k);
  const onkeydown = (e) => {
    const i = keys.indexOf(e.currentTarget.dataset.tab), n = keys.length;
    const j = { ArrowRight: i + 1, ArrowDown: i + 1, ArrowLeft: i - 1, ArrowUp: i - 1, Home: 0, End: n - 1 }[e.key];
    if (j === undefined) return;
    e.preventDefault();
    const list = e.currentTarget.parentNode, next = keys[(j + n) % n];
    onSelect(next);
    list.querySelector(`[data-tab="${next}"]`)?.focus();
  };
  return tabs.map(([k, label]) => h('button', {
    type: 'button', role: 'tab', id: `tab-${k}`, 'data-tab': k, 'aria-selected': String(active === k),
    'aria-controls': panel, tabindex: active === k ? '0' : '-1', onclick: () => onSelect(k), onkeydown,
  }, icon(k), h('span', { class: 'tab-label' }, label),
  k === 'chat' && unread ? h('span', { class: 'count', 'aria-label': `${unread} unread` }, String(unread)) : null));
}

let tipCount = 0;
/**
 * A "?" circle that shows `text` in a tooltip on hover, keyboard focus or tap (Safari doesn't
 * focus buttons on tap, so a click toggles it too). Place it inside a positioned container:
 * the bubble spans that container's width below it, so it never runs off a phone screen.
 */
export function helpTip(text) {
  const id = `tip-${++tipCount}`;
  const tip = h('span', { class: 'help-tip-text', role: 'tooltip', id }, text);
  const btn = h('button', {
    type: 'button', class: 'help-tip', 'aria-label': 'More info', 'aria-describedby': id,
    onclick: () => btn.classList.toggle('open'),
    onblur: () => btn.classList.remove('open'),
    onkeydown: (e) => { if (e.key === 'Escape') { btn.classList.remove('open'); btn.blur(); } },
  }, h('span', { class: 'help-tip-icon', 'aria-hidden': 'true' }, '?'));
  return h('span', { class: 'help-tip-wrap' }, btn, tip);
}
