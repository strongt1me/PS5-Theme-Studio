// Editor view: category rail, settings panel, live preview stage, status bar.

import { h, cx, mount, throttleRaf, debounce, clamp, downloadBlob } from '../util.js';
import { icon } from '../icons.js';
import { t, has, onLang, fieldText, sectionTitle, lang, optionLabel } from '../i18n.js';
import { api } from '../api.js';
import { app, emit, on, go } from '../state.js';
import { F, field, isVisible } from '../fields.js';
import { ThemeSession } from '../session.js';
import { CATEGORIES, categoryById, TARGET_MAP } from '../schema.js';
import { buildControl } from '../ui/controls.js';
import { buildMacro } from '../macros.js';
import { btn, menu, toast, openDialog } from '../ui/kit.js';
import { cropWallpaper } from '../ui/crop.js';
import { AUDIO_FILE, musicMp4 } from '../music.js';
import { extractPalette, averageLuminance, canvasToBlob } from '../gfx.js';
import { PRESETS, applyPreset, presetWallpaper, presetThumbSettings } from '../presets.js';
import { checkTheme, worst } from '../health.js';
import { renderThumb } from '../gfx.js';
import { openSend, openHealth, openHistory } from './dialogs.js';
import { storeThumb } from './thumbs.js';

const SCENES = ['home', 'hub', 'settings', 'trophies'];
const TARGETS = ['background', 'particles', 'tabs', 'icons', 'clock', 'tiles', 'focus', 'title', 'buttons', 'trophies', 'userinfo', 'footer'];
let lastCat = 'tiles';

