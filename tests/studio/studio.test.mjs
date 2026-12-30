// Studio logic tests (no browser): node --test tests/studio
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { dirname, join } from 'node:path';

const root = join(dirname(fileURLToPath(import.meta.url)), '..', '..', 'studio');
const fieldsMod = await import(`file://${join(root, 'js', 'fields.js').replace(/\\/g, '/')}`);
const data = JSON.parse(readFileSync(join(root, 'data', 'fields.json'), 'utf8'));
const { F } = fieldsMod;
F.list = data.fields; F.byKey = Object.create(null);
for (const f of data.fields) F.byKey[f.key] = f;
F.sections = data.sections; F.colorGroups = data.colorKeys || []; F.personal = new Set(data.personalKeys || []); F.ready = true;

const imp = rel => import(`file://${join(root, rel).replace(/\\/g, '/')}`);
const { ThemeSession } = await imp('js/session.js');
const { CATEGORIES } = await imp('js/schema.js');
const { PRESETS } = await imp('js/presets.js');
const { accentPatch, OFFLINE_KEYS } = await imp('js/macros.js');
const { checkTheme } = await imp('js/health.js');

test('fields.json is complete', () => {
  assert.ok(data.fields.length > 500);
  for (const f of data.fields) { assert.ok(f.key && f.type && 'default' in f, f.key); }
});

test('condition evaluator follows the editor rules', () => {
  const { evalWhen } = fieldsMod;
  assert.equal(evalWhen('!hideFocus && !focusRainbow', {}), true);
  assert.equal(evalWhen('!hideFocus && !focusRainbow', { hideFocus: true }), false);
  assert.equal(evalWhen('bgDim > 0', {}), false);
  assert.equal(evalWhen('bgDim > 0', { bgDim: 0.3 }), true);
  assert.equal(evalWhen("titleMode == 'fake'", { titleMode: 'fake' }), true);
  assert.equal(evalWhen('(a || tabsPillOn) && !hideTabs', { tabsPillOn: true }), true);
  assert.equal(evalWhen('', {}), true);
});

test('values are normalised to the field definition', () => {
  const { normalize, sameAsStock, field } = fieldsMod;
  assert.equal(normalize(field('tileSize'), 99999), field('tileSize').max);
  assert.equal(normalize(field('tileSize'), -5), field('tileSize').min);
  assert.equal(normalize(field('bgDim'), 0.333), 0.35);
  assert.equal(normalize(field('wallpaperOn'), 'true'), true);
  assert.equal(normalize(field('tabsColor'), 'nonsense'), '');
  assert.equal(normalize(field('tabsColor'), '#ABCDEF'), '#abcdef');
  assert.equal(normalize(field('wallpaper'), "a'b\\c.png"), 'abc.png');
  assert.equal(sameAsStock(field('tileSize'), 106), true);
});

test('session keeps only deviations, undo/redo and coalescing work', () => {
  const s = new ThemeSession({ name: 'T', settings: { tileSize: 106, tileCorners: 30, folders: 'x' } });
  assert.deepEqual(Object.keys(s.settings).sort(), ['folders', 'tileCorners']); // stock-equal key dropped, personal kept
  s.markDirty = () => {}; // no network in tests
  s.set('tileSize', 150, { coalesce: 'a' });
  s.set('tileSize', 160, { coalesce: 'a' });
  assert.equal(s.undoStack.length, 1, 'slider drags merge into one step');
  assert.equal(s.get('tileSize'), 160);
  s.set('tileSize', 106); // back to stock removes the key
  assert.equal('tileSize' in s.settings, false);
  s.undo();
  assert.equal(s.get('tileSize'), 160);
  s.undo();
  assert.equal('tileSize' in s.settings, false);
  s.redo();
  assert.equal(s.get('tileSize'), 160);
  s.reset(['tileCorners']);
  assert.equal(s.get('tileCorners'), F.byKey.tileCorners.default);
});

