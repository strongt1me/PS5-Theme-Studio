// Covers model tests (no browser): node --test tests/studio
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { fileURLToPath } from 'node:url';
import { dirname, join } from 'node:path';

const root = join(dirname(fileURLToPath(import.meta.url)), '..', '..', 'studio');
const M = await import(`file://${join(root, 'js', 'covers-model.js').replace(/\\/g, '/')}`);

const lists = {
  tiles: ['PPSA01528_1x1_1.png', 'PPSA01528_1x1_3.jpg', 'PPSA01528_2x3_1.png', 'PPSA01528_92x43_2.png', 'PPSA01528_logo_1.png',
    'PPSA01528_1x1_2.mp4', 'ppsa09076_1x1_1.PNG', 'junk.png', 'PPSA01528_1x1_x.png', 'PPSA01528_1x1_1.gif'],
  bgs: ['PPSA01528_16x9_1.png', 'PPSA01528_16x9_2.jpg', 'PPSA09076_16x9_1.png'],
};

test('file names are parsed and built', () => {
  assert.deepEqual(M.parseName('PPSA01528_2x3_4.png'), { id: 'PPSA01528', fmt: '2x3', n: 4, ext: 'png' });
  assert.deepEqual(M.parseName('ppsa09076_1x1_1.PNG'), { id: 'PPSA09076', fmt: '1x1', n: 1, ext: 'png' });
  assert.equal(M.parseName('PPSA01528_logo_2.jpeg').ext, 'jpg');
  for (const bad of ['junk.png', 'PPSA01528_1x1_x.png', 'PPSA01528_1x1_1.gif', 'PPSA01528_1x1_1.mp4', 'PPSA0152_1x1_1.png', '../PPSA01528_1x1_1.png', '', null]) {
    assert.equal(M.parseName(bad), null, String(bad));
  }
  assert.equal(M.fileName('ppsa01528', 'v', 3), 'PPSA01528_2x3_3.png');
  assert.equal(M.fileName('PPSA01528', 'bg', 2, 'jpg'), 'PPSA01528_16x9_2.jpg');
  assert.equal(M.fileName('PPSA01528', 'st', 1), 'PPSA01528_92x43_1.png');
  assert.equal(M.fileName('PPSA01528', 'lg', 1), 'PPSA01528_logo_1.png');
});

test('pictures are listed per game and format, tiles and backgrounds apart', () => {
  assert.deepEqual(M.picturesOf(lists, 'sq', 'PPSA01528').map(p => p.n), [1, 3]);
  assert.deepEqual(M.picturesOf(lists, 'v', 'PPSA01528').map(p => p.file), ['PPSA01528_2x3_1.png']);
  assert.deepEqual(M.picturesOf(lists, 'st', 'PPSA01528').map(p => p.n), [2]);
  assert.deepEqual(M.picturesOf(lists, 'lg', 'PPSA01528').map(p => p.n), [1]);
  assert.deepEqual(M.picturesOf(lists, 'bg', 'PPSA01528').map(p => p.n), [1, 2]);
  assert.deepEqual(M.picturesOf(lists, 'sq', 'ppsa09076').map(p => p.n), [1]);
  assert.deepEqual(M.picturesOf(lists, 'v', 'PPSA09076'), []);
  assert.deepEqual(M.picturesOf({}, 'sq', 'PPSA01528'), []);
  assert.deepEqual(M.countsOf(lists, 'PPSA01528'), { sq: 2, v: 1, st: 1, bg: 2, lg: 1 });
});

test('a new picture never reuses a number', () => {
  assert.equal(M.nextNumber(lists, 'sq', 'PPSA01528'), 4);
  assert.equal(M.nextNumber(lists, 'v', 'PPSA01528'), 2);
  assert.equal(M.nextNumber(lists, 'bg', 'PPSA01528'), 3);
  assert.equal(M.nextNumber(lists, 'lg', 'PPSA99999'), 1);
  // the gap left by a deleted picture is not filled: 1 and 3 exist, the next is 4
  assert.equal(M.nextNumber({ tiles: ['PPSA00001_1x1_1.png', 'PPSA00001_1x1_3.png'] }, 'sq', 'PPSA00001'), 4);
});

test('choices are read and written', () => {
  const m = M.parseChoices("PPSA01528/1x1:2; PPSA01528/2x3:1;ppsa09076:3 ; bad; X:1; PPSA00001/logo:0");
  assert.deepEqual(m, { 'PPSA01528/1x1': 2, 'PPSA01528/2x3': 1, PPSA09076: 3, 'PPSA00001/logo': 0 });
  assert.equal(M.serializeChoices(m), 'PPSA01528/1x1:2; PPSA01528/2x3:1; PPSA09076:3; PPSA00001/logo:0');
  assert.deepEqual(M.parseChoices(''), {});
  assert.deepEqual(M.parseChoices(undefined), {});
  assert.equal(M.normChoices(' PPSA01528/1x1 : 2 ;; '), 'PPSA01528/1x1:2');
  // a later entry for the same game and format wins
  assert.deepEqual(M.parseChoices('PPSA01528:1; PPSA01528:4'), { PPSA01528: 4 });
});

