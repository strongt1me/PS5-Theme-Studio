// Control factory: every field/macro becomes a labelled control bound to the ThemeSession.
// buildControl(spec, ctx) -> { el, refresh(), keys }
//   ctx = { session, palette(): hex[], upload(spec, file, setProgress): Promise<string|null> }

import { h, cx, uid, clamp, formatBytes } from '../util.js';
import { icon } from '../icons.js';
import { t, fieldText, optionLabel } from '../i18n.js';
import { F, field, stock, effective, normalize, displayFactor, toDisplay, fromDisplay, isVisible, isDisabled, groupColor, groupPatch } from '../fields.js';
import { openColorPicker, DEFAULT_SWATCHES, markSwatch } from './colorpicker.js';
import { toast, menu } from './kit.js';
import { errText } from '../api.js';
import { MUSIC_ACCEPT } from '../music.js';
import { bundledFont, bundledFonts, loadBundledFonts, takeBundledFont } from '../fonts.js';
import { pickFont } from './fontpicker.js';

export function inferKind(f) {
  if (f.kind) return f.kind;
  switch (f.type) {
    case 'bool': return f.control === 'select' ? 'segmented' : 'switch';
    case 'number': return f.min != null && f.max != null ? 'slider' : 'number';
    case 'color': return 'color';
    case 'file': return 'file';
    case 'enum':
      if (f.fileKind === 'fonts') return 'font';
      return (f.options || []).length <= 4 ? 'segmented' : 'select';
    default: return 'text';
  }
}

function optionsOf(f, spec) {
  const list = spec.options || f.controlOptions || f.options || [];
  return list.map(o => ({ value: String(o.value), label: spec.optionLabel ? spec.optionLabel(o) : optionLabel(o.label) }));
}

function dynMax(f, session) {
  if (!f.maxFrom) return f.max;
  /* "half" = of[0] / 2, "half of the smaller" = min(of[0], of[1]) / 2 (fields.json notes); 0 = the fallback */
  const base = Math.min(...f.maxFrom.of.map(k => Number(effective(session.settings, k)) || 0)) || f.maxFrom.fallback || f.max || 0;
  return Math.max(f.min ?? 0, Math.round(base * (f.maxFrom.factor || 1)));
}

// ------------------------------------------------------------------ shared chrome
function chrome(spec, f, ctx, keys, body, { inline = false } = {}) {
  const id = uid('c');
  const txt = f ? fieldText(f) : { label: '', hint: '' };
  const label = spec.labelKey ? t(spec.labelKey) : (spec.label || txt.label);
  const hint = spec.hintKey ? t(spec.hintKey) : (spec.hint ?? txt.hint);
  const lab = h('label', { for: id }, label);
  const info = hint ? h('button', { class: 'info', type: 'button', 'data-tip': hint, 'aria-label': hint }, icon('info', 16)) : null;
  const dot = h('span', { class: 'chg', hidden: true, 'aria-hidden': 'true' });
  const badge = spec.badge ? h('button', { class: 'badge warn', type: 'button', 'data-tip': t(`badge.${spec.badge}.tip`) }, t(`badge.${spec.badge}`)) : null;
  const rst = h('button', { class: 'rst', type: 'button', 'data-tip': t('common.reset'), 'aria-label': t('common.reset'), onClick: () => ctx.session.reset(keys, `${t('common.reset')}: ${label}`) }, icon('reset'));
  const top = h('div', { class: 'ctl-top' }, lab, info, badge, dot, rst);
  const note = spec.noteKey ? h('div', { class: 'ctl-note' }, t(spec.noteKey)) : null;
  const el = h('div', { class: cx('ctl', inline && 'inline'), dataset: { key: keys[0] } }, top, body, note);
  const state = () => {
    const changed = ctx.session.changedCount(keys) > 0;
    dot.hidden = !changed;
    rst.disabled = !changed;
    el.classList.toggle('changed', changed);
    let off = false;
    if (f) off = isDisabled(f, ctx.session.settings) || !isVisible(f, ctx.session.settings);
    if (spec.requires) off = off || !evalSimple(spec.requires, ctx.session);
    el.classList.toggle('off', off);
    if (off) el.setAttribute('aria-disabled', 'true'); else el.removeAttribute('aria-disabled');
  };
  /* what the field's label names: the input itself, or the box around several buttons */
  const names = target => {
    if (target.matches('input, select, textarea')) { target.id = id; return; }
    lab.removeAttribute('for');
    lab.id = `${id}-l`;
    if (!target.matches('button')) target.setAttribute('role', 'group');
    target.setAttribute('aria-labelledby', target.matches('button') ? `${lab.id} ${id}` : lab.id);
    target.id = id;
  };
  return { el, id, state, names };
}

