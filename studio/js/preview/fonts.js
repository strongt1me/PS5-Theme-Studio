/* Custom fonts of a theme (systemFont, systemFontBold/Italic/BoldItalic, elementFont) loaded with the FontFace API.
   The preview only sets CSS variables; text uses the classes .pv-fn / .pv-fb / .pv-fi / .pv-fbi / .pv-fe (preview.css). */

const STOCK = '"SST","Segoe UI Variable Display","Segoe UI","Helvetica Neue",Arial,system-ui,sans-serif';
const KINDS = [
  ['n', 'systemFont'],
  ['b', 'systemFontBold'],
  ['i', 'systemFontItalic'],
  ['bi', 'systemFontBoldItalic'],
  ['e', 'elementFont']
];

let instance = 0;

export function createFonts(root) {
  const id = ++instance;
  const loaded = new Map(); // kind -> { file, family, face }
  let seq = 0;

  function load(kind, file, url) {
    const cur = loaded.get(kind);
    if (cur && cur.file === file) return cur.family;
    if (cur && cur.face) { try { document.fonts.delete(cur.face); } catch (e) { /* ignore */ } }
    if (!file || !url) { loaded.set(kind, { file: '', family: '' }); return ''; }
    const family = `zt-pv${id}-${kind}-${++seq}`;
    const entry = { file, family: '', face: null };
    loaded.set(kind, entry);
    try {
      const face = new FontFace(family, `url("${url}")`);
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
  function update(E, assetUrl) {
    const owner = { E, assetUrl };
    KINDS.forEach(([k, key]) => {
      const file = typeof E[key] === 'string' ? E[key] : '';
      const e = loaded.get(k);
      if (!e || e.file !== file) {
        load(k, file, file ? assetUrl('fonts', file) : '');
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
    // bold / italic use the PS5's own fonts unless the theme brings one
    set('--pv-fam-b', fam('b') || STOCK);
    set('--pv-w-b', fam('b') ? '400' : '700');
    set('--pv-fam-i', fam('i') || STOCK);
    set('--pv-fam-bi', fam('bi') || STOCK);
    set('--pv-w-bi', fam('bi') ? '400' : '700');
    set('--pv-fam-e', fam('e') || normal);
  }

  return { update, STOCK };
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