test('the old ID:n form still counts for square and vertical', () => {
  const m = M.parseChoices('PPSA01528:2');
  assert.equal(M.choiceOf('sq', m, 'PPSA01528'), 2);
  assert.equal(M.choiceOf('v', m, 'PPSA01528'), 2);
  assert.equal(M.choiceOf('st', m, 'PPSA01528'), undefined);
  assert.equal(M.choiceOf('lg', m, 'PPSA01528'), undefined);
  assert.equal(M.choiceOf('bg', m, 'PPSA01528'), 2, 'backgrounds use the plain id');
  const m2 = M.parseChoices('PPSA01528:2; PPSA01528/1x1:3');
  assert.equal(M.choiceOf('sq', m2, 'PPSA01528'), 3, 'the explicit key beats the legacy one');
  assert.equal(M.choiceOf('v', m2, 'PPSA01528'), 2);
});

test('the picture shown follows the choice, the first picture is the default', () => {
  const none = {};
  assert.equal(M.shownPicture('sq', lists, none, 'PPSA01528').n, 1, 'default = first picture');
  assert.equal(M.shownPicture('sq', lists, M.parseChoices('PPSA01528/1x1:3'), 'PPSA01528').file, 'PPSA01528_1x1_3.jpg');
  assert.equal(M.shownPicture('sq', lists, M.parseChoices('PPSA01528/1x1:0'), 'PPSA01528'), null, '0 = own icon');
  assert.equal(M.shownPicture('sq', lists, M.parseChoices('PPSA01528/1x1:9'), 'PPSA01528').n, 1, 'a missing number falls back to the first');
  assert.equal(M.shownPicture('sq', lists, none, 'PPSA01528', false), null, 'switched off');
  assert.equal(M.shownPicture('v', lists, none, 'PPSA09076'), null, 'no picture');
  assert.equal(M.shownPicture('bg', lists, M.parseChoices('PPSA01528:2'), 'PPSA01528').file, 'PPSA01528_16x9_2.jpg');
});

test('picking a picture writes the choice and leaves the default out', () => {
  const pics = M.picturesOf(lists, 'sq', 'PPSA01528');
  assert.deepEqual(M.choose('sq', 'PPSA01528', 3, pics, {}), { 'PPSA01528/1x1': 3 });
  assert.deepEqual(M.choose('sq', 'PPSA01528', 1, pics, { 'PPSA01528/1x1': 3 }), {}, 'the first picture is the default');
  assert.deepEqual(M.choose('sq', 'PPSA01528', 0, pics, {}), { 'PPSA01528/1x1': 0 }, 'own icon');
  // an old ID:n stays as the vertical pick when the square one is changed
  assert.deepEqual(M.choose('sq', 'PPSA01528', 3, pics, { PPSA01528: 2 }), { 'PPSA01528/2x3': 2, 'PPSA01528/1x1': 3 });
  // other games are not touched
  assert.deepEqual(M.choose('sq', 'PPSA01528', 3, pics, { PPSA09076: 1 }), { PPSA09076: 1, 'PPSA01528/1x1': 3 });
  // backgrounds use the plain id
  const bgs = M.picturesOf(lists, 'bg', 'PPSA01528');
  assert.deepEqual(M.choose('bg', 'PPSA01528', 2, bgs, {}), { PPSA01528: 2 });
  assert.deepEqual(M.choose('bg', 'PPSA01528', 1, bgs, { PPSA01528: 2 }), {});
  // no picture yet: the number is written even for 1
  assert.deepEqual(M.choose('st', 'PPSA00001', 1, [], {}), { 'PPSA00001/92x43': 1 });
  // the input map is not changed
  const src = { PPSA01528: 2 };
  M.choose('sq', 'PPSA01528', 3, pics, src);
  assert.deepEqual(src, { PPSA01528: 2 });
});

test('deleting a picture drops the choice that pointed at it', () => {
  assert.deepEqual(M.afterDelete('sq', 'PPSA01528', 3, { 'PPSA01528/1x1': 3, PPSA09076: 1 }), { PPSA09076: 1 });
  assert.deepEqual(M.afterDelete('sq', 'PPSA01528', 2, { 'PPSA01528/1x1': 3 }), { 'PPSA01528/1x1': 3 });
  assert.deepEqual(M.afterDelete('sq', 'PPSA01528', 2, { PPSA01528: 2 }), { 'PPSA01528/2x3': 2 }, 'the legacy pick goes, the upright picture keeps its own');
  assert.deepEqual(M.afterDelete('v', 'PPSA01528', 2, { PPSA01528: 2, 'PPSA01528/1x1': 3 }), { 'PPSA01528/1x1': 3 });
  assert.deepEqual(M.afterDelete('bg', 'PPSA01528', 2, { PPSA01528: 2 }), {});
  assert.deepEqual(M.afterDelete('lg', 'PPSA01528', 1, { 'PPSA01528/logo': 1 }), {});
});

