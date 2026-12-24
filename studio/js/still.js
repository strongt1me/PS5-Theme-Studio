// A picture out of a video file on this PC: what the live wallpaper's list shows for a clip that was just uploaded.
// LiveShell keeps one still per clip, which its own page grabs from the console afterwards; the Studio has the file at
// hand and grabs it here (same size and form: 1280 x 720 JPEG).

export const STILL_W = 1280, STILL_H = 720;
export const MIN_STILL = 3000, MAX_STILL = 2 * 1024 * 1024;     // LiveShell takes nothing smaller (blank) or larger
const DARK = 20;                                                // mean brightness (0-255) below which a frame counts as black

/** the moments to look at, in seconds: LiveShell's own choice first, the others for a clip that is dark there */
export function stillTimes(duration) {
  const d = Number.isFinite(duration) && duration > 0 ? duration : 6;
  const at = [Math.min(3, d / 3), d * 0.5, d * 0.75, d * 0.1].map(s => Math.round(s * 100) / 100);
  return at.filter((s, i) => at.indexOf(s) === i);
}

/** where to draw a w x h frame so that it covers W x H (the edges are cut, as on the PS5) */
export function coverRect(w, h, W = STILL_W, H = STILL_H) {
  const s = Math.max(W / w, H / h);
  return { x: (W - w * s) / 2, y: (H - h * s) / 2, w: w * s, h: h * s };
}

/** mean brightness of RGBA pixels, 0 (black) to 255 */
export function brightness(px) {
  let sum = 0;
  for (let i = 0; i + 2 < px.length; i += 4) sum += 0.2126 * px[i] + 0.7152 * px[i + 1] + 0.0722 * px[i + 2];
  return px.length >= 4 ? sum / (px.length >> 2) : 0;
}

function once(el, name, ms) {
  return new Promise((resolve, reject) => {
    const off = () => { clearTimeout(timer); el.removeEventListener(name, ok); el.removeEventListener('error', no); };
    const ok = () => { off(); resolve(); };
    const no = () => { off(); reject(new Error('the browser cannot show this video')); };
    const timer = setTimeout(no, ms);
    el.addEventListener(name, ok);
    el.addEventListener('error', no);
  });
}

/** The still of an MP4 file as a JPEG blob, or null: this browser cannot decode the clip (HEVC in many of them). */
export async function videoStill(file) {
  const url = URL.createObjectURL(file);
  const v = document.createElement('video');
  v.muted = true; v.preload = 'auto'; v.playsInline = true;
  try {
    const ready = once(v, 'loadedmetadata', 20000);
    v.src = url;
    await ready;
    if (!v.videoWidth || !v.videoHeight) return null;           // sound only
    const c = document.createElement('canvas');
    c.width = STILL_W; c.height = STILL_H;
    const g = c.getContext('2d'), r = coverRect(v.videoWidth, v.videoHeight);
    const small = document.createElement('canvas');
    small.width = 32; small.height = 18;
    const sg = small.getContext('2d', { willReadFrequently: true });
    let best = null, light = -1;
    for (const at of stillTimes(v.duration)) {
      const there = once(v, 'seeked', 15000);
      v.currentTime = at;
      await there;
      g.drawImage(v, r.x, r.y, r.w, r.h);
      sg.drawImage(c, 0, 0, 32, 18);
      const b = brightness(sg.getImageData(0, 0, 32, 18).data);
      if (b <= light) continue;                                 // not brighter than the one we have
      best = await new Promise(resolve => c.toBlob(resolve, 'image/jpeg', 0.85));
      light = b;
      if (b >= DARK) break;
    }
    return best && best.size >= MIN_STILL && best.size <= MAX_STILL ? best : null;
  } catch { return null; }
  finally {
    v.removeAttribute('src');
    v.load();
    URL.revokeObjectURL(url);
  }
}
