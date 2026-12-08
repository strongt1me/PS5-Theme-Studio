/* PS5 Theme Studio: language layer for the ZhiThemes editor.
   Part of a modified version of ZhiThemes by Zhi (GPL-3.0, see NOTICE).

   The editor's texts are English. This script translates them at run time
   (text nodes, tooltips, placeholders, dialogs) from language packs that
   tools/build_editor.py inlines as window.__ZT_LANGS:

     { de: { meta: {code, name, native},
             strings:  { "English text": "Translation", ... },
             patterns: [ ["^regex on English text$", "template with $1"], ... ] } }

   Texts with no translation stay English. The chosen language is kept in
   localStorage (ztLang); without one the browser's language is used.
   ?i18n=collect (or localStorage.ztI18nCollect=1) records every text shown. */
(function () {
  'use strict';
  var PACKS = window.__ZT_LANGS || {};
  var STORE = 'ztLang';
  var cur = 'en', strings = {}, patterns = [];
  var collect = /[?&]i18n=collect\b/.test(location.search) || safeGet('ztI18nCollect') === '1';
  var seen = Object.create(null), missing = Object.create(null);
  var SKIP = { SCRIPT: 1, STYLE: 1, TEXTAREA: 1, PRE: 1, CODE: 1, NOSCRIPT: 1, SVG: 1, svg: 1 };
  var ATTRS = ['title', 'placeholder', 'aria-label', 'alt'];
  var INLINE = { B: 1, I: 1, EM: 1, STRONG: 1, CODE: 1, KBD: 1, A: 1, SPAN: 1, BR: 1, SMALL: 1, U: 1, SUB: 1, SUP: 1 };
  var nodeSrc = new WeakMap();

  function safeGet(k) { try { return localStorage.getItem(k); } catch (e) { return null; } }
  function safeSet(k, v) { try { localStorage.setItem(k, v); } catch (e) { /* private mode */ } }

  function has(code) { return code === 'en' || !!PACKS[code]; }

  function pick() {
    var saved = safeGet(STORE);
    if (saved && has(saved)) return saved;
    var list = navigator.languages && navigator.languages.length ? navigator.languages : [navigator.language || 'en'];
    for (var i = 0; i < list.length; i++) {
      var l = String(list[i]).toLowerCase();
      for (var c in PACKS) if (c.toLowerCase() === l) return c;
      var base = l.split('-')[0];
      for (var d in PACKS) if (d.toLowerCase() === base) return d;
      if (base === 'en') return 'en';
    }
    return 'en';
  }

  function load(code) {
    cur = has(code) ? code : 'en';
    var p = cur === 'en' ? null : PACKS[cur];
    strings = (p && p.strings) || {};
    patterns = [];
    ((p && p.patterns) || []).forEach(function (x) {
      try { patterns.push([new RegExp(x[0]), x[1]]); } catch (e) { /* bad pattern: skipped */ }
    });
    document.documentElement.lang = cur;
    document.documentElement.dir = (p && p.meta && p.meta.dir) || 'ltr';
  }

  /* one text (whitespace at both ends kept, inner runs of white space = one space) */
  function lookup(key) {
    if (cur === 'en') return undefined;
    var v = strings[key];
    if (v === undefined) {
      for (var i = 0; i < patterns.length; i++) {
        if (patterns[i][0].test(key)) { v = key.replace(patterns[i][0], patterns[i][1]); break; }
      }
    }
    /* a field's explanation followed by " ·" (its default comes next): the explanation's translation */
    if (v === undefined && / ·$/.test(key)) {
      var bare = lookup(key.slice(0, -2));
      if (bare !== undefined) v = bare + ' ·';
    }
    return v === '' ? undefined : v;
  }

  function t(s, quiet) {
    if (typeof s !== 'string' || !s) return s;
    var m = /^(\s*)([\s\S]*?)(\s*)$/.exec(s);
    var key = m[2].replace(/\s+/g, ' ');
    if (!key) return s;
    var v = lookup(key);
    if (collect && !quiet && /[A-Za-z]{2}/.test(key)) { seen[key] = 1; if (v === undefined) missing[key] = 1; }
    return v === undefined ? s : m[1] + v + m[3];
  }

  /* dialog text: a whole message, else line by line */
  function tm(s) {
    if (typeof s !== 'string' || s.indexOf('\n') < 0) return t(s);
    var whole = t(s, true);
    if (whole !== s) return whole;
    return s.split('\n').map(function (line) { return t(line); }).join('\n');
  }

  function skipEl(el) {
    return !el || SKIP[el.tagName] || (el.closest && el.closest('[translate=no]'));
  }

  function doText(n) {
    var p = n.parentNode;
    if (!p || p.nodeType !== 1 || skipEl(p)) return;
    var cv = n.nodeValue, e = nodeSrc.get(n);
    var src = e && cv === e.out ? e.src : cv;
    var out = t(src);
    if (out !== cv) n.nodeValue = out;
    nodeSrc.set(n, { src: src, out: out });
  }

  function doAttr(el, a) {
    if (el.nodeType !== 1 || skipEl(el)) return;
    if (a === 'value' && !(el.tagName === 'INPUT' && /^(button|submit|reset)$/.test(el.type))) return;
    var cv = el.getAttribute(a);
    if (cv == null) return;
    var st = el.__zt || (el.__zt = {}), e = st[a];
    var src = e && cv === e.out ? e.src : cv;
    var out = tm(src);
    if (out !== cv) el.setAttribute(a, out);
    st[a] = { src: src, out: out };
  }

  /* an element with text and inline tags only can be translated as one HTML string */
  function mixed(el) {
    var hasEl = false;
    for (var c = el.firstChild; c; c = c.nextSibling) {
      if (c.nodeType === 1) { if (!INLINE[c.tagName]) return false; hasEl = true; }
      else if (c.nodeType !== 3) return false;
    }
    return hasEl;
  }

  function doMixed(el) {
    if (el.querySelector('[id]')) return false;
    var h = el.__ztHtml, cv = el.innerHTML;
    var src = h && cv === h.out ? h.src : cv;
    var key = src.replace(/\s+/g, ' ').trim();
    var v = cur === 'en' ? undefined : strings[key];
    if (collect && /[A-Za-z]{2}/.test(key.replace(/<[^>]*>/g, ''))) { seen['<html>' + key] = 1; if (v === undefined) missing['<html>' + key] = 1; }
    if (v === undefined || v === '') {
      if (h && h.src !== h.out) { el.innerHTML = h.src; }
      el.__ztHtml = null;
      return false;
    }
    if (v !== cv) el.innerHTML = v;
    el.__ztHtml = { src: src, out: el.innerHTML };
    return true;
  }

  function walk(node) {
    if (node.nodeType === 3) { doText(node); return; }
    if (node.nodeType !== 1 || skipEl(node)) return;
    for (var i = 0; i < ATTRS.length; i++) if (node.hasAttribute(ATTRS[i])) doAttr(node, ATTRS[i]);
    if (node.tagName === 'INPUT' && node.hasAttribute('value')) doAttr(node, 'value');
    if (mixed(node) && doMixed(node)) return;
    var kids = Array.prototype.slice.call(node.childNodes);
    for (var k = 0; k < kids.length; k++) walk(kids[k]);
  }

  var mo = new MutationObserver(function (recs) {
    for (var i = 0; i < recs.length; i++) {
      var r = recs[i];
      if (r.type === 'childList') {
        for (var j = 0; j < r.addedNodes.length; j++) walk(r.addedNodes[j]);
        if (r.target.nodeType === 1 && r.target.__ztHtml === undefined && mixed(r.target)) doMixed(r.target);
      } else if (r.type === 'characterData') doText(r.target);
      else if (r.type === 'attributes') doAttr(r.target, r.attributeName);
    }
  });

  function start() {
    walk(document.documentElement);
    mo.observe(document.documentElement, {
      childList: true, subtree: true, characterData: true, attributes: true,
      attributeFilter: ATTRS.concat(['value'])
    });
  }

  ['alert', 'confirm', 'prompt'].forEach(function (fn) {
    var orig = window[fn];
    if (typeof orig !== 'function') return;
    window[fn] = function (msg, def) { return orig.call(window, tm(String(msg)), def); };
  });

  function langs() {
    var out = [{ code: 'en', native: 'English', name: 'English' }];
    Object.keys(PACKS).sort().forEach(function (c) {
      var m = PACKS[c].meta || {};
      out.push({ code: c, native: m.native || m.name || c, name: m.name || c });
    });
    return out;
  }

  function fillMenu() {
    var menu = document.getElementById('ztLangMenu'), list = document.getElementById('ztLangList');
    if (!menu || !list) return;
    list.innerHTML = '';
    langs().forEach(function (l) {
      var b = document.createElement('button');
      b.type = 'button'; b.textContent = l.native; b.dataset.code = l.code;
      b.onclick = function () { menu.open = false; setLang(l.code); };
      list.appendChild(b);
    });
    markMenu();
    document.addEventListener('click', function (e) { if (menu.open && !menu.contains(e.target)) menu.open = false; });
  }

  function markMenu() {
    var cap = document.getElementById('ztLangCur');
    if (cap) cap.textContent = cur.toUpperCase();
    var list = document.getElementById('ztLangList');
    if (list) Array.prototype.forEach.call(list.children, function (b) { b.className = b.dataset.code === cur ? 'on' : ''; });
  }

  function setLang(code) {
    if (!has(code)) return;
    safeSet(STORE, code);
    load(code);
    mo.disconnect();
    walk(document.documentElement);
    mo.observe(document.documentElement, {
      childList: true, subtree: true, characterData: true, attributes: true,
      attributeFilter: ATTRS.concat(['value'])
    });
    markMenu();
    document.dispatchEvent(new CustomEvent('zt-lang', { detail: cur }));
  }

  load(pick());
  window.ZT_I18N = {
    t: tm, lang: function () { return cur; }, set: setLang, langs: langs,
    dump: function () { return { seen: Object.keys(seen).sort(), missing: Object.keys(missing).sort() }; }
  };

  function ready() { fillMenu(); start(); }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', ready);
  else ready();
})();
