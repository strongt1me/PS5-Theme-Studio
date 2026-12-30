// Canvas helpers: procedural wallpapers, palette extraction, and the small Home thumbnail used by library cards.

import { loadImage, hexToRgb, clamp } from './util.js';
import { effective } from './fields.js';

export function canvasToBlob(canvas, type = 'image/jpeg', quality = 0.9) {
  return new Promise((res, rej) => canvas.toBlob(b => (b ? res(b) : rej(new Error('encode failed'))), type, quality));
}

/* the same numbers every time, so a spec always gives the same picture */
function rng(seed) {
  let a = seed >>> 0;
  return () => { a = (a + 0x6d2b79f5) >>> 0; let x = Math.imul(a ^ (a >>> 15), 1 | a); x = (x + Math.imul(x ^ (x >>> 7), 61 | x)) ^ x; return ((x ^ (x >>> 14)) >>> 0) / 4294967296; };
}

/** spec = { base:'#hex', glows:[{x,y,r,c,a}], stars?:{n,c,to}, disc?:{x,y,r,c}, waves?:[{y,h,n,c,a,seed}], shade?:0..1,
 *  flat?:true (no grain: pure black stays black) } -> canvas w×h; places and sizes are shares of the picture */
export function proceduralWallpaper(spec, w = 1920, h = 1080) {
  const cv = document.createElement('canvas');
  cv.width = w; cv.height = h;
  const g = cv.getContext('2d');
  g.fillStyle = spec.base || '#0b1330';
  g.fillRect(0, 0, w, h);
  for (const o of spec.glows || []) {
    const rad = o.r * Math.max(w, h);
    const grad = g.createRadialGradient(o.x * w, o.y * h, 0, o.x * w, o.y * h, rad);
    const c = hexToRgb(o.c) || { r: 255, g: 255, b: 255 };
    grad.addColorStop(0, `rgba(${c.r},${c.g},${c.b},${o.a ?? 0.4})`);
    grad.addColorStop(1, `rgba(${c.r},${c.g},${c.b},0)`);
    g.fillStyle = grad;
    g.fillRect(0, 0, w, h);
  }
  if (spec.stars) {
    const r = rng(7), c = hexToRgb(spec.stars.c || '#ffffff'), k = w / 1920;
    for (let i = 0; i < spec.stars.n; i++) {
      g.fillStyle = `rgba(${c.r},${c.g},${c.b},${0.25 + r() * 0.65})`;
      g.beginPath(); g.arc(r() * w, r() * h * (spec.stars.to || 0.6), (0.6 + r() * 1.5) * k, 0, 7); g.fill();
    }
  }
  if (spec.disc) { g.fillStyle = spec.disc.c; g.beginPath(); g.arc(spec.disc.x * w, spec.disc.y * h, spec.disc.r * h, 0, 7); g.fill(); }
  for (const o of spec.waves || []) { /* hills: a few sines on top of each other, filled down to the bottom */
    const r = rng(o.seed || 1), c = hexToRgb(o.c), p = [r() * 7, r() * 7, r() * 7];
    g.fillStyle = `rgba(${c.r},${c.g},${c.b},${o.a ?? 1})`;
    g.beginPath(); g.moveTo(0, h);
    for (let i = 0; i <= 240; i++) {
      const x = i / 240, a = x * Math.PI * 2 * o.n;
      g.lineTo(x * w, (o.y + o.h * (Math.sin(a + p[0]) * 0.6 + Math.sin(a * 2.3 + p[1]) * 0.27 + Math.sin(a * 4.1 + p[2]) * 0.13)) * h);
    }
    g.lineTo(w, h); g.closePath(); g.fill();
  }
  if (spec.shade) {
    const sh = g.createLinearGradient(0, h * 0.4, 0, h);
    sh.addColorStop(0, 'rgba(0,0,0,0)');
    sh.addColorStop(1, `rgba(0,0,0,${spec.shade})`);
    g.fillStyle = sh;
    g.fillRect(0, 0, w, h);
  }
  if (spec.flat) return cv;
  // fine grain keeps big gradients from banding
  const img = g.getImageData(0, 0, w, h), d = img.data;
  for (let i = 0; i < d.length; i += 4) {
    const n = (Math.random() - 0.5) * 6;
    d[i] += n; d[i + 1] += n; d[i + 2] += n;
  }
  g.putImageData(img, 0, 0);
  return cv;
}

