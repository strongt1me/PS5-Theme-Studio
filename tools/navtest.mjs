// Back and the O button of the web editor, in every language: the browser's Back button on a computer, and
// in the PS5 browser the O button (it arrives as the Escape key): a short O goes back view by view, on the
// start view it opens "Close the browser?", O held down closes the browser (POST /browser/close, answered
// here by the test).
//
//   node tools/navtest.mjs [--langs de,en,es,fr,it] [--shots <dir>] [--edge "C:\...\msedge.exe"]
//
// It starts its own editor (app/server.py with an empty data folder) and Edge headless, the PS5 browser
// played by its user agent and key events as the PS5 sends them (measured on firmware 12.00: keyup about
// 0.1 s after the keydown, held a keydown every ~80 ms without the repeat flag). Exit code 1 on a failure.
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
const LANGS = opt('--langs', 'de,en,es,fr,it').split(',');
const SHOTS = opt('--shots', '');
const EDGE = opt('--edge', ['C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',
  'C:/Program Files/Microsoft/Edge/Application/msedge.exe'].find(p => existsSync(p)));
const { web: PORT, cdp: CDP } = await freePorts('web', 'cdp');
const PS5_UA = 'Mozilla/5.0 (PlayStation; PlayStation 5/12.00) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/15.4 Safari/605.1.15';
const PC_UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/140.0 Safari/537.36 Edg/140.0';
const sleep = ms => new Promise(r => setTimeout(r, ms));
if (!EDGE) { console.error('Edge not found: --edge <path to msedge.exe>'); process.exit(2); }
if (SHOTS) mkdirSync(SHOTS, { recursive: true });

const children = [];
const temp = [mkdtempSync(join(tmpdir(), 'navtest-data-')), mkdtempSync(join(tmpdir(), 'navtest-edge-'))];
const stopAll = () => {
  for (const p of children.splice(0)) { try { p.kill(); } catch { /* gone */ } }
  for (const d of temp) { try { rmSync(d, { recursive: true, force: true, maxRetries: 5 }); } catch { /* Edge still holds it */ } }
};
process.on('exit', stopAll);
const run = (cmd, argv) => { const p = spawn(cmd, argv, { stdio: 'ignore' }); children.push(p); return p; };

run('python', ['-I', join(ROOT, 'app', 'server.py'), '--port', String(PORT), '--data', temp[0], '--no-update-check']);
for (let i = 0; ; i++) {
  try { if ((await fetch(`http://127.0.0.1:${PORT}/classic`)).ok) break; } catch { /* not up */ }
  if (i > 150) throw new Error('editor not up');
  await sleep(150);
}
run(EDGE, ['--headless=new', '--disable-gpu', '--no-first-run', `--remote-debugging-port=${CDP}`, `--user-data-dir=${temp[1]}`, 'about:blank']);
let targets = [];
for (let i = 0; !targets.some(t => t.type === 'page'); i++) {
  try { targets = await (await fetch(`http://127.0.0.1:${CDP}/json`)).json(); } catch { /* not up */ }
  if (i > 150) throw new Error('Edge not up');
  await sleep(150);
}
const ws = new WebSocket(targets.find(t => t.type === 'page').webSocketDebuggerUrl);
await new Promise(r => ws.addEventListener('open', r, { once: true }));
let id = 0;
const wait = new Map();
ws.addEventListener('message', e => { const m = JSON.parse(e.data); if (m.id && wait.has(m.id)) { wait.get(m.id)(m); wait.delete(m.id); } });
/* one DevTools call; one that gets no answer in 30 s stops the test (rather than waiting for ever) */
const send = (method, params = {}) => new Promise((resolve, reject) => {
  const i = ++id;
  const t = setTimeout(() => { wait.delete(i); reject(new Error('no answer to ' + method)); }, 30000);
  wait.set(i, m => { clearTimeout(t); resolve(m); });
  ws.send(JSON.stringify({ id: i, method, params }));
});
const js = async code => {
  const r = await send('Runtime.evaluate', { expression: `(async () => { ${code} })()`, awaitPromise: true, returnByValue: true });
  if (r.result?.exceptionDetails) throw new Error(JSON.stringify(r.result.exceptionDetails).slice(0, 400));
  return r.result?.result?.value;
};
let fails = 0;
const check = (name, ok, got) => { console.log((ok ? 'ok   ' : 'FAIL ') + name + (ok ? '' : '  got: ' + JSON.stringify(got))); if (!ok) fails++; };
const state = () => js(`const b = document.getElementById('exitAsk'); return { len: history.length, st: history.state,
  tab: document.querySelector('nav#tabs button.tab.on')?.dataset.tab, sel: !!document.querySelector('#vpanel button.back.top'),
  ask: !b.hidden, h3: b.querySelector('h3').textContent, p: [...b.querySelectorAll('p')].filter(x => !x.hidden).map(x => x.textContent),
  mode: [...new Set([...b.querySelectorAll('[data-ea]')].filter(x => !x.hidden).map(x => x.dataset.ea))].join(), closes: window.__close || [],
  more: document.getElementById('moreMenu').classList.contains('open'), page: document.querySelector('#vpages button.on')?.dataset.p,
  upd: document.getElementById('updPanel').classList.contains('open'), updWrap: !document.getElementById('updWrap').hidden };`);
