// Gallery view: themes from PS5 Theme Studio's public gallery. The local server reads the list (index.json) and
// the files; a theme is checked against the list (size, SHA-256) and imported like a .ztheme from the PC.

import { h, mount, formatBytes } from '../util.js';
import { icon } from '../icons.js';
import { t, lang } from '../i18n.js';
import { api } from '../api.js';
import { loadThemes, go } from '../state.js';
import { btn, toast } from '../ui/kit.js';
import { openSend } from './dialogs.js';

const SUBMIT = 'https://github.com/strongt1me/PS5-Theme-Studio-Gallery#readme';

const descOf = d => (!d ? '' : typeof d === 'string' ? d : d[lang()] || d.en || Object.values(d)[0] || '');

function errText(e) {
  const c = e && e.code;
  /* the file is missing, not what the list says, or the theme left the list */
  if (c === 'gallery-mismatch' || c === 'gallery-missing' || c === 'gallery-bad' || c === 'not-found') return t('gallery.mismatch');
  if (c === 'bad-pack') return t('gallery.badPack');
  if (c === 'write-failed') return t('gallery.writeFail');
  return t('gallery.offline');
}

/* gallery themes being loaded (ids), kept across a "Reload" of the list and a visit to another view (the cards are
   made again); watchers: the open view's card refresh, told when a load ends */
const loading = new Set(), watchers = new Set();

export function renderGallery(root) {
  let alive = true, seq = 0, cards = [];
  const body = h('div', { class: 'gal-body' });
  const reload = btn(t('gallery.reload'), { icon: 'refresh', size: 'sm', kind: 'ghost', onClick: () => load(true) });
  const head = h('div', { class: 'lib-head' },
    h('div', { class: 'grow' }, h('h1', null, t('gallery.title')), h('p', null, t('gallery.subtitle'))), reload);
  const foot = h('div', { class: 'gal-foot' },
    h('a', { class: 'btn ghost sm', href: SUBMIT, target: '_blank', rel: 'noopener noreferrer' }, icon('github'), t('gallery.submit')));

  function state(ic, title, text, action) {
    mount(body, h('div', { class: 'empty' }, h('div', { class: 'art' }, icon(ic)), h('h3', null, title), text ? h('p', null, text) : null, action || null));
  }

  function card(it) {
    const thumb = h('div', { class: 'thumb' });
    if (it.preview) {
      const i = h('img', { src: api.galleryPreviewUrl(it.id), alt: '', loading: 'lazy', decoding: 'async', draggable: 'false' });
      i.addEventListener('error', () => { i.remove(); thumb.append(icon('image')); });
      thumb.append(i);
    } else thumb.append(icon('image'));
    const desc = descOf(it.description);
    const have = h('div', { class: 'gal-have' }, icon('check', 16), t('gallery.have'));
    const acts = h('div', { class: 'gal-acts' });
    async function install(send) {
      if (loading.has(it.id)) return;
      loading.add(it.id);
      draw();
      let theme = '';
      const b = acts.querySelector(send ? '.gal-send' : '.gal-load');
      if (b) b.classList.add('busy');
      try {
        const r = await api.galleryInstall(it.id);
        theme = r.theme;
        loadThemes().catch(() => {});
        toast(t('gallery.loaded', { name: r.theme }), { kind: 'ok' });
        if (send && alive) openSend(r.theme);
      } catch (e) {
        toast(errText(e), { kind: 'err' });
      } finally {
        loading.delete(it.id);
        watchers.forEach(fn => fn(it.id, theme));
      }
    }
    function draw() {
      have.hidden = !it.theme;
      const wait = loading.has(it.id);
      acts.replaceChildren(...(it.theme
        ? [btn(t('common.open'), { kind: 'primary', size: 'sm', icon: 'edit', onClick: () => go(`/edit/${encodeURIComponent(it.theme)}`) }),
          btn(t('send.short'), { size: 'sm', icon: 'send', onClick: () => openSend(it.theme) })]
        : [btn(t('gallery.load'), { kind: 'primary', size: 'sm', icon: 'import', cls: 'gal-load', onClick: () => install(false) }),
          btn(t('gallery.loadSend'), { size: 'sm', icon: 'send', cls: 'gal-send', onClick: () => install(true) })]));
      if (wait) acts.querySelectorAll('button').forEach(x => { x.disabled = true; });
    }
    draw();
    const el = h('div', { class: 'tcard gal-card' }, thumb,
      h('div', { class: 'meta' }, h('div', { class: 'grow' }, h('b', { class: 'ellipsis' }, it.name),
        h('small', null, t('gallery.meta', { author: it.author || '?', license: it.license || '?', size: formatBytes(it.size) })))),
      desc ? h('p', { class: 'gal-desc' }, desc) : null, have, acts);
    cards.push({ it, draw });
    return el;
  }

  /* a load ended (in this view or an earlier one): its cards show what it is now */
  function refreshCards(id, theme) {
    for (const c of cards) {
      if (c.it.id !== id) continue;
      if (theme) c.it.theme = theme;
      c.draw();
    }
  }
  watchers.add(refreshCards);

  async function load(refresh = false) {
    const mine = ++seq;
    reload.disabled = true;
    state('grid', t('gallery.loading'));
    let r;
    try { r = await api.gallery(refresh); } catch (e) {
      if (!alive || mine !== seq) return;
      reload.disabled = false;
      const again = btn(t('gallery.retry'), { icon: 'refresh', onClick: () => load(true) });
      if (e.code === 'gallery-bad') state('grid', t('gallery.broken'), '', again);
      else state('wifi', t('gallery.offline'), '', again);
      return;
    }
    if (!alive || mine !== seq) return;
    reload.disabled = false;
    const items = (r && r.items) || [];
    cards = [];
    if (!items.length) { state('grid', t('gallery.empty')); return; }
    mount(body, h('div', { class: 'grid' }, items.map(card)));
  }

  mount(root, h('div', { class: 'lib gal fade-in' }, head, body, foot));
  load();
  return () => { alive = false; watchers.delete(refreshCards); };
}
