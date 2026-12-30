// Dialogs: send to PS5, settings, about, health check, history, new theme, import.

import { h, cx, formatBytes, timeAgo, slugName } from '../util.js';
import { icon, logoMark } from '../icons.js';
import { t, has, LANGS, lang, setLang, fmtDate } from '../i18n.js';
import { api, ApiError, errText } from '../api.js';
import { app, emit, on, setPrefs, refreshPs5, loadThemes, go } from '../state.js';
import { openDialog, btn, toast, popover, fieldLabel, switchBox, confirmDialog } from '../ui/kit.js';
import { checkTheme, worst } from '../health.js';
import { PRESETS, presetWallpaper, presetThumbSettings } from '../presets.js';
import { renderThumb } from '../gfx.js';
import { makeThumb } from './thumbs.js';
import { openReport } from './submit.js';
import { iconLabel } from '../ui/sysicons.js';

const dotFor = s => ({ online: 'ok', checking: 'busy', offline: 'err' }[s] || '');

// ---------------------------------------------------------------- a newer version
// The server reads the update manifest at most once a day (app/server.py _api_update) and only its version number;
// the Studio says so once per version and keeps a line on the About page. Settings > General switches it off.
export async function lookForUpdate({ refresh = false, quiet = false } = {}) {
  if (!refresh && app.prefs.updateCheck === false) return null;
  try { app.update = await api.update(refresh); } catch { return null; }
  const u = app.update;
  if (!quiet && u.newer && app.prefs.updateSeen !== u.latest) {
    setPrefs({ updateSeen: u.latest });
    toast(t('update.toast', { version: u.latest }), { timeout: 15000, action: { label: t('update.open'), onClick: () => window.open(u.page, '_blank', 'noopener') } });
  }
  return u;
}

function updateLine() {
  const el = h('div', { class: 'row update-line', style: { gap: '10px', flexWrap: 'wrap' } });
  let busy = false;
  const paint = () => {
    const u = app.update;
    const off = app.prefs.updateCheck === false || (u && !u.enabled);
    const parts = off ? [h('span', { class: 'dim' }, t('update.off'))]
      : !u ? [h('span', { class: 'dim' }, t('update.unknown'))]
      : u.newer ? [icon('sparkles', 18), h('b', null, t('update.newer', { version: u.latest })),
        h('a', { class: 'btn sm', href: u.page, target: '_blank', rel: 'noopener' }, icon('link'), t('update.open'))]
      : u.latest ? [icon('check', 18), h('span', { class: 'muted' }, t('update.current'))]
      : [icon('warn', 18), h('span', { class: 'muted' }, t('update.failed'))];
    if (!off && u && u.checked) parts.push(h('span', { class: 'dim', style: { fontSize: 'var(--fs-sm)' } }, t('update.checked', { when: timeAgo(u.checked, lang()) })));
    if (!u || u.enabled) parts.push(btn(t('update.check'), { size: 'sm', kind: 'ghost', icon: 'refresh', disabled: busy, onClick: async () => {
      busy = true; paint();
      await lookForUpdate({ refresh: true, quiet: true });
      busy = false; paint();
    } }));
    el.replaceChildren(...parts);
  };
  paint();
  return el;
}

// ---------------------------------------------------------------- about
export function aboutContent() {
  const b = app.brand;
  return h('div', { class: 'col', style: { gap: '18px' } },
    h('div', { class: 'row about-head', style: { gap: '16px' } }, logoMark('mark'),
      h('div', null, h('h3', { style: { fontSize: 'var(--fs-xl)' } }, b.product), h('div', { class: 'muted' }, t('about.by', { author: b.author }), ` · v${b.version}`))),
    updateLine(),
    h('p', { class: 'muted' }, t('about.text')),
    h('div', null, h('div', { class: 'section-title', style: { margin: '0 0 10px' } }, h('h2', { style: { fontSize: 'var(--fs-lg)' } }, t('about.credits'))),
      h('div', { class: 'credit-list' }, (b.credits || []).map(c => h('div', null,
        h('div', { class: 'grow' }, h('b', null, `${c.name} `, h('span', { class: 'dim', style: { fontWeight: 400 } }, t('about.byname', { name: c.by }))), h('small', null, t(c.role))),
        h('a', { href: c.url, target: '_blank', rel: 'noopener', class: 'btn sm ghost' }, icon('link'), c.license))))),
    h('div', { class: 'row', style: { flexWrap: 'wrap' } }, btn(t('report.title'), { icon: 'warn', size: 'sm', cls: 'report-open', onClick: () => openReport() }), h('span', { class: 'dim', style: { fontSize: 'var(--fs-sm)' } }, t('report.note'))),
    h('div', { class: 'hint-box' }, icon('shield'), h('div', null, t('about.licenseNote'))),
    h('p', { class: 'dim', style: { fontSize: 'var(--fs-sm)' } }, t('about.disclaimer')));
}

