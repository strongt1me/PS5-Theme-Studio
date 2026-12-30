// Two dialogs that prepare something the person sends themself: a problem report (text) and a theme for the gallery
// (one ZIP). The Studio sends neither: it shows, copies or saves them and opens the right page on GitHub.

import { h, downloadBlob } from '../util.js';
import { t, lang } from '../i18n.js';
import { api } from '../api.js';
import { app, setPrefs } from '../state.js';
import { openDialog, btn, toast, fieldLabel } from '../ui/kit.js';
import { renderThumb, canvasToBlob } from '../gfx.js';
import { effective } from '../fields.js';
import { wallpaperImage } from './thumbs.js';

const REPO = 'https://github.com/strongt1me/PS5-Theme-Studio';
const GALLERY = REPO + '-Gallery';
const MAX_ATTACH = 25 * 1024 * 1024; /* GitHub's limit for a ZIP in an issue */
export const LICENSES = ['CC BY 4.0', 'CC BY-SA 4.0', 'CC BY-NC 4.0', 'CC0 1.0'];

const openPage = url => window.open(url, '_blank', 'noopener');

/** the gallery id for a name: a-z, 0-9 and -, 48 letters at most ('' when nothing is left); a name Windows keeps for
    itself (con, nul ...) gets an ending */
export function galleryId(name) {
  const id = String(name).normalize('NFKD').replace(/ß/g, 'ss').replace(/[\u0300-\u036f]/g, '').toLowerCase()
    .replace(/[^a-z0-9]+/g, '-').slice(0, 48).replace(/^-+|-+$/g, '');
  return /^(con|prn|aux|nul|com[1-9]|lpt[1-9])$/.test(id) ? `${id}-theme` : id;
}

/** the address of a new issue with only the version filled in (nothing of the report goes into an address) */
export const issueUrl = version => `${REPO}/issues/new?${new URLSearchParams({ template: 'bug_report.yml', version })}`;
export const submitUrl = name => `${GALLERY}/issues/new?${new URLSearchParams({ template: 'theme.yml', title: `Theme: ${name}` })}`;

// ---------------------------------------------------------------- problem report
export async function openReport() {
  let base = '';
  try { base = (await api.report()).text; } catch (e) { toast(e.message, { kind: 'err' }); return null; }
  const what = h('textarea', { class: 'textarea', rows: 3, maxlength: 2000, placeholder: t('report.what.hint'), 'aria-label': t('report.what') });
  const view = h('textarea', { class: 'textarea mono', rows: 11, readonly: true, spellcheck: 'false', style: { fontSize: 'var(--fs-xs)', whiteSpace: 'pre', overflow: 'auto' }, 'aria-label': t('report.text') });
  const paint = () => { view.value = (what.value.trim() ? `what happened:\n${what.value.trim()}\n\n` : '') + base; };
  what.addEventListener('input', paint);
  paint();
  const copy = async () => {
    try { await navigator.clipboard.writeText(view.value); } catch { view.focus(); view.select(); if (!document.execCommand('copy')) { toast(t('report.copyFail'), { kind: 'err' }); return; } }
    toast(t('report.copied'), { kind: 'ok' });
  };
  const body = h('div', { class: 'col', style: { gap: '14px' } },
    h('div', null, fieldLabel(t('report.what'), what), what),
    h('div', null, fieldLabel(t('report.text'), view), view, h('div', { class: 'field-help' }, t('report.private'))),
    h('div', { class: 'row', style: { flexWrap: 'wrap' } },
      btn(t('report.copy'), { icon: 'copy', kind: 'primary', onClick: copy }),
      btn(t('report.save'), { icon: 'export', onClick: () => downloadBlob(new Blob([view.value], { type: 'text/plain' }), 'ps5-theme-studio-report.txt') }),
      btn(t('report.github'), { icon: 'github', onClick: () => openPage(issueUrl(app.brand.version)) })));
  return openDialog({ title: t('report.title'), icon: 'warn', body, size: 'wide', actions: [{ label: t('common.close'), kind: 'ghost', value: true }] }).result;
}

// ---------------------------------------------------------------- a theme for the gallery
async function previewOf(name, settings) {
  const cv = document.createElement('canvas');
  cv.width = 1280; cv.height = 720;
  renderThumb(cv, settings, { wallpaper: await wallpaperImage(name, settings) });
  return cv;
}

const base64 = async blob => {
  const url = await new Promise((res, rej) => { const r = new FileReader(); r.onload = () => res(r.result); r.onerror = () => rej(r.error); r.readAsDataURL(blob); });
  return url.slice(url.indexOf(',') + 1);
};

