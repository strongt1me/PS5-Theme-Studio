/* Inline SVG icons for the preview (drawn for PS5 Theme Studio, 48x48 grid). */

const STROKE = 'fill="none" stroke-linecap="round" stroke-linejoin="round"';

export const PATHS = {
  search: '<circle cx="21" cy="21" r="12"/><path d="M30 30l10 10"/>',
  settings: '<circle cx="24" cy="24" r="6"/><path d="M20.6 5h6.8l1.1 5.2 3.6 2.1 5-1.7 3.4 5.9-4 3.5v4.2l4 3.5-3.4 5.9-5-1.7-3.6 2.1-1.1 5.2h-6.8l-1.1-5.2-3.6-2.1-5 1.7-3.4-5.9 4-3.5v-4.2l-4-3.5 3.4-5.9 5 1.7 3.6-2.1z"/>',
  power: '<path d="M24 7v15"/><path d="M15 12a15 15 0 1 0 18 0"/>',
  trophy: '<path d="M15 8h18v9a9 9 0 0 1-18 0z"/><path d="M15 11H8c0 6 3 9 8 9M33 11h7c0 6-3 9-8 9"/><path d="M24 26v8M16 40h16M19 34h10v6H19z"/>',
  controller: '<path d="M14 15h20c5 0 8 4 9 10l1 7c1 4-3 6-6 3l-4-4H14l-4 4c-3 3-7 1-6-3l1-7c1-6 4-10 9-10z"/><path d="M15 21v6M12 24h6"/><circle cx="32" cy="22" r="1.4"/><circle cx="35" cy="26" r="1.4"/>',
  game: '<path d="M14 17h20c5 0 8 4 9 10l1 6c1 4-3 6-6 3l-4-4H14l-4 4c-3 3-7 1-6-3l1-6c1-6 4-10 9-10z"/><path d="M15 23v6M12 26h6"/><circle cx="32" cy="24" r="1.4"/><circle cx="35" cy="28" r="1.4"/>',
  game_list: '<rect x="8" y="10" width="14" height="12" rx="2"/><rect x="26" y="10" width="14" height="12" rx="2"/><rect x="8" y="26" width="14" height="12" rx="2"/><rect x="26" y="26" width="14" height="12" rx="2"/>',
  music_and_video: '<rect x="6" y="10" width="36" height="28" rx="4"/><path d="M21 18v12l10-6z"/>',
  history: '<path d="M10 24a14 14 0 1 0 4-10"/><path d="M8 10v6h6"/><path d="M24 16v9l6 4"/>',
  favorite: '<path d="M24 8l4.7 9.6 10.6 1.5-7.7 7.5 1.8 10.5L24 32.1l-9.4 5 1.8-10.5-7.7-7.5 10.6-1.5z"/>',
  new: '<path d="M24 6l3 12 12 3-12 3-3 12-3-12-12-3 12-3z"/><path d="M37 30l1.5 4.5L43 36l-4.5 1.5L37 42l-1.5-4.5L31 36l4.5-1.5z"/>'
};
PATHS.app_library_media = PATHS.music_and_video;
PATHS.ps5_wireless_controller = PATHS.controller;
PATHS.trophies = PATHS.trophy;

const PAD = {
  x: '<path d="M16 16l16 16M32 16L16 32"/>',
  cross: '<path d="M16 16l16 16M32 16L16 32"/>',
  circle: '<circle cx="24" cy="24" r="9"/>',
  square: '<rect x="15" y="15" width="18" height="18" rx="1"/>',
  triangle: '<path d="M24 13l11 19H13z"/>',
  up: '<path d="M24 14v20M16 22l8-8 8 8"/>',
  down: '<path d="M24 14v20M16 26l8 8 8-8"/>',
  left: '<path d="M14 24h20M22 16l-8 8 8 8"/>',
  right: '<path d="M14 24h20M26 16l8 8-8 8"/>'
};