export function openAbout() {
  openDialog({ title: t('about.title'), body: aboutContent(), size: 'wide', actions: [{ label: t('common.close'), kind: 'primary', value: true }] });
}

// ---------------------------------------------------------------- PS5 connection editor (shared by send + settings)
export function ps5Editor({ onChange } = {}) {
  const host = h('input', { class: 'input', placeholder: '192.168.0.42', value: app.ps5.cfg.host || '', spellcheck: 'false', 'aria-label': t('ps5.host') });
  const port = h('input', { class: 'input num', type: 'number', min: 1024, max: 65535, value: app.ps5.cfg.port || 4444, 'aria-label': t('ps5.port') });
  const result = h('div', { class: 'ctl-note' });
  const list = h('div', { class: 'col', style: { gap: '6px' }, hidden: true });
  const saveBtn = btn(t('ps5.save'), { kind: 'primary', size: 'sm', onClick: save });
  const testBtn = btn(t('ps5.test'), { size: 'sm', icon: 'wifi', onClick: test });
  const findBtn = btn(t('ps5.discover'), { size: 'sm', icon: 'search', onClick: discover });
  async function save() {
    try {
      app.ps5.cfg = await api.savePs5({ host: host.value.trim(), port: Number(port.value) || 4444 });
      app.ps5.status = app.ps5.cfg.host ? 'unknown' : 'unset';
      emit('ps5', app.ps5);
      result.textContent = '';
      onChange && onChange();
      return true;
    } catch (e) { result.textContent = e.message; result.style.color = 'var(--err)'; return false; }
  }
  async function test() {
    if (!(await save())) return;
    testBtn.classList.add('busy');
    await refreshPs5();
    testBtn.classList.remove('busy');
    const ok = app.ps5.status === 'online';
    const i = app.ps5.info || {};
    result.style.color = ok ? 'var(--ok)' : 'var(--err)';
    result.textContent = ok ? t('ps5.ok', { name: payloadName(i), version: i.version || '', fw: i.fw || '?' }) : t(`ps5.err.${i.reason || 'unreachable'}`);
    onChange && onChange();
  }
  async function discover() {
    findBtn.classList.add('busy');
    list.hidden = false;
    list.replaceChildren(h('div', { class: 'row dim' }, h('span', { class: 'spinner' }), t('ps5.searching')));
    try {
      const found = await api.ps5Discover();
      list.replaceChildren(...(found.length ? found.map(f => h('button', { class: 'btn subtle', type: 'button', style: { justifyContent: 'flex-start' }, onClick: () => { host.value = f.host; list.hidden = true; test(); } },
        icon('controller'), h('span', null, f.host), h('span', { class: 'dim' }, `${payloadName(f)} ${f.version || ''} · FW ${f.fw || '?'}`))) : [h('div', { class: 'hint-box warn' }, icon('warn'), t('ps5.none'))]));
    } catch (e) { list.replaceChildren(h('div', { class: 'hint-box err' }, icon('warn'), e.message)); }
    findBtn.classList.remove('busy');
  }
  const el = h('div', { class: 'col', style: { gap: '12px' } },
    h('div', { style: { display: 'grid', gridTemplateColumns: '1fr 96px', gap: '10px' } },
      h('div', null, fieldLabel(t('ps5.host'), host), host), h('div', null, fieldLabel(t('ps5.port'), port), port)),
    h('div', { class: 'row', style: { flexWrap: 'wrap' } }, saveBtn, testBtn, findBtn), list, result,
    h('div', { class: 'hint-box' }, icon('info'), h('div', null, t('ps5.help'))));
  host.addEventListener('keydown', e => { if (e.key === 'Enter') test(); });
  return { el, save, test, host };
}

