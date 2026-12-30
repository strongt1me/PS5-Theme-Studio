// UI kit: buttons, toast, dialog, popover/menu, tooltip. No dependencies.

import { h, cx, uid } from '../util.js';
import { icon } from '../icons.js';
import { t } from '../i18n.js';

const layer = () => document.getElementById('overlays');

/** btn('Save', {icon:'check', kind:'primary', size:'sm', onClick}) */
/** narrow: in a small window the CSS shows only its icon; a screen reader still says the label */
export function btn(label, { icon: ic, kind = '', size = '', onClick, title, tip, iconOnly, disabled, type = 'button', cls, narrow } = {}) {
  const b = h('button', {
    type, class: cx('btn', kind, size, iconOnly && 'icon', cls), disabled,
    'aria-label': iconOnly ? (title || label) : narrow ? label : null, title: tip ? null : title, 'data-tip': tip || (iconOnly ? (title || label) : null),
    onClick,
  }, ic && icon(ic), !iconOnly && label ? h('span', null, label) : null);
  return b;
}

/** The caption above a field, tied to what it names: a click on it goes to the field, and a screen reader says it.
 *  target: the input, select or textarea, or the box around a set of buttons. */
export function fieldLabel(text, target) {
  if (target.matches('input, select, textarea')) {
    if (!target.id) target.id = uid('f');
    return h('label', { class: 'field-label', for: target.id }, text);
  }
  const cap = h('div', { class: 'field-label', id: uid('f') }, text);
  if (!target.hasAttribute('role')) target.setAttribute('role', 'group');
  target.setAttribute('aria-labelledby', cap.id);
  return cap;
}

/** An on/off switch; label: what it switches, for a screen reader. */
export function switchBox(label, checked, onChange) {
  return h('label', { class: 'switch' }, h('input', { type: 'checkbox', role: 'switch', 'aria-label': label, checked: !!checked, onChange: e => onChange(e.target.checked) }),
    h('span', { class: 'track' }), h('span', { class: 'thumb' }));
}

// ---------------------------------------------------------------- toast
let toastHost;
export function toast(message, { kind = 'info', action, timeout = 4200 } = {}) {
  if (!toastHost) { toastHost = h('div', { class: 'toasts', role: 'status', 'aria-live': 'polite' }); document.body.append(toastHost); }
  const ico = { ok: 'check', err: 'warn', warn: 'warn', info: 'info' }[kind] || 'info';
  const el = h('div', { class: cx('toast', kind) }, icon(ico, 18), h('div', { class: 'msg' }, message));
  el.firstChild.classList.add('ico');
  let timer;
  const close = () => { clearTimeout(timer); el.classList.add('out'); setTimeout(() => el.remove(), 220); };
  if (action) el.append(h('button', { class: 'btn sm ghost act', onClick: () => { action.onClick(); close(); } }, action.label));
  toastHost.append(el);
  while (toastHost.children.length > 4) toastHost.firstChild.remove();
  if (timeout) timer = setTimeout(close, timeout);
  return { close };
}

// ---------------------------------------------------------------- dialog
const dialogStack = [];
let dialogSeq = 0;