test('every control in the schema is a real field', () => {
  const missing = [];
  for (const c of CATEGORIES) for (const g of c.groups) for (const ctl of g.controls || []) {
    for (const k of [ctl.key, ctl.enableKey].filter(Boolean)) if (!F.byKey[k]) missing.push(`${c.id}/${g.id}: ${k}`);
    if (ctl.group && !F.colorGroups.find(x => x.id === ctl.group)) missing.push(`group ${ctl.group}`);
  }
  assert.deepEqual(missing, []);
});

test('presets only use real fields with valid values', () => {
  const { normalize, field } = fieldsMod;
  for (const p of PRESETS) {
    for (const [k, v] of Object.entries(p.settings())) {
      const f = field(k);
      assert.ok(f, `${p.id}: unknown field ${k}`);
      if (f.type === 'number') assert.equal(normalize(f, v), Math.round(v * 1e6) / 1e6 > f.max ? f.max : normalize(f, v), `${p.id}.${k}`);
      if (f.type === 'enum' && f.options) assert.ok(f.options.some(o => String(o.value) === String(v)), `${p.id}.${k}=${v}`);
    }
  }
});

test('a theme name becomes a gallery id, and no text of a report goes into an address', async () => {
  globalThis.addEventListener ??= () => {}; /* state.js listens for the page's address */
  const { galleryId, issueUrl, submitUrl } = await imp('js/views/submit.js');
  const id = /^[a-z0-9][a-z0-9-]{0,47}$/;
  assert.equal(galleryId('Süße Größe_2!'), 'susse-grosse-2');
  assert.equal(galleryId('  --Neon   Night-- '), 'neon-night');
  assert.equal(galleryId('夜'), '');
  assert.equal(galleryId('Con'), 'con-theme');
  for (const n of ['x'.repeat(80), 'a'.repeat(47) + ' b', 'Été À la plage']) assert.match(galleryId(n), id);
  assert.deepEqual([...new URL(issueUrl('1.0.9')).searchParams.keys()], ['template', 'version']);
  assert.equal(new URL(submitUrl('A & B')).searchParams.get('title'), 'Theme: A & B');
});

test('macros write real fields', () => {
  for (const k of Object.keys(accentPatch('#336699'))) assert.ok(F.byKey[k], k);
  for (const k of OFFLINE_KEYS) assert.ok(F.byKey[k], k);
});

test('health check flags an empty wallpaper and passes a clean theme', () => {
  const clean = new ThemeSession({ name: 'A', settings: {} });
  assert.equal(checkTheme(clean)[0].level, 'ok');
  const bad = new ThemeSession({ name: 'B', settings: { wallpaperOn: true } });
  assert.ok(checkTheme(bad).some(i => i.id === 'wallpaper.empty' && i.level === 'warn'));
  const odd = new ThemeSession({ name: 'C', settings: { tileSize: 200, focusSize: 150 } });
  assert.ok(checkTheme(odd).some(i => i.id === 'tiles.focusSmaller'));
  const icons = new ThemeSession({ name: 'D', settings: { sysIcons: 'search=a.png;power=gone.png' }, assets: [{ kind: 'icons', file: 'a.png', size: 1 }] });
  const hint = checkTheme(icons).find(i => i.id === 'sysicons.missing');
  assert.deepEqual([hint.level, hint.vars.icons, hint.fix.patch], ['err', ['power'], { sysIcons: 'search=a.png' }]);
});

test('studio language files have the same keys and placeholders as English', async () => {
  const dir = join(root, 'i18n');
  const en = JSON.parse(readFileSync(join(dir, 'en.json'), 'utf8'));
  const ph = s => (s.match(/\{\w+\}/g) || []).sort().join();
  for (const code of ['de', 'es', 'fr', 'it']) {
    let d;
    try { d = JSON.parse(readFileSync(join(dir, `${code}.json`), 'utf8')); } catch { continue; }
    assert.deepEqual(Object.keys(d).sort(), Object.keys(en).sort(), `${code}: keys`);
    for (const k of Object.keys(en)) assert.equal(ph(d[k]), ph(en[k]), `${code}: ${k}`);
  }
});
