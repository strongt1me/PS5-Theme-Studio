// Covers: pure helpers (no DOM, no network). Which pictures a game has on the console, which one each format uses,
// and how the choice strings of the theme ('ID/2x3:2; ID:1') are read and written.
//
// Files on the console: <TITLEID>_<fmt>_<n>.png|jpg in customtile/ (fmt 1x1, 2x3, 92x43, logo) and custombg/ (16x9).
// Choices: customTileChoice 'ID/fmt:n; ID:n' (ID:n = square and vertical, the older form), customBgChoice 'ID:n'.
// n = 0 means the game's own icon / art (logo: no logo); a game and format that is not listed uses its first picture.

export const TITLE_ID = /^[A-Za-z]{4}\d{5}$/;
const NAME_RE = /^([A-Za-z]{4}\d{5})_(\d+x\d+|logo)_(\d+)\.(png|jpe?g)$/i;
const CHOICE_RE = /^\s*([A-Za-z]{4}\d{5})(?:\/(\d+x\d+|logo))?\s*:\s*(\d+)\s*$/;

/** Game Library, Store, App Library and All Apps: the home screen adds these itself. */
export const HIDDEN_IDS = new Set(['NPXS40071', 'NPXS40047', 'NPXS40139', 'NPXS40056']);

export const FORMATS = {
  sq: { key: 'sq', fmt: '1x1', kind: 'tile', ratio: '1:1', w: 1024, h: 1024, sw: 1, sh: 1, flag: 'customTilesOn' },
  v: { key: 'v', fmt: '2x3', kind: 'tile', ratio: '2:3', w: 600, h: 900, sw: 2, sh: 3, flag: 'customTilesOn' },
  st: { key: 'st', fmt: '92x43', kind: 'tile', ratio: '92:43', w: 920, h: 430, sw: 92, sh: 43, flag: 'customTilesOn' },
  bg: { key: 'bg', fmt: '16x9', kind: 'bg', ratio: '16:9', w: 1920, h: 1080, sw: 16, sh: 9, flag: 'customBgOn' },
  lg: { key: 'lg', fmt: 'logo', kind: 'tile', ratio: 'PNG', w: 0, h: 0, sw: 16, sh: 9, flag: 'logoOn' },
};
export const FORMAT_KEYS = ['sq', 'v', 'st', 'bg', 'lg'];
export const SETTING_KEYS = ['customTilesOn', 'customBgOn', 'logoOn', 'customTileChoice', 'customBgChoice'];

const isLegacy = k => k === 'sq' || k === 'v';

// ------------------------------------------------------------------ file names

/** 'PPSA01528_2x3_4.png' -> { id:'PPSA01528', fmt:'2x3', n:4, ext:'png' } | null */
export function parseName(file) {
  const m = NAME_RE.exec(String(file || ''));
  return m ? { id: m[1].toUpperCase(), fmt: m[2].toLowerCase(), n: parseInt(m[3], 10), ext: m[4].toLowerCase().replace('jpeg', 'jpg') } : null;
}

export function fileName(id, k, n, ext = 'png') {
  return `${String(id).toUpperCase()}_${FORMATS[k].fmt}_${n}.${ext}`;
}

/** the file list that holds this format: lists = { tiles:[names], bgs:[names] } */
export function filesOf(lists, k) {
  return (FORMATS[k].kind === 'bg' ? lists && lists.bgs : lists && lists.tiles) || [];
}

/** the pictures of one game in one format, by number: [{ n, file }] */
export function picturesOf(lists, k, id) {
  const fmt = FORMATS[k].fmt, want = String(id).toUpperCase(), out = [];
  for (const f of filesOf(lists, k)) {
    const p = parseName(f);
    if (p && p.id === want && p.fmt === fmt) out.push({ n: p.n, file: f });
  }
  return out.sort((a, b) => a.n - b.n);
}

/** a new picture takes the highest number of that game and format plus one, so a name is never reused */
export function nextNumber(lists, k, id) {
  let max = 0;
  for (const p of picturesOf(lists, k, id)) max = Math.max(max, p.n);
  return max + 1;
}

// ------------------------------------------------------------------ choices

/** 'ID/2x3:1; ID:2' -> { 'ID/2x3': 1, 'ID': 2 } (keys keep their order; a later entry wins) */
export function parseChoices(str) {
  const out = {};
  for (const part of String(str || '').split(';')) {
    const m = CHOICE_RE.exec(part);
    if (m) out[m[1].toUpperCase() + (m[2] ? '/' + m[2].toLowerCase() : '')] = parseInt(m[3], 10);
  }
  return out;
}

export function serializeChoices(map) {
  return Object.keys(map).map(k => `${k}:${map[k]}`).join('; ');
}

export const normChoices = str => serializeChoices(parseChoices(str));

/** the map key of a game in a format: 'ID' for backgrounds, 'ID/fmt' for tile formats */
export function choiceKey(k, id) {
  const up = String(id).toUpperCase();
  return k === 'bg' ? up : `${up}/${FORMATS[k].fmt}`;
}