/* the payload's own name: PS5 Theme Studio builds (1000 and up) report the engine's name
   "ZhiThemes" (kept for the attribution in its logs); older payloads are shown as they report */
function payloadName(i) {
  return Number(i.build) >= 1000 ? 'PS5 Theme Studio' : (i.name || 'ZhiThemes');
}

// ---------------------------------------------------------------- send to PS5
export async function openSend(name, session) {
  if (session) {
    /* never send an older copy than the one on screen */
    try { await session.flush(); } catch { toast(t('status.error'), { kind: 'err' }); return; }
  }
  const health = session ? checkTheme(session, {}) : [];
  const body = h('div', { class: 'col', style: { gap: '16px' } });
  let phase = 'ready'; // ready | off (the themes are off on the PS5: ask first) | sending | done | error
  let activate = true, turnedOn = false, stuck = false;
  let closed = false; // the dialog can be closed while it sends: the result then comes as a message
  let editing = false; // connection editor open: do not redraw over it
  let dlg;
  /* the stored picture is only renewed when the editor closes: from the editor, draw the look on screen */
  let thumbBox = null, liveThumb = null;
  if (session) {
    makeThumb(name, session.settings).then(cv => { liveThumb = cv; if (thumbBox) thumbBox.replaceChildren(cv); }).catch(() => {});
  }

  function conn() {
    const s = app.ps5.status, i = app.ps5.info || {};
    const line = s === 'online' ? `${app.ps5.cfg.host} · ${payloadName(i)} ${i.version || ''} · FW ${i.fw || '?'}`
      : s === 'unset' ? t('send.noPs5') : s === 'checking' ? t('ps5.checking') : t(`ps5.err.${(i && i.reason) || 'unreachable'}`);
    return h('div', { class: 'row', style: { gap: '14px', padding: '14px 16px', borderRadius: 'var(--r-md)', background: 'var(--bg-1)', border: '1px solid var(--line)' } },
      h('div', { style: { width: '42px', height: '42px', borderRadius: '12px', display: 'grid', placeItems: 'center', background: s === 'online' ? 'color-mix(in srgb, var(--ok) 14%, transparent)' : 'var(--bg-3)', color: s === 'online' ? 'var(--ok)' : 'var(--text-2)' } }, icon('wifi', 22)),
      h('div', { class: 'grow' }, h('b', { style: { fontWeight: 620 } }, s === 'online' ? t('send.found') : t('send.notConnected')), h('div', { class: 'muted', style: { fontSize: 'var(--fs-sm)' } }, line)),
      h('button', { class: 'btn sm ghost', type: 'button', onClick: editConn }, t('send.change')));
  }

  function summary() {
    const files = session ? session.assets.length : 0, bytes = session ? session.assets.reduce((n, a) => n + (a.size || 0), 0) : 0;
    const lvl = worst(health);
    thumbBox = h('div', { class: 'thumb' }, liveThumb || h('img', { alt: '', src: api.thumbUrl(name, Date.now()), onerror: e => e.target.remove() }));
    return h('div', { class: 'send-hero' }, thumbBox,
      h('div', { class: 'grow' }, h('b', { style: { fontSize: 'var(--fs-xl)', fontWeight: 650 } }, name),
        h('div', { class: 'muted', style: { marginTop: '2px' } }, t('send.files', { n: files }), ' · ', formatBytes(bytes)),
        h('div', { class: 'row', style: { marginTop: '10px', flexWrap: 'wrap' } },
          h('span', { class: cx('badge', lvl === 'ok' ? 'ok' : lvl === 'err' ? 'err' : 'warn') }, lvl === 'ok' ? t('health.ready') : t('health.hints', { n: health.filter(x => x.level !== 'ok').length })),
          health.filter(x => x.level === 'warn' || x.level === 'err').slice(0, 2).map(x => h('span', { class: 'dim', style: { fontSize: 'var(--fs-xs)' } }, t(`health.${x.id}.title`, x.vars))))));
  }

  function toggle() {
    return h('div', { class: 'row', style: { padding: '2px' } }, h('div', { class: 'grow' }, h('b', { style: { fontWeight: 560 } }, t('send.activate')), h('div', { class: 'ctl-note' }, t('send.activate.note'))),
      switchBox(t('send.activate'), activate, on => { activate = on; if (phase === 'off') { phase = 'ready'; render(); } }));
  }

  function footer() {
    const over = phase === 'done';
    dlg.el.querySelector('.dialog-foot').replaceChildren(...[
      btn(t(over || phase === 'sending' ? 'common.close' : 'common.cancel'), { kind: over ? 'primary' : 'ghost', onClick: () => dlg.close(null) }),
      over || phase === 'sending' ? null : btn(t('send.send'), { kind: 'primary', icon: 'send', onClick: () => run() })].filter(Boolean));
  }

  function render() {
    if (closed) return;
    editing = false;
    footer();
    if (phase === 'sending') {
      body.replaceChildren(summary(), h('div', { class: 'col', style: { gap: '9px', padding: '14px 16px', borderRadius: 'var(--r-md)', background: 'var(--accent-soft)' } },
        h('div', { class: 'row' }, h('span', { class: 'spinner' }), h('b', { class: 'grow' }, t('send.sending', { name }))),
        h('div', { class: 'progress indeterminate' }, h('i')), h('span', { class: 'ctl-note' }, t('send.wait'))));
    } else if (phase === 'done') {
      body.replaceChildren(h('div', { class: 'col', style: { alignItems: 'center', gap: '12px', padding: '14px 0 4px', textAlign: 'center' } },
        h('div', { class: 'check-anim' }, icon('check')), h('h3', { style: { fontSize: 'var(--fs-xl)' } }, t('send.done', { name })),
        h('p', { class: 'muted' }, t(stuck ? 'send.done.stuck' : activate ? 'send.done.active' : turnedOn ? 'send.done.turnedOn' : 'send.done.inactive'))));
    } else {
      body.replaceChildren(...[conn(), summary(), toggle(), phase === 'error' ? h('div', { class: 'hint-box err' }, icon('warn'), h('div', null, dlg._err)) : null,
        phase === 'off' ? h('div', { class: 'hint-box warn', role: 'alert' }, icon('warn'), h('div', { class: 'grow col', style: { gap: '10px', alignItems: 'flex-start' } },
          h('span', null, t('send.off')), btn(t('send.off.go'), { size: 'sm', onClick: () => run(true) }))) : null].filter(Boolean));
    }
  }

  function editConn() {
    const ed = ps5Editor({ onChange: () => { render(); } });
    editing = true;
    body.replaceChildren(h('b', null, t('send.change')), ed.el, h('div', { class: 'row' }, btn(t('common.back'), { size: 'sm', onClick: () => { phase = 'ready'; render(); } })));
  }

  async function run(turnOn = false) {
    if (phase === 'sending') return;
    if (app.ps5.status === 'unset' || !app.ps5.cfg.host) { editConn(); return; }
    phase = 'sending'; render();
    try {
      const r = await api.ps5Send(name, activate, turnOn);
      if (r && r.reason === 'themes-off') phase = 'off';
      else if (!r || r.ok === false) { phase = 'error'; const key = `send.err.${(r && r.reason) || 'failed'}`; dlg._err = t(has(key) ? key : 'send.err.failed') + (r && r.message ? ` (${r.message})` : ''); }
      else {
        phase = 'done'; turnedOn = !!r.turnedOn;
        stuck = !activate && !!r.activated; /* it should not have become the active theme, but switching back failed */
        refreshPs5();
      }
    } catch (e) { phase = 'error'; dlg._err = errText(e); }
    render();
    if (closed) toast(phase === 'done' ? t('send.done', { name }) : phase === 'off' ? t('send.off') : `${name}: ${dlg._err}`, { kind: phase === 'done' ? 'ok' : 'err', timeout: 9000 });
  }

  dlg = openDialog({ title: t('send.title'), icon: 'send', body, actions: [{ label: t('common.cancel'), kind: 'ghost', value: null }] });
  render();
  // Follow the connection status while the dialog is open (a check may already be running).
  const off = on('ps5', () => { if (!editing && (phase === 'ready' || phase === 'off' || phase === 'error')) render(); });
  dlg.result.then(() => { closed = true; off(); });
  refreshPs5();
  return dlg.result;
}

