// Command palette (Ctrl+K): commands + "jump to any setting" search.

import { h, cx } from '../util.js';
import { icon } from '../icons.js';
import { t } from '../i18n.js';
import { F, field } from '../fields.js';
import { fieldText, sectionTitle } from '../i18n.js';
import { openDialog } from './kit.js';

const norm = s => String(s || '').toLowerCase().normalize('NFKD').replace(/[̀-ͯ]/g, '');

function mark(text, tokens) {
  if (!tokens.length) return text;
  const n = norm(text);
  const spans = [];
  for (const tok of tokens) { const i = n.indexOf(tok); if (i >= 0) spans.push([i, i + tok.length]); }
  if (!spans.length) return text;
  spans.sort((a, b) => a[0] - b[0]);
  const out = []; let pos = 0;
  for (const [a, b] of spans) { if (a < pos) continue; out.push(text.slice(pos, a), h('mark', null, text.slice(a, b))); pos = b; }
  out.push(text.slice(pos));
  return out;
}

/** getCommands() -> [{id,label,icon,hint,kbd,run}]; settingJump(key) opens the setting (editor only) */
export function openPalette({ getCommands, settingJump }) {
  const input = h('input', { type: 'text', placeholder: t('palette.placeholder'), 'aria-label': t('palette.placeholder'), spellcheck: 'false', autocomplete: 'off' });
  const list = h('ul', { role: 'listbox' });
  let items = [], active = 0;

  function compute(q) {
    const tokens = norm(q).split(/\s+/).filter(Boolean);
    const cmds = getCommands().filter(c => tokens.every(k => norm(`${c.label} ${c.hint || ''}`).includes(k)));
    let settings = [];
    if (settingJump && tokens.length) {
      for (const f of F.list) {
        if (f.personal) continue;
        const tx = fieldText(f);
        const sec = F.sections.find(s => s.id === f.section);
        if (tokens.every(k => norm(`${tx.label} ${f.key}`).includes(k))) settings.push({ id: `s:${f.key}`, label: tx.label, icon: 'sliders', hint: sec ? sectionTitle(sec) : f.key, run: () => settingJump(f.key), isSetting: true });
        if (settings.length >= 12) break;
      }
    }
    return { tokens, list: [...cmds, ...settings] };
  }

  function draw() {
    const { tokens, list: found } = compute(input.value);
    items = found; active = Math.min(active, Math.max(0, items.length - 1));
    list.replaceChildren(...(items.length ? items.map((c, i) => h('li', { role: 'option', 'aria-selected': String(i === active), class: i === active ? 'active' : '',
      onClick: () => run(c), onPointermove: () => { active = i; mark2(); } },
    icon(c.icon || 'dot'), h('span', null, mark(c.label, tokens)), c.kbd ? h('span', { class: 'kbd', style: { marginLeft: 'auto' } }, c.kbd) : h('small', null, c.hint || (c.isSetting ? t('palette.setting') : ''))))
      : [h('div', { class: 'none' }, t('palette.none'))]));
  }
  function mark2() { [...list.children].forEach((li, i) => { li.classList.toggle('active', i === active); li.setAttribute('aria-selected', String(i === active)); }); list.children[active]?.scrollIntoView({ block: 'nearest' }); }
  function run(c) { dlg.close(); setTimeout(() => c.run(), 60); }

  input.addEventListener('input', () => { active = 0; draw(); });
  input.addEventListener('keydown', e => {
    if (e.key === 'ArrowDown') { e.preventDefault(); active = Math.min(items.length - 1, active + 1); mark2(); }
    else if (e.key === 'ArrowUp') { e.preventDefault(); active = Math.max(0, active - 1); mark2(); }
    else if (e.key === 'Enter' && items[active]) { e.preventDefault(); run(items[active]); }
  });

  const box = h('div', { class: 'palette', role: 'dialog', 'aria-modal': 'true', 'aria-label': t('palette.title'), style: { position: 'relative' } }, icon('search', 20), input, list,
    h('div', { class: 'palette-foot' }, h('span', null, h('span', { class: 'kbd' }, '↑↓'), ' ', t('palette.nav')), h('span', null, h('span', { class: 'kbd' }, '↵'), ' ', t('palette.run')), h('span', null, h('span', { class: 'kbd' }, 'Esc'), ' ', t('common.close'))));
  box.firstElementChild.classList.add('pi');
  const dlg = openDialog({ body: box, dismissible: true });
  dlg.el.replaceWith(box);
  /* the dialog's own Tab trap looks at the element just replaced: keep focus in the search field */
  box.addEventListener('keydown', e => { if (e.key === 'Tab') { e.preventDefault(); input.focus(); } });
  box.parentElement.style.alignItems = 'start';
  draw();
  setTimeout(() => input.focus(), 30);
  return dlg;
}

void cx; void field;
