// SteamGridDB dialog: find a game, browse its pictures in one format, pick one. The search runs on this PC
// (the local server asks SteamGridDB); the API key is stored here and never leaves for any other place.

import { h, cx } from '../util.js';
import { icon } from '../icons.js';
import { t } from '../i18n.js';
import { api } from '../api.js';
import { openDialog, btn, fieldLabel } from '../ui/kit.js';
import { FORMATS, FORMAT_KEYS } from '../covers-model.js';

const KEY_PAGE = 'https://www.steamgriddb.com/profile/preferences/api';

/**
 * game {id, name}; format = one of FORMAT_KEYS; hasKey = a key is stored already.
 * onKey(bool) is told when the key changes; onPick(blob, formatKey) returns true when the picture was taken
 * (the dialog then closes) and false/throws to stay open.
 */
export function openSgdb({ game, format, hasKey, onKey, onPick }) {
  let fmt = format, set = !!hasKey, showKey = !set;
  let query = game.name || '', games = null, cur = null, page = 0, res = null;
  let busy = '';          // '' | 'search' | 'grids' | 'pick'
  let error = '';
  let seq = 0;            // answers of old requests are ignored
  let closed = false;

  const body = h('div', { class: 'col sg' });
  const dlg = openDialog({ title: t('covers.sgdb.title'), icon: 'search', size: 'wide', body, actions: [{ label: t('common.close'), kind: 'ghost', value: null }] });

  dlg.result.then(() => { closed = true; seq++; });

  const fail = e => { error = (e && e.message) || t('covers.error'); };

  async function search() {
    if (!query.trim()) return;   // before ++seq: a running grid request must still clear its busy state
    const my = ++seq;
    busy = 'search'; error = ''; games = null; cur = null; res = null; page = 0; render();
    try {
      const r = await api.sgdbSearch(query.trim());
      if (my !== seq) return;
      games = ((r && r.data) || []).slice(0, 8);
      cur = games[0] || null;
      if (cur) { await grids(my); return; }
    } catch (e) { if (my !== seq) return; fail(e); }
    busy = ''; render();
  }

  async function grids(token) {
    if (!cur) return; /* a search still runs: it loads the grids itself */
    if (token === undefined) token = ++seq;
    busy = 'grids'; error = ''; res = null; render();
    try {
      const r = await api.sgdbGrids(cur.id, FORMATS[fmt].fmt, page);
      if (token !== seq) return;
      res = r || { data: [] };
    } catch (e) { if (token !== seq) return; fail(e); }
    busy = ''; render();
  }

  async function use(item) {
    const as = fmt;         // the format it was shown in, whatever is picked while it loads
    busy = 'pick'; error = ''; render();
    try {
      const r = await fetch(api.sgdbImgUrl(item.url));
      if (!r.ok) throw new Error(t('covers.sgdb.downloadFail'));
      const blob = await r.blob();
      if (closed) return;
      busy = ''; render();
      if (await onPick(blob, as)) dlg.close(true);
    } catch (e) { fail(e); busy = ''; render(); }
  }

  async function saveKey(input) {
    const key = input.value.trim();
    if (!key) { input.focus(); return; }
    busy = 'key'; error = ''; render();
    try {
      const r = await api.sgdbKey(key);
      set = !!(r && r.set); onKey && onKey(set);
      showKey = !set; busy = ''; render();
      if (set) search();
    } catch (e) { fail(e); busy = ''; render(); }
  }

  async function removeKey() {
    try { await api.sgdbKey(''); } catch (e) { fail(e); render(); return; }
    set = false; onKey && onKey(false); showKey = true; games = null; cur = null; res = null; render();
  }

  // ---------------------------------------------------------------- screens
  function keyScreen() {
    const input = h('input', { class: 'input', type: 'password', placeholder: t('covers.sgdb.key.label'), autocomplete: 'off', spellcheck: 'false', 'aria-label': t('covers.sgdb.key.label') });
    input.addEventListener('keydown', e => { if (e.key === 'Enter') { e.preventDefault(); saveKey(input); } });
    setTimeout(() => input.focus(), 30);
    return [
      h('div', { class: 'hint-box' }, icon('info'), h('div', null, h('b', { style: { display: 'block', color: 'var(--text)' } }, t('covers.sgdb.key.title')), t('covers.sgdb.key.help'))),
      h('ol', { class: 'sg-steps' }, ['covers.sgdb.step1', 'covers.sgdb.step2', 'covers.sgdb.step3'].map(k => h('li', null, t(k)))),
      h('div', null, fieldLabel(t('covers.sgdb.key.label'), input), h('div', { class: 'row' }, input, btn(t('covers.sgdb.key.save'), { kind: 'primary', onClick: () => saveKey(input), cls: busy === 'key' ? 'busy' : '' }))),
      h('div', { class: 'row' }, h('a', { class: 'btn sm', href: KEY_PAGE, target: '_blank', rel: 'noopener' }, icon('link'), t('covers.sgdb.open')),
        set && h('button', { class: 'btn sm ghost', type: 'button', onClick: () => { showKey = false; render(); } }, t('common.back')),
        set && h('button', { class: 'btn sm danger', type: 'button', style: { marginLeft: 'auto' }, onClick: removeKey }, t('covers.sgdb.key.remove'))),
      error && h('div', { class: 'hint-box err' }, icon('warn'), error),
    ];
  }

  function resultsView() {
    const data = (res && res.data) || [];
    if (busy === 'search' || busy === 'grids') return h('div', { class: cx('sg-grid', `f-${fmt}`) }, Array.from({ length: 8 }, () => h('div', { class: 'sg-item skeleton' })));
    if (error) return h('div', { class: 'hint-box err' }, icon('warn'), error);
    if (games && !games.length) return h('p', { class: 'muted sg-none' }, t('covers.sgdb.noGame'));
    if (!res) return null;
    if (!data.length) return h('p', { class: 'muted sg-none' }, t('covers.sgdb.none'));
    return h('div', { class: cx('sg-grid', `f-${fmt}`) }, data.map(item => h('button', {
      class: 'sg-item', type: 'button', disabled: busy === 'pick', onClick: () => use(item),
      'aria-label': `${t('covers.sgdb.use')} ${item.author && item.author.name ? item.author.name : ''}`.trim(),
    }, h('img', { src: api.sgdbImgUrl(item.thumb || item.url), alt: '', loading: 'lazy', decoding: 'async', draggable: 'false' }),
    h('span', { class: 'cap ellipsis' }, `${item.width || '?'} × ${item.height || '?'}`),
    h('span', { class: 'use' }, icon('check', 16), t('covers.sgdb.use')))));
  }

  function searchScreen() {
    const input = h('input', { class: 'input', value: query, placeholder: t('covers.sgdb.search'), 'aria-label': t('covers.sgdb.search'), spellcheck: 'false' });
    input.addEventListener('input', () => { query = input.value; });
    input.addEventListener('keydown', e => { if (e.key === 'Enter') { e.preventDefault(); search(); } });
    const total = res && res.total ? Number(res.total) : 0, limit = res && res.limit ? Number(res.limit) : 12;
    const pages = Math.max(1, Math.ceil(total / limit));
    const pager = res && (total > limit || page > 0) ? h('div', { class: 'row sg-pager' },
      btn(t('covers.sgdb.prev'), { size: 'sm', icon: 'chevL', disabled: page <= 0 || !!busy, onClick: () => { page--; grids(); } }),
      h('span', { class: 'dim' }, t('covers.sgdb.page', { page: page + 1, pages })),
      btn(t('covers.sgdb.next'), { size: 'sm', disabled: page + 1 >= pages || !!busy, onClick: () => { page++; grids(); } })) : null;
    return [
      h('div', { class: 'row' }, h('div', { class: 'search grow' }, icon('search'), input), btn(t('covers.sgdb.go'), { kind: 'primary', onClick: search, cls: busy === 'search' ? 'busy' : '' }),
        btn('', { icon: 'settings', iconOnly: true, kind: 'ghost', title: t('covers.sgdb.key.change'), onClick: () => { showKey = true; render(); } })),
      h('div', { class: 'cv-fmts' }, FORMAT_KEYS.map(k => h('button', { class: cx('chip', fmt === k && 'on'), type: 'button', disabled: busy === 'pick', 'aria-pressed': String(fmt === k), onClick: () => { fmt = k; page = 0; grids(); } }, t(`covers.format.${k}`)))),
      games && games.length > 1 ? h('div', { class: 'sg-games' }, games.map(g => h('button', { class: cx('chip', cur && cur.id === g.id && 'on'), type: 'button', disabled: busy === 'pick', onClick: () => { cur = g; page = 0; grids(); } }, g.name))) : null,
      resultsView(),
      pager,
      busy === 'pick' ? h('div', { class: 'row dim' }, h('span', { class: 'spinner' }), t('covers.sgdb.downloading')) : null,
      h('p', { class: 'ctl-note' }, t('covers.sgdb.credit')),
    ];
  }

  function render() {
    const kids = showKey ? keyScreen() : searchScreen();
    body.replaceChildren(...kids.flat().filter(Boolean));
  }

  render();
  if (!showKey) search();
  return dlg.result;
}
