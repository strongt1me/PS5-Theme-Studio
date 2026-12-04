// UI kit: buttons, toast, dialog, popover/menu, tooltip. No dependencies.

import { h, cx } from '../util.js';
import { icon } from '../icons.js';
import { t } from '../i18n.js';

const layer = () => document.getElementById('overlays');

/** btn('Save', {icon:'check', kind:'primary', size:'sm', onClick}) */
export function btn(label, { icon: ic, kind = '', size = '', onClick, title, tip, iconOnly, disabled, type = 'button', cls } = {}) {
  const b = h('button', {
    type, class: cx('btn', kind, size, iconOnly && 'icon', cls), disabled,
    'aria-label': iconOnly ? (title || label) : null, title: tip ? null : title, 'data-tip': tip || (iconOnly ? (title || label) : null),
    onClick,
  }, ic && icon(ic), !iconOnly && label ? h('span', null, label) : null);
  return b;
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
  const dlg = h('div', { class: cx('dialog', size), role: 'dialog', 'aria-modal': 'true', 'aria-labelledby': title ? titleId : null }, headEl, bodyEl, footEl);
  const scrim = h('div', { class: 'scrim' }, dlg);
  scrim.addEventListener('pointerdown', e => { if (dismissible && e.target === scrim) close(null); });
  const onKey = e => {
    if (dialogStack[dialogStack.length - 1] !== api) return;
    if (e.key === 'Escape' && dismissible) { e.preventDefault(); e.stopPropagation(); close(null); }
    if (e.key === 'Tab') {
      const f = [...dlg.querySelectorAll('button:not([disabled]), input:not([disabled]), select, textarea, [tabindex]:not([tabindex="-1"])')].filter(x => x.offsetParent);
      if (!f.length) return;
      const first = f[0], last = f[f.length - 1];
      if (e.shiftKey && document.activeElement === first) { e.preventDefault(); last.focus(); }
      else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first.focus(); }
    }
  };
  function close(value = null) {
    if (done) return;
    done = true;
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
    body: h('div', null, label && h('label', { class: 'field-label' }, label), input, help && h('div', { class: 'field-help' }, help), err),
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

export function popover(anchor, build, { align = 'start', side = 'bottom', offset = 6, onClose, className = '' } = {}) {
  if (openPop) openPop.close();
  const el = h('div', { class: cx('popover', className), role: 'dialog' });
  const close = () => {
    if (openPop !== api) return;
    openPop = null;
    document.removeEventListener('pointerdown', onDown, true);
    document.removeEventListener('keydown', onKey, true);
    window.removeEventListener('resize', close);
    el.remove();
    if (onClose) onClose();
  };
  const api = { el, close, place };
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
  function onKey(e) { if (e.key === 'Escape') { e.stopPropagation(); close(); anchor.focus?.(); } }
  build(el, api);
  layer().append(el);
  place();
  setTimeout(() => document.addEventListener('pointerdown', onDown, true), 0);
  document.addEventListener('keydown', onKey, true);
  window.addEventListener('resize', close);
  openPop = api;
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
        class: cx('menu-item', it.danger && 'danger'), role: 'menuitem', disabled: it.disabled, title: it.title,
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
    if (!text) return;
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
  document.addEventListener('pointerdown', hide, true);
  document.addEventListener('keydown', hide, true);
  document.addEventListener('scroll', hide, true);
}