/* records whether the page stopped each Escape, and answers POST /browser/close itself while __fakeClose is set */
const probe = () => js(`window.__esc = []; window.__close = []; window.__fakeClose = true; if (!window.__escOn) { window.__escOn = 1;
  window.addEventListener('keydown', e => { if (e.key === 'Escape') setTimeout(() => window.__esc.push(e.defaultPrevented), 0); }, true);
  const f0 = window.fetch;
  window.fetch = (u, o) => { if (!String(u).includes('/browser/close')) return f0(u, o);
    window.__close.push(String(o && o.body)); return window.__fakeClose ? Promise.resolve(new Response('{"ok":true}')) : f0(u, o); }; }`);
/* O = Escape, as the PS5 browser sends it; true when the page stopped it (preventDefault) */
const oDown = async (repeat = false) => {
  await js(`window.__esc = [];`);
  await send('Input.dispatchKeyEvent', { type: 'rawKeyDown', key: 'Escape', code: 'Escape', windowsVirtualKeyCode: 27, nativeVirtualKeyCode: 27, autoRepeat: repeat });
  await sleep(60);
  return (await js(`return window.__esc[0];`)) === true;
};
const oUp = () => send('Input.dispatchKeyEvent', { type: 'keyUp', key: 'Escape', code: 'Escape', windowsVirtualKeyCode: 27, nativeVirtualKeyCode: 27 });
const oPress = async () => { const p = await oDown(); await sleep(90); await oUp(); await sleep(350); return p; };
/* O held for `ms`: keydowns every ~80 ms, no keyup (the caller lets go); true when all were stopped */
const oHold = async ms => { const t0 = Date.now(); let all = await oDown(); while (Date.now() - t0 < ms) { await sleep(80); all = (await oDown(true)) && all; } return all; };
const shot = async name => {
  if (!SHOTS) return;
  const r = await send('Page.captureScreenshot', { format: 'png' });
  writeFileSync(join(SHOTS, name + '.png'), Buffer.from(r.result.data, 'base64'));
};
const open = async (lang, ua) => {
  await send('Network.setUserAgentOverride', { userAgent: ua });
  await send('Page.navigate', { url: `http://127.0.0.1:${PORT}/classic` });
  await sleep(1500);
  await js(`localStorage.clear(); localStorage.setItem('ztLang', '${lang}');`);
  await send('Page.navigate', { url: `http://127.0.0.1:${PORT}/classic` });
  await sleep(2500);
  await probe();
};
/* Games row tab, back to the Screen tab, an element picked in its list */
const toElement = async () => {
  await js(`document.querySelector('nav#tabs button.tab[data-tab="row"]').click();`); await sleep(500);
  await js(`document.querySelector('nav#tabs button.tab[data-tab="visual"]').click();`); await sleep(500);
  await js(`const c = [...document.querySelectorAll('#vpanel button')].find(b => b.offsetParent && b.textContent.trim().length > 2); c.click();`); await sleep(500);
};

