// Tests for the rowMaxMedia code of app/theme.js (the Media row tile count).
// The row functions live inside theme.js's closure; this loads the region between the /*ZT-ROWS-BEGIN*/ and
// /*ZT-ROWS-END*/ markers with stubbed dependencies and drives it with fake item lists.
//   node tools/test_media_row.js [path/to/theme.js]
const fs = require('fs');
const path = require('path');
const assert = require('assert');

const file = process.argv[2] || path.join(__dirname, '..', 'app', 'theme.js');
const src = fs.readFileSync(file, 'utf8');
const a = src.indexOf('/*ZT-ROWS-BEGIN*/'), b = src.indexOf('/*ZT-ROWS-END*/');
assert(a > 0 && b > a, 'markers /*ZT-ROWS-BEGIN*/ ../*ZT-ROWS-END*/ not found in ' + file);
const body = src.slice(a, b);

function load(theme, opts = {}) {
  const logs = [];
  const T = Object.assign({ done: {} }, opts.T || {});
  const make = new Function('THEME', 'T', 'APP', 'FOLDER', 'log', 'done', 'removedIds', 'folderList',
    body + '\nreturn { rowMaxWanted, rowItemsMax, homeTilesWanted, moreTiles, gameRow, rowFill, rowLimit,' +
    ' mediaMaxWanted, mediaRow, mediaNeedsAll, mediaFill, mediaLimit, mediaRowFix };');
  const api = make(theme, T, opts.app || 'home', 'ZTFOLDER', m => logs.push(String(m)), m => logs.push('done: ' + m),
    () => opts.hidden || {}, () => opts.folders || []);
  return Object.assign(api, { logs, T });
}

const rec = id => ({ titleId: id, titleName: id });
const ids = list => list.map(r => r.titleId);
const apps = n => Array.from({ length: n }, (_, i) => rec('PPSA' + String(10000 + i)));
// a Media row as the Home lists it: Gallery first, apps, then All apps (NPXS40056) and the Media library (NPXS40139)
const mediaList = n => [rec('NPXS40075')].concat(apps(n), [rec('NPXS40056'), rec('NPXS40139')]);
const gameList = n => [rec('NPXS40047')].concat(Array.from({ length: n }, (_, i) => rec('CUSA' + String(20000 + i))), [rec('NPXS40071')]);

let passed = 0;
function test(name, fn) {
  try { fn(); passed++; console.log('ok   ' + name); }
  catch (e) { console.log('FAIL ' + name + '\n     ' + (e && e.message)); process.exitCode = 1; }
}

test('stock (0 / absent / invalid): every list comes back as the same array', () => {
  for (const v of [0, undefined, null, '', -3, 0.4, 'abc', 31, NaN]) {
    const x = load({ rowMaxMedia: v, rowMaxGames: 12 });
    const m = mediaList(9), g = gameList(12);
    assert.strictEqual(x.mediaMaxWanted(), 0, 'value ' + v);
    assert.strictEqual(x.mediaRowFix(m), m);
    assert.strictEqual(x.mediaRowFix(g), g);
    assert.strictEqual(x.mediaRowFix(null), null);
  }
  const x = load({ rowMaxMedia: 0, rowMaxGames: 12 });
  assert.strictEqual(x.homeTilesWanted(), 14);
});

test('stock: moreTiles changes nothing (fetch size 14, atom untouched)', () => {
  const x = load({ rowMaxMedia: 0, rowMaxGames: 12 });
  const read = () => 14;
  const exp = { DEFAULT_MAX_TILES: 14, default: { read } };
  x.moreTiles(exp);
  assert.strictEqual(exp.DEFAULT_MAX_TILES, 14);
  assert.strictEqual(exp.default.read, read);
  assert.strictEqual(x.logs.length, 0);
});

test('the Games behaviour of moreTiles is unchanged (rowMaxGames 15 -> 17)', () => {
  const x = load({ rowMaxMedia: 0, rowMaxGames: 15 });
  const exp = { DEFAULT_MAX_TILES: 14, default: { read: () => 14 } };
  x.moreTiles(exp);
  assert.strictEqual(exp.DEFAULT_MAX_TILES, 17);
  assert.strictEqual(exp.default.read(), 17);
});

