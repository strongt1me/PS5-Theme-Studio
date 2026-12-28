// Start-up sounds (experimental): the "Start-up sound" tab of the home screen view. A WAV or MP3 of the user's
// replaces the sound the PS5 plays when it is switched on or comes back from rest mode; "Restore original" puts the
// console's own file back. Everything on the console is done by Home Screen Manager (the one PS5 Theme Studio builds
// for its payload): it converts, keeps a checked copy of the console's own file before it writes, and puts that back
// byte for byte. Nothing here writes to the console itself.

import { h, cx, mount, sleep } from '../util.js';
import { icon } from '../icons.js';
import { t, has, lang } from '../i18n.js';
import { api } from '../api.js';
import { btn, toast, confirmDialog } from '../ui/kit.js';
import { pickFiles } from './dialogs.js';
import * as M from '../bootsound-model.js';

const POLL_MS = 700;
const LOST_AFTER = 12;            // looks at a job without an answer before giving up (the job itself runs on the console)
const ART = { cold: 'bolt', warm: 'moon' };

// One job for the whole Studio: it runs on the console, so it goes on while you are on another page, and the tab
// shows it again when you come back. The volume chosen for the next sound is remembered as well.
const job = { on: false, which: '', name: '', sending: false, sent: 0, fraction: 0, step: 'read', cancelling: false, ctl: null, view: null };
const volume = { cold: 0, warm: 0 };

