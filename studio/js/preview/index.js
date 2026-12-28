/* PS5 Theme Studio — live preview of the PS5 Home with a theme's settings applied.
   Part of the Studio (by strongt1me). The theme engine and the field semantics are ZhiThemes by Zhi (GPL-3.0).

   PUBLIC API
   ----------
   import { createPreview } from './preview/index.js';
   const pv = createPreview(hostElement, options);

   options (all optional)
     onSelect(targetId)      the user clicked an element in the preview
     onHover(targetId|null)  the pointer entered / left an element
     labels                  { targetId: 'Tiles', ... } text of the hover label (default: the id)
     texts                   { game: 'Games', media: 'Media', recent: ..., fav: ..., never: ..., footerStart: 'Start',
                               footerOptions: 'Options', footerHome: 'Home' } what the PS5 prints in the console's language
     reducedMotion           pause particles, videos and the rainbow frame (default: prefers-reduced-motion)

   target ids (what onSelect / onHover / setHighlight use):
     background particles tabs icons clock tiles focus title buttons trophies userinfo footer

   controller
     update(settings, ctx)   settings = ONLY the keys the user changed ({ tileSize: 150 }); effective value =
                             settings[k] ?? ctx.defaults[k]. Cheap: call it on every slider tick (measured in the harness).
       ctx = { defaults: {key: stock value ...}  // required, the stock values of every field
               assetUrl(kind, file) -> url       // kind: 'wallpapers' | 'icons' | 'fonts'
               hasAsset(kind, file) -> bool      // optional: finds the bold / italic file next to the system font
             }
     setScene('home' | 'hub' | 'settings' | 'trophies')
     setCompare(bool)        show the stock PS5 look (the overrides are ignored) without losing scene / selection state
     setGuides({ safeArea, grid })   5 % title-safe frame and an 8 px grid (64 px major lines)
     setHighlight(targetId|null)     pin an outline + label on a target from outside (e.g. while an inspector section is open)
     fit()                   re-fit to the host (done automatically with a ResizeObserver)
     lastUpdateMs            duration of the last update() call
     destroy()
   toCanvas() is not provided: it cannot be done cheaply and reliably with plain DOM.

   Layout formulas follow the engine (app/theme.js); the games, cover art, avatar and clock are generated demo content. */
import { effective, num } from './model.js';
import { el, css, show } from './dom.js';
import { createHome } from './home.js';
import { createHub, createSettings, createTrophies } from './scenes.js';
import { createFonts } from './fonts.js';

const TARGETS = ['background', 'particles', 'tabs', 'icons', 'clock', 'tiles', 'focus', 'title', 'buttons', 'trophies', 'userinfo', 'footer'];

