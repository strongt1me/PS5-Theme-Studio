// PS5 Theme Studio — bootstrap, shell (header / view / status bar), router, global shortcuts.

import { h, $, mount, clear, slugName } from './util.js';
import { icon, logoMark } from './icons.js';
import { initI18n, t, LANGS, lang, setLang, onLang } from './i18n.js';
import { api } from './api.js';
import { loadFields } from './fields.js';
import { loadBundledFonts } from './fonts.js';
import { app, on, emit, go, parseRoute, applyPrefs, setPrefs, loadThemes, loadPs5Config, refreshPs5, startPs5Watch } from './state.js';
import { initTooltips, menu, btn, toast } from './ui/kit.js';
import { openPalette } from './ui/palette.js';
import { renderLibrary } from './views/library.js';
import { renderEditor } from './views/editor.js';
import { renderWelcome } from './views/welcome.js';
import { renderCovers } from './views/covers.js';
import { renderHome } from './views/home.js';
import { renderGallery } from './views/gallery.js';
import { openSettings, openAbout, openNewTheme, importFiles, openSend, lookForUpdate } from './views/dialogs.js';
import { openReport, openSubmit } from './views/submit.js';
import { PRESETS } from './presets.js';
import { CATEGORIES } from './schema.js';

const root = $('#app');
const header = h('header', { class: 'header' });
const view = h('main', { class: 'view', id: 'view' });
const status = h('footer', { class: 'statusbar' });
mount(root, header, view, status);

let cleanup = null;
let renderToken = 0;

// ------------------------------------------------------------------ header
function ps5Pill() {
  const s = app.ps5.status;
  const label = s === 'online' ? `PS5 · ${app.ps5.cfg.host}` : s === 'checking' ? t('ps5.checking') : s === 'offline' ? t('ps5.offline') : s === 'unset' ? t('ps5.connect') : `PS5 · ${app.ps5.cfg.host}`;
  const b = h('button', { class: 'ps5-pill', type: 'button', 'data-tip': t('ps5.pill.tip'), onClick: () => menu(b, [
    { heading: t('ps5.title') },
    { label: s === 'online' ? t('ps5.connected', { host: app.ps5.cfg.host }) : s === 'unset' ? t('ps5.notSet') : t('ps5.offline'), icon: 'wifi', disabled: true },
    { label: t('ps5.recheck'), icon: 'refresh', onClick: () => refreshPs5(), disabled: s === 'unset' },
    { label: t('ps5.settings'), icon: 'settings', onClick: () => openSettings('ps5') },
    app.session ? { sep: true } : null,
    app.session ? { label: t('send.title'), icon: 'send', onClick: () => openSend(app.session.name, app.session) } : null,
  ], { align: 'end' }) },
  h('span', { class: `dot ${s === 'online' ? 'ok' : s === 'checking' ? 'busy' : s === 'offline' ? 'err' : ''}` }), label);
  return b;
}