test('rowMaxMedia 20: the Home may fetch 23 items; 5 needs no change', () => {
  const x = load({ rowMaxMedia: 20, rowMaxGames: 12 });
  const exp = { DEFAULT_MAX_TILES: 14, default: { read: () => 14 } };
  x.moreTiles(exp);
  assert.strictEqual(exp.DEFAULT_MAX_TILES, 23);
  assert.strictEqual(exp.default.read(), 23);
  const y = load({ rowMaxMedia: 5, rowMaxGames: 12 });
  const e2 = { DEFAULT_MAX_TILES: 14, default: { read: () => 14 } };
  y.moreTiles(e2);
  assert.strictEqual(e2.DEFAULT_MAX_TILES, 14);
  const both = load({ rowMaxMedia: 20, rowMaxGames: 20 });
  assert.strictEqual(both.homeTilesWanted(), 23, 'the larger of the two wishes');
  assert.strictEqual(both.rowItemsMax(), 22, 'the Games budget itself does not grow with Media');
});

test('rowMaxMedia 5: 9 apps are cut to 5, all system tiles stay, order kept', () => {
  const x = load({ rowMaxMedia: 5, rowMaxGames: 12 });
  const out = x.mediaRowFix(mediaList(9));
  assert.deepStrictEqual(ids(out), ['NPXS40075', 'PPSA10000', 'PPSA10001', 'PPSA10002', 'PPSA10003', 'PPSA10004', 'NPXS40056', 'NPXS40139']);
  assert(x.logs.some(l => /media 5 apps of 9/.test(l)));
});

test('rowMaxMedia 5 with 3 apps and no records: nothing to do (same array)', () => {
  const x = load({ rowMaxMedia: 5, rowMaxGames: 12 });
  const m = mediaList(3);
  assert.strictEqual(x.mediaRowFix(m), m);
});

test('rowMaxMedia 20: 8 apps from the Home + records are filled in front of the system tiles', () => {
  const all = apps(25);
  const x = load({ rowMaxMedia: 20, rowMaxGames: 12 }, { T: { allRecords: { media: all, game: [] } } });
  const list = mediaList(8);
  const out = x.mediaRowFix(list);
  const got = ids(out);
  assert.strictEqual(got.length, 1 + 20 + 2);
  assert.deepStrictEqual(got.slice(0, 9), ['NPXS40075'].concat(ids(apps(8))));
  assert.deepStrictEqual(got.slice(-2), ['NPXS40056', 'NPXS40139']);
  assert.deepStrictEqual(got.slice(9, 21), ids(apps(20)).slice(8), 'next records in the records order');
  assert.strictEqual(new Set(got).size, got.length, 'no duplicates');
  assert.notStrictEqual(out, list);
  assert.strictEqual(list.length, 11, 'the input list is not modified');
});

test('records: hidden ids, folder members, system ids and recently left titles are skipped', () => {
  const all = [rec('NPXS40999'), rec('PPSA20000'), rec('PPSA20001'), rec('PPSA20002'), rec('PPSA20003'), rec('PPSA20004'), null, { nope: 1 }, rec('PPSA20005')];
  const x = load({ rowMaxMedia: 6, rowMaxGames: 12 }, {
    T: { allRecords: { media: all }, hideInItems: true, leftRow: { PPSA20003: Date.now() - 1000, PPSA20004: Date.now() - 700000 } },
    hidden: { PPSA20001: true },
    folders: [{ ids: ['PPSA20002'] }],
  });
  const out = ids(x.mediaRowFix(mediaList(2)));
  // PPSA20000 ok, 20001 hidden, 20002 in a folder, 20003 left recently, 20004 left > 10 min ago (ok), 20005 ok
  assert.deepStrictEqual(out, ['NPXS40075', 'PPSA10000', 'PPSA10001', 'PPSA20000', 'PPSA20004', 'PPSA20005', 'NPXS40056', 'NPXS40139']);
});

