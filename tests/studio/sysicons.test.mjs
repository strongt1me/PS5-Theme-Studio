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
  const sysValue = v => (typeof v === 'function' ? 'fn' : JSON.stringify(v));
  const api = new Function('THEME', 'T', 'DEBUG', 'ztPath', 'typeName', 'log', 'done', 'sysValue',
    `${cut(ENGINE, '  function iconComponent() {', '  /* ---- fonts: weight and italic ----')}
     return { sysIconMap, sysIconsUsed, sysIconPath, swapSysIcon, sysIconImage };`)(
    { sysIcons }, T, { on: debug }, (kind, name) => `/theme/${kind}/${name}`, typeName,
    m => logs.push(String(m)), m => { T.done[m] = true; logs.push(`done: ${m}`); }, sysValue);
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

test('engine: an icon on its own (IconPS) keeps its name, the picture goes into the address it makes from it', () => {
  const x = engine('trophy_grade2_gold=g.png'), own = 'file:///theme/icons/g.png';
  for (const type of [x.IconPS, 'IconPS', { displayName: 'IconPS' }, function ImageBase() {}]) assert.equal(swap(x, type, 'trophy_grade2_gold'), 'trophy_grade2_gold');
  // FW 13.60: IconPS -> ImageBase -> RCTImageView, the name passed on, the address made of it
  const uri = 'cxml://ui3/iconid_trophy_grade2_gold', part = { iconId: 'trophy_grade2_gold', source: { uri, resizeMode: 'contain' }, fallbackSource: { uri, textureResizeWidth: 64 }, src: [{ uri, textureResizeWidth: 64 }] };
  x.swapSysIcon('RCTImageView', part);
  assert.deepEqual(part, { iconId: 'trophy_grade2_gold', source: { uri: own, resizeMode: 'contain' }, fallbackSource: { uri: own, textureResizeWidth: 64 }, src: [{ uri: own, textureResizeWidth: 64 }] });
  assert.deepEqual([...new Set(x.logs.filter(l => l.startsWith('done')))], ['done: system icon trophy_grade2_gold = /theme/icons/g.png']);
  // a native part without an address gets the path as its name, once
  assert.equal(swap(x, 'RCTIcon', 'trophy_grade2_gold'), '/theme/icons/g.png');
  assert.equal(swap(x, 'RCTIcon', '/theme/icons/g.png'), '/theme/icons/g.png');
  assert.equal(swap(x, 'RCTIcon', 'settings'), 'settings');
  for (const id of ['constructor', '__proto__', 'toString', '', null, 5, {}]) assert.equal(swap(x, 'RCTIcon', id), id);
});

test('engine: the PS5\'s own (native) parts get the name as "icon": Settings rows, buttons in the library and Media', () => {
  const x = engine('network=n.png;search=s.png');
  const icon = (type, props) => { const p = { ...props }; x.swapSysIcon(type, p); return p; };
  assert.deepEqual(icon('RCTMenuListButton', { itemId: 'id_network', icon: 'network' }), { itemId: 'id_network', icon: '/theme/icons/n.png' });
  assert.deepEqual(icon('RCTButton', { icon: 'search', testID: 'mc-utility-search-btn' }).icon, '/theme/icons/s.png');
  assert.equal(icon('RCTImageView', { iconId: 'search' }).iconId, '/theme/icons/s.png');
  assert.equal(icon('RCTMenuListButton', { icon: 'sound' }).icon, 'sound');
  // the parts around them keep the PS5's name, and only a name is replaced
  assert.equal(icon(function MenuListButton() {}, { icon: 'network' }).icon, 'network');
  assert.equal(icon('Button', { icon: 'network' }).icon, 'network');
  for (const v of [32, null, undefined, '', { uri: 'network' }, '/theme/icons/n.png']) assert.equal(icon('RCTMenuListButton', { icon: v }).icon, v);
});

