// Library view: your themes as cards, start-from-preset row, search, context menu.

import { h, cx, mount, formatBytes, timeAgo } from '../util.js';
import { icon } from '../icons.js';
import { t, lang } from '../i18n.js';
import { api, errText } from '../api.js';
import { app, loadThemes, go, on } from '../state.js';
import { btn, menu, toast, confirmDialog, promptDialog } from '../ui/kit.js';
import { themeThumb } from './thumbs.js';
import { openSubmit } from './submit.js';
import { openNewTheme, openSend, importFiles, pickFiles } from './dialogs.js';
import { PRESETS, presetWallpaper, presetThumbSettings } from '../presets.js';
import { renderThumb } from '../gfx.js';
import { slugName, downloadBlob } from '../util.js';

let query = '';

function presetCard(p) {
  const cv = document.createElement('canvas');
  cv.width = 480; cv.height = 270;
  renderThumb(cv, presetThumbSettings(p), { wallpaper: presetWallpaper(p, 480, 270) });
  return h('button', { class: 'tcard', type: 'button', onClick: () => openNewTheme({ presetId: p.id }), 'aria-label': t(`preset.${p.id}.name`) },
    h('div', { class: 'thumb' }, cv, h('div', { class: 'shade' })),
    h('div', { class: 'meta' }, h('div', { class: 'grow' }, h('b', null, t(`preset.${p.id}.name`)), h('small', null, t(`preset.${p.id}.desc`))), icon('plus', 18)));
}

async function exportTheme(name) {
  try { downloadBlob(await api.packBlob(name), `${name}.ztheme`); toast(t('export.ok', { name }), { kind: 'ok' }); } catch (e) { toast(e.message, { kind: 'err' }); }
}

/* the name as it will be stored: one without any usable letter is said in the dialog, not refused afterwards */
const nameError = v => (slugName(v) ? '' : t('new.invalid'));

async function renameTheme(th) {
  const to = await promptDialog({ title: t('menu.rename'), label: t('new.name'), value: th.name, confirmLabel: t('menu.rename'), validate: nameError });
  if (!to) return;
  try { await api.rename(th.name, slugName(to)); await loadThemes(); } catch (e) { toast(errText(e), { kind: 'err' }); }
}

async function duplicateTheme(th) {
  const to = await promptDialog({ title: t('menu.duplicate'), label: t('new.name'), value: `${th.name}-copy`, confirmLabel: t('menu.duplicate'), validate: nameError });
  if (!to) return;
  try { await api.duplicate(th.name, slugName(to)); await loadThemes(); toast(t('menu.duplicated'), { kind: 'ok' }); } catch (e) { toast(errText(e), { kind: 'err' }); }
}

async function deleteTheme(th) {
  const ok = await confirmDialog({ title: t('menu.delete'), message: t('menu.delete.confirm', { name: th.name }), confirmLabel: t('menu.delete'), danger: true, icon: 'trash' });
  if (!ok) return;
  try { await api.remove(th.name); await loadThemes(); toast(t('menu.deleted', { name: th.name }), { kind: 'ok' }); } catch (e) { toast(errText(e), { kind: 'err' }); }
}

