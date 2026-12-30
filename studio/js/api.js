// REST client for the local Studio server (/api/v1). Same-origin only.

import { t, has } from './i18n.js';

const BASE = '/api/v1';
const enc = encodeURIComponent;

export class ApiError extends Error {
  constructor(message, status, code) { super(message); this.status = status; this.code = code || 'error'; }
}

/** what went wrong, in the user's language (the server answers in English) */
export function errText(e) {
  const code = e && e.code;
  if (code && has(`error.code.${code}`)) return t(`error.code.${code}`, { msg: e.message });
  return (e && e.message) || String(e);
}

async function parse(res) {
  const type = res.headers.get('content-type') || '';
  const body = type.includes('json') ? await res.json().catch(() => null) : null;
  if (!res.ok) throw new ApiError((body && body.error) || `HTTP ${res.status}`, res.status, body && body.code);
  return body;
}

async function req(method, path, { json, body, headers, signal, keepalive } = {}) {
  const h = { ...(headers || {}) };
  let payload = body;
  if (json !== undefined) { h['Content-Type'] = 'application/json'; payload = JSON.stringify(json); }
  let res;
  try { res = await fetch(BASE + path, { method, headers: h, body: payload, signal, keepalive: !!keepalive }); }
  catch (e) { throw new ApiError(t('error.offline'), 0, 'offline'); }
  return parse(res);
}

const get = (p, o) => req('GET', p, o);

/** upload with progress (XHR) */
function upload(path, file, onProgress, signal) {
  return new Promise((resolve, reject) => {
    if (signal && signal.aborted) { reject(new ApiError(t('error.cancelled'), 0, 'aborted')); return; }
    const x = new XMLHttpRequest();
    x.open('POST', BASE + path);
    x.responseType = 'json';
    x.upload.onprogress = e => { if (e.lengthComputable && onProgress) onProgress(e.loaded / e.total, e.loaded, e.total); };
    x.onload = () => (x.status >= 200 && x.status < 300 ? resolve(x.response) : reject(new ApiError((x.response && x.response.error) || `HTTP ${x.status}`, x.status, x.response && x.response.code)));
    x.onerror = () => reject(new ApiError(t('error.offline'), 0, 'offline'));
    x.onabort = () => reject(new ApiError(t('error.cancelled'), 0, 'aborted'));
    if (signal) signal.addEventListener('abort', () => x.abort());
    x.send(file);
  });
}

