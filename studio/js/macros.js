// Macros: one control that sets several fields at once (accent colour, roundness, offline-console cleanup).

import { h, hexToRgb, uid } from './util.js';
import { icon } from './icons.js';
import { t } from './i18n.js';
import { F, has, groupColor, groupPatch, effective } from './fields.js';
import { openColorPicker, DEFAULT_SWATCHES, markSwatch } from './ui/colorpicker.js';
import { btn } from './ui/kit.js';
import { buildSysIcons } from './ui/sysicons.js';

const group = id => F.colorGroups.find(g => g.id === id);

const ACCENT_EXTRA = ['tabsPillColor', 'buttonBgFocusColor', 'sysSwitchOnColor', 'downloadBarColor'];

export function accentPatch(hex) {
  const p = {};
  const line = group('focusLine'), glow = group('focusGlow');
  if (line) Object.assign(p, { [line.toggleKey]: true }, groupPatch(line, hex));
  if (glow) Object.assign(p, { [glow.toggleKey]: true }, groupPatch(glow, hex));
  for (const k of ACCENT_EXTRA) if (has(k)) p[k] = hex;
  return p;
}

export function currentAccent(settings) {
  const line = group('focusLine');
  if (line && settings[line.toggleKey]) return groupColor(line, settings);
  return '';
}

/** the fields each macro sets (views/editor.js counts and resets them) */
export const MACRO_KEYS = {
  get accent() { return [...['focusLine', 'focusGlow'].map(group).filter(Boolean).flatMap(g => [...g.keys, g.toggleKey]), ...ACCENT_EXTRA].filter(has); },
  rounding: ['tileCorners', 'focusCorners'],
  get offline() { return OFFLINE_KEYS.filter(has); },
  sysicons: ['sysIcons'],
};

function macroShell(title, hint, body) {
  const cap = uid('m');
  return h('div', { class: 'ctl', role: 'group', 'aria-labelledby': cap }, h('div', { class: 'ctl-top' }, h('span', { class: 'cap', id: cap }, title)), body, hint ? h('div', { class: 'ctl-note' }, hint) : null);
}

function buildAccent(ctx) {
  const s = ctx.session;
  const sw = h('span', { class: 'sw' });
  const hex = h('span', { class: 'hex' });
  const b = h('button', { class: 'colorbtn', type: 'button' }, sw, hex, icon('chevD', 15));
  const quick = h('div', { class: 'swatches' }, DEFAULT_SWATCHES.slice(0, 7).map(c => h('button', { class: 'swatch', type: 'button', style: { background: c }, title: c, 'aria-label': c, dataset: { c }, onClick: () => s.patch(accentPatch(c), { label: t('ctl.accent') }) })));
  const clear = btn(t('common.reset'), { size: 'sm', kind: 'ghost', icon: 'reset', onClick: () => {
    const p = {};
    const line = group('focusLine'), glow = group('focusGlow');
    for (const g of [line, glow]) if (g) [g.toggleKey, ...g.keys].forEach(k => { p[k] = undefined; });
    ACCENT_EXTRA.filter(has).forEach(k => { p[k] = undefined; });
    s.patch(p, { label: t('ctl.accent') });
  } });
  b.addEventListener('click', () => openColorPicker(b, {
    value: currentAccent(s.settings) || '#5b9bff', palette: ctx.palette ? ctx.palette() : [],
    onChange: v => s.patch(accentPatch(v), { coalesce: 'accent', label: t('ctl.accent') }),
  }));
  const el = macroShell(t('ctl.accent'), t('ctl.accent.note'), h('div', { class: 'col', style: { gap: '8px' } }, b, quick, h('div', { class: 'row' }, clear)));
  function refresh() {
    const v = currentAccent(s.settings);
    sw.style.background = v ? '' : 'repeating-conic-gradient(var(--bg-4) 0 25%, transparent 0 50%) 50% / 8px 8px';
    if (v) sw.style.backgroundColor = v; // only ever a colour, never the url(...) of someone else's theme
    hex.textContent = v ? v.toUpperCase() : t('color.stock');
    markSwatch(quick, v);
    clear.disabled = !v;
  }
  return { el, refresh, keys: [] };
}