function renderHeader() {
  const route = parseRoute();
  const editing = route.name === 'edit' && app.session;
  const brand = h('button', { class: 'brand', type: 'button', onClick: () => go('/'), 'aria-label': app.brand.product },
    logoMark('mark'), h('span', { class: 'name' }, h('b', null, app.brand.product), h('span', null, t('brand.by'), ' ', h('em', null, app.brand.author))));
  const parts = [brand];
  if (editing) {
    const s = app.session;
    const input = h('input', { class: 'title-edit', value: s.name, 'aria-label': t('editor.themeName'), spellcheck: 'false', maxlength: 40, size: Math.max(8, s.name.length + 2) });
    input.addEventListener('input', () => { input.size = Math.max(8, input.value.length + 2); });
    input.addEventListener('keydown', e => { if (e.key === 'Enter') input.blur(); if (e.key === 'Escape') { input.value = s.name; input.blur(); } });
    input.addEventListener('change', async () => {
      const to = slugName(input.value);
      if (!to) { input.value = s.name; return; }
      if (to === s.name) return;
      try { await app.editor.rename(to); } catch (e) { toast(e.status === 409 ? t('new.exists') : e.message, { kind: 'err' }); input.value = s.name; }
    });
    parts.push(h('div', { class: 'crumbs' }, h('button', { class: 'btn ghost sm', type: 'button', onClick: () => go('/') }, t('nav.library')), icon('chevR'), input));
  }
  if (route.name === 'covers' || route.name === 'home' || route.name === 'gallery') {
    parts.push(h('div', { class: 'crumbs' }, h('button', { class: 'btn ghost sm', type: 'button', onClick: () => go('/') }, t('nav.library')), icon('chevR'), h('span', { class: 'crumb-title' }, t(`${route.name}.title`))));
  }
  parts.push(h('div', { class: 'grow' }), ps5Pill());
  if (route.name === 'library' || route.name === 'covers' || route.name === 'home' || route.name === 'gallery') {
    for (const [name, ic, path] of [['gallery', 'grid', '/gallery'], ['covers', 'image', '/covers'], ['home', 'tiles', '/home']]) {
      const here = route.name === name;
      const b = btn(t(`${name}.title`), { icon: ic, kind: here ? '' : 'subtle', size: 'sm', cls: `hdr-covers hdr-${name}${here ? ' toggled' : ''}`, tip: t(`${name}.tip`), onClick: () => go(path) });
      b.setAttribute('aria-label', t(`${name}.title`));
      if (here) b.setAttribute('aria-current', 'page');
      parts.push(b);
    }
  }
  const search =h('button', { class: 'btn subtle sm', type: 'button', onClick: () => palette(), 'data-tip': t('palette.title') }, icon('search'), h('span', { class: 'kbd' }, 'Ctrl K'));
  parts.push(search);
  const langBtn = h('button', { class: 'btn subtle sm', type: 'button', 'aria-label': t('settings.language'), onClick: () => menu(langBtn, LANGS.map(l => ({ label: l.native, check: lang() === l.code, onClick: async () => { await setLang(l.code); setPrefs({ lang: l.code }); } })), { align: 'end' }) }, icon('globe'), h('span', { class: 'hdr-lang-code' }, lang().toUpperCase()));
  parts.push(langBtn);
  parts.push(btn('', { icon: 'settings', iconOnly: true, kind: 'subtle', size: 'sm', title: t('settings.title'), onClick: () => openSettings() }));
  if (editing) {
    parts.push(h('span', { style: { width: '1px', height: '22px', background: 'var(--line-2)', margin: '0 2px' } }));
    parts.push(btn(t('menu.export'), { icon: 'export', kind: 'ghost', size: 'sm', cls: 'hdr-export', tip: t('menu.export'), onClick: () => app.editor && app.editor.exportCurrent() }));
    parts.push(btn(t('send.title'), { icon: 'send', kind: 'primary', cls: 'hdr-send', tip: t('send.title'), onClick: () => app.editor && app.editor.send() }));
  }
  mount(header, ...parts);
  header.hidden = route.name === 'welcome';
}

/* a PS5 status change (every 45 s) swaps only the pill: a rebuilt header would take the theme name being
   typed and the keyboard focus away */
function updatePs5Pill() {
  const old = header.querySelector('.ps5-pill');
  if (!old) { renderHeader(); return; }
  const had = document.activeElement === old;
  const pill = ps5Pill();
  old.replaceWith(pill);
  if (had) pill.focus();
}

// ------------------------------------------------------------------ routing
/* the open theme, kept across a redraw of the same theme (language switch, rename):
   its undo history stays */
