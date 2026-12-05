/* The other preview scenes: game page ('hub'), Settings and Trophies. Simple but themed with the hub / sys* / button / panel fields. */
import { W, H, num, bool, str, clamp, rgba, textShadow, isVideoName } from './model.js';
import { el, css, show, html, esc } from './dom.js';
import { icon, padButton, avatar } from './icons.js';
import { gameName } from './art.js';
import { fontClass } from './fonts.js';

/* ---------------- game page ---------------- */
export function createHub(stage) {
  const root = el('pv-scene pv-hub', stage);
  const shade = el('pv-l', root);
  shade.style.background = 'linear-gradient(to right, rgba(0,0,0,.65), rgba(0,0,0,.05) 70%), linear-gradient(to top, rgba(0,0,0,.75), transparent 55%)';
  const title = el('pv-hubtitle', root, 'div', 'title');
  const meta = el('pv-name', root, 'div', 'title');
  const btns = el('pv-hubbtns', root, 'div', 'buttons');
  const trophy = el('pv-hubtroph', root, 'div', 'trophies');
  const friends = el('pv-hubtroph', root, 'div', 'trophies');

  function update(E) {
    const mode = str(E.titleMode).toLowerCase();
    const tm = /^(game|fake|none)$/.test(mode) ? mode : 'game';
    const top = Math.max(60, 689 + num(E.titleY)), left = 172 + num(E.titleX);
    const fs = num(E.titleFontSize) || 84;
    show(title, tm !== 'none' && !bool(E.hideTitle), 'flex');
    css(title, { left, top, width: 1300, height: fs * 1.2, fontSize: fs, fontWeight: /bold/.test(str(E.titleFontStyle)) ? '' : 600, color: E.titleColor || '#fff', textShadow: textShadow(E, ''),
      justifyContent: { center: 'center', right: 'flex-end' }[E.titleAlign] || 'flex-start' });
    title.className = 'pv-hubtitle ' + fontClass(E.titleFontStyle);
    html(title, gameName(0), () => `<span>${esc(gameName(0))}</span>`);
    css(meta, { left, top: top - 46, height: 34, fontSize: 24, color: 'rgba(255,255,255,.8)' });
    html(meta, 'm', '<b class="pv-chip" style="background:#fff">PS5</b>Adventure · 12 h played');
    show(btns, !bool(E.hideButtons), 'flex');
    css(btns, { left: 172, top: 845 });
    btns.style.setProperty('--btn-bg', E.buttonBgFocusColor || '#ffffff');
    btns.style.setProperty('--btn-fg', E.buttonTextFocusColor || '#000000');
    const more = bool(E.hideMore) ? '' : '<span class="pv-more" style="background:' + esc(E.buttonBgColor || 'rgba(255,255,255,.16)') + ';color:' + esc(E.buttonTextColor || '#fff') + '">···</span>';
    html(btns, [bool(E.hideMore), E.buttonBgColor, E.buttonTextColor].join('|'), () => `<span class="pv-play pv-fn" style="font-weight:600">Play Game</span>${more}`);
    const by = 845;
    show(trophy, !bool(E.hideTrophies), 'flex');
    css(trophy, { left: 760 + num(E.trophiesX), top: by + num(E.trophiesY), borderRadius: num(E.trophiesCorners, 20) || 20, opacity: E.trophiesOpacity === '' || E.trophiesOpacity === undefined ? 1 : num(E.trophiesOpacity, 1) });
    html(trophy, 't', 'Trophies');
    show(friends, !bool(E.hideFriends), 'flex');
    css(friends, { left: 760 + 560, top: by, borderRadius: 20 });
    html(friends, 'f', 'Friends who play');
  }
  return { root, update };
}