export function openDialog({ title, body, actions = [], size = '', dismissible = true, onClose, icon: ic } = {}) {
  const prevFocus = document.activeElement;
  let done = false;
  let resolve;
  const result = new Promise(r => { resolve = r; });
  const bodyEl = h('div', { class: 'dialog-body' }, body);
  const titleId = `dlg-title-${++dialogSeq}`; /* stacked dialogs each name themselves */
  const headEl = title ? h('div', { class: 'dialog-head' }, ic && icon(ic, 22), h('h2', { id: titleId }, title), dismissible && h('button', { class: 'btn ghost icon sm', 'aria-label': t('common.close'), onClick: () => close(null) }, icon('x'))) : null;
  const footEl = actions.length ? h('div', { class: 'dialog-foot' }, actions.map(a => {
    const b = btn(a.label, { kind: a.kind, icon: a.icon, onClick: async () => {
      if (a.onClick) { b.classList.add('busy'); try { const r = await a.onClick(close); if (r === false) return; } finally { b.classList.remove('busy'); } }
      if (a.close !== false) close(a.value === undefined ? true : a.value);
    }, cls: a.cls });
    if (a.autofocus) b.dataset.autofocus = '1';
    return b;
  })) : null;
  const dlg = h('div', { class: cx('dialog', size), role: 'dialog', 'aria-modal': 'true', tabindex: -1, 'aria-labelledby': title ? titleId : null }, headEl, bodyEl, footEl);
  const scrim = h('div', { class: 'scrim' }, dlg);
  scrim.addEventListener('pointerdown', e => { if (dismissible && e.target === scrim) close(null); });
  const onKey = e => {
    if (dialogStack[dialogStack.length - 1] !== api || openPop) return; /* a menu over the dialog has the keys: Escape closes only it */
    if (e.key === 'Escape' && dismissible) { e.preventDefault(); e.stopPropagation(); close(null); }
    if (e.key === 'Tab') {
      const f = [...dlg.querySelectorAll('button:not([disabled]), input:not([disabled]), select, textarea, [tabindex]:not([tabindex="-1"])')].filter(x => x.offsetParent);
      if (!f.length) { e.preventDefault(); return; }
      const first = f[0], last = f[f.length - 1], at = document.activeElement, outside = at === dlg || !dlg.contains(at);
      if (e.shiftKey && (at === first || outside)) { e.preventDefault(); last.focus(); }
      else if (!e.shiftKey && (at === last || outside)) { e.preventDefault(); first.focus(); }
    }
  };
  /* the content is drawn again while the dialog is open (another tab, the PS5's answer): the control with the focus is
     then gone and the keyboard would be on the page behind. Back to the same control, else to the dialog itself */
  const nameOf = x => x.getAttribute('aria-label') || (x.labels && x.labels[0] ? x.labels[0].textContent : x.textContent).trim();
  let last = null;
  dlg.addEventListener('focusin', e => { last = e.target === dlg ? null : { tag: e.target.tagName, name: nameOf(e.target) }; });
  const redrawn = new MutationObserver(() => {
    if (done || openPop || dialogStack[dialogStack.length - 1] !== api || (document.activeElement && document.activeElement !== document.body)) return;
    const again = last && [...dlg.querySelectorAll(last.tag)].find(x => !x.disabled && x.offsetParent && nameOf(x) === last.name);
    (again || dlg).focus({ preventScroll: true });
  });
  function close(value = null) {
    if (done) return;
    done = true;
    redrawn.disconnect();
    document.removeEventListener('keydown', onKey, true);
    dialogStack.splice(dialogStack.indexOf(api), 1);
    scrim.style.transition = 'opacity .12s';
    scrim.style.opacity = '0';
    setTimeout(() => scrim.remove(), 120);
    if (prevFocus && prevFocus.focus) try { prevFocus.focus(); } catch { /* gone */ }
    if (onClose) onClose(value);
    resolve(value);
  }
  const api = { el: dlg, body: bodyEl, close, result, setBody(...k) { bodyEl.replaceChildren(...k.flat().filter(Boolean)); }, setActions(list) { footEl && footEl.remove(); } };
  dialogStack.push(api);
  document.addEventListener('keydown', onKey, true);
  layer().append(scrim);
  setTimeout(() => {
    const af = dlg.querySelector('[data-autofocus]') || dlg.querySelector('input:not([type=hidden]), textarea, select');
    (af || dlg.querySelector('.dialog-foot .btn.primary') || dlg).focus?.();
    redrawn.observe(dlg, { childList: true, subtree: true });
  }, 30);
  return api;
}

export function confirmDialog({ title, message, confirmLabel, cancelLabel, danger = false, icon: ic } = {}) {
  const d = openDialog({
    title, icon: ic, size: 'narrow',
    body: h('p', { class: 'muted' }, message),
    actions: [
      { label: cancelLabel || t('common.cancel'), kind: 'ghost', value: false },
      { label: confirmLabel || t('common.ok'), kind: danger ? 'danger' : 'primary', value: true, autofocus: true },
    ],
  });
  return d.result.then(v => v === true);
}

