// Steps through the Studio that are easy to break and that no picture shows: two windows on one theme, a save that
// fails, an upload that outlives its theme, undo while a slider has the focus, another console while its games are shown,
// a dialog closed while it works.
//
//   node tools/studio_flows.mjs [--only <regexp>] [--edge "C:\...\msedge.exe"]
//
// Everything runs on this PC with its own ports and an empty data folder: the Studio, a PS5 stand-in (a second local
// server), the Home Screen Manager / LiveShell stand-in of tests/, and Edge or Chrome headless. Exit code 1 on a failure.
//
// Part of a modified version of ZhiThemes by Zhi (GPL-3.0, see NOTICE).
import { spawn } from 'node:child_process';
import { existsSync, mkdirSync, mkdtempSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { freePorts } from './free_ports.mjs';

const ROOT = join(dirname(fileURLToPath(import.meta.url)), '..');
const args = process.argv.slice(2);
const opt = (name, dflt) => { const i = args.indexOf(name); return i >= 0 ? args[i + 1] : dflt; };
const ONLY = new RegExp(opt('--only', '.'), 'i');
const EDGE = opt('--edge', ['C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',
  'C:/Program Files/Microsoft/Edge/Application/msedge.exe', '/usr/bin/microsoft-edge', '/usr/bin/google-chrome'].find(p => existsSync(p)));
if (!EDGE) { console.error('Edge or Chrome not found: --edge <path>'); process.exit(2); }
const PYTHON = process.platform === 'win32' ? 'python' : 'python3';
const PORTS = await freePorts('studio', 'ps5', 'hh', 'live', 'ctl', 'cdp');
const sleep = ms => new Promise(r => setTimeout(r, ms));

const children = [], tmp = mkdtempSync(join(tmpdir(), 'studio-flows-'));
const stopAll = () => {
  for (const p of children.splice(0)) { try { p.kill(); } catch { /* gone */ } }
  try { rmSync(tmp, { recursive: true, force: true, maxRetries: 5 }); } catch { /* Edge still holds it */ }
};
process.on('exit', stopAll);
const run = (cmd, argv) => { children.push(spawn(cmd, argv, { stdio: 'ignore' })); };
async function until(fn, what) {
  for (let i = 0; i < 150; i++) { try { const r = await fn(); if (r) return r; } catch { /* not up */ } await sleep(150); }
  throw new Error(what + ' did not start');
}

const studioData = join(tmp, 'studio'), ps5Data = join(tmp, 'ps5');
for (const d of [studioData, ps5Data]) mkdirSync(d);
writeFileSync(join(studioData, 'ps5.json'), JSON.stringify({ host: '127.0.0.1', port: PORTS.ps5 }));
writeFileSync(join(studioData, 'prefs.json'), JSON.stringify({ lang: 'en', welcomed: true, reduceMotion: true }));
run(PYTHON, ['-I', join(ROOT, 'app', 'server.py'), '--port', PORTS.ps5, '--data', ps5Data, '--no-update-check']);
run(PYTHON, ['-I', join(ROOT, 'tests', 'homescreen_standin.py'), '--hh-port', PORTS.hh, '--live-port', PORTS.live, '--ctl-port', PORTS.ctl]);
run(PYTHON, ['-I', join(ROOT, 'app', 'server.py'), '--port', PORTS.studio, '--data', studioData, '--no-update-check', '--allow-loopback-ps5',
  '--hsm-port', PORTS.hh, '--live-port', PORTS.live, '--live-ctl-port', PORTS.ctl]);
run(EDGE, ['--headless=new', '--disable-gpu', '--no-first-run', `--remote-debugging-port=${PORTS.cdp}`, `--user-data-dir=${join(tmp, 'edge')}`, '--window-size=1600,1000', 'about:blank']);
const base = `http://127.0.0.1:${PORTS.studio}`;
await Promise.all([until(async () => (await fetch(base + '/')).ok, 'the Studio'), until(async () => (await fetch(`http://127.0.0.1:${PORTS.ps5}/`)).ok, 'the PS5 stand-in')]);
const page = await until(async () => (await (await fetch(`http://127.0.0.1:${PORTS.cdp}/json`)).json()).find(t => t.type === 'page'), 'the browser');

const ws = new WebSocket(page.webSocketDebuggerUrl);
await new Promise((res, rej) => { ws.addEventListener('open', res, { once: true }); ws.addEventListener('error', rej, { once: true }); });
let seq = 0, errors = [];
const waiting = new Map();
ws.addEventListener('message', e => {
  const m = JSON.parse(e.data), p = m.params;
  if (m.id && waiting.has(m.id)) { waiting.get(m.id)(m); waiting.delete(m.id); return; }
  if (m.method === 'Runtime.exceptionThrown') errors.push(String(p.exceptionDetails.exception?.description || p.exceptionDetails.text).split('\n')[0]);
  else if (m.method === 'Runtime.consoleAPICalled' && p.type === 'error') errors.push('console.error: ' + p.args.map(a => a.value ?? a.description ?? '').join(' ').slice(0, 200));
});
const send = (method, params = {}) => new Promise((resolve, reject) => {
  const i = ++seq, t = setTimeout(() => { waiting.delete(i); reject(new Error('no answer to ' + method)); }, 40000);
  waiting.set(i, m => { clearTimeout(t); resolve(m); });
  ws.send(JSON.stringify({ id: i, method, params }));
});
// in the page: the Studio's own modules, so that a step can hold back an answer of the server
const PAGE = `
  const { app, ps5Address, setPrefs } = await import('/js/state.js'), { api, ApiError } = await import('/js/api.js'), { t } = await import('/js/i18n.js');
  const sleep = ms => new Promise(r => setTimeout(r, ms));
  const all = s => [...document.querySelectorAll(s)].filter(e => e.getBoundingClientRect().width > 0);
  const until = async (fn, what, ms = 12000) => { for (const end = Date.now() + ms; Date.now() < end; await sleep(50)) { const r = await fn(); if (r) return r; } throw new Error('not seen: ' + what); };
  const go = async (hash, ready) => { location.hash = hash; return until(ready, hash); };
  const press = key => until(() => all('button').find(b => b.textContent.trim() === t(key)), 'button ' + key).then(b => b.click());
  const dialog = key => until(() => all('[role=dialog] h2').some(x => x.textContent === t(key)), 'dialog ' + key);
  const noDialog = () => until(() => !document.querySelector('.scrim'), 'no dialog');
  const toasts = () => all('.toast .msg').map(x => x.textContent);
  const eq = (what, got, want) => { if (JSON.stringify(got) !== JSON.stringify(want)) throw new Error(what + ': ' + JSON.stringify(got) + ' instead of ' + JSON.stringify(want)); };
  const ok = (what, v) => { if (!v) throw new Error(what); };
  const theme = async name => { await api.createTheme({ name }).catch(e => { if (e.status !== 409) throw e; }); };
  const edit = async name => { await theme(name); await go('#/edit/' + name, () => app.editor && app.session && app.session.name === name && document.querySelector('.panel .ctl')); return app.session; };
  const onDisk = async name => (await (await fetch('/api/v1/themes/' + name)).json()).settings;
  const hold = (name, fn) => { const real = api[name]; let free; const gate = new Promise(r => { free = r; }); api[name] = async (...a) => { await gate; return (fn || real)(...a); }; return () => { api[name] = real; free(); }; };
  const picture = async (w, h, name) => { const c = Object.assign(document.createElement('canvas'), { width: w, height: h }), x = c.getContext('2d'); x.fillStyle = '#3a6'; x.fillRect(0, 0, w, h); return new File([await new Promise(r => c.toBlob(r, 'image/png'))], name, { type: 'image/png' }); };
`;
const js = async code => {
  const r = await send('Runtime.evaluate', { expression: `(async () => { ${PAGE} ${code} })()`, awaitPromise: true, returnByValue: true });
  if (r.result?.exceptionDetails) throw new Error(String(r.result.exceptionDetails.exception?.description || r.result.exceptionDetails.text).split('\n')[0]);
  return r.result?.result?.value;
};
const key = async (k, code, vk, ctrl) => { for (const type of ['rawKeyDown', 'keyUp']) await send('Input.dispatchKeyEvent', { type, key: k, code, windowsVirtualKeyCode: vk, modifiers: ctrl ? 2 : 0 }); };

const FLOWS = [
  ['undo while a slider has the focus', async () => {
    await js(`const s = await edit('Slider'); app.editor.setCategory('tiles');
      const r = await until(() => all('.ctl[data-key=tileSize] input[type=range], .panel .ctl input[type=range]')[0], 'a slider');
      window.__r = r; window.__was = r.value; r.focus(); r.value = r.max; r.dispatchEvent(new Event('input', { bubbles: true })); await sleep(100); eq('changed', s.canUndo, true);`);
    await key('z', 'KeyZ', 90, true);
    await js(`await sleep(150); eq('undone', app.session.canUndo, false); eq('the slider moved back', window.__r.value, window.__was); eq('it has the focus', document.activeElement === window.__r, true);`);
  }],
  ['"Reset section" puts back what its macros set, and its undo leaves later changes alone', () => js(`
    const s = await edit('Reset');
    const cat = (await import('/js/schema.js')).CATEGORIES.find(c => c.groups.some(g => (g.controls || []).some(x => x.macro === 'accent'))), line = (await import('/js/schema.js')).CATEGORIES.find(c => c.groups.some(g => (g.controls || []).some(x => x.group === 'focusLine')));
    app.editor.setCategory(cat.id); await sleep(100);
    const { accentPatch } = await import('/js/macros.js');
    s.patch(accentPatch('#ff0000')); ok('changed', Object.keys(s.settings).length > 3);
    await press('panel.reset'); eq('the accent is back', s.settings, {});
    app.editor.setCategory(line.id); s.patch({ focusLineAlpha: 0.3 }); await sleep(100); await press('panel.reset'); eq('and the strength of the line', s.settings, {});
    s.set('bgDim', 0.5); await sleep(50);
    const b = await until(() => all('.toast .act').pop(), 'Undo in the message'); b.click(); await sleep(100);
    eq('the later change stays', s.get('bgDim'), 0.5); ok('the reset is undone', s.get('focusLineAlpha') === 0.3);`)],
  ['the same theme in two windows: this one asks and keeps its version', () => js(`
    const s = await edit('Two'); s.set('bgDim', 0.4); await s.flush();
    await fetch('/api/v1/themes/Two', { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ settings: { bgDim: 0.7 } }) });
    s.set('tileSize', 150); s.flush().catch(() => {}); await dialog('conflict.title');
    eq('the other version is still there', await onDisk('Two'), { bgDim: 0.7 });
    await press('conflict.mine'); await noDialog(); await until(() => s.saveState === 'saved', 'saved');
    eq('this window won', await onDisk('Two'), { bgDim: 0.4, tileSize: 150 });`)],
  ['the same theme in two windows: this one loads the other version', () => js(`
    const s = await edit('Other'); s.set('bgDim', 0.4); await s.flush();
    await fetch('/api/v1/themes/Other', { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ settings: { bgDim: 0.7 } }) });
    s.set('tileSize', 150); s.flush().catch(() => {}); await dialog('conflict.title'); await press('conflict.other');
    await until(() => app.session && app.session !== s, 'the theme loaded again'); eq('its settings', app.session.settings, { bgDim: 0.7 });
    await sleep(1000); eq('and nothing written over it', await onDisk('Other'), { bgDim: 0.7 });`)],
  ['leaving while the save fails: asked, tried again, nothing lost', () => js(`
    const s = await edit('Fail'), real = api.saveTheme; api.saveTheme = async () => { throw new ApiError('x', 500, 'write-failed'); };
    s.set('bgDim', 0.4); location.hash = '#/'; await dialog('unsaved.title'); await press('unsaved.again'); await sleep(200); await dialog('unsaved.title');
    ok('still in the editor', document.querySelector('.editor')); api.saveTheme = real; await press('unsaved.again');
    await until(() => document.querySelector('main .tcard'), 'the library'); eq('saved', await onDisk('Fail'), { bgDim: 0.4 });`)],
  ['leaving while the save fails: given up', () => js(`
    const s = await edit('Drop'), real = api.saveTheme; api.saveTheme = async () => { throw new ApiError('x', 500, 'write-failed'); };
    s.set('bgDim', 0.4); location.hash = '#/'; await dialog('unsaved.title'); await press('unsaved.drop'); await until(() => document.querySelector('main .tcard'), 'the library');
    api.saveTheme = real; await sleep(300); eq('nothing saved', await onDisk('Drop'), {}); await noDialog();`)],
  ['a theme deleted meanwhile does not hold the user', () => js(`
    const s = await edit('Gone'); await api.remove('Gone'); s.set('bgDim', 0.4); location.hash = '#/'; await dialog('unsaved.title'); await press('unsaved.drop');
    await until(() => document.querySelector('main .lib-tools'), 'the library'); await noDialog();`)],
  ['an upload stops when its theme is left', async () => {
    const slow = on => send('Network.emulateNetworkConditions', { offline: false, latency: 0, downloadThroughput: -1, uploadThroughput: on ? 20000 : -1 });
    await js(`const s = window.__s = await edit('Late'); window.__f = new File([await picture(64, 36, 'x.png'), new Uint8Array(3e6)], 'slow.png', { type: 'image/png' });`);
    await slow(true);
    try {
      await js(`const s = window.__s; const up = s.uploadAsset('wallpaper', window.__f).then(() => 'arrived', e => e.code); await sleep(300); location.hash = '#/';
        eq('the upload', await up, 'aborted'); await until(() => toasts().some(x => x.includes('slow.png')), 'the message'); eq('later changes are refused', s.set('wallpaper', 'slow.png'), false);`);
    } finally { await slow(false); }
    await js(`await until(() => document.querySelector('main .tcard'), 'the library');`);
  }],
  ['quick switching keeps the undo steps of the theme and ends in the right view', () => js(`
    const s = await edit('Quick'); s.set('bgDim', 0.4); const { setLang } = await import('/js/i18n.js');
    await setLang('de'); await setLang('fr'); await setLang('en'); await until(() => app.editor && app.session === s && document.querySelector('.panel .ctl'), 'the same theme'); eq('its steps', s.undoStack.length, 1);
    location.hash = '#/covers'; location.hash = '#/home'; location.hash = '#/edit/Quick'; await until(() => app.editor && app.session && app.session !== s, 'the theme again'); eq('saved before', app.session.settings, { bgDim: 0.4 });`)],
  ['a broken address opens the library', () => js(`await go('#/edit/%E0%A4%A', () => document.querySelector('main .lib-tools'));`)],
  ['a look picked for a new theme goes into that theme only', () => js(`
    await edit('Bystander'); const { PRESETS } = await import('/js/presets.js');
    app.pendingPreset = { theme: 'Somewhere-else', id: PRESETS[0].id }; await go('#/', () => document.querySelector('main .tcard')); const s = await edit('Bystander'); await sleep(400);
    eq('untouched', s.settings, {});`)],
  ['closing the Send dialog while it sends: the result still comes', () => js(`
    await edit('Sent'); await until(() => app.ps5.status === 'online', 'the PS5 stand-in'); const free = hold('ps5Send'); app.editor.send(); await dialog('send.title');
    all('[role=dialog] .dialog-foot .btn.primary').pop().click(); await sleep(200); eq('the button says Close', all('[role=dialog] .dialog-foot button').map(b => b.textContent.trim()), [t('common.close')]);
    await press('common.close'); await noDialog(); free(); await until(() => toasts().includes(t('send.done', { name: 'Sent' })), 'the result');`)],
  ['the settings dialog follows the language', () => js(`
    await go('#/', () => document.querySelector('main .tcard')); document.dispatchEvent(new KeyboardEvent('keydown', { key: ',', ctrlKey: true, bubbles: true })); await dialog('settings.title');
    const pick = async n => { all('[role=dialog] button').find(b => b.textContent.includes(n)).click(); await until(() => document.documentElement.lang === n.slice(0, 2).toLowerCase(), n); await sleep(300); };
    await pick('Deutsch'); eq('title', all('[role=dialog] .dialog-head h2')[0].textContent, t('settings.title')); eq('button', all('[role=dialog] .dialog-foot button').pop().textContent.trim(), t('common.close'));
    await pick('English'); all('[role=dialog] .dialog-foot button').pop().click(); await noDialog();`)],
  ['a backup names the themes it has to leave out', () => js(`
    document.dispatchEvent(new KeyboardEvent('keydown', { key: ',', ctrlKey: true, bubbles: true })); await dialog('settings.title'); const real = api.backupCheck; api.backupCheck = async () => ({ themes: [], left: [{ name: 'Locked', error: 'x' }] });
    all('[role=dialog] [role=tab]')[2].click(); await sleep(150); await press('settings.backup'); await dialog('settings.backup'); ok('named', all('[role=dialog]').pop().textContent.includes('Locked')); await press('common.cancel'); api.backupCheck = real;
    await sleep(300); all('[role=dialog] .dialog-foot button').pop().click(); await noDialog();`)],
  ["someone else's theme runs nothing and loads nothing from outside", () => js(`
    const texts = [...(await (await fetch('/theme.js')).text()).matchAll(/^ {4}(\\w+): *'/gm)].map(m => m[1]); ok('its text fields: ' + texts.length, texts.length > 100);
    const outside = []; document.addEventListener('securitypolicyviolation', e => outside.push(e.violatedDirective + ' ' + e.blockedURI));
    const { CATEGORIES } = await import('/js/schema.js');
    for (const [name, value] of [['Html', i => 'x"><img src=x onerror=__x(' + i + ')>'], ['Css', i => 'red;background-image:url(http://outside.test/' + i + ')'], ['Pic', i => 'url(http://outside.test/' + i + ')'], ['Url', i => 'http://outside.test/' + i + '.png']]) {
      await theme(name); await api.saveTheme(name, { settings: Object.fromEntries(texts.map((k, i) => [k, value(i)])) }); await edit(name);
      for (const c of CATEGORIES) { app.editor.setCategory(c.id); await sleep(120); ok(name + ' in ' + c.id + ' became a tag', !document.querySelector('img[src="x"], [onerror]')); }
      app.editor.setCategory(CATEGORIES[0].id); location.hash = '#/'; await until(() => document.querySelector('main .tcard'), 'the library'); }
    eq('nothing was even tried', outside, []);`)],
  ['two pictures for one game at once get two numbers', () => js(`
    await go('#/covers', () => document.querySelector('.cv-game')); await until(() => all('button').some(b => b.textContent.trim() === t('covers.add')), 'Covers'); const names = [], real = api.uploadCover; let free; const gate = new Promise(r => { free = r; });
    api.uploadCover = async (kind, name, ...a) => { names.push(name); await gate; return real(kind, name, ...a); };
    for (let i = 0; i < 2; i++) { await press('covers.add'); await sleep(100); const dt = new DataTransfer(); dt.items.add(await picture(900, 700, i + '.png')); const f = [...document.querySelectorAll('input[type=file]')].pop(); f.files = dt.files; f.dispatchEvent(new Event('change', { bubbles: true }));
      await until(() => document.querySelector('.crop-stage'), 'the crop window'); await sleep(200); all('[role=dialog] .dialog-foot .btn.primary').pop().click(); await noDialog(); await until(() => names.length === i + 1, 'the upload'); }
    ok('different names: ' + names, names[0] !== names[1]); free(); await until(() => toasts().filter(x => x === t('covers.added')).length === 2, 'both added'); api.uploadCover = real;`)],
  ['another console: its games, never the ones before', () => js(`
    await go('#/covers', () => document.querySelector('.cv-game')); const was = ps5Address(); await api.savePs5({ host: '127.0.0.1', port: ${PORTS.ctl} }); const st = await import('/js/state.js'); await st.loadPs5Config(); st.emit('ps5', app.ps5);
    await until(() => !document.querySelector('.cv-game'), 'the old games gone'); ok('another address', ps5Address() !== was);
    await api.savePs5({ host: '127.0.0.1', port: ${PORTS.ps5} }); await st.loadPs5Config(); st.emit('ps5', app.ps5); await until(() => document.querySelector('.cv-game'), 'its games again');`)],
];

let fails = 0;
await send('Page.enable'); await send('Runtime.enable'); await send('Network.enable');
await send('Page.navigate', { url: base + '/#/' });
await until(() => js(`return !!document.querySelector('header .ps5-pill')`).catch(() => false), 'the page');
for (const [name, fn] of FLOWS) {
  if (!ONLY.test(name)) continue;
  errors = [];
  let why = '';
  try { await fn(); } catch (e) { why = e.message; }
  if (!why && errors.length) why = 'JavaScript: ' + errors.join(' | ');
  console.log(why ? `FAIL ${name}\n       ${why}` : `ok   ${name}`);
  if (why) { fails++; await send('Page.reload'); await sleep(1500); }
}
console.log(fails ? `${fails} failed` : 'all ok');
await Promise.race([send('Browser.close'), sleep(2000)]);
ws.close();
process.exit(fails ? 1 : 0);
