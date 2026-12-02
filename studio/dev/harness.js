import { createPreview, TARGETS } from '../js/preview/index.js';
import { createParticles } from '../js/preview/particles.js';
import { PARTICLE_STYLES } from '../js/preview/particle-styles.js';

const $ = (id) => document.getElementById(id);
const out = $('out');
const log = (m) => { out.textContent += m + '\n'; };
const qs = new URLSearchParams(location.search);

let defaults = {}, samples = [], pv = null, cur = null, reduced = qs.get('reduced') === '1';

async function j(u) { return (await fetch(u)).json(); }

function mount() {
  if (pv) pv.destroy();
  pv = createPreview($('host'), {
    reducedMotion: reduced,
    onHover: (t) => { $('hover').textContent = t ? 'hover: ' + t : ''; },
    onSelect: (t) => { $('pin').value = t; pv.setHighlight(t); log('selected ' + t); }
  });
  apply();
}

function apply() {
  if (!cur) return;
  const ctx = { defaults, assetUrl: (kind, file) => `samples/${cur.name}/${kind}/${file}` };
  pv.setScene($('scene').value);
  pv.setCompare($('compare').checked);
  pv.setGuides({ safeArea: $('safe').checked, grid: $('grid').checked });
  pv.update(cur.settings, ctx);
}

async function pick(name) {
  const e = samples.find((s) => s.name === name) || samples[0];
  cur = await j(`samples/${e.name}.json`);
  $('refimg').src = e.ref ? '../assets/ref/' + e.ref : '';
  $('cap1').textContent = 'Studio preview — ' + e.name;
  $('cap2').textContent = e.ref ? 'Zhi\'s console screenshot — ' + e.ref : 'no reference screenshot';
  apply();
}

async function init() {
  defaults = await j('defaults.json');
  samples = await j('samples/index.json');
  samples.forEach((s) => { const o = document.createElement('option'); o.textContent = s.name; $('theme').appendChild(o); });
  TARGETS.forEach((t) => { const o = document.createElement('option'); o.textContent = t; $('pin').appendChild(o); });
  $('theme').onchange = () => pick($('theme').value);
  ['scene', 'compare', 'safe', 'grid'].forEach((id) => { $(id).onchange = apply; });
  $('pin').onchange = () => pv.setHighlight($('pin').value || null);
  $('ref').onchange = () => { $('refwrap').style.display = $('ref').checked ? '' : 'none'; $('main').classList.toggle('one', !$('ref').checked); pv.fit(); };
  $('blend').oninput = () => { $('refimg').style.opacity = 1; const v = $('blend').value / 100; blend(v); };
  $('reduce').onclick = () => { reduced = !reduced; $('reduce').textContent = 'Reduced motion: ' + (reduced ? 'on' : 'off'); mount(); };
  $('perf').onclick = perf;
  const want = qs.get('theme');
  if (want) $('theme').value = want;
  if (qs.get('scene')) $('scene').value = qs.get('scene');
  if (qs.get('compare') === '1') $('compare').checked = true;
  mount();
  await pick($('theme').value);
  if (qs.get('ref') === '0') { $('ref').checked = false; $('ref').onchange(); }
  window.__pv = { get pv() { return pv; }, get cur() { return cur; }, defaults, perf, apply, fps };
}

/* overlay the screenshot on the preview with a blend (0 = side by side only) */
function blend(v) {
  const host = $('host');
  let ov = host.querySelector('.ov');
  if (!ov) { ov = document.createElement('img'); ov.className = 'ov'; ov.style.cssText = 'position:absolute;inset:0;width:100%;height:100%;object-fit:contain;pointer-events:none;z-index:30'; ov.src = $('refimg').src; host.appendChild(ov); }
  ov.src = $('refimg').src;
  ov.style.opacity = v;
}

async function perf() {
  const ctx = { defaults, assetUrl: (kind, file) => `samples/${cur.name}/${kind}/${file}` };
  const base = Object.assign({}, cur.settings);
  const times = [], js = [];
  for (let i = 0; i < 200; i++) {
    const s = Object.assign({}, base, { tileSize: 100 + (i % 120), focusSize: 180 + (i % 150), tileCorners: i % 60, rowOffsetY: (i * 3) % 300 });
    const t0 = performance.now();
    pv.update(s, ctx);
    const t1 = performance.now();
    void $('host').offsetHeight; // forces style + layout, so the number includes what the browser does with the writes
    times.push(performance.now() - t0); js.push(t1 - t0);
    if (i % 20 === 19) await new Promise((r) => requestAnimationFrame(r));
  }
  times.sort((a, b) => a - b);
  const sum = times.reduce((a, b) => a + b, 0);
  const jsMean = js.reduce((a, b) => a + b, 0) / 200;
  const msg = `update() x200 on ${cur.name}: JS only ${jsMean.toFixed(2)} ms mean; with style+layout: mean ${(sum / 200).toFixed(2)} ms, median ${times[100].toFixed(2)} ms, p95 ${times[190].toFixed(2)} ms, max ${times[199].toFixed(2)} ms`;
  log(msg);
  pv.update(cur.settings, ctx);
  return msg;
}

init().catch((e) => { log('ERROR ' + e.message); console.error(e); });

/* frames per second over `ms` (requestAnimationFrame) while the page is visible */
function fps(ms = 2000) {
  return new Promise((res) => {
    let n = 0; const t0 = performance.now();
    const tick = (t) => { n++; if (t - t0 < ms) requestAnimationFrame(tick); else res(+(n * 1000 / (t - t0)).toFixed(1)); };
    requestAnimationFrame(tick);
  });
}

/* main-thread cost of one particle frame (120 particles, every style): the browser pane throttles requestAnimationFrame,
   so this measures the drawing work itself instead of the frame rate */
async function particleCost() {
  const c = document.createElement('canvas');
  const p = createParticles(c, { reducedMotion: true });
  const res = {};
  for (const style of Object.keys(PARTICLE_STYLES)) {
    p.configure({ particlesOn: true, particlesStyle: style, particlesCount: 120, particlesSpeed: 1, particlesScale: 1, particlesOpacity: 0.7 }, null);
    await new Promise((r) => setTimeout(r, 120)); // textures
    const t0 = performance.now();
    for (let i = 0; i < 120; i++) p.step(1 / 60);
    res[style] = +((performance.now() - t0) / 120).toFixed(3);
  }
  p.destroy();
  const worst = Object.entries(res).sort((a, b) => b[1] - a[1])[0];
  const msg = `particle frame (120 sprites): worst ${worst[0]} ${worst[1]} ms; mean ${(Object.values(res).reduce((a, b) => a + b, 0) / Object.keys(res).length).toFixed(3)} ms over ${Object.keys(res).length} styles`;
  log(msg);
  return { msg, res };
}
window.__particleCost = particleCost;
