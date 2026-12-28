// The fonts that come with the Studio, each drawn in itself.

import { h } from '../util.js';
import { t } from '../i18n.js';
import { bundledFonts, fontUrl, licenseUrl } from '../fonts.js';
import { openDialog } from './kit.js';

const GROUPS = ['hand', 'game', 'clean', 'show'];

/** -> the font that was clicked (an entry of bundledFonts()), or null */
export function pickFont(current) {
  const fonts = bundledFonts(), faces = [];
  let dlg;
  const card = f => {
    const family = `zt-pick-${f.id}`;
    const sample = h('span', { class: 'sample', style: { fontFamily: `"${family}"` } }, t('font.sample'));
    const small = h('span', { class: 'sample small', style: { fontFamily: `"${family}"` } }, 'ÄÖÜ é ñ ç 0123');
    const chosen = f.files.some(x => x.file === current);
    const el = h('button', { class: 'opt fontcard loading', type: 'button', 'aria-pressed': String(chosen), 'aria-label': f.name, onClick: () => dlg.close(f) },
      sample, small, h('span', { class: 'nm' }, f.name));
    const face = new FontFace(family, `url("${fontUrl(f.files[0].file)}")`, f.weight ? { weight: String(f.weight) } : {});
    faces.push(face);
    face.load().then(() => {
      document.fonts.add(face);
      el.classList.remove('loading');
      const room = el.clientWidth - 28;   // without the card's padding
      for (const [line, size] of [[sample, 28], [small, 17]]) {
        if (room > 0 && line.offsetWidth > room) line.style.fontSize = `${Math.floor(size * room / line.offsetWidth)}px`;
      }
    }, () => el.classList.add('failed'));
    return el;
  };
  const body = h('div', { class: 'col', style: { gap: '12px' } },
    ...GROUPS.flatMap(g => [h('h3', { class: 'sysicon-head' }, t(`font.grp.${g}`)), h('div', { class: 'opt-grid font-grid' }, fonts.filter(f => f.group === g).map(card))]),
    h('details', { class: 'font-licenses' }, h('summary', null, t('font.licenses')),
      h('p', { class: 'ctl-note' }, fonts.flatMap((f, i) => [i ? ' · ' : '', h('a', { href: licenseUrl(f), target: '_blank', rel: 'noopener' }, `${f.name} (${f.license})`)]))));
  dlg = openDialog({ title: t('font.gallery'), icon: 'type', size: 'wide', body, onClose: () => { for (const f of faces) document.fonts.delete(f); } });
  return dlg.result;
}