// ---------------------------------------------------------------- health
export function openHealth(session, ctx, onFix) {
  const items = checkTheme(session, ctx);
  for (const { vars } of items) if (vars?.icons) vars.names = vars.icons.slice(0, 5).map(iconLabel).join(', ') + (vars.icons.length > 5 ? ' …' : '');
  const ico = { ok: 'check', info: 'info', warn: 'warn', err: 'warn' };
  const list = h('div', { class: 'health-list' }, items.map(it => h('div', { class: cx('health-item', it.level) }, icon(ico[it.level], 18),
    h('div', { class: 'grow' }, h('b', null, t(`health.${it.id}.title`, it.vars)), h('p', null, t(`health.${it.id}.text`, it.vars))),
    it.fix ? btn(t(it.fix.labelKey), { size: 'sm', onClick: () => { session.patch(it.fix.patch, { label: t(it.fix.labelKey) }); dlg.close(); onFix && onFix(); } }) : null)));
  const dlg = openDialog({ title: t('health.title'), icon: 'shield', body: list, actions: [{ label: t('common.close'), kind: 'primary', value: true }] });
  return dlg.result;
}

// ---------------------------------------------------------------- history popover
export function openHistory(anchor, session) {
  return popover(anchor, (el, p) => {
    el.style.minWidth = '280px';
    const rows = session.undoStack.slice().reverse().slice(0, 40);
    el.append(h('div', { class: 'menu-title' }, t('history.title')));
    if (!rows.length) el.append(h('div', { class: 'dim', style: { padding: '10px' } }, t('history.empty')));
    rows.forEach((e, i) => {
      el.append(h('button', { class: 'menu-item', type: 'button', onClick: () => { session.rewindTo(session.undoStack.length - 1 - i); p.close(); } },
        icon(i === 0 ? 'dot' : 'history'), h('span', { class: 'grow' }, e.label), h('span', { class: 'dim', style: { fontSize: 'var(--fs-xs)' } }, timeAgo(e.time / 1000, lang()))));
    });
  }, { side: 'top', align: 'start', label: t('history.title') });
}

