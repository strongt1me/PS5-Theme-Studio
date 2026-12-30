// Home screen model: what the tile list shows, the order of the tabs and names for uploaded videos.
// Pure functions, no DOM and no network (tested with node --test tests/studio).

export const TABS = ['games', 'media', 'none'];
export const FILTERS = ['all', 'games', 'media', 'hidden', 'changed'];

const norm = s => String(s || '').toLowerCase().normalize('NFD').replace(/[̀-ͯ]/g, '').trim();

/** tiles and folders of a /ps5/home answer as one kind of entry */
export function entries(state) {
  const out = [];
  for (const t of (state && state.tiles) || []) out.push({ type: 'tile', id: t.id, name: t.name, tab: t.tab, recent: t.recent || 0, t });
  for (const f of (state && state.folders) || []) out.push({ type: 'folder', id: f.id, name: f.name, tab: f.tab, recent: f.recent || 0, f });
  return out;
}

export const isHidden = e => e.type === 'tile' && e.t.hidden;
export const isChanged = (e, moved = {}) => e.type === 'tile' && (e.t.renamed || e.t.customIcon || (e.t.hidden && e.t.onList) || !!moved[e.id]);
/** on the home screen and movable: visible, not inside a folder, not placed by the PS5 itself */
export const orderable = e => e.type === 'folder' || (!e.t.hidden && !e.t.folder && !e.t.locked);

export function matches(e, filter, query, moved = {}) {
  if (filter === 'hidden' && !isHidden(e)) return false;
  if ((filter === 'games' || filter === 'media') && e.tab !== filter) return false;
  if (filter === 'changed' && !isChanged(e, moved)) return false;
  const q = norm(query);
  return !q || norm(e.name).includes(q) || e.id.toLowerCase().includes(q);
}

export function counts(list, moved = {}) {
  const c = Object.fromEntries(FILTERS.map(f => [f, 0]));
  for (const e of list) for (const f of FILTERS) if (matches(e, f, '', moved)) c[f]++;
  return c;
}

/** the order of the home screen: last used first, then by name */
export const byHome = (a, b) => (b.recent - a.recent) || String(a.name).localeCompare(String(b.name)) || (a.id < b.id ? -1 : a.id > b.id ? 1 : 0);

/** the list by tab, each tab in home-screen order; empty tabs left out */
export function sections(list) {
  return TABS.map(tab => ({ tab, items: list.filter(e => e.tab === tab).sort(byHome) })).filter(s => s.items.length);
}

/** the movable entries of each tab in their order: a pending order (tab -> [id]) first, the home screen's otherwise */
export function orderLists(all, pending = {}) {
  const out = {};
  for (const tab of TABS) {
    const vis = all.filter(e => e.tab === tab && orderable(e)).sort(byHome);
    const p = pending[tab];
    if (!p) { out[tab] = vis; continue; }
    const by = new Map(vis.map(e => [e.id, e]));
    const seq = [];
    for (const id of p) if (by.has(id)) { seq.push(by.get(id)); by.delete(id); }
    for (const e of vis) if (by.has(e.id)) seq.push(e);
    out[tab] = seq;
  }
  return out;
}

/** ids with the one at `from` put at `to` (both clamped); a new array */
export function move(ids, from, to) {
  const a = ids.slice();
  if (from < 0 || from >= a.length) return a;
  const j = Math.max(0, Math.min(a.length - 1, to));
  const [x] = a.splice(from, 1);
  a.splice(j, 0, x);
  return a;
}

/** what Home Screen Manager saves: the ids of every tab, one tab after the other */
export const orderItems = lists => TABS.flatMap(tab => (lists[tab] || []).map(e => e.id));

/** true when a pending order differs from the home screen's */
export function orderChanged(all, pending) {
  const now = orderItems(orderLists(all, pending)), was = orderItems(orderLists(all));
  return now.length !== was.length || now.some((id, i) => id !== was[i]);
}

/** a file name LiveShell keeps as it is: letters, digits, . _ - (spaces become -), ending in .mp4 */
export function videoName(name) {
  let base = String(name || '').replace(/\.[^.]*$/, '');
  base = base.normalize('NFD').replace(/[̀-ͯ]/g, '').replace(/ß/g, 'ss').replace(/\s+/g, '-')
    .replace(/[^A-Za-z0-9._-]/g, '').replace(/-{2,}/g, '-').replace(/^[^A-Za-z0-9]+/, '').slice(0, 110).replace(/[-.]+$/, '');
  return `${base || 'video'}.mp4`;
}

/** the name an upload gets there: never that of another video in the queue; a name that lost letters on the way (Japanese,
 *  Cyrillic ...) does not replace a video on the console either, "My trip.mp4" sent again replaces "My-trip.mp4". */
export function freeVideoName(name, queued, there) {
  const plain = String(name || '').replace(/\.[^.]*$/, '').normalize('NFD').replace(/[̀-ͯ]/g, '').replace(/ß/g, 'ss');
  const want = videoName(name), lost = /[^\x00-\x7f]/.test(plain);
  const used = new Set([...queued, ...(lost ? there : [])].map(x => String(x).toLowerCase()));
  let free = want;
  for (let i = 2; used.has(free.toLowerCase()); i++) free = `${want.slice(0, -4)}-${i}.mp4`;
  return free;
}

export const isMp4 = f => !!f && (/\.mp4$/i.test(f.name || '') || f.type === 'video/mp4');
export const MAX_VIDEO = 8 * 1024 ** 3;
