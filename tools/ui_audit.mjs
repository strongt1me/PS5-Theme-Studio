// UI check of the web editor (the page the PS5 browser shows), in every language and at the window sizes of
// the PS5 browser zoomed in: texts left in English, labels cut off, a page wider than the window, text covered
// by another element, text with too little contrast (tools/page_checks.mjs), and JavaScript errors.
//
//   node tools/ui_audit.mjs [--langs de,en,es,fr,it] [--sizes 1540x700,1232x560,1027x467,880x400,765x350,312x143]
//                           [--shots <dir>] [--edge "C:\...\msedge.exe"] [--out report.json] [--views <regexp>]
//
// It starts its own editor (app/server.py with an empty data folder, demo games) and Edge headless, opens
// every tab, sub view, menu and panel, and saves nothing. With --shots it also keeps a picture of each view
// (the whole page at the first size, the window at the others). Exit code 1 when something was found.
// 1540x700 is the PS5 browser at 100 %, 765x350 at 200 %, 312x143 its largest zoom.
//
// Part of a modified version of ZhiThemes by Zhi (GPL-3.0, see NOTICE).
import { spawn } from 'node:child_process';
import { existsSync, mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { PAGE_CHECKS } from './page_checks.mjs';
import { freePorts } from './free_ports.mjs';

const ROOT = join(dirname(fileURLToPath(import.meta.url)), '..');
const args = process.argv.slice(2);
const opt = (name, dflt) => { const i = args.indexOf(name); return i >= 0 ? args[i + 1] : dflt; };
const LANGS = opt('--langs', 'de,en,es,fr,it').split(',');
const SIZES = opt('--sizes', '1540x700,1232x560,1027x467,880x400,765x350,312x143').split(',').map(s => s.split('x').map(Number));
const SHOTS = opt('--shots', '');
const OUT = opt('--out', '');
const ONLY = new RegExp(opt('--views', '.'));
const EDGE = opt('--edge', ['C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',
  'C:/Program Files/Microsoft/Edge/Application/msedge.exe'].find(p => existsSync(p)));
const { web: PORT, cdp: CDP } = await freePorts('web', 'cdp');
const sleep = ms => new Promise(r => setTimeout(r, ms));

const children = [];
const run = (cmd, argv) => { const p = spawn(cmd, argv, { stdio: 'ignore' }); children.push(p); return p; };
const stopAll = () => { for (const p of children.splice(0)) { try { p.kill(); } catch { /* gone */ } } };
process.on('exit', stopAll);

async function waitHttp(url) {
  for (let i = 0; i < 150; i++) { try { if ((await fetch(url)).status < 500) return; } catch { /* not up */ } await sleep(150); }
  throw new Error('not up: ' + url);
}

// ---------------------------------------------------------------- the editor and the browser
const data = mkdtempSync(join(tmpdir(), 'ui-audit-data-'));
const profile = mkdtempSync(join(tmpdir(), 'ui-audit-edge-'));
run('python', ['-I', join(ROOT, 'app', 'server.py'), '--port', String(PORT), '--data', data, '--no-update-check']);
const URL0 = `http://127.0.0.1:${PORT}/classic`;
await waitHttp(URL0);
if (!EDGE) throw new Error('Edge not found: pass --edge <msedge.exe or chrome.exe>');
run(EDGE, ['--headless=new', '--disable-gpu', '--no-first-run', '--no-default-browser-check', '--hide-scrollbars',
  `--remote-debugging-port=${CDP}`, `--user-data-dir=${profile}`, '--window-size=1540,700', 'about:blank']);
let targets = [];
for (let i = 0; i < 100 && !targets.some(t => t.type === 'page'); i++) {
  try { targets = await (await fetch(`http://127.0.0.1:${CDP}/json`)).json(); } catch { /* not up */ }
  await sleep(150);
}
const ws = new WebSocket(targets.find(t => t.type === 'page').webSocketDebuggerUrl);
await new Promise((res, rej) => { ws.addEventListener('open', res, { once: true }); ws.addEventListener('error', rej, { once: true }); });
let seq = 0;
const waiting = new Map();
ws.addEventListener('message', e => { const m = JSON.parse(e.data); if (m.id && waiting.has(m.id)) { waiting.get(m.id)(m); waiting.delete(m.id); } });
/* one DevTools call; one that gets no answer in 60 s (a busy computer) stops the audit rather than letting it wait for ever */
const send = (method, params = {}) => new Promise((resolve, reject) => {
  const i = ++seq;
  const t = setTimeout(() => { waiting.delete(i); reject(new Error('no answer to ' + method + ' in 60 s')); }, 60000);
  waiting.set(i, m => { clearTimeout(t); resolve(m); });
  ws.send(JSON.stringify({ id: i, method, params }));
});
const js = async code => {
  const r = await send('Runtime.evaluate', { expression: `(async () => { ${PAGE} ${code} })()`, awaitPromise: true, returnByValue: true });
  if (r.result?.exceptionDetails) throw new Error('page: ' + JSON.stringify(r.result.exceptionDetails).slice(0, 300));
  return r.result?.result?.value;
};
let W = 0, H = 0;
async function size(w, h) { W = w; H = h; await send('Emulation.setDeviceMetricsOverride', { width: w, height: h, deviceScaleFactor: 1, mobile: false }); await sleep(250); }
async function shot(name, full) {
  if (!SHOTS) return;
  let h = H;
  if (full) h = Math.min(8000, Math.max(H, await js('return document.documentElement.scrollHeight')));
  if (h !== H) await send('Emulation.setDeviceMetricsOverride', { width: W, height: h, deviceScaleFactor: 1, mobile: false });
  await sleep(h !== H ? 400 : 50);
  const r = await send('Page.captureScreenshot', { format: 'png' });
  writeFileSync(join(SHOTS, name + '.png'), Buffer.from(r.result.data, 'base64'));
  if (h !== H) { await send('Emulation.setDeviceMetricsOverride', { width: W, height: H, deviceScaleFactor: 1, mobile: false }); await sleep(250); }
}

// ---------------------------------------------------------------- in the page
/* texts that end in "…" on purpose: a side bar tab's second line, the status line, the theme button, game names
   under their pictures (the whole text is in the view they open) */
const CUT_OK = 'nav#tabs .tt small, #status, #status *, #btnThemes, #btnThemes *, .ct-game span, .fold-game span, .fold-games span';
/* drawn previews and code are not checked; the theme list, the More menu, the update panel, open pop-ups and
   messages open over the page on purpose */
const CHECK = JSON.stringify({ cutOk: CUT_OK, skip: 'pre, code, svg, .stage, .screen, .stagebox, #codebox, #logview',
  layers: '#themesPanel.open, #moreMenu.open, #updPanel.open, details[open] .pop, details[open] > :not(summary), .toast',
  /* the strip of tabs above the editor on a narrow screen scrolls sideways */
  sideways: 'nav#tabs .tablist' });
const PAGE = PAGE_CHECKS + `
  const sleep = ms => new Promise(r => setTimeout(r, ms));
  const $ = s => document.querySelector(s);
  const click = s => { const el = typeof s === 'string' ? $(s) : s; if (!shown(el)) return false; el.click(); return true; };
  const tab = id => click('nav#tabs button.tab[data-tab="' + id + '"]');
  const layout = () => check(${CHECK});
`;

// the views: [name, script that opens it (false = not there at this size)]
const TABS = ['background', 'row', 'top', 'hub', 'folders', 'tiles', 'system', 'extras', 'experimental'];
const VIEWS = [
  ['screen-home', `tab('visual'); await sleep(500); click('#vpages button[data-p="home"]'); await sleep(400); return click('button[data-mode="preview"]') || true;`],
  ['screen-element', `const c = [...document.querySelectorAll('#vpanel button')].find(b => shown(b) && b.textContent.trim().length > 2); if (!c) return false; c.click(); return true;`],
  ['screen-boxes', `tab('visual'); await sleep(300); return click('button[data-mode="boxes"]');`],
  ['screen-layers', `click('button[data-mode="preview"]'); await sleep(300); const d = [...document.querySelectorAll('.vbar details')][0]; if (!d) return false; d.open = true; return true;`],
  ['screen-settings', `document.querySelectorAll('.vbar details').forEach(d => d.open = false); return click('#vpages button[data-p="settings"]');`],
  ['screen-settings-side', `return click('#vsyssub button[data-s="side"]');`],
  ['screen-trophies', `click('#vsyssub button[data-s="list"]'); await sleep(200); return click('#vpages button[data-p="trophy"]');`],
  ...TABS.map(id => ['tab-' + id, `click('#vpages button[data-p="home"]'); const a = $('#advSwitch'); if (a.checked) a.click(); await sleep(200); return tab('${id}');`]),
  ['tiles-game', `tab('tiles'); await sleep(600); return click('#ctgames .ct-game');`],
  ['folders-media', `tab('folders'); await sleep(500); const b = [...document.querySelectorAll('main button')].find(x => /^(Media|Medien|Multimedia|Multimédia|Contenido multimedia)$/i.test(x.textContent.trim())); return b ? (b.click(), true) : false;`],
  ...TABS.map(id => ['advanced-' + id, `const a = $('#advSwitch'); if (!a.checked) a.click(); await sleep(200); return tab('${id}');`]),
  ...[0, 1, 2].map(i => ['info-' + ['logs', 'code', 'about'][i], `tab('tools'); await sleep(400); return click([...document.querySelectorAll('#tabhead .th-sub button')][${i}]);`]),
  // the message the O button opens on the start view in the PS5 browser (shown here directly), in its three states
  ...['ask', 'closing', 'failed'].map(m => ['exit-' + m, `$('#exitAsk').querySelectorAll('[data-ea]').forEach(p => { p.hidden = p.dataset.ea !== '${m}'; });
    $('#exitAsk').hidden = false; await sleep(200); return !$('#exitAsk').hidden;`]),
  ['search-nothing', `if (!$('#exitAsk').hidden) click('#exitAskStay'); $('#exitAsk').querySelectorAll('[data-ea]').forEach(p => { p.hidden = p.dataset.ea !== 'ask'; }); await sleep(200); const s = $('#search'); if (!shown(s)) return false; s.value = 'zzqq'; s.dispatchEvent(new Event('input', { bubbles: true })); return true;`],
  ['theme-panel', `const s = $('#search'); s.value = ''; s.dispatchEvent(new Event('input', { bubbles: true })); tab('row'); await sleep(300); return click('#btnThemes');`],
  ['more-menu', `document.body.click(); await sleep(200); return click('#btnMore');`],
  ['language-menu', `document.body.click(); await sleep(200); const d = $('#ztLangMenu'); d.open = true; return shown(d);`],
];

// words of the English texts and of a pack's translations: a text with English words only is left in English
function englishCheck(lang) {
  if (lang === 'en') return () => false;
  const pack = JSON.parse(readFileSync(join(ROOT, 'lang', lang + '.json'), 'utf8'));
  const manualPath = join(ROOT, 'lang', '_manual', lang + '.json');
  const manual = existsSync(manualPath) ? JSON.parse(readFileSync(manualPath, 'utf8')) : { strings: {} };
  const strings = { ...pack.strings, ...manual.strings };
  const words = s => (s.match(/[A-Za-zÀ-ÿ]{3,}/g) || []).map(w => w.toLowerCase());
  const en = new Set(Object.keys(strings).flatMap(words)), tr = new Set(Object.values(strings).flatMap(words));
  const done = new Set(Object.values(strings).map(s => s.replace(/\s+/g, ' ').trim()));
  const DEMO = /^(Extra game \d+|Game \d+|DAVE THE DIVER|Ratchet|PS5-ECAM|Planet Zoo|Overcooked|NFS Most|Wind Waker|EA FC|Dolphin|DREDGE|Emulator|Default|The First Berserker|Hades|Greak|\[\d\d:\d\d:\d\d\]|====)/;
  return text => {
    /* a whole HTML string not found is no problem by itself: its texts are then looked up one by one */
    if (text.startsWith('<html>')) return false;
    const t = text.replace(/\s+/g, ' ').trim();
    if (!t || DEMO.test(t) || done.has(t)) return false;
    const w = words(t).filter(x => !/^(ps5|zhithemes|steamgriddb|png|jpeg|webp|mp4|webm|apng|gif|url|ftp|usb|github|debug|log|logs|steam|theme|themes|ztheme|fps|utc)$/.test(x));
    if (!w.length) return false;
    const english = w.filter(x => en.has(x) && !tr.has(x)).length;
    return english * 2 >= w.length && english >= 1;
  };
}

// ---------------------------------------------------------------- the round
if (SHOTS) mkdirSync(SHOTS, { recursive: true });
await send('Page.enable');
/* JavaScript errors of the page: exceptions nobody caught, console.error, and the browser's own error lines
   (a request that failed); each view gets the ones that came while it opened */
let jsErrors = [];
ws.addEventListener('message', e => {
  const m = JSON.parse(e.data), p = m.params;
  if (m.method === 'Runtime.exceptionThrown') jsErrors.push('exception: ' + String(p.exceptionDetails.exception?.description || p.exceptionDetails.text).split('\n')[0].slice(0, 200));
  else if (m.method === 'Runtime.consoleAPICalled' && (p.type === 'error' || p.type === 'assert')) jsErrors.push('console.' + p.type + ': ' + p.args.map(a => a.value ?? a.description ?? '').join(' ').slice(0, 200));
  /* the PC has no PS5 system icons (/sysicon answers 404 there, the editor then leaves the picture out) */
  else if (m.method === 'Log.entryAdded' && p.entry.level === 'error' && !/\/sysicon\?name=[\w-]+$/.test(p.entry.url || '')) jsErrors.push('browser: ' + p.entry.text.slice(0, 160) + (p.entry.url ? ' ' + p.entry.url.replace(/^https?:\/\/[^/]+/, '') : ''));
});
await send('Runtime.enable');
await send('Log.enable');
/* the audit opens the editor a few hundred times in a row: a computer can run out of network buffers
   then and drop one. The page is loaded once more, up to the same view; an error that comes then counts. */
const outOfBuffers = where => {
  if (!jsErrors.some(t => /net::ERR_NO_BUFFER_SPACE/.test(t))) return false;
  console.log(`  ${where}: the computer had no network buffer left for a file, opening it once more (${jsErrors.splice(0).join(' | ')})`);
  return true;
};
const report = {};
let problems = 0;
try {
  for (const lang of LANGS) {
    const isEnglish = englishCheck(lang);
    const found = report[lang] = { english: [], layout: {}, js: {} };
    const errorsOf = where => { for (const t of jsErrors.splice(0)) (found.js[t] = found.js[t] || []).push(where); };
    await size(...SIZES[0]);
    await send('Page.navigate', { url: URL0 });
    await sleep(1500);
    await js(`localStorage.clear(); localStorage.setItem('ztLang', '${lang}'); localStorage.setItem('ztI18nCollect', '1');`);
    for (const [si, [w, h]] of SIZES.entries()) {
      await size(w, h);
      const load = async () => { await send('Page.navigate', { url: URL0 }); await sleep(2500); };
      await load();
      if (outOfBuffers(`(${lang}) start @${w}`)) await load();
      errorsOf(`start @${w}`);
      const views = VIEWS.filter(([n]) => ONLY.test(n));
      for (const [i, [name, open]] of views.entries()) {
        let there = await js(open);
        await sleep(there ? 700 : 0);
        if (outOfBuffers(`(${lang}) ${name} @${w}`)) {
          await load(); /* a view goes on from the ones before it: open those again too */
          for (const [, before] of views.slice(0, i)) if (await js(before)) await sleep(700);
          there = await js(open);
          await sleep(there ? 700 : 0);
        }
        errorsOf(`${name} @${w}`);
        if (!there) continue;
        const issues = await js('return layout()');
        for (const x of issues) {
          const key = `${x.kind}: "${x.text}"${x.where ? ' (' + x.where + ')' : ''}`;
          (found.layout[key] = found.layout[key] || []).push(`${name} @${w}`);
        }
        await shot(`${lang}-${w}-${name}`, si === 0);
      }
      if (si === 0) {
        const dump = await js('return ZT_I18N.dump()');
        found.english = dump.missing.filter(isEnglish);
      }
    }
    await js(`localStorage.removeItem('ztI18nCollect');`);
    const nl = Object.keys(found.layout).length, nj = Object.keys(found.js).length;
    problems += found.english.length + nl + nj;
    console.log(`\n== ${lang}: ${found.english.length} texts in English, ${nl} display problems, ${nj} JavaScript errors`);
    for (const t of found.english) console.log('  EN  ' + JSON.stringify(t.slice(0, 160)));
    for (const [k, v] of Object.entries(found.layout)) console.log('  LAY ' + k + '  <- ' + [...new Set(v)].slice(0, 6).join(', '));
    for (const [k, v] of Object.entries(found.js)) console.log('  JS  ' + k + '  <- ' + [...new Set(v)].slice(0, 6).join(', '));
  }
} finally {
  if (OUT) writeFileSync(OUT, JSON.stringify(report, null, 1) + '\n');
  await Promise.race([send('Browser.close'), sleep(2000)]);
  ws.close();
  stopAll();
  await sleep(500);
  for (const d of [data, profile]) { try { rmSync(d, { recursive: true, force: true }); } catch { /* still in use */ } }
}
process.exit(problems ? 1 : 0);