/* ---------------- Settings / Trophies ---------------- */
function sysBackground(root, E, rt, state) {
  // own picture / video behind the system apps; 'use the wallpaper' keeps the Home's background layers
  let bg = state.bg;
  if (!bg) { bg = state.bg = el('pv-l', null, 'div', 'background'); root.insertBefore(bg, root.firstChild); bg.style.pointerEvents = 'auto'; }
  const useWall = bool(E.sysBgWallpaper);
  const file = bool(E.sysBgOn) && !useWall ? str(E.sysBg) : '';
  show(bg, !(bool(E.sysBgOn) && useWall));
  if (file !== state.file) {
    state.file = file;
    if (state.media) { state.media.remove(); state.media = null; }
    if (file) {
      const url = rt.assetUrl('wallpapers', file);
      const m = document.createElement(isVideoName(file) ? 'video' : 'img');
      if (m.tagName === 'VIDEO') { m.muted = true; m.loop = true; m.autoplay = true; m.playsInline = true; m.play && m.play().catch(() => {}); }
      m.className = 'pv-wall';
      m.src = url;
      bg.appendChild(m);
      state.media = m;
    }
  }
  const shell = bool(E.shellBgOn);
  css(bg, { background: file ? '#000' : shell ? `radial-gradient(ellipse 1100px 760px at 6% 0%, ${rgba(E.shellBgGlow || '#2fd0e6', 0.5)}, transparent 72%), ${E.shellBgColor || '#06121f'}` : 'radial-gradient(ellipse 1300px 800px at 10% 0%, #1f2a4a, #0a0d16 62%)' });
}

export function createSettings(stage) {
  const root = el('pv-scene pv-set', stage);
  const st = {};
  const side = el('pv-side', root, 'div', 'background');
  const title = el('', root, 'div', 'title');
  const rows = [];
  for (let i = 0; i < 7; i++) rows.push(el('pv-row-item', root, 'div', 'tiles'));
  const avatarEl = el('', root, 'div', 'userinfo');
  const ITEMS = [['Users and Accounts', 'profile'], ['Accessibility', 'user'], ['Screen and Video', 'screen'], ['Sound', 'sound'], ['Network', 'net'], ['Saved Data and Game/App Settings', 'save'], ['System', 'settings']];
  const SIDE = ['Settings', 'Trophies', 'Users', 'Network'];

  function update(E, rt) {
    sysBackground(root, E, rt, st);
    const dim = E.sysTextDimColor || 'rgba(255,255,255,.62)', icol = E.sysIconColor || '#ffffff';
    css(side, { background: rgba(E.sysSideColor || '#fff', num(E.sysSideOpacity)), borderRadius: num(E.sysSideCorners) });
    html(side, [E.sysSideTextColor, E.sysSideTextDimColor, E.sysTabCorners].join('|'), () => SIDE.map((s, i) => `<div style="padding:14px 22px;margin-bottom:10px;font-size:34px;border-radius:${num(E.sysTabCorners, 16)}px;color:${i === 0 ? esc(E.sysSideTextColor || '#fff') : esc(E.sysSideTextDimColor || 'rgba(255,255,255,.6)')};${i === 0 ? 'background:rgba(255,255,255,.14)' : ''}">${s}</div>`).join(''));
    css(title, { position: 'absolute', left: 600 + num(E.sysListX), top: 54 + num(E.sysListY), fontSize: 52, color: E.sysTitleColor || '#fff' });
    html(title, 't', 'Settings');
    const gap = num(E.sysRowGap), h = 96, left = 600 + num(E.sysListX), top = 170 + num(E.sysListY), width = 1180;
    const ra = E.sysRowOpacity === '' ? 0 : num(E.sysRowOpacity);
    const bw = num(E.sysRowBorderWidth);
    rows.forEach((r, i) => {
      css(r, { left, top: top + i * (h + gap), width, height: h, borderRadius: num(E.sysRowCorners, 24), background: rgba(E.sysRowColor || '#fff', ra) || 'transparent',
        border: bw > 0 ? `${bw}px solid ${E.sysRowBorderColor || '#fff'}` : 'none', color: '#fff', fontSize: 30, outline: i === 0 ? '3px solid rgba(255,255,255,.75)' : 'none', outlineOffset: 3 });
      const [label, ic] = ITEMS[i];
      const sw = i === 2 || i === 5;
      html(r, [i, icol, dim, E.sysSwitchOnColor, E.sysSwitchOffColor, E.sysSwitchThumbColor, E.sysSwitchThumbOffColor, E.sysSwitchCorners, E.sysSwitchKnobCorners, E.sysTextDimColor].join('|'), () =>
        `<span style="display:inline-grid;place-items:center;width:52px;height:52px">${icon(i % 2 ? 'game_list' : 'settings', 44, icol, 3)}</span><span>${label}</span><span style="margin-left:auto;color:${esc(dim)};font-size:26px;${sw ? 'display:none' : ''}">›</span>` +
        (sw ? `<span class="pv-switch" style="background:${esc(i === 2 ? (E.sysSwitchOnColor || '#2d8cff') : (E.sysSwitchOffColor || 'rgba(255,255,255,.28)'))};border-radius:${E.sysSwitchCorners === '' ? 22 : num(E.sysSwitchCorners, 22)}px"><i style="${i === 2 ? 'right:4px' : 'left:4px'};background:${esc((i === 2 ? E.sysSwitchThumbColor : E.sysSwitchThumbOffColor) || '#fff')};border-radius:${E.sysSwitchKnobCorners === '' ? 50 : num(E.sysSwitchKnobCorners, 50)}${E.sysSwitchKnobCorners === '' ? '%' : 'px'}"></i></span>` : ''));
    });
    css(avatarEl, { position: 'absolute', left: 80, top: 56 });
    html(avatarEl, 'a', avatar(72));
  }
  return { root, update };
}

