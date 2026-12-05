// Home music: the PS5 plays it with its video player, which needs an MP4 with AAC sound (an .mp3 plays in neither
// of its players). The music is played here into a recording (a tiny black H.264 picture + AAC sound) and the
// recording is rewritten as a plain MP4. Real time: a 3 minute song takes 3 minutes.
// Ported from the classic editor (ZhiThemes by Zhi: musicMp4, mp4ProgressiveAll), same steps and settings.

export const MUSIC_ACCEPT = ['.mp3', '.m4a', '.aac', '.wav', '.ogg', '.mp4'];
export const AUDIO_FILE = /\.(mp3|m4a|aac|wav|ogg|mp4)$/i;

const tagOf = (d, o) => String.fromCharCode(d[o], d[o + 1], d[o + 2], d[o + 3]);
const u32be = (d, o) => (d[o] << 24 | d[o + 1] << 16 | d[o + 2] << 8 | d[o + 3]) >>> 0;
const be32 = n => [n >>> 24 & 255, n >>> 16 & 255, n >>> 8 & 255, n & 255];
/* many 32-bit numbers as bytes, without spreading them into one call (that fails above ~120 000 numbers) */
function u32s(list) {
  const out = new Uint8Array(list.length * 4), v = new DataView(out.buffer);
  list.forEach((n, i) => v.setUint32(i * 4, n >>> 0));
  return out;
}
function catBytes(parts) {
  let n = 0, at = 0;
  for (const p of parts) n += p.length;
  const out = new Uint8Array(n);
  for (const p of parts) { out.set(p, at); at += p.length; }
  return out;
}

/** the MediaRecorder type for an MP4 with H.264 + AAC, or '' when this browser cannot make one */
export function musicMime() {
  if (typeof MediaRecorder === 'undefined' || !MediaRecorder.isTypeSupported) return '';
  const list = ['video/mp4;codecs=avc1.42E01E,mp4a.40.2', 'video/mp4;codecs=avc1.640028,mp4a.40.2',
    'video/mp4;codecs=avc1,mp4a.40.2', 'video/mp4;codecs="avc1.42E01E, mp4a.40.2"'];
  return list.find(m => MediaRecorder.isTypeSupported(m)) || '';
}

export class MusicError extends Error {
  constructor(code) { super(code); this.code = code; }
}

const aborted = () => Object.assign(new Error('aborted'), { code: 'aborted' });
const STALL_TICKS = 50;   /* 10 s without the sound moving on (a suspended AudioContext): give up */

/** file -> Blob (video/mp4, AAC sound). onLength(seconds) once the music is read, onStep(fraction, seconds) while it
    plays, signal stops it (code 'aborted'). Errors: MusicError 'no-recorder' | 'no-sound' | 'failed'.
    The file is read and decoded once; everything opened here is closed again on every way out. */