function evalSimple(req, session) {
  // spec.requires: 'key' | '!key' | {key, value} | {key, gt}
  if (typeof req === 'string') return req.startsWith('!') ? !session.get(req.slice(1)) : Boolean(session.get(req));
  if (req.gt !== undefined) return Number(session.get(req.key)) > req.gt;
  return String(session.get(req.key)) === String(req.value);
}

// ------------------------------------------------------------------ slider
function slider(spec, f, ctx) {
  const k = f.key, s = ctx.session;
  const fac = displayFactor(f);
  const range = h('input', { type: 'range', step: (f.step || 1) });
  const fill = h('div', { class: 'fill' });
  const mark = h('div', { class: 'stock', hidden: true });
  const num = h('input', { class: 'input sm num', type: 'number', 'aria-label': fieldText(f).label, step: (f.step || 1) * fac });
  const unit = f.unit && f.unit !== '%' ? f.unit : (fac === 100 ? '%' : (f.unit || ''));
  const unitEl = unit ? h('span', { class: 'dim', style: { fontSize: 'var(--fs-sm)', width: unit.length > 1 ? '24px' : '14px' } }, unit) : null;
  const sub = h('div', { class: 'ctl-sub', hidden: true });
  const rail = h('div', { class: 'slider' }, h('div', { class: 'rail' }), fill, mark, range);
  const row = h('div', { class: 'ctl-row' }, rail, num, unitEl);
  const c = chrome(spec, f, ctx, [k], h('div', null, row, sub));
  c.names(range);
  const mx = () => (spec.max != null ? spec.max : dynMax(f, s));
  const mn = () => (spec.min != null ? spec.min : f.min);

  const commit = (v, coalesce) => s.set(k, v, { coalesce: coalesce ? `s:${k}` : '', label: fieldText(f).label });
  range.addEventListener('input', () => { commit(Number(range.value), true); });
  num.addEventListener('change', () => {
    const v = clamp(fromDisplay(f, parseFloat(num.value)), mn(), mx());
    if (Number.isFinite(v)) commit(v, false);
    refresh();
  });
  num.addEventListener('keydown', e => { if (e.key === 'Enter') num.blur(); });

  function refresh() {
    const lo = mn(), hi = mx();
    range.min = String(lo); range.max = String(hi);
    const v = Number(s.get(k));
    range.value = String(v); /* also while it has the focus: undo must move it */
    if (document.activeElement !== num) { num.value = String(toDisplay(f, v)); num.min = String(toDisplay(f, lo)); num.max = String(toDisplay(f, hi)); }
    const pct = hi > lo ? clamp((v - lo) / (hi - lo), 0, 1) * 100 : 0;
    fill.style.width = `${pct}%`;
    const d = Number(stock(k));
    if (Number.isFinite(d) && hi > lo && d >= lo && d <= hi) { mark.hidden = false; mark.style.left = `${(d - lo) / (hi - lo) * 100}%`; } else mark.hidden = true;
    if (f.zeroLabel && v === 0) { sub.hidden = false; sub.textContent = `= ${optionLabel(f.zeroLabel)}`; } else sub.hidden = true;
    c.state();
  }
  return { el: c.el, refresh, keys: [k] };
}

