// Field metadata (data/fields.json) + value helpers. A theme stores only the keys that differ from stock.

export const F = { list: [], byKey: Object.create(null), sections: [], colorGroups: [], personal: new Set(), systemIcons: [], ready: false };

export async function loadFields() {
  if (F.ready) return F;
  const res = await fetch('data/fields.json', { cache: 'no-cache' });
  const d = await res.json();
  F.list = d.fields;
  F.byKey = Object.create(null);
  for (const f of d.fields) F.byKey[f.key] = f;
  F.sections = d.sections;
  F.colorGroups = d.colorKeys || [];
  F.personal = new Set(d.personalKeys || []);
  F.systemIcons = d.systemIcons || [];
  F.ready = true;
  return F;
}

export const field = key => F.byKey[key];
export const stock = key => (F.byKey[key] ? F.byKey[key].default : undefined);
export const has = key => key in F.byKey;
export const effective = (settings, key) => (key in settings ? settings[key] : stock(key));
export const isChanged = (settings, key) => key in settings;

/** % fields store 0..1 and show 0..100 */
export function displayFactor(f) { return f.unit === '%' && f.max != null && f.max <= 1 ? 100 : 1; }
export const toDisplay = (f, v) => Math.round(v * displayFactor(f) * 1000) / 1000;
export const fromDisplay = (f, v) => v / displayFactor(f);

export function normalize(f, v) {
  if (!f) return v;
  switch (f.type) {
    case 'bool': return v === true || v === 'true';
    case 'number': {
      let n = Number(v);
      if (!Number.isFinite(n)) n = Number(f.default) || 0;
      if (f.min != null) n = Math.max(f.min, n);
      if (f.max != null && !f.maxFrom) n = Math.min(f.max, n);   // a maxFrom field's bound moves with another field
      /* onto the slider's grid, except the stock value, which may be off it (0.18 with step 0.05) */
      if (f.step && Math.abs(n - Number(f.default)) > 1e-9) { const inv = 1 / f.step; n = Math.round(n * inv) / inv; }
      return Math.round(n * 1e6) / 1e6;
    }
    case 'color': {
      const s = String(v || '').trim();
      return /^#[0-9a-f]{6}$/i.test(s) ? s.toLowerCase() : (s === '' ? '' : String(f.default || ''));
    }
    default:
      return String(v ?? '').replace(/['\\\n\r]/g, '');
  }
}

/** Is value equal to the stock one (so the key can be dropped)? */
export function sameAsStock(f, v) {
  const d = f.default;
  if (f.type === 'number') return Math.abs(Number(v) - Number(d)) < 1e-9;
  if (f.type === 'bool') return Boolean(v) === Boolean(d);
  return String(v ?? '') === String(d ?? '');
}

// ---------- tiny expression evaluator for visibleWhen / disabledWhen (no eval) ----------
function tokenize(src) {
  const out = [];
  const re = /\s*(&&|\|\||===|!==|==|!=|>=|<=|>|<|!|\?|:|\(|\)|'[^']*'|"[^"]*"|-?\d+(?:\.\d+)?|[A-Za-z_$][\w$]*)/y;
  let m;
  re.lastIndex = 0;
  while (re.lastIndex < src.length && (m = re.exec(src))) out.push(m[1]);
  return out;
}

const cache = new Map();
function compile(src) {
  if (cache.has(src)) return cache.get(src);
  const tk = tokenize(src);
  let i = 0;
  const peek = () => tk[i], next = () => tk[i++];
  function primary() {
    const t = next();
    if (t === undefined) return () => undefined;
    if (t === '(') { const e = cond(); if (peek() === ')') next(); return e; }
    if (/^['"]/.test(t)) { const s = t.slice(1, -1); return () => s; }
    if (/^-?\d/.test(t)) { const n = Number(t); return () => n; }
    if (t === 'true') return () => true;
    if (t === 'false') return () => false;
    if (t === 'isVideo' && peek() === '(') {      // isVideo(x): x ends in .mp4 / .m4v (as the engine's isVideoName)
      next(); const e = cond(); if (peek() === ')') next();
      return ctx => /\.(mp4|m4v)$/i.test(String(e(ctx) ?? ''));
    }
    return ctx => ctx(t);
  }
  function unary() {
    if (peek() === '!') { next(); const e = unary(); return ctx => !e(ctx); }
    return primary();
  }
  function cmp() {
    const a = unary();
    const op = peek();
    if (['==', '!=', '===', '!==', '>', '<', '>=', '<='].includes(op)) {
      next();
      const b = unary();
      return ctx => {
        const x = a(ctx), y = b(ctx);
        switch (op) {
          case '==': case '===': return x == y; // eslint-disable-line eqeqeq
          case '!=': case '!==': return x != y; // eslint-disable-line eqeqeq
          case '>': return x > y; case '<': return x < y; case '>=': return x >= y; default: return x <= y;
        }
      };
    }
    return a;
  }
  function and() { let l = cmp(); while (peek() === '&&') { next(); const r = cmp(); const a = l; l = ctx => a(ctx) && r(ctx); } return l; }
  function or() { let l = and(); while (peek() === '||') { next(); const r = and(); const a = l; l = ctx => a(ctx) || r(ctx); } return l; }
  function cond() {                                 // a ? b : c
    const c = or();
    if (peek() !== '?') return c;
    next(); const a = cond(); if (peek() === ':') next(); const b = cond();
    return ctx => (c(ctx) ? a(ctx) : b(ctx));
  }
  const fn = cond();
  cache.set(src, fn);
  return fn;
}

/** evaluate a field condition against a settings object */
export function evalWhen(expr, settings) {
  if (!expr) return true;
  /* __mode: the title mode, "game" when empty (the classic editor's cur.__mode); __fake: it is "fake" */
  const mode = () => effective(settings, 'titleMode') || 'game';
  const ctx = k => (k === '__fake' ? mode() === 'fake' : k === '__mode' ? mode() : effective(settings, k));
  try { return Boolean(compile(expr)(ctx)); } catch { return true; }
}

export const isVisible = (f, settings) => evalWhen(f.visibleWhen, settings);
export const isDisabled = (f, settings) => Boolean(f.disabledWhen) && evalWhen(f.disabledWhen, settings);

/** colour group helper (R/G/B + alpha + toggle) */
export function groupColor(g, settings) {
  const r = effective(settings, g.keys[0]), gr = effective(settings, g.keys[1]), b = effective(settings, g.keys[2]);
  const h = n => Math.max(0, Math.min(255, Math.round(Number(n) || 0))).toString(16).padStart(2, '0');
  return `#${h(r)}${h(gr)}${h(b)}`;
}
export function groupPatch(g, hex) {
  const m = /^#?([0-9a-f]{2})([0-9a-f]{2})([0-9a-f]{2})$/i.exec(hex);
  if (!m) return {};
  return { [g.keys[0]]: parseInt(m[1], 16), [g.keys[1]]: parseInt(m[2], 16), [g.keys[2]]: parseInt(m[3], 16) };
}