export function musicMp4(file, onStep, signal, onLength) {
  const mime = musicMime();
  if (!mime) return Promise.reject(new MusicError('no-recorder'));
  if (signal && signal.aborted) return Promise.reject(aborted());
  const Ctx = window.AudioContext || window.webkitAudioContext;
  const ac = new Ctx();
  let stream = null, timer = null, closed = false;
  const end = () => {
    if (closed) return;
    closed = true;
    clearInterval(timer);
    if (stream) stream.getTracks().forEach(tr => tr.stop());
    Promise.resolve().then(() => ac.close()).catch(() => { /* closed already */ });
  };
  return file.arrayBuffer().then(buf => new Promise((ok, no) => {
    ac.decodeAudioData(buf, ok, () => no(new MusicError('no-sound')));
  })).then(audio => new Promise((ok, no) => {
    if (signal && signal.aborted) { no(aborted()); return; }
    if (onLength) onLength(audio.duration);
    const dest = ac.createMediaStreamDestination(), src = ac.createBufferSource();
    src.buffer = audio; src.connect(dest);
    const cv = document.createElement('canvas'); cv.width = 128; cv.height = 72;
    const cx = cv.getContext('2d'); cx.fillStyle = '#000'; cx.fillRect(0, 0, 128, 72);
    const vs = cv.captureStream(5);
    stream = new MediaStream([vs.getVideoTracks()[0], dest.stream.getAudioTracks()[0]]);
    const chunks = [], rec = new MediaRecorder(stream, { mimeType: mime, audioBitsPerSecond: 192000, videoBitsPerSecond: 50000 });
    let t0 = 0, cancelled = false, stalled = false, last = -1, still = 0;
    const halt = () => { try { src.stop(); } catch { /* not started */ } if (rec.state !== 'inactive') rec.stop(); };
    rec.ondataavailable = e => { if (e.data && e.data.size) chunks.push(e.data); };
    rec.onerror = () => { end(); no(new MusicError('failed')); };
    rec.onstop = () => {
      end();
      if (cancelled) { no(aborted()); return; }
      if (stalled) { no(new MusicError('failed')); return; }
      new Blob(chunks).arrayBuffer().then(b => {
        try { ok(new Blob([mp4ProgressiveAll(new Uint8Array(b))], { type: 'video/mp4' })); } catch { no(new MusicError('failed')); }
      }).catch(() => no(new MusicError('failed')));
    };
    if (signal) signal.addEventListener('abort', () => { cancelled = true; halt(); }, { once: true });
    src.onended = () => { setTimeout(() => { if (rec.state !== 'inactive') rec.stop(); }, 150); };
    /* a context made without a click can start suspended: then the time would never move */
    if (ac.state === 'suspended' && ac.resume) ac.resume().catch(() => {});
    rec.start(1000);
    t0 = ac.currentTime;
    src.start();
    timer = setInterval(() => {
      cx.fillRect(0, 0, 128, 72);
      const now = ac.currentTime;
      if (now === last) { if (++still > STALL_TICKS && !stalled) { stalled = true; halt(); } } else { still = 0; last = now; }
      if (onStep) onStep(Math.min(1, (now - t0) / audio.duration), audio.duration);
    }, 200);
  })).catch(e => { end(); throw e; });
}

// ------------------------------------------------------------------ fragmented MP4 -> plain MP4
/* MP4 boxes of d between from and to: [{type, start, end, body}] */
function mp4Boxes(d, from, to) {
  const out = [];
  let at = from;
  while (at + 8 <= to) {
    let size = u32be(d, at), hdr = 8;
    if (size === 1) { size = u32be(d, at + 8) * 4294967296 + u32be(d, at + 12); hdr = 16; }
    else if (size === 0) size = to - at;
    if (size < hdr || at + size > to) break;
    out.push({ type: tagOf(d, at + 4), start: at, end: at + size, body: at + hdr });
    at += size;
  }
  return out;
}
function mp4Child(d, box, type) { return mp4Boxes(d, box.body, box.end).find(b => b.type === type) || null; }
function mp4Path(d, box, path) { for (let i = 0; box && i < path.length; i++) box = mp4Child(d, box, path[i]); return box; }
function mp4Box(type, parts) {
  const body = catBytes(parts.map(p => (p instanceof Uint8Array ? p : new Uint8Array(p))));
  return catBytes([new Uint8Array(be32(body.length + 8)), new Uint8Array([type.charCodeAt(0), type.charCodeAt(1), type.charCodeAt(2), type.charCodeAt(3)]), body]);
}

/** MediaRecorder's fragmented MP4 (moov without samples + moof/mdat pairs, a video and a sound track)
    -> a plain MP4 (ftyp, moov with the sample tables, one mdat). Anything else comes back unchanged. */