test('folder tiles in the Media row count as tiles (like the Games row)', () => {
  const all = apps(30);
  const x = load({ rowMaxMedia: 6, rowMaxGames: 12 }, { T: { allRecords: { media: all } } });
  const list = [rec('NPXS40075'), rec('ZTFOLDER1'), rec('PPSA10000'), rec('NPXS40139')];
  assert.deepStrictEqual(ids(x.mediaRowFix(list)), ['NPXS40075', 'ZTFOLDER1', 'PPSA10000', 'PPSA10001', 'PPSA10002', 'PPSA10003', 'PPSA10004', 'NPXS40139']);
});

test('the Games row is never touched by the Media code', () => {
  const x = load({ rowMaxMedia: 3, rowMaxGames: 12 }, { T: { allRecords: { media: apps(30), game: apps(30) } } });
  const g = gameList(12);
  assert.strictEqual(x.mediaRowFix(g), g);
  assert.strictEqual(x.mediaRow(g), false);
  // and the Games functions still ignore a Media list
  const m = mediaList(9);
  assert.strictEqual(x.rowLimit(m), m);
  assert.strictEqual(x.rowFill(m), m);
  // a list that is neither (no library tile) stays as it is
  const other = [rec('PPSA10000'), rec('PPSA10001'), rec('PPSA10002'), rec('PPSA10003'), rec('PPSA10004')];
  assert.strictEqual(x.mediaRowFix(other), other);
});

test('both libraries in one list (not a row): untouched', () => {
  const x = load({ rowMaxMedia: 2, rowMaxGames: 12 });
  const l = [rec('NPXS40071'), rec('PPSA10000'), rec('PPSA10001'), rec('PPSA10002'), rec('NPXS40139')];
  assert.strictEqual(x.mediaRowFix(l), l);
});

test('not the Home (hub, settings...): the fill does nothing', () => {
  const x = load({ rowMaxMedia: 20, rowMaxGames: 12 }, { app: 'hub', T: { allRecords: { media: apps(30) } } });
  const m = mediaList(4);
  assert.strictEqual(x.mediaFill(m), m);
});

test('first start: the row waits for every title only when it needs more apps than listed', () => {
  const x = load({ rowMaxMedia: 8, rowMaxGames: 12 });
  assert.strictEqual(x.mediaNeedsAll(mediaList(3)), true);
  assert.strictEqual(x.mediaNeedsAll(mediaList(8)), false);
  assert.strictEqual(x.mediaNeedsAll(gameList(3)), false);
  const off = load({ rowMaxMedia: 0, rowMaxGames: 12 });
  assert.strictEqual(off.mediaNeedsAll(mediaList(3)), false);
});

test('damaged input never throws: the list comes back as it was', () => {
  const x = load({ rowMaxMedia: 10, rowMaxGames: 12 }, { T: { allRecords: { media: 'not a list' } } });
  const m = mediaList(4);
  assert.doesNotThrow(() => x.mediaRowFix(m));
  assert.strictEqual(x.mediaRowFix(m), m);
  const bad = load({ rowMaxMedia: 10, rowMaxGames: 12 }, { T: { allRecords: { media: apps(20) } }, folders: [{}] });
  const out = bad.mediaRowFix(mediaList(4));
  assert.strictEqual(out.length, mediaList(4).length, 'a failing fill returns the Home list unchanged');
  assert(bad.logs.some(l => /rowMaxMedia error/.test(l)));
});

test('range: 1..30 accepted, fractions floored, outside = off', () => {
  const w = v => load({ rowMaxMedia: v, rowMaxGames: 12 }).mediaMaxWanted();
  assert.deepStrictEqual([1, 30, 7.9, '12'].map(w), [1, 30, 7, 12]);
  assert.deepStrictEqual([0, 31, -1, 'x'].map(w), [0, 0, 0, 0]);
});

console.log('\n' + passed + ' tests passed' + (process.exitCode ? ', some FAILED' : ''));