let kept = null;
async function renderRoute({ keepSession = false } = {}) {
  const token = ++renderToken;
  const route = parseRoute();
  const open = app.session;
  keepSession = keepSession || app.keepSessionOnce;
  app.keepSessionOnce = false;
  if (cleanup) { try { await cleanup(); } catch (e) { console.error(e); } cleanup = null; }
  if (token !== renderToken) return;
  if (!keepSession) kept = null;
  else if (open) kept = open;
  /* the theme is left (not just redrawn): a music conversion for it stops, nothing of it reaches the theme later */
  if (open && open !== kept && open.music) open.music.ctrl.abort();
  clear(view); clear(status);
  view.classList.remove('scroll');
  if (!app.prefs.welcomed && route.name === 'library' && app.themes.length === 0) { go('/welcome'); return; }
  root.classList.toggle('no-status', route.name !== 'edit');
  root.classList.toggle('no-header', route.name === 'welcome');
  status.hidden = route.name !== 'edit';
  document.title = route.name === 'edit' ? `${route.theme} · ${app.brand.product}` : route.name === 'covers' || route.name === 'home' || route.name === 'gallery' ? `${t(`${route.name}.title`)} · ${app.brand.product}` : app.brand.product;
  try {
    if (route.name === 'edit') {
      const reuse = kept && kept.name === route.theme ? kept : null;
      kept = null;
      const done = await renderEditor(view, status, route.theme, () => token !== renderToken, reuse);
      /* another route took over while the editor loaded: undo this one */
      if (token !== renderToken) { try { await done(); } catch (e) { console.error(e); } return; }
      cleanup = done;
    }
    else if (route.name === 'welcome') cleanup = renderWelcome(view);
    else if (route.name === 'covers') { view.classList.add('scroll'); cleanup = renderCovers(view); }
    else if (route.name === 'home') { view.classList.add('scroll'); cleanup = renderHome(view, route.tab); }
    else if (route.name === 'gallery') { view.classList.add('scroll'); cleanup = renderGallery(view); }
    else { view.classList.add('scroll'); cleanup = renderLibrary(view); }
  } catch (e) { console.error(e); view.append(h('div', { class: 'empty' }, h('h3', null, t('error.title')), h('p', null, String(e.message || e)))); }
  renderHeader();
}

// ------------------------------------------------------------------ palette + commands
function commands() {
  const c = [];
  const ed = app.editor;
  c.push({ id: 'library', label: t('cmd.library'), icon: 'library', run: () => go('/') });
  c.push({ id: 'gallery', label: t('cmd.gallery'), icon: 'grid', run: () => go('/gallery') });
  c.push({ id: 'covers', label: t('cmd.covers'), icon: 'image', run: () => go('/covers') });
  c.push({ id: 'home', label: t('cmd.home'), icon: 'tiles', run: () => go('/home') });
  c.push({ id: 'live', label: t('cmd.live'), icon: 'video', run: () => go('/home/live') });
  c.push({ id: 'bootsound', label: t('cmd.bootsound'), icon: 'music', run: () => go('/home/sound') });
  c.push({ id: 'new', label: t('library.new'), icon: 'plus', run: () => openNewTheme() });
  c.push({ id: 'import', label: t('library.import'), icon: 'import', run: async () => { const i = h('input', { type: 'file', accept: '.ztheme,.zip', multiple: true }); i.onchange = () => importFiles(i.files); i.click(); } });
  if (ed) {
    c.push({ id: 'send', label: t('send.title'), icon: 'send', kbd: 'Ctrl ↵', run: () => ed.send() });
    c.push({ id: 'export', label: t('menu.export'), icon: 'export', kbd: 'Ctrl E', run: () => ed.exportCurrent() });
    c.push({ id: 'undo', label: t('common.undo'), icon: 'undo', kbd: 'Ctrl Z', run: () => ed.undo() });
    c.push({ id: 'redo', label: t('common.redo'), icon: 'redo', kbd: 'Ctrl Y', run: () => ed.redo() });
    c.push({ id: 'compare', label: t('compare.btn'), icon: 'compare', kbd: 'V', run: () => ed.toggleCompare() });
    c.push({ id: 'health', label: t('health.title'), icon: 'shield', run: () => ed.health() });
    for (const cat of CATEGORIES) c.push({ id: `cat:${cat.id}`, label: `${t('cmd.goto')} ${t(`cat.${cat.id}`)}`, icon: cat.icon, run: () => ed.setCategory(cat.id) });
    for (const p of PRESETS) c.push({ id: `pre:${p.id}`, label: `${t('cmd.preset')} ${t(`preset.${p.id}.name`)}`, icon: 'sparkles', run: () => ed.preset(p) });
  }
  c.push({ id: 'settings', label: t('settings.title'), icon: 'settings', kbd: 'Ctrl ,', run: () => openSettings() });
  c.push({ id: 'ps5', label: t('ps5.settings'), icon: 'wifi', run: () => openSettings('ps5') });
  for (const l of LANGS) c.push({ id: `lang:${l.code}`, label: `${t('settings.language')}: ${l.native}`, icon: 'globe', run: async () => { await setLang(l.code); setPrefs({ lang: l.code }); } });
  for (const m of ['dark', 'light', 'system']) c.push({ id: `app:${m}`, label: `${t('settings.appearance')}: ${t(`settings.${m}`)}`, icon: m === 'light' ? 'sun' : 'moon', run: () => setPrefs({ appearance: m }) });
  if (app.themes.length) c.push({ id: 'submit', label: t('submit.title'), icon: 'upload', run: () => openSubmit(ed ? ed.session.name : '') });
  c.push({ id: 'report', label: t('report.title'), icon: 'warn', run: () => openReport() });
  c.push({ id: 'about', label: t('about.title'), icon: 'info', run: () => openAbout() });
  c.push({ id: 'classic', label: t('settings.classic'), icon: 'sliders', run: () => window.open('/classic', '_blank', 'noopener') });
  return c;
}
function palette() { openPalette({ getCommands: commands, settingJump: app.editor ? key => app.editor.jumpTo(key) : null }); }

