// First-run welcome: language -> how to start. Shown once (prefs.welcomed), reopenable from Settings.

import { h, mount } from '../util.js';
import { icon, logoMark } from '../icons.js';
import { t, LANGS, lang, setLang } from '../i18n.js';
import { app, setPrefs, go, emit } from '../state.js';
import { btn } from '../ui/kit.js';
import { PRESETS, presetWallpaper, presetThumbSettings } from '../presets.js';
import { renderThumb } from '../gfx.js';
import { openNewTheme, importFiles, pickFiles } from './dialogs.js';

export function renderWelcome(root) {
  let step = 0;
  const wrap = h('div', { class: 'welcome fade-in' });
  const finish = () => { setPrefs({ welcomed: true }); go('/'); };

  function draw() {
    const dots = h('div', { class: 'steps' }, [0, 1].map(i => h('i', { class: i === step ? 'on' : '' })));
    let content;
    if (step === 0) {
      content = h('div', { class: 'col', style: { gap: '20px' } },
        h('div', { class: 'lang-grid' }, LANGS.map(l => h('button', { class: 'lang-btn', type: 'button', 'aria-pressed': String(lang() === l.code),
          onClick: async () => { await setLang(l.code); setPrefs({ lang: l.code }); emit('lang', l.code); draw(); } }, h('div', null, l.native, h('small', null, l.code.toUpperCase()))))),
        h('div', { class: 'foot' }, h('span', { class: 'dim' }, t('welcome.langHint')), btn(t('common.next'), { kind: 'primary', size: 'lg', onClick: () => { step = 1; draw(); } })));
    } else {
      const cards = PRESETS.slice(0, 6).map(p => {
        const cv = document.createElement('canvas'); cv.width = 400; cv.height = 225;
        renderThumb(cv, presetThumbSettings(p), { wallpaper: presetWallpaper(p, 400, 225) });
        cv.style.cssText = 'width:100%;height:100%;display:block';
        return h('button', { class: 'tcard', type: 'button', onClick: () => { setPrefs({ welcomed: true }); openNewTheme({ presetId: p.id }); } },
          h('div', { class: 'thumb' }, cv), h('div', { class: 'meta' }, h('div', { class: 'grow' }, h('b', null, t(`preset.${p.id}.name`)), h('small', null, t(`preset.${p.id}.desc`)))));
      });
      content = h('div', { class: 'col', style: { gap: '22px' } },
        h('div', { class: 'grid', style: { gridTemplateColumns: 'repeat(auto-fill, minmax(240px, 1fr))' } }, cards),
        h('div', { class: 'foot' }, h('div', { class: 'row' }, btn(t('welcome.blank'), { icon: 'plus', onClick: () => { setPrefs({ welcomed: true }); openNewTheme(); } }),
          btn(t('library.import'), { icon: 'import', onClick: async () => { const f = await pickFiles('.ztheme,.zip', true); if (f.length) { setPrefs({ welcomed: true }); await importFiles(f); go('/'); } } })),
        btn(t('welcome.skip'), { kind: 'ghost', onClick: finish })));
    }
    mount(wrap, h('div', { class: 'hero' }, logoMark('mark'),
      h('h1', null, t('welcome.title.a'), ' ', h('em', null, app.brand.product)),
      h('p', { class: 'lead' }, step === 0 ? t('welcome.lead') : t('welcome.lead2')), dots), content);
  }
  draw();
  mount(root, wrap);
  root.classList.add('scroll');
  return () => root.classList.remove('scroll');
}

void icon;
