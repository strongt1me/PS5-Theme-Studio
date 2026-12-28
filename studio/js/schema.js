// The curated "simple" editor: categories -> groups -> controls. Anything not listed here stays reachable in Advanced.
// A control is { key, ...overrides } (kind is inferred from the field), a colour group { group }, a note, or { kind:'custom', build }.
// target = the preview element that gets highlighted / selected for the group (see preview/index.js target ids).

import { t } from './i18n.js';

/** particle style preview glyph: a few dots whose colour/shape hints at the style */
const PARTICLE_HUES = {
  '': '#9aa6c8', snowfall: '#ffffff', sakura: '#ffb7d0', autumn_leaves: '#e38a3a', fireflies: '#e8ff7a', rain: '#7fb6ff', bokeh: '#ffd27a',
  golden_dust: '#f2c14e', embers: '#ff7a3a', aurora: '#5be6b4', magic_sparkles: '#c79bff', starfield: '#ffffff', meteor_shower: '#bcd6ff',
  warp: '#8fb6ff', nebula: '#b57bff', digital_rain: '#41ff8a', ps_symbols: '#8fb6ff', confetti: '#ff7ab8', bubbles: '#8fd8ff', hearts: '#ff5f8a',
  neon_wave: '#ff6bd6', xmas_lights: '#ffd35a', xmas_eve: '#cfe6ff', xmas_ornaments: '#ff6b6b',
};
export function particleGlyph(value) {
  const c = PARTICLE_HUES[value] || '#9aa6c8';
  const el = document.createElement('span');
  el.title = value;
  el.className = 'ph';
  el.style.cssText = `display:block;width:56px;height:34px;border-radius:8px;position:relative;background:linear-gradient(135deg,#0b1328,#1a1650);overflow:hidden`;
  for (let i = 0; i < 9; i++) {
    const d = document.createElement('i');
    const s = 2 + ((i * 7) % 4);
    d.style.cssText = `position:absolute;left:${(i * 37) % 92 + 3}%;top:${(i * 53) % 82 + 6}%;width:${s}px;height:${s}px;border-radius:50%;background:${c};opacity:${0.45 + (i % 3) * 0.2};box-shadow:0 0 5px ${c}`;
    el.append(d);
  }
  return el;
}

export function shapeGlyph(kind) {
  const el = document.createElement('span');
  el.className = 'ph';
  const base = 'display:block;width:56px;height:34px;position:relative';
  const tile = (l, w, hgt, on) => `<i style="position:absolute;left:${l}px;top:${(34 - hgt) / 2}px;width:${w}px;height:${hgt}px;border-radius:4px;background:${on ? 'var(--accent)' : 'var(--bg-4)'}"></i>`;
  el.style.cssText = base;
  el.innerHTML = kind === 'steam' ? tile(2, 10, 15, false) + tile(15, 28, 26, true) + tile(46, 8, 15, false)
    : kind === 'vertical' ? tile(2, 10, 20, false) + tile(15, 16, 28, true) + tile(34, 10, 20, false) + tile(46, 8, 20, false)
    : tile(2, 11, 11, false) + tile(16, 20, 20, true) + tile(40, 11, 11, false);
  return el;
}

const S = (key, o) => ({ key, ...(o || {}) });