/** reuse: the session of this theme from the view before (language switch, rename), with its history */
export async function renderEditor(view, status, name, stale = () => false, reuse = null) {
  let session = reuse;
  if (!session) {
    let theme;
    try { theme = await api.theme(name); } catch (e) { if (stale()) return () => {}; toast(t('editor.loadFail', { name }), { kind: 'err' }); go('/'); return () => {}; }
    if (stale()) return () => {}; /* the user went elsewhere while the theme loaded */
    session = new ThemeSession(theme);
  }
  app.session = session;
  emit('session', session);

  const state = { cat: lastCat, query: '', scene: 'home', compare: false, guides: { safeArea: false, grid: false }, adv: { experimental: false, changedOnly: false } };
  let palette = [], wallLum = null, pv = null;
  const registry = new Set(); // built controls currently in the panel
  const openGroups = new Set(JSON.parse(localStorage.getItem('studio.open') || '["presets","accent","rounding","shape","count","focus","wallpaper","fade","tabs","quick","font","title","glow","anims","music","videosound","sys","offline","hiderow"]'));
  /* a page with one group only starts with it open */
  for (const c of CATEGORIES) if (c.groups.length === 1) openGroups.add(c.groups[0].id);

  // ------------------------------------------------------------------ control context
  const ctx = {
    session,
    palette: () => palette,
    async upload(spec, file, setProgress) {
      let f = file;
      if (spec.key === 'homeMusic') return uploadMusic(spec, file, setProgress);
      if (spec.kind === 'wallpapers' && spec.key !== 'bgOverlay' && /^image\/(png|jpe?g|webp)$/.test(file.type)) {
        const blob = await cropWallpaper(file);
        if (!blob) return null;
        f = new File([blob], `${file.name.replace(/\.[^.]+$/, '')}.jpg`, { type: 'image/jpeg' });
      } else if (/\.mp4$/i.test(file.name) && file.size > 150 * 1024 * 1024) {
        toast(t('asset.bigVideo', { size: Math.round(file.size / 1048576) }), { kind: 'warn' });
      }
      const res = await session.uploadAsset(spec.kind, f, setProgress);
      return res.file;
    },
  };

  /* Home music: the PS5 plays it only as an MP4 with AAC sound, made here in real time. One at a time per theme;
     session.music is the running job ({ctrl, subs}): a rebuilt panel shows its progress, "Remove" and leaving the
     theme stop it (app.js), and nothing of a stopped job reaches the theme. */
  async function uploadMusic(spec, file, setProgress) {
    if (!AUDIO_FILE.test(file.name)) { toast(t('music.badType'), { kind: 'err' }); return null; }
    if (session.music) { toast(t('music.busy'), { kind: 'warn' }); return null; }
    const job = session.music = { ctrl: new AbortController(), subs: new Set([setProgress]) };
    const step = p => job.subs.forEach(fn => { try { fn(p); } catch { /* a control that is gone */ } });
    const signal = job.ctrl.signal;
    let note = null;
    try {
      let blob;
      try {
        blob = await musicMp4(file, p => step(p), signal,
          secs => { note = toast(t('music.converting', { name: file.name, sec: Math.max(1, Math.round(secs)) }), { kind: 'info', timeout: 0 }); });
      } catch (e) {
        if (e.code !== 'aborted') toast(t(e.code === 'no-recorder' ? 'music.noRecorder' : e.code === 'no-sound' ? 'music.noSound' : 'music.failed'), { kind: 'err' });
        return null;
      }
      step(0);
      /* its own name: a wallpaper or Settings background video of the same name is not replaced */
      const base = `${file.name.replace(/\.[^.]+$/, '')}-music`;
      const used = new Set(Object.entries(session.settings).filter(([k, v]) => k !== spec.key && typeof v === 'string').map(([, v]) => v.toLowerCase()));
      let name = `${base}.mp4`;
      for (let i = 2; used.has(name.toLowerCase()); i++) name = `${base}-${i}.mp4`;
      try {
        const res = await session.uploadAsset(spec.kind, new File([blob], name, { type: 'video/mp4' }), step, signal);
        return signal.aborted ? null : res.file;
      } catch (e) { if (signal.aborted) return null; throw e; }
    } finally {
      if (note && note.close) note.close();
      if (session.music === job) session.music = null;
      step(null);   /* done: rebuilt controls drop their progress bar */
    }
  }

  /* colours and brightness of the wallpaper; an answer about a wallpaper that is no longer set is dropped */
  let wallSeq = 0, gone = false;
  async function refreshWallpaperInfo() {
    const mine = ++wallSeq;
    const f = session.get('wallpaper');
    if (!session.get('wallpaperOn') || !f || !/\.(png|jpe?g|webp)$/i.test(f)) { palette = []; wallLum = null; updateHealth(); return; }
    const url = session.assetUrl('wallpapers', f);
    let p = [], l = null;
    try { [p, l] = await Promise.all([extractPalette(url), averageLuminance(url)]); } catch { /* no colours to offer */ }
    if (mine !== wallSeq || gone) return;
    palette = p; wallLum = l;
    updateHealth();
  }

  // ------------------------------------------------------------------ preview
  const pvHost = h('div', { style: { position: 'absolute', inset: 0 } });
  const frame = h('div', { class: 'stage-frame' }, pvHost);
  const defaults = Object.fromEntries(F.list.map(f => [f.key, f.default]));
  const pctx = { defaults, assetUrl: (kind, file) => session.assetUrl(kind, file), hasAsset: (kind, file) => session.assets.some(a => a.kind === kind && a.file === file) };
  const updatePreview = throttleRaf(() => { if (pv) pv.update(session.settings, pctx); });

  async function mountPreview() {
    try {
      const { createPreview } = await import('../preview/index.js');
      const labels = Object.fromEntries(TARGETS.map(x => [x, t(`target.${x}`)]));
      labels.__stock = t('compare.tag');
      pv = createPreview(pvHost, {
        labels, reducedMotion: app.prefs.reduceMotion ? true : undefined,
        onSelect: target => selectTarget(target),
        onHover: target => { hoverTarget = target; },
      });
      pv.update(session.settings, pctx);
      pv.setScene(state.scene); pv.setCompare(state.compare); pv.setGuides(state.guides);
    } catch (e) {
      console.error(e);
      pvHost.append(h('div', { class: 'empty' }, h('h3', null, t('editor.noPreview')), h('p', null, String(e.message || e))));
    }
  }
  let hoverTarget = null;

  // ------------------------------------------------------------------ panel
  const rail = h('nav', { class: 'rail', 'aria-label': t('editor.categories') });
  const panelHead = h('div', { class: 'panel-head' });
  const panelBody = h('div', { class: 'panel-body' });
  const panel = h('section', { class: 'panel', 'aria-label': t('editor.settings') }, panelHead, panelBody);

  function categoryKeys(c) {
    const out = [];
    for (const g of c.groups) for (const ctl of g.controls || []) { if (ctl.key) out.push(ctl.key); if (ctl.group) { const cg = F.colorGroups.find(x => x.id === ctl.group); if (cg) out.push(...cg.keys, cg.toggleKey); } if (ctl.enableKey) out.push(ctl.enableKey); }
    return out.filter(k => field(k));
  }

  function renderRail() {
    rail.replaceChildren(...CATEGORIES.map(c => {
      const n = c.advanced ? Object.keys(session.settings).filter(k => field(k) && !field(k).personal).length : session.changedCount(categoryKeys(c));
      const b = h('button', { type: 'button', 'aria-current': String(state.cat === c.id), 'data-tip': t(`cat.${c.id}.desc`), onClick: () => { setCategory(c.id); editorEl.classList.add('panel-open'); } },
        icon(c.icon), h('span', null, t(has(`cat.${c.id}.rail`) ? `cat.${c.id}.rail` : `cat.${c.id}`)), n ? h('span', { class: 'badge-dot', 'aria-label': String(n) }, String(n)) : null);
      if (c.id === 'advanced') b.style.marginTop = 'auto';
      return b;
    }));
  }

  function setCategory(id, { keepQuery = false } = {}) {
    state.cat = id; lastCat = id;
    if (!keepQuery) state.query = '';
    renderRail(); renderPanel();
    const c = categoryById(id);
    if (pv && c && c.target) pv.setHighlight(null);
  }

  function persistOpen() { localStorage.setItem('studio.open', JSON.stringify([...openGroups])); }

  function ctlFromSpec(spec) {
    let c = null;
    if (spec.kind === 'custom' && spec.macro) c = buildMacro(spec.macro, ctx);
    else c = buildControl(spec, ctx);
    if (!c) return null;
    c.spec = spec;
    registry.add(c);
    c.refresh();
    return c;
  }

  function presetsBlock() {
    const grid = h('div', { class: 'opt-grid', style: { gridTemplateColumns: 'repeat(2, minmax(0, 1fr))' } }, PRESETS.map(p => {
      const cv = document.createElement('canvas');
      cv.width = 240; cv.height = 135;
      renderThumb(cv, presetThumbSettings(p), { wallpaper: presetWallpaper(p, 240, 135) });
      cv.style.cssText = 'width:100%;height:100%;display:block';
      return h('button', { class: 'opt', type: 'button', style: { padding: '8px', alignItems: 'stretch' }, onClick: () => doPreset(p) },
        h('div', { style: { aspectRatio: '16/9', borderRadius: '8px', overflow: 'hidden' } }, cv), h('span', null, t(`preset.${p.id}.name`)));
    }));
    return h('div', { class: 'col', style: { gap: '10px' } }, h('div', { class: 'ctl-note' }, t('preset.note')), grid);
  }

  async function doPreset(p) {
    try {
      await applyPreset(session, p, t('preset.applied', { name: t(`preset.${p.id}.name`) }));
      toast(t('preset.applied', { name: t(`preset.${p.id}.name`) }), { kind: 'ok', action: { label: t('common.undo'), onClick: () => session.undo() } });
    } catch (e) { toast(e.message, { kind: 'err' }); }
  }

  function groupEl(g, cat) {
    const body = h('div', { class: 'body' });
    const cnt = h('span', { class: 'cnt' });
    const chev = icon('chevR', 16);
    chev.classList.add('chev');
    const head = h('header', { tabindex: 0, role: 'button', 'aria-expanded': String(openGroups.has(g.id)),
      onClick: () => toggle(), onKeydown: e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); toggle(); } },
      onPointerenter: () => pv && g.target && pv.setHighlight(g.target), onPointerleave: () => pv && pv.setHighlight(null) },
    h('h3', null, t(`grp.${g.id}`)), cnt, chev);
    const el = h('div', { class: 'grp', dataset: { id: g.id, open: String(openGroups.has(g.id)) } }, head, body);
    let built = false;
    function build() {
      if (built) return; built = true;
      if (g.custom === 'presets') { body.append(presetsBlock()); return; }
      for (const spec of g.controls || []) { const c = ctlFromSpec(spec); if (c) body.append(c.el); }
    }
    function toggle(force) {
      const open = force !== undefined ? force : el.dataset.open !== 'true';
      el.dataset.open = String(open);
      el.querySelector('header').setAttribute('aria-expanded', String(open));
      if (open) { openGroups.add(g.id); build(); } else openGroups.delete(g.id);
      persistOpen();
    }
    el.toggle = toggle;
    el.updateCount = () => {
      const keys = (g.controls || []).flatMap(c => c.key ? [c.key] : c.group ? F.colorGroups.find(x => x.id === c.group).keys : []).filter(k => field(k));
      const n = session.changedCount(keys);
      cnt.textContent = n ? t('panel.changed', { n }) : '';
    };
    if (openGroups.has(g.id)) build();
    el.updateCount();
    return el;
  }

  function matchSpecs(q) {
    const tokens = q.toLowerCase().split(/\s+/).filter(Boolean);
    const curated = new Map();
    for (const c of CATEGORIES) for (const g of c.groups) for (const spec of g.controls || []) if (spec.key) curated.set(spec.key, spec);
    const out = [];
    for (const f of F.list) {
      if (f.personal) continue;
      const tx = fieldText(f);
      const spec = curated.get(f.key) || { key: f.key };
      const label = spec.labelKey ? t(spec.labelKey) : tx.label;
      const hay = `${label} ${tx.hint} ${f.key} ${f.label}`.toLowerCase();
      if (tokens.every(k => hay.includes(k))) out.push({ spec, f, label });
      if (out.length >= 40) break;
    }
    return out;
  }

  function renderSearchResults() {
    const res = matchSpecs(state.query);
    panelBody.replaceChildren();
    if (!res.length) { panelBody.append(h('div', { class: 'empty', style: { padding: '32px 8px' } }, h('p', null, t('panel.noResults', { q: state.query })))); return; }
    const card = h('div', { class: 'grp', dataset: { open: 'true' } }, h('header', null, h('h3', null, t('panel.results', { n: res.length }))), h('div', { class: 'body', style: { display: 'flex' } }));
    for (const r of res) { const c = ctlFromSpec(r.spec); if (c) card.lastChild.append(c.el); }
    panelBody.append(card);
  }

  function renderAdvanced() {
    const chips = h('div', { class: 'row', style: { flexWrap: 'wrap' } },
      h('button', { class: cx('chip', state.adv.changedOnly && 'on'), type: 'button', onClick: () => { state.adv.changedOnly = !state.adv.changedOnly; renderPanel(); } }, t('adv.changedOnly')),
      h('button', { class: cx('chip', state.adv.experimental && 'on'), type: 'button', onClick: () => { state.adv.experimental = !state.adv.experimental; renderPanel(); } }, t('adv.experimental')));
    panelBody.replaceChildren(h('div', { class: 'hint-box' }, icon('info'), h('div', null, t('adv.note', { n: F.list.filter(f => !f.personal).length }))), chips);
    for (const sec of F.sections) {
      const fields = F.list.filter(f => f.section === sec.id && !f.personal && (state.adv.experimental || !f.experimental)
        && (!state.adv.changedOnly || f.key in session.settings));
      if (!fields.length) continue;
      const id = `adv:${sec.id}`;
      const body = h('div', { class: 'body' });
      const el = h('div', { class: 'grp', dataset: { id, open: String(openGroups.has(id)) } },
        h('header', { tabindex: 0, role: 'button', 'aria-expanded': String(openGroups.has(id)), onClick: () => tgl(), onKeydown: e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); tgl(); } } }, h('h3', null, sectionTitle(sec)), h('span', { class: 'cnt' }, session.changedCount(fields.map(f => f.key)) ? t('panel.changed', { n: session.changedCount(fields.map(f => f.key)) }) : ''), h('span', { class: 'dim', style: { fontSize: 'var(--fs-xs)' } }, String(fields.length)), icon('chevR', 16)), body);
      el.querySelector('header svg').classList.add('chev');
      let built = false;
      const build = () => { if (built) return; built = true; for (const f of fields) { const c = ctlFromSpec({ key: f.key }); if (c) body.append(c.el); } };
      const tgl = () => { const open = el.dataset.open !== 'true'; el.dataset.open = String(open); el.querySelector('header').setAttribute('aria-expanded', String(open)); if (open) { openGroups.add(id); build(); } else openGroups.delete(id); persistOpen(); };
      if (openGroups.has(id)) build();
      panelBody.append(el);
    }
  }

  function renderPanel() {
    registry.clear();
    const c = categoryById(state.cat);
    const input = h('input', { class: 'input', type: 'search', placeholder: t('panel.search'), value: state.query, 'aria-label': t('panel.search') });
    /* renderPanel puts a new search field in place of this one: the caret goes on in that one */
    input.addEventListener('input', debounce(() => {
      if (!input.isConnected) return;
      const caret = input.selectionStart ?? input.value.length;
      state.query = input.value; renderPanel();
      const next = panelHead.querySelector('input[type=search]');
      if (next) { next.focus(); next.setSelectionRange(caret, caret); }
    }, 180));
    const resetBtn = btn(t('panel.reset'), { size: 'sm', kind: 'ghost', icon: 'reset', onClick: async () => {
      const keys = c.advanced ? Object.keys(session.settings) : categoryKeys(c);
      if (!session.changedCount(keys)) return;
      session.reset(keys, t('panel.reset'));
      toast(t('panel.resetDone'), { kind: 'ok', action: { label: t('common.undo'), onClick: () => session.undo() } });
    } });
    panelHead.replaceChildren(h('div', { class: 'row' }, h('h2', null, t(`cat.${c.id}`)), resetBtn), h('p', null, t(`cat.${c.id}.desc`)),
      h('div', { class: 'search' }, icon('search'), input));
    if (state.query.trim()) { renderSearchResults(); panelBody.scrollTop = 0; return; }
    if (c.advanced) { renderAdvanced(); panelBody.scrollTop = 0; return; }
    panelBody.replaceChildren(...c.groups.map(g => groupEl(g, c)));
    panelBody.scrollTop = 0;
  }

  function refreshAll() {
    for (const c of registry) { if (c.el.isConnected) c.refresh(); }
    panelBody.querySelectorAll('.grp').forEach(g => g.updateCount && g.updateCount());
    renderRail();
  }

  function flash(el) { el.classList.add('flash'); setTimeout(() => el.classList.remove('flash'), 1400); }

  function revealGroup(catId, groupId) {
    if (state.cat !== catId || state.query) { state.query = ''; setCategory(catId); }
    const el = panelBody.querySelector(`.grp[data-id="${groupId}"]`);
    if (!el) return;
    if (el.toggle && el.dataset.open !== 'true') el.toggle(true);
    editorEl.classList.add('panel-open');
    el.scrollIntoView({ block: 'nearest', behavior: 'smooth' });
    flash(el);
  }

  function selectTarget(target) {
    const hit = TARGET_MAP[target];
    if (hit) revealGroup(hit[0], hit[1]);
  }

  function jumpTo(key) {
    for (const c of CATEGORIES) for (const g of c.groups) if ((g.controls || []).some(x => x.key === key || x.enableKey === key)) {
      revealGroup(c.id, g.id);
      setTimeout(() => { const el = panelBody.querySelector(`.ctl[data-key="${key}"]`); if (el) { el.scrollIntoView({ block: 'center', behavior: 'smooth' }); flash(el); } }, 120);
      return;
    }
    state.query = field(key) ? fieldText(field(key)).label : key;
    setCategory('advanced', { keepQuery: true });
  }

  // ------------------------------------------------------------------ stage
  const sceneSeg = h('div', { class: 'seg', role: 'group', 'aria-label': t('stage.scene') });
  const compareBtn = btn(t('compare.btn'), { icon: 'compare', size: 'sm', tip: t('compare.tip'), onClick: () => setCompare(!state.compare) });
  compareBtn.dataset.kbd = 'V';
  const guideBtn = btn('', { icon: 'grid', size: 'sm', iconOnly: true, title: t('guides.title'), onClick: () => menu(guideBtn, [
    { label: t('guides.safe'), icon: 'maximize', check: state.guides.safeArea, onClick: () => { state.guides.safeArea = !state.guides.safeArea; pv && pv.setGuides(state.guides); } },
    { label: t('guides.grid'), icon: 'grid', check: state.guides.grid, onClick: () => { state.guides.grid = !state.guides.grid; pv && pv.setGuides(state.guides); } },
  ], { align: 'end' }) });

  function renderScenes() {
    sceneSeg.replaceChildren(...SCENES.map(s => h('button', { type: 'button', 'aria-pressed': String(state.scene === s), onClick: () => { state.scene = s; pv && pv.setScene(s); renderScenes(); } }, t(`scene.${s}`))));
  }
  function setCompare(on) {
    state.compare = on;
    compareBtn.classList.toggle('toggled', on);
    pv && pv.setCompare(on);
    frame.querySelector('.compare-tag')?.remove();
    if (on) frame.append(h('div', { class: 'compare-tag' }, t('compare.tag')));
  }

  const panelToggle = btn(t('editor.settings'), { icon: 'sliders', size: 'sm', cls: 'panel-toggle', onClick: () => editorEl.classList.toggle('panel-open') });
  const stage = h('section', { class: 'stage', 'aria-label': t('editor.preview'), onClick: e => { if (!e.target.closest('.panel-toggle')) editorEl.classList.remove('panel-open'); } },
    h('div', { class: 'stage-bar' }, panelToggle, sceneSeg, h('div', { class: 'grow' }), compareBtn, guideBtn),
    h('div', { class: 'stage-host' }, frame),
    h('div', { class: 'stage-foot' }, icon('info', 15), h('span', null, t('stage.hint')), h('div', { class: 'grow' }), h('span', null, '1920 × 1080')));

  const editorEl = h('div', { class: 'editor fade-in' }, rail, panel, stage);

  // ------------------------------------------------------------------ status bar
  const saveDot = h('span', { class: 'dot ok' });
  const saveTxt = h('span', null);
  const saveBtn = h('button', { class: 'st', type: 'button', onClick: () => session.flush().catch(() => toast(t('status.error'), { kind: 'err' })) }, saveDot, saveTxt);
  const undoBtn = h('button', { class: 'st', type: 'button', 'data-tip': t('common.undo'), 'data-kbd': 'Ctrl Z', 'aria-label': t('common.undo'), onClick: () => doUndo() }, icon('undo'));
  const redoBtn = h('button', { class: 'st', type: 'button', 'data-tip': t('common.redo'), 'data-kbd': 'Ctrl Y', 'aria-label': t('common.redo'), onClick: () => doRedo() }, icon('redo'));
  const histBtn = h('button', { class: 'st', type: 'button', 'aria-label': t('history.title'), 'data-tip': t('history.title'), onClick: () => openHistory(histBtn, session) }, icon('history'), h('span', { class: 'hist-n' }));
  const healthDot = h('span', { class: 'dot ok' });
  const healthTxt = h('span', null);
  const healthBtn = h('button', { class: 'st', type: 'button', onClick: () => openHealth(session, { wallLuminance: wallLum }, () => refreshAll()) }, icon('shield'), healthTxt);
  mount(status, saveBtn, h('span', { class: 'sep' }), undoBtn, redoBtn, histBtn, h('div', { class: 'grow' }), healthBtn,
    h('span', { class: 'sep' }), h('span', { class: 'kbd' }, 'Ctrl K'), h('span', null, t('palette.hint')));

  function renderStatus() {
    const s = session.saveState;
    saveDot.className = `dot ${s === 'saved' ? 'ok' : s === 'error' ? 'err' : 'busy'}`;
    saveTxt.textContent = s === 'saved' ? t('status.saved') : s === 'saving' ? t('status.saving') : s === 'error' ? t('status.error') : t('status.unsaved');
    undoBtn.disabled = !session.canUndo; redoBtn.disabled = !session.canRedo;
    undoBtn.style.opacity = session.canUndo ? 1 : 0.4; redoBtn.style.opacity = session.canRedo ? 1 : 0.4;
    histBtn.querySelector('.hist-n').textContent = session.undoStack.length ? t('history.steps', { n: session.undoStack.length }) : '';
  }
  function updateHealth() {
    const items = checkTheme(session, { wallLuminance: wallLum });
    const w = worst(items);
    const hints = items.filter(i => i.level !== 'ok').length;
    healthDot.className = `dot ${w === 'ok' ? 'ok' : w === 'err' ? 'err' : 'warn'}`;
    healthTxt.textContent = w === 'ok' ? t('health.ready') : t('health.hints', { n: hints });
    healthBtn.style.color = w === 'ok' ? 'var(--ok)' : w === 'err' ? 'var(--err)' : 'var(--warn)';
  }
  const updateHealthSoon = debounce(updateHealth, 400);

  function doUndo() { const e = session.undo(); if (e) toast(t('history.undone', { what: e.label }), { timeout: 1800 }); }
  function doRedo() { const e = session.redo(); if (e) toast(t('history.redone', { what: e.label }), { timeout: 1800 }); }

  // ------------------------------------------------------------------ wiring
  const onChange = throttleRaf(e => {
    updatePreview();
    refreshAll();
    updateHealthSoon();
    const sig = `${session.get('wallpaperOn')}|${session.get('wallpaper')}|${session.assetVersion}`;
    if (sig !== lastWall) { lastWall = sig; refreshWallpaperInfo(); }
  });
  let lastWall = '';
  session.addEventListener('change', onChange);
  session.addEventListener('save', renderStatus);
  session.addEventListener('history', renderStatus);
  const offLang = () => {};

  const typing = el => el && (el.tagName === 'INPUT' || el.tagName === 'TEXTAREA' || el.tagName === 'SELECT' || el.isContentEditable);
  const onKey = e => {
    if (document.querySelector('.scrim')) { /* a dialog is open: its own keys only */
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 's') e.preventDefault();
      return;
    }
    const mod = e.ctrlKey || e.metaKey;
    if (mod && !e.shiftKey && e.key.toLowerCase() === 'z' && !typing(e.target)) { e.preventDefault(); doUndo(); }
    else if (mod && (e.key.toLowerCase() === 'y' || (e.shiftKey && e.key.toLowerCase() === 'z')) && !typing(e.target)) { e.preventDefault(); doRedo(); }
    else if (mod && e.key.toLowerCase() === 's') { e.preventDefault(); session.flush().then(() => toast(t('status.saved'), { kind: 'ok', timeout: 1500 }), () => toast(t('status.error'), { kind: 'err' })); }
    else if (mod && e.key.toLowerCase() === 'e') { e.preventDefault(); exportCurrent(); }
    else if (mod && e.key === 'Enter') { e.preventDefault(); openSend(session.name, session); }
    else if (!mod && !typing(e.target) && e.key.toLowerCase() === 'v' && !e.repeat && !document.querySelector('.scrim')) setCompare(true);
  };
  const onKeyUp = e => { if (e.key.toLowerCase() === 'v' && state.compare && !typing(e.target)) setCompare(false); };
  document.addEventListener('keydown', onKey);
  document.addEventListener('keyup', onKeyUp);
  const onUnload = e => {
    const unsaved = session.saveState !== 'saved';
    if (unsaved) session.flush().catch(() => {});
    if (unsaved || session.music) { e.preventDefault(); e.returnValue = ''; } /* a running music conversion would be lost too */
  };
  window.addEventListener('beforeunload', onUnload);

  async function exportCurrent() {
    try { await session.flush(); downloadBlob(await api.packBlob(session.name), `${session.name}.ztheme`); toast(t('export.ok', { name: session.name }), { kind: 'ok' }); } catch (e) { toast(e.message, { kind: 'err' }); }
  }

  // public handles for the header / palette
  app.editor = { session, exportCurrent, send: () => openSend(session.name, session), jumpTo, undo: doUndo, redo: doRedo, toggleCompare: () => setCompare(!state.compare), setCategory, preset: p => doPreset(p),
    health: () => openHealth(session, { wallLuminance: wallLum }, () => refreshAll()), rename: async to => { const n = await session.rename(to); app.keepSessionOnce = true; /* the history stays */ go(`/edit/${encodeURIComponent(n)}`); } };

  mount(view, editorEl);
  renderScenes(); renderRail(); renderPanel(); renderStatus(); updateHealth();
  await mountPreview();
  refreshWallpaperInfo();
  if (app.pendingPreset) { const p = PRESETS.find(x => x.id === app.pendingPreset); app.pendingPreset = ''; if (p) doPreset(p); }

  return async () => {
    gone = true;
    session.removeEventListener('change', onChange);
    session.removeEventListener('save', renderStatus);
    session.removeEventListener('history', renderStatus);
    offLang();
    document.removeEventListener('keydown', onKey);
    document.removeEventListener('keyup', onKeyUp);
    window.removeEventListener('beforeunload', onUnload);
    if (pv) pv.destroy();
    if (app.session === session) {
      app.editor = null; app.session = null;
      emit('session', null);
    }
    /* the next view may load this theme again: let the save land first */
    await session.flush().then(() => storeThumb(session.name, session.settings)).catch(() => {});
  };
}

void clamp; void canvasToBlob; void optionLabel; void lang; void isVisible; void on;
