/* Canvas particle layer: plays the 23 built-in styles (ZhiThemes / AniketosHEN presets) and the plain dots / own picture.
   Motion maths follow app/theme.js (particleMake / Particles); the console animates native views, this draws sprites. */
import { PARTICLE_STYLES, PARTICLE_LAYER, PARTICLE_COLOURED } from './particle-styles.js';
import { W, H, num, str, clamp } from './model.js';

const D2R = Math.PI / 180;
const TEX_BASE = new URL('../../assets/particles/', import.meta.url).href;

function mulberry(seed) {
  let s = seed;
  return () => { s = (s * 16807) % 2147483647; return (s - 1) / 2147483646; };
}

function hueShift(hex, deg) {
  deg = ((Math.round(deg) % 360) + 360) % 360;
  if (!deg) return hex;
  const n = parseInt(hex.slice(1), 16), r = ((n >> 16) & 255) / 255, g = ((n >> 8) & 255) / 255, b = (n & 255) / 255;
  const hi = Math.max(r, g, b), lo = Math.min(r, g, b), c = hi - lo;
  let h = 0, s = hi > 0 ? c / hi : 0;
  if (s < 0.12) { h = deg; s = 0.45; }
  else {
    h = hi === r ? 60 * (((g - b) / c + 6) % 6) : hi === g ? 60 * ((b - r) / c + 2) : 60 * ((r - g) / c + 4);
    h = (h + deg) % 360;
  }
  const cc = hi * s, x = cc * (1 - Math.abs(((h / 60) % 2) - 1)), m = hi - cc;
  const o = [[cc, x, 0], [x, cc, 0], [0, cc, x], [0, x, cc], [x, 0, cc], [cc, 0, x]][Math.floor(h / 60) % 6];
  return '#' + o.map((v) => Math.round((v + m) * 255).toString(16).padStart(2, '0')).join('');
}

function spot(L, size, rnd) {
  const out = size * 0.5;
  switch (L.a) {
    case 1: return [W * rnd(), -out];
    case 2: return [W * rnd(), H + out];
    case 3: return [-out, H * rnd()];
    case 4: return [W + out, H * rnd()];
    case 5: return [W * (L.x0 + (L.x1 - L.x0) * rnd()), H * (L.y0 + (L.y1 - L.y0) * rnd())];
    default: return [W * rnd(), H * rnd()];
  }
}