try {
  await send('Page.enable');
  await send('Network.enable');
  await send('Emulation.setDeviceMetricsOverride', { width: 1540, height: 700, deviceScaleFactor: 1, mobile: false });
  for (const lang of LANGS) {
    // ---------------------------------------------------------------- the PS5 browser
    await open(lang, PS5_UA);
    let s = await state();
    const len0 = s.len;
    console.log(`\n== ${lang} PS5 browser`);
    check('start view, no question', s.tab === 'visual' && !s.sel && !s.ask, s);
    // a browser whose keyup was not seen yet: keydowns 0.4 s apart are two presses, a lost keyup closes nothing
    check('keyup not seen yet: O opens the question', await oDown() && (s = await state()).ask && s.mode === 'ask', s);
    await sleep(400);
    check('keyup not seen yet, a second O 0.4 s later: a press of its own, the question closes', await oDown() && !(s = await state()).ask, s);
    await sleep(1200);
    check('keyup not seen yet, O down 1.2 s without repeats: no closing', !(s = await state()).ask && !s.closes.length, s);
    await oUp(); await sleep(200);
    await toElement();
    s = await state();
    check('element open', s.sel && s.tab === 'visual', s);
    check('O: stopped, back to the element list', await oPress() && !(s = await state()).sel && s.tab === 'visual' && !s.ask, s);
    check('O: stopped, back to the previous tab (Games row)', await oPress() && (s = await state()).tab === 'row' && !s.ask, s);
    check('O: stopped, back to the start view', await oPress() && (s = await state()).tab === 'visual' && !s.sel && !s.ask, s);
    check('O on the start view: stopped, the question opens', await oPress() && (s = await state()).ask && s.mode === 'ask', s);
    console.log('   question:', s.h3, '|', s.p.join(' | '), '|', await js(`return document.getElementById('exitAskStay').textContent;`));
    await sleep(300); await shot(`${lang}-ps5-exit-ask`);
    check('short O while the question is open: stopped, the question closes', await oPress() && !(s = await state()).ask, s);
    // O held 0.7 s: the question, no closing
    let held = await oHold(700);
    await oUp(); await sleep(300);
    s = await state();
    check('O held 0.7 s on the start view: all stopped, the question opens and stays, no closing', held && s.ask && s.mode === 'ask' && !s.closes.length, s);
    await js(`document.getElementById('exitAskStay').click();`); await sleep(300);
    check('"OK": the question closes, start view', !(s = await state()).ask && s.tab === 'visual', s);
    // O held 1.3 s: the browser closes
    held = await oHold(1300);
    s = await state();
    check('O held 1.3 s: all stopped, "Closing the browser…", one POST /browser/close', held && s.ask && s.mode === 'closing' && s.closes.length === 1, s);
    console.log('   closing:', s.p.join(' | '), '| sent:', s.closes[0]);
    await oUp(); await sleep(200);
    await shot(`${lang}-ps5-exit-closing`);
    check('short O while closing: stopped, the message stays', await oPress() && (s = await state()).ask && s.mode === 'closing' && s.closes.length === 1, s);
    await sleep(5200);
    s = await state();
    check('still in front 5 s later: "could not be closed"', s.ask && s.mode === 'failed', s);
    console.log('   failed:', s.p.join(' | '));
    await shot(`${lang}-ps5-exit-failed`);
    check('short O: the message closes', await oPress() && !(s = await state()).ask, s);
    // the request fails (the computer's server has no /browser/close): "could not be closed" at once
    await js(`window.__fakeClose = false; window.__close = [];`);
    held = await oHold(1300); await oUp(); await sleep(400);
    s = await state();
    check('O held 1.3 s, the request fails: "could not be closed" at once', held && s.ask && s.mode === 'failed' && s.closes.length === 1, s);
    check('short O: the message closes, the question text is back', await oPress() && !(s = await state()).ask && s.mode === 'ask', s);
    await js(`window.__fakeClose = true; window.__close = [];`);
    // open things close first
    await js(`document.getElementById('btnMore').click();`); await sleep(200);
    check('O with the menu open: stopped, only the menu closes', await oPress() && !(s = await state()).more && !s.ask && s.tab === 'visual', s);
    await js(`const bg = document.createElement('div'); bg.className = 'iw-back'; bg.id = 'fakewin';
      bg.innerHTML = '<div class="iw"><button class="iw-close">x</button></div>'; bg.querySelector('.iw-close').onclick = () => bg.remove();
      document.body.appendChild(bg);`);
    check('O with a window open: stopped, only the window closes', await oPress() && !(await js(`return !!document.getElementById('fakewin');`)) && !(await state()).ask, await state());
    await js(`document.getElementById('fwinfo').click();`); await sleep(800);
    s = await state();
    const wrapBefore = s.updWrap;
    check('O with the update panel open: stopped, the panel closes, its bar as after a click elsewhere',
      s.upd && await oPress() && !(s = await state()).upd && !s.ask &&
      s.updWrap === (await js(`document.body.click(); return !document.getElementById('updWrap').hidden;`)), { wrapBefore, s });
    // a back key some browsers send instead of Escape
    await toElement();
    const goBack = await js(`const d = new KeyboardEvent('keydown', { key: 'GoBack', bubbles: true, cancelable: true });
      const stopped = !document.dispatchEvent(d);
      document.dispatchEvent(new KeyboardEvent('keyup', { key: 'GoBack', bubbles: true, cancelable: true }));
      await new Promise(r => setTimeout(r, 400)); return stopped;`);
    check('the GoBack key: stopped, back to the element list', goBack && !(s = await state()).sel && s.tab === 'visual' && !s.ask, s);
    s = await state();
    check('PS5 browser: the browser history is not touched', s.len === len0, { len0, s });
    // reopened on another view: O goes to the start view first
    await js(`document.querySelector('#vpages button[data-p="settings"]').click();`); await sleep(500);
    await send('Page.reload'); await sleep(2500);
    await probe();
    s = await state();
    check('reopened on the Settings page of the Screen tab', s.tab === 'visual' && s.page === 'settings' && !s.ask, s);
    check('O: the start view (Home) first', await oPress() && (s = await state()).tab === 'visual' && s.page === 'home' && !s.ask, s);
    check('O: then the question', await oPress() && (await state()).ask, await state());
    // the keyup is known now (remembered): O held without repeats closes too
    await js(`document.getElementById('exitAskStay').click();`); await sleep(300);
    await oDown(); await sleep(1300);
    s = await state();
    check('keyup known, O down 1.3 s (no repeats): "Closing the browser…"', s.mode === 'closing' && s.closes.length === 1, s);
    await oUp(); await sleep(5200);

    // ---------------------------------------------------------------- a browser on a computer
    await open(lang, PC_UA);
    console.log(`== ${lang} computer`);
    await toElement();
    await js(`document.getElementById('vpanel').querySelector('button.back.top').click();`); await sleep(500);
    s = await state();
    check('"All elements" goes back to the list', !s.sel && s.tab === 'visual', s);
    await send('Runtime.evaluate', { expression: 'history.back()' }); await sleep(450);
    check('Back: the previous tab (Games row)', (s = await state()).tab === 'row', s);
    await send('Runtime.evaluate', { expression: 'history.back()' }); await sleep(450);
    check('Back: the start view, no question', (s = await state()).tab === 'visual' && !s.ask && s.st && s.st.tab === 'visual', s);
    await toElement();
    check('Esc on a computer: not stopped, the element closes, no question', !(await oPress()) && !(s = await state()).sel && !s.ask, s);
    const len1 = (await state()).len;
    await send('Page.reload'); await sleep(2500);
    s = await state();
    check('reload: no new entries', s.len === len1, { len1, s });
  }
} catch (e) {
  console.log('FAIL the test stopped: ' + e.message);
  fails++;
}
console.log(fails ? `\n${fails} FAILED` : '\nall ok');
await Promise.race([send('Browser.close').catch(() => {}), sleep(1500)]);
stopAll();
process.exit(fails ? 1 : 0);