/** the picked number, or undefined when nothing is picked (then the first picture is used) */
export function choiceOf(k, map, id) {
  const key = choiceKey(k, id), up = String(id).toUpperCase();
  if (key in map) return map[key];
  return isLegacy(k) ? map[up] : undefined;
}

/** { n, file } of the picture a format uses, or null (own icon / art, or no picture at all).
 *  enabled = the matching custom*On switch; logos ignore it, they have their own one. */
export function shownPicture(k, lists, map, id, enabled = true) {
  if (!enabled) return null;
  const pics = picturesOf(lists, k, id), n = choiceOf(k, map, id);
  if (!pics.length || n === 0) return null;
  return pics.find(p => p.n === n) || pics[0];
}

/** the other one of the two formats a legacy 'ID:n' stands for */
const otherOf = (k, up) => `${up}/${FORMATS[k].fmt === '2x3' ? '1x1' : '2x3'}`;

/** the new map after picking number n (0 = own icon / no logo). A legacy 'ID:n' stays as the other
 *  format's pick; the first picture is the default and is not written. */
export function choose(k, id, n, pics, map) {
  const c = { ...map }, key = choiceKey(k, id), up = String(id).toUpperCase();
  if (isLegacy(k) && up in c) {
    const other = otherOf(k, up);
    if (!(other in c)) c[other] = c[up];
    delete c[up];
  }
  delete c[key];
  if (!(pics.length && n === pics[0].n)) c[key] = n;
  return c;
}

/** the map after picture number n of a game was deleted: a pick that pointed at it falls back to the first picture.
 *  A legacy 'ID:n' stays as the other format's pick, as in choose(). */
export function afterDelete(k, id, n, map) {
  const c = { ...map }, key = choiceKey(k, id), up = String(id).toUpperCase();
  if (c[key] === n) delete c[key];
  else if (!(key in c) && isLegacy(k) && c[up] === n) {
    if (!(otherOf(k, up) in c)) c[otherOf(k, up)] = n;
    delete c[up];
  }
  return c;
}

/** the entries of a map that belong to one game (sorted by key, so two maps compare by content) */
export function entriesOf(map, id) {
  const up = String(id).toUpperCase(), out = {};
  for (const key of Object.keys(map).sort()) if (key === up || key.startsWith(up + '/')) out[key] = map[key];
  return out;
}

// ------------------------------------------------------------------ roles (what the current layout uses)

export const rowFormat = s => (s && s.tileVertical ? 'v' : 'sq');

/** the format of the selected (focused) tile when it differs from the row: 'st', 'v' or '' */
export function focusFormat(s) {
  const shape = s && s.focusShape;
  if (shape === 'steam') return 'st';
  if (shape === 'vertical' && rowFormat(s) === 'sq') return 'v';
  return '';
}

/** 'row' | 'focus' | 'bg' | 'logo' | '' (not used by the current layout) */
export function roleOf(k, s) {
  if (k === 'bg') return 'bg';
  if (k === 'lg') return 'logo';
  if (k === rowFormat(s)) return 'row';
  if (k === focusFormat(s)) return 'focus';
  return '';
}

export const flagOf = k => FORMATS[k].flag;
export const flagOn = (k, s) => !!(s && s[FORMATS[k].flag]);

// ------------------------------------------------------------------ games

/** the games that can have pictures: a title id, not one of the tiles the home screen adds itself, in this space */
export function listGames(games, { space = 'game', query = '' } = {}) {
  const q = String(query || '').trim().toLowerCase();
  return (games || []).filter(g => {
    if (!g || !TITLE_ID.test(g.id || '') || HIDDEN_IDS.has(String(g.id).toUpperCase())) return false;
    if ((g.space || 'game') !== space) return false;
    return !q || String(g.name || '').toLowerCase().includes(q) || String(g.id).toLowerCase().includes(q);
  });
}

/** how many pictures a game has in each format: { sq:1, v:0, ... } */
export function countsOf(lists, id) {
  const out = {};
  for (const k of FORMAT_KEYS) out[k] = picturesOf(lists, k, id).length;
  return out;
}

// ------------------------------------------------------------------ staged settings

/** the settings that differ: only the keys the PS5 has to be told about */
export function changedSettings(base, staged) {
  const out = {};
  for (const key of SETTING_KEYS) {
    const a = base ? base[key] : undefined, b = staged ? staged[key] : undefined;
    if (key.endsWith('Choice') ? normChoices(a) !== normChoices(b) : !!a !== !!b) out[key] = key.endsWith('Choice') ? normChoices(b) : !!b;
  }
  return out;
}

/** does the staged state change anything of one game? */
export function gameChanged(id, base, staged) {
  const same = key => JSON.stringify(entriesOf(parseChoices(base && base[key]), id)) === JSON.stringify(entriesOf(parseChoices(staged && staged[key]), id));
  return !(same('customTileChoice') && same('customBgChoice'));
}
