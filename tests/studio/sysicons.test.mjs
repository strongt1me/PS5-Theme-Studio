// Own pictures for the PS5's system icons (theme field sysIcons): the Studio's model, the engine (app/theme.js) and
// the classic editor read the same value the same way, and the engine swaps the picture in every app it runs in.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';
import { fileURLToPath } from 'node:url';
import { COMMON_IDS, MAX_ICONS, formatSysIcons, parseSysIcons, pictureName, plainName, searchIcons, withIcon } from '../../studio/js/sysicons-model.js';
import { systemIconId } from '../../studio/js/preview/icons.js';

const read = p => fs.readFileSync(fileURLToPath(new URL(`../../${p}`, import.meta.url)), 'utf8');
const ENGINE = read('app/theme.js');
/* value -> the files it stands for; tests/test_server.py has the same list for the Python side */
const CASES = JSON.parse(read('tests/sysicons_cases.json'));

function cut(src, from, to) {
  const a = src.indexOf(from), b = src.indexOf(to, a);
  assert.ok(a > 0 && b > a, `not found: ${from}`);
  return src.slice(a, b);
}

function engine(sysIcons, { debug = false } = {}) {
  const logs = [];
  const IconPS = function IconPS() {};
  const T = { done: {}, IconPS, rn: { Image: 'Image' }, React: { createElement: (type, props) => ({ type, props }) } };
  const typeName = x => (typeof x === 'string' ? x : x.displayName || x.name || 'anon');
  const api = new Function('THEME', 'T', 'DEBUG', 'ztPath', 'typeName', 'log', 'done',
    `${cut(ENGINE, '  function iconComponent() {', '  /* ---- fonts: weight and italic ----')}
     return { sysIconMap, sysIconsUsed, sysIconPath, swapSysIcon, sysIconImage };`)(
    { sysIcons }, T, { on: debug }, (kind, name) => `/theme/${kind}/${name}`, typeName,
    m => logs.push(String(m)), m => { T.done[m] = true; logs.push(`done: ${m}`); });
  return Object.assign(api, { logs, IconPS });
}
const swap = (x, type, iconId) => { const p = { iconId }; x.swapSysIcon(type, p); return p.iconId; };

test('Studio, engine and classic editor read a value the same way', () => {
  const classic = new Function(`${cut(read('app/src/editor.src.html'), '  function sysIconFiles(v) {', '  /* the files of a theme')} return sysIconFiles;`)();
  for (const [value, icons] of CASES) {
    assert.deepEqual(Object.fromEntries(parseSysIcons(value)), icons, `Studio: ${value}`);
    const map = engine(value).sysIconMap().map;
    assert.deepEqual({ ...map }, Object.fromEntries(Object.entries(icons).map(([k, f]) => [k, `/theme/icons/${f}`])), `engine: ${value}`);
    assert.deepEqual([...new Set(classic(value))].sort(), [...new Set(Object.values(icons))].sort(), `classic editor: ${value}`);
  }
});

test('one icon in, another out, the rest stays', () => {
  let v = withIcon('', 'search', 'a.png');
  v = withIcon(v, 'power', 'b.png');
  assert.equal(v, 'search=a.png;power=b.png');
  v = withIcon(v, 'search', 'c.png');
  assert.equal(v, 'search=c.png;power=b.png');
  assert.equal(withIcon(withIcon(v, 'search', ''), 'power', ''), '');
  assert.equal(formatSysIcons(parseSysIcons(' x_1 = a.png ; bad ;')), 'x_1=a.png');
});

test('names: plain words, search over name and label, one file name per picture', () => {
  assert.equal(plainName('trophy_grade2_gold'), 'Trophy grade2 gold');
  const label = id => ({ power: 'Ein/Aus', search: 'Suche' }[id] || plainName(id));
  assert.deepEqual(searchIcons(['power', 'search', 'power_save'], 'ein', label), ['power']);
  assert.deepEqual(searchIcons(['power', 'search', 'power_save'], 'power save', label), ['power_save']);
  assert.deepEqual(searchIcons(['power', 'search'], '  ', label), ['power', 'search']);
  const a = pictureName(new Uint8Array([1, 2, 3])), b = pictureName(new Uint8Array([1, 2, 4]));
  assert.notEqual(a, b);
  assert.equal(a, pictureName(new Uint8Array([1, 2, 3])));
  for (const n of [a, b, pictureName(new Uint8Array(0))]) {
    assert.match(n, /^sysicon_[a-z0-9]{14}\.png$/);
    assert.equal(parseSysIcons(`x=${n}`).get('x'), n);
  }
});

test('the common icons exist on the PS5 and have a name in every language', () => {
  const known = new Set(JSON.parse(read('studio/data/fields.json')).systemIcons);
  assert.ok(known.size > 900);
  for (const id of COMMON_IDS) assert.ok(known.has(id), id);
  for (const id of known) assert.match(id, /^[a-z0-9_]{1,80}$/);
  for (const code of ['de', 'en', 'es', 'fr', 'it']) {
    const d = JSON.parse(read(`studio/i18n/${code}.json`));
    for (const id of COMMON_IDS) assert.ok(d[`sysicon.${id}`], `${code}: ${id}`);
  }
  assert.ok(MAX_ICONS < 64);   // files in one .ztheme
});

