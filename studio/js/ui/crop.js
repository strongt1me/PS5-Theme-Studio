// Picture cropper: any image -> a fixed output size. Used for wallpapers (1920×1080 JPEG) and for the covers
// (PNG at the size of each format). Skips the dialog when the picture already has the right shape.

import { h, clamp } from '../util.js';
import { t } from '../i18n.js';
import { openDialog } from './kit.js';
import { canvasToBlob } from '../gfx.js';

const DARK = '#05070c';
const MAX_SIDE = 6000;      // larger pictures are scaled down when they are read

/** An image file as a canvas with its EXIF orientation applied (phone photos stand upright). */
export async function decodeOriented(blob, maxSide = MAX_SIDE) {
  let bmp;
  try { bmp = await createImageBitmap(blob, { imageOrientation: 'from-image' }); }
  catch { bmp = await createImageBitmap(blob); }
  const k = Math.min(1, maxSide / Math.max(bmp.width, bmp.height));
  const cv = document.createElement('canvas');
  cv.width = Math.max(1, Math.round(bmp.width * k));
  cv.height = Math.max(1, Math.round(bmp.height * k));
  const g = cv.getContext('2d');
  g.imageSmoothingQuality = 'high';
  g.drawImage(bmp, 0, 0, cv.width, cv.height);
  bmp.close && bmp.close();
  return cv;
}

/** does the picture have see-through parts? (looks at a 64 × 64 copy) */
export function hasAlpha(cv) {
  const s = document.createElement('canvas');
  s.width = 64; s.height = 64;
  const g = s.getContext('2d', { willReadFrequently: true });
  g.drawImage(cv, 0, 0, 64, 64);
  const d = g.getImageData(0, 0, 64, 64).data;
  for (let i = 3; i < d.length; i += 4) if (d[i] < 250) return true;
  return false;
}

/** a smaller copy for the preview in the dialog */
function previewOf(cv, max = 1400) {
  const k = Math.min(1, max / Math.max(cv.width, cv.height));
  if (k === 1) return cv;
  const p = document.createElement('canvas');
  p.width = Math.round(cv.width * k); p.height = Math.round(cv.height * k);
  const g = p.getContext('2d');
  g.imageSmoothingQuality = 'high';
  g.drawImage(cv, 0, 0, p.width, p.height);
  return p;
}

/** PNG; a big opaque picture falls back to JPEG so the upload stays small. Returns a Blob. */
async function encode(cv, { mime, quality, alpha }) {
  if (mime === 'image/jpeg') return canvasToBlob(cv, mime, quality);
  const png = await canvasToBlob(cv, 'image/png');
  return !alpha && png.size > 10 * 1024 * 1024 ? canvasToBlob(cv, 'image/jpeg', 0.92) : png;
}

/**
 * Crop `file` to outW × outH. Returns a Blob, or null when the dialog was cancelled.
 *   auto        no dialog: the picture is cut to fill the output
 *   allowAlpha  tile pictures: offer "keep see-through parts" when the picture has them
 *   mime        'image/png' (default) or 'image/jpeg'
 *   title, help(w, h)  texts of the dialog; alphaLabel / alphaNote for the see-through switch
 */