/** {el, show(), reload(), dispose()}. tools: what the home view already has (its cards for "not reachable" and so on). */
export function bootSoundPane({ stateCard, failCard, describe, retryBtn }) {
  let alive = true, loading = false, shown = false;
  const S = { state: null, fail: null, busy: '' };      // busy: the sound that is being put back
  const el = h('div', { class: 'bs' });

  const secs = v => t('boot.seconds', { value: M.seconds(v, lang()) });
  const volText = v => { const d = M.decibel(v, lang()); return d ? t('boot.volume.db', { db: d }) : t('boot.volume.same'); };

  function message(e, reset) {
    const key = M.errorKey(e && e.code, reset, has);
    if (key) return t(key);
    if (e && e.reason && e.reason !== 'rejected') return describe(e);
    return (e && e.message) || t('boot.err.failed');
  }

  // ---------------------------------------------------------------- loading
  async function load() {
    if (loading) return;
    loading = true;
    try {
      const r = await api.bootSound();
      if (!alive) return;
      if (r && r.ok === false) { S.fail = r; S.state = null; } else { S.state = r; S.fail = null; }
    } catch (e) {
      if (!alive) return;
      S.fail = { reason: e.code === 'offline' ? '' : e.code, code: e.code, message: e.message }; S.state = null;
    } finally { loading = false; }
    if (alive) draw();
  }

  // ---------------------------------------------------------------- drawing
  function draw() {
    if (!shown) return;
    const spot = focusSpot();
    if (S.fail) mount(el, failView(S.fail));
    else if (!S.state) mount(el, h('div', { class: 'hm-skel', 'aria-hidden': 'true' }, h('div', { class: 'skeleton hero' }), h('div', { class: 'bs-cards' }, M.SOUNDS.map(() => h('div', { class: 'skeleton bs-skel' })))));
    else mount(el, warning(), h('div', { class: 'bs-cards' }, M.SOUNDS.map(card)), notes());
    refocus(spot);
  }

  function failView(e) {
    if (e.reason === 'no-bootsound') return stateCard('warn', t('boot.old.title'), t('boot.old.text'), retryBtn());
    return failCard(Object.assign(new Error(e.message || e.reason || ''), e));
  }

  function warning() {
    return h('div', { class: 'hint-box warn bs-warn', role: 'note' }, icon('shield'),
      h('div', { class: 'grow' }, h('b', null, t('boot.warn.title'), ' ', h('span', { class: 'badge warn' }, t('boot.experimental'))),
        h('div', null, t('boot.warn.text'))));
  }

  function notes() {
    return h('div', null,
      h('p', { class: 'hm-note' }, icon('info', 15), h('span', null, t('boot.note.how'))),
      h('p', { class: 'hm-note' }, icon('info', 15), h('span', null, t('boot.note.when'))),
      h('div', { class: 'hm-credit' }, icon('info', 14), h('span', null, t('boot.credit', { version: S.state.version || '' }))));
  }

  function fact(label, value) { return h('div', { class: 'bs-fact' }, h('dt', null, label), h('dd', null, value)); }

  function problem(which, s, st) {
    const box = (kind, text) => h('div', { class: cx('hint-box', kind, 'bs-problem') }, icon('warn'), h('div', { class: 'grow' }, text));
    if (st === 'damaged') return box('err', t('boot.state.damaged'));
    if (st === 'broken') return box('err', t('boot.state.broken'));
    if (st === 'changed') return box('warn', t('boot.state.changed'));
    if (st === 'gone') return box('warn', t('boot.state.gone', { file: s.file }));
    if (st === 'missing') return box('warn', t('boot.state.missing', { file: (s && s.file) || '' }));
    if (st === 'blocked') return box('warn', has(`boot.why.${s.whyCode}`) ? t(`boot.why.${s.whyCode}`) : (s.why || t('boot.why.other')));
    return null;
  }

  function card(which) {
    const s = S.state.sounds[which], st = M.status(s);
    const mine = s.custom && st !== 'changed';
    const running = job.on && job.which === which;
    const locked = job.on || !!S.busy;
    const facts = h('dl', { class: 'bs-facts' },
      fact(t('boot.fact.now'), mine ? (s.name || t('boot.badge.custom')) : st === 'missing' ? '–' : t('boot.now.original')),
      s.seconds ? fact(t('boot.fact.length'), secs(s.seconds)) : null,
      mine && s.soundSeconds ? fact(t('boot.fact.yours'), s.cut ? t('boot.fact.cut', { length: secs(s.soundSeconds), fit: secs(s.seconds) }) : secs(s.soundSeconds)) : null,
      mine ? fact(t('boot.fact.volume'), volText(s.volumeDb)) : null);
    const head = h('div', { class: 'bs-top' },
      h('span', { class: 'art' }, icon(ART[which])),
      h('div', { class: 'grow' },
        h('h3', null, t(`boot.${which}.title`), ' ', h('span', { class: cx('badge', mine ? 'accent' : '') }, t(mine ? 'boot.badge.custom' : 'boot.badge.original'))),
        h('p', null, t(`boot.${which}.when`), ' · ', h('span', { class: 'mono' }, s.file))));
    return h('section', { class: cx('bs-card', mine && 'on'), 'data-id': `s:${which}`, 'aria-busy': String(running || S.busy === which) },
      head, facts, problem(which, s, st), running ? progress() : controls(which, s, locked));
  }

  function controls(which, s, locked) {
    const able = M.canSet(s);
    const lo = S.state.volMin, hi = S.state.volMax;
    const fill = h('div', { class: 'fill' });
    const out = h('output', { class: 'bs-volval' });
    const range = h('input', { type: 'range', min: String(lo), max: String(hi), step: '1', value: String(volume[which]), disabled: !able || locked, 'aria-label': t('boot.volume') });
    const paint = () => { fill.style.width = `${(volume[which] - lo) / (hi - lo) * 100}%`; out.textContent = volText(volume[which]); };
    range.addEventListener('input', () => { volume[which] = M.clampVolume(range.value, S.state); paint(); });
    volume[which] = M.clampVolume(volume[which], S.state);
    paint();
    return h('div', { class: 'bs-ctl' },
      able && h('label', { class: 'bs-vol' }, h('span', { class: 'bs-vollabel' }, t('boot.volume')),
        h('div', { class: 'slider' }, h('div', { class: 'rail' }), fill, range), out),
      h('div', { class: 'bs-acts' },
        btn(t(M.replaces(s) ? 'boot.replace' : 'boot.choose'), { icon: 'upload', kind: 'primary', size: 'sm', cls: 'bs-pick', disabled: !able || locked, onClick: () => choose(which) }),
        btn(t('boot.restore'), { icon: 'reset', size: 'sm', cls: cx('bs-reset', S.busy === which && 'busy'), disabled: !M.canReset(s) || locked, onClick: () => restore(which) })));
  }

  function progress() {
    const pct = M.percent(job);
    const text = job.cancelling ? t('boot.cancelling') : job.sending ? t('boot.step.send') : t(`boot.step.${job.step}`);
    return h('div', { class: 'bs-run', role: 'status', 'aria-live': 'polite' },
      h('div', { class: 'row' }, h('span', { class: 'spinner' }), h('span', { class: 'grow ellipsis' }, text), h('small', { class: 'dim' }, `${pct} %`)),
      h('div', { class: 'progress' }, h('i', { style: { width: `${pct}%` } })),
      h('div', { class: 'row bs-runfoot' }, h('small', { class: 'dim grow ellipsis' }, job.name),
        btn(t('common.cancel'), { size: 'sm', kind: 'ghost', cls: 'bs-cancel', disabled: job.cancelling || (!job.sending && !M.canCancel(job.step)), onClick: cancel })));
  }

  // a redraw replaces the cards; the focus goes back to the same control of the same card
  const controlsOf = x => [...x.querySelectorAll('button, input')];
  function focusSpot() {
    const a = document.activeElement, c = a && el.contains(a) ? a.closest('[data-id]') : null;
    return c ? { id: c.dataset.id, cls: [...a.classList].find(k => k.startsWith('bs-')) || '', i: controlsOf(c).indexOf(a) } : null;
  }
  function refocus(spot) {
    if (!spot || !alive) return;
    const a = document.activeElement;
    if (a && a !== document.body && a.isConnected) return;       // the focus is somewhere on purpose
    const c = el.querySelector(`[data-id="${CSS.escape(spot.id)}"]`);
    if (!c) return;
    const list = controlsOf(c), ok = x => x && !x.disabled;
    const target = [spot.cls && c.querySelector(`.${spot.cls}`), list[spot.i], ...list].find(ok);
    if (target) target.focus({ preventScroll: true });
  }

  // ---------------------------------------------------------------- a sound of your own
  async function choose(which) {
    if (job.on || S.busy) return;
    const [file] = await pickFiles(M.ACCEPT);
    if (!file || !alive) return;
    const bad = M.fileProblem(file, S.state && S.state.maxUpload);
    if (bad) { toast(t(`boot.file.${bad}`, { name: file.name }), { kind: 'warn', timeout: 7000 }); return; }
    const s = S.state.sounds[which];
    const ok = await confirmDialog({
      title: t(`boot.${which}.confirm`), icon: 'upload', confirmLabel: t('boot.confirm.go'),
      message: t(M.replaces(s) ? 'boot.confirm.again' : 'boot.confirm.text', { name: file.name, length: secs(s.seconds) }),
    });
    if (ok && !job.on) run(which, file);
  }

  function cancel() {
    if (!job.on || job.cancelling) return;
    job.cancelling = true;
    if (job.sending) job.ctl.abort();                 // still on its way to the console: nothing has started there
    else api.bootSoundCancel().catch(() => {});
    if (job.view) job.view.changed();
  }

  // ---------------------------------------------------------------- the console's own sound back
  async function restore(which) {
    if (job.on || S.busy) return;
    const ok = await confirmDialog({ title: t('boot.restore.title'), message: t(`boot.${which}.restore`), confirmLabel: t('boot.restore'), icon: 'reset' });
    if (!ok || !alive || job.on || S.busy) return;
    S.busy = which; draw();
    try {
      const r = await api.bootSoundReset(which);
      if (r && r.ok === false) toast(t('boot.restore.fail', { message: message(r, true) }), { kind: 'err', timeout: 12000 });
      else {
        if (alive && S.state) S.state = { ...S.state, ...r, version: S.state.version };
        toast(t(r.noteCode ? `boot.restore.${r.noteCode}` : 'boot.restore.done'), { kind: r.noteCode === 'changed' ? 'warn' : 'ok', timeout: r.noteCode ? 9000 : 5000 });
      }
    } catch (e) { toast(t('boot.restore.fail', { message: e.message || t('boot.err.failed') }), { kind: 'err', timeout: 9000 }); }
    S.busy = '';
    if (alive) { draw(); if (!S.state || S.fail) load(); }
  }

  // ---------------------------------------------------------------- start
  const hook = { changed: () => { if (alive) draw(); }, finished: () => { if (alive) load(); } };
  job.view = hook;

  return {
    el,
    /** the tab is on screen: draws, and asks the console the first time */
    show() { shown = true; draw(); if (!S.state && !S.fail) load(); },
    reload() { S.fail = null; if (!S.state) draw(); return load(); },
    dispose() { alive = false; if (job.view === hook) job.view = null; },
  };
}

