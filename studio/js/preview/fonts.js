/* Custom fonts of a theme (systemFont, systemFontBold/Italic/BoldItalic, elementFont) loaded with the FontFace API.
   The preview only sets CSS variables; text uses the classes .pv-fn / .pv-fb / .pv-fi / .pv-fbi / .pv-fe (preview.css). */

import { bundledFont, styleSibling } from '../fonts.js';

const STOCK = '"SST","Segoe UI Variable Display","Segoe UI","Helvetica Neue",Arial,system-ui,sans-serif';
const KINDS = [
  ['n', 'systemFont', ''],
  ['b', 'systemFontBold', 'Bold'],
  ['i', 'systemFontItalic', 'Italic'],
  ['bi', 'systemFontBoldItalic', 'BoldItalic'],
  ['e', 'elementFont', '']
];

/* the PS5's own font files (font fields offer them without a file in the theme): the preview has no copy,
   so it keeps the stock font instead of asking the server for a theme file that is not there */
const PS5_FONTS = new Set(['n023055ts.ttf', 'n023055ms.ttf', 'c041056ts.ttf', 'd013013ds.ttf', 'e046323ts.ttf',
  'e046323ms.ttf', 'k006004ds.ttf', 'SSTTypewriter-Roman.otf', 'SSTTypewriter-Bd.otf', 'SST-Medium.otf', 'SST-Light.otf']);

let instance = 0;

export function createFonts(root) {
  const id = ++instance;
  const loaded = new Map(); // kind -> { file, family, face }
  let seq = 0;

  function load(kind, file, url) {
    const cur = loaded.get(kind);
    if (cur && cur.file === file && cur.url === url) return cur.family;
    if (cur && cur.face) { try { document.fonts.delete(cur.face); } catch (e) { /* ignore */ } }
    if (!file || !url) { loaded.set(kind, { file: file || '', url, family: '' }); return ''; }
    const family = `zt-pv${id}-${kind}-${++seq}`;
    const entry = { file, url, family: '', face: null };
    loaded.set(kind, entry);
    try {
      /* a variable font shows its default cut on the PS5: the same one here */
      const cut = bundledFont(file)?.weight;
      const face = new FontFace(family, `url("${url}")`, cut ? { weight: String(cut) } : {});
      entry.face = face;
      face.load().then(() => {
        if (loaded.get(kind) !== entry) return;
        document.fonts.add(face);
        entry.family = family;
        apply(root, entry.owner);
      }).catch(() => { /* a font the browser cannot read: stock font stays */ });
    } catch (e) { /* no FontFace API */ }
    return entry.family;
  }

  /** set the --pv-fam-* variables from the effective settings; returns true when something changed */
  function update(E, assetUrl, hasAsset) {
    const owner = { E, assetUrl };
    const has = (file) => !!hasAsset && hasAsset('fonts', file);
    const base = typeof E.systemFont === 'string' ? E.systemFont : '';
    KINDS.forEach(([k, key, style]) => {
      let file = typeof E[key] === 'string' ? E[key] : '';
      /* no file of its own for bold / italic: apply_system_font() of the payload takes the one next to the system font,
         else the system font without the style, or the PS5's own (systemFontMissing 'system') */
      if (!file && style && base) file = styleSibling(base, style, has) || (E.systemFontMissing === 'system' ? '' : base);
      const e = loaded.get(k);
      const url = file && !PS5_FONTS.has(file) ? assetUrl('fonts', file) : '';
      if (!e || e.file !== file || e.url !== url) {
        load(k, file, url);
        const n = loaded.get(k);
        if (n) n.owner = owner;
      }
    });
    apply(root, owner);
  }

  function apply(rootEl) {
    const fam = (k) => { const e = loaded.get(k); return e && e.family ? `"${e.family}",${STOCK}` : ''; };
    const normal = fam('n') || STOCK;
    const set = (name, v) => { if (rootEl._f && rootEl._f[name] === v) return; (rootEl._f || (rootEl._f = {}))[name] = v; rootEl.style.setProperty(name, v); };
    set('--pv-fam-n', normal);
    // no system font: bold / italic are the PS5's own
    set('--pv-fam-b', fam('b') || STOCK);
    set('--pv-w-b', fam('b') ? '400' : '700');
    set('--pv-fam-i', fam('i') || STOCK);
    set('--pv-fam-bi', fam('bi') || STOCK);
    set('--pv-w-bi', fam('bi') ? '400' : '700');
    set('--pv-fam-e', fam('e') || normal);
  }

  /** the fonts of this preview leave document.fonts (every editor open makes a new preview) */
  function destroy() {
    for (const e of loaded.values()) { if (e.face) { try { document.fonts.delete(e.face); } catch (err) { /* ignore */ } } }
    loaded.clear();
  }

  return { update, destroy, STOCK };
}

/** class for a font style field value ('', 'bold', 'italic', 'bold italic', 'element font') */
export function fontClass(v) {
  const s = typeof v === 'string' ? v.toLowerCase().trim() : '';
  if (s === 'element font') return 'pv-fe';
  if (s === 'bold italic') return 'pv-fbi';
  if (s === 'bold') return 'pv-fb';
  if (s === 'italic') return 'pv-fi';
  return 'pv-fn';
}
