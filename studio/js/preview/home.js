/* The Home scene of the preview: a 1920x1080 stage with the background layers, the top bar, the game row and the texts.
   The DOM is built once; update(E, rt) only writes values that changed (css/html helpers in dom.js). */
import { W, H, num, bool, str, clamp, rgba, rgbFields, rowLayout, tabList, barIcons, barButtons, hubLayout, textShadow,
         footerItems, gradientStops, isVideoName } from './model.js';
import { el, css, show, html, esc } from './dom.js';
import { icon, hasIcon, iconAlias, padButton, systemIconId, avatar, battery, STORE_SVG, LIBRARY_SVG } from './icons.js';
import { cover, gameName } from './art.js';
import { parseSysIcons } from '../sysicons-model.js';
import { fontClass } from './fonts.js';
import { createParticles } from './particles.js';

const GALLERY_SVG = `<svg viewBox="0 0 100 100" width="100%" height="100%" preserveAspectRatio="xMidYMid slice"><rect width="100" height="100" fill="#222a38"/><rect x="26" y="32" width="48" height="36" rx="5" fill="none" stroke="#e8ecf4" stroke-width="4"/><circle cx="42" cy="46" r="5" fill="#e8ecf4"/><path d="M28 64l14-12 10 8 8-6 12 10" fill="none" stroke="#e8ecf4" stroke-width="4" stroke-linejoin="round"/></svg>`;