// ------------------------------------------------------------------ switch
function toggle(spec, f, ctx) {
  const k = f.key, s = ctx.session;
  const input = h('input', { type: 'checkbox', role: 'switch' });
  const sw = h('label', { class: 'switch' }, input, h('span', { class: 'track' }), h('span', { class: 'thumb' }));
  const c = chrome(spec, f, ctx, [k], null, { inline: true });
  c.el.querySelector('.ctl-top').append(sw);
  c.names(input);
  input.addEventListener('change', () => s.set(k, input.checked, { label: fieldText(f).label }));
  function refresh() { input.checked = Boolean(s.get(k)); c.state(); }
  return { el: c.el, refresh, keys: [k] };
}

// ------------------------------------------------------------------ segmented / select / option grid
function segmented(spec, f, ctx) {
  const k = f.key, s = ctx.session;
  const opts = optionsOf(f, spec);
  const btns = opts.map(o => h('button', { type: 'button', 'aria-pressed': 'false', dataset: { v: o.value }, onClick: () => {
    const raw = f.type === 'bool' ? o.value === 'true' : o.value;
    s.set(k, raw, { label: fieldText(f).label });
  } }, o.label));
  const seg = h('div', { class: 'seg full' }, btns);
  const c = chrome(spec, f, ctx, [k], seg);
  c.names(seg);
  function refresh() {
    const cur = String(s.get(k));
    btns.forEach(b => b.setAttribute('aria-pressed', b.dataset.v === cur ? 'true' : 'false'));
    c.state();
  }
  return { el: c.el, refresh, keys: [k] };
}

function select(spec, f, ctx) {
  const k = f.key, s = ctx.session;
  const opts = optionsOf(f, spec);
  const sel = h('select', { class: 'select', 'aria-label': fieldText(f).label }, opts.map(o => h('option', { value: o.value }, o.label)));
  sel.addEventListener('change', () => s.set(k, sel.value, { label: fieldText(f).label }));
  const c = chrome(spec, f, ctx, [k], sel);
  c.names(sel);
  function refresh() { const cur = String(s.get(k)); if (![...sel.options].some(o => o.value === cur)) sel.append(h('option', { value: cur }, cur)); sel.value = cur; c.state(); }
  return { el: c.el, refresh, keys: [k] };
}

function optgrid(spec, f, ctx) {
  const k = f.key, s = ctx.session;
  const opts = optionsOf(f, spec);
  const btns = opts.map(o => h('button', { type: 'button', class: 'opt', 'aria-pressed': 'false', dataset: { v: o.value }, onClick: () => s.set(k, o.value, { label: fieldText(f).label }) },
    spec.glyph ? spec.glyph(o.value) : null, h('span', null, o.label)));
  const box = h('div', { class: 'opt-grid' }, btns);
  const c = chrome(spec, f, ctx, [k], box);
  c.names(box);
  function refresh() { const cur = String(s.get(k)); btns.forEach(b => b.setAttribute('aria-pressed', b.dataset.v === cur ? 'true' : 'false')); c.state(); }
  return { el: c.el, refresh, keys: [k] };
}

// ------------------------------------------------------------------ colour
const labelOfColor = v => (v ? v.toUpperCase() : t('color.stock'));

