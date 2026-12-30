// UI check of PS5 Theme Studio (studio/), in every language, dark and light, at several window sizes: texts
// cut off, boxes past the window's edges, text covered by another element, text with too little contrast
// (tools/page_checks.mjs), controls a screen reader or the keyboard cannot use (tools/access_checks.mjs), texts left in
// English, and JavaScript errors.
//
//   node tools/studio_audit.mjs [--langs de,en,es,fr,it] [--looks dark,light] [--sizes 1600x1000,1100x700,640x720]
//                               [--shots <dir>] [--out report.json] [--views <regexp>] [--edge "C:\...\msedge.exe"]
//
// Everything runs on this PC, as for tools/docs_shots.mjs: the Studio with demo themes made through its New theme
// dialog, a PS5 stand-in (a second local server), the Home Screen Manager / LiveShell stand-in of tests/ and a gallery
// stand-in (a local folder served like the gallery repository). No console and no web site is asked, and nothing
// is written into the repository. With --shots it keeps a picture of each view. Exit code 1 when something was found.
//
// Part of a modified version of ZhiThemes by Zhi (GPL-3.0, see NOTICE).
import { spawn } from 'node:child_process';
import { existsSync, mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { PAGE_CHECKS } from './page_checks.mjs';
import { ACCESS_CHECKS } from './access_checks.mjs';
import { freePorts } from './free_ports.mjs';

const ROOT = join(dirname(fileURLToPath(import.meta.url)), '..');
const args = process.argv.slice(2);
const opt = (name, dflt) => { const i = args.indexOf(name); return i >= 0 ? args[i + 1] : dflt; };
const LANGS = opt('--langs', 'de,en,es,fr,it').split(',');
const LOOKS = opt('--looks', 'dark,light').split(',');
const SIZES = opt('--sizes', '1600x1000,1100x700,640x720').split(',').map(s => s.split('x').map(Number));
const SHOTS = opt('--shots', '');
const OUT = opt('--out', '');
const ONLY = new RegExp(opt('--views', '.'));
const EDGE = opt('--edge', ['C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',
  'C:/Program Files/Microsoft/Edge/Application/msedge.exe', '/usr/bin/microsoft-edge', '/usr/bin/google-chrome'].find(p => existsSync(p)));
const PYTHON = process.platform === 'win32' ? 'python' : 'python3';
const PORTS = await freePorts('studio', 'ps5', 'gallery', 'hh', 'live', 'ctl', 'cdp');
const LOCALE = { de: 'de-DE', en: 'en-US', es: 'es-ES', fr: 'fr-FR', it: 'it-IT' };
const THEMES = ['Nova', 'Vega', 'Orion']; /* names that are no text of the Studio (the English check) */
const sleep = ms => new Promise(r => setTimeout(r, ms));
/* the audit opens the Studio several thousand times in a row: a computer can run out of network buffers then and
   drop a file. Such a view is opened once more; when it fails the second time too, the error counts. */
const OUT_OF_BUFFERS = /net::ERR_NO_BUFFER_SPACE/;

const children = [];
function run(cmd, argv, what) {
  const p = spawn(cmd, argv, { stdio: ['ignore', 'ignore', 'pipe'] });
  let err = '';
  p.stderr.on('data', d => { err = (err + d).slice(-2000); });
  p.on('exit', code => { if (code && !p.killed) console.error(`${what} stopped (${code}): ${err}`); });
  children.push(p);
  return p;
}
const stopAll = () => { for (const p of children.splice(0)) { try { p.kill(); } catch { /* gone */ } } };
process.on('exit', stopAll);
async function waitHttp(url, what) {
  for (let i = 0; i < 150; i++) { try { if ((await fetch(url)).status < 500) return; } catch { /* not up */ } await sleep(150); }
  throw new Error(`${what} did not start (${url})`);
}

// the Studio with a gallery stand-in: app/server.py's make_server with another gallery address (as in tests/)
const LAUNCHER = String.raw`
import hashlib, http.server, json, os, struct, sys, threading, zlib
app_dir, data, port, ps5_hh, gal = sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4]), sys.argv[5]
gal_port, live_port, ctl_port = int(sys.argv[6]), int(sys.argv[7]), int(sys.argv[8])
sys.path.insert(0, app_dir)
import server

def png(w, h, top, bottom):
    rows = []
    for y in range(h):
        c = bytes(int(top[i] + (bottom[i] - top[i]) * y / (h - 1)) for i in range(3))
        rows.append(b'\x00' + c * w)
    def chunk(t, d):
        return struct.pack('>I', len(d)) + t + d + struct.pack('>I', zlib.crc32(t + d) & 0xffffffff)
    return (b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', w, h, 8, 2, 0, 0, 0))
            + chunk(b'IDAT', zlib.compress(b''.join(rows))) + chunk(b'IEND', b''))

themes = []
for i, (gid, name, a, b) in enumerate([('aurora', 'Aurora', (20, 60, 120), (120, 40, 160)),
                                       ('sunset-drive', 'Sunset Drive', (240, 120, 60), (60, 20, 80)),
                                       ('mono-grid', 'Mono Grid', (30, 30, 30), (90, 90, 90))]):
    body = ('theme %s' % gid).encode() * 50
    for rel, d in (('themes/%s.ztheme' % gid, body), ('previews/%s.png' % gid, png(320, 180, a, b))):
        p = os.path.join(gal, *rel.split('/'))
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, 'wb') as f:
            f.write(d)
    themes.append({'id': gid, 'name': name, 'author': 'Example author %d' % (i + 1), 'license': 'CC BY 4.0',
                   'file': 'themes/%s.ztheme' % gid, 'size': len(body), 'sha256': hashlib.sha256(body).hexdigest(),
                   'preview': 'previews/%s.png' % gid, 'added': '2026-12-0%d' % (i + 1),
                   'description': {'en': 'A calm example theme with soft colours.', 'de': 'Ein ruhiges Beispiel-Theme mit sanften Farben.'}})
with open(os.path.join(gal, 'index.json'), 'w') as f:
    json.dump({'format': 1, 'themes': themes}, f)

class H(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *a, **kw):
        super().__init__(*a, directory=gal, **kw)
    def log_message(self, *a):
        pass
g = http.server.ThreadingHTTPServer(('127.0.0.1', gal_port), H)
threading.Thread(target=g.serve_forever, daemon=True).start()
httpd = server.make_server(data, port, studio_dir=os.path.join(app_dir, '..', 'studio'), allow_loopback_ps5=True,
                           hh_port=ps5_hh, gallery_base='http://127.0.0.1:%d/' % gal_port, update_url='',
                           live_port=live_port, live_ctl_port=ctl_port)
httpd.serve_forever()
`;

// ---------------------------------------------------------------- the browser (Chrome DevTools Protocol)
let jsErrors = [];
async function browser(lang, profile) {
  run(EDGE, ['--headless=new', '--disable-gpu', '--hide-scrollbars', '--no-first-run', '--no-default-browser-check',
    `--remote-debugging-port=${PORTS.cdp}`, `--lang=${LOCALE[lang] || lang}`, `--user-data-dir=${profile}`,
    '--window-size=1600,1000', 'about:blank'], 'Edge');
  let targets = [];
  for (let i = 0; i < 100 && !targets.some(t => t.type === 'page'); i++) {
    try { targets = await (await fetch(`http://127.0.0.1:${PORTS.cdp}/json`)).json(); } catch { /* not up */ }
    await sleep(150);
  }
  const page = targets.find(t => t.type === 'page');
  if (!page) throw new Error('Edge did not start: pass --edge <path of msedge.exe or chrome.exe>');
  const ws = new WebSocket(page.webSocketDebuggerUrl);
  await new Promise((res, rej) => { ws.addEventListener('open', res, { once: true }); ws.addEventListener('error', rej, { once: true }); });
  let seq = 0;
  const waiting = new Map();
  ws.addEventListener('message', e => {
    const m = JSON.parse(e.data), p = m.params;
    if (m.id && waiting.has(m.id)) { waiting.get(m.id)(m); waiting.delete(m.id); return; }
    if (m.method === 'Runtime.exceptionThrown') jsErrors.push('exception: ' + String(p.exceptionDetails.exception?.description || p.exceptionDetails.text).split('\n')[0].slice(0, 200));
    else if (m.method === 'Runtime.consoleAPICalled' && (p.type === 'error' || p.type === 'assert')) jsErrors.push('console.' + p.type + ': ' + p.args.map(a => a.value ?? a.description ?? '').join(' ').slice(0, 200));
    /* a video LiveShell has no picture for (on a USB stick): the card shows a placeholder */
    else if (m.method === 'Log.entryAdded' && p.entry.level === 'error' && !/\/api\/v1\/ps5\/live\/thumb\?/.test(p.entry.url || '')) jsErrors.push('browser: ' + p.entry.text.slice(0, 160) + (p.entry.url ? ' ' + p.entry.url.replace(/^https?:\/\/[^/]+/, '') : ''));
  });
  /* one DevTools call; one that gets no answer in 60 s (a busy computer) stops the audit rather than letting it wait for ever */
  const send = (method, params = {}) => new Promise((resolve, reject) => {
    const i = ++seq;
    const t = setTimeout(() => { waiting.delete(i); reject(new Error('no answer to ' + method + ' in 60 s')); }, 60000);
    waiting.set(i, m => { clearTimeout(t); resolve(m); });
    ws.send(JSON.stringify({ id: i, method, params }));
  });
  const js = async code => {
    const r = await send('Runtime.evaluate', { expression: `(async () => { ${PAGE} ${code} })()`, awaitPromise: true, returnByValue: true });
    if (r.result?.exceptionDetails) throw new Error('page: ' + JSON.stringify(r.result.exceptionDetails).slice(0, 400));
    return r.result?.result?.value;
  };
  await send('Page.enable');
  await send('Runtime.enable');
  await send('Log.enable');
  await send('Emulation.setEmulatedMedia', { features: [{ name: 'prefers-reduced-motion', value: 'reduce' }] });
  return { send, js, close: async () => { await Promise.race([send('Browser.close'), sleep(2000)]); ws.close(); } };
}

// ---------------------------------------------------------------- in the page
/* the drawn PS5 preview and the theme pictures are the theme's look, not the Studio's: not checked; menus,
   tooltips and messages open over the page on purpose */
const CHECK = JSON.stringify({ cutOk: '.ellipsis, .sr-only', skip: 'svg, canvas, pre, code, .stage-frame, .thumb, .pv-wall',
  layers: '.popover, .toasts, .toast, [role=tooltip], .tip, .editor.panel-open > section.panel', sideways: '.crop-stage' }); /* the crop window shows a part of a bigger picture */
const PAGE = PAGE_CHECKS + ACCESS_CHECKS + `
  const sleep = ms => new Promise(r => setTimeout(r, ms));
  const vis = el => el && el.getBoundingClientRect().width > 0;
  const all = sel => [...document.querySelectorAll(sel)].filter(vis);
  const one = sel => all(sel)[0];
  const dlg = () => all('[role=dialog]').pop();
  const setVal = (el, v) => { el.value = v; el.dispatchEvent(new Event('input', { bubbles: true })); };
  async function until(fn, what, ms = 15000) {
    for (const end = Date.now() + ms; Date.now() < end; await sleep(150)) { const el = await fn(); if (el) return el; }
    throw new Error('not found: ' + what);
  }
  const tr = async key => (await (await fetch('i18n/' + document.documentElement.lang + '.json')).json())[key];
  const named = async key => { const text = await tr(key); return all('button').find(b => b.textContent.trim() === text); };
  /* a picture as if it had been chosen in the file dialog that the page has just opened */
  async function choosePicture(w, h) {
    const c = Object.assign(document.createElement('canvas'), { width: w, height: h }), x = c.getContext('2d');
    x.fillStyle = '#3a6'; x.fillRect(0, 0, w, h); x.fillStyle = '#fd6'; x.fillRect(w / 4, h / 4, w / 2, h / 2);
    const blob = await new Promise(r => c.toBlob(r, 'image/png')), dt = new DataTransfer();
    dt.items.add(new File([blob], 'picture.png', { type: 'image/png' }));
    const i = [...document.querySelectorAll('input[type=file]')].pop();
    i.files = dt.files; i.dispatchEvent(new Event('change', { bubbles: true }));
  }
  const layout = lang => [...check(${CHECK}), ...access({ lang, skip: '.stage-frame, .thumb, .pv-wall, svg' })];
  /* the texts on the page that are an English text of the Studio left untranslated */
  function english(en) {
    const out = new Set(), w = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
    for (let n; (n = w.nextNode());) {
      const s = n.nodeValue.replace(/\\s+/g, ' ').trim(), el = n.parentElement;
      if (s && en.has(s) && el && shown(el) && !el.closest('svg, .stage-frame, .thumb')) out.add(s);
    }
    for (const el of document.querySelectorAll('input[placeholder], textarea[placeholder]')) if (shown(el) && en.has(el.placeholder.trim())) out.add(el.placeholder.trim());
    return [...out];
  }
`;

// the views: [name, address to open first ('' = go on from the view before), script that opens the view (false = not there)]
const EDITOR = `#/edit/${THEMES[0]}`;
const VIEWS = [
  ['welcome', '#/welcome', `return !!one('.welcome');`],
  ['welcome-2', '', `const b = one('.welcome .foot button.btn.primary'); if (!b) return false; b.click(); await sleep(600); return true;`],
  ['library', '#/', `return !!(await until(() => one('main .tcard'), 'the library'));`],
  ['new-theme', '', `one('main button.btn.primary').click(); await until(() => dlg(), 'the New theme dialog'); await sleep(500); return true;`],
  ['library-search', '#/', `const i = await until(() => one('main .lib-tools input'), 'the search'); setVal(i, 'zzqq'); await sleep(500); return true;`],
  ['theme-menu', '#/', `(await until(() => one('main .tcard .more'), 'the library')).click(); await sleep(500); return !!one('.popover');`],
  ['theme-rename', '', `(await named('menu.rename')).click(); await until(() => dlg(), 'the rename dialog'); await sleep(500); return true;`],
  ['theme-delete', '#/', `(await until(() => one('main .tcard .more'), 'the library')).click(); await sleep(400); (await named('menu.delete')).click(); await until(() => dlg(), 'the question'); await sleep(500); return true;`],
  ['language-menu', '#/', `const b = await until(() => one('.hdr-lang-code'), 'the language button'); b.closest('button').click(); await sleep(500); return !!one('.popover');`],
  ['ps5-menu', '#/', `const b = await until(() => one('.ps5-pill'), 'the PS5 button'); b.click(); await sleep(500); return !!one('.popover');`],
  /* the preview's scenes, then the editor's sections one after the other (as many as the rail has) */
  ...[1, 2, 3].map(i => ['scene-' + ['home', 'hub', 'settings', 'trophies'][i], i === 1 ? EDITOR : '', `await until(() => all('section.stage .seg[role=group]').length, 'the editor');
    const g = all('section.stage .seg[role=group]').pop(); g.querySelectorAll('button')[${i}].click(); await sleep(1200); return true;`]),
  ...[...Array(14).keys()].map(i => ['editor-' + (i + 1), i ? '' : EDITOR, `await until(() => all('nav.rail button').length, 'the editor');
    const b = all('nav.rail button')[${i}]; if (!b) return false; b.click(); await sleep(700); return true;`]),
  ['editor-search', EDITOR, `setVal(await until(() => one('.panel .search input'), 'the search'), 'a'); await sleep(900); return true;`],
  ['colour-picker', EDITOR, `await until(() => all('nav.rail button').length, 'the editor');
    for (const b of all('nav.rail button')) { b.click(); await sleep(400); const c = one('.colorbtn'); if (c) { c.click(); await sleep(500); return !!one('.popover'); } } return false;`],
  ['font-gallery', EDITOR, `await until(() => all('nav.rail button').length, 'the editor');
    for (const b of all('nav.rail button')) { b.click(); await sleep(500); const f = await named('font.gallery'); if (f) { f.click(); await until(() => dlg(), 'the fonts'); await sleep(1500); return true; } } return false;`],
  ['icons-all', EDITOR, `await until(() => all('nav.rail button').length, 'the editor');
    for (const b of all('nav.rail button')) { b.click(); await sleep(500); const f = await named('sysicons.all'); if (f) { f.click(); await sleep(1500); return true; } } return false;`],
  ['palette', EDITOR, `await until(() => one('nav.rail'), 'the editor'); document.dispatchEvent(new KeyboardEvent('keydown', { key: 'k', ctrlKey: true, bubbles: true })); await sleep(600);
    const i = one('.palette input, [role=dialog] input'); if (!i) return false; setVal(i, 'ti'); await sleep(600); return true;`],
  ['history', EDITOR, `await until(() => all('footer.statusbar button.st').length > 3, 'the status bar'); all('footer.statusbar button.st')[3].click(); await sleep(600); return true;`],
  ['health', EDITOR, `await until(() => all('footer.statusbar button.st').length > 4, 'the status bar'); all('footer.statusbar button.st')[4].click(); await until(() => dlg(), 'the check'); await sleep(600); return true;`],
  ['send', EDITOR, `(await until(() => one('.hdr-send'), 'Send')).click(); await until(() => dlg(), 'the Send dialog'); await sleep(2500); return true;`],
  ...[0, 1, 2, 3].map(i => ['settings-' + ['general', 'ps5', 'library', 'about'][i], i ? '' : '#/', `${i ? '' : `(await until(() => one('header button.icon'), 'Settings')).click(); await until(() => dlg(), 'the settings');`}
    all('[role=dialog] [role=tab]')[${i}].click(); await sleep(700); return true;`]),
  ['home-tiles', '#/home', `await until(() => one('main .hm-tabs'), 'Home screen'); await sleep(1500); return true;`],
  ['home-live', '#/home/live', `await until(() => one('main input[role=switch]'), 'the live wallpaper'); const s = one('main input[role=switch]'); if (!s.checked) { s.click(); await sleep(2500); } return true;`],
  ['home-rename', '#/home', `await until(() => one('main .hm-hide'), 'the tiles'); one('.hm-hide').nextElementSibling.click(); await until(() => dlg(), 'the rename dialog'); await sleep(500); return true;`],
  ['home-sound', '#/home/sound', `await until(() => one('main .bs-pick'), 'the sounds'); await sleep(1000); return true;`],
  ['covers', '#/covers', `await until(() => one('.cv-game'), 'Covers'); await sleep(1500); return true;`],
  ['covers-crop', '', `if (!(await named('covers.add'))) { one('.cv-game').click(); await until(() => named('covers.add'), 'the game'); }
    (await named('covers.add')).click(); await sleep(300); await choosePicture(900, 700); await until(() => one('.crop-stage'), 'the crop dialog'); await sleep(600); return true;`],
  ['covers-sgdb', '#/covers', `await until(() => one('.cv-game'), 'Covers'); await sleep(1000); const b = all('main button').find(b => /SteamGridDB/.test(b.textContent)); if (!b) return false; b.click(); await until(() => dlg(), 'the SteamGridDB dialog'); await sleep(800); return true;`],
  ['gallery', '#/gallery', `await until(() => all('main img, main .empty, main .err').length, 'the gallery'); await sleep(1500); return true;`],
  ['gallery-submit', '', `const b = all('.gal-foot button').pop(); if (!b) return false; b.click(); await until(() => one('.submit-grid canvas'), 'the picture in the submit dialog'); await sleep(600); return true;`],
  ['report', '#/', `document.dispatchEvent(new KeyboardEvent('keydown', { key: ',', ctrlKey: true, bubbles: true })); await until(() => dlg(), 'the settings'); all('[role=dialog] [role=tab]')[3].click(); await sleep(600);
    const b = one('.report-open'); if (!b) return false; b.click(); await until(() => one('[role=dialog] textarea[readonly]'), 'the report'); await sleep(600); return true;`],
];

// the English texts that a language translates (a text the same in both is no problem)
function englishSet(lang) {
  if (lang === 'en') return [];
  const en = JSON.parse(readFileSync(join(ROOT, 'studio', 'i18n', 'en.json'), 'utf8'));
  const tr = JSON.parse(readFileSync(join(ROOT, 'studio', 'i18n', lang + '.json'), 'utf8'));
  return Object.entries(en).filter(([k, v]) => typeof v === 'string' && typeof tr[k] === 'string' && tr[k] !== v
    && /[A-Za-z]{3}/.test(v) && !/[{<]/.test(v) && v.length >= 4).map(([, v]) => v.replace(/\s+/g, ' ').trim());
}

// ---------------------------------------------------------------- one language
async function auditLanguage(lang, tmp, found) {
  const dir = join(tmp, lang), studioData = join(dir, 'studio'), ps5Data = join(dir, 'ps5'), gal = join(dir, 'gallery');
  for (const d of [studioData, ps5Data, gal]) mkdirSync(d, { recursive: true });
  writeFileSync(join(studioData, 'ps5.json'), JSON.stringify({ host: '127.0.0.1', port: PORTS.ps5 }));
  writeFileSync(join(studioData, 'prefs.json'), JSON.stringify({ lang, appearance: LOOKS[0], reduceMotion: true }));
  /* the PS5's own system icons: plain squares here (Sony's are never part of this project) */
  const icons = join(ps5Data, 'SysIcons');
  mkdirSync(icons, { recursive: true });
  for (const name of JSON.parse(readFileSync(join(ROOT, 'studio', 'data', 'fields.json'), 'utf8')).systemIcons)
    writeFileSync(join(icons, name + '.svg'), '<svg xmlns="http://www.w3.org/2000/svg" width="64" height="64"><rect x="12" y="12" width="40" height="40" rx="8" fill="#fff"/></svg>');
  writeFileSync(join(dir, 'launch.py'), LAUNCHER);
  run(PYTHON, ['-I', join(ROOT, 'app', 'server.py'), '--port', String(PORTS.ps5), '--data', ps5Data], 'PS5 stand-in');
  run(PYTHON, ['-I', join(ROOT, 'tests', 'homescreen_standin.py'), '--hh-port', String(PORTS.hh), '--live-port', String(PORTS.live),
    '--ctl-port', String(PORTS.ctl)], 'Home Screen Manager stand-in');
  run(PYTHON, ['-I', join(dir, 'launch.py'), join(ROOT, 'app'), studioData, String(PORTS.studio), String(PORTS.hh), gal, String(PORTS.gallery), String(PORTS.live), String(PORTS.ctl)], 'Studio');
  await waitHttp(`http://127.0.0.1:${PORTS.ps5}/sysinfo`, 'PS5 stand-in');
  await waitHttp(`http://127.0.0.1:${PORTS.hh}/api/status`, 'Home Screen Manager stand-in');
  await waitHttp(`http://127.0.0.1:${PORTS.studio}/`, 'Studio');
  const base = `http://127.0.0.1:${PORTS.studio}/`;
  const b = await browser(lang, join(dir, 'edge'));
  const en = JSON.stringify(englishSet(lang));
  const goto = async hash => {
    await b.send('Page.navigate', { url: 'about:blank' }); await sleep(150);
    await b.send('Page.navigate', { url: base + hash }); await sleep(2200);
  };
  const errorsOf = where => { for (const t of jsErrors.splice(0)) (found.js[t] = found.js[t] || []).push(where); };
  /* --views: the views asked for, and the ones before them that they go on from */
  const wanted = new Set();
  VIEWS.forEach(([name], i) => { if (!ONLY.test(name)) return; for (let j = i; j >= 0; j--) { wanted.add(j); if (VIEWS[j][1]) break; } });
  try {
    // the welcome screen of the first start, then the demo themes, made through the New theme dialog
    for (const name of THEMES) {
      await goto('#/');
      await b.js(`(await until(() => one('main button.btn.primary'), 'New theme')).click();
        const d = await until(() => dlg() && dlg().querySelectorAll('.opt').length > 3 && dlg(), 'the New theme dialog');
        setVal(d.querySelector('input'), ${JSON.stringify(name)});
        d.querySelectorAll('.opt')[${THEMES.indexOf(name) + 1}].click(); await sleep(200);
        [...d.querySelectorAll('button.btn.primary')].pop().click(); await sleep(3000);
        (await until(() => one('.crumbs button'), 'the editor')).click(); await sleep(2000);`);
    }
    errorsOf('making the demo themes');
    for (const look of LOOKS) {
      await goto('#/');
      await b.js(`const p = await (await fetch('/api/v1/prefs')).json();
        await fetch('/api/v1/prefs', { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ ...p, lang: '${lang}', appearance: '${look}', reduceMotion: true }) });`);
      for (const [w, h] of SIZES) {
        await b.send('Emulation.setDeviceMetricsOverride', { width: w, height: h, deviceScaleFactor: 1, mobile: false });
        let open = false; /* the view before opened: the next one can go on from it */
        for (const [i, [name, hash, script]] of VIEWS.entries()) {
          if (!wanted.has(i)) continue;
          if (!hash && !open) continue;
          const at = `${name} ${look} @${w}`;
          let failure = null;
          for (let again = false; ; again = true) {
            if (hash) await goto(hash);
            else if (again) { /* open the views this one goes on from once more */
              let j = i;
              while (!VIEWS[j][1]) j--;
              await goto(VIEWS[j][1]);
              for (let k = j; k < i; k++) { await b.js(VIEWS[k][2]).catch(() => {}); await sleep(1000); }
            }
            failure = null;
            try { open = await b.js(script); } catch (e) { open = false; failure = e; }
            await sleep(500);
            if (again || !jsErrors.some(t => OUT_OF_BUFFERS.test(t))) break;
            jsErrors.splice(0);
            console.log(`  (${lang}) ${at}: the computer had no network buffer left for a file, opening the view once more`);
          }
          if (failure) (found.layout['view did not open: ' + failure.message.slice(0, 160)] ||= []).push(at);
          errorsOf(at);
          if (!open) continue;
          for (const x of await b.js(`return layout('${lang}')`)) {
            const key = `${x.kind}: "${x.text}"${x.where ? ' (' + x.where + ')' : ''}`;
            (found.layout[key] = found.layout[key] || []).push(at);
          }
          for (const t of await b.js(`return english(new Set(${en}))`)) (found.english[t] = found.english[t] || []).push(at);
          if (SHOTS) {
            const r = await b.send('Page.captureScreenshot', { format: 'png' });
            writeFileSync(join(SHOTS, `${lang}-${look}-${w}-${name}.png`), Buffer.from(r.result.data, 'base64'));
          }
        }
      }
    }
  } finally {
    await b.close();
    stopAll();
    await sleep(800);
  }
}

// ---------------------------------------------------------------- main
if (!EDGE) { console.error('Microsoft Edge not found: pass --edge <path of msedge.exe or chrome.exe>'); process.exit(2); }
if (SHOTS) mkdirSync(SHOTS, { recursive: true });
const tmp = mkdtempSync(join(tmpdir(), 'studio-audit-'));
const report = {};
let problems = 0, failed = false;
try {
  for (const lang of LANGS) {
    const found = report[lang] = { english: {}, layout: {}, js: {} };
    await auditLanguage(lang, tmp, found);
    const ne = Object.keys(found.english).length, nl = Object.keys(found.layout).length, nj = Object.keys(found.js).length;
    problems += ne + nl + nj;
    console.log(`\n== ${lang}: ${ne} texts in English, ${nl} display problems, ${nj} JavaScript errors`);
    for (const [k, v] of Object.entries(found.english)) console.log('  EN  ' + JSON.stringify(k.slice(0, 120)) + '  <- ' + [...new Set(v)].slice(0, 4).join(', '));
    for (const [k, v] of Object.entries(found.layout)) console.log('  LAY ' + k + '  <- ' + [...new Set(v)].slice(0, 6).join(', '));
    for (const [k, v] of Object.entries(found.js)) console.log('  JS  ' + k + '  <- ' + [...new Set(v)].slice(0, 6).join(', '));
  }
} catch (e) {
  failed = true;
  console.error('ERROR:', e.message);
} finally {
  stopAll();
  if (OUT) writeFileSync(OUT, JSON.stringify(report, null, 1) + '\n');
  await sleep(1000);
  try { rmSync(tmp, { recursive: true, force: true }); } catch { /* Edge may still hold a file */ }
}
process.exit(failed ? 2 : problems ? 1 : 0);
