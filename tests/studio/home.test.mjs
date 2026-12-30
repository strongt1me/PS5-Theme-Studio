// Home screen model tests (no browser): node --test tests/studio
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { fileURLToPath } from 'node:url';
import { dirname, join } from 'node:path';

const root = join(dirname(fileURLToPath(import.meta.url)), '..', '..', 'studio');
const M = await import(`file://${join(root, 'js', 'home-model.js').replace(/\\/g, '/')}`);

const tile = (id, name, tab, recent, extra = {}) => ({ id, name, kind: 'game', tab, hidden: false, onList: false, recent, folder: '', renamed: false, customIcon: false, locked: false, ...extra });
const state = {
  tiles: [
    tile('NPXS40071', 'Game Library', 'games', 0, { kind: 'system', locked: true }),
    tile('PPSA00001', 'Alpha', 'games', 30),
    tile('PPSA00002', 'Bravo', 'games', 50),
    tile('PPSA00003', 'Charlie', 'games', 40, { hidden: true, onList: true }),
    tile('PPSA00004', 'Délta', 'games', 10, { folder: 'HHFD00001' }),
    tile('PPSA00005', 'Echo', 'media', 5, { renamed: true }),
    tile('PPSA00006', 'Foxtrot', 'media', 6),
    tile('PPSA00007', 'Golf', 'none', 0, { hidden: true }),
  ],
  folders: [{ id: 'HHFD00001', name: 'Tools', tab: 'games', recent: 35, count: 1 }],
};
const all = M.entries(state);
const ids = list => list.map(e => e.id);

test('tiles and folders become one list', () => {
  assert.equal(all.length, 9);
  assert.equal(all.find(e => e.id === 'HHFD00001').type, 'folder');
  assert.equal(M.entries(null).length, 0);
});

test('filters, search and counts', () => {
  const pick = (f, q = '', moved = {}) => ids(all.filter(e => M.matches(e, f, q, moved)));
  assert.deepEqual(pick('hidden'), ['PPSA00003', 'PPSA00007']);
  assert.deepEqual(pick('media'), ['PPSA00005', 'PPSA00006']);
  assert.deepEqual(pick('changed'), ['PPSA00003', 'PPSA00005']);
  assert.deepEqual(pick('changed', '', { PPSA00006: 'media' }), ['PPSA00003', 'PPSA00005', 'PPSA00006']);
  assert.deepEqual(pick('all', 'delta'), ['PPSA00004'], 'accents do not matter');
  assert.deepEqual(pick('all', 'ppsa00001'), ['PPSA00001']);
  assert.deepEqual(M.counts(all), { all: 9, games: 6, media: 2, hidden: 2, changed: 2 });
});

test('sections follow the home screen: last used first', () => {
  const s = M.sections(all);
  assert.deepEqual(s.map(x => x.tab), ['games', 'media', 'none']);
  assert.deepEqual(ids(s[0].items), ['PPSA00002', 'PPSA00003', 'HHFD00001', 'PPSA00001', 'PPSA00004', 'NPXS40071']);
  assert.deepEqual(M.sections(all.filter(e => e.tab === 'media')).map(x => x.tab), ['media']);
});

test('only visible, free tiles and folders can be ordered', () => {
  const l = M.orderLists(all);
  assert.deepEqual(ids(l.games), ['PPSA00002', 'HHFD00001', 'PPSA00001']);
  assert.deepEqual(ids(l.media), ['PPSA00006', 'PPSA00005']);
  assert.deepEqual(l.none, []);
  assert.deepEqual(M.orderItems(l), ['PPSA00002', 'HHFD00001', 'PPSA00001', 'PPSA00006', 'PPSA00005']);
});

test('a pending order wins; unknown ids are dropped and new ones go last', () => {
  const l = M.orderLists(all, { games: ['PPSA00001', 'GONE', 'PPSA00002'] });
  assert.deepEqual(ids(l.games), ['PPSA00001', 'PPSA00002', 'HHFD00001']);
  assert.equal(M.orderChanged(all, { games: ['PPSA00001', 'PPSA00002', 'HHFD00001'] }), true);
  assert.equal(M.orderChanged(all, { games: ['PPSA00002', 'HHFD00001', 'PPSA00001'] }), false);
  assert.equal(M.orderChanged(all, null || {}), false);
});

test('move puts one id somewhere else', () => {
  assert.deepEqual(M.move(['a', 'b', 'c', 'd'], 0, 2), ['b', 'c', 'a', 'd']);
  assert.deepEqual(M.move(['a', 'b', 'c', 'd'], 3, 0), ['d', 'a', 'b', 'c']);
  assert.deepEqual(M.move(['a', 'b'], 0, 9), ['b', 'a']);
  assert.deepEqual(M.move(['a', 'b'], 5, 0), ['a', 'b']);
});

test('video names LiveShell keeps as they are', () => {
  const ok = /^[A-Za-z0-9][A-Za-z0-9._-]{0,115}\.mp4$/;
  for (const [given, want] of [
    ['Ocean Waves 4K.mp4', 'Ocean-Waves-4K.mp4'], ['Überfahrt – Nacht.MP4', 'Uberfahrt-Nacht.mp4'], ['.hidden.mp4', 'hidden.mp4'],
    ['Straße (1).mp4', 'Strasse-1.mp4'], ['日本.mp4', 'video.mp4'], ['clip', 'clip.mp4'], ['--.mp4', 'video.mp4'], ['a/b\\c.mp4', 'abc.mp4'],
  ]) {
    assert.equal(M.videoName(given), want, given);
    assert.match(M.videoName(given), ok);
  }
  assert.match(M.videoName('x'.repeat(300) + '.mp4'), ok);
  assert.equal(M.isMp4({ name: 'a.MP4', type: '' }), true);
  assert.equal(M.isMp4({ name: 'a.mov', type: 'video/quicktime' }), false);
  assert.equal(M.isMp4({ name: 'blob', type: 'video/mp4' }), true);
});

test('a video never takes the place of another one in the queue', () => {
  assert.equal(M.freeVideoName('Meer.mp4', [], ['Meer.mp4']), 'Meer.mp4', 'sent again: replaces the one on the console');
  assert.equal(M.freeVideoName('Meer.mp4', ['Meer.mp4'], []), 'Meer-2.mp4');
  assert.equal(M.freeVideoName('MEER.mp4', ['meer.mp4', 'MEER-2.mp4'], []), 'MEER-3.mp4');
  const a = M.freeVideoName('海.mp4', [], []), b = M.freeVideoName('山.mp4', [a], []);
  assert.notEqual(a, b, 'two names without a usable letter');
  assert.notEqual(M.freeVideoName('山.mp4', [], [a]), a, 'nor a video on the console that is another one');
  assert.equal(M.freeVideoName('Größe.mp4', [], ['Groesse.mp4', 'Grosse.mp4']), M.videoName('Größe.mp4'), 'an umlaut loses nothing');
});