function colorField(spec, f, ctx) {
  const k = f.key, s = ctx.session;
  const sw = h('span', { class: 'sw' });
  const hex = h('span', { class: 'hex' });
  const btn = h('button', { class: 'colorbtn', type: 'button' }, sw, hex, icon('chevD', 15));
  const quick = spec.quick === false ? null : h('div', { class: 'swatches' });
  const c = chrome(spec, f, ctx, [k], h('div', { class: 'col', style: { gap: '8px' } }, btn, quick));
  c.names(btn); /* "Frame colour #5B9BFF" */
  btn.addEventListener('click', () => openColorPicker(btn, {
    value: s.get(k) || '', allowEmpty: f.empty !== false && f.empty !== undefined ? Boolean(f.empty) : false,
    palette: ctx.palette ? ctx.palette() : [], swatches: spec.swatches,
    onChange: v => s.set(k, v, { coalesce: `c:${k}`, label: fieldText(f).label }),
  }));
  if (quick) {
    (spec.swatches || DEFAULT_SWATCHES).forEach(col => quick.append(h('button', { class: 'swatch', type: 'button', style: { background: col }, title: col, 'aria-label': col, dataset: { c: col }, onClick: () => s.set(k, col, { label: fieldText(f).label }) })));
    if (f.empty) quick.prepend(h('button', { class: 'swatch none', type: 'button', title: t('color.stock'), 'aria-label': t('color.stock'), dataset: { c: '' }, onClick: () => s.set(k, '', { label: fieldText(f).label }) }));
  }
  function refresh() {
    const v = s.get(k) || '';
    sw.style.background = v ? '' : 'repeating-conic-gradient(var(--bg-4) 0 25%, transparent 0 50%) 50% / 8px 8px';
    if (v) sw.style.backgroundColor = v; // only ever a colour, never the url(...) of someone else's theme
    hex.textContent = labelOfColor(v);
    if (quick) markSwatch(quick, v);
    c.state();
  }
  return { el: c.el, refresh, keys: [k] };
}

/** R/G/B + alpha + on-switch (focus line / glow) */
function colorGroup(spec, ctx) {
  const g = F.colorGroups.find(x => x.id === spec.group);
  const s = ctx.session;
  const keys = [...g.keys, g.alphaKey, g.toggleKey].filter(Boolean);
  const f0 = field(g.keys[0]);
  const sw = h('span', { class: 'sw' });
  const hex = h('span', { class: 'hex' });
  const btn = h('button', { class: 'colorbtn', type: 'button' }, sw, hex, icon('chevD', 15));
  const body = h('div', { class: 'col', style: { gap: '10px' } });
  const fakeSpec = { ...spec, label: spec.label || g.label };
  const switchWrap = toggle({ ...fakeSpec, label: spec.label || g.label }, field(g.toggleKey), ctx);
  const alphaSpec = g.alphaKey ? slider({ label: t('common.opacity') }, field(g.alphaKey), ctx) : null;
  body.append(btn);
  if (alphaSpec) body.append(alphaSpec.el);
  const quick = h('div', { class: 'swatches' }, DEFAULT_SWATCHES.slice(0, 7).map(col => h('button', { class: 'swatch', type: 'button', style: { background: col }, title: col, 'aria-label': col, dataset: { c: col }, onClick: () => { s.patch({ ...groupPatch(g, col), [g.toggleKey]: true }, { label: g.label }); } })));
  body.append(quick);
  btn.addEventListener('click', () => openColorPicker(btn, {
    value: groupColor(g, s.settings), palette: ctx.palette ? ctx.palette() : [],
    onChange: v => s.patch({ ...groupPatch(g, v), [g.toggleKey]: true }, { coalesce: `g:${g.id}`, label: g.label }),
  }));
  const wrap = h('div', { class: 'col', style: { gap: '12px' } }, switchWrap.el, body);
  function refresh() {
    const col = groupColor(g, s.settings);
    sw.style.background = col; hex.textContent = col.toUpperCase();
    btn.setAttribute('aria-label', `${fakeSpec.label || fieldText(f0).label}: ${col.toUpperCase()}`);
    markSwatch(quick, col);
    switchWrap.refresh();
    alphaSpec && alphaSpec.refresh();
    body.style.display = s.get(g.toggleKey) ? '' : 'none';
  }
  void f0;
  return { el: wrap, refresh, keys };
}

// ------------------------------------------------------------------ text / number
function textField(spec, f, ctx) {
  const k = f.key, s = ctx.session;
  const input = h('input', { class: 'input', type: 'text', spellcheck: 'false', autocomplete: 'off' });
  input.addEventListener('change', () => s.set(k, input.value, { label: fieldText(f).label }));
  const c = chrome(spec, f, ctx, [k], input);
  c.names(input);
  function refresh() { if (document.activeElement !== input) input.value = String(s.get(k) ?? ''); c.state(); }
  return { el: c.el, refresh, keys: [k] };
}

