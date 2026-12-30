// Covers view: pick the picture each game shows on the Home (tile row, selected tile, background, logo).
// Pictures live on the console; choices are staged here and written with "Apply to PS5".

import { h, cx, mount, downloadBlob } from '../util.js';
import { icon } from '../icons.js';
import { t, has } from '../i18n.js';
import { api } from '../api.js';
import { app, on, ps5Address } from '../state.js';
import { btn, toast, confirmDialog } from '../ui/kit.js';
import { cropImage, logoImage } from '../ui/crop.js';
import { openSettings, pickFiles } from './dialogs.js';
import { openSgdb } from './sgdb.js';
import * as M from '../covers-model.js';

const MAX_FILE = 32 * 1024 * 1024;
const IMAGE_FILE = /\.(png|jpe?g|webp|gif|bmp)$/i;
const FLAG_NOTE = { customTilesOn: 'tiles', customBgOn: 'bg', logoOn: 'logo' };

// what the view remembers while you are somewhere else
const memo = { space: 'game', query: '', sel: '', fmt: 'sq', pending: null, used: {} };
const usedKey = (k, id) => `${ps5Address()}|${k}|${String(id).toUpperCase()}`;

/** an empty picture of a format, with the safe area (5 % in from each edge) marked, for drawing a cover elsewhere */
function downloadTemplate(k) {
  const F = M.FORMATS[k];
  const cv = document.createElement('canvas');
  cv.width = F.w; cv.height = F.h;
  const g = cv.getContext('2d');
  g.fillStyle = '#1b1f2a'; g.fillRect(0, 0, F.w, F.h);
  g.strokeStyle = 'rgba(255,255,255,.08)'; g.lineWidth = Math.max(1, F.w / 600);
  for (let i = 1; i < 10; i++) {
    g.beginPath(); g.moveTo(F.w * i / 10, 0); g.lineTo(F.w * i / 10, F.h); g.stroke();
    g.beginPath(); g.moveTo(0, F.h * i / 10); g.lineTo(F.w, F.h * i / 10); g.stroke();
  }
  const mx = Math.round(F.w * 0.05), my = Math.round(F.h * 0.05);
  g.setLineDash([F.w / 60, F.w / 90]); g.strokeStyle = '#5b9bff'; g.lineWidth = Math.max(2, F.w / 300);
  g.strokeRect(mx, my, F.w - 2 * mx, F.h - 2 * my);
  g.setLineDash([]);
  g.fillStyle = 'rgba(255,255,255,.85)'; g.textAlign = 'center'; g.textBaseline = 'middle';
  const big = Math.round(Math.min(F.w, F.h) / 9);
  g.font = `600 ${big}px system-ui, sans-serif`;
  g.fillText(`${F.w} × ${F.h}`, F.w / 2, F.h / 2 - big * 0.35);
  g.font = `${Math.round(big * 0.38)}px system-ui, sans-serif`; g.fillStyle = 'rgba(255,255,255,.6)';
  g.fillText(`${t(`covers.format.${k}`)} · ${F.ratio}`, F.w / 2, F.h / 2 + big * 0.55);
  g.fillStyle = '#5b9bff';
  g.fillText(t('covers.template.safe'), F.w / 2, F.h - my - big * 0.45);
  cv.toBlob(b => { if (b) downloadBlob(b, `Template_${F.fmt}_${F.w}x${F.h}.png`); }, 'image/png');
}

class Fail extends Error {
  constructor(reason, message) { super(message || reason); this.reason = reason; }
}
const failFrom = r => new Fail((r && r.reason) || 'failed', r && r.message);
function describe(e) {
  const why = String((e && (e.reason || e.code)) || '').replace(/^ps5-/, '');
  if (why && has(`ps5.err.${why}`)) return t(`ps5.err.${why}`);
  if (e && e.code === 'offline') return t('covers.offline.server');
  return (e && e.message) || t('covers.error');
}

function normSettings(s) {
  s = s || {};
  return {
    customTilesOn: !!s.customTilesOn, customBgOn: !!s.customBgOn, logoOn: !!s.logoOn,
    tileVertical: !!s.tileVertical, focusShape: String(s.focusShape || ''),
    customTileChoice: String(s.customTileChoice || ''), customBgChoice: String(s.customBgChoice || ''),
  };
}

