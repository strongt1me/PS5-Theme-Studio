// Colour picker popover: saturation/value square, hue bar, hex field, eyedropper, swatches and palette chips.

import { h, clamp, hexToRgb, rgbToHex, rgbToHsv, hsvToRgb } from '../util.js';
import { icon } from '../icons.js';
import { t } from '../i18n.js';
import { popover } from './kit.js';

export const DEFAULT_SWATCHES = ['#ffffff', '#5b9bff', '#8b7bff', '#2dd4bf', '#ffcf5a', '#ff7a59', '#ff5fa8', '#000000'];

/** The swatch of the colour in use gets its ring, and says so to a screen reader. */
export function markSwatch(box, col) {
  box.querySelectorAll('.swatch').forEach(b => {
    const on = (b.dataset.c || '').toLowerCase() === String(col || '').toLowerCase();
    b.classList.toggle('on', on); b.setAttribute('aria-pressed', String(on));
  });
}

function drag(el, fn) {
  el.addEventListener('pointerdown', e => {
    e.preventDefault();
    el.setPointerCapture(e.pointerId);
    const r = () => el.getBoundingClientRect();
    const go = ev => { const b = r(); fn(clamp((ev.clientX - b.left) / b.width, 0, 1), clamp((ev.clientY - b.top) / b.height, 0, 1)); };
    go(e);
    const mv = ev => go(ev);
    const up = () => { el.removeEventListener('pointermove', mv); el.removeEventListener('pointerup', up); };
    el.addEventListener('pointermove', mv);
    el.addEventListener('pointerup', up);
  });
}

/**
 * opts: { value:'#rrggbb'|'', allowEmpty, swatches:[hex], palette:[hex] (from wallpaper), onChange(hex|''), onClose() }
 */
export function openColorPicker(anchor, opts) {
  const start = hexToRgb(opts.value) || { r: 255, g: 255, b: 255 };
  let hsv = rgbToHsv(start.r, start.g, start.b);
  return popover(anchor, (el, p) => {
    const sv = h('div', { class: 'cp-sv', tabindex: 0, role: 'slider', 'aria-label': t('color.pick'), 'aria-valuemin': 0, 'aria-valuemax': 100 }, h('i'));
    const hue = h('div', { class: 'cp-h', tabindex: 0, role: 'slider', 'aria-label': t('color.hue') }, h('i'));
    const hex = h('input', { class: 'input sm', value: opts.value || '', maxlength: 7, spellcheck: 'false', 'aria-label': 'Hex', placeholder: '#rrggbb' });
    const prev = h('span', { class: 'sw', style: { width: '30px', height: '30px', borderRadius: '8px', border: '1px solid var(--line-3)', flex: 'none' } });

    const current = () => { const c = hsvToRgb(hsv.h, hsv.s, hsv.v); return rgbToHex(c.r, c.g, c.b); };
    const paint = (writeHex = true) => {
      const c = current();
      sv.style.setProperty('--h', Math.round(hsv.h));
      sv.firstChild.style.left = `${hsv.s * 100}%`;
      sv.firstChild.style.top = `${(1 - hsv.v) * 100}%`;
      sv.firstChild.style.background = c;
      hue.firstChild.style.left = `${hsv.h / 360 * 100}%`;
      hue.firstChild.style.background = `hsl(${hsv.h} 100% 50%)`;
      prev.style.background = c;
      if (writeHex) hex.value = c;
      sv.setAttribute('aria-valuenow', String(Math.round(hsv.s * 100)));
      sv.setAttribute('aria-valuetext', c.toUpperCase());
      hue.setAttribute('aria-valuemin', '0'); hue.setAttribute('aria-valuemax', '359');
      hue.setAttribute('aria-valuenow', String(Math.round(hsv.h)));
    };
    const emit = () => { paint(); opts.onChange(current()); };
    drag(sv, (x, y) => { hsv.s = x; hsv.v = 1 - y; emit(); });
    drag(hue, x => { hsv.h = x * 359.99; emit(); });
    /* keyboard: arrows move the point (Shift = bigger steps) */
    const keys = (el, fn) => el.addEventListener('keydown', e => {
      const d = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] }[e.key];
      if (!d) return;
      e.preventDefault();
      fn(d[0] * (e.shiftKey ? 0.1 : 0.02), d[1] * (e.shiftKey ? 0.1 : 0.02));
      emit();
    });
    keys(sv, (dx, dy) => { hsv.s = clamp(hsv.s + dx, 0, 1); hsv.v = clamp(hsv.v - dy, 0, 1); });
    keys(hue, (dx, dy) => { hsv.h = clamp(hsv.h + (dx || -dy) * 360, 0, 359.99); });
    const setHex = v => {
      const c = hexToRgb(v);
      if (!c) return false;
      hsv = rgbToHsv(c.r, c.g, c.b);
      emit();
      return true;
    };
    hex.addEventListener('change', () => { if (!setHex(hex.value)) paint(); });
    hex.addEventListener('keydown', e => { if (e.key === 'Enter') { setHex(hex.value); hex.blur(); } });

    const row = h('div', { class: 'cp-fields' }, prev, hex);
    if (window.EyeDropper) {
      row.append(h('button', { class: 'btn icon sm', type: 'button', 'data-tip': t('color.eyedropper'), 'aria-label': t('color.eyedropper'), onClick: async () => {
        try { const r = await new window.EyeDropper().open(); setHex(r.sRGBHex); } catch { /* cancelled */ }
      } }, icon('wand')));
    }

    const sw = list => h('div', { class: 'swatches' }, list.map(c => h('button', {
      class: 'swatch', type: 'button', style: { background: c }, title: c, 'aria-label': c, onClick: () => setHex(c),
    })));

    el.append(h('div', { class: 'cp' }, sv, hue, row));
    if (opts.palette && opts.palette.length) el.firstChild.append(h('div', { class: 'cp-pal' }, h('small', null, t('color.fromWallpaper')), sw(opts.palette)));
    el.firstChild.append(h('div', { class: 'cp-pal' }, h('small', null, t('color.swatches')), sw(opts.swatches || DEFAULT_SWATCHES)));
    if (opts.allowEmpty) el.firstChild.append(h('button', { class: 'btn sm subtle', type: 'button', onClick: () => { opts.onChange(''); p.close(); } }, icon('reset'), opts.stockLabel || t('color.stock')));
    paint(!!opts.value);
    setTimeout(() => p.place(), 0);
  }, { onClose: opts.onClose });
}
