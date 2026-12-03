// Home screen view: the tiles of the PS5 home screen through Home Hider (hide, rename, move to another tab, order)
// and the live wallpaper of LiveShell. Every change is made on the console right away; nothing goes into a theme.

import { h, cx, mount, formatBytes } from '../util.js';
import { icon } from '../icons.js';
import { t, has } from '../i18n.js';
import { api } from '../api.js';
import { app, on } from '../state.js';
import { btn, toast, confirmDialog, openDialog, menu } from '../ui/kit.js';
import { openSettings, pickFiles } from './dialogs.js';
import * as M from '../home-model.js';

const HH_URL = 'https://github.com/Euphoric-Dev/HomeHider';
const LS_URL = 'https://github.com/ZiZc3/LiveShell';
const OFFLINE = new Set(['unreachable', 'timeout', 'connection-lost']);

// what the view remembers while you are somewhere else
const memo = { filter: 'all', query: '' };

class Fail extends Error {
  constructor(reason, message, r) { super(message || reason); this.reason = reason; this.host = r && r.host; this.port = r && r.port; }
}
const failFrom = r => new Fail((r && r.reason) || 'failed', r && r.message, r);
const check = r => { if (r && r.ok === false) throw failFrom(r); return r; };
function describe(e) {
  if (e && e.reason === 'rejected' && e.message) return e.message;          // Home Hider's own words
  const why = String((e && (e.reason || e.code)) || '').replace(/^ps5-/, '');
  if (why && has(`ps5.err.${why}`)) return t(`ps5.err.${why}`);
  if (e && e.code === 'offline') return t('covers.offline.server');
  return (e && e.message) || t('covers.error');
}

const initial = e => String(e.name || e.id || '?').trim().charAt(0).toUpperCase();
const badge = (kind, text, tip) => h('span', { class: cx('badge', kind), 'data-tip': tip }, text);
function img(src, cls) {
  const i = h('img', { src, alt: '', loading: 'lazy', decoding: 'async', draggable: 'false', class: cls });
  i.addEventListener('error', () => i.classList.add('bad'));
  i.addEventListener('load', () => i.parentElement && i.parentElement.classList.add('loaded'));
  return i;
}
const link = (href, text) => h('a', { href, target: '_blank', rel: 'noopener noreferrer' }, text);

