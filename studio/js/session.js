// ThemeSession: the open theme with undo/redo history and debounced autosave.

import { api } from './api.js';
import { field, normalize, sameAsStock, F } from './fields.js';
import { debounce } from './util.js';

const MAX_HISTORY = 200;
const COALESCE_MS = 700;
const RETRY_MS = [5000, 15000, 30000];      /* a save that failed is tried again by itself */
const same = (a, b) => a === b || (a !== undefined && b !== undefined && JSON.stringify(a) === JSON.stringify(b));

export class ThemeSession extends EventTarget {
  constructor(theme) {
    super();
    this.name = theme.name;
    this.rev = theme.rev || '';   /* the version on the disk that these settings come from (the server refuses another one) */
    this.author = theme.author || '';
    this.description = theme.description || '';
    // keep only real deviations from stock (a theme made by the classic editor stores every field)
    this.settings = {};
    for (const [k, v] of Object.entries(theme.settings || {})) {
      const f = field(k);
      if (f && !f.personal && sameAsStock(f, v)) continue;
      this.settings[k] = v;
    }
    this.assets = theme.assets || [];
    this.music = null;   /* the running Home music conversion (views/editor.js), or null */
    this.assetVersion = Date.now();
    this.undoStack = [];
    this.redoStack = [];
    this.saveState = 'saved'; // saved | dirty | saving | error
    this.lastSaved = Date.now();
    this.dropped = 0;
    this.closed = false;     /* the theme was left: what is still on its way (an upload) changes nothing any more */
    this.uploads = new Map(); /* AbortController -> file name */
    this._save = debounce(() => this.flush().catch(() => { /* shown in the status bar, retried below */ }), 800);
    this._flushing = null;
    this._retry = 0;
    this._failed = 0;
  }

  /** the changes that are not saved yet are dropped */
  giveUp() { this.saveState = 'saved'; this.close(); }

  /** the theme is left for good: stops its uploads -> the names of the files that did not arrive */
  close() {
    if (this.closed) return [];
    this.closed = true;
    this._save.cancel();
    clearTimeout(this._retry);
    if (this.music) this.music.ctrl.abort();
    const files = [...this.uploads.values()];
    for (const ctl of this.uploads.keys()) ctl.abort();
    return files;
  }

  emit(type, detail) { this.dispatchEvent(new CustomEvent(type, { detail })); }

  get(key) { return key in this.settings ? this.settings[key] : (field(key) ? field(key).default : undefined); }
  changed(key) { return key in this.settings; }
  changedCount(keys) { return keys.reduce((n, k) => n + (k in this.settings ? 1 : 0), 0); }

  /** apply a patch {key: value|undefined}; value equal to stock (or undefined) removes the key. */
  patch(patch, { label = '', coalesce = '' } = {}) {
    if (this.closed) return false;
    const before = {}, after = {};
    for (const [k, raw] of Object.entries(patch)) {
      const f = field(k);
      let v = raw;
      if (v !== undefined && f) {
        v = normalize(f, v);
        if (sameAsStock(f, v)) v = undefined;
      }
      const old = k in this.settings ? this.settings[k] : undefined;
      if (same(old, v)) continue;
      before[k] = old;
      after[k] = v;
    }
    const keys = Object.keys(after);
    if (!keys.length) return false;
    for (const k of keys) { if (after[k] === undefined) delete this.settings[k]; else this.settings[k] = after[k]; }

    const now = Date.now();
    const top = this.undoStack[this.undoStack.length - 1];
    if (coalesce && top && top.coalesce === coalesce && now - top.time < COALESCE_MS) {
      for (const k of keys) { if (!(k in top.before)) top.before[k] = before[k]; top.after[k] = after[k]; }
      top.time = now;
    } else {
      this.undoStack.push({ before, after, label: label || keys[0], coalesce, time: now });
      if (this.undoStack.length > MAX_HISTORY) this.undoStack.shift();
    }
    this.redoStack.length = 0;
    this.markDirty();
    this.emit('change', { keys });
    this.emit('history');
    return true;
  }

  set(key, value, opts) { return this.patch({ [key]: value }, opts); }
  reset(keys, label) { const p = {}; for (const k of [].concat(keys)) p[k] = undefined; return this.patch(p, { label: label || 'reset' }); }

  get canUndo() { return this.undoStack.length > 0; }
  get canRedo() { return this.redoStack.length > 0; }