export function createHome(stage, opts = {}) {
  const root = el('pv-scene pv-home', stage);
  const L = {}; // layers / elements

  /* ---- background ---- */
  L.base = el('pv-l pv-base', root, 'div', 'background');
  L.baseArt = el('pv-l pv-baseart', L.base);
  L.wallBox = el('pv-l pv-wallbox', root, 'div', 'background');
  L.overlay = el('pv-l pv-overlay', root, 'img', 'background');
  L.dim = el('pv-l pv-dim', root);
  L.box3 = el('pv-l pv-box', root);
  L.box2 = el('pv-l pv-box', root);
  L.box1 = el('pv-l pv-box', root);
  L.topBg = el('pv-l pv-box', root, 'div', 'tabs');
  L.grad = el('pv-l pv-grad', root);
  L.vig = el('pv-l pv-vig', root);
  L.edges = el('pv-l pv-edges', root);
  L.canvas = el('pv-l pv-particles', root, 'canvas');
  const particles = createParticles(L.canvas, { reducedMotion: !!opts.reducedMotion });

  const ui = el('pv-ui', root);

  /* ---- top bar ---- */
  L.top = el('pv-l pv-top', ui);
  L.tabs = el('pv-tabs', L.top, 'div', 'tabs');
  L.icons = { search: el('pv-ico', L.top, 'div', 'icons'), settings: el('pv-ico', L.top, 'div', 'icons'), profile: el('pv-ico', L.top, 'div', 'icons') };
  L.btns = { padInfo: el('pv-ico', L.top, 'div', 'icons'), trophyBtn: el('pv-ico', L.top, 'div', 'icons'), powerBtn: el('pv-ico', L.top, 'div', 'icons') };
  L.clock = el('pv-clock', L.top, 'div', 'clock');
  L.ownClock = el('pv-ownclock', L.top, 'div', 'clock');
  L.user = el('pv-user', ui, 'div', 'userinfo');

  /* ---- row ---- */
  L.row = el('pv-l pv-row', ui);
  L.tiles = [];
  for (let i = 0; i < 24; i++) {
    const t = el('pv-tile', L.row, 'div', 'tiles');
    t.art = el('pv-tileart', t);
    L.tiles.push(t);
  }
  L.focus = el('pv-focusframe', ui, 'div', 'focus');
  L.focusRing = el('pv-focusring', L.focus);
  L.name = el('pv-name', ui, 'div', 'title');
  L.fake = el('pv-fake', ui, 'div', 'title');
  L.logo = el('pv-logo', ui, 'div', 'title');
  L.hubTitle = el('pv-hubtitle', ui, 'div', 'title');
  L.btn = el('pv-hubbtns', ui, 'div', 'buttons');
  L.hubTroph = el('pv-hubtroph', ui, 'div', 'trophies');

  /* ---- front texts ---- */
  L.playInfo = el('pv-playinfo', ui, 'div', 'trophies');
  L.fakeTroph = el('pv-faketroph', ui, 'div', 'trophies');
  L.footerBg = el('pv-box', ui, 'div', 'footer');
  L.footer = el('pv-footer', ui, 'div', 'footer');
  L.decos = [1, 2, 3, 4].map(() => el('pv-deco', ui, 'div', 'footer'));

  let lastWall = '', wallEl = null, lastOverlay = '';
  let focusName = gameName(0);

  /* ======================= background ======================= */
  function updBackground(E, rt) {
    const wallName = bool(E.wallpaperOn) ? str(E.wallpaper) : '';
    // stock backdrop: shell background colour / clean system background / the focused game's art, blurred
    const bgClean = bool(E.bgClean), shell = bool(E.shellBgOn);
    const mode = shell ? 'shell' : bgClean ? 'clean' : 'art';
    if (mode === 'shell') {
      const g = num(E.shellBgGlowIntensity, 1);
      css(L.base, { background: `radial-gradient(ellipse 1100px 760px at 6% 0%, ${rgba(E.shellBgGlow || '#2fd0e6', clamp(0.55 * g, 0, 1))}, transparent 72%), radial-gradient(ellipse 900px 600px at 100% 100%, ${rgba(E.shellBgGlow || '#2fd0e6', clamp(0.18 * g, 0, 1))}, transparent 70%), ${E.shellBgColor || '#06121f'}` });
      css(L.baseArt, { opacity: 0 });
    } else if (mode === 'clean') {
      css(L.base, { background: 'radial-gradient(ellipse 1100px 700px at 8% 0%, rgba(120,150,255,.45), rgba(40,60,160,.18) 45%, transparent 75%), linear-gradient(160deg,#141a3a,#05060f 70%)' });
      css(L.baseArt, { opacity: 0 });
    } else {
      css(L.base, { background: '#0b0e15' });
      css(L.baseArt, { backgroundImage: cover(0), opacity: wallName ? 0 : 0.55 });
    }
    // wallpaper image / video
    /* by URL, not name: it carries the asset version, so a new upload under the same name shows */
    const wallUrl = wallName ? rt.assetUrl('wallpapers', wallName) : '';
    if (wallUrl !== lastWall) {
      lastWall = wallUrl;
      if (wallEl) { wallEl.pause && wallEl.pause(); wallEl.remove(); wallEl = null; }
      if (wallName) {
        const url = wallUrl;
        if (isVideoName(wallName)) {
          wallEl = document.createElement('video');
          const still = !!(rt.reducedMotion || rt.hidden);
          wallEl.muted = true; wallEl.loop = true; wallEl.autoplay = !still; wallEl.playsInline = true; wallEl.setAttribute('muted', '');
          wallEl.preload = 'auto';
        } else wallEl = document.createElement('img');
        wallEl.className = 'pv-wall';
        wallEl.alt = '';
        wallEl.draggable = false;
        wallEl.onerror = () => { if (wallEl) wallEl.style.display = 'none'; };
        wallEl.src = url;
        L.wallBox.appendChild(wallEl);
        if (wallEl.play && !(rt.reducedMotion || rt.hidden)) wallEl.play().catch(() => {});
      }
    }
    if (wallEl) wallEl.style.objectFit = str(E.wallpaperVideoFit) === 'stretch' ? 'fill' : 'cover';
    if (wallEl && wallEl.tagName === 'VIDEO') {
      if (rt.reducedMotion || rt.hidden) { if (!wallEl.paused) wallEl.pause(); } else if (wallEl.paused) wallEl.play().catch(() => {});
    }
    // overlay picture
    const ov = bool(E.bgOverlayOn) && str(E.bgOverlay) && !isVideoName(E.bgOverlay) ? str(E.bgOverlay) : '';
    const ovUrl = ov ? rt.assetUrl('wallpapers', ov) : '';
    if (ovUrl !== lastOverlay) { lastOverlay = ovUrl; if (ov) L.overlay.src = ovUrl; }
    show(L.overlay, !!ov);
    css(L.overlay, { opacity: E.bgOverlayOpacity === '' || E.bgOverlayOpacity === undefined ? 1 : num(E.bgOverlayOpacity, 1) });
    // dim
    const dimA = clamp(num(E.bgDim), 0, 1);
    show(L.dim, dimA > 0);
    css(L.dim, { background: E.bgDimColor || E.bgColor || '#000', opacity: dimA });
    // free boxes + top bar background
    [['box3', L.box3], ['box2', L.box2], ['box1', L.box1], ['topBg', L.topBg, 'topBarBg']].forEach(([k, node, key]) => {
      const p = key || k;
      const on = bool(E[p + 'On']) && str(E[p]);
      show(node, !!on);
      if (on) css(node, { left: num(E[p + 'X']), top: num(E[p + 'Y']), width: num(E[p + 'Width']), height: num(E[p + 'Height']), borderRadius: num(E[p + 'Corners']), background: E[p], opacity: E[p + 'Opacity'] === '' ? 1 : num(E[p + 'Opacity'], 1) });
    });
    // bottom gradient
    const ga = clamp(num(E.bgGradient), 0, 1);
    show(L.grad, ga > 0);
    if (ga > 0) {
      const col = E.bgColor || '#000000';
      const stops = gradientStops(E).map(([t, a]) => `${rgba(col, a)} ${(t * 100).toFixed(1)}%`).join(',');
      css(L.grad, { height: clamp(num(E.bgGradientHeight, 600) || 600, 40, H), background: `linear-gradient(to bottom, transparent 0%, ${stops})` });
    }
    // vignette
    const vg = clamp(num(E.bgVignette), 0, 1);
    show(L.vig, vg > 0);
    if (vg > 0) {
      const sz = clamp(num(E.bgVignetteSize, 360) || 360, 40, 540);
      const dir = (d) => `linear-gradient(${d}, ${[0, 0.25, 0.5, 0.75, 1].map((t) => `rgba(0,0,0,${(vg * (1 - t) * (1 - t)).toFixed(3)}) ${(t * sz).toFixed(0)}px`).join(',')}, transparent ${sz}px)`;
      css(L.vig, { background: [dir('to bottom'), dir('to top'), dir('to right'), dir('to left')].join(',') });
    }
    // top / bottom edges
    const ed = clamp(num(E.bgEdges), 0, 1);
    show(L.edges, ed > 0);
    if (ed > 0) {
      const h = clamp(num(E.bgEdgesHeight, 260) || 260, 40, 540);
      css(L.edges, { background: `linear-gradient(to bottom, rgba(0,0,0,${ed}), transparent ${h}px), linear-gradient(to top, rgba(0,0,0,${ed}), transparent ${h}px)` });
    }
    particles.configure(E, (name) => rt.assetUrl('icons', name));
    particles.setPaused(!!(rt.reducedMotion || rt.hidden));
    css(L.canvas, { display: bool(E.particlesOn) ? 'block' : 'none' });
  }

  /* own pictures for system icons (sysIcons); sysSig: part of every signature of something that draws an icon */
  let sysMap = new Map(), sysSig = '';
  function readSysIcons(E, rt) {
    const v = str(E.sysIcons);
    sysMap = parseSysIcons(v);
    sysSig = v && v + rt.assetUrl('icons', '-');
  }
  const picture = (file, size, rt) => `<img alt="" src="${esc(rt.assetUrl('icons', file))}" style="flex:none;width:${size}px;height:${size}px;object-fit:contain;display:block">`;
  /** the picture that stands in for a system icon name or controller button; '' = the PS5's own */
  function ownIcon(name, size, rt) {
    const file = sysMap.get(systemIconId(name));
    return file ? picture(file, size, rt) : '';
  }

  /* ======================= top bar ======================= */
  function tabIconHtml(name, size, col, rt) {
    name = str(name).trim();
    const mine = ownIcon(name, size, rt);
    if (mine) return mine;
    if (/\.(png|jpe?g|webp)$/i.test(name)) return `<img alt="" src="${esc(rt.assetUrl('icons', name))}" style="width:${size}px;height:${size}px;object-fit:contain;display:block">`;
    if (iconAlias(name)) return icon(iconAlias(name), size, col, 3);
    return `<span style="display:inline-grid;place-items:center;width:${size}px;height:${size}px;font-size:11px;border:2px dashed ${esc(col)};border-radius:8px;overflow:hidden;line-height:1.1">${esc(name || '?')}</span>`;
  }

  function updTabs(E, rt) {
    const hidden = bool(E.hideTabs);
    show(L.tabs, !hidden, 'flex');
    if (hidden) return;
    const align = ['left', 'center', 'right'].includes(E.tabsAlign) ? E.tabsAlign : '';
    const fs = num(E.tabsFontSize) || 32;
    const col = E.tabsColor || '#ffffff';
    const sameWeight = bool(E.tabsSameWeight);
    const style = str(E.tabsFontStyle);
    const pillOn = bool(E.tabsPillOn), group = bool(E.tabsGroup);
    const tabs = tabList(E);
    const iconsOn = bool(E.tabsIconsOn);
    const isz = num(E.tabsIconSize, 48) || 48;
    const gsz = num(E.tabsGroupIconSize, 40) || 40;
    const gcol = E.tabsGroupIconColor || '#ffffff';
    const sig = JSON.stringify([tabs.map((t) => t.label + t.icon), rt.assetUrl('icons', '-'), iconsOn, isz, group, E.tabsGroupLeft, E.tabsGroupRight, gsz, gcol, pillOn, col, rt.texts, sysSig]);
    css(L.tabs, {
      left: 84 + num(E.tabsX), top: num(E.tabsY), height: 126, width: align ? num(E.tabsWidth, 1752) || 1752 : 'auto',
      justifyContent: { center: 'center', right: 'flex-end' }[align] || 'flex-start', fontSize: fs, color: col,
      '--tab-gap': num(E.tabsSpacing, 64) + 'px', '--tab-inop': num(E.tabsInactiveOpacity, 0.6),
      '--tab-w': style ? (/bold/.test(style) ? 700 : 400) : sameWeight ? 500 : 400,
      '--sel-w': style ? (/bold/.test(style) ? 700 : 400) : sameWeight ? 500 : 700,
      '--pill-px': num(E.tabsPillPadX, 24) + 'px', '--pill-py': num(E.tabsPillPadY, 6) + 'px',
      '--pill-bg': rgba(E.tabsPillColor || '#fff', E.tabsPillOpacity === '' ? 0.18 : num(E.tabsPillOpacity, 0.18)),
      '--pill-r': num(E.tabsPillCorners, 30) + 'px', '--pill-bw': num(E.tabsPillBorderWidth) + 'px', '--pill-bc': E.tabsPillBorderColor || '#fff',
      '--pill-tc': E.tabsPillTextColor || 'inherit',
      '--grp-h': (num(E.tabsGroupHeight, 72) || 72) + 'px', '--grp-pad': num(E.tabsGroupPadding, 16) + 'px', '--grp-r': num(E.tabsGroupCorners, 36) + 'px',
      '--grp-bg': bool(E.tabsGroupBgOn) ? rgba(E.tabsGroupBg || '#000', E.tabsGroupBgOpacity === '' ? 1 : num(E.tabsGroupBgOpacity, 0.5)) : 'transparent',
      '--grp-iop': E.tabsGroupIconOpacity === '' || E.tabsGroupIconOpacity === undefined ? 1 : num(E.tabsGroupIconOpacity, 1),
      '--grp-ig': num(E.tabsGroupIconGap, 16) + 'px'
    });
    css(L.tabs, { opacity: 1 });
    html(L.tabs, sig, () => {
      const items = tabs.map((t, i) => {
        const inner = iconsOn ? tabIconHtml(t.icon, isz, col, rt) : esc((rt.texts && rt.texts[t.id]) || t.label);
        const sel = t.id === 'game';
        return `<span class="pv-tab ${fontClass(style)}${sel ? ' sel' : ''}${sel && pillOn ? ' pill' : ''}">${inner}</span>`;
      }).join('');
      if (!group) return items;
      const side = (v, s) => (str(v).trim() ? `<span class="pv-gico pv-g${s}">${ownIcon(v, gsz, rt) || padButton(v, gsz, gcol)}</span>` : '');
      return `<span class="pv-tabgroup">${side(E.tabsGroupLeft, 'l')}${items}${side(E.tabsGroupRight, 'r')}</span>`;
    });
  }

  function updIcons(E, rt) {
    const col = E.iconsColor || '#ffffff';
    const base = num(E.iconSize);
    const icons = barIcons(E);
    ['search', 'settings', 'profile'].forEach((p) => {
      const g = icons[p], node = L.icons[p];
      show(node, !g.hidden, 'flex');
      if (g.hidden) return;
      const size = (base || (p === 'profile' ? 44 : 38)) * g.scale;
      css(node, { left: g.x, top: g.y, width: g.w, height: g.h });
      const name = p === 'profile' ? '' : str(E[p + 'Icon']);
      html(node, `${p}|${size}|${col}|${name}|${sysSig}`, () => (p === 'profile' ? avatar(Math.round(size))
        : ownIcon(name || p, Math.round(size), rt) || (/\.(png|jpe?g|webp)$/i.test(name) ? tabIconHtml(name, Math.round(size), col, rt) : icon(p, Math.round(size), col, 3.5))));
    });
    const btns = barButtons(E, icons);
    ['padInfo', 'trophyBtn', 'powerBtn'].forEach((id) => {
      const g = btns[id], node = L.btns[id];
      show(node, !!g, 'flex');
      if (!g) return;
      const sz = (num(E.iconSize) || 38) * (id === 'padInfo' ? 1 : g.scale);
      const colr = id === 'padInfo' && E.padInfoColor ? E.padInfoColor : col;
      const opA = num(E[id + 'Opacity'], 1);
      css(node, { left: g.x, top: g.y, width: g.w, height: g.h, opacity: opA });
      const mode = str(E.padInfoBattery) || 'both', fs = num(E.padInfoFontSize, 24) || 24;
      const low = '#ff5050';
      const sym = str(E[id + 'Icon']) || { padInfo: 'ps5_wireless_controller', trophyBtn: 'trophies', powerBtn: 'power' }[id];
      html(node, [id, sz, colr, mode, fs, sym, sysSig].join('|'), () => {
        const ic = ownIcon(sym, Math.round(sz), rt) || icon(id === 'padInfo' ? 'controller' : id === 'trophyBtn' ? 'trophy' : 'power', Math.round(sz), colr);
        if (id !== 'padInfo') return ic;
        const bc = colr || low;
        return ic + (mode !== 'text' && mode !== 'inside' ? battery(bc) : '') + (mode !== 'icon' && mode !== 'inside' ? `<span style="font-size:${fs}px;color:${esc(bc)};margin-left:6px">80%</span>` : '');
      });
    });
  }

  function updClock(E) {
    const own = bool(E.ownClock);
    const hide = bool(E.hideClock) || own;
    show(L.clock, !hide, 'flex');
    if (!hide) {
      css(L.clock, { left: 1736 + num(E.iconsX) + num(E.clockX), top: 38 + num(E.iconsY) + num(E.clockY), width: 100, height: 50, fontSize: num(E.clockFontSize) || 30, color: E.clockColor || '#fff' });
      L.clock.className = 'pv-clock ' + fontClass(E.clockFontStyle);
      html(L.clock, 'c', '17:42');
    }
    show(L.ownClock, own);
    if (own) {
      const p2 = (n) => String(n).padStart(2, '0');
      const h24 = E.ownClock24h !== false && E.ownClock24h !== 'false';
      const time = (h24 ? p2(17) : '5') + ':42' + (bool(E.ownClockSeconds) ? ':08' : '') + (h24 ? '' : ' PM');
      const align = /^(left|center|right)$/.test(E.ownClockAlign) ? E.ownClockAlign : 'right';
      css(L.ownClock, { left: num(E.ownClockX), top: num(E.ownClockY), width: num(E.ownClockWidth, 280) || 280, textAlign: align });
      L.ownClock.className = 'pv-ownclock';
      html(L.ownClock, ['oc', time, E.ownClockDate, E.ownClockDateFormat, E.ownClockFontSize, E.ownClockColor, E.ownClockDateFontSize, E.ownClockDateColor, E.ownClockDateGap, E.ownClockFontStyle].join('|'), () => {
        const date = bool(E.ownClockDate) ? `<div class="${fontClass('')}" style="margin-top:${num(E.ownClockDateGap)}px;font-size:${num(E.ownClockDateFontSize, 17) || 17}px;color:${esc(E.ownClockDateColor || '#ffffffb7')}">Thu 12 Nov</div>` : '';
        return `<div class="${fontClass(E.ownClockFontStyle)}" style="font-size:${num(E.ownClockFontSize, 31) || 31}px;color:${esc(E.ownClockColor || '#fff')}">${time}</div>${date}`;
      });
    }
  }

  function updUser(E) {
    const on = bool(E.user);
    show(L.user, on, 'flex');
    if (!on) return;
    const fs = num(E.userFontSize, 27) || 27;
    css(L.user, { left: num(E.userX), top: num(E.userY), width: num(E.userWidth, 400) || 400, fontSize: fs, color: E.userColor || '#fff', textShadow: textShadow(E, 'userShadow'),
      justifyContent: { center: 'center', right: 'flex-end' }[E.userAlign] || 'flex-start' });
    L.user.className = 'pv-user ' + fontClass('');
    html(L.user, [fs, bool(E.userDot), E.userDotColor].join('|'), () => (bool(E.userDot) ? `<span class="pv-dot" style="width:${Math.round(fs * 0.45)}px;height:${Math.round(fs * 0.45)}px;margin-right:${Math.round(fs * 0.4)}px;background:${esc(E.userDotColor || '#3ad04a')}"></span>` : '') + 'PlayerOne');
  }

  /* ======================= row ======================= */
  function updRow(E, rt) {
    const lay = rowLayout(E, 14);
    const corners = num(E.tileCorners, 16);
    const Wt = num(E.tileSize, 106) || 106, F = num(E.focusSize, 168) || 168;
    const shadowA = num(E.tileShadow) > 0 ? `${num(E.tileShadowX)}px ${num(E.tileShadowY, 8)}px ${num(E.tileShadow)}px ${rgba(E.tileShadowColor || '#000', E.tileShadowOpacity === '' ? 0.6 : num(E.tileShadowOpacity, 0.6))}` : 'none';
    const refl = clamp(num(E.tileReflection), 0, 1);
    const reflH = clamp(num(E.tileReflectionHeight, 0.5), 0.05, 1);
    const reflCss = refl > 0 ? `below ${num(E.tileReflectionGap, 4)}px linear-gradient(transparent ${Math.round((1 - reflH) * 100)}%, rgba(255,255,255,${refl}))` : 'none';
    const hideRow = bool(E.hideTiles);
    let used = 0;
    lay.tiles.forEach((t) => {
      if (used >= L.tiles.length) return;
      const node = L.tiles[used++];
      const focus = t.d === 0;
      show(node, true);
      const r = focus ? corners * F / Wt : corners;
      css(node, { left: t.x, top: t.y, width: t.w, height: t.h, borderRadius: Math.min(r, Math.min(t.w, t.h) / 2), opacity: t.opacity, boxShadow: shadowA, WebkitBoxReflect: reflCss, zIndex: focus ? 3 : 1 });
      node.dataset.t = focus ? 'focus' : 'tiles';
      const sig = t.kind + t.index;
      if (node._k !== sig) {
        node._k = sig;
        node.art.style.backgroundImage = '';
        node.art.innerHTML = t.kind === 'store' ? STORE_SVG : t.kind === 'library' ? LIBRARY_SVG : t.kind === 'gallery' ? GALLERY_SVG : '';
        if (t.kind === 'game') node.art.style.backgroundImage = cover(t.index);
      }
    });
    for (let i = used; i < L.tiles.length; i++) show(L.tiles[i], false);
    show(L.row, !hideRow);

    // focus frame: native line focusThickness/2 wide, focusGap from the tile, colour fields, glow
    const f = lay.focus;
    const hideF = bool(E.hideFocus) || hideRow;
    show(L.focus, !hideF);
    if (!hideF) {
      const E6 = num(E.focusThickness) || 6;
      const th = Math.max(2, E6 / 2), gap = num(E.focusGap), out = gap + th;
      const line = bool(E.focusLineColorOn) ? rgbFields(E, 'focusLine') : '#f2f4f8';
      const inten = clamp(num(E.focusIntensity, 1), 0, 3);
      const glowCol = bool(E.focusGlowColorOn) ? rgbFields(E, 'focusGlow') : bool(E.focusLineColorOn) ? rgbFields(E, 'focusLine', 'focusGlowAlpha') : 'rgba(255,255,255,0.35)';
      const glow = bool(E.hideGlow) ? 'none' : `0 0 ${Math.round(22 * Math.max(0.4, inten))}px ${glowCol}`;
      const rad = num(E.focusCorners) || (corners * F / Wt + out);
      const rainbow = bool(E.focusRainbow);
      css(L.focus, { left: f.x - out, top: f.y - out, width: f.w + 2 * out, height: f.h + 2 * out, borderRadius: rad, boxShadow: glow, zIndex: 4 });
      css(L.focusRing, { borderWidth: th, borderStyle: 'solid', borderColor: rainbow ? 'transparent' : line, borderRadius: rad, '--ring-w': th + 'px', '--ring-r': rad + 'px' });
      L.focusRing.classList.toggle('rainbow', rainbow);
      L.focusRing.classList.toggle('still', !!(rt.reducedMotion || !bool(E.focusAnimated)));
    }

    // tile name next to the focused tile
    const name = !hideRow && (!bool(E.hideTileName) || !bool(E.hidePS5Icon));
    show(L.name, name, 'flex');
    if (name) {
      const sc = num(E.tileNameScale, 1) || 1;
      const x = lay.base + F + lay.extra + 17 + num(E.tileNameX);
      const y = lay.rowTop + lay.tileH + 16 + num(E.tileNameY) + (lay.ratio > 1 ? Math.round(F * lay.ratio) - F : 0);
      css(L.name, { left: x, top: y, height: 34, fontSize: 28 * sc, color: E.tileNameColor || '#fff', textShadow: textShadow(E, '') });
      L.name.className = 'pv-name ' + fontClass(E.tileNameFontStyle);
      html(L.name, [E.hidePS5Icon, E.hideTileName, E.tileNameColor, focusName].join('|'), () => (bool(E.hidePS5Icon) ? '' : `<b class="pv-chip" style="background:${esc(E.tileNameColor || '#fff')}">PS5</b>`) + (bool(E.hideTileName) ? '' : esc(focusName)));
    }

    // titles
    const mode = str(E.titleMode).toLowerCase();
    const tm = /^(game|fake|none)$/.test(mode) ? mode : (bool(E.nameCopy) || bool(E.homeTitle)) ? 'fake' : bool(E.hideTitle) ? 'none' : 'game';
    const fakeOn = tm === 'fake' && !bool(E.hideTitle) && !(bool(E.logoOn) && bool(E.logoHidesTitle));
    show(L.fake, fakeOn, 'flex');
    if (fakeOn) {
      const fs = num(E.nameCopyFontSize, 72) || 72;
      const al = { center: 'center', right: 'flex-end' }[E.nameCopyAlign] || 'flex-start';
      css(L.fake, { left: num(E.fakeTitleX), top: num(E.fakeTitleY), width: num(E.nameCopyWidth, 1200) || 1200, fontSize: fs, color: E.nameCopyColor || '#fff', justifyContent: al, textShadow: textShadow(E, 'nameCopyShadow'), whiteSpace: bool(E.nameCopyWrap) ? 'normal' : 'nowrap' });
      L.fake.className = 'pv-fake ' + fontClass(E.nameCopyFontStyle);
      html(L.fake, [bool(E.nameCopyBgOn), E.nameCopyBg, E.nameCopyBgOpacity, E.nameCopyBgPadding, E.nameCopyBgPaddingV, E.nameCopyBgCorners, focusName].join('|'), () => {
        const t = esc(focusName);
        if (!bool(E.nameCopyBgOn)) return `<span>${t}</span>`;
        return `<span class="pv-fakebg" style="padding:${num(E.nameCopyBgPaddingV, 8)}px ${num(E.nameCopyBgPadding, 24)}px"><i style="border-radius:${num(E.nameCopyBgCorners, 16)}px;background:${esc(E.nameCopyBg || '#000')};opacity:${E.nameCopyBgOpacity === '' ? 1 : num(E.nameCopyBgOpacity, 0.5)}"></i><span>${t}</span></span>`;
      });
    }
    const hub = hubLayout(E, lay);
    const hubTitle = (tm === 'game') && !bool(E.hideTitle) && hub.titleY < H;
    show(L.hubTitle, hubTitle, 'flex');
    if (hubTitle) {
      const fs = num(E.titleFontSize) || 72;
      css(L.hubTitle, { left: hub.titleX, top: hub.titleY, height: 76, width: 1400, fontSize: fs, fontWeight: /bold/.test(str(E.titleFontStyle)) ? '' : 600, color: E.titleColor || '#fff', textShadow: textShadow(E, ''),
        justifyContent: { center: 'center', right: 'flex-end' }[E.titleAlign] || 'flex-start' });
      L.hubTitle.className = 'pv-hubtitle ' + fontClass(E.titleFontStyle);
      html(L.hubTitle, focusName, () => `<span>${esc(focusName)}</span>`);
    }
    const btns = !bool(E.hideButtons) && hub.buttonsY < H;
    show(L.btn, btns, 'flex');
    if (btns) {
      css(L.btn, { left: hub.buttonsX, top: hub.buttonsY });
      L.btn.style.setProperty('--btn-bg', E.buttonBgColor || 'rgba(255,255,255,.16)');
      L.btn.style.setProperty('--btn-fg', E.buttonTextColor || '#ffffff');
      html(L.btn, 'b' + bool(E.hideMore), () => `<span class="pv-play pv-fn" style="font-weight:600">Play Game</span>${bool(E.hideMore) ? '' : '<span class="pv-more">···</span>'}`);
    }
    const ht = !bool(E.hideTrophies) && hub.trophiesY < H - 60;
    show(L.hubTroph, ht, 'flex');
    if (ht) {
      css(L.hubTroph, { left: 132 + num(E.trophiesX), top: hub.trophiesY + num(E.trophiesY), borderRadius: num(E.trophiesCorners, 20) || 20, opacity: E.trophiesOpacity === '' || E.trophiesOpacity === undefined ? 1 : num(E.trophiesOpacity, 1) });
      html(L.hubTroph, 't', 'Trophies');
    }
    show(L.logo, bool(E.logoOn), 'flex');
    if (bool(E.logoOn)) {
      css(L.logo, { left: num(E.logoX), top: num(E.logoY), width: num(E.logoWidth, 640) || 640, height: num(E.logoHeight, 200) || 200,
        justifyContent: { center: 'center', right: 'flex-end' }[E.logoAlign] || 'flex-start', alignItems: { center: 'center', bottom: 'flex-end' }[E.logoVAlign] || 'flex-start',
        opacity: E.logoOpacity === '' || E.logoOpacity === undefined ? 1 : num(E.logoOpacity, 1) });
      html(L.logo, 'logo', `<svg viewBox="0 0 640 200" style="max-width:100%;max-height:100%;width:auto;height:100%;display:block" preserveAspectRatio="xMidYMid meet"><text x="0" y="96" font-family="Impact,Arial Black,sans-serif" font-size="104" letter-spacing="6" fill="#fff">AURORA</text><text x="4" y="176" font-family="Arial,sans-serif" font-weight="700" font-size="78" letter-spacing="22" fill="#ff7a59">DRIFT</text></svg>`);
    }
    return lay;
  }

  /* ======================= front texts ======================= */
  function updFront(E, rt) {
    // play info + fake trophies
    show(L.playInfo, bool(E.playInfoOn), 'flex');
    if (bool(E.playInfoOn)) {
      const fs = num(E.playInfoFontSize, 24) || 24;
      css(L.playInfo, { left: num(E.playInfoX), top: num(E.playInfoY), fontSize: fs, color: E.playInfoColor || '#fff' });
      html(L.playInfo, [fs, E.playInfoBg, E.playInfoBgOpacity, E.playInfoCorners].join('|'), () => `<i style="border-radius:${num(E.playInfoCorners, 16)}px;background:${esc(E.playInfoBg || '#000')};opacity:${num(E.playInfoBgOpacity, 0.45)}"></i><span style="padding:${Math.round(fs * 0.3)}px ${Math.round(fs * 0.6)}px">Last played yesterday</span>`);
    }
    show(L.fakeTroph, bool(E.fakeTrophies), 'block');
    if (bool(E.fakeTrophies)) {
      const sc = num(E.fakeTrophiesScale, 1) || 1, fs = num(E.fakeTrophiesFontSize, 27) || 27;
      css(L.fakeTroph, { left: num(E.fakeTrophiesX), top: num(E.fakeTrophiesY), fontSize: fs, color: E.fakeTrophiesColor || '#fff', transform: `scale(${sc})`, transformOrigin: '50% 50%' });
      html(L.fakeTroph, [fs, E.fakeTrophiesBg, E.fakeTrophiesBgOpacity, E.fakeTrophiesCorners, bool(E.fakeTrophiesProgress), E.fakeTrophiesBarColor, bool(E.fakeTrophiesTotals)].join('|'), () => {
        const dots = ['#cfe3ff', '#e8c35a', '#c0c4c8', '#c98a5a'].map((c, i) => `<span class="pv-tr"><span style="width:${fs * 1.0}px;height:${fs * 1.0}px;background:${c}"></span>${[0, 0, 0, 2][i]}${bool(E.fakeTrophiesTotals) ? '/' + [1, 4, 9, 30][i] : ''}</span>`).join('');
        const bar = bool(E.fakeTrophiesProgress) ? `<div class="pv-trbar"><b>1%</b><span><i style="background:${esc(E.fakeTrophiesBarColor || '#9fc6ff')}"></i></span></div>` : '';
        return `<i class="pv-trbg" style="border-radius:${num(E.fakeTrophiesCorners, 20)}px;background:${esc(E.fakeTrophiesBg || '#000')};opacity:${num(E.fakeTrophiesBgOpacity, 0.45)}"></i><div style="position:relative;padding:${fs * 0.7}px">${bar}<div style="display:flex;align-items:center;gap:${fs * 0.8}px">${dots}</div></div>`;
      });
    }
    // footer hints
    const fOn = bool(E.footer);
    show(L.footer, fOn, 'flex');
    show(L.footerBg, fOn && bool(E.footerBgOn));
    if (fOn) {
      const fs = num(E.footerFontSize) || 28, isz = num(E.footerIconSize, 40) || 40;
      const col = E.footerColor || '#fff', icol = E.footerIconColor || col;
      css(L.footer, { left: num(E.footerX), top: num(E.footerY), width: num(E.footerWidth, 1728) || 1728, height: Math.max(fs * 1.4, isz), fontSize: fs, color: col,
        opacity: E.footerOpacity === '' ? 1 : num(E.footerOpacity, 0.8), justifyContent: { center: 'center', right: 'flex-end' }[E.footerAlign] || 'flex-start', textShadow: textShadow(E, 'footerShadow') });
      const items = footerItems(E);
      html(L.footer, JSON.stringify([items, fs, isz, icol, E.footerSpacing, E.footerFontStyle, sysSig]), () => items.map((it, i) => `<span class="${fontClass(E.footerFontStyle)}" style="display:flex;align-items:center;gap:${Math.round(isz * 0.3)}px;margin-left:${i ? num(E.footerSpacing, 64) : 0}px">${ownIcon(it.icon, isz, rt) || padButton(it.icon, isz, icol)}${esc(rt.texts && rt.texts['footer' + it.label] || it.label)}</span>`).join(''));
      if (bool(E.footerBgOn)) css(L.footerBg, { left: num(E.footerBgX), top: num(E.footerBgY), width: num(E.footerBgWidth, 600), height: num(E.footerBgHeight, 80), borderRadius: num(E.footerBgCorners, 40), background: E.footerBg || '#000', opacity: E.footerBgOpacity === '' ? 1 : num(E.footerBgOpacity, 0.5) });
    }
    // decorations
    L.decos.forEach((node, i) => {
      const p = 'deco' + (i + 1), on = bool(E[p + 'On']);
      show(node, on, 'flex');
      if (!on) return;
      const sz = num(E[p + 'Size'], 40) || 40, col = E[p + 'Color'] || '#fff', name = str(E[p + 'Icon']);
      css(node, { left: num(E[p + 'X']), top: num(E[p + 'Y']), width: sz, height: sz, opacity: E[p + 'Opacity'] === '' ? 1 : num(E[p + 'Opacity'], 1) });
      html(node, [name, sz, col, rt.assetUrl('icons', name), sysSig].join('|'), () => ownIcon(name, sz, rt) || (/\.(png|jpe?g|webp)$/i.test(name) ? `<img alt="" src="${esc(rt.assetUrl('icons', name))}" style="width:100%;height:100%;object-fit:contain">` : hasIcon(name) ? icon(name, sz, col, 3) : padButton(name || 'ps', sz, col)));
    });
  }

  /* ======================= update ======================= */
  function update(E, rt) {
    focusName = gameName(0);
    readSysIcons(E, rt);
    updBackground(E, rt);
    css(L.top, { opacity: E.topBarOpacity === '' ? 1 : num(E.topBarOpacity, 1) });
    updTabs(E, rt);
    updIcons(E, rt);
    updClock(E);
    updUser(E);
    const lay = updRow(E, rt);
    updFront(E, rt);
    return lay;
  }

  return { root, L, update, particles, setPaused: (p) => particles.setPaused(p), destroy: () => particles.destroy() };
}
