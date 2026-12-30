// "System icons": an own picture for each of the PS5's system icons (theme field sysIcons).
// The PS5's own pictures are only shown, straight from the user's console; none is stored or shipped.

import { h, debounce, loadImage } from '../util.js';
import { icon } from '../icons.js';
import { t, has as hasText } from '../i18n.js';
import { api, errText } from '../api.js';
import { F } from '../fields.js';
import { canvasToBlob } from '../gfx.js';
import { decodeOriented } from './crop.js';
import { btn, menu, toast } from './kit.js';
import { COMMON, COMMON_IDS, ICON_SIDE, MAX_ICONS, parseSysIcons, pictureName, plainName, searchIcons, withIcon } from '../sysicons-model.js';

const PAGE = 48;
const ACCEPT = '.png,.svg,.webp,.jpg,.jpeg';
/* what the panel shows survives a rebuild (undo, another language); console: null = not asked yet */
const view = { filter: 'common', query: '', console: null };

export const iconLabel = id => (hasText(`sysicon.${id}`) ? t(`sysicon.${id}`) : plainName(id));

/** any picture -> a see-through ICON_SIDE x ICON_SIDE PNG with the whole picture in it */
export async function toIconPng(file) {
  let src;
  if (/\.svg$/i.test(file.name) || file.type === 'image/svg+xml') {
    /* as an <img>: scripts and outside links of an SVG do nothing there */
    const url = URL.createObjectURL(new Blob([file], { type: 'image/svg+xml' }));
    try { src = await loadImage(url); } finally { URL.revokeObjectURL(url); }
  } else src = await decodeOriented(file, 2048);
  const w = src.naturalWidth || src.width || ICON_SIDE, hgt = src.naturalHeight || src.height || ICON_SIDE;
  const k = ICON_SIDE / Math.max(w, hgt), cv = document.createElement('canvas');
  cv.width = ICON_SIDE; cv.height = ICON_SIDE;
  const g = cv.getContext('2d');
  g.imageSmoothingQuality = 'high';
  g.drawImage(src, (ICON_SIDE - w * k) / 2, (ICON_SIDE - hgt * k) / 2, w * k, hgt * k);
  return canvasToBlob(cv, 'image/png');
}

