// The value of the theme field sysIcons: own pictures for the PS5's system icons, 'search=my.png;power=other.png'.
// The same rules as sysIconMap() in app/theme.js, sys_icon_files() in app/studiolib/theme_text.py and the payload's export.

/** a .ztheme holds 64 files: room is left for the wallpaper, fonts and the other pictures */
export const MAX_ICONS = 40;
/** side of the saved picture in px; the PS5 draws system icons at 24 to about 90 px */
export const ICON_SIDE = 256;

const ENTRY = /^\s*([a-z0-9_]{1,80})\s*=\s*([A-Za-z0-9][A-Za-z0-9._-]{0,78})\s*$/;
const PICTURE = /\.(png|jpe?g)$/i;

/** 'search=my.png;…' -> Map(name -> file); the first entry of a name counts */
export function parseSysIcons(value) {
  const map = new Map();
  for (const part of String(value || '').split(';')) {
    const m = ENTRY.exec(part);
    if (m && PICTURE.test(m[2]) && !map.has(m[1])) map.set(m[1], m[2]);
  }
  return map;
}

export const formatSysIcons = map => [...map].map(([name, file]) => `${name}=${file}`).join(';');

/** the value with one icon set (file) or back to the PS5's own (file = '') */
export function withIcon(value, name, file) {
  const map = parseSysIcons(value);
  if (file) map.set(name, file); else map.delete(name);
  return formatSysIcons(map);
}

/** the icons people see most, by place; their names are translated (sysicon.<name>) */
export const COMMON = [
  { id: 'home', icons: ['search', 'settings', 'power', 'trophies', 'game', 'music_and_video', 'history', 'favorite', 'new', 'folder', 'ps_store', 'ps_plus', 'download', 'notification', 'ps5_wireless_controller'] },
  { id: 'menus', icons: ['users_guide', 'accessibility', 'network', 'person', 'family', 'parental_controls', 'system', 'storage', 'sound', 'screen_and_video', 'saved_data', 'language', 'devices', 'games_and_apps', 'capture_still', 'broadcast'] },
  { id: 'control', icons: ['home', 'switcher', 'game_base', 'music', 'sound_speaking', 'mic_mute', 'game_controller_1', 'battery_half', 'wifi', 'network_disconnected', 'voice_command', 'psvr'] },
  { id: 'trophies', icons: ['trophy_grade1_platinum', 'trophy_grade2_gold', 'trophy_grade3_silver', 'trophy_grade4_bronze'] },
  { id: 'buttons', icons: ['controller_key_face_cross', 'controller_key_face_circle', 'controller_key_face_square', 'controller_key_face_triangle',
    'controller_key_l1', 'controller_key_r1', 'controller_key_l2', 'controller_key_r2', 'controller_key_options', 'controller_key_create', 'controller_key_touchpad', 'controller_key_ps'] },
];
export const COMMON_IDS = COMMON.flatMap(g => g.icons);

/** 'trophy_grade2_gold' -> 'Trophy grade2 gold': the PS5 has no words for its icon names */
export const plainName = id => { const s = id.replace(/_/g, ' '); return s.charAt(0).toUpperCase() + s.slice(1); };

/** every word of the query in the name or the translated label */
export function searchIcons(ids, query, labelOf) {
  const words = String(query || '').toLowerCase().split(/[\s_]+/).filter(Boolean);
  if (!words.length) return ids;
  return ids.filter(id => { const hay = `${id} ${id.replace(/_/g, ' ')} ${labelOf(id)}`.toLowerCase(); return words.every(w => hay.includes(w)); });
}

/** a short name from the picture's bytes: the same picture for several icons is one file in the theme */
export function pictureName(bytes) {
  let a = 0x811c9dc5, b = 5381;
  for (const c of bytes) { a = Math.imul(a ^ c, 0x01000193) >>> 0; b = (Math.imul(b, 33) ^ c) >>> 0; }
  return `sysicon_${a.toString(36).padStart(7, '0')}${b.toString(36).padStart(7, '0')}.png`;
}