export function createPreview(host, options = {}) {
  const reduce = options.reducedMotion !== undefined ? !!options.reducedMotion
    : !!(window.matchMedia && matchMedia('(prefers-reduced-motion: reduce)').matches);
  const root = el('pv-root' + (reduce ? ' pv-reduced' : ''), host);
  const viewport = el('pv-viewport', root);
  const stage = el('pv-stage', viewport);
  const fonts = createFonts(root);
  const home = createHome(stage, { reducedMotion: reduce });
  const scenes = { home };
  const guides = el('pv-guides', viewport);
  const gSafe = el('safe', guides), gGrid = el('grid', guides);
  show(guides, false);
  const hl = el('pv-hl', root); const hlLabel = el('', hl, 'b');
  const badge = el('pv-compare', root);
  badge.textContent = (options.labels && options.labels.__stock) || 'Stock PS5';

  const S = { scene: 'home', compare: false, settings: {}, ctx: null, hover: null, pinned: null, hidden: document.hidden, scale: 1, ox: 0, oy: 0, guides: {} };
  let ms = 0, raf = 0, destroyed = false;

  /* ---------- scaling ---------- */
  function fit() {
    const w = host.clientWidth || 1, h = host.clientHeight || 1;
    const s = Math.min(w / 1920, h / 1080);
    S.scale = s;
    S.ox = Math.round((w - 1920 * s) / 2);
    S.oy = Math.round((h - 1080 * s) / 2);
    viewport.style.transform = `translate(${S.ox}px,${S.oy}px) scale(${s})`;
    placeHighlight();
  }
  const ro = typeof ResizeObserver !== 'undefined' ? new ResizeObserver(fit) : null;
  if (ro) ro.observe(host);
  fit();

  /* ---------- scenes ---------- */
  function scene(name) {
    if (!scenes[name]) scenes[name] = name === 'hub' ? createHub(stage) : name === 'settings' ? createSettings(stage) : createTrophies(stage);
    return scenes[name];
  }

  /* ---------- update ---------- */
  function render() {
    if (!S.ctx) return;
    const t0 = performance.now();
    const ctx = S.ctx;
    const E = effective(S.compare ? {} : S.settings, ctx.defaults || {});
    const rt = { assetUrl: ctx.assetUrl || ((k, f) => f), texts: options.texts || null, reducedMotion: reduce, hidden: S.hidden };
    fonts.update(E, rt.assetUrl, ctx.hasAsset);
    home.update(E, rt);
    home.root.querySelectorAll(':scope > .pv-ui').forEach((u) => { u.hidden = S.scene !== 'home'; });
    Object.keys(scenes).forEach((n) => { if (n !== 'home') scenes[n].root.hidden = n !== S.scene; });
    if (S.scene !== 'home') scene(S.scene).update(E, rt);
    ms = performance.now() - t0;
    schedulePlace();
  }

  function schedulePlace() {
    if ((S.hover || S.pinned) && !raf) raf = requestAnimationFrame(() => { raf = 0; placeHighlight(); });
  }

  /* ---------- highlight / selection ---------- */
  function currentRoot() { return scenes[S.scene].root; }

  function rectOf(id) {
    const rr = root.getBoundingClientRect();
    if (id === 'background' || id === 'particles') return { left: S.ox, top: S.oy, right: S.ox + 1920 * S.scale, bottom: S.oy + 1080 * S.scale };
    let u = null;
    currentRoot().parentElement.querySelectorAll(`[data-t="${id}"]`).forEach((n) => {
      if (!n.offsetWidth && !n.offsetHeight) return;
      if (n.closest('[hidden]') || n.closest('.pv-scene') !== currentRoot()) return;
      const r = n.getBoundingClientRect();
      if (!r.width || !r.height) return;
      const x1 = r.left - rr.left, y1 = r.top - rr.top, x2 = r.right - rr.left, y2 = r.bottom - rr.top;
      u = u ? { left: Math.min(u.left, x1), top: Math.min(u.top, y1), right: Math.max(u.right, x2), bottom: Math.max(u.bottom, y2) } : { left: x1, top: y1, right: x2, bottom: y2 };
    });
    return u;
  }

  function placeHighlight() {
    const id = S.hover || S.pinned;
    if (!id) { hl.style.display = 'none'; return; }
    const r = rectOf(id);
    if (!r) { hl.style.display = 'none'; return; }
    const x1 = Math.max(0, r.left), y1 = Math.max(0, r.top);
    const x2 = Math.min(root.clientWidth, r.right), y2 = Math.min(root.clientHeight, r.bottom);
    hl.style.display = 'block';
    hl.style.left = x1 - 2 + 'px'; hl.style.top = y1 - 2 + 'px';
    hl.style.width = Math.max(8, x2 - x1) + 4 + 'px'; hl.style.height = Math.max(8, y2 - y1) + 4 + 'px';
    hl.classList.toggle('pinned', !S.hover && !!S.pinned);
    hl.classList.toggle('low', y1 < 40);
    hlLabel.textContent = (options.labels && options.labels[id]) || id;
  }

  function targetAt(e) {
    const x = e.clientX - root.getBoundingClientRect().left, y = e.clientY - root.getBoundingClientRect().top;
    if (x < S.ox || y < S.oy || x > S.ox + 1920 * S.scale || y > S.oy + 1080 * S.scale) return null;
    const n = e.target.closest ? e.target.closest('[data-t]') : null;
    return n && root.contains(n) ? n.dataset.t : 'background';
  }

  function onMove(e) {
    const t = targetAt(e);
    if (t === S.hover) return;
    S.hover = t;
    placeHighlight();
    if (options.onHover) options.onHover(t);
  }
  function onLeave() {
    if (S.hover === null) return;
    S.hover = null;
    placeHighlight();
    if (options.onHover) options.onHover(null);
  }
  function onClick(e) {
    const t = targetAt(e);
    if (t && options.onSelect) options.onSelect(t);
  }
  root.addEventListener('pointermove', onMove);
  root.addEventListener('pointerleave', onLeave);
  root.addEventListener('click', onClick);
  root.addEventListener('dragstart', (e) => e.preventDefault());

  function onVisibility() { S.hidden = document.hidden; render(); }
  document.addEventListener('visibilitychange', onVisibility);
  const io = typeof IntersectionObserver !== 'undefined' ? new IntersectionObserver((en) => {
    const hidden = document.hidden || !en[en.length - 1].isIntersecting;
    if (hidden !== S.hidden) { S.hidden = hidden; render(); }
  }) : null;
  if (io) io.observe(host);

  /* ---------- controller ---------- */
  const controller = {
    update(settings, ctx) { S.settings = settings || {}; if (ctx) S.ctx = ctx; render(); },
    setScene(name) { if (!['home', 'hub', 'settings', 'trophies'].includes(name) || name === S.scene) return; S.scene = name; scene(name); render(); },
    setCompare(on) { S.compare = !!on; badge.style.display = S.compare ? 'block' : 'none'; render(); },
    setGuides(g) {
      S.guides = g || {};
      show(guides, !!(S.guides.safeArea || S.guides.grid));
      show(gSafe, !!S.guides.safeArea);
      show(gGrid, !!S.guides.grid);
    },
    setHighlight(id) { S.pinned = id && TARGETS.includes(id) ? id : null; placeHighlight(); },
    fit,
    get lastUpdateMs() { return ms; },
    get scene() { return S.scene; },
    get compare() { return S.compare; },
    destroy() {
      if (destroyed) return;
      destroyed = true;
      document.removeEventListener('visibilitychange', onVisibility);
      if (ro) ro.disconnect();
      if (io) io.disconnect();
      if (raf) cancelAnimationFrame(raf);
      home.destroy();
      fonts.destroy();
      root.remove();
    }
  };
  return controller;
}

export { TARGETS };
