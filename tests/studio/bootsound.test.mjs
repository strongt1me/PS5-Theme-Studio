// Start-up sound model tests (no browser): node --test tests/studio
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { dirname, join } from 'node:path';

const root = join(dirname(fileURLToPath(import.meta.url)), '..', '..', 'studio');
const M = await import(`file://${join(root, 'js', 'bootsound-model.js').replace(/\\/g, '/')}`);
const texts = code => JSON.parse(readFileSync(join(root, 'i18n', `${code}.json`), 'utf8'));
const read = rel => readFileSync(join(root, '..', rel), 'utf8');

const sound = (extra = {}) => ({ file: 'sfx_coldboot.at9', available: true, usable: true, why: '', whyCode: '', custom: false, changed: false, broken: false,
  backup: 'none', seconds: 8.83, rate: 48000, channels: 6, kbps: 300, bytes: 332100, name: '', soundSeconds: 0, cut: false, volumeDb: 0, levelDb: 0, ...extra });
const mine = (extra = {}) => sound({ custom: true, backup: 'ok', name: 'jingle.wav', soundSeconds: 3, ...extra });

test('only the power-on and the wake-up sound exist', () => {
  assert.deepEqual(M.SOUNDS, ['cold', 'warm']);
});

test('a file is checked before it is sent', () => {
  assert.equal(M.fileProblem({ name: 'Jingle.WAV', size: 1000 }), '');
  assert.equal(M.fileProblem({ name: 'song.mp3', size: 1000 }), '');
  for (const name of ['sound.at9', 'sound.ogg', 'sound.m4a', 'sound.wav.exe', 'wav', '']) assert.equal(M.fileProblem({ name, size: 1000 }), 'type', name);
  assert.equal(M.fileProblem(null), 'type');
  assert.equal(M.fileProblem({ name: 'a.wav', size: 0 }), 'empty');
  assert.equal(M.fileProblem({ name: 'a.wav', size: M.MAX_SOUND + 1 }), 'big');
  assert.equal(M.fileProblem({ name: 'a.wav', size: M.MAX_SOUND }), '');
  assert.equal(M.fileProblem({ name: 'a.wav', size: 2000 }, 1000), 'big');
});

test('what a card is about', () => {
  assert.equal(M.status(sound()), 'original');
  assert.equal(M.status(mine()), 'custom');
  assert.equal(M.status(mine({ broken: true })), 'broken');
  assert.equal(M.status(mine({ backup: 'damaged', usable: false, whyCode: 'backup-damaged' })), 'damaged');
  assert.equal(M.status(mine({ backup: 'none' })), 'damaged');
  assert.equal(M.status(mine({ changed: true })), 'changed');
  assert.equal(M.status(mine({ changed: true, backup: 'damaged' })), 'changed');
  assert.equal(M.status(mine({ available: false })), 'gone');
  assert.equal(M.status(sound({ usable: false, whyCode: 'loops' })), 'blocked');
  assert.equal(M.status(sound({ available: false, usable: false })), 'missing');
  assert.equal(M.status(null), 'missing');
});

test('a new sound is offered only where one can be written', () => {
  assert.equal(M.canSet(sound()), true);
  assert.equal(M.canSet(mine()), true);
  assert.equal(M.canSet(mine({ broken: true })), true);
  assert.equal(M.canSet(mine({ changed: true })), true);
  assert.equal(M.canSet(sound({ usable: false })), false);
  assert.equal(M.canSet(sound({ available: false, usable: false })), false);
  assert.equal(M.canSet(mine({ backup: 'damaged', usable: false })), false);
  assert.equal(M.canSet(mine({ backup: 'damaged' })), false);        // whatever "usable" says: never without the saved copy
  assert.equal(M.canSet(mine({ available: false })), false);
  assert.equal(M.canSet(null), false);
});

test('"Restore original" is offered only when there is something to put back', () => {
  assert.equal(M.canReset(sound()), false);
  assert.equal(M.canReset(mine()), true);
  assert.equal(M.canReset(mine({ broken: true })), true);
  assert.equal(M.canReset(mine({ available: false })), true);
  assert.equal(M.canReset(mine({ changed: true, backup: 'damaged' })), true);   // only clears the note
  assert.equal(M.canReset(mine({ backup: 'damaged' })), false);
  assert.equal(M.canReset(null), false);
});

test('a new sound replaces yours only while yours is the one in place', () => {
  assert.equal(M.replaces(sound()), false);
  assert.equal(M.replaces(mine()), true);
  assert.equal(M.replaces(mine({ broken: true })), true);
  assert.equal(M.replaces(mine({ changed: true })), false);     // a firmware update put its own file there: that one is the original now
  assert.equal(M.replaces(null), false);
});

test('a job can be cancelled until the console starts to write', () => {
  assert.deepEqual(M.STEPS.map(M.canCancel), [true, true, true, false, false]);
  assert.equal(M.canCancel('anything'), false);
});

test('lengths and volumes are written in the language of the page', () => {
  assert.equal(M.seconds(8.83, 'en'), '8.8');
  assert.equal(M.seconds(8.83, 'de'), '8,8');
  assert.equal(M.seconds(5.38, 'fr'), '5,4');
  assert.equal(M.seconds(3, 'en'), '3.0');
  assert.equal(M.seconds(0, 'en'), '');
  assert.equal(M.seconds('x', 'en'), '');
  assert.equal(M.seconds(2.5, 'no such language'), '2.5');
  assert.equal(M.decibel(0, 'en'), '');
  assert.equal(M.decibel(3, 'en'), '+3');
  assert.equal(M.decibel(-3, 'en'), '\u22123');
  assert.equal(M.decibel(-4.5, 'de'), '\u22124,5');
  assert.equal(M.decibel(0.04, 'en'), '');
  assert.equal(M.decibel(NaN, 'en'), '');
});