export const CATEGORIES = [
  {
    id: 'style', icon: 'sparkles', target: null,
    groups: [
      { id: 'presets', custom: 'presets', open: true },
      { id: 'accent', open: true, target: 'focus', controls: [{ kind: 'custom', macro: 'accent' }] },
      { id: 'rounding', open: true, target: 'tiles', controls: [{ kind: 'custom', macro: 'rounding' }] },
    ],
  },
  {
    id: 'background', icon: 'image', target: 'background',
    groups: [
      { id: 'wallpaper', open: true, target: 'background', controls: [
        S('wallpaper', { enableKey: 'wallpaperOn', labelKey: 'ctl.wallpaper', noteKey: 'ctl.wallpaper.note' }),
        S('wallpaperVideoFit', { requires: 'wallpaperOn' }),
      ] },
      { id: 'fade', open: true, target: 'background', controls: [
        S('bgDim', { labelKey: 'ctl.bgDim' }), S('bgGradient', { labelKey: 'ctl.bgGradient' }), S('bgGradientHeight', { requires: { key: 'bgGradient', gt: 0 } }),
        S('bgVignette'), S('bgColor', { labelKey: 'ctl.bgColor' }),
      ] },
      { id: 'overlay', target: 'background', controls: [
        S('bgOverlay', { enableKey: 'bgOverlayOn', labelKey: 'ctl.overlay' }), S('bgOverlayOpacity', { requires: 'bgOverlayOn' }),
      ] },
      { id: 'particles', target: 'particles', controls: [
        S('particlesOn', { labelKey: 'ctl.particlesOn' }),
        S('particlesStyle', { kind: 'optgrid', glyph: particleGlyph, requires: 'particlesOn' }),
        S('particlesCount', { requires: 'particlesOn' }), S('particlesSpeed', { requires: 'particlesOn' }), S('particlesScale', { requires: 'particlesOn' }),
        S('particlesHue', { requires: 'particlesOn' }), S('particlesOpacity', { requires: 'particlesOn' }),
      ] },
    ],
  },
  {
    id: 'tiles', icon: 'tiles', target: 'tiles',
    groups: [
      { id: 'shape', open: true, target: 'tiles', controls: [
        S('tileVertical', { kind: 'segmented', labelKey: 'ctl.tileShape', optionLabel: o => t(o.value === 'true' ? 'opt.cover' : 'opt.square') }),
        S('tileSize', { labelKey: 'ctl.tileSize' }), S('focusSize', { labelKey: 'ctl.focusSize' }),
        S('focusShape', { kind: 'optgrid', glyph: shapeGlyph, labelKey: 'ctl.focusShape' }),
        S('tileCorners', { labelKey: 'ctl.tileCorners' }), S('rowTileGap', { labelKey: 'ctl.tileGap' }),
      ] },
      { id: 'count', open: true, target: 'tiles', controls: [
        { kind: 'note', textKey: 'grp.count.note' },
        S('rowMaxGames', { labelKey: 'ctl.rowMaxGames' }),
        S('rowMaxMedia', { labelKey: 'ctl.rowMaxMedia', badge: 'experimental' }),
        S('tileAnimOn', { labelKey: 'ctl.tileAnimOn' }),
      ] },
      { id: 'focus', open: true, target: 'focus', controls: [
        S('hideFocus', { labelKey: 'ctl.hideFocus' }),
        { group: 'focusLine', labelKey: 'ctl.focusLine' }, { group: 'focusGlow', labelKey: 'ctl.focusGlow' },
        S('focusThickness', { labelKey: 'ctl.focusThickness', requires: '!hideFocus' }), S('focusGap', { requires: '!hideFocus' }), S('focusCorners', { labelKey: 'ctl.focusCorners', requires: '!hideFocus' }),
        S('focusAnimated', { requires: '!hideFocus' }), S('focusRainbow', { requires: '!hideFocus' }),
      ] },
      { id: 'position', target: 'tiles', controls: [
        S('rowOffsetY', { labelKey: 'ctl.rowY' }), S('rowX', { labelKey: 'ctl.rowX' }), S('rowGapBefore'), S('rowGapAfter'), S('focusX'), S('focusY'),
      ] },
      { id: 'shadow', target: 'tiles', controls: [
        S('tileShadow', { labelKey: 'ctl.tileShadow' }), S('tileShadowOpacity'), S('tileReflection', { labelKey: 'ctl.tileReflection' }), S('tileEdgeFade'),
      ] },
      { id: 'motion', target: 'tiles', controls: [
        S('rowSpeed'), S('rowBounce'), S('rowBounceStrength', { requires: 'rowBounce' }), S('rowFastRepeat'),
      ] },
    ],
  },
  {
    id: 'topbar', icon: 'topbar', target: 'tabs',
    groups: [
      { id: 'tabs', open: true, target: 'tabs', controls: [
        S('tabsAlign', { kind: 'segmented' }), S('tabsFontSize'), S('tabsColor'), S('tabsSpacing'), S('tabsInactiveOpacity'),
        S('tabsIconsOn'), S('tabsPillOn', { labelKey: 'ctl.tabsPill' }), S('tabsPillColor', { requires: 'tabsPillOn' }),
        S('tabsPillOpacity', { requires: 'tabsPillOn' }), S('tabsPillCorners', { requires: 'tabsPillOn' }), S('tabsX'), S('tabsY'),
      ] },
      { id: 'quick', open: true, target: 'tabs', controls: [
        { kind: 'note', textKey: 'grp.quick.note' },
        S('tabRecentOn', { labelKey: 'ctl.tabRecent' }), S('tabRecentMax', { labelKey: 'ctl.tabRecentMax', requires: 'tabRecentOn' }),
        S('tabFavOn', { labelKey: 'ctl.tabFav' }), S('tabFavFirst', { requires: 'tabFavOn' }), S('tabNeverOn', { labelKey: 'ctl.tabNever' }),
      ] },
      { id: 'icons', target: 'icons', controls: [
        S('iconSize'), S('hideIconLabels'), S('powerBtnOn'), S('trophyBtnOn'), S('padInfoOn'), S('iconsX'), S('iconsY'),
      ] },
      { id: 'clock', target: 'clock', controls: [
        S('hideClock'), S('clockFontSize'), S('clockColor'), S('ownClock', { labelKey: 'ctl.ownClock' }), S('ownClock24h', { requires: 'ownClock' }),
        S('ownClockSeconds', { requires: 'ownClock' }), S('ownClockDate', { requires: 'ownClock' }),
      ] },
      { id: 'barbg', target: 'tabs', controls: [
        S('topBarBgOn', { labelKey: 'ctl.topBarBg' }), S('topBarBg', { requires: 'topBarBgOn' }), S('topBarBgOpacity', { requires: 'topBarBgOn' }), S('topBarBgCorners', { requires: 'topBarBgOn' }),
      ] },
    ],
  },
  {
    id: 'sysicons', icon: 'shapes', target: 'icons',
    groups: [
      { id: 'sysicons', open: true, target: 'icons', controls: [{ kind: 'custom', macro: 'sysicons', key: 'sysIcons', labelKey: 'cat.sysicons' }] },
    ],
  },
  {
    id: 'text', icon: 'type', target: 'title',
    groups: [
      { id: 'font', open: true, target: 'title', controls: [S('systemFont', { labelKey: 'ctl.systemFont' }), S('fontStyle')] },
      { id: 'title', open: true, target: 'title', controls: [
        S('titleMode', { kind: 'segmented', labelKey: 'ctl.titleMode' }),
        S('nameCopyFontSize', { labelKey: 'ctl.titleSize' }), S('nameCopyColor', { labelKey: 'ctl.titleColor' }), S('nameCopyAlign'),
        S('fakeTitleX'), S('fakeTitleY'), S('nameCopyBgOn', { labelKey: 'ctl.titleBg' }), S('nameCopyBg', { requires: 'nameCopyBgOn' }), S('nameCopyBgOpacity', { requires: 'nameCopyBgOn' }),
      ] },
      { id: 'hubtitle', target: 'title', controls: [S('titleFontSize'), S('titleColor')] },
      { id: 'textshadow', target: 'title', controls: [S('textShadow'), S('textShadowColor'), S('textShadowOpacity')] },
    ],
  },
  {
    id: 'effects', icon: 'bolt', target: 'focus',
    groups: [
      { id: 'glow', open: true, target: 'title', controls: [S('animTitleGlow'), S('animTitleGlowColor', { requires: 'animTitleGlow' }), S('animTitleGlowSec', { requires: 'animTitleGlow' })] },
      { id: 'anims', open: true, target: 'tiles', controls: [S('animationSpeed'), S('animTabs'), S('animNames'), S('animToast'), S('animButtons')] },
      { id: 'shell', target: 'background', controls: [S('shellBgOn'), S('shellBgColor', { requires: 'shellBgOn' }), S('shellBgGlow', { requires: 'shellBgOn' }), S('shellBgRainbow', { requires: 'shellBgOn' })] },
    ],
  },
  {
    id: 'sound', icon: 'music', target: null,
    groups: [
      { id: 'music', open: true, target: null, controls: [
        S('homeMusic', { enableKey: 'homeMusicOn', labelKey: 'ctl.homeMusic', noteKey: 'ctl.homeMusic.note' }),
        S('homeMusicGames', { labelKey: 'ctl.homeMusicGames', requires: 'homeMusicOn' }),
        S('homeMusicVolume', { labelKey: 'ctl.homeMusicVolume', requires: 'homeMusicOn' }),
      ] },
      { id: 'videosound', open: true, target: 'background', controls: [
        S('wallpaperVideoSound', { labelKey: 'ctl.wallpaperVideoSound', noteKey: 'ctl.wallpaperVideoSound.note' }),
        S('sysBgVideoSound', { labelKey: 'ctl.sysBgVideoSound' }),
        S('foldersNoSound', { labelKey: 'ctl.foldersNoSound' }),
      ] },
    ],
  },
  {
    id: 'screens', icon: 'layers', target: null,
    groups: [
      { id: 'sys', open: true, target: null, controls: [
        S('sysBg', { enableKey: 'sysBgOn', labelKey: 'ctl.sysBg' }), S('sysBgWallpaper', { requires: 'sysBgOn' }),
        S('sysRowColor'), S('sysRowOpacity'), S('sysRowCorners'), S('sysRowGap'), S('sysSideColor'), S('sysSideOpacity'),
        S('sysSwitchOnColor'), S('sysTitleColor'),
      ] },
      { id: 'menu', target: null, controls: [S('menuBgColor'), S('menuBgOpacity'), S('menuCorners'), S('menuItemCorners')] },
      { id: 'syscolors', target: 'buttons', controls: [S('buttonBgColor'), S('buttonBgFocusColor'), S('buttonTextColor'), S('buttonTextFocusColor'), S('downloadBarColor'), S('downloadBarBgColor')] },
      { id: 'panels', target: null, controls: [S('panelTintOn'), S('panelTintColor', { requires: 'panelTintOn' }), S('panelTintStrength', { requires: 'panelTintOn' }), S('panelTintOpacity', { requires: 'panelTintOn' })] },
    ],
  },
  {
    id: 'declutter', icon: 'filter', target: null,
    groups: [
      { id: 'offline', open: true, target: null, controls: [{ kind: 'custom', macro: 'offline' }] },
      { id: 'hiderow', open: true, target: 'tiles', controls: [S('hideStore'), S('hideAllApps'), S('hideGallery')] },
      { id: 'hidebar', target: 'tabs', controls: [S('hideTabs'), S('hideSearch'), S('hideSettings'), S('hideProfile'), S('hideClock')] },
      { id: 'hidehub', target: 'buttons', controls: [
        S('hideTitle'), S('hideButtons'), S('hideMediaButtons'), S('hideMore'), S('hideFriends'), S('hideHints'), S('hideTrophies'), S('hideActivities'),
        S('hideNews'), S('hideRecommendations'), S('hideTournaments'), S('hideCommunity'), S('hideHubStore'), S('hideAbout'),
      ] },
    ],
  },
  { id: 'advanced', icon: 'sliders', target: null, advanced: true, groups: [] },
];

export const categoryById = id => CATEGORIES.find(c => c.id === id);

/** preview element id -> [category, group] that edits it (clicking an element in the preview opens that group) */
export const TARGET_MAP = {
  background: ['background', 'wallpaper'], particles: ['background', 'particles'], tabs: ['topbar', 'tabs'], icons: ['topbar', 'icons'],
  clock: ['topbar', 'clock'], tiles: ['tiles', 'shape'], focus: ['tiles', 'focus'], title: ['text', 'title'], buttons: ['screens', 'syscolors'],
  trophies: ['declutter', 'hidehub'], userinfo: ['topbar', 'tabs'], footer: ['screens', 'sys'],
};

/** every curated key (for the "also in Advanced" counters and jump search) */
export function curatedKeys() {
  const out = new Set();
  for (const c of CATEGORIES) for (const g of c.groups) for (const ctl of g.controls || []) { if (ctl.key) out.add(ctl.key); }
  return out;
}