export function openSubmit(theme = '') {
  const names = app.themes.map(x => x.name);
  if (!theme) theme = names.find(n => n !== 'Default') || names[0]; /* the stock look is hardly what someone submits */
  if (!names.length) { toast(t('submit.none'), { kind: 'warn' }); return Promise.resolve(null); }
  const pick = h('select', { class: 'select', 'aria-label': t('submit.theme') }, names.map(n => h('option', { value: n, selected: n === theme }, n)));
  const name = h('input', { class: 'input', maxlength: 60, 'aria-label': t('submit.name') });
  const author = h('input', { class: 'input', maxlength: 60, value: app.prefs.author ?? '', 'aria-label': t('settings.author') });
  const license = h('select', { class: 'select', 'aria-label': t('submit.license') }, LICENSES.map(l => h('option', { value: l }, l)));
  const desc = h('textarea', { class: 'textarea', rows: 2, maxlength: 300, 'aria-label': t('submit.desc') });
  const own = h('input', { type: 'checkbox' });
  const pic = h('div', { class: 'thumb skeleton', style: { aspectRatio: '16/9', borderRadius: '10px', overflow: 'hidden' } });
  const err = h('div', { class: 'field-help', style: { color: 'var(--err)' }, role: 'alert', hidden: true });
  const field = (label, el, help) => h('div', null, fieldLabel(label, el), el, help ? h('div', { class: 'field-help' }, help) : null);
  const say = text => { err.textContent = text; err.hidden = !text; };
  let canvas = null, seq = 0, dlg, typed = false;
  author.addEventListener('input', () => { typed = true; });

  async function load() {
    const mine = ++seq;
    canvas = null; say('');
    pic.replaceChildren(); pic.classList.add('skeleton');
    name.value = pick.value.replace(/[_-]+/g, ' ').trim();
    try {
      const d = await api.theme(pick.value);
      const cv = await previewOf(pick.value, d.settings);
      if (mine !== seq) return;
      if (!typed) author.value = d.author || app.prefs.author || '';   /* never the author of the theme picked before */
      desc.value = (d.description || '').replace(/\s+/g, ' ').slice(0, 300);
      cv.style.cssText = 'width:100%;height:100%;display:block';
      canvas = cv; pic.replaceChildren(cv);
    } catch (e) { if (mine === seq) say(e.message); }
    if (mine === seq) pic.classList.remove('skeleton');
  }

  async function make() {
    const id = galleryId(name.value);
    if (!canvas) return false;
    if (!id || !author.value.trim()) { say(t('submit.need')); return false; }
    if (!own.checked) { say(t('submit.needOwn')); own.focus(); return false; }
    say('');
    let blob;
    try {
      const preview = await base64(await canvasToBlob(canvas, 'image/jpeg', 0.88));
      blob = await api.galleryPackage({ theme: pick.value, id, name: name.value.trim(), author: author.value.trim(), license: license.value, description: desc.value.trim(), lang: lang(), preview });
    } catch (e) { say(e.code === 'files-missing' ? t('submit.missing') : e.code === 'too-large' ? t('submit.tooBig') : e.message); return false; }
    if (!(app.prefs.author || '').trim()) setPrefs({ author: author.value.trim() });
    const file = `gallery-${id}.zip`, big = blob.size > MAX_ATTACH;
    downloadBlob(blob, file);
    dlg.close(file);
    openDialog({
      title: t('submit.done'), icon: 'check',
      body: h('div', { class: 'col', style: { gap: '12px' } }, h('p', null, t('submit.saved', { file })), h('p', { class: 'muted' }, t(big ? 'submit.big' : 'submit.next'))),
      actions: [{ label: t('common.close'), kind: 'ghost', value: null },
        { label: t(big ? 'submit.openGallery' : 'submit.open'), kind: 'primary', value: true, onClick: () => openPage(big ? `${GALLERY}#readme` : submitUrl(name.value.trim())) }],
    });
    return true;
  }

  pick.addEventListener('change', load);
  const body = h('div', { class: 'submit-grid' },
    h('div', { class: 'col', style: { gap: '14px' } }, field(t('submit.theme'), pick), pic, h('p', { class: 'ctl-note' }, t('submit.how'))),
    h('div', { class: 'col', style: { gap: '14px' } },
      field(t('submit.name'), name), field(t('settings.author'), author), field(t('submit.license'), license, t('submit.license.help')), field(t('submit.desc'), desc),
      h('label', { class: 'row', style: { alignItems: 'flex-start', gap: '10px' } }, own, h('span', null, t('submit.own'))), err));
  dlg = openDialog({ title: t('submit.title'), icon: 'upload', body, size: 'wide', actions: [{ label: t('common.cancel'), kind: 'ghost', value: null }, { label: t('submit.make'), kind: 'primary', close: false, onClick: make }] });
  load();
  return dlg.result;
}