function img(src, cls) {
  const i = h('img', { src, alt: '', loading: 'lazy', decoding: 'async', draggable: 'false', class: cls });
  i.addEventListener('error', () => i.classList.add('bad'));
  i.addEventListener('load', () => i.parentElement && i.parentElement.classList.add('loaded'));
  return i;
}

const initial = g => String(g.name || g.id || '?').trim().charAt(0).toUpperCase();

export function renderCovers(root) {
  let alive = true, loading = false;
  const at = ps5Address();
  const S = {
    phase: 'loading',           // loading | unset | error | empty | ready
    error: '', games: [], lists: { tiles: [], bgs: [] }, base: null, staged: null,
    sgdb: false, applying: false, upload: null, detailOpen: false,
  };
  let upBar = null;

  // ---------------------------------------------------------------- shell
  const search = h('input', { class: 'input', type: 'search', placeholder: t('covers.search'), value: memo.query, 'aria-label': t('covers.search') });
  const spaceSeg = h('div', { class: 'seg', role: 'group', 'aria-label': t('covers.title') });
  const tools = h('div', { class: 'lib-tools' }, h('div', { class: 'search' }, icon('search'), search), spaceSeg,
    btn('', { icon: 'refresh', iconOnly: true, kind: 'subtle', title: t('covers.reload'), onClick: () => load(true) }));
  const head = h('div', { class: 'lib-head cv-head' }, h('div', null, h('h1', null, t('covers.title')), h('p', null, t('covers.subtitle')), h('p', { class: 'cv-allnote' }, t('covers.allTitles'))), tools);
  const switches = h('div', { class: 'cv-switches' });
  const grid = h('div', { class: 'cv-grid' });
  const gamesBox = h('div', { class: 'cv-games' }, grid);
  const detail = h('aside', { class: 'cv-detail', 'aria-label': t('covers.title') });
  const body = h('div', { class: 'cv-body' }, gamesBox, detail);
  const state = h('div', { class: 'cv-state' });
  const bar = h('div', { class: 'cv-bar', hidden: true, role: 'region', 'aria-live': 'polite' });
  const el = h('div', { class: 'cv fade-in' }, head, switches, body, state, bar);
  root.replaceChildren(el);

  // ---------------------------------------------------------------- derived data
  const visible = () => M.listGames(S.games, { space: memo.space, query: memo.query });
  const selGame = () => S.games.find(g => String(g.id).toUpperCase() === memo.sel) || null;
  const mapOf = k => M.parseChoices(S.staged[M.FORMATS[k].kind === 'bg' ? 'customBgChoice' : 'customTileChoice']);
  const choiceKeyOf = k => (M.FORMATS[k].kind === 'bg' ? 'customBgChoice' : 'customTileChoice');
  const dirty = () => S.base && S.staged && Object.keys(M.changedSettings(S.base, S.staged)).length > 0;
  const wide = () => matchMedia('(min-width: 901px)').matches;

  function changeCount() {
    const ids = new Set();
    for (const key of ['customTileChoice', 'customBgChoice']) {
      for (const src of [S.base, S.staged]) for (const k of Object.keys(M.parseChoices(src && src[key]))) ids.add(k.split('/')[0]);
    }
    let n = 0;
    for (const id of ids) if (M.gameChanged(id, S.base, S.staged)) n++;
    for (const f of ['customTilesOn', 'customBgOn', 'logoOn']) if (!!S.base[f] !== !!S.staged[f]) n++;
    return n;
  }

  // ---------------------------------------------------------------- loading
  async function load(manual) {
    if (loading) return;
    if (!app.ps5.cfg || !app.ps5.cfg.host) { S.phase = 'unset'; drawPhase(); return; }
    loading = true;
    if (!S.base || manual) { S.phase = S.base ? S.phase : 'loading'; drawPhase(); }
    try {
      const [g, c, k] = await Promise.all([api.ps5Games(), api.covers(), api.sgdb().catch(() => ({ set: false }))]);
      if (!alive) return;
      if (g && g.ok === false) throw failFrom(g);
      if (c && c.ok === false) throw failFrom(c);
      S.games = (g && g.games) || [];
      S.lists = { tiles: (c && c.tiles) || [], bgs: (c && c.bgs) || [] };
      S.sgdb = !!(k && k.set);
      const fresh = normSettings(c && c.settings);
      const clean = !S.staged || !dirty();
      S.base = fresh;
      if (clean) S.staged = { ...fresh };
      // changes made before you left this view come back when the console still has the same settings
      if (memo.pending && memo.pending.at === at && !Object.keys(M.changedSettings(memo.pending.base, fresh)).length) S.staged = { ...fresh, ...memo.pending.staged };
      memo.pending = null;
      S.phase = S.games.length ? 'ready' : 'empty';
      ensureSel();
    } catch (e) {
      if (!alive) return;
      S.phase = 'error'; S.error = describe(e);
    } finally { loading = false; }
    if (!alive) return;
    drawPhase(); drawAll();
  }

  async function refreshLists() {
    try {
      const c = await api.covers();
      if (!alive || !c || c.ok === false) return;
      S.lists = { tiles: c.tiles || [], bgs: c.bgs || [] };
      S.base = normSettings(c.settings);
    } catch { /* the lists stay as they are */ }
    if (alive) drawAll();
  }

  function ensureSel() {
    if (selGame()) return;
    memo.sel = '';
    const first = wide() ? visible()[0] : null;
    if (first) memo.sel = String(first.id).toUpperCase();
  }

  // ---------------------------------------------------------------- phases
  function stateCard(art, title, text, ...actions) {
    return h('div', { class: 'empty' }, h('div', { class: 'art' }, icon(art)), h('h2', null, title), text && h('p', null, text), actions.length > 0 && h('div', { class: 'row', style: { flexWrap: 'wrap', justifyContent: 'center' } }, actions));
  }

  function drawPhase() {
    const ready = S.phase === 'ready';
    body.hidden = !ready; switches.hidden = !ready; tools.hidden = !ready; state.hidden = ready;
    if (ready) { state.replaceChildren(); return; }
    if (S.phase === 'loading') {
      state.replaceChildren(h('div', { class: 'cv-body cv-skel', 'aria-hidden': 'true' },
        h('div', { class: 'cv-grid' }, Array.from({ length: 12 }, () => h('div', { class: 'skeleton tile' }))),
        h('div', { class: 'skeleton panel' })));
    } else if (S.phase === 'unset') {
      state.replaceChildren(stateCard('wifi', t('covers.unset.title'), t('covers.unset.text'),
        btn(t('covers.connect'), { kind: 'primary', icon: 'wifi', onClick: () => openSettings('ps5') })));
    } else if (S.phase === 'error') {
      state.replaceChildren(stateCard('warn', t('covers.offline.title'), S.error,
        btn(t('covers.retry'), { kind: 'primary', icon: 'refresh', onClick: () => load(true) }),
        btn(t('covers.connect'), { icon: 'wifi', onClick: () => openSettings('ps5') })));
    } else {
      state.replaceChildren(stateCard('image', t('covers.nogames.title'), t('covers.nogames.text'),
        btn(t('covers.reload'), { kind: 'primary', icon: 'refresh', onClick: () => load(true) })));
    }
    bar.hidden = true; el.classList.remove('has-bar');
  }

  function drawAll() {
    if (S.phase !== 'ready') return;
    drawSpace(); drawSwitches(); drawGrid(); drawDetail(); drawBar();
  }

  // ---------------------------------------------------------------- header strip
  function drawSpace() {
    spaceSeg.replaceChildren(...['game', 'media'].map(sp => h('button', {
      type: 'button', 'aria-pressed': String(memo.space === sp),
      onClick: () => { memo.space = sp; drawSpace(); drawGrid(); },
    }, t(`covers.space.${sp}`))));
  }

  function drawSwitches() {
    const mk = (key, label) => {
      const input = h('input', { type: 'checkbox', role: 'switch', checked: !!S.staged[key], onChange: e => { S.staged[key] = e.target.checked; drawGrid(); drawBar(); drawDetail(); } });
      return h('label', { class: 'cv-sw', 'data-tip': t(`${label}.tip`) },
        h('span', { class: 'switch' }, input, h('span', { class: 'track' }), h('span', { class: 'thumb' })), h('span', null, t(label)));
    };
    switches.replaceChildren(h('span', { class: 'lead' }, t('covers.onHome')),
      mk('customTilesOn', 'covers.on.tiles'), mk('customBgOn', 'covers.on.bg'), mk('logoOn', 'covers.on.logo'));
  }

  // ---------------------------------------------------------------- games grid
  function select(id) {
    memo.sel = id; S.detailOpen = true;
    el.classList.add('has-sel');
    markSel(); drawDetail();
  }
  function markSel() { for (const b of grid.children) if (b.dataset && b.dataset.id) { const on = b.dataset.id === memo.sel; b.classList.toggle('on', on); b.setAttribute('aria-pressed', String(on)); } }
  function closeDetail() { S.detailOpen = false; el.classList.remove('has-sel'); }

  function gameTile(g) {
    const id = String(g.id).toUpperCase(), row = M.rowFormat(S.staged);
    const shown = M.shownPicture(row, S.lists, M.parseChoices(S.staged.customTileChoice), id, !!S.staged.customTilesOn);
    const total = M.FORMAT_KEYS.reduce((n, k) => n + M.picturesOf(S.lists, k, id).length, 0);
    const on = memo.sel === id;
    return h('button', { class: cx('cv-game', on && 'on'), type: 'button', 'aria-pressed': String(on), 'data-id': id, onClick: () => select(id) },
      h('span', { class: 'art' }, h('span', { class: 'ph' }, initial(g)),
        shown ? img(api.coverUrl('tile', shown.file)) : g.icon ? img(api.ps5IconUrl(g.icon)) : null,
        M.gameChanged(id, S.base, S.staged) && h('i', { class: 'chg', 'data-tip': t('covers.unsaved') }),
        total > 0 && h('span', { class: 'cnt', 'data-tip': t('covers.count', { n: total }) }, icon('image', 12), String(total))),
      h('span', { class: 'nm ellipsis' }, g.name || id));
  }

  function drawGrid() {
    const list = visible();
    grid.style.setProperty('--cv-ar', M.rowFormat(S.staged) === 'v' ? '2 / 3' : '1 / 1');
    grid.replaceChildren(...(list.length ? list.map(gameTile) : [h('div', { class: 'cv-none' }, S.games.length ? t('covers.nomatch') : t('covers.nogames.text'))]));
  }

  grid.addEventListener('keydown', e => {
    if (!e.key.startsWith('Arrow')) return;
    const tiles = [...grid.querySelectorAll('.cv-game')], i = tiles.indexOf(document.activeElement);
    if (i < 0) return;
    const cols = tiles.filter(x => x.offsetTop === tiles[0].offsetTop).length || 1;
    const d = { ArrowLeft: -1, ArrowRight: 1, ArrowUp: -cols, ArrowDown: cols }[e.key];
    if (tiles[i + d]) { e.preventDefault(); tiles[i + d].focus(); }
  });

  el.addEventListener('keydown', e => { if (e.key === 'Escape' && S.detailOpen && !wide() && !e.defaultPrevented) closeDetail(); });

  let typing = 0;
  search.addEventListener('input', () => { clearTimeout(typing); typing = setTimeout(() => { memo.query = search.value; drawGrid(); }, 120); });

  // ---------------------------------------------------------------- one game
  function pick(k, id, n) {
    const key = choiceKeyOf(k);
    S.staged[key] = M.serializeChoices(M.choose(k, id, n, M.picturesOf(S.lists, k, id), mapOf(k)));
    drawGrid(); drawDetail(); drawBar();
  }

  function originalCell(g, k, on) {
    const own = (k === 'sq' || k === 'v' || k === 'st') && g.icon;
    return h('div', { class: cx('cv-pic orig', on && 'on') },
      h('button', { class: 'pick', type: 'button', 'aria-pressed': String(on), onClick: () => pick(k, String(g.id).toUpperCase(), 0) },
        own ? img(api.ps5IconUrl(g.icon)) : h('span', { class: 'none' }, icon(k === 'lg' ? 'eyeOff' : 'image', 22)),
        h('span', { class: 'cap' }, t(k === 'lg' ? 'covers.original.logo' : k === 'bg' ? 'covers.original.bg' : 'covers.original')),
        on && h('span', { class: 'ck' }, icon('check', 14))));
  }

  function pictureCell(g, k, p, on) {
    const F = M.FORMATS[k], id = String(g.id).toUpperCase();
    return h('div', { class: cx('cv-pic', on && 'on') },
      h('button', { class: 'pick', type: 'button', 'aria-pressed': String(on), 'aria-label': `#${p.n}`, onClick: () => pick(k, id, p.n) },
        img(api.coverUrl(F.kind, p.file)), h('span', { class: 'cap' }, `#${p.n}`), on && h('span', { class: 'ck' }, icon('check', 14))),
      h('button', { class: 'del', type: 'button', 'aria-label': t('covers.delete'), 'data-tip': t('covers.delete'), onClick: () => removePicture(k, g, p) }, icon('trash', 15)));
  }

  function uploadCell() {
    upBar = h('i');
    return h('div', { class: 'cv-pic up' }, h('div', { class: 'wait' }, h('span', { class: 'spinner' }), h('span', { class: 'cap' }, t('covers.sending')), h('div', { class: 'progress' }, upBar)));
  }

  function drawDetail() {
    const g = selGame();
    upBar = null;
    if (!g) {
      detail.replaceChildren(h('div', { class: 'cv-empty' }, h('div', { class: 'art' }, icon('image')), h('p', null, t('covers.select'))));
      return;
    }
    const id = String(g.id).toUpperCase(), k = memo.fmt, F = M.FORMATS[k];
    const pics = M.picturesOf(S.lists, k, id), map = mapOf(k), n = M.choiceOf(k, map, id);
    const selN = !pics.length || n === 0 ? 0 : (pics.find(p => p.n === n) || pics[0]).n;
    const flagKey = M.flagOf(k), flagOn = M.flagOn(k, S.staged), role = flagOn ? M.roleOf(k, S.staged) : '';
    const cells = [originalCell(g, k, selN === 0), ...pics.map(p => pictureCell(g, k, p, p.n === selN))];
    if (S.upload && S.upload.id === id && S.upload.k === k) cells.push(uploadCell());

    mount(detail,
      h('div', { class: 'cv-dhead' },
        btn('', { icon: 'chevL', iconOnly: true, kind: 'ghost', size: 'sm', title: t('covers.back'), cls: 'cv-back', onClick: closeDetail }),
        h('span', { class: 'ico' }, h('span', { class: 'ph' }, initial(g)), g.icon ? img(api.ps5IconUrl(g.icon)) : null),
        h('div', { class: 'grow' }, h('b', { class: 'ellipsis' }, g.name || id), h('small', { class: 'dim mono' }, id))),
      h('div', { class: 'cv-fmts', role: 'group', 'aria-label': t('covers.formats') }, M.FORMAT_KEYS.map(fk => {
        const c = M.picturesOf(S.lists, fk, id).length;
        return h('button', { class: cx('chip', fk === k && 'on'), type: 'button', 'aria-pressed': String(fk === k), onClick: () => { memo.fmt = fk; drawDetail(); } },
          t(`covers.format.${fk}`), c > 0 && h('small', null, String(c)));
      })),
      h('div', { class: 'cv-info' },
        h('span', { class: 'badge' }, F.ratio), h('span', { class: 'dim' }, k === 'lg' ? t('covers.size.logo') : `${F.w} × ${F.h}`),
        h('span', { class: cx('role', role && 'used') }, t(`covers.role.${role || 'none'}`))),
      !flagOn && h('div', { class: 'hint-box warn' }, icon('warn'), h('div', { class: 'grow' }, t(`covers.off.${FLAG_NOTE[flagKey]}`)),
        btn(t('covers.turnOn'), { size: 'sm', onClick: () => { S.staged[flagKey] = true; drawSwitches(); drawGrid(); drawDetail(); drawBar(); } })),
      h('div', { class: cx('cv-gal', `f-${k}`) }, cells),
      !pics.length && h('p', { class: 'cv-hint' }, t('covers.empty.pics')),
      h('div', { class: 'cv-actions' },
        btn(t('covers.add'), { kind: 'primary', icon: 'plus', onClick: async () => { const f = await pickFiles('image/*', true); if (f.length) await addFiles(f, k); } }),
        btn(t('covers.sgdb'), { icon: 'search', onClick: () => openSteamGrid(g, k) }),
        k !== 'lg' && btn(t('covers.template'), { icon: 'export', kind: 'ghost', tip: t('covers.template.tip'), onClick: () => downloadTemplate(k) })),
      k === 'lg' && h('p', { class: 'ctl-note' }, t('covers.logo.note')),
      h('p', { class: 'ctl-note' }, t('covers.dropHint')),
      h('div', { class: 'cv-dropmsg' }, icon('import'), t('covers.drop')));
  }

  // Pictures dropped on this view go to the selected game. The window's own drop import (.ztheme) must not see
  // them, so while this view is open the file drags are taken in the capture phase.
  const isFiles = e => e.dataTransfer && [...e.dataTransfer.types].includes('Files');
  const canDrop = () => S.phase === 'ready' && !!selGame() && detail.offsetParent !== null;
  const inside = e => el.contains(e.target);
  const lights = on_ => detail.classList.toggle('drop', on_);
  const dnd = {
    dragenter(e) { if (!isFiles(e)) return; e.stopPropagation(); e.preventDefault(); lights(inside(e) && canDrop()); },
    dragover(e) {
      if (!isFiles(e)) return;
      e.stopPropagation(); e.preventDefault();
      const ok = inside(e) && canDrop();
      e.dataTransfer.dropEffect = ok ? 'copy' : 'none';
      lights(ok);
    },
    dragleave(e) { if (!isFiles(e)) return; e.stopPropagation(); if (!e.relatedTarget || !el.contains(e.relatedTarget)) lights(false); },
    drop(e) {
      if (!isFiles(e)) return;
      e.stopPropagation(); e.preventDefault(); lights(false);
      if (!inside(e)) return;
      if (!canDrop()) { toast(t('covers.dropFirst'), { kind: 'info' }); return; }
      addFiles([...e.dataTransfer.files]);
    },
  };
  for (const [type, fn] of Object.entries(dnd)) window.addEventListener(type, fn, true);

  // ---------------------------------------------------------------- adding, deleting
  const cropOpts = k => {
    const F = M.FORMATS[k], name = t(`covers.format.${k}`);
    return {
      outW: F.w, outH: F.h, title: t('covers.crop.title', { format: name }), background: '#1a1b20', allowAlpha: F.kind === 'tile',
      help: (w, hh) => t('covers.crop.help', { w, h: hh, out: `${F.w} × ${F.h}` }),
      alphaLabel: t('covers.crop.alpha'), alphaNote: t('covers.crop.alpha.note'),
    };
  };

  async function addFiles(files, k = memo.fmt) {
    const g = selGame();
    if (!g) return;
    for (const f of files) {
      if (!alive) break; /* left the view: no crop dialogs over another page */
      if (!IMAGE_FILE.test(f.name) && !/^image\//.test(f.type)) { toast(t('covers.notImage', { name: f.name }), { kind: 'warn' }); continue; }
      if (f.size > MAX_FILE) { toast(t('covers.tooBig', { name: f.name }), { kind: 'warn' }); continue; }
      await addBlob(f, k, g);
    }
  }

  /** crop (or trim, for a logo) and upload; true when the picture is on the console */
  async function addBlob(src, k, g) {
    let blob;
    try { blob = k === 'lg' ? await logoImage(src) : await cropImage(src, cropOpts(k)); }
    catch { toast(t('covers.decodeFail'), { kind: 'err' }); return false; }
    if (!blob) return false;
    return uploadBlob(k, g, blob);
  }

  async function uploadBlob(k, g, blob) {
    const F = M.FORMATS[k], id = String(g.id).toUpperCase();
    // a number that was used (and deleted) in this session is not handed out again: the home screen caches by name
    const n = Math.max(M.nextNumber(S.lists, k, id), (memo.used[usedKey(k, id)] || 0) + 1);
    const name = M.fileName(id, k, n, blob.type === 'image/jpeg' ? 'jpg' : 'png');
    memo.used[usedKey(k, id)] = n;      // taken from now on: a second picture may come while this one is on its way
    memo.fmt = k;
    const mine = S.upload = { id, k, name };
    drawDetail();
    try {
      const r = await api.uploadCover(F.kind, name, blob, p => { if (upBar) upBar.style.width = `${Math.round(p * 100)}%`; });
      if (!alive) return false; /* left the view while the upload ran */
      if (r && r.ok === false) throw failFrom(r);
      S.lists[F.kind === 'bg' ? 'bgs' : 'tiles'].push(name);
      if (S.upload === mine) S.upload = null;
      pick(k, id, n);
      toast(t('covers.added'), { kind: 'ok' });
      refreshLists();
      return true;
    } catch (e) {
      if (!alive) return false;
      if (S.upload === mine) S.upload = null;
      drawDetail();
      toast(t('covers.upload.fail', { message: describe(e) }), { kind: 'err' });
      return false;
    }
  }

  async function removePicture(k, g, p) {
    const F = M.FORMATS[k], id = String(g.id).toUpperCase();
    const ok = await confirmDialog({ title: t('covers.delete.title'), message: t('covers.delete.confirm', { file: p.file }), confirmLabel: t('covers.delete'), danger: true, icon: 'trash' });
    if (!ok || !alive) return;
    try {
      const r = await api.deleteCover(F.kind, p.file);
      if (!alive) return;
      if (r && r.ok === false) throw failFrom(r);
    } catch (e) { if (alive) toast(t('covers.delete.fail', { message: describe(e) }), { kind: 'err' }); return; }
    const list = F.kind === 'bg' ? S.lists.bgs : S.lists.tiles;
    const i = list.indexOf(p.file);
    if (i >= 0) list.splice(i, 1);
    memo.used[usedKey(k, id)] = Math.max(memo.used[usedKey(k, id)] || 0, p.n);
    const key = choiceKeyOf(k);
    S.staged[key] = M.serializeChoices(M.afterDelete(k, id, p.n, M.parseChoices(S.staged[key])));
    drawGrid(); drawDetail(); drawBar();
    toast(t('covers.deleted'), { kind: 'ok' });
    refreshLists();
  }

  async function openSteamGrid(g, k) {
    await openSgdb({
      game: { id: g.id, name: g.name }, format: k, hasKey: S.sgdb,
      onKey: set => { S.sgdb = set; },
      onPick: (blob, fk) => addBlob(blob, fk, g),
    });
  }

  // ---------------------------------------------------------------- apply
  function drawBar() {
    if (S.phase !== 'ready') return;
    const n = dirty() ? changeCount() : 0;
    bar.hidden = !n && !S.applying;
    el.classList.toggle('has-bar', !bar.hidden);
    if (bar.hidden) return;
    bar.replaceChildren(
      h('span', { class: 'dot warn' }), h('span', { class: 'msg' }, t('covers.changes', { n: Math.max(1, n) })),
      btn(t('covers.discard'), { size: 'sm', kind: 'ghost', disabled: S.applying, onClick: () => { S.staged = { ...S.base }; drawAll(); } }),
      btn(t('covers.apply'), { size: 'sm', kind: 'primary', icon: 'send', disabled: S.applying, cls: S.applying ? 'busy' : '', onClick: apply }));
  }

  async function apply() {
    const patch = M.changedSettings(S.base, S.staged);
    if (!Object.keys(patch).length || S.applying) return;
    S.applying = true; drawBar();
    const sent = { ...S.staged };
    try {
      const r = await api.saveCoverSettings(patch);
      if (!alive) return;
      if (r && r.ok === false) throw failFrom(r);
      S.base = normSettings(r && r.settings ? r.settings : sent);
      /* picks made while the request ran stay staged on top of the new state */
      S.staged = { ...S.base, ...M.changedSettings(sent, S.staged) };
      toast(r && r.reloaded === false ? t('covers.applied.noReload') : t('covers.applied'), { kind: 'ok' });
    } catch (e) { if (alive) toast(t('covers.apply.fail', { message: describe(e) }), { kind: 'err' }); }
    if (!alive) return;
    S.applying = false;
    drawAll();
  }

  // ---------------------------------------------------------------- start
  drawPhase();
  const off = on('ps5', () => {
    if (ps5Address() !== at) { app.redraw(); return; } /* another console: its games and settings, never the old ones */
    if ((S.phase === 'unset' || S.phase === 'error') && app.ps5.cfg.host && app.ps5.status !== 'checking') load();
  });
  load();

  return () => {
    alive = false; off(); clearTimeout(typing);
    for (const [type, fn] of Object.entries(dnd)) window.removeEventListener(type, fn, true);
    memo.query = search.value;
    if (S.base && S.staged && dirty() && ps5Address() === at) memo.pending = { base: S.base, staged: S.staged, at };
  };
}
