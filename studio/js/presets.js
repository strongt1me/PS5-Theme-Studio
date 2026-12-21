// Presets: complete looks (settings + a generated wallpaper). Applying one replaces the current look as ONE undo step.

import { proceduralWallpaper, canvasToBlob } from './gfx.js';
import { accentPatch, OFFLINE_KEYS } from './macros.js';
import { has } from './fields.js';

const hide = keys => Object.fromEntries(keys.filter(has).map(k => [k, true]));

export const PRESETS = [
  {
    id: 'clean', accent: '#9cc5ff',
    wall: { base: '#070f26', glows: [{ x: 0.8, y: 0.05, r: 0.75, c: '#2f6bff', a: 0.5 }, { x: 0.02, y: 1, r: 0.7, c: '#7b4bff', a: 0.28 }], shade: 0.45 },
    settings: () => ({ tileSize: 118, focusSize: 190, tileCorners: 28, focusCorners: 36, rowTileGap: 14, bgVignette: 0.3, bgGradient: 0.5, bgGradientHeight: 520, focusThickness: 5, focusGlowAlpha: 0.5, tabsPillOn: true, tabsPillOpacity: 0.16, tabsPillCorners: 30, ...accentPatch('#9cc5ff') }),
  },
  {
    id: 'neon', accent: '#ff6bd6',
    wall: { base: '#0a0316', glows: [{ x: 0.75, y: 0.15, r: 0.7, c: '#ff2fd0', a: 0.45 }, { x: 0.1, y: 0.9, r: 0.7, c: '#3a2bff', a: 0.4 }], shade: 0.5 },
    settings: () => ({ tileSize: 112, focusSize: 196, tileCorners: 56, focusCorners: 98, rowTileGap: 16, focusThickness: 7, focusGlowAlpha: 0.95, tileReflection: 0.3, particlesOn: true, particlesStyle: 'magic_sparkles', particlesCount: 50, tabsPillOn: true, tabsPillOpacity: 0.2, tabsColor: '#ffd9f6', bgDim: 0.1, ...accentPatch('#ff6bd6') }),
  },
  {
    id: 'retro', accent: '#f3e2c6',
    wall: { base: '#1a120c', glows: [{ x: 0.7, y: 0.1, r: 0.8, c: '#c98a3a', a: 0.35 }, { x: 0.1, y: 1, r: 0.6, c: '#7a3b1a', a: 0.35 }], shade: 0.4 },
    settings: () => ({ tileSize: 108, focusSize: 172, tileCorners: 4, focusCorners: 6, rowTileGap: 10, focusThickness: 4, hideGlow: true, tabsColor: '#e8d6b3', bgDim: 0.15, bgVignette: 0.5, focusLineColorOn: true, focusLineR: 243, focusLineG: 226, focusLineB: 198 }),
  },
  {
    id: 'minimal', accent: '#ffffff',
    wall: { base: '#0b0b0e', glows: [{ x: 0.5, y: 0, r: 0.9, c: '#2a2a38', a: 0.5 }], shade: 0.3 },
    settings: () => ({ tileCorners: 18, focusCorners: 26, rowTileGap: 20, focusThickness: 3, hideGlow: true, bgVignette: 0.4, ...hide(['hideStore', 'hideAllApps', 'hideGallery']), ...accentPatch('#ffffff') }),
  },
  {
    id: 'library', accent: '#6be0d6',
    wall: { base: '#06121a', glows: [{ x: 0.2, y: 0.1, r: 0.8, c: '#1d8fa8', a: 0.4 }], shade: 0.5 },
    settings: () => ({ tileVertical: true, tileSize: 132, focusSize: 196, focusShape: 'steam', tileCorners: 12, focusCorners: 14, rowTileGap: 12, rowMaxGames: 20, focusThickness: 4, ...accentPatch('#6be0d6') }),
  },
  {
    id: 'offline', accent: '#7fd0ff',
    wall: { base: '#0b1a2a', glows: [{ x: 0.8, y: 0.1, r: 0.7, c: '#1d6fd0', a: 0.4 }, { x: 0.05, y: 0.95, r: 0.7, c: '#18a89a', a: 0.25 }], shade: 0.45 },
    settings: () => ({ tileSize: 116, focusSize: 186, tileCorners: 24, focusCorners: 32, rowTileGap: 14, rowMaxGames: 20, focusThickness: 5, tabsPillOn: true, tabsPillOpacity: 0.16, ...hide(OFFLINE_KEYS), ...accentPatch('#7fd0ff') }),
  },
  { /* pure black: on an OLED screen those pixels are off */
    id: 'oled', accent: '#8ab4ff',
    wall: { base: '#000000', flat: true },
    settings: () => ({ tileSize: 114, focusSize: 186, tileCorners: 22, focusCorners: 30, rowTileGap: 16, focusThickness: 3, focusGlowAlpha: 0.25, ...accentPatch('#8ab4ff') }),
  },
  { /* easy to see: a thick yellow frame, white text, nothing in the background */
    id: 'contrast', accent: '#ffe600',
    wall: { base: '#05060a', flat: true },
    settings: () => ({ tileSize: 128, focusSize: 214, tileCorners: 12, focusCorners: 16, rowTileGap: 22, focusThickness: 10, hideGlow: true, tabsColor: '#ffffff', clockColor: '#ffffff', tabsPillOn: true, tabsPillOpacity: 0.3, tabsPillCorners: 14, ...accentPatch('#ffe600') }),
  },
  {
    id: 'spring', accent: '#ffb3d1',
    wall: { base: '#1c1030', glows: [{ x: 0.75, y: 0.1, r: 0.75, c: '#ff8fc0', a: 0.5 }, { x: 0.1, y: 0.7, r: 0.6, c: '#8fd8b0', a: 0.22 }], waves: [{ y: 0.78, h: 0.06, n: 1.2, c: '#3a1f4d', a: 0.75, seed: 3 }, { y: 0.88, h: 0.05, n: 1.7, c: '#1f1236', seed: 8 }], shade: 0.3 },
    settings: () => ({ tileSize: 116, focusSize: 190, tileCorners: 34, focusCorners: 46, rowTileGap: 16, focusThickness: 5, focusGlowAlpha: 0.6, particlesOn: true, particlesStyle: 'sakura', particlesCount: 26, tabsColor: '#ffe9f2', ...accentPatch('#ffb3d1') }),
  },
  {
    id: 'summer', accent: '#ffcf5c',
    wall: { base: '#0b2447', glows: [{ x: 0.72, y: 0.46, r: 0.62, c: '#ff8a3d', a: 0.75 }, { x: 0.72, y: 0.5, r: 0.28, c: '#ffd76b', a: 0.6 }], disc: { x: 0.72, y: 0.5, r: 0.075, c: '#ffe9a8' }, waves: [{ y: 0.62, h: 0.012, n: 5, c: '#0f4c75', a: 0.9, seed: 2 }, { y: 0.74, h: 0.018, n: 4, c: '#0b3558', a: 0.92, seed: 5 }, { y: 0.87, h: 0.024, n: 3, c: '#08233f', seed: 9 }], shade: 0.25 },
    settings: () => ({ tileSize: 116, focusSize: 190, tileCorners: 26, focusCorners: 34, rowTileGap: 14, focusThickness: 5, focusGlowAlpha: 0.55, particlesOn: true, particlesStyle: 'golden_dust', particlesCount: 30, tabsColor: '#fff3d6', ...accentPatch('#ffcf5c') }),
  },
  {
    id: 'autumn', accent: '#ff9d4d',
    wall: { base: '#1d0f0a', glows: [{ x: 0.3, y: 0.15, r: 0.8, c: '#c4571b', a: 0.5 }, { x: 0.9, y: 0.4, r: 0.5, c: '#e0a030', a: 0.28 }], waves: [{ y: 0.68, h: 0.07, n: 1.5, c: '#5a2a14', a: 0.75, seed: 4 }, { y: 0.8, h: 0.06, n: 2, c: '#371a0e', a: 0.9, seed: 6 }, { y: 0.91, h: 0.04, n: 2.6, c: '#1a0c07', seed: 11 }], shade: 0.25 },
    settings: () => ({ tileSize: 112, focusSize: 184, tileCorners: 18, focusCorners: 24, rowTileGap: 14, focusThickness: 5, focusGlowAlpha: 0.5, particlesOn: true, particlesStyle: 'autumn_leaves', particlesCount: 22, tabsColor: '#ffe6cf', ...accentPatch('#ff9d4d') }),
  },
  {
    id: 'winter', accent: '#a8dcff',
    wall: { base: '#071426', glows: [{ x: 0.25, y: 0.2, r: 0.7, c: '#2a6cb0', a: 0.45 }, { x: 0.8, y: 0.5, r: 0.5, c: '#62c6d8', a: 0.2 }], stars: { n: 170, to: 0.55 }, disc: { x: 0.82, y: 0.2, r: 0.055, c: '#eaf4ff' }, waves: [{ y: 0.66, h: 0.09, n: 1.6, c: '#1d3f63', a: 0.85, seed: 12 }, { y: 0.79, h: 0.06, n: 1.9, c: '#4f7898', a: 0.6, seed: 14 }, { y: 0.9, h: 0.04, n: 1.3, c: '#0c2138', seed: 15 }], shade: 0.3 },
    settings: () => ({ tileSize: 116, focusSize: 188, tileCorners: 24, focusCorners: 32, rowTileGap: 14, focusThickness: 5, focusGlowAlpha: 0.55, particlesOn: true, particlesStyle: 'snowfall', particlesCount: 45, tabsColor: '#eaf6ff', ...accentPatch('#a8dcff') }),
  },
];

export const presetById = id => PRESETS.find(p => p.id === id);

export function presetThumbSettings(p) { return p.settings(); }

/** Generate the wallpaper for a preset (canvas, default full size). */
export function presetWallpaper(p, w = 1920, h = 1080) { return proceduralWallpaper(p.wall, w, h); }

/** Apply a preset to an open session: uploads the wallpaper, replaces settings as one history step. */
export async function applyPreset(session, p, label) {
  const cv = presetWallpaper(p);
  const blob = await canvasToBlob(cv, 'image/jpeg', 0.9);
  const file = new File([blob], `preset-${p.id}.jpg`, { type: 'image/jpeg' });
  const res = await session.uploadAsset('wallpapers', file);
  const patch = {};
  for (const k of Object.keys(session.settings)) patch[k] = undefined;
  Object.assign(patch, p.settings(), { wallpaperOn: true, wallpaper: res.file });
  session.patch(patch, { label });
  return res;
}
