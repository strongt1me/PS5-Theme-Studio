// Wallpaper cropper: any image -> 1920×1080 JPEG. Skips the dialog when the picture is already 16:9.

import { h, clamp, loadImage } from '../util.js';
import { t } from '../i18n.js';
import { openDialog } from './kit.js';
import { canvasToBlob } from '../gfx.js';

const OUT_W = 1920, OUT_H = 1080, RATIO = OUT_W / OUT_H;

async function render(img, view) {
  const cv = document.createElement('canvas');
  cv.width = OUT_W; cv.height = OUT_H;
  const g = cv.getContext('2d');
  g.fillStyle = '#05070c';
  g.fillRect(0, 0, OUT_W, OUT_H);
  g.imageSmoothingQuality = 'high';
  g.drawImage(img, view.x * OUT_W, view.y * OUT_H, img.naturalWidth * view.scale * OUT_W, img.naturalHeight * view.scale * OUT_W);
  return canvasToBlob(cv, 'image/jpeg', 0.92);
}

/** returns a Blob (1920×1080 jpeg) or null when cancelled. */
export async function cropWallpaper(file) {
  const url = URL.createObjectURL(file);
  try {
    const img = await loadImage(url);
    const ratio = img.naturalWidth / img.naturalHeight;
    const already = Math.abs(ratio - RATIO) < 0.012;
    // view: image placed in output space, as fractions of the output width/height; scale = image px -> output width fraction
    const cover = () => { const s = Math.max(1 / img.naturalWidth, (OUT_H / OUT_W) / img.naturalHeight); return { scale: s, x: (1 - img.naturalWidth * s) / 2, y: ((OUT_H / OUT_W) - img.naturalHeight * s) / 2 / (OUT_H / OUT_W) }; };
    const fit = () => { const s = Math.min(1 / img.naturalWidth, (OUT_H / OUT_W) / img.naturalHeight); return { scale: s, x: (1 - img.naturalWidth * s) / 2, y: ((OUT_H / OUT_W) - img.naturalHeight * s) / 2 / (OUT_H / OUT_W) }; };
    if (already) return await render(img, cover());

    // dialog
    const VW = 640, VH = Math.round(VW / RATIO);
    let view = cover();
    const base = cover().scale;
    const stage = h('div', { style: { position: 'relative', width: `${VW}px`, height: `${VH}px`, overflow: 'hidden', borderRadius: '12px', background: '#05070c', cursor: 'grab', touchAction: 'none', margin: '0 auto' } });
    const pic = h('img', { src: url, draggable: 'false', style: { position: 'absolute', left: 0, top: 0, maxWidth: 'none', userSelect: 'none', transformOrigin: '0 0' } });
    stage.append(pic);
    const zoom = h('input', { type: 'range', min: 100, max: 400, value: 100, step: 1, style: { flex: 1 }, 'aria-label': t('crop.zoom') });
    const place = () => {
      // convert fractions to viewport pixels
      pic.style.width = `${img.naturalWidth * view.scale * VW}px`;
      pic.style.height = `${img.naturalHeight * view.scale * VW}px`;
      pic.style.left = `${view.x * VW}px`;
      pic.style.top = `${view.y * VH}px`;
    };
    const clampView = () => {
      const w = img.naturalWidth * view.scale, hh = (img.naturalHeight * view.scale) / (OUT_H / OUT_W);
      view.x = w >= 1 ? clamp(view.x, 1 - w, 0) : clamp(view.x, 0, 1 - w);
      view.y = hh >= 1 ? clamp(view.y, 1 - hh, 0) : clamp(view.y, 0, 1 - hh);
    };
    const zoomAt = (factor, cx = 0.5, cy = 0.5) => {
      const old = view.scale;
      view.scale = clamp(factor * base, base * 0.25, base * 4);
      const k = view.scale / old;
      view.x = cx - (cx - view.x) * k;
      view.y = cy - (cy - view.y) * k;
      clampView(); place();
      zoom.value = String(Math.round(view.scale / base * 100));
    };
    let drag = null;
    stage.addEventListener('pointerdown', e => { stage.setPointerCapture(e.pointerId); drag = { x: e.clientX, y: e.clientY, vx: view.x, vy: view.y }; stage.style.cursor = 'grabbing'; });
    stage.addEventListener('pointermove', e => { if (!drag) return; view.x = drag.vx + (e.clientX - drag.x) / VW; view.y = drag.vy + (e.clientY - drag.y) / VH; clampView(); place(); });
    stage.addEventListener('pointerup', () => { drag = null; stage.style.cursor = 'grab'; });
    stage.addEventListener('wheel', e => { e.preventDefault(); const b = stage.getBoundingClientRect(); zoomAt((view.scale / base) * (e.deltaY < 0 ? 1.08 : 1 / 1.08), (e.clientX - b.left) / VW, (e.clientY - b.top) / VH); }, { passive: false });
    zoom.addEventListener('input', () => zoomAt(Number(zoom.value) / 100));
    place();

    const body = h('div', { class: 'col', style: { gap: '14px' } },
      h('p', { class: 'muted' }, t('crop.help', { w: img.naturalWidth, h: img.naturalHeight })),
      stage,
      h('div', { class: 'row' }, h('span', { class: 'dim' }, t('crop.zoom')), zoom,
        h('button', { class: 'btn sm', type: 'button', onClick: () => { view = cover(); place(); zoom.value = '100'; } }, t('crop.fill')),
        h('button', { class: 'btn sm', type: 'button', onClick: () => { view = fit(); place(); zoom.value = String(Math.round(view.scale / base * 100)); } }, t('crop.fit'))));
    const dlg = openDialog({
      title: t('crop.title'), body, size: 'wide',
      actions: [{ label: t('common.cancel'), kind: 'ghost', value: null }, { label: t('crop.use'), kind: 'primary', value: 'ok', autofocus: true }],
    });
    const res = await dlg.result;
    return res === 'ok' ? await render(img, view) : null;
  } finally {
    URL.revokeObjectURL(url);
  }
}