  undo() {
    const e = !this.closed && this.undoStack.pop();
    if (!e) return false;
    this._apply(e.before);
    this.redoStack.push(e);
    this.markDirty();
    this.emit('change', { keys: Object.keys(e.before), undo: true });
    this.emit('history');
    return e;
  }
  redo() {
    const e = !this.closed && this.redoStack.pop();
    if (!e) return false;
    this._apply(e.after);
    this.undoStack.push(e);
    this.markDirty();
    this.emit('change', { keys: Object.keys(e.after), redo: true });
    this.emit('history');
    return e;
  }
  _apply(map) { for (const [k, v] of Object.entries(map)) { if (v === undefined) delete this.settings[k]; else this.settings[k] = v; } }

  /** takes one step back out, also when others came after it: what was changed again since then stays as it is */
  revert(entry) {
    if (this.closed) return false;      /* "Undo" in a message that is still there after the theme was left */
    if (entry && entry === this.undoStack[this.undoStack.length - 1]) return Boolean(this.undo());
    if (!entry || !this.undoStack.includes(entry)) return false;
    const p = {};
    for (const [k, v] of Object.entries(entry.before)) if (same(this.settings[k], entry.after[k])) p[k] = v;
    return this.patch(p, { label: entry.label });
  }

  /** jump back to a history position (index in undoStack) */
  rewindTo(len) { while (this.undoStack.length > len && this.undo()) { /* step by step */ } }

  setMeta({ author, description }) {
    if (this.closed) return;
    if (author !== undefined) this.author = author;
    if (description !== undefined) this.description = description;
    this.markDirty();
    this.emit('meta');
  }

  markDirty() {
    this.saveState = 'dirty';
    this.emit('save', this.saveState);
    this._save();
  }

  /** saves now; rejects when the save failed (a failed save is retried by the next flush) */
  async flush() {
    this._save.cancel();
    clearTimeout(this._retry);
    while (this._flushing) { try { await this._flushing; } catch { /* retried below */ } }
    if (this.saveState !== 'dirty' && this.saveState !== 'error') return;
    this.saveState = 'saving';
    this.emit('save', this.saveState);
    const snapshot = JSON.stringify(this.settings);
    this._flushing = api.saveTheme(this.name, { settings: this.settings, author: this.author, description: this.description, rev: this.rev })
      .then(res => {
        this.dropped = (res && res.dropped) || 0;
        this.rev = (res && res.rev) || '';
        this._failed = 0;
        this.lastSaved = Date.now();
        this.saveState = JSON.stringify(this.settings) === snapshot ? 'saved' : 'dirty';
        this.emit('save', this.saveState);
        if (this.saveState === 'dirty') this._save();
      })
      .catch(err => {
        this.saveState = 'error'; this.lastError = err; this.emit('save', this.saveState);
        /* changed in another window, or renamed or deleted there: trying again changes nothing, the user decides */
        if (err.code === 'changed') this.emit('conflict');
        else if (err.status !== 404 && !this.closed) this._retry = setTimeout(() => this._save(), RETRY_MS[Math.min(this._failed++, RETRY_MS.length - 1)]);
        throw err;
      })
      .finally(() => { this._flushing = null; });
    return this._flushing;
  }

  async rename(to) {
    await this.flush();
    const res = await api.rename(this.name, to);
    this.name = (res && res.name) || to;
    this.rev = (res && res.rev) || '';
    this.assetVersion = Date.now();
    this.emit('rename', this.name);
    return this.name;
  }

  assetUrl(kind, file) { return file ? api.assetUrl(this.name, kind, file, this.assetVersion) : ''; }

  async uploadAsset(kind, file, onProgress, signal) {
    const ctl = new AbortController(), stop = () => ctl.abort();
    if (signal) { if (signal.aborted) stop(); else signal.addEventListener('abort', stop); }
    if (this.closed) stop();
    this.uploads.set(ctl, file.name);
    let res;
    try { res = await api.uploadAsset(this.name, kind, file, onProgress, ctl.signal); }
    finally { this.uploads.delete(ctl); if (signal) signal.removeEventListener('abort', stop); }
    this.assets = this.assets.filter(a => !(a.kind === kind && a.file === res.file)).concat({ kind, file: res.file, size: res.size });
    this.assetVersion = Date.now();
    /* the same name again (a new crop of the same picture): the value does not change, so say it here,
       or thumbnails, the health check and the preview keep the old file */
    const keys = Object.keys(this.settings).filter(k => this.settings[k] === res.file);
    if (keys.length) this.emit('change', { keys, asset: true });
    return res;
  }

  /** keys that really exist in the metadata (guards against typos in curated schemas) */
  static known(keys) { return keys.filter(k => k in F.byKey); }
}