document.addEventListener('keydown', e => {
  const mod = e.ctrlKey || e.metaKey;
  if (mod && e.key.toLowerCase() === 'k') { e.preventDefault(); if (!document.querySelector('.palette')) palette(); }
  else if (mod && e.key === ',') { e.preventDefault(); if (!document.querySelector('.scrim')) openSettings(); }
});

// ------------------------------------------------------------------ drag & drop import
let dragDepth = 0, overlay = null;
const hasFiles = e => e.dataTransfer && [...e.dataTransfer.types].includes('Files');
window.addEventListener('dragenter', e => {
  if (!hasFiles(e)) return;
  if (++dragDepth === 1 && !overlay) { overlay = h('div', { class: 'drop-overlay' }, h('div', null, icon('import'), t('drop.title'), h('small', null, t('drop.sub')))); document.body.append(overlay); }
});
window.addEventListener('dragleave', e => { if (hasFiles(e) && --dragDepth <= 0) { dragDepth = 0; overlay && overlay.remove(); overlay = null; } });
/* every drop ends the drag, also one a picture field or the Covers / Home view takes (they stop it on the way up) */
const endDrag = () => { dragDepth = 0; overlay && overlay.remove(); overlay = null; };
window.addEventListener('drop', endDrag, true);
window.addEventListener('dragend', endDrag);
window.addEventListener('dragover', e => { if (hasFiles(e)) e.preventDefault(); });
window.addEventListener('drop', async e => {
  if (!hasFiles(e)) return;
  e.preventDefault(); dragDepth = 0; overlay && overlay.remove(); overlay = null;
  const last = await importFiles(e.dataTransfer.files);
  if (last && parseRoute().name !== 'edit') go('/');
});

// ------------------------------------------------------------------ boot
async function start() {
  try {
    const [brand, prefs] = await Promise.all([fetch('brand.json', { cache: 'no-cache' }).then(r => r.json()), api.prefs().catch(() => ({}))]);
    app.brand = { ...app.brand, ...brand };
    app.prefs = prefs || {};
    applyPrefs();
    matchMedia('(prefers-color-scheme: dark)').addEventListener('change', () => { if (app.prefs.appearance === 'system') applyPrefs(); });
    await initI18n(app.prefs.lang);
    await Promise.all([loadFields(), loadBundledFonts().catch(e => console.warn(e))]);
    initTooltips();
    app.info = await api.info().catch(() => null);
    await Promise.all([loadThemes().catch(() => {}), loadPs5Config()]);
  } catch (e) {
    console.error(e);
    mount(root, h('div', { class: 'empty', style: { gridRow: '1 / -1', alignSelf: 'center' } }, h('div', { class: 'art' }, icon('warn')), ...(/^de\b/i.test(navigator.language || '') /* the language files need the server too */
      ? [h('h3', null, 'Server nicht erreichbar'), h('p', null, 'Starte das Studio mit Start-Studio.bat und lade diese Seite neu.')]
      : [h('h3', null, 'Server not reachable'), h('p', null, 'Start the Studio with Start-Studio.bat and reload this page.')])));
    return;
  }
  on('ps5', updatePs5Pill);
  on('session', renderHeader);
  on('prefs', () => {});
  onLang(() => { renderRoute({ keepSession: true }); });
  window.addEventListener('hashchange', () => renderRoute());
  startPs5Watch();
  renderRoute();
  setTimeout(() => lookForUpdate(), 4000); /* after the first view, and never in its way */
}

start();

void emit; void on;