export function promptDialog({ title, label, value = '', placeholder = '', help = '', validate, confirmLabel, maxLength = 40 } = {}) {
  const input = h('input', { class: 'input', value, placeholder, maxlength: maxLength, spellcheck: 'false', autocomplete: 'off' });
  const err = h('div', { class: 'field-help', style: { color: 'var(--err)' }, hidden: true });
  const dlg = openDialog({
    title, size: 'narrow',
    body: h('div', null, label && fieldLabel(label, input), input, help && h('div', { class: 'field-help' }, help), err),
    actions: [
      { label: t('common.cancel'), kind: 'ghost', value: null },
      { label: confirmLabel || t('common.ok'), kind: 'primary', close: false, onClick: () => submit() },
    ],
  });
  function submit() {
    const v = input.value.trim();
    const msg = validate ? validate(v) : (v ? '' : t('common.required'));
    if (msg) { err.textContent = msg; err.hidden = false; input.focus(); return false; }
    dlg.close(v);
    return true;
  }
  input.addEventListener('keydown', e => { if (e.key === 'Enter') { e.preventDefault(); submit(); } });
  input.addEventListener('input', () => { err.hidden = true; });
  setTimeout(() => { input.focus(); input.select(); }, 40);
  return dlg.result;
}

// ---------------------------------------------------------------- popover + menu
let openPop = null;

export function popover(anchor, build, { align = 'start', side = 'bottom', offset = 6, onClose, className = '', label = '' } = {}) {
  if (openPop) {
    const same = openPop.anchor === anchor;
    openPop.close();
    if (same) return null; /* a second click on the button closes it */
  }
  const el = h('div', { class: cx('popover', className), role: 'dialog', tabindex: -1, 'aria-label': label || anchor.getAttribute('aria-label') || anchor.textContent.trim() || null });
  const close = () => {
    if (openPop !== api) return;
    openPop = null;
    document.removeEventListener('pointerdown', onDown, true);
    document.removeEventListener('keydown', onKey, true);
    window.removeEventListener('resize', close);
    anchor.setAttribute('aria-expanded', 'false');
    el.remove();
    if (onClose) onClose();
  };
  const api = { el, anchor, close, place };
  function place() {
    const r = anchor.getBoundingClientRect();
    const w = el.offsetWidth, hh = el.offsetHeight;
    let top = side === 'top' ? r.top - hh - offset : r.bottom + offset;
    if (top + hh > innerHeight - 8) top = Math.max(8, r.top - hh - offset);
    if (top < 8) top = 8;
    let left = align === 'end' ? r.right - w : align === 'center' ? r.left + r.width / 2 - w / 2 : r.left;
    left = Math.min(Math.max(8, left), innerWidth - w - 8);
    el.style.top = `${top}px`;
    el.style.left = `${left}px`;
  }
  function onDown(e) { if (!el.contains(e.target) && !anchor.contains(e.target)) close(); }
  function onKey(e) {
    let away = e.key === 'Escape';
    if (e.key === 'Tab' && el.contains(document.activeElement)) { /* past its last or first control: closed, and back to its button */
      const f = [...el.querySelectorAll('button:not([disabled]), input:not([disabled]), select, [tabindex]:not([tabindex="-1"])')].filter(x => x.offsetParent);
      const at = document.activeElement;
      away = !f.length || (e.shiftKey ? at === el || at === f[0] : at === f[f.length - 1]);
    }
    if (!away) return;
    e.preventDefault(); e.stopPropagation();
    close(); anchor.focus?.();
  }
  build(el, api);
  layer().append(el);
  place();
  setTimeout(() => document.addEventListener('pointerdown', onDown, true), 0);
  /* the keyboard goes on inside it (a menu puts it on its first entry) */
  setTimeout(() => { if (openPop === api && !el.contains(document.activeElement)) el.focus({ preventScroll: true }); }, 30);
  document.addEventListener('keydown', onKey, true);
  window.addEventListener('resize', close);
  openPop = api;
  anchor.setAttribute('aria-expanded', 'true');
  return api;
}

