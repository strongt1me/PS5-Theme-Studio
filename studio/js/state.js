// Global app state + tiny event bus. Views subscribe with on('themes'|'prefs'|'ps5'|'session'|'route', fn).

import { api } from './api.js';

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
  document.documentElement.style.setProperty('--accent-h', String(p.accentHue ?? 218));
}

let saveTimer = 0;
export function setPrefs(patch) {
  Object.assign(app.prefs, patch);
  applyPrefs();
  emit('prefs', app.prefs);
  clearTimeout(saveTimer);
  saveTimer = setTimeout(() => api.savePrefs(app.prefs).catch(() => {}), 300);
}

// ---------------------------------------------------------------- PS5 link
export async function loadPs5Config() {
  try { app.ps5.cfg = await api.ps5(); } catch { /* offline server: keep defaults */ }
  app.ps5.status = app.ps5.cfg && app.ps5.cfg.host ? 'unknown' : 'unset';
  emit('ps5', app.ps5);
}

let busy = false;
export async function refreshPs5() {
  if (busy) return app.ps5;
  if (!app.ps5.cfg || !app.ps5.cfg.host) { app.ps5.status = 'unset'; emit('ps5', app.ps5); return app.ps5; }
  busy = true;
  app.ps5.status = 'checking';
  emit('ps5', app.ps5);
  try {
    const r = await api.ps5Test();
    app.ps5.status = r && r.ok ? 'online' : 'offline';
    app.ps5.info = r;
  } catch { app.ps5.status = 'offline'; app.ps5.info = null; }
  app.ps5.checkedAt = Date.now();
  busy = false;
  emit('ps5', app.ps5);
  return app.ps5;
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
  if (m) return { name: 'edit', theme: decodeURIComponent(m[1]) };
  if (h.startsWith('/welcome')) return { name: 'welcome' };
  if (h === '/covers' || h.startsWith('/covers/')) return { name: 'covers' };
  if (h === '/home' || h.startsWith('/home/')) return { name: 'home', tab: h === '/home/live' ? 'live' : 'tiles' };
  return { name: 'library' };
}
