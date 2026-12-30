// Global app state + tiny event bus. Views subscribe with on('themes'|'prefs'|'ps5'|'session'|'route', fn).

import { api } from './api.js';
import { accentVars } from './accent.js';

const bus = new EventTarget();
export const on = (type, fn) => { const h = e => fn(e.detail); bus.addEventListener(type, h); return () => bus.removeEventListener(type, h); };
export const emit = (type, detail) => bus.dispatchEvent(new CustomEvent(type, { detail }));

export const app = {
  brand: { product: 'PS5 Theme Studio', author: '', version: '1.0.0', credits: [] },
  prefs: {},
  themes: [],
  session: null,
  ps5: { cfg: { host: '', port: 4444 }, status: 'unknown', info: null, checkedAt: 0 }, // status: unknown|checking|online|offline|unset
  info: null,
};

export async function loadThemes() {
  app.themes = await api.themes();
  emit('themes', app.themes);
  return app.themes;
}

export function applyPrefs() {
  const p = app.prefs;
  const mode = p.appearance || 'dark';
  const dark = mode === 'system' ? matchMedia('(prefers-color-scheme: dark)').matches : mode !== 'light';
  document.documentElement.dataset.theme = dark ? 'dark' : 'light';
  document.documentElement.style.colorScheme = dark ? 'dark' : 'light';
  document.documentElement.dataset.motion = p.reduceMotion ? 'off' : 'on';
  /* a number, or the Studio's blue (null and '' too: Number() would make them 0, a red) */
  const hue = typeof p.accentHue === 'number' && Number.isFinite(p.accentHue) ? p.accentHue : 218;
  document.documentElement.style.setProperty('--accent-h', String(hue));
  /* the accent's lightness and its buttons' text colour, so that both stay readable for this hue and look */
  for (const [k, v] of Object.entries(accentVars(hue, dark))) document.documentElement.style.setProperty(k, v);
}

/* saves one after the other, each with the newest prefs: a slow save can never land after a newer one */
let saveTimer = 0, saving = Promise.resolve();
const savePrefsNow = opts => { saveTimer = 0; saving = saving.then(async () => {
  if (app.prefsUnread) { app.prefs = { ...(await api.prefs()), ...app.prefs }; app.prefsUnread = false; } /* they could not be read at the start: never replaced by the few of this window */
  await api.savePrefs({ ...app.prefs }, opts);
}).catch(() => {}); };
export function setPrefs(patch) {
  Object.assign(app.prefs, patch);
  applyPrefs();
  emit('prefs', app.prefs);
  clearTimeout(saveTimer);
  saveTimer = setTimeout(savePrefsNow, 300);
}
/* a change made just before the window closes is still saved */
addEventListener('pagehide', () => { if (saveTimer && !app.prefsUnread) { clearTimeout(saveTimer); api.savePrefs({ ...app.prefs }, { keepalive: true }).catch(() => {}); } });

// ---------------------------------------------------------------- PS5 link
/** the console the Studio talks to: a view that shows one console's data starts anew when this changes */
export const ps5Address = () => (app.ps5.cfg && app.ps5.cfg.host ? `${app.ps5.cfg.host}:${app.ps5.cfg.port}` : '');

export async function loadPs5Config() {
  try { app.ps5.cfg = await api.ps5(); } catch { /* offline server: keep defaults */ }
  app.ps5.status = app.ps5.cfg && app.ps5.cfg.host ? 'unknown' : 'unset';
  emit('ps5', app.ps5);
}

/* one check at a time; a caller that comes while one runs waits for it, and
   checks again when the address changed in the meantime (that result is
   about the old address and is dropped) */
let inflight = null;
const cfgKey = () => JSON.stringify(app.ps5.cfg || {});
export async function refreshPs5() {
  if (inflight) {
    const was = inflight;
    await was.p;
    if (was.key === cfgKey()) return app.ps5;
    if (inflight && inflight !== was) return inflight.p;
  }
  if (!app.ps5.cfg || !app.ps5.cfg.host) { app.ps5.status = 'unset'; emit('ps5', app.ps5); return app.ps5; }
  const key = cfgKey();
  app.ps5.status = 'checking';
  emit('ps5', app.ps5);
  const p = (async () => {
    let status, info;
    try {
      const r = await api.ps5Test();
      status = r && r.ok ? 'online' : 'offline';
      info = r;
    } catch { status = 'offline'; info = null; }
    if (key !== cfgKey()) return app.ps5; /* about an address that is no longer set */
    app.ps5.status = status;
    app.ps5.info = info;
    app.ps5.checkedAt = Date.now();
    emit('ps5', app.ps5);
    return app.ps5;
  })();
  const mine = { key, p };
  inflight = mine;
  try { return await p; } finally { if (inflight === mine) inflight = null; }
}

export function startPs5Watch() {
  refreshPs5();
  setInterval(() => { if (!document.hidden && app.ps5.status !== 'unset') refreshPs5(); }, 45000);
  document.addEventListener('visibilitychange', () => { if (!document.hidden && Date.now() - app.ps5.checkedAt > 15000) refreshPs5(); });
}

// ---------------------------------------------------------------- routing
export const go = path => { if (location.hash !== `#${path}`) location.hash = path; else emit('route', parseRoute()); };
export function parseRoute() {
  const h = location.hash.replace(/^#/, '') || '/';
  const m = /^\/edit\/(.+)$/.exec(h);
  if (m) { try { return { name: 'edit', theme: decodeURIComponent(m[1]) }; } catch { return { name: 'library' }; } } /* not an address of the Studio */
  if (h.startsWith('/welcome')) return { name: 'welcome' };
  if (h === '/covers' || h.startsWith('/covers/')) return { name: 'covers' };
  if (h === '/gallery') return { name: 'gallery' };
  if (h === '/home' || h.startsWith('/home/')) return { name: 'home', tab: h === '/home/live' ? 'live' : h === '/home/sound' ? 'sound' : 'tiles' };
  return { name: 'library' };
}
