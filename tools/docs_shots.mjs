// Screenshots for the user guides: docs/manual/img/<lang>/<shot>.webp and docs/manual/img/marks.json
// (where the numbered marks of each picture go). Everything runs on this PC: the Studio with demo
// themes, a PS5 stand-in (a second Studio server, which answers like the payload in offline mode)
// and the Home Screen Manager / LiveShell stand-in from tests/. No console is asked.
//
//   node tools/docs_shots.mjs [--lang de,fr] [--only home-tiles,home-live] [--edge "C:\...\msedge.exe"] [--keep]
//
// Without --lang it takes every language of docs/manual/manual.json (the languages the Studio speaks).
// With --only it writes just these pictures; the others stay as they are.
//
// Needs Node 22 or newer, Python on the PATH and Microsoft Edge (or Chrome via --edge). The pictures
// show an example address (192.168.0.50) instead of the stand-in's, and the version line a real
// console would show.
import { spawn } from 'node:child_process';
import { existsSync, mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { createServer } from 'node:net';
import { tmpdir } from 'node:os';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const ROOT = join(dirname(fileURLToPath(import.meta.url)), '..');
const OUT = join(ROOT, 'docs', 'manual', 'img');
const PORTS = { studio: 4461, ps5: 4462, hh: 18090, live: 19050, ctl: 19051, cdp: 9341 };
const W = 1600, H = 1000;
const EXAMPLE_IP = '192.168.0.50';
const VERSION = JSON.parse(readFileSync(join(ROOT, 'studio', 'brand.json'), 'utf8')).version;
// per language: the demo themes (the texts use these names), the name typed in the New theme picture,
// what the command palette picture searches for, and the browser's language
const SAMPLE = {
  de: { themes: ['Neon-Nacht', 'Klar-Blau', 'Retro'], mine: 'Mein-Theme', sound: 'Mein-Sound.wav', search: 'Kachel', locale: 'de-DE' },
  en: { themes: ['Neon-Night', 'Clean-Blue', 'Retro'], mine: 'My-Theme', sound: 'My-Sound.wav', search: 'tile', locale: 'en-US' },
  es: { themes: ['Noche-Neon', 'Azul-Claro', 'Retro'], mine: 'Mi-Tema', sound: 'Mi-sonido.wav', search: 'mosaico', locale: 'es-ES' },
  fr: { themes: ['Nuit-Neon', 'Bleu-Clair', 'Retro'], mine: 'Mon-Theme', sound: 'Mon-son.wav', search: 'vignette', locale: 'fr-FR' },
  it: { themes: ['Notte-Neon', 'Blu-Chiaro', 'Retro'], mine: 'Mio-Tema', sound: 'Mio-suono.wav', search: 'riquadri', locale: 'it-IT' },
};
const PRESET_CARD = [2, 1, 3]; // New theme dialog: blank, clean, neon, retro, ... (studio/js/presets.js)
const TAKEN = {}; // lang -> picture -> {w, h, marks}: written to img/marks.json

const args = process.argv.slice(2);
const opt = (name, dflt) => { const i = args.indexOf(name); return i >= 0 ? args[i + 1] : dflt; };
const GUIDE_LANGS = JSON.parse(readFileSync(join(ROOT, 'docs', 'manual', 'manual.json'), 'utf8')).languages;
const LANGS = opt('--lang', GUIDE_LANGS.join(',')).split(',').map(s => s.trim()).filter(Boolean);
for (const l of LANGS) if (!SAMPLE[l]) { console.error(`no sample data for ${l}: add it to SAMPLE in tools/docs_shots.mjs`); process.exit(2); }
// a label of the Studio in the language (studio/i18n/<lang>.json, key like 'live.use')
function label(lang, key) {
  const texts = JSON.parse(readFileSync(join(ROOT, 'studio', 'i18n', `${lang}.json`), 'utf8'));
  const value = key in texts ? texts[key] : key.split('.').reduce((o, k) => o?.[k], texts); // flat keys or nested
  if (typeof value !== 'string') throw new Error(`studio/i18n/${lang}.json has no ${key}`);
  return value;
}
const ONLY = opt('--only', '').split(',').map(x => x.trim()).filter(Boolean);
const EDGE = opt('--edge', ['C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe',
  'C:\\Program Files\\Microsoft\\Edge\\Application\\msedge.exe', '/usr/bin/microsoft-edge', '/usr/bin/google-chrome']
  .find(p => existsSync(p)));
const PYTHON = process.platform === 'win32' ? 'python' : 'python3';
const sleep = ms => new Promise(r => setTimeout(r, ms));

function portFree(port) {
  return new Promise(res => {
    const s = createServer().once('error', () => res(false)).once('listening', () => s.close(() => res(true)));
    s.listen(port, '127.0.0.1');
  });
}

// a quiet tone of some seconds as a WAV file (16 bit, mono, 8 kHz)
function wav(seconds) {
  const n = seconds * 8000, out = Buffer.alloc(44 + n * 2);
  out.write('RIFF', 0); out.writeUInt32LE(36 + n * 2, 4); out.write('WAVEfmt ', 8); out.writeUInt32LE(16, 16);
  out.writeUInt16LE(1, 20); out.writeUInt16LE(1, 22); out.writeUInt32LE(8000, 24); out.writeUInt32LE(16000, 28);
  out.writeUInt16LE(2, 32); out.writeUInt16LE(16, 34); out.write('data', 36); out.writeUInt32LE(n * 2, 40);
  for (let i = 0; i < n; i++) out.writeInt16LE(Math.round(4000 * Math.sin(i * 0.17)), 44 + i * 2);
  return out;
}

async function waitHttp(url, what) {
  for (let i = 0; i < 100; i++) {
    try { const r = await fetch(url); if (r.status < 500) return; } catch { /* not up yet */ }
    await sleep(150);
  }
  throw new Error(`${what} did not start (${url})`);
}

const children = [];
function run(cmd, argv, what) {
  const p = spawn(cmd, argv, { stdio: ['ignore', 'ignore', 'pipe'] });
  let err = '';
  p.stderr.on('data', d => { err = (err + d).slice(-2000); });
  p.on('exit', code => { if (code && !p.killed) console.error(`${what} stopped (${code}): ${err}`); });
  children.push(p);
  return p;
}
function stopAll() { for (const p of children.splice(0)) { try { p.kill(); } catch { /* gone */ } } }

// ---------------------------------------------------------------- the browser (Chrome DevTools Protocol)
async function browser(lang, profile) {
  run(EDGE, ['--headless=new', '--disable-gpu', '--hide-scrollbars', '--no-first-run', '--no-default-browser-check',
    `--remote-debugging-port=${PORTS.cdp}`, `--lang=${SAMPLE[lang].locale}`, `--user-data-dir=${profile}`,
    `--window-size=${W},${H}`, 'about:blank'], 'Edge');
  let targets = [];
  for (let i = 0; i < 100 && !targets.some(t => t.type === 'page'); i++) {
    try { targets = await (await fetch(`http://127.0.0.1:${PORTS.cdp}/json`)).json(); } catch { /* not up yet */ }
    await sleep(150);
  }
  const page = targets.find(t => t.type === 'page');
  if (!page) throw new Error('Edge did not start: pass --edge <path of msedge.exe or chrome.exe>');
  const ws = new WebSocket(page.webSocketDebuggerUrl);
  await new Promise((res, rej) => { ws.addEventListener('open', res, { once: true }); ws.addEventListener('error', rej, { once: true }); });
  let id = 0;
  const waiting = new Map();
  ws.addEventListener('message', e => {
    const m = JSON.parse(e.data);
    if (m.id && waiting.has(m.id)) { waiting.get(m.id)(m); waiting.delete(m.id); }
  });
  const send = (method, params = {}) => new Promise(r => { const i = ++id; waiting.set(i, r); ws.send(JSON.stringify({ id: i, method, params })); });
  const js = async code => {
    const r = await send('Runtime.evaluate', { expression: `(async () => { ${code} })()`, awaitPromise: true, returnByValue: true });
    if (r.result?.exceptionDetails) throw new Error('page script: ' + JSON.stringify(r.result.exceptionDetails).slice(0, 400));
    return r.result?.result?.value;
  };
  await send('Page.enable');
  await send('Emulation.setEmulatedMedia', { features: [{ name: 'prefers-reduced-motion', value: 'reduce' }] });
  return { send, js, close: async () => { await Promise.race([send('Browser.close'), sleep(2000)]); ws.close(); } };
}

// helpers that run in the page
const PAGE_HELPERS = `
  const sleep = ms => new Promise(r => setTimeout(r, ms));
  const vis = el => el && el.getBoundingClientRect().width > 0;
  const all = sel => [...document.querySelectorAll(sel)].filter(vis);
  const one = sel => all(sel)[0];
  const btn = (text, root = document) => [...root.querySelectorAll('button, [role=tab]')].filter(vis).find(b => b.textContent.trim() === text);
  const dlg = () => all('[role=dialog]').pop();
  /* the innermost element that shows the label as its own text, not one that merely contains it */
  const exact = (els, text) => els.filter(e => e.textContent.trim() === text || [...e.childNodes].some(n => n.nodeType === 3 && n.nodeValue.trim() === text)).pop();
  const setVal = (el, v) => { el.value = v; el.dispatchEvent(new Event('input', { bubbles: true })); };
  /* waits until fn() gives an element (a slower PC needs longer for a dialog or a page) */
  async function until(fn, what, ms = 15000) {
    for (const end = Date.now() + ms; Date.now() < end; await sleep(150)) { const el = fn(); if (el) return el; }
    throw new Error('not found: ' + what);
  }
  /* the pictures show an example address and what a real console answers */
  function mask() {
    const rep = [[/127\\.0\\.0\\.1/g, '${EXAMPLE_IP}'], [/ZhiThemes 0\\.1\\.1-alpha · FW 9\\.60/g, 'PS5 Theme Studio ${VERSION} · FW 12.00']];
    const w = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
    for (let n; (n = w.nextNode());) for (const [a, b] of rep) if (a.test(n.nodeValue)) n.nodeValue = n.nodeValue.replace(a, b);
    for (const i of document.querySelectorAll('input')) {
      if (i.value === '127.0.0.1') i.value = '${EXAMPLE_IP}';
      if (i.value === '${PORTS.ps5}') i.value = '4444';
    }
    for (const t of document.querySelectorAll('.toast, .toasts > *')) t.remove();
  }
`;

async function goto(b, hash, wait = 2500) {
  await b.send('Page.navigate', { url: 'about:blank' });
  await sleep(200);
  await b.send('Page.navigate', { url: `http://127.0.0.1:${PORTS.studio}/${hash}` });
  await sleep(wait);
}

// a picture: setup (page script), then the marks (page script returning {id: element}) and the clip
async function shot(b, lang, name, { hash, setup = '', marks = '{}', clip = null, scale = 1, wait = 2500 }) {
  if (ONLY.length && !ONLY.includes(name)) return null;
  await b.send('Emulation.setDeviceMetricsOverride', { width: W, height: H, deviceScaleFactor: scale, mobile: false });
  if (hash !== undefined) await goto(b, hash, wait);
  /* a slower PC may not have drawn the page after the wait: the setup starts once what it clicks is there */
  const ready = hash?.startsWith('#/edit/') ? `one('.hdr-send') && one('nav.rail button')`
    : hash === '#/' ? `one('main button.btn.primary') && one('header button.icon')` : '';
  const res = await b.js(`${PAGE_HELPERS}
    ${ready ? `await until(() => ${ready}, 'the page ${hash}', 30000);` : ''}
    ${setup}
    await sleep(600);
    mask();
    await sleep(200);
    const els = (() => (${marks}))();
    const clipEl = ${clip ? `(${clip})` : 'null'};
    const c = clipEl ? clipEl.getBoundingClientRect() : { x: 0, y: 0, width: innerWidth, height: innerHeight };
    const pad = clipEl ? 12 : 0;
    const box = { x: Math.max(0, c.x - pad), y: Math.max(0, c.y - pad), width: Math.min(innerWidth, c.width + 2 * pad), height: Math.min(innerHeight, c.height + 2 * pad) };
    const out = {};
    for (const [id, el] of Object.entries(els)) {
      if (!el) { out[id] = null; continue; }
      const r = el.getBoundingClientRect();
      out[id] = [(r.x - box.x) / box.width, (r.y - box.y) / box.height, r.width / box.width, r.height / box.height].map(v => Math.round(v * 10000) / 100);
    }
    return { box, marks: out };`);
  const missing = Object.entries(res.marks).filter(([, v]) => !v).map(([k]) => k);
  if (missing.length) throw new Error(`${lang}/${name}: marks not found: ${missing.join(', ')}`);
  const r = await b.send('Page.captureScreenshot', { format: 'webp', quality: 86, clip: { ...res.box, scale: 1 }, captureBeyondViewport: false });
  if (!r.result?.data) throw new Error(`${lang}/${name}: no picture: ${JSON.stringify(r.error || r).slice(0, 300)}`);
  mkdirSync(join(OUT, lang), { recursive: true });
  writeFileSync(join(OUT, lang, `${name}.webp`), Buffer.from(r.result.data, 'base64'));
  console.log(`  ${lang}/${name}.webp  ${Object.keys(res.marks).length} marks`);
  const info = { w: Math.round(res.box.width * scale), h: Math.round(res.box.height * scale), marks: res.marks };
  (TAKEN[lang] ||= {})[name] = info;
  return info;
}

// ---------------------------------------------------------------- one language
async function shootLanguage(lang, tmp) {
  const studioData = join(tmp, lang, 'studio');
  const ps5Data = join(tmp, lang, 'ps5');
  mkdirSync(studioData, { recursive: true });
  mkdirSync(ps5Data, { recursive: true });
  writeFileSync(join(studioData, 'ps5.json'), JSON.stringify({ host: '127.0.0.1', port: PORTS.ps5 }));
  writeFileSync(join(studioData, 'prefs.json'), JSON.stringify({ lang, appearance: 'dark', reduceMotion: true }));

  run(PYTHON, ['-I', join(ROOT, 'app', 'server.py'), '--port', String(PORTS.ps5), '--data', ps5Data, '--no-update-check'], 'PS5 stand-in');
  run(PYTHON, ['-I', join(ROOT, 'tests', 'homescreen_standin.py'), '--hh-port', String(PORTS.hh), '--live-port', String(PORTS.live),
    '--ctl-port', String(PORTS.ctl)], 'Home Screen Manager stand-in');
  run(PYTHON, ['-I', join(ROOT, 'app', 'server.py'), '--port', String(PORTS.studio), '--data', studioData, '--no-update-check',
    '--allow-loopback-ps5', '--hsm-port', String(PORTS.hh), '--live-port', String(PORTS.live), '--live-ctl-port', String(PORTS.ctl)], 'Studio');
  await waitHttp(`http://127.0.0.1:${PORTS.ps5}/sysinfo`, 'PS5 stand-in');
  await waitHttp(`http://127.0.0.1:${PORTS.hh}/api/status`, 'Home Screen Manager stand-in');
  await waitHttp(`http://127.0.0.1:${PORTS.studio}/`, 'Studio');

  const b = await browser(lang, join(tmp, lang, 'edge'));
  const marks = {}; // what each picture returned (TAKEN keeps it by file name)
  const [neon, clean, retro] = SAMPLE[lang].themes;
  const L = k => JSON.stringify(label(lang, k)); // a label, quoted for the page scripts
  try {
    // the welcome screen of the first start
    marks.welcome = await shot(b, lang, 'welcome', { hash: '#/welcome', marks: `({})` });

    // the demo themes, made like a user makes them: New theme, a template, Create; back to the
    // library inside the app, so that the Studio saves the theme's picture on the way
    const themes = ONLY.length && ONLY.every(n => n.startsWith('home-')) ? [] : SAMPLE[lang].themes; // the Home screen's pictures need none
    for (const [i, name] of themes.entries()) {
      await goto(b, '#/', 1800);
      await b.js(`${PAGE_HELPERS}
        (await until(() => one('main button.btn.primary'), 'New theme')).click();
        const d = await until(() => dlg() && dlg().querySelectorAll('.opt').length > ${PRESET_CARD[i]} && dlg(), 'the New theme dialog');
        setVal(d.querySelector('input'), ${JSON.stringify(name)});
        d.querySelectorAll('.opt')[${PRESET_CARD[i]}].click(); await sleep(200);
        [...d.querySelectorAll('button.btn.primary')].pop().click(); await sleep(3500);
        (await until(() => one('.crumbs button'), 'the editor')).click(); await sleep(2500);`);
    }

    marks.newtheme = await shot(b, lang, 'new-theme', {
      hash: '#/', scale: 2, clip: 'dlg()',
      setup: `one('main button.btn.primary').click(); await sleep(900);
              const d = dlg(); setVal(d.querySelector('input'), ${JSON.stringify(SAMPLE[lang].mine)});
              d.querySelectorAll('.opt')[2].click(); await sleep(300);`,
      marks: `({ name: dlg().querySelector('input'), templates: dlg().querySelector('.opt-grid'), create: [...dlg().querySelectorAll('button.btn.primary')].pop() })`,
    });

    marks.library = await shot(b, lang, 'library', {
      hash: '#/',
      marks: `({ newtheme: one('main button.btn.primary'), import: all('main button.btn').find(b => b.textContent.includes('.ztheme')),
                 themes: one('main .tcard:not(.new)'), ps5: one('.ps5-pill'), gallery: one('.hdr-gallery'),
                 covers: all('.hdr-covers').find(b => !b.classList.contains('hdr-gallery') && !b.classList.contains('hdr-home')),
                 home: one('.hdr-home'), settings: one('header button.icon') })`,
    });

    const editor = `#/edit/${encodeURIComponent(neon)}`;
    marks.editor = await shot(b, lang, 'editor', {
      hash: editor, wait: 3500,
      setup: `all('nav.rail button')[0].click(); await sleep(1200);`,
      marks: `({ rail: one('nav.rail'), panel: one('section.panel'), stage: one('section.stage'),
                 scenes: all('section.stage .seg[role=group]').pop(), compare: all('section.stage button').find(b => /Original/i.test(b.textContent)),
                 history: all('footer.statusbar button.st')[3], health: all('footer.statusbar button.st')[4],
                 export: one('.hdr-export'), send: one('.hdr-send') })`,
    });
    marks.editorhub = await shot(b, lang, 'editor-hub', {
      hash: `#/edit/${encodeURIComponent(clean)}`, wait: 3500,
      setup: `all('nav.rail button')[2].click(); await sleep(500); all('section.stage .seg[role=group]').pop().querySelectorAll('button')[1].click(); await sleep(1500);`,
      marks: `({})`,
    });
    marks.editormusic = await shot(b, lang, 'editor-music', {
      hash: `#/edit/${encodeURIComponent(retro)}`, wait: 3500,
      setup: `all('nav.rail button')[6].click(); await sleep(1500);`,
      marks: `({})`,
    });
    marks.palette = await shot(b, lang, 'palette', {
      hash: editor, wait: 3000, scale: 2, clip: `one('.palette, [role=dialog]')`,
      setup: `document.dispatchEvent(new KeyboardEvent('keydown', { key: 'k', ctrlKey: true, bubbles: true })); await sleep(700);
              const i = one('.palette input, [role=dialog] input'); if (i) setVal(i, ${JSON.stringify(SAMPLE[lang].search)}); await sleep(700);`,
      marks: `({})`,
    });

    marks.settings = await shot(b, lang, 'settings-ps5', {
      hash: '#/', scale: 2, clip: 'dlg()',
      /* the settings body keeps a minimum height for the longer tabs; the PS5 tab is shorter, so the picture drops the empty rest */
      setup: `one('header button.icon').click(); await sleep(700); all('[role=dialog] [role=tab]')[1].click(); await sleep(600);
              dlg().querySelector('[role=tablist]').nextElementSibling.style.minHeight = '0'; await sleep(300);`,
      marks: `({ address: dlg().querySelector('input'), save: dlg().querySelector('button.btn.primary'),
                 test: [...dlg().querySelectorAll('button')].filter(vis)[[...dlg().querySelectorAll('button')].filter(vis).indexOf(dlg().querySelector('button.btn.primary')) + 1],
                 scan: [...dlg().querySelectorAll('button')].filter(vis)[[...dlg().querySelectorAll('button')].filter(vis).indexOf(dlg().querySelector('button.btn.primary')) + 2] })`,
    });

    marks.send = await shot(b, lang, 'send', {
      hash: editor, wait: 3500, scale: 2, clip: 'dlg()',
      setup: `one('.hdr-send').click(); await sleep(2500);`,
      marks: `({ ps5: dlg().querySelector('.dlg-body > *, .body > *') || dlg().querySelectorAll('div')[3],
                 activate: dlg().querySelector('[role=switch], input[type=checkbox]'),
                 send: [...dlg().querySelectorAll('button.btn.primary')].pop() })`,
    });

    marks.home = await shot(b, lang, 'home-tiles', {
      hash: '#/home', wait: 3000,
      marks: `({ views: one('.hm-tabs'), filters: one('main .chip').parentElement, hide: one('.hm-hide'),
                 rename: one('.hm-hide').nextElementSibling, order: one('.hm-ord'),
                 refresh: one('main button.btn.primary.sm') })`,
    });
    marks.live = await shot(b, lang, 'home-live', {
      hash: '#/home/live', wait: 3000,
      setup: `const s = one('main input[role=switch]'); if (s && !s.checked) { s.click(); await sleep(2500); }`,
      marks: `({ power: one('main input[role=switch]').closest('label') || one('main input[role=switch]'),
                 use: all('main button.btn.primary.sm, main button.btn.sm').find(b => b.textContent.trim() === ${L('live.use')}),
                 add: exact(all('main b'), ${L('live.add')})?.closest('label, button, div') })`,
    });
    // a sound of one's own at the power-on sound, converted by the stand-in
    await fetch(`http://127.0.0.1:${PORTS.hh}/api/bootsound/prepare?which=cold&volume=0&name=${encodeURIComponent(SAMPLE[lang].sound)}`, { method: 'POST', body: wav(6) });
    for (let i = 0; i < 6; i++) await fetch(`http://127.0.0.1:${PORTS.hh}/api/bulk/job?job=1`);
    marks.sound = await shot(b, lang, 'home-sound', {
      hash: '#/home/sound', wait: 3000,
      marks: `({ pick: one('[data-id="s:warm"] .bs-pick'), volume: one('[data-id="s:cold"] .bs-vol'),
                 restore: one('[data-id="s:cold"] .bs-reset') })`,
    });
    marks.covers = await shot(b, lang, 'covers', {
      hash: '#/covers', wait: 3500,
      marks: `({ games: one('.cv-game.on'), switches: one('.cv-switches'),
                 formats: all('.cv-body .seg').pop() || all('main .seg').pop(),
                 add: exact(all('main button'), ${L('covers.add')}),
                 sgdb: all('main button').find(b => /SteamGridDB/.test(b.textContent)) })`,
    });
  } finally {
    await b.close();
    stopAll();
    await sleep(800);
  }
}

// ---------------------------------------------------------------- main
if (!EDGE) { console.error('Microsoft Edge not found: pass --edge <path of msedge.exe or chrome.exe>'); process.exit(2); }
for (const [what, port] of Object.entries(PORTS)) {
  if (!await portFree(port)) { console.error(`port ${port} (${what}) is in use: stop what uses it and try again`); process.exit(2); }
}
const tmp = mkdtempSync(join(tmpdir(), 'ps5ts-docs-'));
const marksFile = join(OUT, 'marks.json');
const allMarks = existsSync(marksFile) ? JSON.parse(readFileSync(marksFile, 'utf8')) : {};
let failed = false;
try {
  for (const lang of LANGS) {
    console.log(`${lang}:`);
    await shootLanguage(lang, tmp);
    allMarks[lang] = ONLY.length ? { ...allMarks[lang], ...TAKEN[lang] } : TAKEN[lang];
  }
} catch (e) {
  failed = true;
  console.error('ERROR:', e.message);
} finally {
  stopAll();
  if (!args.includes('--keep')) { await sleep(1000); try { rmSync(tmp, { recursive: true, force: true }); } catch { /* Edge may still hold a file */ } }
}
if (!failed) {
  writeFileSync(marksFile, JSON.stringify(allMarks, null, 1) + '\n');
  console.log(`written: ${marksFile}`);
}
process.exit(failed ? 1 : 0);
