// The accent colour stays readable for every hue (studio/js/accent.js): node --test tests/studio
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { fileURLToPath } from 'node:url';
import { dirname, join } from 'node:path';

const root = join(dirname(fileURLToPath(import.meta.url)), '..', '..', 'studio');
const { accentVars, contrast, hsl } = await import(`file://${join(root, 'js', 'accent.js').replace(/\\/g, '/')}`);
const rgb = s => s === '#fff' ? [255, 255, 255] : s.match(/\d+/g).map(Number);
const hex = s => [1, 3, 5].map(i => parseInt(s.slice(i, i + 2), 16));
const BGS = { dark: ['#06080d', '#0b0f17', '#111724', '#182032'], light: ['#e9edf5', '#f4f6fb', '#ffffff', '#eef1f8'] };
const TEXT = { dark: [100, 66], light: [90, 50] };

test('hsl() gives the colours CSS gives', () => {
  assert.deepEqual(hsl(0, 100, 50), [255, 0, 0]);
  assert.deepEqual(hsl(120, 100, 25), [0, 128, 0]);
  assert.deepEqual(hsl(218, 100, 66), [82, 145, 255]);
  assert.equal(contrast([255, 255, 255], [0, 0, 0]).toFixed(1), '21.0');
});

test('buttons and accent text keep 4.5:1 for every hue, dark and light', () => {
  for (const look of ['dark', 'light']) {
    for (let hue = 0; hue < 360; hue += 3) {
      const v = accentVars(hue, look === 'dark'), fg = rgb(v['--on-accent']);
      for (const end of ['--btn-a', '--btn-b'])
        assert.ok(contrast(fg, rgb(v[end])) >= 4.5, `${look} ${hue}: ${v['--on-accent']} on ${v[end]}`);
      const text = hsl(hue, TEXT[look][0], parseFloat(v['--accent-l']));
      for (const bg of BGS[look]) assert.ok(contrast(text, hex(bg)) >= 4.5, `${look} ${hue}: accent text on ${bg}`);
    }
  }
});

test('the default blue keeps white text and nearly its colour', () => {
  for (const dark of [true, false]) {
    const v = accentVars(218, dark);
    assert.equal(v['--on-accent'], '#fff');
    assert.ok(Math.abs(parseFloat(v['--accent-l']) - (dark ? 66 : 50)) <= 10, v['--accent-l']);
  }
  /* teal and orange are light: dark text on their buttons rather than a muddy dark button */
  assert.notEqual(accentVars(172, true)['--on-accent'], '#fff');
  assert.notEqual(accentVars(14, true)['--on-accent'], '#fff');
});