test('the symbol fields and the engine mean the same icon', () => {
  const buttonIcon = new Function(`${cut(ENGINE, '  var BUTTONS = {', '  function iconComponent() {')} return buttonIcon;`)();
  for (const v of ['x', 'circle', 'Square', 'triangle', 'l1', 'r1', 'l2', 'r2', 'l3', 'r3', 'options', 'create', 'ps', 'touchpad', 'up', 'down', 'left', 'right', 'id:ps_plus']) {
    assert.equal(systemIconId(v), buttonIcon(v), v);
  }
  assert.equal(systemIconId('game_list'), 'game_list');
  assert.equal(systemIconId('constructor'), 'constructor');
});

test('engine: only the icon element itself changes, and only once', () => {
  const x = engine('search=my.png');
  assert.equal(swap(x, x.IconPS, 'search'), '/theme/icons/my.png');
  assert.equal(swap(x, 'IconPS', 'search'), '/theme/icons/my.png');
  assert.equal(swap(x, { displayName: 'IconPS' }, 'search'), '/theme/icons/my.png');
  assert.equal(swap(x, x.IconPS, 'settings'), 'settings');
  assert.equal(swap(x, function Button() {}, 'search'), 'search');
  assert.equal(swap(x, 'RCTView', 'search'), 'search');
  assert.equal(swap(x, x.IconPS, '/theme/icons/my.png'), '/theme/icons/my.png');
  for (const id of ['constructor', '__proto__', 'toString', '', null, 5, {}]) assert.equal(swap(x, x.IconPS, id), id);
});

test('engine: icons the theme draws itself, and the names in the debug log', () => {
  const x = engine('trophy_grade2_gold=g.png');
  assert.equal(x.sysIconImage('trophy_locked', 'i', {}), null);
  assert.deepEqual(x.sysIconImage('trophy_grade2_gold', 'i', { width: 9 }),
    { type: 'Image', props: { key: 'i', source: { uri: 'file:///theme/icons/g.png' }, resizeMode: 'contain', style: { width: 9 } } });
  const d = engine('', { debug: true });
  swap(d, d.IconPS, 'network'); swap(d, d.IconPS, 'network'); swap(d, function Row() {}, 'sound');
  assert.deepEqual(d.logs, ['icon drawn: network (IconPS)', 'icon drawn: sound (Row)']);
});

/* the whole engine in a stand-in app: a small webpack runtime with React Native, React and the jsx runtime */
function run(app, value, extra = '') {
  const src = ENGINE.replace("sysIcons: '',", `sysIcons: '${value}',`);
  assert.notEqual(src, value ? ENGINE : '');
  const logs = [];
  const ctx = vm.createContext({ console: { log: m => logs.push(String(m)) }, setTimeout: () => 0, setInterval: () => 0, clearTimeout() {}, clearInterval() {} });
  ctx.__themeApp = app;
  ctx.__ztThemeDir = '/user/data/ZhiThemes/Themes/T/';
  vm.runInContext(src, ctx);
  const out = vm.runInContext(`(() => {
    ${extra}
    function IconPS() {} function Row() {}
    const mods = {
      1(module) { module.exports = { AppRegistry: {}, StyleSheet: { create: s => s, flatten: s => s || {} }, View: 'View', Text: 'Text', Image: 'Image',
        IconPS, Animated: { spring: (v, c) => c }, FontSizePS: {} }; },
      3(module) { module.exports = { Fragment: 'F', createElement: (type, props) => ({ type, props }), memo: f => f, cloneElement: e => e, useState: v => [v, () => {}], useEffect() {}, useRef: v => ({ current: v }) }; },
      2(module, exports) { exports.Fragment = 'F'; exports.jsx = (type, props) => ({ type, props }); exports.jsxs = (type, props) => ({ type, props }); },
      0(module, exports, req) {
        req(1); req(3); const j = req(2);
        exports.icon = j.jsx(IconPS, { iconId: 'network', style: {} }).props.iconId;
        exports.many = j.jsxs(IconPS, { iconId: 'network' }).props.iconId;
        exports.stock = j.jsx(IconPS, { iconId: 'sound' }).props.iconId;
        exports.row = j.jsx(Row, { iconId: 'network' }).props.iconId;
      } };
    const cache = {};
    function req(id) { if (cache[id]) return cache[id].exports; const m = cache[id] = { i: id, exports: {} }; mods[id].call(m.exports, m, m.exports, req); return m.exports; }
    req.m = mods; req.c = cache;
    return JSON.stringify(req(0));
  })()`, ctx);
  return { out: JSON.parse(out), logs, errors: ctx.__theme ? ctx.__theme.errors : 0 };
}

test('the whole engine swaps the icon in every app the theme runs in', () => {
  const own = '/user/data/ZhiThemes/Themes/T/icons/n.png';
  for (const app of ['home', 'hub', 'media', 'library', 'settings', 'trophy']) {
    const r = run(app, 'network=n.png');
    assert.deepEqual(r.out, { icon: own, many: own, stock: 'sound', row: 'network' }, `${app}\n${r.logs.join('\n')}`);
    assert.ok(!r.errors, app);
    assert.deepEqual(run(app, '').out, { icon: 'network', many: 'network', stock: 'sound', row: 'network' }, app);
  }
});
