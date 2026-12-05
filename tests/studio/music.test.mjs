// Home music: the fragmented MP4 of MediaRecorder becomes a plain MP4 (no browser): node --test tests/studio
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { fileURLToPath } from 'node:url';
import { dirname, join } from 'node:path';

const root = join(dirname(fileURLToPath(import.meta.url)), '..', '..', 'studio');
const M = await import(`file://${join(root, 'js', 'music.js').replace(/\\/g, '/')}`);
const { mp4Box: box, mp4Boxes, be32 } = M._test;
const u32 = (d, o) => (d[o] << 24 | d[o + 1] << 16 | d[o + 2] << 8 | d[o + 3]) >>> 0;
const tag = s => [...s].map(c => c.charCodeAt(0));
const zeros = n => new Array(n).fill(0);

/** a fragmented MP4 like MediaRecorder writes: one sound track (id 1), one moof with three samples */
function fragmented(samples) {
  const tkhd = box('tkhd', [[0, 0, 0, 3], be32(0), be32(0), be32(1), zeros(64)]);
  const mdhd = box('mdhd', [[0, 0, 0, 0], be32(0), be32(0), be32(48000), be32(0), [0x55, 0xC4, 0, 0]]);
  const hdlr = box('hdlr', [[0, 0, 0, 0], be32(0), tag('soun'), zeros(13)]);
  const minf = box('minf', [box('smhd', [zeros(8)]), box('dinf', [box('dref', [zeros(8)])]), box('stbl', [box('stsd', [zeros(8)])])]);
  const trak = box('trak', [tkhd, box('mdia', [mdhd, hdlr, minf])]);
  const mvex = box('mvex', [box('trex', [[0, 0, 0, 0], be32(1), be32(1), be32(1024), be32(0), be32(0)])]);
  const moov = box('moov', [box('mvhd', [zeros(100)]), trak, mvex]);
  const trunBody = n => [[0, 0, 0x02, 0x01], be32(samples.length), be32(n), ...samples.map(s => be32(s.length))];
  const moofSize = box('moof', [box('traf', [box('tfhd', [[0, 0, 0, 0], be32(1)]), box('trun', trunBody(0))])]).length;
  const moof = box('moof', [box('traf', [box('tfhd', [[0, 0, 0, 0], be32(1)]), box('trun', trunBody(moofSize + 8))])]);
  const data = Uint8Array.from(samples.flatMap(s => [...s]));
  const ftyp = box('ftyp', [tag('iso5'), be32(512)]);
  return Uint8Array.from([...ftyp, ...moov, ...moof, ...box('mdat', [data])]);
}

test('a plain file comes back unchanged', () => {
  const plain = Uint8Array.from([...box('ftyp', [tag('isom')]), ...box('mdat', [[1, 2, 3]])]);
  assert.equal(M.mp4ProgressiveAll(plain), plain);
});

test('a fragmented recording becomes one moov + one mdat with its samples in order', () => {
  const samples = [[1, 1], [2, 2, 2], [3, 3, 3, 3]];
  const out = M.mp4ProgressiveAll(fragmented(samples));
  const top = mp4Boxes(out, 0, out.length);
  assert.deepEqual(top.map(b => b.type), ['ftyp', 'moov', 'mdat']);
  const mdat = top[2];
  assert.deepEqual([...out.subarray(mdat.body, mdat.end)], samples.flat());
  const find = (b, path) => path.reduce((x, t) => x && mp4Boxes(out, x.body, x.end).find(c => c.type === t), b);
  const stbl = find(top[1], ['trak', 'mdia', 'minf', 'stbl']);
  const stsz = find(stbl, ['stsz']), stco = find(stbl, ['stco']), stts = find(stbl, ['stts']);
  assert.equal(u32(out, stsz.body + 8), 3);
  assert.deepEqual([0, 1, 2].map(i => u32(out, stsz.body + 12 + 4 * i)), [2, 3, 4]);
  assert.equal(u32(out, stco.body + 8), mdat.body, 'the chunk offset points at the samples');
  assert.deepEqual([u32(out, stts.body + 4), u32(out, stts.body + 8), u32(out, stts.body + 12)], [1, 3, 1024]);
  assert.equal(find(stbl, ['stss']), undefined, 'sound has no sync sample table');
});

test('a long recording (200 000 samples, about 70 minutes of AAC) is written too', () => {
  const samples = Array.from({ length: 200000 }, (_, i) => [i & 255]);
  const out = M.mp4ProgressiveAll(fragmented(samples));
  const top = mp4Boxes(out, 0, out.length);
  assert.deepEqual(top.map(b => b.type), ['ftyp', 'moov', 'mdat']);
  assert.equal(top[2].end - top[2].body, 200000);
});

test('the music types offered match the converter', () => {
  for (const ext of M.MUSIC_ACCEPT) assert.ok(M.AUDIO_FILE.test(`x${ext}`), ext);
  assert.ok(!M.MUSIC_ACCEPT.includes('.at9'), 'a browser cannot read AT9, so it cannot be converted');
});
