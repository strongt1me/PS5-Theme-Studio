// A theme whose changes could not be saved, or that was saved in another window meanwhile: the user decides.

import { h } from '../util.js';
import { t } from '../i18n.js';
import { errText } from '../api.js';
import { openDialog } from '../ui/kit.js';

const ask = (title, text, actions) => openDialog({ title, icon: 'warn', size: 'narrow', dismissible: false, body: h('p', { class: 'muted' }, text), actions }).result;

/** the theme was saved in another window since this one read it -> true: keep this window's version */
export const keepMine = session => ask(t('conflict.title'), t('conflict.text', { name: session.name }),
  [{ label: t('conflict.other'), kind: 'ghost', value: false }, { label: t('conflict.mine'), kind: 'primary', value: true, autofocus: true }]);

/** saves before the theme is left; asks as long as that fails -> true when everything is saved, false when given up */
export async function saveOrAsk(session) {
  for (;;) {
    try { await session.flush(); return true; } catch (e) {
      if (e.code === 'changed') {
        if (!(await keepMine(session))) return false;
        session.rev = '';
      } else if (!(await ask(t('unsaved.title'), t('unsaved.text', { name: session.name, msg: errText(e) }),
        [{ label: t('unsaved.drop'), kind: 'ghost', value: false }, { label: t('unsaved.again'), kind: 'primary', value: true, autofocus: true }]))) return false;
    }
  }
}