function buildRounding(ctx) {
  const s = ctx.session;
  const range = h('input', { type: 'range', min: 0, max: 100, step: 1, 'aria-label': t('ctl.rounding') });
  const fill = h('div', { class: 'fill' });
  const num = h('input', { class: 'input sm num', type: 'number', min: 0, max: 100, step: 1, 'aria-label': t('ctl.rounding') });
  const ratio = () => {
    const size = Number(effective(s.settings, 'tileSize')) || 106;
    const c = Number(effective(s.settings, 'tileCorners')) || 0;
    return Math.max(0, Math.min(1, c / (size / 2)));
  };
  const apply = pct => {
    const r = pct / 100;
    const size = Number(effective(s.settings, 'tileSize')) || 106;
    const fsz = Number(effective(s.settings, 'focusSize')) || 168;
    const p = { tileCorners: Math.round(r * size / 2), focusCorners: Math.max(0, Math.round(r * fsz / 2)) };
    mine = p.tileCorners;
    s.patch(p, { coalesce: 'rounding', label: t('ctl.rounding') });
  };
  let mine = null; /* set from here: the slider keeps its own per cent (rounded to whole pixels it could not move on) */
  range.addEventListener('input', () => apply(Number(range.value)));
  num.addEventListener('change', () => apply(Math.max(0, Math.min(100, Number(num.value) || 0))));
  const row = h('div', { class: 'ctl-row' }, h('div', { class: 'slider' }, h('div', { class: 'rail' }), fill, range), num, h('span', { class: 'dim', style: { width: '14px', fontSize: 'var(--fs-sm)' } }, '%'));
  const el = macroShell(t('ctl.rounding'), t('ctl.rounding.note'), row);
  function refresh() {
    const p = Math.round(ratio() * 100);
    if (document.activeElement !== range || Number(effective(s.settings, 'tileCorners')) !== mine) range.value = String(p);
    if (document.activeElement !== num) num.value = String(p);
    fill.style.width = `${p}%`;
  }
  return { el, refresh, keys: ['tileCorners', 'focusCorners'] };
}

export const OFFLINE_KEYS = ['hideStore', 'hideHubStore', 'hideSearch', 'hideAbout', 'hideActivities', 'hideCommunity', 'hideFriends', 'hideNews', 'hideRecommendations', 'hideTournaments'];

function buildOffline(ctx) {
  const s = ctx.session;
  const keys = OFFLINE_KEYS.filter(has);
  const state = h('span', { class: 'badge' });
  const apply = btn(t('offline.apply'), { kind: 'primary', size: 'sm', icon: 'check', onClick: () => s.patch(Object.fromEntries(keys.map(k => [k, true])), { label: t('offline.title') }) });
  const undo = btn(t('offline.undo'), { size: 'sm', kind: 'ghost', icon: 'reset', onClick: () => s.patch(Object.fromEntries(keys.map(k => [k, undefined])), { label: t('offline.title') }) });
  const el = h('div', { class: 'ctl' }, h('div', { class: 'ctl-top' }, h('label', null, t('offline.title')), state), h('div', { class: 'ctl-note' }, t('offline.note')), h('div', { class: 'row', style: { marginTop: '6px', flexWrap: 'wrap' } }, apply, undo));
  function refresh() {
    const on = keys.filter(k => s.get(k)).length;
    state.textContent = on === keys.length ? t('offline.on') : on ? t('offline.partial', { n: on }) : t('offline.off');
    state.className = `badge ${on === keys.length ? 'ok' : on ? 'warn' : ''}`;
    apply.disabled = on === keys.length;
    undo.disabled = on === 0;
  }
  return { el, refresh, keys };
}

export function buildMacro(name, ctx) {
  if (name === 'accent') return buildAccent(ctx);
  if (name === 'rounding') return buildRounding(ctx);
  if (name === 'offline') return buildOffline(ctx);
  if (name === 'sysicons') return buildSysIcons(ctx);
  return null;
}

void hexToRgb;
