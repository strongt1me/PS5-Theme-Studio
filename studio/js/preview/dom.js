/* Tiny DOM helpers for the preview: element factory and "write only what changed" style / html setters. */

const NO_PX = new Set(['opacity', 'zIndex', 'fontWeight', 'lineHeight', 'flexGrow', 'flexShrink', 'flex', 'order', 'scale']);

export function el(cls, parent, tag = 'div', target) {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (target) e.dataset.t = target;
  if (parent) parent.appendChild(e);
  return e;
}

/** style writes with a per-element cache: numbers become px (except opacity, zIndex, fontWeight, lineHeight ...) */
export function css(e, props) {
  const c = e._c || (e._c = {});
  const st = e.style;
  for (const k in props) {
    let v = props[k];
    if (typeof v === 'number') v = NO_PX.has(k) ? String(v) : Math.round(v * 100) / 100 + 'px';
    if (c[k] === v) continue;
    c[k] = v;
    if (k.charCodeAt(0) === 45) st.setProperty(k, v); // custom property
    else st[k] = v;
  }
  return e;
}

/** show / hide */
export function show(e, on, display = 'block') {
  const d = on ? display : 'none';
  if (e._d === d) return;
  e._d = d;
  e.style.display = d;
}

/** replace the children only when the signature changed */
export function html(e, sig, fn) {
  if (e._sig === sig) return false;
  e._sig = sig;
  e.innerHTML = typeof fn === 'function' ? fn() : fn;
  return true;
}

export const esc = (s) => String(s).replace(/[&<>"]/g, (c) => '&#' + c.charCodeAt(0) + ';');
