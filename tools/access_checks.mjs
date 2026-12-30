// Accessibility checks run inside a page by tools/studio_audit.mjs, next to the display checks of
// tools/page_checks.mjs: controls without a name, controls inside controls, ids used twice, ARIA references
// that lead nowhere, pictures without a text, tabs, switches and dialogs without their state or name, controls
// that are hidden from a screen reader but still reached with the keyboard, targets too small to hit beside
// others (WCAG 2.2, 2.5.8), heading levels left out, and a page language that is not the one shown.
// ACCESS_CHECKS is page script: it defines access(opts), which returns a list of { kind, text, where }.
//
//   opts.lang     the language the page is shown in
//   opts.skip     selector of areas not checked (a drawn preview)
//
// Part of a modified version of ZhiThemes by Zhi (GPL-3.0, see NOTICE).
export const ACCESS_CHECKS = String.raw`
  function access(opts) {
    const out = [], skip = opts.skip || 'svg';
    const CONTROL = 'button, a[href], input:not([type=hidden]), select, textarea, summary, [tabindex]:not([tabindex="-1"]), ' +
      '[role=button], [role=tab], [role=switch], [role=checkbox], [role=radio], [role=slider], [role=menuitem], [role=menuitemradio], [role=option], [role=combobox], [role=textbox]';
    const visible = el => { const r = el.getBoundingClientRect(), cs = getComputedStyle(el); return r.width > 0 && r.height > 0 && cs.visibility !== 'hidden' && !el.closest('[inert]'); };
    const where = el => { const p = []; for (let e = el; e && e !== document.body && p.length < 4; e = e.parentElement)
      p.unshift(e.tagName.toLowerCase() + (e.id ? '#' + e.id : e.classList.length ? '.' + [...e.classList].slice(0, 2).join('.') : '')); return p.join(' > '); };
    const clean = s => (s || '').replace(/\s+/g, ' ').trim();
    /* what a screen reader reads as the text inside el */
    function inner(el) {
      let s = '';
      for (const n of el.childNodes) {
        if (n.nodeType === 3) s += n.nodeValue;
        else if (n.nodeType === 1 && n.getAttribute('aria-hidden') !== 'true' && getComputedStyle(n).display !== 'none' && getComputedStyle(n).visibility !== 'hidden')
          s += ' ' + (n.getAttribute('aria-label') || (n.tagName === 'IMG' ? n.alt : n.tagName.toLowerCase() === 'svg' ? (n.querySelector('title') || {}).textContent : inner(n)) || '');
      }
      return s;
    }
    const byIds = s => clean((s || '').split(/\s+/).map(i => { const e = i && document.getElementById(i); return e ? e.getAttribute('aria-label') || e.textContent : ''; }).join(' '));
    const name = el => byIds(el.getAttribute('aria-labelledby')) || clean(el.getAttribute('aria-label'))
      || (el.labels && clean([...el.labels].map(l => l.textContent).join(' '))) || (/^(INPUT|SELECT|TEXTAREA)$/.test(el.tagName) ? '' : clean(inner(el))) || clean(el.title)
      || (el.type === 'submit' || el.type === 'button' ? clean(el.value) : '');
    const say = (kind, el, text) => out.push({ kind, text: clean(text === undefined ? name(el) || el.outerHTML.slice(0, 60) : text).slice(0, 70), where: el ? where(el) : '' });

    if (opts.lang && (document.documentElement.lang || '').slice(0, 2) !== opts.lang) say('page language', null, document.documentElement.lang + ', shown: ' + opts.lang);
    const ids = new Map();
    for (const el of document.querySelectorAll('[id]')) if (!el.closest('svg')) ids.set(el.id, (ids.get(el.id) || 0) + 1);
    for (const [id, n] of ids) if (n > 1) say('id used twice', null, id + ' (' + n + ' times)');
    for (const a of ['aria-labelledby', 'aria-describedby', 'aria-controls', 'aria-activedescendant', 'aria-owns', 'for'])
      for (const el of document.querySelectorAll('[' + a + ']'))
        for (const id of el.getAttribute(a).split(/\s+/)) if (id && visible(el) && !document.getElementById(id)) say(a + ' leads nowhere', el, id);

    const dialogs = [...document.querySelectorAll('[role=dialog], [role=alertdialog], dialog[open]')].filter(visible), top = dialogs[dialogs.length - 1];
    for (const d of dialogs) {
      if (!name2(d)) say('dialog without a name', d, d.className);
      if (d === top && !d.contains(document.activeElement)) say('the focus is not in the dialog', d, name2(d) + ' (it is on ' + document.activeElement.tagName + ')');
    }
    function name2(d) { return byIds(d.getAttribute('aria-labelledby')) || clean(d.getAttribute('aria-label')); }

    const controls = [...document.querySelectorAll(CONTROL)].filter(el => visible(el) && !el.closest(skip));
    for (const el of controls) {
      const hidden = el.closest('[aria-hidden=true]');
      if (hidden) { if (el.tabIndex >= 0 && !el.disabled) say('reached with the keyboard, hidden from a screen reader', el, el.className || el.tagName); continue; }
      if (!name(el)) say(el.placeholder ? 'control named by its placeholder only' : 'control without a name', el, el.placeholder || el.outerHTML.slice(0, 90));
      if (el.tabIndex > 0) say('tabindex above 0', el);
      const role = el.getAttribute('role');
      if (role === 'tab' && !el.hasAttribute('aria-selected')) say('tab without aria-selected', el);
      if (role === 'tab' && !el.closest('[role=tablist]')) say('tab outside a tablist', el);
      if (/^(switch|checkbox|radio|menuitemradio)$/.test(role) && !('checked' in el) && !el.hasAttribute('aria-checked')) say(role + ' without aria-checked', el);
      if (role === 'slider' && !('valueAsNumber' in el) && !el.hasAttribute('aria-valuenow')) say('slider without a value', el);
      const outer = el.parentElement && el.parentElement.closest('button, a[href], summary, [role=button], [role=option], [role=tab], [role=menuitem], [role=checkbox], [role=switch], [role=radio]');
      if (outer && !outer.closest(skip)) say('control inside a control', el, name(el) + ' in ' + clean(name(outer)).slice(0, 30));
    }
    /* 24 x 24 px, or enough room around: a circle of 24 px on its middle meets no other target. Links in a text and
       a control whose label is a target too do not count */
    const under = top || document;
    const boxes = controls.filter(el => under.contains(el) && !el.disabled && !(el.tagName === 'A' && getComputedStyle(el).display === 'inline')).map(el => {
      const label = el.labels && el.labels[0], r = el.getBoundingClientRect(), b = label && visible(label) ? label.getBoundingClientRect() : r;
      /* an ::after laid around it (a badge: 18 px to see, 24 to hit) */
      const s = getComputedStyle(el, '::after'), n = v => Math.min(0, parseFloat(v) || 0), on = s.content !== 'none' && s.position === 'absolute' && s.pointerEvents !== 'none';
      const a = on ? { left: r.left + n(s.left), top: r.top + n(s.top), right: r.right - n(s.right), bottom: r.bottom - n(s.bottom) } : r;
      return { el, l: Math.min(a.left, b.left), t: Math.min(a.top, b.top), r: Math.max(a.right, b.right), b: Math.max(a.bottom, b.bottom) }; });
    for (const x of boxes) {
      const w = x.r - x.l, h = x.b - x.t;
      if (w >= 23.5 && h >= 23.5) continue;
      const cx = (x.l + x.r) / 2, cy = (x.t + x.b) / 2;
      const near = boxes.find(y => y !== x && !y.el.contains(x.el) && !x.el.contains(y.el)
        && Math.hypot(cx - Math.max(y.l, Math.min(cx, y.r)), cy - Math.max(y.t, Math.min(cy, y.b))) < 12);
      if (near) say('small target beside another', x.el, (name(x.el) || x.el.tagName) + ' (' + Math.round(w) + ' x ' + Math.round(h) + ' px, beside ' + (name(near.el) || near.el.tagName).slice(0, 25) + ')');
    }
    for (const img of document.querySelectorAll('img')) if (visible(img) && !img.closest(skip) && !img.hasAttribute('alt') && !img.closest('[aria-hidden=true]')) say('picture without alt', img, img.src.slice(-50));
    let last = 0;
    for (const h of document.querySelectorAll('h1, h2, h3, h4, h5, h6')) {
      if (!visible(h) || h.closest(skip) || (top && !top.contains(h))) continue;
      const n = Number(h.tagName[1]);
      if (n > last + 1 && (last || (!top && n > 1))) say('heading level left out', h, 'h' + n + ' after ' + (last ? 'h' + last : 'nothing') + ': ' + h.textContent);
      last = n;
    }
    return out;
  }
`;