/** items: [{label, icon, kbd, onClick, danger, disabled, title}] | {sep:true} | {heading:'text'} */
export function menu(anchor, items, opts = {}) {
  return popover(anchor, (el, p) => {
    el.setAttribute('role', 'menu');
    for (const it of items) {
      if (!it) continue;
      if (it.sep) { el.append(h('div', { class: 'menu-sep' })); continue; }
      if (it.heading) { el.append(h('div', { class: 'menu-title' }, it.heading)); continue; }
      el.append(h('button', {
        class: cx('menu-item', it.danger && 'danger'), type: 'button', role: 'check' in it ? 'menuitemradio' : 'menuitem', 'aria-checked': 'check' in it ? String(!!it.check) : null, disabled: it.disabled, title: it.title,
        /* the focus goes back to the button that opened the menu (a dialog the item opens returns it there too) */
        onClick: () => { p.close(); if (anchor.isConnected) anchor.focus?.({ preventScroll: true }); it.onClick && it.onClick(); },
      }, it.icon && icon(it.icon), h('span', { class: 'grow' }, it.label), it.kbd && h('span', { class: 'kbd' }, it.kbd), it.check && icon('check')));
    }
    el.addEventListener('keydown', e => {
      const list = [...el.querySelectorAll('.menu-item:not([disabled])')];
      const i = list.indexOf(document.activeElement);
      if (e.key === 'ArrowDown') { e.preventDefault(); (list[i + 1] || list[0]).focus(); }
      if (e.key === 'ArrowUp') { e.preventDefault(); (list[i - 1] || list[list.length - 1]).focus(); }
    });
    setTimeout(() => el.querySelector('.menu-item:not([disabled])')?.focus({ preventScroll: true }), 20);
  }, { align: 'start', ...opts, className: 'menu' });
}

// ---------------------------------------------------------------- tooltip (event delegation on [data-tip])
export function initTooltips() {
  let tip, timer, target;
  const hide = () => { clearTimeout(timer); target = null; if (tip) { tip.remove(); tip = null; } };
  const show = el => {
    const text = el.dataset.tip;
    if (!text || tip || !el.isConnected) return;
    tip = h('div', { class: 'tip', role: 'tooltip' }, text, el.dataset.kbd && h('span', { class: 'kbd' }, el.dataset.kbd));
    layer().append(tip);
    const r = el.getBoundingClientRect();
    const w = tip.offsetWidth, hh = tip.offsetHeight;
    let top = r.bottom + 8;
    if (top + hh > innerHeight - 6) top = r.top - hh - 8;
    tip.style.top = `${Math.max(6, top)}px`;
    tip.style.left = `${Math.min(Math.max(6, r.left + r.width / 2 - w / 2), innerWidth - w - 6)}px`;
  };
  document.addEventListener('pointerover', e => {
    const el = e.target.closest && e.target.closest('[data-tip]');
    if (el === target) return;
    hide();
    if (!el || e.pointerType === 'touch') return;
    target = el;
    timer = setTimeout(() => show(el), 420);
  });
  /* the same text for the keyboard, and for a tap on an info button (a finger does not hover) */
  document.addEventListener('focusin', e => {
    const el = e.target.closest && e.target.closest('[data-tip]');
    hide();
    if (el && el.matches(':focus-visible')) { target = el; show(el); }
  });
  document.addEventListener('focusout', hide);
  document.addEventListener('click', e => {
    const el = e.target.closest && e.target.closest('button.info[data-tip], button.badge[data-tip]');
    if (el) { hide(); target = el; show(el); }
  });
  document.addEventListener('pointerdown', hide, true);
  document.addEventListener('keydown', hide, true);
  document.addEventListener('scroll', hide, true);
}