// ---------------------------------------------------------------- new theme
export function openNewTheme({ presetId = '' } = {}) {
  let chosen = presetId;
  const input = h('input', { class: 'input', placeholder: t('new.placeholder'), maxlength: 40, spellcheck: 'false', 'aria-label': t('new.name') });
  const err = h('div', { class: 'field-help', style: { color: 'var(--err)' }, hidden: true });
  const cards = [{ id: '', blank: true }, ...PRESETS].map(p => {
    const cv = document.createElement('canvas');
    cv.width = 240; cv.height = 135;
    if (p.blank) renderThumb(cv, {}, {}); else { const w = presetWallpaper(p, 480, 270); renderThumb(cv, presetThumbSettings(p), { wallpaper: w }); }
    const b = h('button', { class: 'opt', type: 'button', 'aria-pressed': String(p.id === chosen), style: { padding: '8px' }, onClick: () => { chosen = p.id; cards.forEach(c => c.el.setAttribute('aria-pressed', String(c.id === chosen))); } },
      h('div', { style: { width: '100%', aspectRatio: '16/9', borderRadius: '8px', overflow: 'hidden' } }, cv),
      h('span', null, p.blank ? t('new.blank') : t(`preset.${p.id}.name`)));
    cv.style.width = '100%'; cv.style.height = '100%';
    return { id: p.id, el: b };
  });
  const starts = h('div', { class: 'opt-grid', style: { gridTemplateColumns: 'repeat(auto-fill, minmax(150px, 1fr))' } }, cards.map(c => c.el));
  const body = h('div', { class: 'col', style: { gap: '16px' } },
    h('div', null, fieldLabel(t('new.name'), input), input, err),
    h('div', null, fieldLabel(t('new.start'), starts), starts));
  const dlg = openDialog({
    title: t('new.title'), icon: 'plus', body, size: 'wide',
    actions: [{ label: t('common.cancel'), kind: 'ghost', value: null }, { label: t('new.create'), kind: 'primary', close: false, onClick: () => submit() }],
  });
  let creating = false; /* Enter twice must not send two requests */
  async function submit() {
    if (creating) return false;
    const name = slugName(input.value);
    if (!name) { err.textContent = t('new.invalid'); err.hidden = false; input.focus(); return false; }
    creating = true;
    try {
      const made = await api.createTheme({ name, author: app.prefs.author ?? app.brand.author, settings: {} });
      await loadThemes();
      app.pendingPreset = chosen ? { theme: made.name || name, id: chosen } : null;
      dlg.close({ name: made.name || name });
      go(`/edit/${encodeURIComponent(made.name || name)}`);
    } catch (e) { err.textContent = errText(e); err.hidden = false; return false; } finally { creating = false; }
    return true;
  }
  input.addEventListener('keydown', e => { if (e.key === 'Enter') { e.preventDefault(); submit(); } });
  input.addEventListener('input', () => { err.hidden = true; });
  setTimeout(() => input.focus(), 40);
  return dlg.result;
}

