// The fonts that come with the Studio (assets/fonts/, made by tools/build_fonts.py). A theme gets a copy of the font it
// uses, like a font of the user's own: the PS5 only knows files in the theme.

const BASE = 'assets/fonts/';
let list = [], loading = null;
const byFile = new Map();

/** [{ id, name, group, license, weight?, files: [{ file, size }] }]; the first file is the font, a "-Bold" one goes with it */
export const bundledFonts = () => list;
export const bundledFont = file => byFile.get(file) || null;
export const fontUrl = file => new URL(BASE + encodeURIComponent(file), document.baseURI).href;
export const licenseUrl = font => `${BASE}licenses/${font.id}.txt`;

export function setBundledFonts(fonts) {
  list = fonts;
  byFile.clear();
  for (const f of fonts) for (const x of f.files) byFile.set(x.file, f);
}

export function loadBundledFonts() {
  loading ||= fetch(`${BASE}fonts.json`, { cache: 'no-cache' }).then(r => { if (!r.ok) throw new Error(`fonts.json: ${r.status}`); return r.json(); })
    .then(d => setBundledFonts(d.fonts)).catch(e => { loading = null; throw e; });
  return loading;
}

/** copies the font's files into the theme (a file of this name that is there already stays) -> the name for the field */
export async function takeBundledFont(session, font) {
  for (const { file } of font.files) {
    if (session.assets.some(a => a.kind === 'fonts' && a.file === file)) continue;
    const r = await fetch(fontUrl(file));
    if (!r.ok) throw new Error(`${file}: ${r.status}`);
    await session.uploadAsset('fonts', new File([await r.blob()], file, { type: 'font/ttf' }));
  }
  return font.files[0].file;
}

/* the payload's style_sibling(): the file of a style next to the theme's font, "X-Regular.ttf" -> "X-Bold.ttf" */
const WEIGHTS = ['Regular', 'Medium', 'Light', 'Book', 'Roman', 'Normal'];
export function styleSibling(file, style, has) {
  const dot = String(file || '').lastIndexOf('.');
  if (dot < 0 || !style) return '';
  const stem = file.slice(0, dot), ext = file.slice(dot), tries = [];
  for (const w of WEIGHTS) {
    const at = stem.lastIndexOf(w);
    if (at < 0) continue;
    const head = stem.slice(0, at), tail = stem.slice(at + w.length);
    if (style === 'Italic') tries.push(`${head}${w}Italic${tail}`);
    tries.push(head + style + tail);
    if (style === 'BoldItalic') tries.push(`${head}Bold Italic${tail}`);
  }
  tries.push(`${stem}-${style}`, stem + style);
  const hit = tries.find(s => s !== stem && has(s + ext));
  return hit ? hit + ext : '';
}