export function mp4ProgressiveAll(d) {
  const top = mp4Boxes(d, 0, d.length);
  const moov = top.find(b => b.type === 'moov'), moofs = top.filter(b => b.type === 'moof');
  if (!moov || !moofs.length) return d;
  const mvex = mp4Child(d, moov, 'mvex');
  let tracks = [];
  for (const trak of mp4Boxes(d, moov.body, moov.end)) {
    if (trak.type !== 'trak') continue;
    const hd = mp4Path(d, trak, ['mdia', 'hdlr']), kind = hd ? tagOf(d, hd.body + 8) : '';
    if (kind !== 'vide' && kind !== 'soun') continue;
    const tkhd = mp4Child(d, trak, 'tkhd'), mdia = mp4Child(d, trak, 'mdia');
    const mdhd = mp4Child(d, mdia, 'mdhd'), minf = mp4Child(d, mdia, 'minf');
    const t = { kind, hdlr: hd, tkhd, minf, mhd: mp4Child(d, minf, kind === 'vide' ? 'vmhd' : 'smhd'),
      dinf: mp4Child(d, minf, 'dinf'), stsd: mp4Path(d, minf, ['stbl', 'stsd']),
      id: u32be(d, tkhd.body + (d[tkhd.body] === 1 ? 20 : 12)),
      scale: u32be(d, mdhd.body + (d[mdhd.body] === 1 ? 20 : 12)), wh: d.slice(tkhd.end - 8, tkhd.end),
      sizes: [], durs: [], syncs: [], ctos: [], parts: [], allSync: true };
    const trex = mvex ? mp4Boxes(d, mvex.body, mvex.end).find(b => b.type === 'trex' && u32be(d, b.body + 4) === t.id) : null;
    t.tDur = trex ? u32be(d, trex.body + 12) : 0; t.tSize = trex ? u32be(d, trex.body + 16) : 0; t.tFlags = trex ? u32be(d, trex.body + 20) : 0;
    tracks.push(t);
  }
  if (!tracks.length) throw new Error('nothing in the recording');
  for (const moof of moofs) {
    for (const traf of mp4Boxes(d, moof.body, moof.end)) {
      if (traf.type !== 'traf') continue;
      const tfhd = mp4Child(d, traf, 'tfhd');
      if (!tfhd) continue;
      const tid = u32be(d, tfhd.body + 4), t = tracks.find(x => x.id === tid);
      if (!t) continue;
      const fl = d[tfhd.body + 1] << 16 | d[tfhd.body + 2] << 8 | d[tfhd.body + 3];
      let p = tfhd.body + 8, base = moof.start, dDur = t.tDur, dSize = t.tSize, dFlags = t.tFlags;
      if (fl & 1) { base = u32be(d, p) * 4294967296 + u32be(d, p + 4); p += 8; }
      if (fl & 2) p += 4;
      if (fl & 8) { dDur = u32be(d, p); p += 4; }
      if (fl & 0x10) { dSize = u32be(d, p); p += 4; }
      if (fl & 0x20) { dFlags = u32be(d, p); p += 4; }
      let next = base;
      for (const trun of mp4Boxes(d, traf.body, traf.end)) {
        if (trun.type !== 'trun') continue;
        const ver = d[trun.body], tf = d[trun.body + 1] << 16 | d[trun.body + 2] << 8 | d[trun.body + 3];
        const count = u32be(d, trun.body + 4);
        let q = trun.body + 8, first = null;
        if (tf & 1) { next = base + (u32be(d, q) | 0); q += 4; }
        if (tf & 4) { first = u32be(d, q); q += 4; }
        for (let i = 0; i < count; i++) {
          let du = dDur, sz = dSize, sf = i === 0 && first !== null ? first : dFlags, co = 0;
          if (tf & 0x100) { du = u32be(d, q); q += 4; }
          if (tf & 0x200) { sz = u32be(d, q); q += 4; }
          if (tf & 0x400) { sf = u32be(d, q); q += 4; }
          if (tf & 0x800) { co = ver ? u32be(d, q) | 0 : u32be(d, q); q += 4; }
          t.parts.push(d.subarray(next, next + sz));
          next += sz;
          t.sizes.push(sz); t.durs.push(du); t.ctos.push(co);
          if (!(sf & 0x10000)) t.syncs.push(t.sizes.length); else t.allSync = false;
        }
      }
    }
  }
  tracks = tracks.filter(t => t.sizes.length);
  if (!tracks.length) throw new Error('the recording is empty');
  const runs = list => {
    const out = [];
    for (const x of list) { if (out.length && out[out.length - 1][1] === x) out[out.length - 1][0]++; else out.push([1, x]); }
    return out;
  };
  const flat = rs => u32s(rs.flatMap(r => [r[0], r[1]]));
  const mat = [].concat(be32(0x10000), be32(0), be32(0), be32(0), be32(0x10000), be32(0), be32(0), be32(0), be32(0x40000000));
  const MS = 1000;
  let longest = 0;
  for (const t of tracks) {
    t.total = 0; for (const x of t.durs) t.total += x;
    t.ms = Math.round(t.total * MS / t.scale); longest = Math.max(longest, t.ms);
    t.data = catBytes(t.parts);
  }
  const build = offset => {
    let at = offset;
    const traks = tracks.map((t, ti) => {
      const n = t.sizes.length;
      const stbl = [d.slice(t.stsd.start, t.stsd.end), mp4Box('stts', [[0, 0, 0, 0], be32(runs(t.durs).length), flat(runs(t.durs))])];
      /* sound: every sample is a sync sample (no stss) */
      if (t.kind === 'vide' && !t.allSync) stbl.push(mp4Box('stss', [[0, 0, 0, 0], be32(t.syncs.length), u32s(t.syncs)]));
      if (t.ctos.some(x => x !== 0)) {
        const cr = runs(t.ctos), neg = t.ctos.some(x => x < 0);
        stbl.push(mp4Box('ctts', [[neg ? 1 : 0, 0, 0, 0], be32(cr.length), flat(cr)]));
      }
      stbl.push(mp4Box('stsc', [[0, 0, 0, 0], be32(1), be32(1), be32(n), be32(1)]),
        mp4Box('stsz', [[0, 0, 0, 0], be32(0), be32(n), u32s(t.sizes)]),
        mp4Box('stco', [[0, 0, 0, 0], be32(1), be32(at)]));
      at += t.data.length;
      const minfB = mp4Box('minf', [d.slice(t.mhd.start, t.mhd.end), d.slice(t.dinf.start, t.dinf.end), mp4Box('stbl', stbl)]);
      const mdhdB = mp4Box('mdhd', [[0, 0, 0, 0], be32(0), be32(0), be32(t.scale), be32(t.total), [0x55, 0xC4, 0, 0]]);
      const tkhdB = mp4Box('tkhd', [[0, 0, 0, 3], be32(0), be32(0), be32(ti + 1), be32(0), be32(t.ms), be32(0), be32(0),
        [0, 0, 0, 0, t.kind === 'soun' ? 1 : 0, 0, 0, 0], mat, t.kind === 'soun' ? [0, 0, 0, 0, 0, 0, 0, 0] : t.wh]);
      return mp4Box('trak', [tkhdB, mp4Box('mdia', [mdhdB, d.slice(t.hdlr.start, t.hdlr.end), minfB])]);
    });
    const mvhdB = mp4Box('mvhd', [[0, 0, 0, 0], be32(0), be32(0), be32(MS), be32(longest), be32(0x10000), [1, 0, 0, 0],
      be32(0), be32(0), mat, new Array(24).fill(0), be32(tracks.length + 1)]);
    return mp4Box('moov', [mvhdB, ...traks]);
  };
  const ftyp = mp4Box('ftyp', [[105, 115, 111, 109], be32(512), [105, 115, 111, 109, 105, 115, 111, 50, 97, 118, 99, 49, 109, 112, 52, 49]]);
  const size0 = build(0).length;
  const moovB = build(ftyp.length + size0 + 8);
  const data = catBytes(tracks.map(t => t.data));
  return catBytes([ftyp, moovB, new Uint8Array(be32(data.length + 8)), new Uint8Array([109, 100, 97, 116]), data]);
}

/** for tests: build MP4 boxes */
export const _test = { mp4Box, mp4Boxes, be32 };