function themeCard(th) {
  const open = () => go(`/edit/${encodeURIComponent(th.name)}`);
  const more = h('button', { class: 'btn ghost icon sm more', type: 'button', 'aria-label': t('common.more'), onClick: e => {
    e.stopPropagation();
    menu(more, [
      { label: t('common.open'), icon: 'edit', onClick: open },
      { label: t('send.title'), icon: 'send', onClick: () => openSend(th.name) },
      { label: t('menu.export'), icon: 'export', onClick: () => exportTheme(th.name) },
      { label: t('submit.menu'), icon: 'upload', onClick: () => openSubmit(th.name) },
      { sep: true },
      { label: t('menu.rename'), icon: 'edit', onClick: () => renameTheme(th) },
      { label: t('menu.duplicate'), icon: 'copy', onClick: () => duplicateTheme(th) },
      { sep: true },
      { label: t('menu.delete'), icon: 'trash', danger: true, onClick: () => deleteTheme(th) },
    ], { align: 'end' });
  } }, icon('more'));
  /* the whole card opens the theme with the mouse; for the keyboard and a screen reader its name is the button (a button may not hold others) */
  const card = h('div', { class: 'tcard', onClick: open },
  (() => {
    const th$ = themeThumb(th);
    th$.append(h('div', { class: 'acts' }, btn(t('common.edit'), { size: 'sm', kind: 'primary', icon: 'edit', onClick: e => { e.stopPropagation(); open(); } }),
      btn(t('send.short'), { size: 'sm', icon: 'send', onClick: e => { e.stopPropagation(); openSend(th.name); } })));
    return th$;
  })(),
  h('div', { class: 'meta' }, h('div', { class: 'grow' }, h('button', { class: 'tcard-open', type: 'button' }, h('b', { class: 'ellipsis' }, th.title || th.name)),
    h('small', null, `${t('library.edited', { when: timeAgo(th.modified, lang()) })} · ${formatBytes(th.bytes || 0)}`)), more));
  return card;
}

export function renderLibrary(root) {
  const grid = h('div', { class: 'grid' });
  const search = h('input', { class: 'input', type: 'search', placeholder: t('library.search'), value: query, 'aria-label': t('library.search') });
  const head = h('div', { class: 'lib-head' },
    h('div', null, h('h1', null, t('library.title')), h('p', null, t('library.subtitle'))),
    h('div', { class: 'lib-tools' }, h('div', { class: 'search' }, icon('search'), search),
      btn(t('library.import'), { icon: 'import', onClick: async () => { const f = await pickFiles('.ztheme,.zip', true); if (f.length) await importFiles(f); } }),
      btn(t('library.new'), { kind: 'primary', icon: 'plus', onClick: () => openNewTheme() })));
  const presets = h('div', null,
    h('div', { class: 'section-title' }, h('h2', null, t('library.presets')), h('span', null, t('library.presets.sub'))),
    h('div', { class: 'grid', style: { gridTemplateColumns: 'repeat(auto-fill, minmax(230px, 1fr))' } }, PRESETS.map(presetCard)));

  const covers = h('div', { class: 'cv-promo' },
    h('div', { class: 'art' }, icon('image')),
    h('div', { class: 'grow' }, h('h2', null, t('covers.promo.title')), h('p', null, t('covers.promo.text'))),
    btn(t('covers.promo.open'), { icon: 'image', onClick: () => go('/covers') }));
  const home = h('div', { class: 'cv-promo hm-promo' },
    h('div', { class: 'art' }, icon('tiles')),
    h('div', { class: 'grow' }, h('h2', null, t('home.promo.title')), h('p', null, t('home.promo.text'))),
    btn(t('home.promo.open'), { icon: 'tiles', onClick: () => go('/home') }));

  function draw() {
    const q = query.trim().toLowerCase();
    const list = app.themes.filter(x => !q || (x.title || x.name).toLowerCase().includes(q) || x.name.toLowerCase().includes(q)).sort((a, b) => b.modified - a.modified);
    grid.replaceChildren(...list.map(themeCard));
    /* a search without a match says so, rather than leaving an empty gap above the promo cards */
    if (q && !list.length) grid.append(h('div', { class: 'empty', style: { gridColumn: '1 / -1', padding: 'var(--s-8) var(--s-6)' } },
      h('p', null, t('panel.noResults', { q: query.trim() })),
      btn(t('library.search.clear'), { size: 'sm', icon: 'x', onClick: () => { query = ''; search.value = ''; draw(); search.focus(); } })));
    if (!q) grid.append(h('button', { class: 'tcard new', type: 'button', onClick: () => openNewTheme() }, icon('plus'), t('library.new.card'), h('small', { class: 'dim', style: { fontWeight: 400 } }, t('library.drop'))));
  }
  search.addEventListener('input', () => { query = search.value; draw(); });
  draw();
  const off = on('themes', draw);
  /* the list may be stale: the editor saves, renames and makes thumbnails without reloading it */
  loadThemes().catch(() => {});
  mount(root, h('div', { class: 'lib fade-in' }, head, grid, covers, home, presets));
  return () => off();
}

void cx;
