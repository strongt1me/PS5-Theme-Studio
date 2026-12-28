// The fonts that come with the Studio: the files, what a theme gets when one is picked, and which file bold text uses.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import { createHash } from 'node:crypto';
import { fileURLToPath } from 'node:url';
import { bundledFont, bundledFonts, setBundledFonts, styleSibling, takeBundledFont } from '../../studio/js/fonts.js';

const dir = fileURLToPath(new URL('../../studio/assets/fonts/', import.meta.url));
const manifest = JSON.parse(fs.readFileSync(`${dir}fonts.json`, 'utf8'));
setBundledFonts(manifest.fonts);

/** the tables and name records of a TrueType file */
function sfnt(b) {
  const tables = {};
  for (let i = 0; i < b.readUInt16BE(4); i++) { const o = 12 + i * 16; tables[b.toString('latin1', o, o + 4)] = b.readUInt32BE(o + 8); }
  const n = tables.name, names = {};
  for (let i = 0; i < b.readUInt16BE(n + 2); i++) {
    const o = n + 6 + i * 12, platform = b.readUInt16BE(o), id = b.readUInt16BE(o + 6), len = b.readUInt16BE(o + 8), at = n + b.readUInt16BE(n + 4) + b.readUInt16BE(o + 10);
    const raw = b.subarray(at, at + len);
    names[id] ||= platform === 1 ? raw.toString('latin1') : Buffer.from(raw).swap16().toString('utf16le');
  }
  return { tables, names, weight: b.readUInt16BE(tables['OS/2'] + 4) };
}

test('24 fonts, every file as built, named as the PS5 takes it, with its licence', () => {
  assert.equal(manifest.fonts.length, 24);
  const listed = new Set(['fonts.json', 'licenses']);
  for (const f of manifest.fonts) {
    assert.ok(['hand', 'game', 'clean', 'show'].includes(f.group), f.name);
    const licence = fs.readFileSync(`${dir}licenses/${f.id}.txt`, 'utf8');
    assert.match(licence, f.license === 'Apache 2.0' ? /Apache License/ : /SIL OPEN FONT LICENSE Version 1\.1/i, f.name);
    for (const { file, size, sha256 } of f.files) {
      listed.add(file);
      assert.match(file, /^[A-Za-z0-9][A-Za-z0-9._-]*\.ttf$/);
      const b = fs.readFileSync(dir + file);
      assert.equal(b.length, size, file);
      assert.equal(createHash('sha256').update(b).digest('hex'), sha256, file);
      assert.equal(b.readUInt32BE(0), 0x00010000, file);   // what the payload accepts as a font
      const s = sfnt(b);
      assert.ok(s.names[0] && (s.names[13] || s.names[14]), `${file}: copyright and licence in the file itself`);
      assert.equal('fvar' in s.tables, Boolean(f.weight), `${file}: a variable font names the cut the PS5 shows`);
      if (f.weight) assert.equal(s.weight, f.weight, file);
      /* the Open Font License: a changed file must not carry a Reserved Font Name */
      if (/PS5ThemeStudio/.test(s.names[3])) assert.doesNotMatch(licence.split('This Font Software is licensed')[0], /reserved font name/i, file);
      if (/-Bold\.ttf$/.test(file)) assert.equal(s.weight, 700, file);
    }
  }
  assert.deepEqual(new Set(fs.readdirSync(dir)), listed);   // nothing lies there that the list does not know
});

test('bold text finds the bold file next to the font, as the payload does', () => {
  const has = (...files) => f => files.includes(f);
  for (const f of bundledFonts()) {
    const files = f.files.map(x => x.file);
    assert.equal(styleSibling(files[0], 'Bold', has(...files)), files[1] || '', f.name);
  }
  assert.equal(styleSibling('Manrope-Medium.ttf', 'Bold', has('Manrope-Bold.ttf')), 'Manrope-Bold.ttf');
  assert.equal(styleSibling('Manrope-Medium.ttf', 'Italic', has('Manrope-MediumItalic.ttf', 'Manrope-Italic.ttf')), 'Manrope-MediumItalic.ttf');
  assert.equal(styleSibling('My.otf', 'BoldItalic', has('My-BoldItalic.otf')), 'My-BoldItalic.otf');
  assert.equal(styleSibling('My.otf', 'Bold', has('My-Bold.ttf')), '');
  assert.equal(styleSibling('', 'Bold', () => true), '');
});

test('picking a font copies its files into the theme once', async t => {
  const sent = [], asked = [];
  t.mock.method(globalThis, 'fetch', async url => { asked.push(String(url)); return new Response(new Uint8Array([0, 1, 0, 0])); });
  globalThis.document = { baseURI: 'http://localhost:4444/#/edit/x' };
  t.after(() => { delete globalThis.document; });
  const session = { assets: [], async uploadAsset(kind, file) { sent.push(file.name); this.assets.push({ kind, file: file.name }); return { file: file.name }; } };
  const nunito = bundledFont('Nunito-Regular.ttf');
  assert.equal(bundledFont('Nunito-Bold.ttf'), nunito);
  assert.equal(await takeBundledFont(session, nunito), 'Nunito-Regular.ttf');
  assert.deepEqual(sent, ['Nunito-Regular.ttf', 'Nunito-Bold.ttf']);
  assert.equal(asked[0], 'http://localhost:4444/assets/fonts/Nunito-Regular.ttf');
  await takeBundledFont(session, nunito);
  assert.equal(sent.length, 2);   // there already
  /* the user's own file of this name is not replaced */
  session.assets = [{ kind: 'fonts', file: 'Poppins-Regular.ttf' }];
  assert.equal(await takeBundledFont(session, bundledFont('Poppins-Regular.ttf')), 'Poppins-Regular.ttf');
  assert.equal(sent.length, 2);
  t.mock.method(globalThis, 'fetch', async () => new Response('', { status: 404 }));
  await assert.rejects(takeBundledFont(session, bundledFont('Bangers-Regular.ttf')), /Bangers-Regular\.ttf: 404/);
});