test('the volume stays within what the console takes', () => {
  const st = { volMin: -12, volMax: 12 };
  assert.equal(M.clampVolume('3', st), 3);
  assert.equal(M.clampVolume(3.4, st), 3);
  assert.equal(M.clampVolume(99, st), 12);
  assert.equal(M.clampVolume(-99, st), -12);
  assert.equal(M.clampVolume('loud', st), 0);
  assert.equal(M.clampVolume(20, { volMin: -6, volMax: 6 }), 6);
  assert.equal(M.clampVolume(20, null), 12);
});

test('the bar: the upload is the first tenth, the console the rest', () => {
  assert.equal(M.percent(null), 0);
  assert.equal(M.percent({ sending: true, sent: 0 }), 0);
  assert.equal(M.percent({ sending: true, sent: 0.5 }), 5);
  assert.equal(M.percent({ sending: true, sent: 7 }), 10);
  assert.equal(M.percent({ sending: false, fraction: 0 }), 10);
  assert.equal(M.percent({ sending: false, fraction: 0.5 }), 55);
  assert.equal(M.percent({ sending: false, fraction: 1 }), 100);
  assert.equal(M.percent({ sending: false, fraction: 3 }), 100);
});

test('a refusal finds its own sentence, the one for putting back first', () => {
  const en = texts('en'), has = k => k in en;
  assert.equal(M.errorKey('silent', false, has), 'boot.err.silent');
  assert.equal(M.errorKey('write-failed', false, has), 'boot.err.write-failed');
  assert.equal(M.errorKey('write-failed', true, has), 'boot.reset.err.write-failed');
  assert.equal(M.errorKey('busy', true, has), 'boot.err.busy');
  assert.equal(M.errorKey('never-heard-of', false, has), '');
  for (const bad of ['', null, undefined, 'x y', '../silent', 'Silent', 'a'.repeat(40), '<b>']) assert.equal(M.errorKey(bad, false, () => true), '', String(bad));
});

test('every word the console can end a job with has a sentence in every language', () => {
  // the list the Studio server lets through (app/studiolib/bootsound.py), plus what the page itself says
  const py = read('app/studiolib/bootsound.py');
  const list = name => [...new RegExp(`${name} = frozenset\\(\\(([^)]*)\\)\\)`, 's').exec(py)[1].matchAll(/'([a-z0-9-]+)'/g)].map(m => m[1]);
  const codes = list('BOOT_CODES'), why = list('BOOT_WHY'), notes = list('BOOT_NOTES');
  assert.ok(codes.length >= 15 && codes.includes('rollback-failed') && codes.includes('backup-failed'));
  const steps = /BOOT_STEPS = \(([^\n]*)\)/.exec(py)[1].match(/'([a-z]+)'/g).map(s => s.slice(1, -1));
  assert.deepEqual([...steps, 'write'], M.STEPS);
  for (const code of ['en', 'de', 'es', 'fr', 'it']) {
    const d = texts(code);
    for (const c of codes) assert.ok(d[`boot.err.${c}`], `${code}: boot.err.${c}`);
    for (const c of ['lost', 'no-job']) assert.ok(d[`boot.err.${c}`], `${code}: boot.err.${c}`);
    for (const c of why.filter(c => c !== 'backup-damaged' && c !== 'no-file')) assert.ok(d[`boot.why.${c}`], `${code}: boot.why.${c}`);   // those two have a card of their own
    for (const c of notes) assert.ok(d[`boot.restore.${c}`], `${code}: boot.restore.${c}`);
    for (const s of [...M.STEPS, 'send']) assert.ok(d[`boot.step.${s}`], `${code}: boot.step.${s}`);
    for (const s of ['damaged', 'broken', 'changed', 'gone', 'missing']) assert.ok(d[`boot.state.${s}`], `${code}: boot.state.${s}`);
    for (const k of M.SOUNDS) for (const part of ['title', 'when', 'confirm', 'done', 'restore']) assert.ok(d[`boot.${k}.${part}`], `${code}: boot.${k}.${part}`);
    for (const p of ['type', 'empty', 'big']) assert.ok(d[`boot.file.${p}`].includes('{name}'), `${code}: boot.file.${p}`);
    assert.ok(d['boot.experimental'] && d['boot.warn.text'] && d['boot.restore'], `${code}: the warning and "Restore original"`);
  }
});

test('the page uses no text that is missing', () => {
  const en = texts('en');
  const src = readFileSync(join(root, 'js', 'views', 'bootsound.js'), 'utf8');
  const plain = [...src.matchAll(/\bt\('([a-z0-9.-]+)'/gi)].map(m => m[1]);
  assert.ok(plain.length > 25);
  for (const k of plain) assert.ok(k in en, k);
  // keys put together from a sound, a step or a code: their fixed part has to exist with every ending the model knows
  for (const [, head] of src.matchAll(/t\(`(boot\.[a-z.]*)\$\{/g)) assert.ok(Object.keys(en).some(k => k.startsWith(head)), head);
  assert.ok(/data-id/.test(src) && src.includes("t('boot.experimental')"), 'the page marks the feature as experimental');
});