// The job itself: it belongs to the Studio, not to the tab, so that leaving the page loses neither it nor its outcome.
async function run(which, file) {
  Object.assign(job, { on: true, which, name: file.name, sending: true, sent: 0, fraction: 0, step: 'read', cancelling: false, ctl: new AbortController() });
  const tell = () => { if (job.view) job.view.changed(); };
  const fail = (text, kind = 'err') => toast(t('boot.fail', { message: text }), { kind, timeout: 12000 });
  const say = r => { const key = M.errorKey(r && r.code, false, has); return key ? t(key) : (r && r.message) || t('boot.err.failed'); };
  tell();
  try {
    let r;
    try {
      r = await api.bootSoundUpload(which, file, volume[which], p => { job.sent = p; tell(); }, job.ctl.signal);
    } catch (e) {
      if (e.code === 'aborted') toast(t('boot.err.cancelled'), { kind: 'info' });
      else fail(has(`boot.upload.${e.code}`) ? t(`boot.upload.${e.code}`) : e.message);
      return;
    }
    if (!r || r.ok === false) {
      fail(r && r.reason && r.reason !== 'rejected' && has(`ps5.err.${r.reason}`) ? t(`ps5.err.${r.reason}`) : r && r.reason === 'no-bootsound' ? t('boot.old.title') : say(r));
      return;
    }
    job.sending = false; tell();
    let lost = 0;
    for (;;) {
      await sleep(POLL_MS);
      let j;
      try { j = await api.bootSoundJob(r.job); } catch { j = null; }
      if (!j || (j.ok === false && j.code !== 'no-job')) {
        if (++lost >= LOST_AFTER) { fail(t('boot.err.lost'), 'warn'); return; }
        continue;
      }
      lost = 0;
      if (j.ok === false) { fail(t('boot.err.no-job'), 'warn'); return; }       // Home Screen Manager was restarted
      job.fraction = j.fraction; job.step = j.step; tell();
      if (!j.done) continue;
      if (j.result && j.result.ok) toast(t(`boot.${which}.done`), { kind: 'ok', timeout: 8000 });
      else if (j.result && j.result.cancelled) toast(t('boot.err.cancelled'), { kind: 'info' });
      else fail(say(j.result));
      return;
    }
  } finally {
    job.on = false; job.sending = false; job.cancelling = false; job.ctl = null;
    if (job.view) { job.view.changed(); job.view.finished(); }
  }
}

addEventListener('beforeunload', e => { if (job.on && job.sending) { e.preventDefault(); e.returnValue = ''; } });