/** a few names of a list, for a message */
const names = list => list.slice(0, 5).join(', ') + (list.length > 5 ? ' …' : '');

// ---------------------------------------------------------------- import
export async function importFiles(files) {
  const list = [...files].filter(f => /\.(ztheme|zip)$/i.test(f.name));
  if (!list.length) { toast(t('import.none'), { kind: 'warn' }); return; }
  let last = null;
  for (const f of list) {
    try {
      const r = await api.importPack(f);
      const name = r.theme || r.name;   // each toast opens its own theme
      last = name;
      const left = r.left || [];
      toast(left.length ? t('import.left', { name, files: names(left) }) : t('import.ok', { name }), { kind: left.length ? 'warn' : 'ok', timeout: left.length ? 9000 : undefined, action: { label: t('common.open'), onClick: () => go(`/edit/${encodeURIComponent(name)}`) } });
    } catch (e) { toast(t('import.fail', { name: f.name, msg: errText(e) }), { kind: 'err' }); }
  }
  await loadThemes();
  return last;
}

export function pickFiles(accept, multiple = false) {
  return new Promise(res => {
    const i = h('input', { type: 'file', accept, multiple, style: { display: 'none' } });
    i.addEventListener('change', () => { res([...i.files]); i.remove(); });
    i.addEventListener('cancel', () => { res([]); i.remove(); });
    document.body.append(i);
    i.click();
  });
}