export function buildSysIcons(ctx) {
  const s = ctx.session, KEY = 'sysIcons';
  const own = () => parseSysIcons(s.get(KEY));
  const tiles = new Map();   // name -> the tile on screen
  let limit = PAGE, target = '', busy = false;

  const input = h('input', { type: 'file', hidden: true, accept: ACCEPT });
  input.addEventListener('change', () => { const f = input.files[0]; input.value = ''; if (f && target) take(target, f); });

  async function take(id, file) {
    if (busy) return;
    const map = own();
    if (!map.has(id) && map.size >= MAX_ICONS) { toast(t('sysicons.full', { n: MAX_ICONS }), { kind: 'warn' }); return; }
    busy = true;
    const tile = tiles.get(id);
    if (tile) tile.classList.add('busy');
    try {
      let blob;
      try { blob = await toIconPng(file); } catch { toast(t('sysicons.badFile'), { kind: 'err' }); return; }
      const name = pictureName(new Uint8Array(await blob.arrayBuffer()));
      const res = await s.uploadAsset('icons', new File([blob], name, { type: 'image/png' }));
      s.set(KEY, withIcon(s.get(KEY), id, res.file), { label: `${t('cat.sysicons')}: ${iconLabel(id)}` });
    } catch (e) { if (e.code !== 'aborted') toast(errText(e), { kind: 'err' }); }
    finally { busy = false; if (tile) tile.classList.remove('busy'); }
  }
  const choose = id => { target = id; input.click(); };
  const remove = id => s.set(KEY, withIcon(s.get(KEY), id, ''), { label: `${t('cat.sysicons')}: ${iconLabel(id)}` });

  function tileOf(id) {
    const pic = h('span', { class: 'pic' });
    const el = h('button', { class: 'opt sysicon', type: 'button', dataset: { id }, title: id,
      onClick: () => (own().has(id)
        ? menu(el, [{ label: t('asset.replace'), icon: 'upload', onClick: () => choose(id) }, { label: t('sysicons.back'), icon: 'reset', onClick: () => remove(id) }])
        : choose(id)) },
    pic, h('span', { class: 'nm' }, iconLabel(id)));
    el.addEventListener('dragover', e => { e.preventDefault(); el.classList.add('over'); });
    el.addEventListener('dragleave', () => el.classList.remove('over'));
    el.addEventListener('drop', e => { e.preventDefault(); e.stopPropagation(); el.classList.remove('over'); const f = e.dataTransfer.files[0]; if (f) take(id, f); });
    tiles.set(id, el);
    paint(id, el, own());
    return el;
  }

  function paint(id, el, map) {
    const file = map.get(id) || '', sig = `${file}|${view.console}|${file ? s.assetVersion : ''}`;
    if (el.dataset.sig === sig) return;
    el.dataset.sig = sig;
    el.setAttribute('aria-label', `${iconLabel(id)}: ${t(file ? 'sysicons.own' : 'sysicons.stock')}`);
    el.classList.toggle('own', Boolean(file));
    const pic = el.firstChild;
    const none = () => pic.replaceChildren(icon('image'));
    const src = file ? s.assetUrl('icons', file) : view.console === true ? api.ps5SysIconUrl(id) : '';
    if (!src) { none(); return; }
    const img = h('img', { alt: '', loading: 'lazy', decoding: 'async', src });
    img.addEventListener('error', none);
    pic.replaceChildren(img);
  }

  // ---- what is shown
  const search = h('input', { class: 'input', type: 'search', placeholder: t('sysicons.search'), 'aria-label': t('sysicons.search'), value: view.query });
  search.addEventListener('input', debounce(() => { view.query = search.value.trim(); limit = PAGE; list(); }, 150));
  const seg = h('div', { class: 'seg', role: 'group', 'aria-label': t('sysicons.show') });
  const body = h('div', { class: 'col', style: { gap: '10px' } });
  const hint = h('div', { class: 'hint-box warn', hidden: true }, icon('warn'), h('div', null, t('sysicons.noConsole'), ' ',
    h('button', { class: 'linkish', type: 'button', onClick: () => { view.console = null; ask(); } }, t('covers.retry'))));
  const count = h('span', { class: 'dim', 'aria-live': 'polite' });
  const clear = btn(t('sysicons.clear'), { size: 'sm', kind: 'ghost', icon: 'reset', onClick: () => s.reset([KEY], t('sysicons.clear')) });

  const grid = ids => h('div', { class: 'opt-grid sysicon-grid' }, ids.map(tileOf));
  function list() {
    tiles.clear();
    const filters = [['common', t('sysicons.common')], ['own', t('sysicons.mine')], ['all', t('sysicons.all')]];
    seg.replaceChildren(...filters.map(([id, label]) => h('button', { type: 'button', 'aria-pressed': String(!view.query && view.filter === id),
      onClick: () => { view.filter = id; view.query = ''; search.value = ''; limit = PAGE; list(); } }, label)));
    if (!view.query && view.filter === 'common') {
      body.replaceChildren(...COMMON.flatMap(g => [h('h4', { class: 'sysicon-head' }, t(`sysicons.grp.${g.id}`)), grid(g.icons)]));
      return;
    }
    const all = [...new Set([...COMMON_IDS, ...F.systemIcons])];
    const ids = view.query ? searchIcons(all, view.query, iconLabel) : view.filter === 'own' ? [...own().keys()] : [...F.systemIcons];
    if (!ids.length) { body.replaceChildren(h('p', { class: 'ctl-note' }, t(view.query ? 'sysicons.none' : 'sysicons.noneOwn'))); return; }
    const rest = ids.length - limit;
    body.replaceChildren(grid(ids.slice(0, limit)),
      rest > 0 ? btn(t('sysicons.more', { n: rest }), { size: 'sm', onClick: () => { limit += PAGE * 2; list(); } }) : '');
  }

  /* one question to the console first: without it 40 pictures would each wait for a console that is off */
  async function ask() {
    if (view.console === null) {
      try { view.console = (await fetch(api.ps5SysIconUrl('search'))).ok; } catch { view.console = false; }
    }
    if (!el.isConnected && tiles.size === 0) return;
    hint.hidden = view.console !== false;
    const map = own();
    tiles.forEach((tile, id) => paint(id, tile, map));
  }

  const el = h('div', { class: 'ctl', dataset: { key: KEY } },
    h('div', { class: 'hint-box' }, icon('info'), h('div', null, t('sysicons.note'))), hint,
    h('div', { class: 'search' }, icon('search'), search), seg, body,
    h('div', { class: 'row sysicon-foot' }, count, clear), input);
  let shown = '';
  function refresh() {
    const map = own(), names = [...map.keys()].join();
    count.textContent = t('sysicons.count', { n: map.size, max: MAX_ICONS });
    clear.hidden = !map.size;
    /* the list "Mine" itself changes; the others only repaint the tile that changed */
    if (view.filter === 'own' && !view.query && names !== shown) list();
    shown = names;
    tiles.forEach((tile, id) => paint(id, tile, map));
  }
  list();
  ask();
  return { el, refresh, keys: [KEY] };
}