const esc = (s) => String(s).replace(/[&<>"]/g, (c) => '&#' + c.charCodeAt(0) + ';');

/** a stroked icon from PATHS (name) at `size` px in `color` */
export function icon(name, size, color, width = 3.5) {
  const p = PATHS[String(name).toLowerCase()];
  if (!p) return '';
  return `<svg width="${size}" height="${size}" viewBox="0 0 48 48" ${STROKE} stroke="${esc(color)}" stroke-width="${width}">${p}</svg>`;
}

export const hasIcon = (name) => !!PATHS[String(name).toLowerCase()];

/** system icon names the PS5 has more of than we draw (game_list_folder ...) fall back to the closest drawing */
export function iconAlias(name) {
  const n = String(name || '').toLowerCase();
  if (PATHS[n]) return n;
  if (n.startsWith('game_list')) return 'game_list';
  if (n.startsWith('game')) return 'game';
  if (n.includes('music') || n.includes('video') || n.includes('media')) return 'music_and_video';
  if (n.includes('trophy')) return 'trophy';
  return '';
}

/** controller button badge as in the footer / tab group: x, circle, square, triangle, options, create, ps, l1, r1, l2, r2, id:... */
export function padButton(id, size, color) {
  id = String(id || '').trim().toLowerCase().replace(/^id:/, '');
  if (!id) return '';
  const col = esc(color || '#fff');
  if (PAD[id]) {
    return `<svg style="flex:none" width="${size}" height="${size}" viewBox="0 0 48 48" ${STROKE} stroke="${col}" stroke-width="3"><circle cx="24" cy="24" r="21" stroke-width="2.6"/>${PAD[id]}</svg>`;
  }
  if (id === 'options' || id === 'create') {
    return `<svg style="flex:none" width="${size}" height="${size}" viewBox="0 0 48 48" ${STROKE} stroke="${col}" stroke-width="3"><rect x="9" y="5" width="30" height="38" rx="8" stroke-width="2.6"/>${id === 'options' ? '<path d="M17 18h14M17 24h14M17 30h14"/>' : '<path d="M24 14v20"/>'}</svg>`;
  }
  if (id === 'ps' || id === 'ps_button' || id === 'home') {
    return `<svg style="flex:none" width="${size}" height="${size}" viewBox="0 0 48 48" fill="none" stroke="${col}" stroke-width="2.6"><circle cx="24" cy="24" r="21"/><path d="M20 12v22l4 2V16c6 1 8 4 8 8s-2 5-5 5v-4c1 0 1-1 1-1s0-2-4-3" stroke-width="2.4" stroke-linejoin="round"/></svg>`;
  }
  const label = { touchpad: '▭' }[id] || (/^u\+[0-9a-f]+$/.test(id) ? String.fromCharCode(parseInt(id.slice(2), 16)) : id.toUpperCase());
  return `<span style="flex:none;display:inline-grid;place-items:center;min-width:${size}px;height:${size}px;padding:0 ${Math.round(size * 0.2)}px;box-sizing:border-box;border:${Math.max(2, Math.round(size / 18))}px solid ${col};border-radius:${Math.round(size * 0.3)}px;font:700 ${Math.round(size * 0.42)}px/1 system-ui,sans-serif;color:${col}">${esc(label)}</span>`;
}

/** the PS5's icon name behind a symbol field: x -> controller_key_face_cross, id:ps_plus -> ps_plus (buttonIcon() in theme.js) */
const PAD_IDS = { x: 'face_cross', cross: 'face_cross', circle: 'face_circle', square: 'face_square', triangle: 'face_triangle', r1: 'r1', r2: 'r2', r3: 'r3', l1: 'l1', l2: 'l2', l3: 'l3',
  options: 'options', create: 'create', ps: 'ps', touchpad: 'touchpad', up: 'arrow_up', down: 'arrow_down', left: 'arrow_left', right: 'arrow_right' };
export function systemIconId(v) {
  const id = String(v || '').trim().toLowerCase();
  if (id.startsWith('id:')) return id.slice(3);
  return Object.hasOwn(PAD_IDS, id) ? `controller_key_${PAD_IDS[id]}` : id;
}

/** profile avatar: a round demo picture */
export function avatar(size) {
  return `<span style="display:block;width:${size}px;height:${size}px;border-radius:50%;overflow:hidden;background:linear-gradient(135deg,#ffcf6b,#e0562f 70%);box-shadow:inset 0 0 0 2px rgba(255,255,255,.4)"><svg width="${size}" height="${size}" viewBox="0 0 48 48"><circle cx="24" cy="19" r="9" fill="#2a1a3a" opacity=".85"/><path d="M5 48c2-14 36-14 38 0z" fill="#2a1a3a" opacity=".85"/><circle cx="20.5" cy="18" r="1.6" fill="#ffd9a0"/><circle cx="27.5" cy="18" r="1.6" fill="#ffd9a0"/></svg></span>`;
}

export function battery(color, pct = 80) {
  const w = Math.round(20 * pct / 100);
  return `<svg style="flex:none" width="34" height="20" viewBox="0 0 34 20" fill="none" stroke="${esc(color)}" stroke-width="2.4"><rect x="1.5" y="2" width="27" height="16" rx="3"/><path d="M31.5 7v6"/><rect x="5" y="5.5" width="${w}" height="9" rx="1" fill="${esc(color)}" stroke="none"/></svg>`;
}

/** PlayStation Store bag tile */
export const STORE_SVG = `<svg viewBox="0 0 100 100" width="100%" height="100%" preserveAspectRatio="xMidYMid slice"><rect width="100" height="100" fill="#10131c"/><path d="M33 40h34l3 36a6 6 0 0 1-6 6H36a6 6 0 0 1-6-6z" fill="#0a84ff"/><path d="M40 40v-5a10 10 0 0 1 20 0v5" fill="none" stroke="#ff9f1c" stroke-width="4" stroke-linecap="round"/><path d="M44 52v22l5 2V57c6 1 8 3 8 7s-2 5-5 5v-4s1 0 1-1" fill="none" stroke="#fff" stroke-width="3" stroke-linejoin="round"/></svg>`;

export const LIBRARY_SVG = `<svg viewBox="0 0 100 100" width="100%" height="100%" preserveAspectRatio="xMidYMid slice"><rect width="100" height="100" fill="#1b2230"/><g fill="#e8ecf4"><rect x="30" y="30" width="10" height="10" rx="2"/><rect x="45" y="30" width="10" height="10" rx="2"/><rect x="60" y="30" width="10" height="10" rx="2"/><rect x="30" y="45" width="10" height="10" rx="2"/><rect x="45" y="45" width="10" height="10" rx="2"/><path d="M52 58h18c4 0 6 3 7 7l1 5c1 3-2 4-4 2l-3-3H52l-3 3c-2 2-5 1-4-2l1-5c1-4 3-7 6-7z"/></g></svg>`;
