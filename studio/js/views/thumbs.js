// Library thumbnails: stored PNG from the server, or generated once from the theme's settings (canvas) and stored.

import { h, loadImage } from '../util.js';
import { api } from '../api.js';
import { renderThumb, canvasToBlob } from '../gfx.js';
import { effective } from '../fields.js';

const W = 480, H = 270;

async function wallpaperImage(name, settings) {
  const f = effective(settings, 'wallpaper');
  if (!effective(settings, 'wallpaperOn') || !f || !/\.(png|jpe?g|webp)$/i.test(f)) return null;
  try { return await loadImage(api.assetUrl(name, 'wallpapers', f)); } catch { return null; }
}

/** Render a thumbnail canvas for (name, settings). */
export async function makeThumb(name, settings) {
  const cv = document.createElement('canvas');
  cv.width = W; cv.height = H;
  renderThumb(cv, settings, { wallpaper: await wallpaperImage(name, settings) });
  return cv;
}

/** Generate and upload the thumbnail (best effort). */
export async function storeThumb(name, settings) {
  try {
    const cv = await makeThumb(name, settings);
    const blob = await canvasToBlob(cv, 'image/jpeg', 0.82);
    await api.putThumb(name, blob);
    return cv;
  } catch { return null; }
}

/** <div class="thumb"> that fills itself: stored image, else a generated one. */
export function themeThumb(summary) {
  const box = h('div', { class: 'thumb skeleton' });
  const done = el => { box.classList.remove('skeleton'); box.replaceChildren(el, h('div', { class: 'shade' })); };
  const fallback = async () => {
    try {
      const detail = await api.theme(summary.name);
      const cv = await storeThumb(summary.name, detail.settings);
      done(cv || await makeThumb(summary.name, detail.settings));
    } catch { box.classList.remove('skeleton'); }
  };
  if (summary.hasThumb) {
    const img = h('img', { alt: '', loading: 'lazy', decoding: 'async', src: api.thumbUrl(summary.name, summary.modified) });
    img.addEventListener('load', () => done(img));
    img.addEventListener('error', fallback);
  } else {
    fallback();
  }
  return box;
}
