/* Pure layout model of the PS5 Home (1920x1080 logical px) — no DOM.
   The formulas follow the ZhiThemes engine (app/theme.js: edgeFadeBox, shapeExtra, rowTop ...) so the preview puts
   things where the console does. Part of PS5 Theme Studio; the engine is ZhiThemes by Zhi (GPL-3.0). */

export const W = 1920;
export const H = 1080;

export const num = (v, d = 0) => (typeof v === 'number' && isFinite(v) ? v : d);
export const bool = (v) => v === true || v === 'true';
export const str = (v) => (typeof v === 'string' ? v : '');
export const clamp = (v, a, b) => Math.min(b, Math.max(a, v));

/** effective settings: stock defaults overridden by the changed keys. No setting is a CSS picture: a "colour" with url(...)
    in it, in a theme from someone else, would make the preview ask another server for it */
export function effective(settings, defaults) {
  const E = Object.assign({}, defaults);
  for (const k in settings) if (!/(url|image-set)\s*\(/i.test(str(settings[k]))) E[k] = settings[k];
  return E;
}

/** '#rrggbb' / '#rrggbbaa' / 'rgb(...)' with an optional extra opacity -> CSS colour */
export function rgba(c, a = 1) {
  c = str(c).trim();
  if (a >= 1) return c;
  let m = /^#([0-9a-f]{6})([0-9a-f]{2})?$/i.exec(c);
  if (m) {
    const n = parseInt(m[1], 16), base = m[2] ? parseInt(m[2], 16) / 255 : 1;
    return `rgba(${n >> 16},${(n >> 8) & 255},${n & 255},${+(a * base).toFixed(3)})`;
  }
  m = /^#([0-9a-f])([0-9a-f])([0-9a-f])$/i.exec(c);
  if (m) return `rgba(${parseInt(m[1] + m[1], 16)},${parseInt(m[2] + m[2], 16)},${parseInt(m[3] + m[3], 16)},${a})`;
  return c;
}

/** colour made of three number fields R/G/B (+ Alpha): focusLine, focusGlow */
export function rgbFields(E, prefix, alphaKey = prefix + 'Alpha') {
  const a = alphaKey && E[alphaKey] !== undefined && E[alphaKey] !== '' ? clamp(num(E[alphaKey], 1), 0, 1) : 1;
  return `rgba(${num(E[prefix + 'R'])},${num(E[prefix + 'G'])},${num(E[prefix + 'B'])},${a})`;
}

export function tileGap(E) {
  const g = Number(E.rowTileGap);
  return isFinite(g) && g >= -100 && g <= 400 ? g : 8;
}

/** the focused tile's shape: '' (as the row), '92x43' (Steam) or '2x3' */
export function focusFormat(E) {
  const v = str(E.focusShape).trim();
  const f = v === 'steam' ? '92x43' : v === 'vertical' ? '2x3' : '';
  const rowFormat = bool(E.tileVertical) ? '2x3' : '1x1';
  return f && f !== rowFormat ? f : '';
}

export function edgeFadeOpacity(E, left, width) {
  if (!bool(E.tileEdgeFade)) return 1;
  const c = left + width / 2, inset = num(E.tileEdgeFadeInset);
  const min = clamp(num(E.tileEdgeFadeMin), 0, 1);
  const L = num(E.tileEdgeFadeLeft), R = num(E.tileEdgeFadeRight);
  let t = 1;
  if (L > 0) t = Math.min(t, (c - inset) / L);
  if (R > 0) t = Math.min(t, (W - inset - c) / R);
  t = clamp(t, 0, 1);
  return min + (1 - min) * t * t * (3 - 2 * t);
}

/**
 * The game row. Items are laid out like the engine does: the focused item at 172 + rowX (+ focusX), the ones after it
 * at focus + focusSize + shapeExtra + gap + 9 + rowGapAfter + n * (tileSize + gap), the Store before it.
 * Returns { rowTop, ratio, focus:{x,y,w,h}, tiles:[{x,y,w,h,kind,index,d,opacity}] } (the focused one has d = 0).
 */
export function rowLayout(E, gameCount = 14) {
  const gap = tileGap(E);
  const Wt = num(E.tileSize, 106) || 106, F = num(E.focusSize, 168) || 168;
  const vertical = bool(E.tileVertical);
  const ratio = vertical ? 1.5 : 1;
  const tileH = Math.round(Wt * ratio);
  const fmt = focusFormat(E);
  const fr = fmt === '92x43' ? 43 / 92 : fmt === '2x3' ? 1.5 : 0;
  const shapeW = fr ? Math.round(tileH / fr) : Wt;
  const extra = fr ? Math.round(F * (shapeW / Wt - 1)) : 0;
  const base = 172 + num(E.rowX);
  const rowTop = 126 + num(E.rowOffsetY);
  const focusH = Math.round(F * ratio);
  const focus = { x: base + num(E.focusX), y: rowTop + num(E.focusY), w: F + extra, h: focusH };
  const tiles = [];
  const games = Math.max(1, Math.min(20, Math.round(num(E.rowMaxGames, 12)) || 12));
  const items = [];
  for (let i = 0; i < games; i++) items.push({ kind: 'game', index: i });
  if (!bool(E.hideAllApps)) items.push({ kind: 'library', index: games });
  if (!bool(E.hideGallery)) items.push({ kind: 'gallery', index: games + 1 });
  const hideTiles = bool(E.hideTiles);
  if (!hideTiles) {
    if (!bool(E.hideStore) && !bool(E.rowHideLeft)) {
      tiles.push({ kind: 'store', index: -1, d: -1, x: base - 2 * gap - num(E.rowGapBefore) - Wt, y: rowTop, w: Wt, h: tileH });
    }
    items.forEach((it, n) => {
      const d = n; // 0 = the focused game
      if (d === 0) { tiles.push(Object.assign({ d: 0 }, focus, it)); return; }
      const x = base + F + extra + gap + 9 + num(E.rowGapAfter) + (d - 1) * (Wt + gap);
      if (x > W + 40) return;
      tiles.push(Object.assign({ d, x, y: rowTop, w: Wt, h: tileH }, it));
    });
  }
  const fadeFocus = bool(E.tileEdgeFadeFocused);
  tiles.forEach((t) => { t.opacity = t.d === 0 && !fadeFocus ? 1 : edgeFadeOpacity(E, t.x, t.w); });
  return { rowTop, ratio, tileH, focusH, extra, base, fr, focus, tiles, gap };
}

/** the tab labels, in PS5 order (the first one is selected); Favourites first with tabFavFirst */
export function tabList(E) {
  const tabs = [{ id: 'game', icon: str(E.tabsGameIcon) || 'game', label: 'Games' }, { id: 'media', icon: str(E.tabsMediaIcon) || 'music_and_video', label: 'Media' }];
  if (bool(E.tabRecentOn)) tabs.push({ id: 'recent', icon: str(E.tabsRecentIcon) || 'history', label: 'Recently played' });
  if (bool(E.tabFavOn)) tabs.push({ id: 'fav', icon: str(E.tabsFavIcon) || 'favorite', label: 'Favourites' });
  if (bool(E.tabNeverOn)) tabs.push({ id: 'never', icon: str(E.tabsNeverIcon) || 'new', label: 'Never played' });
  if (bool(E.tabFavOn) && bool(E.tabFavFirst)) {
    const i = tabs.findIndex((t) => t.id === 'fav');
    tabs.unshift(tabs.splice(i, 1)[0]);
  }
  return tabs;
}

export const BAR_ICON_X = { search: 1358, settings: 1462, profile: 1566 };

/** which of the stock top icons are in the bar and where (box 104x56) */
export function barIcons(E) {
  const out = {};
  ['search', 'settings', 'profile'].forEach((p) => {
    const cap = p[0].toUpperCase() + p.slice(1);
    const detached = bool(E[p + 'Detached']);
    const hidden = bool(E['hide' + cap]);
    const x = detached ? num(E[p + 'DetachedX']) : BAR_ICON_X[p] + num(E.iconsX) - num(E.clockGap) + num(E[p + 'X']);
    const y = detached ? num(E[p + 'DetachedY']) : 35 + num(E.iconsY) + num(E[p + 'Y']);
    out[p] = { x, y, w: 104, h: 56, hidden, detached, scale: num(E[p + 'Scale'], 1) || 1 };
  });
  return out;
}

export function barButtonWidth(id, E) {
  if (id !== 'padInfo') return 104;
  const fs = num(E.padInfoFontSize, 24) || 24, mode = str(E.padInfoBattery) || 'both';
  const sz = num(E.padInfoSize) || num(E.iconSize) || 38;
  if (mode === 'inside') return 32 + sz;
  return 32 + sz + (mode !== 'text' ? 8 + Math.round(sz * 0.8) : 0) + (mode !== 'icon' ? 6 + Math.round(fs * 2.7) : 0);
}

/** the stock icons still in the bar row (not hidden, detached, lower than the bar or left of the tabs with iconsNav) */
export function barIconsInBar(E) {
  const part = { center: 0.5, right: 1, left: 0 }[str(E.tabsAlign)] || 0;
  let start = 84 + num(E.tabsX);
  if (part > 0) start += ((num(E.tabsWidth) > 0 ? num(E.tabsWidth) : 1752) - 600) * part;
  const nav = E.iconsNav !== false && E.iconsNav !== 'false';
  return ['search', 'settings', 'profile'].filter((p) => {
    if (bool(E['hide' + p[0].toUpperCase() + p.slice(1)]) || bool(E[p + 'Detached'])) return false;
    const y = 35 + num(E.iconsY) + num(E[p + 'Y']);
    const x = BAR_ICON_X[p] + num(E.iconsX) - num(E.clockGap) + num(E[p + 'X']);
    return !(nav && (y > 130 || x + 52 < start));
  });
}

/** the extra bar buttons (controller, trophies, power), right to left from where the first stock icon starts; each moves
    by its own X/Y (relative to Search's own offset, which is already in the anchor) */
export function barButtons(E, icons) {
  const inBar = barIconsInBar(E);
  let bx = icons.search.x, by = icons.search.y;
  if (!inBar.includes('search')) {
    bx = 1670 - 104 * inBar.length + num(E.iconsX) - num(E.clockGap) + num(E.searchX);
    by = 35 + num(E.iconsY) + num(E.searchY);
  }
  const out = {};
  ['padInfo', 'trophyBtn', 'powerBtn'].forEach((id) => {
    if (!bool(E[id + 'On'])) return;
    const w = barButtonWidth(id, E);
    bx -= w;
    const sc = id === 'padInfo' ? 1 : num(E[id + 'Scale'], 1) || 1;
    out[id] = { x: bx + num(E[id + 'X']) - num(E.searchX) + (sc - 1) * w, y: by + num(E[id + 'Y']) - num(E.searchY) + (sc - 1) * 28, w, h: 56, scale: sc };
  });
  return out;
}

/** the hub blocks below the row: the engine moves the title by titleY only; buttons (buttonsX/Y are forced to 0) and the
    trophies box keep their stock place plus what the row moved (rowOffsetY, and the focused tile's height - 168) */
export function hubLayout(E, lay) {
  const dy = num(E.rowOffsetY) + (lay.focusH - 168);
  return {
    titleX: 172 + num(E.titleX),
    titleY: 689 + dy + num(E.titleY),
    buttonsX: 172,
    buttonsY: 845 + dy,
    trophiesY: 996 + dy
  };
}

/** text shadow as theme.js draws it: a dark copy shifted round(px/2) right and down; key -1 = use textShadow */
export function textShadow(E, key) {
  let px = key && E[key] !== undefined && E[key] !== '' ? num(E[key], -1) : -1;
  if (px < 0) px = num(E.textShadow);
  if (!(px > 0)) return 'none';
  px = Math.max(1, Math.round(px / 2));
  return `${px}px ${px}px 0 ${rgba(E.textShadowColor || '#000000', E.textShadowOpacity === undefined || E.textShadowOpacity === '' ? 0.7 : num(E.textShadowOpacity, 0.7))}`;
}

/** font style fields ('', 'bold', 'italic', 'bold italic', 'element font') -> {weight, italic, custom} */
export function fontStyle(v) {
  const s = str(v).toLowerCase();
  if (s === 'element font') return { weight: 400, italic: false, custom: 'element' };
  return { weight: /bold/.test(s) ? 700 : 400, italic: /italic/.test(s), custom: s ? '' : 'system' };
}

export const isVideoName = (n) => /\.(mp4|m4v|webm)$/i.test(str(n));

/** the footer hint items that are switched on, in order */
export function footerItems(E) {
  const names = ['', 'Start', 'Options', 'Home'];
  const out = [];
  [1, 2, 3].forEach((i) => {
    if (E['footerShow' + i] === false || E['footerShow' + i] === 'false') return;
    out.push({ icon: str(E['footerIcon' + i]) || ['', 'x', 'options', 'ps'][i], label: names[i] });
  });
  return out;
}

/** smoothstep / linear gradient stops for the bottom gradient: [position 0..1, alpha] */
export function gradientStops(E) {
  const a = clamp(num(E.bgGradient), 0, 1);
  const smooth = /^(smooth|suave)$/i.test(str(E.bgGradientCurve));
  const n = clamp(Math.round(num(E.bgGradientSteps, 24)) || 24, 8, 128);
  const stops = [];
  const k = Math.min(n, 12);
  for (let i = 0; i <= k; i++) {
    const t = i / k;
    stops.push([t, +(a * (smooth ? t * t * (3 - 2 * t) : t)).toFixed(4)]);
  }
  return stops;
}
