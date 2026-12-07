// Options menu > PS5 Theme Studio on the PS5 (app/theme.js, no console): node --test tests/studio
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { dirname, join } from 'node:path';
import vm from 'node:vm';

const file = join(dirname(fileURLToPath(import.meta.url)), '..', '..', 'app', 'theme.js');

// theme.js as the Home's EvalScript runs it (as tools/theme_harness.js), in a language of choice
function load(lang) {
  const ctx = { console: { log() {} }, setTimeout: (fn) => fn(), setInterval: () => 0, clearInterval() {},
                clearTimeout() {}, __themeApp: 'home', __ztLang: lang };
  ctx.globalThis = ctx;
  vm.createContext(ctx);
  vm.runInContext(readFileSync(file, 'utf8'), ctx);
  return ctx.__theme;
}

const T = load('en');
const tools = (hh) => ({ ip: '192.0.2.7', port: 4444, version: '9.9.9', hh });
const toolItems = (T, hh) => {
  const sec = T.themeMenuSections({ list: { themes: [], active: '' }, tools: tools(hh), update: {} })
    .find((s) => s[0] === 'zt-tools');
  return sec[2];
};
const ids = (items) => Array.from(items, (it) => it.id); // an array of this realm (theme.js runs in its own)

test('Home Hider running: open its menu, and the switch is on', () => {
  const items = toolItems(T, { on: true, running: true });
  const open = items.find((it) => it.id === 'zt-t-hh-open');
  assert.equal(open.label, 'Home Hider: http://192.0.2.7:8090');
  assert.equal(open.actionUrl, 'ztthemes:tool?openhh');
  const sw = items.find((it) => it.id === 'zt-t-hh');
  assert.match(sw.label, /^Start Home Hider with PS5 Theme Studio: /);
  assert.equal(sw.actionUrl, 'ztthemes:tool?hhoff');
  assert.ok(!ids(items).includes('zt-t-hh-start'));
});

test('Home Hider on but not running: start it now', () => {
  const items = toolItems(T, { on: true, running: false });
  assert.deepEqual(ids(items).slice(0, 3), ['zt-t-ed', 'zt-t-hh-start', 'zt-t-hh']);
  assert.equal(items[1].actionUrl, 'ztthemes:tool?hhon');
});

test('Home Hider off: only the switch, which turns it on', () => {
  const items = toolItems(T, { on: false, running: false });
  assert.ok(!ids(items).includes('zt-t-hh-open') && !ids(items).includes('zt-t-hh-start'));
  assert.equal(items.find((it) => it.id === 'zt-t-hh').actionUrl, 'ztthemes:tool?hhon');
});

test('an older module without Home Hider: no Home Hider items', () => {
  assert.ok(!ids(toolItems(T, undefined)).some((id) => id.startsWith('zt-t-hh')));
});

test('the Home Hider items in German', () => {
  const items = toolItems(load('de'), { on: true, running: false });
  assert.equal(items.find((it) => it.id === 'zt-t-hh-start').label, 'Home Hider: jetzt starten');
  assert.match(items.find((it) => it.id === 'zt-t-hh').label, /^Home Hider mit PS5 Theme Studio starten: /);
});

test('every tool the menu sends fits the module (THEME-TOOL takes 16 characters)', () => {
  for (const it of toolItems(T, { on: true, running: true }).concat(toolItems(T, { on: false, running: false })))
    if (it.actionUrl && it.actionUrl.startsWith('ztthemes:tool?'))
      assert.ok(it.actionUrl.length - 'ztthemes:tool?'.length <= 16, it.actionUrl);
});