export function renderHome(root, startTab = 'tiles') {
  let alive = true, loading = false, pollTimer = 0, typing = 0;
  let tab = startTab === 'live' ? 'live' : 'tiles';
  const S = {
    phase: 'loading',             // loading | unset | error | ready
    fail: null, home: null, live: null, liveFail: null, livePolls: 0, liveBusy: false,
    ordering: false, pending: null, saving: false, dirty: false, busy: new Set(), uploads: [],
  };

  // ---------------------------------------------------------------- shell
  const tabSeg = h('div', { class: 'seg hm-tabs', role: 'tablist', 'aria-label': t('home.title') });
  const tools = h('div', { class: 'lib-tools' }, tabSeg,
    btn('', { icon: 'refresh', iconOnly: true, kind: 'subtle', title: t('home.reload'), onClick: () => load(true) }));
  const head = h('div', { class: 'lib-head hm-head' }, h('div', null, h('h1', null, t('home.title')), h('p', null, t('home.subtitle'))), tools);
  const body = h('div', { class: 'hm-body' });
  const bar = h('div', { class: 'cv-bar hm-bar', hidden: true, role: 'region', 'aria-live': 'polite' });
  const el = h('div', { class: 'hm fade-in' }, head, body, bar);
  root.replaceChildren(el);

  // the tiles pane keeps its search field, so typing never loses the focus
  const search = h('input', { class: 'input', type: 'search', placeholder: t('home.search'), value: memo.query, 'aria-label': t('home.search') });
  const chips = h('div', { class: 'hm-chips', role: 'group', 'aria-label': t('home.filter') });
  const actions = h('div', { class: 'hm-actions' });
  const listBox = h('div', { class: 'hm-lists' });
  const tilesPane = h('div', { class: 'hm-pane' },
    h('div', { class: 'hm-toolbar' }, h('div', { class: 'search' }, icon('search'), search), actions),
    chips, h('p', { class: 'hm-note' }, icon('info', 15), h('span', null, t('home.note'))), listBox, h('div', { class: 'hm-credit' }));

  search.addEventListener('input', () => { clearTimeout(typing); typing = setTimeout(() => { memo.query = search.value; drawList(); }, 120); });

  // ---------------------------------------------------------------- loading
  async function load(manual) {
    if (loading) return;
    if (!app.ps5.cfg || !app.ps5.cfg.host) { S.phase = 'unset'; draw(); return; }
    loading = true;
    if (!S.home) { S.phase = 'loading'; draw(); }
    try {
      const r = check(await api.home());
      if (!alive) return;
      S.home = r; S.fail = null; S.phase = 'ready';
      if (tab === 'live' || manual) await loadLive();
    } catch (e) {
      if (!alive) return;
      S.phase = 'error'; S.fail = e;
    } finally { loading = false; }
    if (alive) draw();
  }

  async function reloadHome() {
    try { const r = check(await api.home()); if (alive) S.home = r; } catch { /* the list stays as it is */ }
  }

  async function loadLive() {
    try {
      const r = check(await api.live());
      if (!alive) return;
      S.live = r; S.liveFail = null;
    } catch (e) { if (alive) S.liveFail = e; }
    if (alive) poll();
  }

  // a live wallpaper that was just switched on needs a few seconds to start
  function poll() {
    clearTimeout(pollTimer);
    const l = S.live;
    if (l && l.running) S.livePolls = 0;
    if (tab !== 'live' || !l || !l.enabled || l.running || S.livePolls >= 30) return;
    pollTimer = setTimeout(async () => { S.livePolls++; await loadLive(); if (alive && tab === 'live') drawBody(); }, 2000);
  }

  // ---------------------------------------------------------------- drawing
  function draw() { drawTabs(); drawBody(); drawBar(); }

  function drawTabs() {
    tools.hidden = S.phase !== 'ready';
    tabSeg.replaceChildren(...[['tiles', 'tiles', 'home.tab.tiles'], ['live', 'video', 'home.tab.live']].map(([k, ic, label]) => h('button', {
      type: 'button', role: 'tab', 'aria-selected': String(tab === k), 'aria-pressed': String(tab === k),
      onClick: () => switchTab(k),
    }, icon(ic), t(label))));
  }

  function switchTab(k) {
    if (tab === k) return;
    tab = k;
    history.replaceState(null, '', k === 'live' ? '#/home/live' : '#/home');
    drawTabs(); drawBody(); drawBar();
    if (k === 'live' && !S.live && !S.liveFail) loadLive().then(() => { if (alive && tab === 'live') drawBody(); });
    else poll();
  }

  function stateCard(art, title, text, ...acts) {
    return h('div', { class: 'empty' }, h('div', { class: 'art' }, icon(art)), h('h3', null, title), text && h('p', null, text),
      acts.length > 0 && h('div', { class: 'row', style: { flexWrap: 'wrap', justifyContent: 'center' } }, acts));
  }
  const retryBtn = () => btn(t('covers.retry'), { kind: 'primary', icon: 'refresh', onClick: () => load(true) });

  function failCard(e) {
    const host = e.host || (app.ps5.cfg && app.ps5.cfg.host) || '?', port = e.port || 8090;
    if (OFFLINE.has(e.reason)) {
      return stateCard('warn', t('home.off.title'), t('home.off.text', { host, port }), retryBtn(),
        h('a', { class: 'btn', href: HH_URL, target: '_blank', rel: 'noopener noreferrer' }, icon('link'), h('span', null, t('home.off.get'))),
        btn(t('covers.connect'), { icon: 'wifi', kind: 'ghost', onClick: () => openSettings('ps5') }));
    }
    if (e.reason === 'not-homehider' || e.reason === 'bad-response') return stateCard('warn', t('home.other.title'), t('home.other.text', { port }), retryBtn());
    return stateCard('warn', t('home.error.title'), describe(e), retryBtn(), btn(t('covers.connect'), { icon: 'wifi', kind: 'ghost', onClick: () => openSettings('ps5') }));
  }

  function drawBody() {
    if (S.phase === 'loading') {
      mount(body, h('div', { class: 'hm-skel', 'aria-hidden': 'true' }, h('div', { class: 'skeleton bar' }), Array.from({ length: 8 }, () => h('div', { class: 'skeleton row' }))));
    } else if (S.phase === 'unset') {
      mount(body, stateCard('wifi', t('home.unset.title'), t('home.unset.text'), btn(t('covers.connect'), { kind: 'primary', icon: 'wifi', onClick: () => openSettings('ps5') })));
    } else if (S.phase === 'error') {
      mount(body, failCard(S.fail));
    } else if (tab === 'live') {
      mount(body, ...drawLive());
    } else if (!S.home.db.ok) {
      mount(body, stateCard('warn', t('home.db.title'), t('home.db.text', { error: S.home.db.error || '?' }), retryBtn()));
    } else if (S.ordering) {
      mount(body, ...drawOrder());
    } else {
      if (tilesPane.parentNode !== body) mount(body, tilesPane);
      drawTiles();
    }
  }

  // ---------------------------------------------------------------- tiles
  const all = () => M.entries(S.home);
  const moved = () => (S.home && S.home.moved) || {};
  const folderName = id => { const f = ((S.home && S.home.folders) || []).find(x => x.id === id); return f ? f.name : id; };

  function drawTiles() {
    const list = all(), c = M.counts(list, moved());
    chips.replaceChildren(...M.FILTERS.filter(f => f !== 'changed' || c.changed || memo.filter === 'changed').map(f => h('button', {
      class: cx('chip', memo.filter === f && 'on'), type: 'button', 'aria-pressed': String(memo.filter === f),
      onClick: () => { memo.filter = f; drawTiles(); },
    }, t(`home.filter.${f}`), h('small', null, String(c[f])))));
    const userHidden = list.some(e => e.type === 'tile' && e.t.hidden && e.t.onList);
    actions.replaceChildren(
      userHidden && btn(t('home.showAll'), { icon: 'eye', size: 'sm', kind: 'ghost', disabled: S.busy.has('*'), onClick: showAll }),
      btn(t('home.order.edit'), { icon: 'sliders', size: 'sm', onClick: startOrder }),
      btn(t('home.refresh'), { icon: 'refresh', size: 'sm', kind: 'primary', cls: S.busy.has('*refresh') ? 'busy' : '', disabled: S.busy.has('*refresh'), onClick: refreshHome }));
    tilesPane.lastChild.replaceChildren(icon('info', 14), h('span', null, t('home.credit', { version: S.home.version || '' }), ' ', link(HH_URL, 'github.com/Euphoric-Dev/HomeHider')));
    drawList();
  }

  function drawList() {
    if (S.phase !== 'ready' || tab !== 'tiles' || S.ordering || !S.home.db.ok) return;
    const shown = all().filter(e => M.matches(e, memo.filter, memo.query, moved()));
    const secs = M.sections(shown);
    listBox.replaceChildren(...(secs.length ? secs.map(s => h('section', { class: 'hm-sec' },
      h('h2', { class: 'hm-sec-title' }, t(`home.section.${s.tab}`), h('span', null, String(s.items.length))),
      h('div', { class: 'hm-list' }, s.items.map(tileRow))))
      : [h('div', { class: 'cv-none' }, all().length ? t('home.none') : t('home.empty'))]));
  }

  function picture(e) {
    if (e.type === 'folder') return h('span', { class: 'hm-ico folder' }, icon('folder', 22));
    return h('span', { class: 'hm-ico' }, h('span', { class: 'ph' }, initial(e)), img(api.homeIconUrl(e.id)));
  }

  function tileRow(e) {
    const x = e.t, busy = S.busy.has(e.id), mv = moved();
    const badges = [];
    if (e.type === 'folder') {
      badges.push(badge('accent', t('home.badge.isFolder')), h('span', { class: 'dim' }, t('home.folder.count', { n: e.f.count })));
    } else {
      if (x.kind === 'system') badges.push(badge('', t('home.badge.system')));
      if (x.hidden) badges.push(badge('warn', x.onList ? t('home.badge.hidden') : t('home.badge.hiddenSys'), x.onList ? null : t('home.badge.hiddenSys.tip')));
      if (x.folder) badges.push(badge('', t('home.badge.folder', { name: folderName(x.folder) })));
      if (x.renamed) badges.push(badge('accent', t('home.badge.renamed')));
      if (mv[e.id]) badges.push(badge('accent', t('home.badge.moved')));
      if (x.locked) badges.push(badge('', t('home.badge.locked'), t('home.locked.tip')));
    }
    const acts = e.type === 'folder' ? [h('span', { class: 'dim hm-fnote', 'data-tip': t('home.folder.tip') }, icon('info', 15))] : [
      !x.folder && btn(x.hidden ? t('home.show') : t('home.hide'), {
        icon: x.hidden ? 'eye' : 'eyeOff', size: 'sm', kind: x.hidden ? '' : 'ghost', disabled: busy, cls: 'hm-hide',
        onClick: () => setHidden(e, !x.hidden),
      }),
      btn('', { icon: 'edit', iconOnly: true, size: 'sm', kind: 'ghost', title: t('home.rename'), disabled: busy, onClick: () => rename(e) }),
      moreBtn(e, busy),
    ];
    return h('div', { class: cx('hm-row', x && x.hidden && 'off', busy && 'busy'), 'data-id': e.id }, picture(e),
      h('div', { class: 'hm-info' }, h('b', { class: 'ellipsis' }, e.name),
        h('div', { class: 'hm-meta' }, h('span', { class: 'mono dim' }, e.id), badges)),
      h('div', { class: 'hm-acts' }, acts, busy && h('span', { class: 'spinner' })));
  }

  function moreBtn(e, busy) {
    const x = e.t, fixed = x.locked || !!x.folder;
    const b = btn('', { icon: 'more', iconOnly: true, size: 'sm', kind: 'ghost', title: t('common.more'), disabled: busy, onClick: () => menu(b, [
      { heading: t('home.tabHead') },
      { label: t('home.toGames'), icon: 'controller', disabled: fixed || e.tab === 'games', onClick: () => moveTab(e, 'games') },
      { label: t('home.toMedia'), icon: 'video', disabled: fixed || e.tab === 'media', onClick: () => moveTab(e, 'media') },
      moved()[e.id] ? { label: t('home.toOriginal'), icon: 'reset', onClick: () => moveTab(e, 'reset') } : null,
      fixed ? { label: x.locked ? t('home.locked.tip') : t('home.folder.inside', { name: folderName(x.folder) }), icon: 'info', disabled: true } : null,
      { sep: true },
      { label: t('home.rename'), icon: 'edit', onClick: () => rename(e) },
      x.folder ? null : { label: x.hidden ? t('home.show') : t('home.hide'), icon: x.hidden ? 'eye' : 'eyeOff', onClick: () => setHidden(e, !x.hidden) },
    ].filter(Boolean), { align: 'end' }) });
    return b;
  }

  // ---------------------------------------------------------------- tile actions
  async function act(key, call, okText) {
    S.busy.add(key); drawBody();
    let ok = false;
    try {
      check(await call());
      ok = true;
      if (okText) toast(okText, { kind: 'ok' });
      await reloadHome();
    } catch (e) {
      if (alive) toast(t('home.fail', { message: describe(e) }), { kind: 'err' });
    }
    S.busy.delete(key);
    if (alive) drawBody();
    return ok;
  }

  async function setHidden(e, hidden) {
    if (await act(e.id, () => api.homeHide(e.id, hidden), t(hidden ? 'home.hidden.done' : 'home.shown.done', { name: e.name }))) markDirty();
  }

  async function moveTab(e, to) {
    const text = to === 'reset' ? t('home.moved.back', { name: e.name }) : t('home.moved.done', { name: e.name, tab: t(`home.section.${to}`) });
    if (await act(e.id, () => api.homeTab(e.id, to), text)) markDirty();
  }

  async function showAll() {
    const ok = await confirmDialog({ title: t('home.showAll'), message: t('home.showAll.confirm'), confirmLabel: t('home.showAll'), icon: 'eye' });
    if (ok && await act('*', () => api.homeUnhideAll(), t('home.showAll.done'))) markDirty();
  }

  async function refreshHome() {
    if (await act('*refresh', () => api.homeRefresh(), t('home.refresh.done'))) { S.dirty = false; drawBar(); }
  }

  function markDirty() { S.dirty = true; drawBar(); }

  async function rename(e) {
    let info = null;
    try { info = await api.homeTile(e.id); } catch { info = null; }
    if (!alive) return;
    const known = info && info.ok !== false;
    if (info && info.ok === false && info.reason !== 'not-homehider') { toast(t('home.fail', { message: describe(failFrom(info)) }), { kind: 'err' }); return; }
    if (known && !info.canRename) { toast(t('home.rename.no'), { kind: 'warn', timeout: 6000 }); return; }
    const input = h('input', { class: 'input', value: e.name, maxlength: 64, spellcheck: 'false', autocomplete: 'off' });
    const count = h('span', { class: 'dim hm-count' }, `${e.name.length}/64`);
    const err = h('div', { class: 'field-help', style: { color: 'var(--err)' }, hidden: true });
    input.addEventListener('input', () => { count.textContent = `${input.value.length}/64`; err.hidden = true; });
    async function save(name) {
      let r;
      try { r = await api.homeName(e.id, name); } catch (x) { r = { ok: false, reason: x.code, message: x.message }; }
      if (r && r.ok === false) { err.textContent = describe(failFrom(r)); err.hidden = false; return false; }
      toast(name ? t('home.rename.done') : t('home.rename.reset.done'), { kind: 'ok' });
      await reloadHome();
      if (alive) { drawBody(); markDirty(); }
      return true;
    }
    const dlg = openDialog({
      title: t('home.rename.title'), icon: 'edit', size: 'narrow',
      body: h('div', null, h('label', { class: 'field-label' }, t('home.rename.label')), input,
        h('div', { class: 'row hm-rn' }, h('span', { class: 'field-help grow' }, known && info.renamed && info.origName ? t('home.rename.orig', { name: info.origName }) : t('home.rename.help')), count), err),
      actions: [
        known && info.renamed ? { label: t('home.rename.reset'), kind: 'ghost', icon: 'reset', close: false, onClick: async close => { if (await save('')) close(true); } } : null,
        { label: t('common.cancel'), kind: 'ghost', value: null },
        { label: t('home.rename'), kind: 'primary', close: false, onClick: async close => {
          const v = input.value.trim();
          if (v === e.name) { close(null); return; }
          if (await save(v)) close(true);
        } },
      ].filter(Boolean),
    });
    input.addEventListener('keydown', ev => { if (ev.key === 'Enter') { ev.preventDefault(); dlg.el.querySelector('.dialog-foot .btn.primary').click(); } });
    setTimeout(() => { input.focus(); input.select(); }, 40);
  }

  // ---------------------------------------------------------------- order
  function startOrder() { S.ordering = true; S.pending = null; drawBody(); drawBar(); }

  async function stopOrder() {
    if (S.pending && M.orderChanged(all(), S.pending)) {
      const ok = await confirmDialog({ title: t('home.order.discard.title'), message: t('home.order.discard'), confirmLabel: t('covers.discard'), danger: true });
      if (!ok) return;
    }
    S.ordering = false; S.pending = null;
    if (alive) { drawBody(); drawBar(); }
  }

  function shift(tabName, from, to, focusWhat) {
    const ids = M.orderLists(all(), S.pending || {})[tabName].map(e => e.id);
    if (to < 0 || to >= ids.length || from === to) return;
    S.pending = { ...(S.pending || {}), [tabName]: M.move(ids, from, to) };
    const id = ids[from];
    drawBody(); drawBar();
    const row = body.querySelector(`.hm-row[data-id="${CSS.escape(id)}"]`);
    if (row) {
      const target = focusWhat ? row.querySelector(focusWhat) : row;
      ((target && !target.disabled) ? target : row).focus();
      row.scrollIntoView({ block: 'nearest' });
    }
  }

  function drawOrder() {
    const lists = M.orderLists(all(), S.pending || {});
    const custom = S.home.arrange && S.home.arrange.on;
    const top = h('div', { class: 'hm-ordhead' },
      h('div', { class: 'hint-box' }, icon('info'), h('div', { class: 'grow' }, h('b', null, t('home.order.title')), h('div', null, t('home.order.hint')))),
      h('div', { class: 'row' },
        custom && h('span', { class: 'badge accent' }, t('home.order.custom')),
        custom && btn(t('home.order.auto'), { icon: 'reset', size: 'sm', kind: 'ghost', onClick: autoOrder }),
        btn(t('home.order.done'), { icon: 'check', size: 'sm', onClick: stopOrder })));
    const secs = M.TABS.filter(k => lists[k].length).map(k => h('section', { class: 'hm-sec' },
      h('h2', { class: 'hm-sec-title' }, t(`home.section.${k}`), h('span', null, String(lists[k].length))),
      h('ol', { class: 'hm-list hm-order', 'data-tab': k }, lists[k].map((e, i) => orderRow(e, k, i, lists[k].length)))));
    return [top, ...(secs.length ? secs : [h('div', { class: 'cv-none' }, t('home.order.empty'))])];
  }

  let dragged = null;
  function orderRow(e, k, i, n) {
    const row = h('li', { class: 'hm-row ord', 'data-id': e.id, tabindex: 0, draggable: 'true', 'aria-label': `${i + 1}. ${e.name}` },
      h('span', { class: 'hm-grip', 'aria-hidden': 'true' }, icon('grid', 16)),
      h('span', { class: 'hm-pos' }, String(i + 1)),
      picture(e),
      h('div', { class: 'hm-info' }, h('b', { class: 'ellipsis' }, e.name), h('div', { class: 'hm-meta' }, h('span', { class: 'mono dim' }, e.id), e.type === 'folder' && badge('accent', t('home.badge.isFolder')))),
      h('div', { class: 'hm-acts' },
        btn('', { icon: 'chevU', iconOnly: true, size: 'sm', kind: 'ghost', title: t('home.order.up'), disabled: i === 0 || S.saving, cls: 'up', onClick: () => shift(k, i, i - 1, '.up') }),
        btn('', { icon: 'chevD', iconOnly: true, size: 'sm', kind: 'ghost', title: t('home.order.down'), disabled: i === n - 1 || S.saving, cls: 'down', onClick: () => shift(k, i, i + 1, '.down') })));
    row.addEventListener('keydown', ev => {
      if (ev.target !== row || !ev.altKey) return;
      if (ev.key === 'ArrowUp') { ev.preventDefault(); shift(k, i, i - 1); }
      if (ev.key === 'ArrowDown') { ev.preventDefault(); shift(k, i, i + 1); }
    });
    row.addEventListener('dragstart', ev => {
      dragged = { k, i };
      ev.dataTransfer.effectAllowed = 'move';
      ev.dataTransfer.setData('text/plain', e.id);
      row.classList.add('dragging');
    });
    row.addEventListener('dragend', () => { dragged = null; row.classList.remove('dragging'); clearMarks(); });
    row.addEventListener('dragover', ev => {
      if (!dragged || dragged.k !== k) return;
      ev.preventDefault();
      ev.dataTransfer.dropEffect = 'move';
      const r = row.getBoundingClientRect(), after = ev.clientY > r.top + r.height / 2;
      clearMarks();
      row.classList.add(after ? 'drop-after' : 'drop-before');
    });
    row.addEventListener('drop', ev => {
      if (!dragged || dragged.k !== k) return;
      ev.preventDefault();
      const r = row.getBoundingClientRect(), after = ev.clientY > r.top + r.height / 2;
      const from = dragged.i;
      let to = i + (after ? 1 : 0);
      if (from < to) to--;
      dragged = null; clearMarks();
      shift(k, from, to);
    });
    return row;
  }
  const clearMarks = () => body.querySelectorAll('.drop-before, .drop-after').forEach(x => x.classList.remove('drop-before', 'drop-after'));

  async function saveOrder() {
    const items = M.orderItems(M.orderLists(all(), S.pending || {}));
    S.saving = true; drawBar(); drawBody();
    try {
      check(await api.homeOrder(items));
      toast(t('home.order.saved'), { kind: 'ok' });
      S.ordering = false; S.pending = null; S.dirty = true;
      await reloadHome();
    } catch (e) {
      if (alive) toast(t('home.fail', { message: describe(e) }), { kind: 'err' });
    }
    S.saving = false;
    if (alive) { drawBody(); drawBar(); }
  }

  async function autoOrder() {
    const ok = await confirmDialog({ title: t('home.order.auto'), message: t('home.order.auto.confirm'), confirmLabel: t('home.order.auto'), icon: 'reset' });
    if (!ok) return;
    try {
      check(await api.homeOrderClear());
      toast(t('home.order.auto.done'), { kind: 'ok' });
      S.ordering = false; S.pending = null; S.dirty = true;
      await reloadHome();
    } catch (e) { toast(t('home.fail', { message: describe(e) }), { kind: 'err' }); }
    if (alive) { drawBody(); drawBar(); }
  }

  // ---------------------------------------------------------------- the bar at the bottom
  function drawBar() {
    const ordering = S.phase === 'ready' && tab === 'tiles' && S.ordering;
    const changed = ordering && S.pending && M.orderChanged(all(), S.pending);
    const show = (ordering && (changed || S.saving)) || (S.phase === 'ready' && tab === 'tiles' && !S.ordering && S.dirty);
    bar.hidden = !show;
    el.classList.toggle('has-bar', show);
    if (!show) return;
    if (ordering) {
      bar.replaceChildren(h('span', { class: 'dot warn' }), h('span', { class: 'msg' }, t('home.order.changed')),
        btn(t('covers.discard'), { size: 'sm', kind: 'ghost', disabled: S.saving, onClick: () => { S.pending = null; drawBody(); drawBar(); } }),
        btn(t('home.order.save'), { size: 'sm', kind: 'primary', icon: 'send', disabled: S.saving, cls: S.saving ? 'busy' : '', onClick: saveOrder }));
    } else {
      bar.replaceChildren(h('span', { class: 'dot ok' }), h('span', { class: 'msg' }, t('home.pending')),
        btn(t('home.refresh'), { size: 'sm', kind: 'primary', icon: 'refresh', disabled: S.busy.has('*refresh'), cls: S.busy.has('*refresh') ? 'busy' : '', onClick: refreshHome }),
        btn('', { icon: 'x', iconOnly: true, size: 'sm', kind: 'ghost', title: t('common.close'), onClick: () => { S.dirty = false; drawBar(); } }));
    }
  }

  // ---------------------------------------------------------------- live wallpaper
  function drawLive() {
    if (S.liveFail) return [failCard(S.liveFail)];
    const l = S.live;
    if (!l) return [h('div', { class: 'hm-skel', 'aria-hidden': 'true' }, h('div', { class: 'skeleton hero' }), h('div', { class: 'hm-vids' }, Array.from({ length: 3 }, () => h('div', { class: 'skeleton vid' }))))];
    const current = l.videos.find(v => v.path === l.current);
    const starting = l.enabled && !l.running;
    const status = !l.enabled ? t('live.text') : starting ? (S.livePolls >= 30 ? t('live.slow') : t('live.starting'))
      : current ? t('live.playing', { name: current.name }) : t('live.pick');
    const sw = h('input', { type: 'checkbox', role: 'switch', checked: !!l.enabled, disabled: S.liveBusy, 'aria-label': t('live.switch'), onChange: ev => setPower(ev.target.checked) });
    const hero = h('div', { class: cx('hm-hero', l.running && 'on') },
      h('div', { class: 'art' }, starting && S.livePolls < 30 ? h('span', { class: 'spinner' }) : icon('video')),
      h('div', { class: 'grow' }, h('h3', null, t('live.title')), h('p', null, status)),
      h('label', { class: 'cv-sw' }, h('span', { class: 'switch' }, sw, h('span', { class: 'track' }), h('span', { class: 'thumb' })),
        h('span', null, t(l.enabled ? 'live.on' : 'live.off'))));
    const credit = h('div', { class: 'hm-credit' }, icon('info', 14), h('span', null, t('live.credit', { version: l.version || '' }), ' ', link(LS_URL, 'github.com/ZiZc3/LiveShell')));
    if (!l.enabled || !l.running) return [hero, credit];
    const add = h('button', { class: 'hm-vid add', type: 'button', onClick: async () => { const f = await pickFiles('video/mp4,.mp4', true); if (f.length) addVideos(f); } },
      h('span', { class: 'plus' }, icon('upload', 26)), h('b', null, t('live.add')), h('small', null, t('live.drop')));
    return [hero,
      h('div', { class: 'section-title hm-vtitle' }, h('h2', null, t('live.videos')), h('span', null, String(l.videos.length))),
      h('div', { class: 'hm-vids' }, l.videos.map(v => videoCard(v, v.path === l.current)), S.uploads.map(uploadCard), add),
      !l.videos.length && h('p', { class: 'hm-note' }, icon('info', 15), h('span', null, t('live.none'))),
      h('p', { class: 'hm-note' }, icon('info', 15), h('span', null, t('live.addHint'))),
      credit];
  }

  function videoCard(v, playing) {
    return h('div', { class: cx('hm-vid', playing && 'on') },
      h('div', { class: 'thumb' }, h('span', { class: 'ph' }, icon('video', 30)), img(api.liveThumbUrl(v.path)),
        playing && h('span', { class: 'now' }, icon('play', 12), t('live.inUse'))),
      h('div', { class: 'meta' },
        h('b', { class: 'ellipsis', title: v.name }, v.name),
        h('div', { class: 'hm-meta' }, v.res && badge('', v.res), v.snd && badge('', t('live.sound')), badge(v.internal ? '' : 'accent', v.internal ? t('live.internal') : (v.where || 'USB'))),
        v.why && h('p', { class: 'why' }, icon('warn', 13), v.why)),
      h('div', { class: 'acts' },
        playing ? h('span', { class: 'badge ok' }, t('live.inUse')) : btn(t('live.use'), { size: 'sm', kind: 'primary', icon: 'play', disabled: S.liveBusy, onClick: () => useVideo(v) }),
        v.internal && btn('', { icon: 'trash', iconOnly: true, size: 'sm', kind: 'ghost', title: t('live.delete'), disabled: S.liveBusy, onClick: () => deleteVideo(v) })));
  }

  function uploadCard(u) {
    u.bar = h('i', { style: { width: `${Math.round(u.p * 100)}%` } });
    u.pct = h('small', { class: 'dim' }, `${Math.round(u.p * 100)} %`);
    return h('div', { class: 'hm-vid up' },
      h('div', { class: 'thumb' }, h('div', { class: 'wait' }, h('span', { class: 'spinner' }), h('div', { class: 'progress' }, u.bar), u.pct)),
      h('div', { class: 'meta' }, h('b', { class: 'ellipsis', title: u.name }, u.name), h('small', { class: 'dim' }, t('live.sending', { size: formatBytes(u.size) }))),
      h('div', { class: 'acts' }, btn(t('common.cancel'), { size: 'sm', kind: 'ghost', onClick: () => u.ctl.abort() })));
  }

  async function liveCall(call, okText) {
    S.liveBusy = true; drawBody();
    try {
      check(await call());
      if (okText) toast(okText, { kind: 'ok' });
    } catch (e) { if (alive) toast(t('home.fail', { message: describe(e) }), { kind: 'err' }); }
    S.liveBusy = false;
    S.livePolls = 0;
    await loadLive();
    if (alive && tab === 'live') drawBody();
  }

  const setPower = v => liveCall(() => api.livePower(v), t(v ? 'live.turnedOn' : 'live.turnedOff'));
  const useVideo = v => liveCall(() => api.liveUse(v.path), t('live.used', { name: v.name }));
  async function deleteVideo(v) {
    const ok = await confirmDialog({ title: t('live.delete.title'), message: t('live.delete.confirm', { name: v.name }), confirmLabel: t('live.delete'), danger: true, icon: 'trash' });
    if (ok) await liveCall(() => api.liveDelete(v.path), t('live.deleted'));
  }

  async function addVideos(files) {
    for (const f of files) {
      if (!M.isMp4(f)) { toast(t('live.notMp4', { name: f.name }), { kind: 'warn' }); continue; }
      if (f.size > M.MAX_VIDEO) { toast(t('live.tooBig', { name: f.name }), { kind: 'warn' }); continue; }
      const u = { name: M.videoName(f.name), size: f.size, p: 0, ctl: new AbortController() };
      S.uploads.push(u);
      if (alive && tab === 'live') drawBody();
      try {
        check(await api.liveUpload(u.name, f, p => {
          u.p = p;
          if (u.bar) u.bar.style.width = `${Math.round(p * 100)}%`;
          if (u.pct) u.pct.textContent = `${Math.round(p * 100)} %`;
        }, u.ctl.signal));
        toast(t('live.sent', { name: u.name }), { kind: 'ok' });
      } catch (e) {
        if (e.code !== 'aborted') toast(t('live.upload.fail', { name: u.name, message: describe(e) }), { kind: 'err', timeout: 8000 });
      }
      S.uploads.splice(S.uploads.indexOf(u), 1);
      if (!alive) continue;
      await loadLive();
      if (alive && tab === 'live') drawBody();
    }
  }

  // videos dropped on the live tab go to LiveShell; the window's own drop import (.ztheme) must not see them
  const isFiles = ev => ev.dataTransfer && [...ev.dataTransfer.types].includes('Files');
  const canDrop = () => tab === 'live' && S.phase === 'ready' && S.live && S.live.running;
  const inside = ev => el.contains(ev.target);
  const lights = v => el.classList.toggle('drop', v);
  const dnd = {
    dragenter(ev) { if (!isFiles(ev) || !canDrop()) return; ev.stopPropagation(); ev.preventDefault(); lights(inside(ev)); },
    dragover(ev) {
      if (!isFiles(ev) || !canDrop()) return;
      ev.stopPropagation(); ev.preventDefault();
      ev.dataTransfer.dropEffect = inside(ev) ? 'copy' : 'none';
      lights(inside(ev));
    },
    dragleave(ev) { if (!isFiles(ev) || !canDrop()) return; ev.stopPropagation(); if (!ev.relatedTarget || !el.contains(ev.relatedTarget)) lights(false); },
    drop(ev) {
      if (!isFiles(ev) || !canDrop()) return;
      ev.stopPropagation(); ev.preventDefault(); lights(false);
      if (inside(ev)) addVideos([...ev.dataTransfer.files]);
    },
  };
  for (const [type, fn] of Object.entries(dnd)) window.addEventListener(type, fn, true);
  el.append(h('div', { class: 'hm-dropmsg' }, icon('upload'), t('live.drop')));

  // ---------------------------------------------------------------- start
  draw();
  const off = on('ps5', () => { if ((S.phase === 'unset' || S.phase === 'error') && app.ps5.cfg.host && app.ps5.status !== 'checking') load(); });
  load();

  return () => {
    alive = false; off(); clearTimeout(pollTimer); clearTimeout(typing);
    for (const [type, fn] of Object.entries(dnd)) window.removeEventListener(type, fn, true);
    memo.query = search.value;
  };
}
