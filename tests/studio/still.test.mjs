// The picture out of a video file (studio/js/still.js): the parts that need no browser.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { stillTimes, coverRect, brightness, STILL_W, STILL_H } from '../../studio/js/still.js';

test('the moments to look at lie inside the clip, LiveShell\'s own first', () => {
  assert.deepEqual(stillTimes(60), [3, 30, 45, 6]);
  assert.deepEqual(stillTimes(6), [2, 3, 4.5, 0.6]);
  for (const d of [0.2, 1, 7.31, 9000]) for (const s of stillTimes(d)) assert.ok(s >= 0 && s < d, `${s} of ${d}`);
  for (const d of [NaN, Infinity, 0, -1, undefined]) assert.equal(stillTimes(d)[0], 2);   // a length nobody knows
  assert.equal(new Set(stillTimes(0.01)).size, stillTimes(0.01).length);
});

test('a frame covers the picture, whatever its shape', () => {
  assert.deepEqual(coverRect(1920, 1080), { x: 0, y: 0, w: STILL_W, h: STILL_H });
  for (const [w, h] of [[640, 480], [1080, 1920], [3840, 1600], [16, 9]]) {
    const r = coverRect(w, h);
    assert.ok(r.w >= STILL_W - 1e-6 && r.h >= STILL_H - 1e-6 && r.x <= 1e-6 && r.y <= 1e-6);
    assert.ok(Math.abs(r.w / r.h - w / h) < 1e-9);
    assert.ok(Math.abs(r.x * 2 + r.w - STILL_W) < 1e-6 && Math.abs(r.y * 2 + r.h - STILL_H) < 1e-6);
  }
});

test('brightness tells a black frame from a picture', () => {
  const px = (r, g, b, n = 8) => Uint8ClampedArray.from({ length: n * 4 }, (_, i) => [r, g, b, 255][i % 4]);
  assert.equal(brightness(px(0, 0, 0)), 0);
  assert.ok(Math.abs(brightness(px(255, 255, 255)) - 255) < 1e-6);
  assert.ok(brightness(px(10, 10, 12)) < 20 && brightness(px(40, 60, 90)) > 20);
  assert.equal(brightness(new Uint8ClampedArray(0)), 0);
});
