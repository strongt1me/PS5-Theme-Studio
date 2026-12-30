// Saving, leaving and undoing in the open theme: node --test tests/studio
import { test, mock } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';

const root = new URL('../../studio/', import.meta.url);
const imp = rel => import(new URL(rel, root));
const { F } = await imp('js/fields.js');
const data = JSON.parse(readFileSync(new URL('data/fields.json', root), 'utf8'));
F.list = data.fields; F.byKey = Object.create(null);
for (const f of data.fields) F.byKey[f.key] = f;
F.sections = data.sections; F.colorGroups = data.colorKeys || []; F.personal = new Set(data.personalKeys || []); F.ready = true;
const { api, ApiError } = await imp('js/api.js');
const { ThemeSession } = await imp('js/session.js');

const open = () => new ThemeSession({ name: 'T', rev: 'r1', settings: { tileCorners: 30 } });
/** lets the time pass in steps, so that a timer set by another one runs in its own time */
const pass = async ms => { for (let i = 0; i < ms; i += 100) mock.timers.tick(100); await settle(); };
const settle = async () => { for (let i = 0; i < 10; i++) await Promise.resolve(); };
/** api.saveTheme answers from the list, one after the other -> what it was asked for */
function saves(...answers) {
  const asked = [];
  api.saveTheme = async (name, body) => {
    asked.push({ name, ...structuredClone(body) });
    const a = answers.length > 1 ? answers.shift() : answers[0];
    if (a instanceof Error) throw a;
    return a;
  };
  return asked;
}

test('each save names the version it builds on', async () => {
  const s = open(), asked = saves({ rev: 'r2' }, { rev: 'r3' });
  s.set('tileSize', 150); await s.flush();
  s.set('tileSize', 160); await s.flush();
  assert.deepEqual(asked.map(a => a.rev), ['r1', 'r2']);
  assert.equal(s.rev, 'r3');
  assert.equal(s.saveState, 'saved');
  await s.flush();
  assert.equal(asked.length, 2, 'nothing to save, nothing sent');
});

test('a failed save is tried again by itself, later each time', async () => {
  mock.timers.enable({ apis: ['setTimeout'] });
  try {
    const s = open(), asked = saves(new ApiError('x', 500, 'write-failed'), new ApiError('x', 500, 'write-failed'), { rev: 'r2' });
    s.set('tileSize', 150);
    await pass(800);
    assert.equal(asked.length, 1); assert.equal(s.saveState, 'error');
    await pass(5800);
    assert.equal(asked.length, 2); assert.equal(s.saveState, 'error');
    await pass(5800);
    assert.equal(asked.length, 2, 'the second pause is longer');
    await pass(10000);
    assert.equal(asked.length, 3); assert.equal(s.saveState, 'saved');
    await pass(60000);
    assert.equal(asked.length, 3);
  } finally { mock.timers.reset(); }
});

test('a theme changed in another window: said once, not tried again', async () => {
  mock.timers.enable({ apis: ['setTimeout'] });
  try {
    const s = open(), asked = saves(new ApiError('x', 409, 'changed'));
    let said = 0;
    s.addEventListener('conflict', () => said++);
    s.set('tileSize', 150);
    await assert.rejects(s.flush(), { code: 'changed' });
    await pass(120000);
    assert.equal(said, 1); assert.equal(asked.length, 1);
    s.rev = '';                              // "keep this window's version"
    saves({ rev: 'r9' });
    await s.flush();
    assert.equal(s.saveState, 'saved'); assert.equal(s.rev, 'r9');
  } finally { mock.timers.reset(); }
});

test('two saves at once never overlap', async () => {
  let running = 0, most = 0, n = 0;
  api.saveTheme = async () => { most = Math.max(most, ++running); await new Promise(r => setTimeout(r, 5)); running--; return { rev: `v${++n}` }; };
  const s = open();
  s.set('tileSize', 150);
  const first = s.flush();
  s.set('tileSize', 151);
  await Promise.all([first, s.flush(), s.flush(), s.flush()]);
  assert.equal(most, 1);
  assert.equal(s.saveState, 'saved');
  assert.equal(s.rev, `v${n}`);
});

test('a theme that was left takes nothing any more', async () => {
  const s = open(), asked = saves({ rev: 'r2' });
  let upload;
  api.uploadAsset = (name, kind, file, progress, signal) => new Promise((ok, no) => {
    upload = signal;
    signal.addEventListener('abort', () => no(new ApiError('x', 0, 'aborted')));
  });
  const up = s.uploadAsset('wallpaper', { name: 'big.png' });
  assert.deepEqual(s.close(), ['big.png']);
  assert.equal(upload.aborted, true);
  await assert.rejects(up, { code: 'aborted' });
  assert.equal(s.set('wallpaper', 'big.png'), false);
  assert.equal(asked.length, 0);
  assert.deepEqual(s.close(), [], 'said once');
});

test('"Undo" in a message changes nothing once the theme was left', async () => {
  const s = open(), asked = saves({ rev: 'r2' });
  s.patch({ tileSize: 150 }, { label: 'preset' });
  s.set('rowTileGap', 12);
  await s.flush();
  const step = s.undoStack[0];
  s.close();
  assert.equal(s.revert(step), false);
  assert.equal(s.revert(s.undoStack.at(-1)), false);
  assert.equal(s.undo(), false);
  assert.equal(s.redo(), false);
  s.rewindTo(0);        /* comes back */
  s.setMeta({ author: 'late' });
  assert.equal(s.get('tileSize'), 150);
  assert.equal(s.saveState, 'saved');
  assert.equal(asked.length, 1);
});

test('taking one step back out leaves the later ones alone', () => {
  const s = open();
  s.markDirty = () => {};
  s.patch({ tileSize: 150, tileCorners: 5 }, { label: 'preset' });
  const step = s.undoStack.at(-1);
  s.set('tileCorners', 9);
  s.set('rowTileGap', 12);
  assert.equal(s.revert(step), true);
  assert.equal(s.get('tileSize'), F.byKey.tileSize.default, 'the step is out');
  assert.equal(s.get('tileCorners'), 9, 'changed again since: stays');
  assert.equal(s.get('rowTileGap'), 12);
  s.undo();
  assert.equal(s.get('tileSize'), 150, 'and it can be undone itself');
  const top = s.undoStack.at(-1);
  s.revert(top);
  assert.equal(s.redoStack.at(-1), top, 'the newest step is an ordinary undo');
  assert.equal(s.revert(top), false, 'gone already');
});
