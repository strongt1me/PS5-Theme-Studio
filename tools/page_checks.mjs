// Display checks run inside a page by tools/ui_audit.mjs (classic editor) and tools/studio_audit.mjs (Studio):
// texts cut off by their box, boxes past the right or left edge, a page wider than the window, a box whose content is
// wider than it (cut off, or scrolling sideways), a short message that needs scrolling, text or icon buttons covered
// by another element, and text with too little contrast (WCAG 2.1 AA).
// PAGE_CHECKS is page script: it defines check(opts), which returns a list of { kind, text, where }.
//
//   opts.cutOk    selector of texts that end in "…" on purpose
//   opts.skip     selector of areas not checked (a drawn preview, code)
//   opts.layers   selector of menus and panels that open over the page on purpose
//   opts.sideways selector of boxes that scroll sideways on purpose (a strip of tabs)
//
// Part of a modified version of ZhiThemes by Zhi (GPL-3.0, see NOTICE).
export const PAGE_CHECKS = String.raw`
  /* drawn at all: has boxes, is not hidden, and is not in a closed <details> (whose content still has boxes) */
  const shown = el => !!el && el.getClientRects().length > 0 && getComputedStyle(el).visibility !== 'hidden'
    && (!el.checkVisibility || el.checkVisibility({ visibilityProperty: true }));
  const path = el => { const p = []; for (let e = el; e && e !== document.body && p.length < 4; e = e.parentElement)
    p.unshift(e.tagName.toLowerCase() + (e.id ? '#' + e.id : e.classList.length ? '.' + [...e.classList].slice(0, 2).join('.') : '')); return p.join(' > '); };
  const ownText = el => [...el.childNodes].filter(n => n.nodeType === 3).map(n => n.nodeValue).join('').replace(/\s+/g, ' ').trim();
  /* the part of el the eye can see: its box cut by every ancestor that clips, and by the window */
  function seen(el) {
    let r = el.getBoundingClientRect(), x0 = r.left, y0 = r.top, x1 = r.right, y1 = r.bottom;
    for (let a = el.parentElement; a && a !== document.documentElement; a = a.parentElement) {
      const cs = getComputedStyle(a);
      if (cs.overflowX !== 'visible' || cs.overflowY !== 'visible') {
        const q = a.getBoundingClientRect();
        if (cs.overflowX !== 'visible') { x0 = Math.max(x0, q.left); x1 = Math.min(x1, q.right); }
        if (cs.overflowY !== 'visible') { y0 = Math.max(y0, q.top); y1 = Math.min(y1, q.bottom); }
      }
      if (cs.position === 'fixed') break;
    }
    x0 = Math.max(x0, 0); y0 = Math.max(y0, 0); x1 = Math.min(x1, innerWidth); y1 = Math.min(y1, innerHeight);
    return x1 - x0 >= 2 && y1 - y0 >= 2 ? { x0, y0, x1, y1 } : null;
  }
  /* colours: "rgb(a)" or "color(srgb ...)" to [r, g, b, a] (0..255, alpha 0..1); colours() finds every colour in a
     value (the stops of a gradient) */
  function rgba(s) {
    let m = /rgba?\(([^)]+)\)/.exec(s);
    if (m) { const v = m[1].split(/[ ,/]+/).filter(Boolean).map(Number); return [v[0], v[1], v[2], v.length > 3 ? v[3] : 1]; }
    m = /color\(srgb ([^)]+)\)/.exec(s);
    if (m) { const v = m[1].split(/[ /]+/).filter(Boolean).map(Number); return [v[0] * 255, v[1] * 255, v[2] * 255, v.length > 3 ? v[3] : 1]; }
    return null;
  }
  const colours = s => (s.match(/rgba?\([^)]+\)|color\(srgb [^)]+\)/g) || []).map(rgba).filter(Boolean);
  const over = (top, under) => { const a = top[3]; return [0, 1, 2].map(i => top[i] * a + under[i] * (1 - a)).concat(1); };
  const lum = c => { const f = v => { v /= 255; return v <= 0.03928 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4); };
    return 0.2126 * f(c[0]) + 0.7152 * f(c[1]) + 0.0722 * f(c[2]); };
  /* the colours that can be behind el: its own and its ancestors' backgrounds laid over each other, every stop of
     a gradient counted as a colour of its own; null when a picture (not a gradient) is behind it, which this
     check cannot read */
  function behind(el) {
    const layers = [];
    for (let e = el; e; e = e.parentElement) {
      const cs = getComputedStyle(e);
      if (/url\(/.test(cs.backgroundImage)) return null;
      /* top first: an element's gradient lies over its background colour */
      if (/gradient\(/.test(cs.backgroundImage)) { const g = colours(cs.backgroundImage).filter(x => x[3] > 0); if (g.length) layers.push(g); }
      const c = rgba(cs.backgroundColor);
      if (c && c[3] > 0) layers.push([c]);
      if (c && c[3] >= 0.999) break;
    }
    let base = [255, 255, 255, 1];
    const b = rgba(getComputedStyle(document.body).backgroundColor), root = rgba(getComputedStyle(document.documentElement).backgroundColor);
    if (b && b[3] >= 0.999) base = b; else if (root && root[3] >= 0.999) base = root;
    else if (getComputedStyle(document.documentElement).colorScheme.includes('dark')) base = [0, 0, 0, 1];
    /* from the bottom up; a gradient's stops each give a background of their own */
    let bases = [base];
    for (let i = layers.length - 1; i >= 0; i--) {
      if (layers[i].length === 1 && layers[i][0][3] >= 0.999) { bases = [layers[i][0]]; continue; }
      bases = bases.flatMap(u => layers[i].map(c => over(c, u))).slice(0, 24);
    }
    return bases;
  }
  /* points on el's own text, inside the part the eye can see: the middle of its first and last line, and the
     two ends of its first line (a float beside a paragraph is not over its text) */
  function textPoints(el, vis) {
    const pts = [];
    for (const n of el.childNodes) {
      if (n.nodeType !== 3 || !n.nodeValue.trim()) continue;
      const rg = document.createRange(); rg.selectNodeContents(n);
      const rs = [...rg.getClientRects()].filter(r => r.width >= 2 && r.height >= 2);
      for (const r of rs.length > 1 ? [rs[0], rs[rs.length - 1]] : rs) {
        const x0 = Math.max(r.left, vis.x0), x1 = Math.min(r.right, vis.x1), y0 = Math.max(r.top, vis.y0), y1 = Math.min(r.bottom, vis.y1);
        if (x1 - x0 < 2 || y1 - y0 < 2) continue;
        const y = (y0 + y1) / 2, e = Math.min(4, (x1 - x0) / 4);
        pts.push([(x0 + x1) / 2, y], [x0 + e, y], [x1 - e, y]);
      }
      if (pts.length >= 9) break;
    }
    return pts;
  }
  function check(opts) {
    const out = [], vw = document.documentElement.clientWidth;
    const cutOk = opts.cutOk || '', skip = opts.skip || 'svg', layers = opts.layers || '', sideways = opts.sideways || '';
    if (document.documentElement.scrollWidth > vw + 1) out.push({ kind: 'page wider than the window', text: document.documentElement.scrollWidth + ' > ' + vw });
    /* a short message (data-fit) is read whole at once: it must not need scrolling */
    for (const el of document.querySelectorAll('[data-fit]'))
      if (shown(el) && el.scrollHeight > el.clientHeight + 1)
        out.push({ kind: 'message needs scrolling', text: (el.textContent || '').replace(/\s+/g, ' ').trim().slice(0, 70), where: path(el) });
    /* the window or dialog on top: what lies under it is covered on purpose */
    const tops = [...document.querySelectorAll('.iw-back, [role=dialog], [aria-modal=true], dialog[open]')].filter(d => shown(d) && !d.hidden);
    const top = tops.length ? tops[tops.length - 1] : null;
    for (const el of document.querySelectorAll('body *')) {
      if (/^(INPUT|SELECT|TEXTAREA|PRE|CODE|OPTION|SCRIPT|STYLE|svg|path|IMG|VIDEO|CANVAS)$/.test(el.tagName) || !shown(el)) continue;
      if (el.closest(skip)) continue;
      /* a box whose content is wider than it: cut off at its edge, or to be scrolled sideways (a strip that
         scrolls on purpose is in opts.sideways, one that ends its text in "…" is in opts.cutOk or has text-overflow:
         ellipsis; a text of its own is checked below) */
      const ox = getComputedStyle(el).overflowX;
      if (ox !== 'visible' && el.scrollWidth > el.clientWidth + 2 && el.clientWidth > 0 && !ownText(el) && !(sideways && el.matches(sideways))
          && !(cutOk && el.matches(cutOk)) && getComputedStyle(el).textOverflow !== 'ellipsis')
        out.push({ kind: 'content wider than its box', text: (el.textContent || '').replace(/\s+/g, ' ').trim().slice(0, 50) + ' (' + el.scrollWidth + ' > ' + el.clientWidth + ', ' + ox + ')', where: path(el) });
      const own = ownText(el);
      /* a control without a text of its own (an icon button): another element over its middle (a drawer left a
         bit on screen) hides it from the eye and the pointer */
      if ((!own || !/[A-Za-zÀ-ÿ]{2}/.test(own)) && el.matches('button, a[href], [role=button], select') && !(top && !top.contains(el))
          && getComputedStyle(el).pointerEvents !== 'none') {
        const v = seen(el);
        if (v && v.x1 - v.x0 >= 6 && v.y1 - v.y0 >= 6) {
          const hit = document.elementFromPoint((v.x0 + v.x1) / 2, (v.y0 + v.y1) / 2);
          if (hit && hit !== el && !el.contains(hit) && !hit.contains(el) && !(layers && hit.closest(layers) && !el.closest(layers))
              && getComputedStyle(hit).pointerEvents !== 'none')
            out.push({ kind: 'control covered', text: (el.getAttribute('aria-label') || el.title || el.textContent || el.tagName).replace(/\s+/g, ' ').trim().slice(0, 50) + ' (by ' + path(hit) + ')', where: path(el) });
        }
      }
      if (!own || !/[A-Za-zÀ-ÿ]{2}/.test(own)) continue;
      const cs = getComputedStyle(el), r = el.getBoundingClientRect();
      if (!r.width) continue;
      const short = own.slice(0, 70);
      if (!(cutOk && el.matches(cutOk))) {
        const cutX = el.scrollWidth > el.clientWidth + 1 && cs.overflowX !== 'visible';
        const cutY = el.scrollHeight > el.clientHeight + 2 && cs.overflowY !== 'visible';
        if (cutX || cutY) out.push({ kind: 'text cut off', text: short, where: path(el) });
      }
      /* inside a box that scrolls or clips sideways: not past the window's edge for the eye */
      let scroller = false;
      for (let a = el.parentElement; a && !scroller; a = a.parentElement) scroller = getComputedStyle(a).overflowX !== 'visible';
      if (!scroller && cs.position !== 'fixed' && r.right > vw + 1) out.push({ kind: 'past the right edge', text: short, where: path(el) });
      /* a menu that opens past the left edge (a 1-pixel box is text for screen readers only) */
      if (!scroller && r.left < -1 && r.width > 1 && r.height > 1) out.push({ kind: 'past the left edge', text: short, where: path(el) });
      if (top && !top.contains(el)) continue;
      const vis = seen(el);
      if (!vis) continue;
      /* covered: on its own text another element is on top (a text the pointer goes through, a caption on a
         picture, cannot be found by the pointer: not checked) */
      for (const [x, y] of cs.pointerEvents === 'none' ? [] : textPoints(el, vis)) {
        const hit = document.elementFromPoint(x, y);
        if (!hit || hit === el || el.contains(hit) || hit.contains(el)) continue;
        if (layers && hit.closest(layers) && !el.closest(layers)) continue;
        if (getComputedStyle(hit).pointerEvents === 'none') continue;
        out.push({ kind: 'covered', text: short + ' (by ' + path(hit) + ')', where: path(el) });
        break;
      }
      /* contrast of the text against what is behind it (disabled controls do not count, WCAG 1.4.3) */
      if (el.closest('button:disabled, [aria-disabled=true], .disabled, fieldset:disabled')) continue;
      const bgs = behind(el), fg = rgba(cs.color);
      if (!bgs || !fg) continue;
      let alpha = fg[3];
      for (let a = el; a; a = a.parentElement) alpha *= Number(getComputedStyle(a).opacity);
      if (alpha < 0.05) continue;
      const px = parseFloat(cs.fontSize), bold = Number(cs.fontWeight) >= 700;
      const need = px >= 24 || (bold && px >= 18.66) ? 3 : 4.5;
      let worst = null;
      for (const bg of bgs) {
        const l1 = lum(over([fg[0], fg[1], fg[2], alpha], bg)), l2 = lum(bg), ratio = (Math.max(l1, l2) + 0.05) / (Math.min(l1, l2) + 0.05);
        if (!worst || ratio < worst.ratio) worst = { ratio, bg };
      }
      if (worst && worst.ratio < need - 0.05)
        out.push({ kind: 'low contrast', text: short + ' (' + worst.ratio.toFixed(2) + ':1, needs ' + need + ', ' + cs.color + ' on rgb(' + worst.bg.slice(0, 3).map(Math.round).join(',') + '), ' + px + 'px)', where: path(el) });
    }
    return out;
  }
`;