export const api = {
  info: () => get('/info'),
  report: () => get('/report'),
  update: refresh => get(`/update${refresh ? '?refresh=1' : ''}`),

  themes: () => get('/themes'),
  theme: n => get(`/themes/${enc(n)}`),
  createTheme: payload => req('POST', '/themes', { json: payload }),
  saveTheme: (n, payload) => req('PUT', `/themes/${enc(n)}`, { json: payload }),
  duplicate: (n, to) => req('POST', `/themes/${enc(n)}/duplicate`, { json: { to } }),
  rename: (n, to) => req('POST', `/themes/${enc(n)}/rename`, { json: { to } }),
  remove: n => req('DELETE', `/themes/${enc(n)}`),
  packUrl: n => `${BASE}/themes/${enc(n)}/pack`,
  async packBlob(n) {
    let r;
    try { r = await fetch(`${BASE}/themes/${enc(n)}/pack`); }
    catch (e) { throw new ApiError(t('error.offline'), 0, 'offline'); }
    if (!r.ok) throw new ApiError(t('error.exportFail'), r.status);
    return r.blob();
  },
  importPack: (blob, replace) => req('POST', `/import${replace ? `?replace=${enc(replace)}` : ''}`, { body: blob, headers: { 'Content-Type': 'application/octet-stream' } }),

  assetUrl: (n, kind, file, v) => `${BASE}/themes/${enc(n)}/assets/${kind}/${enc(file)}${v ? `?v=${v}` : ''}`,
  uploadAsset: (n, kind, file, onProgress, signal) => upload(`/themes/${enc(n)}/assets/${kind}?filename=${enc(file.name)}`, file, onProgress, signal),
  deleteAsset: (n, kind, file) => req('DELETE', `/themes/${enc(n)}/assets/${kind}/${enc(file)}`),

  thumbUrl: (n, v) => `${BASE}/themes/${enc(n)}/thumb${v ? `?v=${v}` : ''}`,
  putThumb: (n, blob) => req('PUT', `/themes/${enc(n)}/thumb`, { body: blob, headers: { 'Content-Type': blob.type || 'image/png' } }),

  prefs: () => get('/prefs'),
  savePrefs: (p, o) => req('PUT', '/prefs', { json: p, ...(o || {}) }),

  backupUrl: () => `${BASE}/backup`,
  backupCheck: () => get('/backup?check=1'),
  restore: blob => req('POST', '/restore', { body: blob, headers: { 'Content-Type': 'application/octet-stream' } }),

  ps5: () => get('/ps5'),
  savePs5: cfg => req('PUT', '/ps5', { json: cfg }),
  ps5Test: () => req('POST', '/ps5/test', { json: {} }),
  ps5Send: (theme, activate = true, turnOn = false) => req('POST', '/ps5/send', { json: { theme, activate, turnOn } }),
  ps5Themes: () => get('/ps5/themes'),
  ps5Use: name => req('POST', '/ps5/use', { json: { name } }),
  ps5Discover: () => req('POST', '/ps5/discover', { json: {} }),

  // covers: the games of the console and the pictures they use (kind: 'tile' | 'bg')
  ps5Games: () => get('/ps5/games'),
  ps5IconUrl: path => `${BASE}/ps5/icon?p=${enc(path)}`,
  ps5SysIconUrl: name => `${BASE}/ps5/sysicon?name=${enc(name)}`,
  covers: () => get('/ps5/covers'),
  coverUrl: (kind, name) => `${BASE}/ps5/covers/file?kind=${kind}&name=${enc(name)}`,
  uploadCover: (kind, name, blob, onProgress, signal) => upload(`/ps5/covers/file?kind=${kind}&name=${enc(name)}`, blob, onProgress, signal),
  deleteCover: (kind, name) => req('DELETE', `/ps5/covers/file?kind=${kind}&name=${enc(name)}`),
  saveCoverSettings: patch => req('PUT', '/ps5/covers/settings', { json: patch }),

  // the home screen through Home Screen Manager and the live wallpaper through LiveShell (both run on the PS5)
  home: () => get('/ps5/home'),
  homeTile: id => get(`/ps5/home/tile?id=${enc(id)}`),
  homeIconUrl: id => `${BASE}/ps5/home/icon?id=${enc(id)}`,
  homeHide: (id, hidden) => req('POST', '/ps5/home/hide', { json: { id, hidden } }),
  homeUnhideAll: () => req('POST', '/ps5/home/unhide-all', { json: {} }),
  homeName: (id, name) => req('POST', '/ps5/home/name', { json: { id, name } }),
  homeTab: (id, to) => req('POST', '/ps5/home/tab', { json: { id, to } }),
  homeOrder: items => req('PUT', '/ps5/home/order', { json: { items } }),
  homeOrderClear: () => req('DELETE', '/ps5/home/order'),
  homeRefresh: () => req('POST', '/ps5/home/refresh', { json: {} }),
  live: () => get('/ps5/live'),
  livePower: on => req('POST', '/ps5/live/power', { json: { on } }),
  liveUse: path => req('POST', '/ps5/live/use', { json: { path } }),
  liveDelete: path => req('POST', '/ps5/live/delete', { json: { path } }),
  liveThumbUrl: (path, v) => `${BASE}/ps5/live/thumb?path=${enc(path)}${v ? `&v=${v}` : ''}`,
  liveThumb: (name, blob) => req('POST', `/ps5/live/thumb?name=${enc(name)}`, { body: blob, headers: { 'Content-Type': blob.type } }),
  liveUpload: (name, file, onProgress, signal) => upload(`/ps5/live/upload?name=${enc(name)}`, file, onProgress, signal),
  // the start-up sounds, through Home Screen Manager too (experimental): a job on the console, followed by its number
  bootSound: () => get('/ps5/bootsound'),
  bootSoundUpload: (which, file, volume, onProgress, signal) => upload(`/ps5/bootsound/upload?which=${enc(which)}&volume=${enc(volume)}&name=${enc(file.name)}`, file, onProgress, signal),
  bootSoundJob: job => get(`/ps5/bootsound/job?job=${enc(job)}`),
  bootSoundCancel: () => req('POST', '/ps5/bootsound/cancel', { json: {} }),
  bootSoundReset: which => req('POST', '/ps5/bootsound/reset', { json: { which } }),

  // SteamGridDB through the local server (the API key stays on this PC)
  sgdb: () => get('/sgdb'),
  sgdbKey: key => req('PUT', '/sgdb/key', { json: { key } }),
  sgdbSearch: q => get(`/sgdb/search?q=${enc(q)}`),
  sgdbGrids: (id, fmt, page = 0) => get(`/sgdb/grids?id=${enc(id)}&fmt=${fmt}${page ? `&page=${page}` : ''}`),
  sgdbImgUrl: url => `${BASE}/sgdb/img?u=${enc(url)}`,

  // theme gallery: a public list, read by the local server (only from PS5 Theme Studio's gallery repository)
  gallery: refresh => get(`/gallery${refresh ? '?refresh=1' : ''}`),
  galleryPreviewUrl: id => `${BASE}/gallery/preview?id=${enc(id)}`,
  galleryInstall: id => req('POST', '/gallery/install', { json: { id } }),

  async galleryPackage(payload) {
    let r;
    try { r = await fetch(`${BASE}/gallery/package`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(payload) }); }
    catch (e) { throw new ApiError(t('error.offline'), 0, 'offline'); }
    return r.ok ? r.blob() : parse(r);
  },

  examples: () => get('/examples'),
  importExample: name => req('POST', `/examples/${enc(name)}/import`, { json: {} }),
};