export function createParticles(canvas, { reducedMotion = false } = {}) {
  const ctx2 = canvas.getContext('2d');
  canvas.width = W; canvas.height = H;
  const images = new Map();     // texture name or url -> {img, ok}
  const sprites = new Map();    // "tex|tint" -> canvas
  let sig = '', list = [], mode = 'off', bright = 1, raf = 0, last = 0, paused = reducedMotion, running = false;
  let dot = { color: '#fff', peak: 0.7, img: null };
  let imageResolver = null;

  function texture(name, url) {
    const key = url || name;
    let e = images.get(key);
    if (!e) {
      const img = new Image();
      e = { img, ok: false };
      img.onload = () => { e.ok = true; if (paused) draw(0); };
      img.onerror = () => { e.ok = false; };
      img.src = url || TEX_BASE + name + '.png';
      images.set(key, e);
    }
    return e;
  }

  function sprite(tex, tint) {
    const e = texture(tex);
    if (!e.ok) return null;
    if (!tint) return e.img;
    const key = tex + '|' + tint;
    let c = sprites.get(key);
    if (!c) {
      c = document.createElement('canvas');
      c.width = e.img.naturalWidth || 64; c.height = e.img.naturalHeight || 64;
      const g = c.getContext('2d');
      g.drawImage(e.img, 0, 0);
      g.globalCompositeOperation = 'source-in';
      g.fillStyle = tint;
      g.fillRect(0, 0, c.width, c.height);
      sprites.set(key, c);
    }
    return c;
  }

  function makeStyled(layers, count, speed, scale, hue, rnd) {
    const full = layers.map((l) => Object.assign({}, PARTICLE_LAYER, l));
    const out = [];
    for (let i = 0; full.length && i < count; i++) {
      const at = (i + 0.5) / Math.max(count, 1);
      let tot = 0, k = full.length - 1;
      for (let j = 0; j < full.length; j++) { tot += full[j].sh; if (at < tot) { k = j; break; } }
      const L = full[k];
      const tex = L.t[Math.min(L.t.length - 1, Math.floor(rnd() * L.t.length))];
      const col = L.c && L.c.length ? L.c[Math.min(L.c.length - 1, Math.floor(rnd() * L.c.length))] : '#ffffff';
      const depth = Math.pow(rnd(), Math.max(L.dp, 0.1)), pace = 0.45 + 0.55 * depth;
      const size = Math.max(2, (L.s0 + (L.s1 - L.s0) * depth) * scale);
      const peak = L.o0 + (L.o1 - L.o0) * depth;
      const head = (L.d + (rnd() * 2 - 1) * L.sp) * D2R;
      const sp = (L.v0 + (L.v1 - L.v0) * rnd()) * pace;
      const p = {
        L, tex, size, peak, vx: Math.cos(head) * sp, vy: Math.sin(head) * sp, gx: L.gx * pace, gy: L.gy * pace,
        px: -Math.sin(head), py: Math.cos(head), sph: rnd() * 2 * Math.PI, sw: 2 * Math.PI * L.sf * (0.7 + 0.6 * rnd()), samp: L.sw * pace,
        tph: rnd() * 2 * Math.PI, tw: 2 * Math.PI * L.tf * (0.6 + 0.8 * rnd()),
        turns: !!(L.r0 || L.r1), turn: 0, spin: 0, life: L.l0 + (L.l1 - L.l0) * rnd(),
        tint: PARTICLE_COLOURED.test(tex) || (col === '#ffffff' && !hue) ? null : hueShift(col, hue)
      };
      p.turn = p.turns ? rnd() * 360 : 0;
      p.spin = (L.r0 + (L.r1 - L.r0) * rnd()) * (rnd() < 0.5 ? -1 : 1);
      p.spawn = rnd;
      p.at = spot(L, size, rnd);
      // the life ends early once it has left the screen
      p.end = p.life;
      const margin = size + 4;
      for (let s = 1; s <= 60; s++) {
        const t = p.life * s / 60, q = pos(p, t), x = p.at[0] + q[0], y = p.at[1] + q[1];
        if (x < -margin || x > W + margin || y < -margin || y > H + margin) { p.end = t; break; }
      }
      p.end = Math.max(0.2, p.end);
      p.age = rnd() * p.end;           // the screen starts full
      p.speed = speed;
      out.push(p);
    }
    return out;
  }

  function pos(p, t) {
    const s = p.sw > 0 && p.samp ? (p.samp / p.sw) * (Math.cos(p.sph) - Math.cos(p.sph + p.sw * t)) : 0;
    return [p.vx * t + 0.5 * p.gx * t * t + p.px * s, p.vy * t + 0.5 * p.gy * t * t + p.py * s];
  }

  function makeDots(count, size, speed, rnd) {
    const out = [];
    for (let i = 0; i < count; i++) {
      const depth = 0.35 + 0.65 * rnd();
      const x = W * (0.5 + (rnd() - 0.5) * 1.1);
      out.push({
        dots: true, depth, x, drift: (x - 960) * 0.25 * rnd(), sway: 10 + 30 * rnd(), start: H - 260 * rnd(), rise: 500 + 600 * depth,
        size: Math.max(1, size * depth), dur: (9 + 9 * rnd()) / (0.6 + 0.6 * depth), u: rnd(), speed
      });
    }
    return out;
  }

  /** (re)build the particles when what they are made from changes */
  function configure(E, resolveIcon) {
    imageResolver = resolveIcon;
    const on = E.particlesOn === true || E.particlesOn === 'true';
    const style = str(E.particlesStyle);
    const count = clamp(Math.round(num(E.particlesCount, 40)) || 40, 1, 120);
    const speed = num(E.particlesSpeed, 1) > 0 ? num(E.particlesSpeed, 1) : 1;
    const scale = clamp(num(E.particlesScale, 1) > 0 ? num(E.particlesScale, 1) : 1, 0.25, 3);
    const hue = num(E.particlesHue);
    const next = [on, style, count, speed, scale, hue, E.particlesColor, E.particlesOpacity, E.particlesImage, E.particlesSize].join('|');
    // opacity only changes the brightness factor: no rebuild needed
    const op = E.particlesOpacity === undefined || E.particlesOpacity === '' ? 0.7 : clamp(num(E.particlesOpacity, 0.7), 0, 1);
    bright = style ? op / 0.7 : 1;
    dot.peak = op;
    dot.color = str(E.particlesColor) || '#ffffff';
    const imgName = str(E.particlesImage);
    dot.img = imgName && resolveIcon ? texture('', resolveIcon(imgName)) : null;
    if (next === sig) return;
    sig = next;
    if (!on) { list = []; mode = 'off'; clear(); stop(); return; }
    const rnd = mulberry(style ? 11 : 7);
    if (style && PARTICLE_STYLES[style]) { mode = 'styled'; list = makeStyled(PARTICLE_STYLES[style], count, speed, scale, hue, rnd); }
    else { mode = 'dots'; list = makeDots(count, num(E.particlesSize, 6) || 6, speed, rnd); }
    start();
    if (paused) draw(0);
  }

  function clear() { ctx2.clearRect(0, 0, W, H); }

  function drawStyled(p, dt) {
    p.age += dt * p.speed;
    if (p.age >= p.end) {
      p.age = 0;
      p.at = spot(p.L, p.size, p.spawn);
    }
    const t = p.age, q = pos(p, t);
    const x = p.at[0] + q[0], y = p.at[1] + q[1];
    const { fi, fo, tw } = p.L;
    const fade = Math.max(0, Math.min(fi > 0 ? t / fi : 1, fo > 0 ? (p.life - t) / fo : 1, 1));
    const dip = tw * (0.5 + 0.5 * Math.sin(p.tph + p.tw * t));
    const a = Math.min(1, p.peak * fade * (1 - dip) * bright);
    if (a < 0.01) return;
    const sp = sprite(p.tex, p.tint);
    if (!sp) return;
    ctx2.globalAlpha = a;
    const turning = p.turns || p.L.rk || p.L.al;
    if (turning) {
      let ang = p.L.al ? Math.atan2(p.vy + p.gy * t, p.vx + p.gx * t) / D2R : p.turn + p.spin * t;
      if (p.L.rk) ang += p.L.rk * Math.sin(p.sph + p.sw * t);
      ctx2.save();
      ctx2.translate(x, y);
      ctx2.rotate(ang * D2R);
      ctx2.drawImage(sp, -p.size / 2, -p.size / 2, p.size, p.size);
      ctx2.restore();
    } else ctx2.drawImage(sp, x - p.size / 2, y - p.size / 2, p.size, p.size);
  }

  function drawDot(p, dt) {
    p.u = (p.u + (dt * p.speed) / p.dur) % 1;
    const u = p.u;
    const x = p.x + (u < 0.25 ? (p.drift * 0.25 + p.sway) * (u / 0.25)
      : u < 0.5 ? (p.drift * 0.25 + p.sway) + (p.drift * 0.5 - (p.drift * 0.25 + p.sway)) * ((u - 0.25) / 0.25)
      : u < 0.75 ? p.drift * 0.5 + (p.drift * 0.75 - p.sway - p.drift * 0.5) * ((u - 0.5) / 0.25)
      : p.drift * 0.75 - p.sway + (p.drift - (p.drift * 0.75 - p.sway)) * ((u - 0.75) / 0.25));
    const y = p.start - p.rise * u;
    const pk = dot.peak * p.depth;
    const a = u < 0.15 ? pk * (u / 0.15) : u < 0.75 ? pk + (pk * 0.8 - pk) * ((u - 0.15) / 0.6) : pk * 0.8 * (1 - (u - 0.75) / 0.25);
    if (a < 0.01) return;
    ctx2.globalAlpha = a;
    if (dot.img && dot.img.ok) ctx2.drawImage(dot.img.img, x - p.size / 2, y - p.size / 2, p.size, p.size);
    else {
      ctx2.fillStyle = dot.color;
      ctx2.beginPath();
      ctx2.arc(x, y, p.size / 2, 0, Math.PI * 2);
      ctx2.fill();
    }
  }

  function draw(dt) {
    clear();
    if (mode === 'styled') for (let i = 0; i < list.length; i++) drawStyled(list[i], dt);
    else if (mode === 'dots') for (let i = 0; i < list.length; i++) drawDot(list[i], dt);
    ctx2.globalAlpha = 1;
  }

  function frame(now) {
    raf = 0;
    if (!running || paused) return;
    const dt = Math.min(0.1, (now - last) / 1000 || 0);
    last = now;
    draw(dt);
    raf = requestAnimationFrame(frame);
  }

  function start() {
    running = true;
    if (!raf && !paused) { last = performance.now(); raf = requestAnimationFrame(frame); }
  }
  function stop() { running = false; if (raf) cancelAnimationFrame(raf); raf = 0; }

  return {
    configure,
    setPaused(p) {
      paused = !!p;
      if (paused) { if (raf) cancelAnimationFrame(raf); raf = 0; draw(0); }
      else if (running) start();
    },
    isActive: () => mode !== 'off',
    /** draw one frame of dt seconds (used by tests / the harness) */
    step: (dt) => draw(dt),
    destroy() { stop(); clear(); list = []; }
  };
}