test('roles follow the layout of the theme', () => {
  assert.equal(M.roleOf('sq', {}), 'row');
  assert.equal(M.roleOf('v', {}), '');
  assert.equal(M.roleOf('v', { tileVertical: true }), 'row');
  assert.equal(M.roleOf('sq', { tileVertical: true }), '');
  assert.equal(M.roleOf('st', { focusShape: 'steam' }), 'focus');
  assert.equal(M.roleOf('v', { focusShape: 'vertical' }), 'focus');
  assert.equal(M.roleOf('v', { focusShape: 'vertical', tileVertical: true }), 'row');
  assert.equal(M.roleOf('st', {}), '');
  assert.equal(M.roleOf('bg', {}), 'bg');
  assert.equal(M.roleOf('lg', {}), 'logo');
  assert.equal(M.flagOf('sq'), 'customTilesOn');
  assert.equal(M.flagOf('st'), 'customTilesOn');
  assert.equal(M.flagOf('bg'), 'customBgOn');
  assert.equal(M.flagOf('lg'), 'logoOn');
  assert.equal(M.flagOn('bg', { customBgOn: true }), true);
  assert.equal(M.flagOn('bg', { customTilesOn: true }), false);
});

test('games: title ids only, the home screen\'s own tiles left out, per space and search', () => {
  const games = [
    { id: 'PPSA01528', name: 'Overcooked', icon: '/user/app/PPSA01528/sce_sys/icon0.png', space: 'game' },
    { id: 'NPXS40071', name: 'Game Library', space: 'game' },
    { id: 'NPXS40047', name: 'PlayStation Store', space: 'game' },
    { id: 'NPXS40139', name: 'App Library', space: 'media' },
    { id: 'NPXS40056', name: 'All Apps', space: 'game' },
    { id: 'PPSA77001', name: 'YouTube', space: 'media' },
    { id: 'NPXS40099', name: 'Some system app', space: 'media' },
    { id: 'web-app', name: 'Web', space: 'game' },
    { id: 'PPSA09076', name: 'DREDGE' },
    null,
  ];
  assert.deepEqual(M.listGames(games).map(g => g.id), ['PPSA01528', 'PPSA09076']);
  assert.deepEqual(M.listGames(games, { space: 'media' }).map(g => g.id), ['PPSA77001', 'NPXS40099']);
  assert.deepEqual(M.listGames(games, { query: 'dred' }).map(g => g.id), ['PPSA09076']);
  assert.deepEqual(M.listGames(games, { query: 'ppsa015' }).map(g => g.id), ['PPSA01528']);
  assert.deepEqual(M.listGames(games, { query: 'zzz' }), []);
  assert.deepEqual(M.listGames(null), []);
});

test('only the changed settings are sent', () => {
  const base = { customTilesOn: false, customBgOn: true, logoOn: false, customTileChoice: 'PPSA01528/1x1:2', customBgChoice: '' };
  assert.deepEqual(M.changedSettings(base, { ...base }), {});
  assert.deepEqual(M.changedSettings(base, { ...base, customTilesOn: true }), { customTilesOn: true });
  assert.deepEqual(M.changedSettings(base, { ...base, customBgOn: false, logoOn: true }), { customBgOn: false, logoOn: true });
  assert.deepEqual(M.changedSettings(base, { ...base, customTileChoice: 'PPSA01528/1x1:3' }), { customTileChoice: 'PPSA01528/1x1:3' });
  // the same choices in another spelling or order are not a change when the content is equal
  assert.deepEqual(M.changedSettings(base, { ...base, customTileChoice: ' PPSA01528/1x1 : 2 ;' }), {});
  assert.deepEqual(M.changedSettings(base, { ...base, customTileChoice: '' }), { customTileChoice: '' });
  assert.deepEqual(M.changedSettings({}, {}), {});
});

test('a game is marked changed only when its own choices differ', () => {
  const base = { customTileChoice: 'PPSA01528/1x1:2; PPSA09076:1', customBgChoice: '' };
  assert.equal(M.gameChanged('PPSA01528', base, { ...base }), false);
  assert.equal(M.gameChanged('PPSA01528', base, { ...base, customTileChoice: 'PPSA09076:1; PPSA01528/1x1:2' }), false, 'order does not matter');
  assert.equal(M.gameChanged('PPSA01528', base, { ...base, customTileChoice: 'PPSA01528/1x1:3; PPSA09076:1' }), true);
  assert.equal(M.gameChanged('PPSA09076', base, { ...base, customTileChoice: 'PPSA01528/1x1:3; PPSA09076:1' }), false);
  assert.equal(M.gameChanged('PPSA09076', base, { ...base, customBgChoice: 'PPSA09076:2' }), true);
});