test('engine: a Settings row draws from a picture address, in whatever field it is', () => {
  const x = engine('network=n.png');
  const part = (type, props) => { const p = { ...props }; x.swapSysIcon(type, p); return p; };
  const stock = Object.freeze({ uri: 'cxml://ui3/iconid_network', width: 48 }), own = { uri: 'file:///theme/icons/n.png', width: 48 };
  const row = part('RCTMenuListButton', { icon: 'network', image: stock, label: { type: 'Text' }, iconUri: 'cxml://ui3/iconid_network', onPress() {} });
  assert.deepEqual([row.image, row.iconUri, row.label], [own, 'file:///theme/icons/n.png', { type: 'Text' }]);
  assert.equal(stock.uri, 'cxml://ui3/iconid_network');
  assert.deepEqual(part('RCTImageView', { source: stock, src: [stock] }), { source: own, src: [own] });
  // other pictures, other icons, and the parts around the native one stay
  for (const uri of ['cxml://ui3/iconid_sound', 'cxml://CommonAssets/system_assets_avatarBackGround', '/x/iconid_network', 'cxml://ui3/iconid_constructor']) {
    const p = { source: { uri }, src: [{ uri }] };
    assert.deepEqual(part('RCTImageView', p), p);
  }
  assert.deepEqual(part(function Image() {}, { source: stock }).source, stock);
  assert.ok(!x.logs.some(l => l.includes('no picture address')));
  // a part that shows no address says once what it has
  part('RCTMenuListItem', { icon: 'network', itemId: 'a' }); part('RCTMenuListItem', { icon: 'network', itemId: 'b' });
  assert.deepEqual(x.logs.filter(l => l.includes('no picture address')),
    ['system icon network: no picture address in RCTMenuListItem (icon="/theme/icons/n.png" itemId="a")']);
});

test('engine: icons the theme draws itself, and the names in the debug log', () => {
  const x = engine('trophy_grade2_gold=g.png');
  assert.equal(x.sysIconImage('trophy_locked', 'i', {}), null);
  assert.deepEqual(x.sysIconImage('trophy_grade2_gold', 'i', { width: 9 }),
    { type: 'Image', props: { key: 'i', source: { uri: 'file:///theme/icons/g.png' }, resizeMode: 'contain', style: { width: 9 } } });
  const d = engine('', { debug: true });
  swap(d, d.IconPS, 'network'); swap(d, d.IconPS, 'network'); swap(d, function Row() {}, 'sound');
  d.swapSysIcon('RCTMenuListButton', { icon: 'network' });
  assert.deepEqual(d.logs, ['icon drawn: network (IconPS)', 'icon drawn: sound (Row)', 'icon drawn: network (RCTMenuListButton)']);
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
        // an IconPS as 13.60 draws it: the address is made from the iconId it gets
        const drawn = e => { const uri = 'cxml://ui3/iconid_' + e.props.iconId; return j.jsx('RCTImageView', { ...e.props, source: { uri }, src: [{ uri }] }).props.src[0].uri; };
        exports.icon = drawn(j.jsx(IconPS, { iconId: 'network', style: {} }));
        exports.many = drawn(j.jsxs(IconPS, { iconId: 'network' }));
        exports.stock = drawn(j.jsx(IconPS, { iconId: 'sound' }));
        exports.row = j.jsx(Row, { iconId: 'network' }).props.iconId;
        exports.list = j.jsx('RCTMenuListButton', { icon: 'network' }).props.icon;
        exports.uri = j.jsx('RCTImageView', { source: { uri: 'cxml://ui3/iconid_network' } }).props.source.uri;
        // the panels behind the Control Centre's buttons: a row with an address only (seen on 12.00)
        exports.panel = j.jsx('RCTMenuListDropdown', { iconSource: { uri: 'cxml://ui3/iconid_network' } }).props.iconSource.uri;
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
    assert.deepEqual(r.out, { icon: `file://${own}`, many: `file://${own}`, stock: 'cxml://ui3/iconid_sound', row: 'network', list: own, uri: `file://${own}`, panel: `file://${own}` }, `${app}\n${r.logs.join('\n')}`);
    assert.ok(!r.errors, app);
    assert.deepEqual(run(app, '').out, { icon: 'cxml://ui3/iconid_network', many: 'cxml://ui3/iconid_network', stock: 'cxml://ui3/iconid_sound', row: 'network', list: 'network', uri: 'cxml://ui3/iconid_network', panel: 'cxml://ui3/iconid_network' }, app);
  }
});

