// Studio internationalisation: keyed strings (i18n/<code>.json) with English fallback, plurals,
// and field labels/hints reusing the editor language packs (lang/<code>.json, keyed by English text).

export const LANGS = [
  { code: 'en', native: 'English' },
  { code: 'de', native: 'Deutsch' },
  { code: 'es', native: 'Español' },
  { code: 'fr', native: 'Français' },
  { code: 'it', native: 'Italiano' },
];

let current = 'en';
let dict = {};
let base = {};
let legacy = {};
const listeners = new Set();
const warned = new Set();

async function loadJson(url) {
  try {
    const r = await fetch(url, { cache: 'no-cache' });
    return r.ok ? await r.json() : null;
  } catch { return null; }
}

export function guessLang(preferred) {
  const ok = c => LANGS.some(l => l.code === c);
  if (preferred && ok(preferred)) return preferred;
  for (const l of navigator.languages || [navigator.language || 'en']) {
    const c = String(l).toLowerCase().split('-')[0];
    if (ok(c)) return c;
  }
  return 'en';
}

export async function initI18n(preferred) {
  base = (await loadJson('i18n/en.json')) || {};
  await setLang(guessLang(preferred), { silent: true });
}

let langSeq = 0;
/** switches the language; when two switches overlap, the one asked for last wins */
export async function setLang(code, { silent } = {}) {
  if (!LANGS.some(l => l.code === code)) code = 'en';
  const mine = ++langSeq;
  const [d, pack] = code === 'en' ? [base, null]
    : await Promise.all([loadJson(`i18n/${code}.json`), loadJson(`/lang/${code}.json`)]);
  if (mine !== langSeq) return current; /* a later switch took over */
  dict = d || {};
  legacy = (pack && pack.strings) || {};
  current = code;
  document.documentElement.lang = code;
  if (!silent) listeners.forEach(fn => fn(code));
  return code;
}

export const lang = () => current;
export function onLang(fn) { listeners.add(fn); return () => listeners.delete(fn); }

function pick(key, vars) {
  let s = dict[key] ?? base[key];
  if (vars && typeof vars.n === 'number') {
    const form = new Intl.PluralRules(current).select(vars.n);
    s = dict[`${key}.${form}`] ?? dict[`${key}.other`] ?? base[`${key}.${form}`] ?? base[`${key}.other`] ?? s;
  }
  return s;
}

/** t('library.title') / t('x.count', {n: 3}) — {name} placeholders; missing keys fall back to English, then the key. */
export function t(key, vars) {
  let s = pick(key, vars);
  if (s == null) {
    if (!warned.has(key)) { warned.add(key); console.warn('[i18n] missing key', key); }
    s = key;
  }
  return vars ? s.replace(/\{(\w+)\}/g, (m, k) => (k in vars ? String(vars[k]) : m)) : s;
}

export const has = key => (dict[key] ?? base[key]) != null;

const norm = s => String(s || '').replace(/\s+/g, ' ').trim();

/** Label + hint for a field: Studio override (field.<key>.label) → editor pack by English text → English. */
export function fieldText(f) {
  const label = has(`field.${f.key}.label`) ? t(`field.${f.key}.label`) : (legacy[norm(f.label)] || f.label || f.key);
  const hint = has(`field.${f.key}.hint`) ? t(`field.${f.key}.hint`) : (legacy[norm(f.hint)] || f.hint || '');
  return { label, hint };
}

export function optionLabel(en) {
  return legacy[norm(en)] || en;
}

export function sectionTitle(sec) {
  return has(`section.${sec.id}`) ? t(`section.${sec.id}`) : (legacy[norm(sec.title)] || sec.title);
}

export const fmtNumber = (n, o) => new Intl.NumberFormat(current, o).format(n);
export const fmtDate = (d, o) => new Intl.DateTimeFormat(current, o || { dateStyle: 'medium', timeStyle: 'short' }).format(d);