export function createTrophies(stage) {
  const root = el('pv-scene pv-trophy', stage);
  const st = {};
  const head = el('', root, 'div', 'title');
  const rows = [];
  for (let i = 0; i < 6; i++) rows.push(el('pv-row-item', root, 'div', 'trophies'));
  const NAMES = [['First Steps', 'Finish the tutorial', '#c98a5a'], ['Collector', 'Find 25 hidden items', '#c0c4c8'], ['Speed Demon', 'Win a race under 90 s', '#e8c35a'],
    ['Untouchable', 'Beat a boss without damage', '#cfe3ff'], ['Explorer', 'Visit every region', '#c0c4c8'], ['Legend', 'Reach level 50', '#e8c35a']];

  function update(E, rt) {
    sysBackground(root, E, rt, st);
    const dim = E.sysTextDimColor || 'rgba(255,255,255,.62)';
    css(head, { position: 'absolute', left: 160, top: 60, fontSize: 52, color: E.sysTitleColor || '#fff' });
    html(head, 't', 'Trophies · Aurora Drift');
    const gap = num(E.sysTrophyGap), h = 128, top = 190;
    const ta = E.sysTrophyOpacity === '' ? 0 : num(E.sysTrophyOpacity);
    const bw = num(E.sysTrophyBorderWidth);
    rows.forEach((r, i) => {
      css(r, { left: 160, top: top + i * (h + gap), width: 1600, height: h, borderRadius: num(E.sysTrophyCorners, 16), background: rgba(E.sysTrophyColor || '#fff', ta) || 'transparent',
        border: bw > 0 ? `${bw}px solid ${E.sysTrophyBorderColor || '#fff'}` : 'none', color: '#fff', fontSize: 30, outline: i === 0 ? '3px solid rgba(255,255,255,.75)' : 'none', outlineOffset: 3 });
      const [t, d, c] = NAMES[i];
      html(r, [i, dim, c].join('|'), () => `<span style="flex:none;width:76px;height:76px;border-radius:12px;background:linear-gradient(135deg,${c},#2a3040);display:grid;place-items:center">${icon('trophy', 48, '#10131c', 3)}</span><span style="display:flex;flex-direction:column;gap:6px"><b style="font-weight:600">${esc(t)}</b><span style="font-size:24px;color:${esc(dim)}">${esc(d)}</span></span><span style="margin-left:auto;font-size:24px;color:${esc(dim)}">${[12, 8, 3, 1, 8, 0][i]}%</span>`);
    });
  }
  return { root, update };
}