export async function cropImage(file, { outW, outH, title, help, mime = 'image/png', quality = 0.92, background = DARK, allowAlpha = false, auto = false, alphaLabel = '', alphaNote = '' } = {}) {
  const src = await decodeOriented(file);
  const K = outH / outW, RATIO = outW / outH;
  const iw = src.width, ih = src.height;
  const alphaPic = allowAlpha && hasAlpha(src);
  let keepAlpha = false;

  // view: the picture placed in output space; x / scale as fractions of the output width, y of the output height
  const place0 = fit => {
    const s = (fit ? Math.min : Math.max)(1 / iw, K / ih);
    return { scale: s, x: (1 - iw * s) / 2, y: (K - ih * s) / 2 / K };
  };
  const render = view => {
    const cv = document.createElement('canvas');
    cv.width = outW; cv.height = outH;
    const g = cv.getContext('2d');
    if (!keepAlpha) { g.fillStyle = background; g.fillRect(0, 0, outW, outH); }
    g.imageSmoothingQuality = 'high';
    g.drawImage(src, view.x * outW, view.y * outH, iw * view.scale * outW, ih * view.scale * outW);
    return encode(cv, { mime, quality, alpha: keepAlpha });
  };

  const already = Math.abs(iw / ih - RATIO) < 0.012 && !alphaPic;
  if (auto || already) return render(place0(false));

  // dialog
  const MAXW = 600, MAXH = 400;
  const VW = Math.round(Math.min(MAXW, MAXH / K)), VH = Math.round(VW * K);
  let view = place0(false);
  const base = view.scale;
  const stage = h('div', { class: 'crop-stage', tabindex: 0, 'aria-label': title, style: { width: `${VW}px`, height: `${VH}px`, backgroundColor: background } });
  const pic = previewOf(src);
  pic.className = 'crop-pic';
  stage.append(pic);
  const zoom = h('input', { type: 'range', min: 100, max: 400, value: 100, step: 1, style: { flex: 1 }, 'aria-label': t('crop.zoom') });
  const placeNow = () => {
    pic.style.width = `${iw * view.scale * VW}px`;
    pic.style.height = `${ih * view.scale * VW}px`;
    pic.style.left = `${view.x * VW}px`;
    pic.style.top = `${view.y * VH}px`;
  };
  const clampView = () => {
    const w = iw * view.scale, hh = (ih * view.scale) / K;
    view.x = w >= 1 ? clamp(view.x, 1 - w, 0) : clamp(view.x, 0, 1 - w);
    view.y = hh >= 1 ? clamp(view.y, 1 - hh, 0) : clamp(view.y, 0, 1 - hh);
  };
  const zoomAt = (factor, cx = 0.5, cy = 0.5) => {
    const old = view.scale;
    view.scale = clamp(factor * base, base * 0.25, base * 4);
    const k = view.scale / old;
    view.x = cx - (cx - view.x) * k;
    view.y = cy - (cy - view.y) * k;
    clampView(); placeNow();
    zoom.value = String(Math.round(view.scale / base * 100));
  };
  let drag = null;
  stage.addEventListener('pointerdown', e => { stage.setPointerCapture(e.pointerId); drag = { x: e.clientX, y: e.clientY, vx: view.x, vy: view.y }; stage.classList.add('drag'); });
  stage.addEventListener('pointermove', e => { if (!drag) return; view.x = drag.vx + (e.clientX - drag.x) / VW; view.y = drag.vy + (e.clientY - drag.y) / VH; clampView(); placeNow(); });
  stage.addEventListener('pointerup', () => { drag = null; stage.classList.remove('drag'); });
  stage.addEventListener('wheel', e => { e.preventDefault(); const b = stage.getBoundingClientRect(); zoomAt((view.scale / base) * (e.deltaY < 0 ? 1.08 : 1 / 1.08), (e.clientX - b.left) / VW, (e.clientY - b.top) / VH); }, { passive: false });
  stage.addEventListener('keydown', e => {
    const step = 0.03;
    if (e.key === 'ArrowLeft') view.x += step;
    else if (e.key === 'ArrowRight') view.x -= step;
    else if (e.key === 'ArrowUp') view.y += step;
    else if (e.key === 'ArrowDown') view.y -= step;
    else if (e.key === '+' || e.key === '=') return void (e.preventDefault(), zoomAt(view.scale / base * 1.1));
    else if (e.key === '-') return void (e.preventDefault(), zoomAt(view.scale / base / 1.1));
    else return;
    e.preventDefault(); clampView(); placeNow();
  });
  zoom.addEventListener('input', () => zoomAt(Number(zoom.value) / 100));
  placeNow();

  const alpha = alphaPic ? h('label', { class: 'row crop-alpha' },
    h('span', { class: 'switch' }, h('input', { type: 'checkbox', role: 'switch', onChange: e => { keepAlpha = e.target.checked; stage.classList.toggle('alpha', keepAlpha); } }), h('span', { class: 'track' }), h('span', { class: 'thumb' })),
    h('span', { class: 'grow' }, h('b', { style: { fontWeight: 560 } }, alphaLabel), h('span', { class: 'ctl-note', style: { display: 'block' } }, alphaNote))) : null;

  const body = h('div', { class: 'col', style: { gap: '14px' } },
    h('p', { class: 'muted' }, help ? help(iw, ih) : ''),
    stage,
    h('div', { class: 'row' }, h('span', { class: 'dim' }, t('crop.zoom')), zoom,
      h('button', { class: 'btn sm', type: 'button', onClick: () => { view = place0(false); placeNow(); zoom.value = '100'; } }, t('crop.fill')),
      h('button', { class: 'btn sm', type: 'button', onClick: () => { view = place0(true); placeNow(); zoom.value = String(Math.round(view.scale / base * 100)); } }, t('crop.fit'))),
    alpha);
  const dlg = openDialog({
    title, body, size: 'wide',
    actions: [{ label: t('common.cancel'), kind: 'ghost', value: null }, { label: t('crop.use'), kind: 'primary', value: 'ok', autofocus: true }],
  });
  const res = await dlg.result;
  return res === 'ok' ? render(view) : null;
}

/** returns a Blob (1920×1080 jpeg) or null when cancelled. */
export function cropWallpaper(file) {
  return cropImage(file, { outW: 1920, outH: 1080, mime: 'image/jpeg', title: t('crop.title'), help: (w, hh) => t('crop.help', { w, h: hh }) });
}

/** A logo as a transparent PNG: longest side at most `maxSide`, empty (transparent) edges trimmed. */
export async function logoImage(file, maxSide = 1024) {
  const src = await decodeOriented(file, maxSide);
  const w = src.width, hh = src.height;
  const d = src.getContext('2d', { willReadFrequently: true }).getImageData(0, 0, w, hh).data;
  let x0 = w, y0 = hh, x1 = -1, y1 = -1;
  for (let y = 0; y < hh; y++) {
    for (let x = 0; x < w; x++) {
      if (d[(y * w + x) * 4 + 3] > 8) { if (x < x0) x0 = x; if (x > x1) x1 = x; if (y < y0) y0 = y; if (y > y1) y1 = y; }
    }
  }
  if (x1 < 0) return canvasToBlob(src, 'image/png');           // nothing visible: keep it as it is
  const out = document.createElement('canvas');
  out.width = x1 - x0 + 1; out.height = y1 - y0 + 1;
  out.getContext('2d').drawImage(src, x0, y0, out.width, out.height, 0, 0, out.width, out.height);
  return canvasToBlob(out, 'image/png');
}