test('Control Centre and its cards: the icons are swapped, nothing else of the theme gets in', () => {
  const own = '/user/data/ZhiThemes/Themes/T/icons/n.png';
  for (const app of ['control', 'cards']) {
    for (const value of ['network=n.png', '']) {
      const pic = value ? `file://${own}` : 'cxml://ui3/iconid_network';
      const r = run(app, value);
      assert.deepEqual(r.out, { icon: pic, many: pic, stock: 'cxml://ui3/iconid_sound', row: 'network', list: value ? own : 'network', uri: pic, panel: pic }, `${app}\n${r.logs.join('\n')}`);
      assert.ok(!r.errors, app);
      assert.ok(!r.logs.some(l => /applied: (StyleSheet|system rows|system menu parts|tabs)/.test(l)), r.logs.join('\n'));
    }
  }
});

test('the top bar: Search and Settings are buttons that draw their icon inside, so the button gets the picture', () => {
  const dir = '/user/data/ZhiThemes/Themes/T/icons/';
  const bar = (value, fields = {}) => {
    const T = { done: {}, sysBtn: 1 }, THEME = { sysIcons: value, iconsNav: true, searchIcon: '', settingsIcon: '', powerBtnIcon: '', trophyBtnIcon: '', powerBtnOn: true, trophyBtnOn: true, ...fields };
    const refs = [];
    const topIcons = new Function('THEME', 'T', 'DEBUG', 'ztPath', 'typeName', 'log', 'done', 'keepRef', 'iconKeys', 'barKey',
      `${cut(ENGINE, '  function iconComponent() {', '  /* ---- fonts: weight and italic ----')}
       ${cut(ENGINE, '  function iconValue(v) {', '  /* where an icon is on the screen')}
       ${cut(ENGINE, '  function topIcons(props, type) {', '  function seeRow(props) {')}
       return topIcons;`)(THEME, T, {}, (kind, name) => `/user/data/ZhiThemes/Themes/T/${kind}/${name}`, () => 'anon', () => {}, m => { T.done[m] = true; },
      pre => { refs.push(pre); return pre; }, () => {}, () => () => {});
    const icon = id => { const p = { testID: `system-${id}`, iconId: id }; topIcons(p, function Button() {}); return p.iconId; };
    const known = value => { const p = { iconSize: 1, icon: value, legacy: false, onFocus() {} }; topIcons(p); return p.ref; };
    return { search: icon('search'), settings: icon('settings'), known };
  };
  assert.deepEqual((({ search, settings }) => ({ search, settings }))(bar('')), { search: 'search', settings: 'settings' });
  const own = bar('search=s.png;settings=z.png;power=p.png;trophies=t.png');
  assert.deepEqual([own.search, own.settings], [`${dir}s.png`, `${dir}z.png`]);
  // moving between the icons with the controller still knows the buttons, now by their picture
  assert.deepEqual(['s.png', 'z.png', 'p.png', 't.png'].map(f => own.known(dir + f)), ['search', 'settings', 'powerBtn', 'trophyBtn']);
  const stock = bar('');
  assert.deepEqual(['search', 'settings', 'power', 'trophies'].map(stock.known), ['search', 'settings', 'powerBtn', 'trophyBtn']);
  // the older field goes first; a system icon named there can have a picture of its own
  assert.equal(bar('search=s.png', { searchIcon: 'mine.png' }).search, `${dir}mine.png`);
  assert.equal(bar('trophy=t.png', { searchIcon: 'trophy' }).search, `${dir}t.png`);
  assert.equal(bar('search=s.png', { searchIcon: 'trophy' }).search, 'trophy');
});