/** dominant colours of an image URL (small k-bucket histogram, favours saturated, mid-bright colours) */
export async function extractPalette(url, n = 6) {
  try {
    const img = await loadImage(url);
    const cv = document.createElement('canvas');
    cv.width = 64; cv.height = 36;
    const g = cv.getContext('2d', { willReadFrequently: true });
    g.drawImage(img, 0, 0, 64, 36);
    const d = g.getImageData(0, 0, 64, 36).data;
    const buckets = new Map();
    for (let i = 0; i < d.length; i += 4) {
      const r = d[i], gg = d[i + 1], b = d[i + 2];
      const mx = Math.max(r, gg, b), mn = Math.min(r, gg, b);
      const sat = mx ? (mx - mn) / mx : 0, val = mx / 255;
      const key = (r >> 5) << 6 | (gg >> 5) << 3 | (b >> 5);
      const e = buckets.get(key) || { r: 0, g: 0, b: 0, n: 0, score: 0 };
      e.r += r; e.g += gg; e.b += b; e.n++;
      e.score += 0.3 + sat * 1.4 + (val > 0.25 && val < 0.95 ? 0.6 : 0);
      buckets.set(key, e);
    }
    const list = [...buckets.values()].map(e => ({ r: e.r / e.n, g: e.g / e.n, b: e.b / e.n, score: e.score })).sort((a, b) => b.score - a.score);
    const out = [];
    for (const c of list) {
      if (out.every(o => Math.hypot(o.r - c.r, o.g - c.g, o.b - c.b) > 60)) out.push(c);
      if (out.length >= n) break;
    }
    return out.map(c => '#' + [c.r, c.g, c.b].map(v => Math.round(v).toString(16).padStart(2, '0')).join(''));
  } catch { return []; }
}

/** average relative luminance (0..1) of an image URL, or null */
export async function averageLuminance(url) {
  try {
    const img = await loadImage(url);
    const cv = document.createElement('canvas');
    cv.width = 32; cv.height = 18;
    const g = cv.getContext('2d', { willReadFrequently: true });
    g.drawImage(img, 0, 0, 32, 18);
    const d = g.getImageData(0, 0, 32, 18).data;
    let sum = 0;
    const lin = v => { v /= 255; return v <= 0.03928 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4); };
    for (let i = 0; i < d.length; i += 4) sum += 0.2126 * lin(d[i]) + 0.7152 * lin(d[i + 1]) + 0.0722 * lin(d[i + 2]);
    return sum / (d.length / 4);
  } catch { return null; }
}

const DEMO = ['#ff8a5b', '#7ad0ff', '#ffd36b', '#8be08a', '#c78bff', '#ff6bb0', '#6be0d6', '#9aa6c8'];

function rr(g, x, y, w, h, r) {
  r = Math.min(r, w / 2, h / 2);
  g.beginPath();
  g.moveTo(x + r, y); g.arcTo(x + w, y, x + w, y + h, r); g.arcTo(x + w, y + h, x, y + h, r); g.arcTo(x, y + h, x, y, r); g.arcTo(x, y, x + w, y, r); g.closePath();
}

/**
 * Draw a small Home into `canvas` (default 480×270) from a theme's settings.
 * opts: { wallpaper: HTMLImageElement|HTMLCanvasElement|null, defaults handled through fields.effective }
 */