function numberField(spec, f, ctx) {
  const k = f.key, s = ctx.session;
  const input = h('input', { class: 'input num', type: 'number', step: f.step || 1 });
  input.addEventListener('change', () => s.set(k, Number(input.value), { label: fieldText(f).label }));
  const c = chrome(spec, f, ctx, [k], h('div', { class: 'ctl-row' }, input, f.unit ? h('span', { class: 'dim' }, f.unit) : null));
  c.names(input);
  function refresh() { if (document.activeElement !== input) input.value = String(s.get(k)); c.state(); }
  return { el: c.el, refresh, keys: [k] };
}

// ------------------------------------------------------------------ files (wallpaper, overlay, icons, fonts)
/* one music preview at a time ("Listen" next to the Home music); it stops when the view changes */
let player = null;
export function stopPlayer() {
  if (!player) return;
  const p = player;
  player = null;
  try { p.audio.pause(); p.audio.removeAttribute('src'); p.audio.load(); } catch { /* already gone */ }
  p.done();
}
window.addEventListener('hashchange', stopPlayer);
function fileField(spec, f, ctx) {
  const k = f.key, s = ctx.session, kind = f.fileKind;
  const music = k === 'homeMusic';                 /* made into an MP4 before the upload (views/editor.js) */
  const accept = music ? MUSIC_ACCEPT : (f.accept || []);
  const pic = h('div', { class: 'pic' });
  const name = h('b', null);
  const meta = h('small', null);
  const bar = h('div', { class: 'progress', hidden: true }, h('i'));
  const input = h('input', { type: 'file', hidden: true, accept: accept.join(',') });
  const choose = h('button', { class: 'btn sm', type: 'button', onClick: () => input.click() }, icon('upload'), t('asset.choose'));
  const clearBtn = h('button', { class: 'btn sm ghost', type: 'button', onClick: () => {
    if (music && s.music) s.music.ctrl.abort();   /* a running conversion would set the music again */
    s.patch({ [k]: undefined, ...(spec.enableKey ? { [spec.enableKey]: false } : {}) }, { label: fieldText(f).label });
  } }, icon('trash'), t('common.remove'));
  const listen = music ? h('button', { class: 'btn sm ghost', type: 'button', onClick: () => togglePlay() }, icon('play'), h('span', null, t('music.listen'))) : null;
  const card = h('div', { class: 'asset' }, pic, h('div', { class: 'info' }, name, meta, bar, h('div', { class: 'row', style: { marginTop: '8px' } }, choose, listen, clearBtn)), input);
  function setPlaying(on) {
    if (!listen) return;
    listen.replaceChildren(icon(on ? 'x' : 'play'), h('span', null, t(on ? 'music.stop' : 'music.listen')));
    listen.setAttribute('aria-pressed', on ? 'true' : 'false');
  }
  function togglePlay() {
    if (player && player.owner === listen) { stopPlayer(); return; }
    const v = String(s.get(k) || '');
    if (!v) return;
    stopPlayer();
    const a = new Audio(s.assetUrl(kind, v));
    a.volume = clamp(Number(s.get('homeMusicVolume')), 0, 1) || 0;
    player = { audio: a, owner: listen, file: v, done: () => setPlaying(false) };
    a.addEventListener('ended', stopPlayer);
    /* stopped before it started: neither "Stop" nor an error */
    const mine = () => player && player.audio === a;
    a.play().then(() => { if (mine()) setPlaying(true); })
      .catch(() => { if (mine()) { stopPlayer(); toast(t('music.cannotPlay'), { kind: 'err' }); } });
  }
  const c = chrome(spec, f, ctx, [k], card);
  c.names(card);
  const showProgress = p => { bar.classList.remove('indeterminate'); bar.firstChild.style.width = `${Math.round(p * 100)}%`; };
  const endProgress = () => { bar.hidden = true; bar.firstChild.style.width = '0'; choose.disabled = false; input.value = ''; };
  let busy = false;
  async function take(file) {
    if (!file || busy) return;
    busy = true;
    bar.hidden = false; bar.classList.add('indeterminate'); choose.disabled = true;
    try {
      const saved = await ctx.upload({ ...spec, key: k, kind }, file, p => { if (p != null) showProgress(p); });
      if (saved) s.patch({ [k]: saved, ...(spec.enableKey ? { [spec.enableKey]: true } : {}) }, { label: fieldText(f).label });
    } catch (e) { if (e && e.code !== 'aborted') toast(errText(e), { kind: 'err' }); }
    finally { busy = false; endProgress(); }
  }
  if (music) {
    /* this control was built again (another category, language) while the music is made: show that one,
       and a song still playing from the old control stops (its Stop button is gone) */
    stopPlayer();
    if (s.music) {
      bar.hidden = false; bar.classList.add('indeterminate'); choose.disabled = true;
      const job = s.music;
      /* this control can be rebuilt (category/language change) many times while one conversion
         runs; a subscriber whose own card left the DOM removes itself instead of piling up */
      const sub = p => {
        if (!card.isConnected) { job.subs.delete(sub); return; }
        if (p == null) endProgress(); else showProgress(p);
      };
      job.subs.add(sub);
    }
  }
  input.addEventListener('change', () => take(input.files[0]));
  card.addEventListener('dragover', e => { e.preventDefault(); card.classList.add('over'); });
  card.addEventListener('dragleave', () => card.classList.remove('over'));
  card.addEventListener('drop', e => { e.preventDefault(); e.stopPropagation(); card.classList.remove('over'); take(e.dataTransfer.files[0]); });
  function refresh() {
    const v = String(s.get(k) || '');
    card.classList.toggle('filled', Boolean(v));
    clearBtn.hidden = !v;
    choose.lastChild.textContent = v ? t('asset.replace') : t('asset.choose');
    name.textContent = v || t('asset.none');
    const a = s.assets.find(x => x.kind === kind && x.file === v);
    meta.textContent = a ? formatBytes(a.size) : (v ? '' : accept.join('  ').toUpperCase().replace(/\./g, ''));
    if (listen) {
      listen.hidden = !v;
      if (player && player.owner === listen) {
        if (player.file !== v) stopPlayer(); else player.audio.volume = clamp(Number(s.get('homeMusicVolume')), 0, 1) || 0;
      }
    }
    /* rebuilt only when the file changes: refresh runs on every edit, and a new
       <video> each time made the thumbnail flicker and reload while dragging */
    const sig = `${v}|${s.assetVersion}`;
    if (pic.dataset.sig === sig) { c.state(); return; }
    pic.dataset.sig = sig;
    pic.replaceChildren();
    pic.style.backgroundImage = '';
    if (v && music) pic.append(icon('music'));
    else if (v && /\.(png|jpe?g|webp|gif)$/i.test(v)) pic.style.backgroundImage = `url("${s.assetUrl(kind, v)}")`;
    else if (v && /\.mp4$/i.test(v)) pic.append(h('video', { src: s.assetUrl(kind, v), muted: true, preload: 'metadata', playsinline: true }));
    else if (v && kind === 'fonts') pic.append(h('span', { style: { fontSize: '26px', fontWeight: '600', color: 'var(--text)' } }, 'Aa'));
    else pic.append(icon(kind === 'fonts' ? 'type' : 'image'));
    c.state();
  }
  return { el: c.el, refresh, keys: [k] };
}

