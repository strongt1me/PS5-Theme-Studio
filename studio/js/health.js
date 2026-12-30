// Theme health check: plain-language findings before export / sending. Pure function over the session state.

import { contrast, hexToRgb, luminance } from './util.js';
import { effective } from './fields.js';
import { fmtNumber } from './i18n.js';
import { parseSysIcons, withIcon } from './sysicons-model.js';

const MB = 1024 * 1024;

/**
 * ctx = { wallLuminance?: number 0..1 (average of the wallpaper), assetSize(kind,file)->bytes|null }
 * returns [{ level:'ok'|'info'|'warn'|'err', id, vars?, fix?:{labelKey, patch} }]
 */
export function checkTheme(session, ctx = {}) {
  const e = k => effective(session.settings, k);
  const out = [];
  const add = (level, id, vars, fix) => out.push({ level, id, vars, fix });
  const fileInfo = (kind, file) => session.assets.find(a => a.kind === kind && a.file === file);

  if (e('wallpaperOn')) {
    const f = String(e('wallpaper') || '');
    if (!f) add('warn', 'wallpaper.empty', null, { labelKey: 'health.fix.wallpaperOff', patch: { wallpaperOn: undefined } });
    else {
      const a = fileInfo('wallpapers', f);
      if (!a) add('err', 'wallpaper.missing', { file: f });
      else {
        const video = /\.mp4$/i.test(f);
        if (video && a.size > 120 * MB) add('warn', 'wallpaper.bigVideo', { size: Math.round(a.size / MB) });
        else if (!video && a.size > 8 * MB) add('warn', 'wallpaper.bigImage', { size: Math.round(a.size / MB) });
      }
    }
  }
  if (e('bgOverlayOn') && !e('bgOverlay')) add('warn', 'overlay.empty', null, { labelKey: 'health.fix.overlayOff', patch: { bgOverlayOn: undefined } });
  if (e('sysBgOn') && !e('sysBg') && !e('sysBgWallpaper')) add('warn', 'sysbg.empty', null, { labelKey: 'health.fix.sysBgOff', patch: { sysBgOn: undefined } });

  const ts = Number(e('tileSize')), fs = Number(e('focusSize'));
  if (ts > fs) add('warn', 'tiles.focusSmaller', { tile: ts, focus: fs });

  if (ctx.wallLuminance != null) {
    const wall = { r: ctx.wallLuminance * 255, g: ctx.wallLuminance * 255, b: ctx.wallLuminance * 255 };
    for (const [key, id] of [['tabsColor', 'contrast.tabs'], ['nameCopyColor', 'contrast.title'], ['clockColor', 'contrast.clock']]) {
      const c = hexToRgb(e(key));
      if (c && contrast(c, wall) < 3) add('warn', id, { ratio: fmtNumber(contrast(c, wall), { minimumFractionDigits: 1, maximumFractionDigits: 1 }) });
    }
    const dim = Number(e('bgDim')) || 0;
    if (ctx.wallLuminance > 0.55 && dim < 0.2) add('info', 'contrast.bright');
  }

  if (e('particlesOn') && Number(e('particlesCount')) > 80) add('info', 'perf.particles', { n: e('particlesCount') });
  if (Number(e('rowMaxGames')) > 12) add('info', 'row.fill', { n: e('rowMaxGames') });
  if (Number(e('rowMaxMedia')) > 0) add('info', 'row.media', { n: e('rowMaxMedia') });
  if (session.dropped) add('info', 'dropped', { n: session.dropped });

  /* own system icons whose picture is gone: the PS5 would draw nothing there */
  const lost = [...parseSysIcons(e('sysIcons'))].filter(([, file]) => !fileInfo('icons', file));
  if (lost.length) {
    add('err', 'sysicons.missing', { n: lost.length, names: '', icons: lost.map(([name]) => name) },
      { labelKey: 'health.fix.sysicons', patch: { sysIcons: lost.reduce((v, [name]) => withIcon(v, name, ''), e('sysIcons')) || undefined } });
  }

  const total = session.assets.reduce((n, a) => n + (a.size || 0), 0);
  if (total > 150 * MB) add('warn', 'size.total', { size: Math.round(total / MB) });

  if (!out.length) add('ok', 'ok');
  return out;
}

export function worst(items) {
  const order = { ok: 0, info: 1, warn: 2, err: 3 };
  return items.reduce((w, i) => (order[i.level] > order[w] ? i.level : w), 'ok');
}

export { luminance };