// ---------------------------------------------------------------- settings
export function openSettings(tab = 'general') {
  let cur = tab;
  const body = h('div', { style: { minHeight: '380px' } });
  const tabs = h('div', { class: 'tabs', role: 'tablist', style: { margin: '0 -4px 16px' } });
  const defs = [['general', 'settings.general'], ['ps5', 'settings.ps5'], ['library', 'settings.library'], ['about', 'settings.about']];
  const dlg = openDialog({ title: t('settings.title'), icon: 'settings', body: h('div', null, tabs, body), size: 'wide', actions: [{ label: t('common.close'), kind: 'primary', value: true }] });

  function render() {
    dlg.el.querySelector('.dialog-head h2').textContent = t('settings.title'); /* the language can change in here */
    dlg.el.querySelector('.dialog-head button').setAttribute('aria-label', t('common.close'));
    dlg.el.querySelector('.dialog-foot button span').textContent = t('common.close');
    tabs.replaceChildren(...defs.map(([id, key]) => h('button', { role: 'tab', 'aria-selected': String(cur === id), onClick: () => { cur = id; render(); } }, t(key))));
    body.replaceChildren(cur === 'general' ? general() : cur === 'ps5' ? ps5Editor().el : cur === 'library' ? library() : aboutContent());
  }

  function seg(items, value, onPick) {
    return h('div', { class: 'seg' }, items.map(([v, label]) => h('button', { type: 'button', 'aria-pressed': String(v === value), onClick: () => { onPick(v); render(); } }, label)));
  }

  function general() {
    const hues = [[218, '#5b9bff'], [255, '#8b7bff'], [172, '#2dd4bf'], [14, '#ff7a59'], [330, '#ff5fa8']];
    const author = h('input', { class: 'input', value: app.prefs.author ?? app.brand.author, maxlength: 40, 'aria-label': t('settings.author') });
    author.addEventListener('change', () => setPrefs({ author: author.value.trim() }));
    const langs = h('div', { class: 'lang-grid' }, LANGS.map(l => h('button', { class: 'lang-btn', type: 'button', lang: l.code, 'aria-pressed': String(lang() === l.code),
      onClick: async () => { await setLang(l.code); setPrefs({ lang: l.code }); emit('lang', l.code); render(); } }, h('div', null, l.native, h('small', null, l.code.toUpperCase())))));
    const looks = seg([['dark', t('settings.dark')], ['light', t('settings.light')], ['system', t('settings.system')]], app.prefs.appearance || 'dark', v => setPrefs({ appearance: v }));
    const accents = h('div', { class: 'swatches' }, hues.map(([hue, col]) => { const on = (app.prefs.accentHue ?? 218) === hue;
      return h('button', { class: cx('swatch', on && 'on'), type: 'button', style: { background: col, width: '30px', height: '30px' }, 'aria-label': col, 'aria-pressed': String(on), onClick: () => { setPrefs({ accentHue: hue }); render(); } }); }));
    const row = (key, checked, onChange) => h('div', { class: 'row' }, h('div', { class: 'grow' }, h('b', { style: { fontWeight: 560 } }, t(key)), h('div', { class: 'ctl-note' }, t(`${key}.note`))),
      switchBox(t(key), checked, onChange));
    return h('div', { class: 'col', style: { gap: '22px' } },
      h('div', null, fieldLabel(t('settings.language'), langs), langs),
      h('div', null, fieldLabel(t('settings.appearance'), looks), looks),
      h('div', null, fieldLabel(t('settings.accent'), accents), accents),
      row('settings.motion', app.prefs.reduceMotion, on => setPrefs({ reduceMotion: on })),
      row('settings.updates', app.prefs.updateCheck !== false, on => setPrefs({ updateCheck: on })),
      h('div', null, fieldLabel(t('settings.author'), author), author, h('div', { class: 'field-help' }, t('settings.author.help'))));
  }

  /* a theme that cannot be packed (a file is locked, a picture too big) is said before the download, not found out later */
  async function backup() {
    try {
      const { left } = await api.backupCheck();
      if (left.length && !(await confirmDialog({ title: t('settings.backup'), icon: 'warn', message: t('settings.backup.left', { names: names(left.map(x => x.name)) }), confirmLabel: t('settings.backup.go') }))) return;
      const a = h('a', { href: api.backupUrl(), download: 'ps5-theme-studio-backup.zip' });
      document.body.append(a); a.click(); a.remove();
    } catch (e) { toast(errText(e), { kind: 'err' }); }
  }

  function library() {
    const info = app.info || {};
    return h('div', { class: 'col', style: { gap: '18px' } },
      h('dl', { class: 'kv' }, h('dt', null, t('settings.themes')), h('dd', null, String(app.themes.length)), h('dt', null, t('settings.dataDir')), h('dd', { class: 'mono', style: { fontSize: 'var(--fs-sm)' } }, info.dataDir || '—')),
      h('div', { class: 'row', style: { flexWrap: 'wrap' } },
        btn(t('settings.backup'), { icon: 'export', onClick: () => backup() }),
        btn(t('settings.restore'), { icon: 'import', onClick: async () => {
          const [f] = await pickFiles('.zip');
          if (!f) return;
          try {
            const r = await api.restore(f);
            await loadThemes();
            toast(t('settings.restored', { n: (r.restored || []).length }), { kind: 'ok' });
            if ((r.failed || []).length) toast(t('settings.restore.failed', { names: names(r.failed.map(x => x.file)) }), { kind: 'err', timeout: 20000 });
            if ((r.incomplete || []).length) toast(t('settings.restore.incomplete', { names: names(r.incomplete.map(x => x.theme)) }), { kind: 'warn', timeout: 20000 });
            render();
          } catch (e) { toast(errText(e), { kind: 'err' }); }
        } }),
        h('a', { class: 'btn ghost', href: '/classic', target: '_blank', rel: 'noopener' }, icon('sliders'), t('settings.classic'))),
      h('p', { class: 'ctl-note' }, t('settings.classic.note')),
      h('div', null, btn(t('settings.welcomeAgain'), { size: 'sm', kind: 'ghost', icon: 'sparkles', onClick: () => { dlg.close(); setPrefs({ welcomed: false }); go('/welcome'); } })));
  }

  render();
  return dlg.result;
}

void ApiError; void fmtDate; void dotFor;