// ------------------------------------------------------------------ font (the PS5's, the Studio's, upload)
function fontField(spec, f, ctx) {
  const k = f.key, s = ctx.session;
  const sel = h('select', { class: 'select', 'aria-label': fieldText(f).label });
  const fileInput = h('input', { type: 'file', hidden: true, accept: '.otf,.ttf,.ttc' });
  const up = h('button', { class: 'btn sm', type: 'button', onClick: () => fileInput.click() }, icon('upload'), t('font.upload'));
  const look = h('button', { class: 'btn sm', type: 'button', onClick: async () => { const font = await pickFont(String(s.get(k) || '')); if (font) take(font); } }, icon('type'), t('font.gallery'));
  const c = chrome(spec, f, ctx, [k], h('div', { class: 'col', style: { gap: '8px' } }, sel, h('div', { class: 'row', style: { flexWrap: 'wrap' } }, look, up), fileInput));
  c.names(sel);
  const build = () => {
    const cur = String(s.get(k) || '');
    const sys = optionsOf(f, {});
    const own = s.assets.filter(a => a.kind === 'fonts').map(a => a.file);
    const group = (label, list) => (list.length ? [h('optgroup', { label }, list)] : []);
    const opt = (value, label) => h('option', { value }, label);
    look.hidden = !bundledFonts().length;
    sel.replaceChildren(opt('', t('font.stock')),
      ...group(t('font.ours'), bundledFonts().map(x => opt(x.files[0].file, x.name))),
      ...group(t('font.ps5'), sys.filter(o => o.value !== '').map(o => opt(o.value, o.label))),
      ...group(t('font.yours'), own.filter(x => !bundledFont(x) && !sys.some(o => o.value === x)).map(x => opt(x, x))));
    if (cur && ![...sel.options].some(o => o.value === cur)) sel.append(h('option', { value: cur }, cur));
    sel.value = cur;
  };
  /* one of the Studio's fonts: its files go into the theme first, then the field points at them */
  async function take(font) {
    sel.disabled = look.disabled = true;
    try { s.set(k, await takeBundledFont(s, font), { label: fieldText(f).label }); }
    catch (e) { if (e.code !== 'aborted') { toast(t('font.failed', { name: font.name }), { kind: 'err' }); console.warn(e); } build(); }
    finally { sel.disabled = look.disabled = false; }
  }
  sel.addEventListener('change', () => {
    const font = bundledFont(sel.value);
    if (font) take(font); else s.set(k, sel.value, { label: fieldText(f).label });
  });
  if (!bundledFonts().length) loadBundledFonts().then(build, e => console.warn(e));
  fileInput.addEventListener('change', async () => {
    const file = fileInput.files[0];
    if (!file) return;
    up.classList.add('busy');
    try {
      const saved = await ctx.upload({ ...spec, key: k, kind: 'fonts' }, file, () => {});
      if (saved) s.set(k, saved, { label: fieldText(f).label });
    } catch (e) { if (e.code !== 'aborted') toast(errText(e), { kind: 'err' }); }
    finally { up.classList.remove('busy'); fileInput.value = ''; }
  });
  function refresh() { build(); c.state(); }
  return { el: c.el, refresh, keys: [k] };
}

// ------------------------------------------------------------------ public
export function buildControl(spec, ctx) {
  if (spec.kind === 'note') {
    const el = h('div', { class: 'hint-box' }, icon('info'), h('div', null, spec.text || t(spec.textKey)));
    return { el, refresh() {}, keys: [] };
  }
  if (spec.kind === 'custom') return spec.build(ctx);
  if (spec.group) return colorGroup(spec, ctx);
  const f = field(spec.key);
  if (!f) { console.warn('[controls] unknown field', spec.key); return null; }
  const kind = spec.kind || inferKind(f);
  switch (kind) {
    case 'slider': return slider(spec, f, ctx);
    case 'switch': return toggle(spec, f, ctx);
    case 'segmented': return segmented(spec, f, ctx);
    case 'select': return select(spec, f, ctx);
    case 'optgrid': return optgrid(spec, f, ctx);
    case 'color': return colorField(spec, f, ctx);
    case 'file': return fileField(spec, f, ctx);
    case 'font': return fontField(spec, f, ctx);
    case 'number': return numberField(spec, f, ctx);
    default: return textField(spec, f, ctx);
  }
}

export { normalize };