export function renderThumb(canvas, settings, opts = {}) {
  const W = canvas.width, H = canvas.height, k = W / 1920;
  const g = canvas.getContext('2d');
  const e = key => effective(settings, key);
  /* 0 is a value: only an empty field or no number at all gives the fallback */
  const num = (key, or) => { const v = e(key); return v === '' || v == null || !Number.isFinite(Number(v)) ? or : Number(v); };
  // background
  if (opts.wallpaper) {
    const iw = opts.wallpaper.width || opts.wallpaper.videoWidth || 1920, ih = opts.wallpaper.height || opts.wallpaper.videoHeight || 1080;
    const sc = Math.max(W / iw, H / ih);
    g.drawImage(opts.wallpaper, (W - iw * sc) / 2, (H - ih * sc) / 2, iw * sc, ih * sc);
  } else {
    const gr = g.createLinearGradient(0, 0, W, H);
    gr.addColorStop(0, '#0d1b3a'); gr.addColorStop(0.55, '#1a1456'); gr.addColorStop(1, '#2e1752');
    g.fillStyle = gr; g.fillRect(0, 0, W, H);
  }
  const dim = Number(e('bgDim')) || 0;
  if (dim > 0) { g.fillStyle = `rgba(0,0,0,${dim})`; g.fillRect(0, 0, W, H); }
  const grad = Number(e('bgGradient')) || 0;
  if (grad > 0) {
    const hh = clamp(Number(e('bgGradientHeight')) || 600, 0, 1080) * k;
    const c = hexToRgb(e('bgColor')) || { r: 0, g: 0, b: 0 };
    const lg = g.createLinearGradient(0, H - hh, 0, H);
    lg.addColorStop(0, `rgba(${c.r},${c.g},${c.b},0)`); lg.addColorStop(1, `rgba(${c.r},${c.g},${c.b},${grad})`);
    g.fillStyle = lg; g.fillRect(0, H - hh, W, hh);
  }
  const vig = Number(e('bgVignette')) || 0;
  if (vig > 0) {
    const rg = g.createRadialGradient(W / 2, H / 2, H * 0.35, W / 2, H / 2, W * 0.75);
    rg.addColorStop(0, 'rgba(0,0,0,0)'); rg.addColorStop(1, `rgba(0,0,0,${vig})`);
    g.fillStyle = rg; g.fillRect(0, 0, W, H);
  }
  // tabs
  const tabCol = e('tabsColor') || '#ffffff';
  const fs = Math.max(8, (Number(e('tabsFontSize')) || 40) * k);
  g.font = `600 ${fs}px system-ui, sans-serif`;
  g.textBaseline = 'middle';
  const tx = (84 + (Number(e('tabsX')) || 0)) * k + 4, ty = (62 + (Number(e('tabsY')) || 0)) * k;
  if (e('tabsPillOn')) {
    const pc = hexToRgb(e('tabsPillColor')) || { r: 255, g: 255, b: 255 };
    g.fillStyle = `rgba(${pc.r},${pc.g},${pc.b},${num('tabsPillOpacity', 0.18)})`;
    rr(g, tx - 8 * k * 2, ty - fs * 0.9, g.measureText('Games').width + 16 * k * 2, fs * 1.8, num('tabsPillCorners', 30) * k);
    g.fill();
  }
  g.fillStyle = tabCol; g.fillText('Games', tx, ty);
  g.globalAlpha = num('tabsInactiveOpacity', 0.6); g.fillText('Media', tx + g.measureText('Games').width + 52 * k, ty); g.globalAlpha = 1;
  // row
  const vertical = !!e('tileVertical');
  const ts = (Number(e('tileSize')) || 106) * k * 1.0, fz = (Number(e('focusSize')) || 168) * k;
  const gap = num('rowTileGap', 8) * k;
  const rowY = H * 0.5 + (Number(e('rowOffsetY')) || 0) * k * 0.5;
  const tw = vertical ? ts : ts, th = vertical ? ts * 1.5 : ts;
  const shape = e('focusShape');
  const fw = shape === 'steam' ? fz * (92 / 43) * 0.62 : vertical && shape !== 'steam' ? fz : (shape === 'vertical' ? fz * (2 / 3) * 1.4 : fz);
  const fh = vertical ? fz * 1.5 : (shape === 'vertical' ? fz * 1.4 : shape === 'steam' ? fz * 0.62 : fz);
  const corners = num('tileCorners', 16) * k;
  const fcorners = num('focusCorners', num('tileCorners', 16)) * k;
  let x = 60 * k + (Number(e('rowX')) || 0) * k;
  for (let i = 0; i < 9; i++) {
    const focus = i === 1;
    const w = focus ? fw : tw, hgt = focus ? fh : th;
    if (x > W) break;
    const y = rowY - hgt / 2;
    const col = DEMO[i % DEMO.length];
    const tg = g.createLinearGradient(x, y, x + w, y + hgt);
    tg.addColorStop(0, col); tg.addColorStop(1, 'rgba(20,24,60,.9)');
    g.fillStyle = tg;
    if (Number(e('tileShadow')) > 0) { g.shadowColor = 'rgba(0,0,0,.5)'; g.shadowBlur = Number(e('tileShadow')) * k * 2; }
    rr(g, x, y, w, hgt, focus ? fcorners : corners); g.fill();
    g.shadowBlur = 0;
    if (focus && !e('hideFocus')) {
      const lc = e('focusLineColorOn') ? `rgb(${e('focusLineR')},${e('focusLineG')},${e('focusLineB')})` : '#ffffff';
      const th2 = Math.max(1.5, (Number(e('focusThickness')) || 6) * k);
      g.strokeStyle = lc; g.lineWidth = th2;
      if (!e('hideGlow')) { g.shadowColor = e('focusGlowColorOn') ? `rgba(${e('focusGlowR')},${e('focusGlowG')},${e('focusGlowB')},${num('focusGlowAlpha', 0.5)})` : lc; g.shadowBlur = 14 * k * 2; }
      rr(g, x - th2, y - th2, w + th2 * 2, hgt + th2 * 2, fcorners + th2); g.stroke();
      g.shadowBlur = 0;
    }
    x += w + gap + (focus ? 10 * k : 0);
  }
  // title
  g.fillStyle = e('nameCopyColor') || '#ffffff';
  g.font = `700 ${Math.max(10, 64 * k)}px system-ui, sans-serif`;
  g.fillText('Cosmic Drift', 70 * k, H * 0.76);
  return canvas;
}
