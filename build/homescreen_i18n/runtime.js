/* PS5 Theme Studio: the languages of this page (German, Spanish, French, Italian; English is the page itself).
 * build/homescreen_bundle.py of PS5 Theme Studio puts this block at the end of the page of Home Screen Manager;
 * the page's own code is not changed. The page writes English, and this block translates what is shown:
 * the texts between the tags and the attributes title, aria-label, placeholder and alt, when the page is
 * loaded and whenever the page changes something. A text nobody translated stays English.
 * Written for the PS5's browser too: no arrow functions, no let, no look-behind. */
(function () {
  'use strict';
  var DATA = /*HSM_I18N_DATA*/{ k: [], t: {} };
  var PICKER = /*HSM_I18N_PICKER*/false;
  var NAMES = { en: 'English', de: 'Deutsch', es: 'Espa\u00f1ol', fr: 'Fran\u00e7ais', it: 'Italiano' };
  var ORDER = ['de', 'en', 'es', 'fr', 'it'];
  var STORE = 'hsm_lang';

  function stored(store) { try { return store.getItem(STORE) || ''; } catch (e) { return ''; } }
  function known(code) { return code === 'en' || Object.prototype.hasOwnProperty.call(DATA.t, code); }
  /* the language asked for by whoever opened the page (?lang=de): kept for this browser tab */
  function hinted() {
    var m = /[?&]lang=([A-Za-z]{2})(?![A-Za-z])/.exec(location.search || '');
    var code = m ? m[1].toLowerCase() : '';
    try {
      if (code && known(code)) sessionStorage.setItem(STORE, code);
      else code = sessionStorage.getItem(STORE) || '';
    } catch (e) {}
    return known(code) ? code : '';
  }
  /* the first language of the browser (on the PS5: of the console) that the page has */
  function detected() {
    var list = navigator.languages && navigator.languages.length ? navigator.languages
      : [navigator.language || navigator.userLanguage || 'en'];
    for (var i = 0; i < list.length; i++) {
      var code = String(list[i] || '').slice(0, 2).toLowerCase();
      if (known(code)) return code;
    }
    return 'en';
  }
  var chosen = stored(window.localStorage);
  if (!known(chosen)) chosen = '';
  var hint = hinted();
  var lang = chosen || hint || detected();
  var T = lang === 'en' ? null : DATA.t[lang];
  var api = window.hsmI18n = { lang: lang, chosen: chosen, misses: {}, missCount: 0, kept: {} };
  try { document.documentElement.lang = lang; } catch (e) {}

  /* ---------- the dictionary ---------- */
  var EXACT = {}, PATTERNS = [];
  function reEscape(s) { return s.replace(/[.*+?^${}()|[\]\\\/]/g, '\\$&'); }
  function compile() {
    for (var i = 0; i < DATA.k.length; i++) {
      var key = DATA.k[i];
      if (key.indexOf('{') < 0 || !/\{\d(:[tn])?\}/.test(key)) { EXACT[key] = i; continue; }
      /* {0} any text, {0:n} a number, {0:t} a text that is looked up itself */
      var parts = key.split(/\{(\d)(?::([tn]))?\}/), src = '^', nums = [], deep = [], lit = '', all = 0;
      for (var p = 0; p < parts.length; p += 3) {
        src += reEscape(parts[p]);
        all += parts[p].length;
        if (parts[p].length > lit.length) lit = parts[p];
        if (p + 1 < parts.length) {
          src += parts[p + 2] === 'n' ? '(\\d+)' : '([\\s\\S]+?)';
          nums.push(parts[p + 1]);
          deep.push(parts[p + 2] === 't');
        }
      }
      PATTERNS.push({ re: new RegExp(src + '$'), i: i, nums: nums, deep: deep, lit: lit, all: all });
    }
    PATTERNS.sort(function (a, b) { return b.all - a.all; }); /* the one with the most fixed text first */
  }
  function fill(tpl, m, pat) {
    return tpl.replace(/\{(\d)\}/g, function (whole, n) {
      for (var g = 0; g < pat.nums.length; g++) {
        if (pat.nums[g] === n) return pat.deep[g] ? (translate(m[g + 1]) || m[g + 1]) : m[g + 1];
      }
      return whole;
    });
  }
  /* one text as it is: a whole entry, or an entry with {0} in it */
  function lookup(s) {
    if (Object.prototype.hasOwnProperty.call(EXACT, s)) return T[EXACT[s]] || null;
    for (var i = 0; i < PATTERNS.length; i++) {
      var pat = PATTERNS[i];
      if (pat.lit && s.indexOf(pat.lit) < 0) continue;
      var m = pat.re.exec(s);
      if (m && T[pat.i]) return fill(T[pat.i], m, pat);
    }
    return null;
  }
  var TAGS = ['b', 'i', 'em', 'strong', 'u', 'kbd'];
  function balanced(s) {
    if (s.indexOf('<') < 0) return true;
    for (var i = 0; i < TAGS.length; i++) {
      if (s.split('<' + TAGS[i] + '>').length !== s.split('</' + TAGS[i] + '>').length) return false;
    }
    return true;
  }
  /* "a, b, c": every part must be known, or the sentence stays as it is */
  function byComma(s) {
    if (s.indexOf(', ') < 0) return null;
    var end = /[.!?\u2026]$/.test(s) ? s.charAt(s.length - 1) : '';
    var parts = (end ? s.slice(0, -1) : s).split(', '), out = [];
    for (var i = 0; i < parts.length; i++) {
      var r = lookup(parts[i]);
      if (r == null) return null;
      out.push(r);
    }
    return out.join(', ') + end;
  }
  function single(s) {
    var r = lookup(s);
    if (r != null) return r;
    if (/[.!?]$/.test(s)) { /* the same text without its full stop */
      r = lookup(s.slice(0, -1));
      if (r != null) return r + s.charAt(s.length - 1);
    }
    return byComma(s);
  }
  /* sentence by sentence: a message is often put together from several */
  function bySentence(s) {
    var parts = [], start = 0, i = 0, n = s.length;
    while (i < n) {
      var c = s.charAt(i), cut = -1, len = 0;
      if (c === '\n') { cut = i; len = 1; }
      else if (c === '<' && s.substr(i, 4) === '<br>') { cut = i; len = 4; }
      else if ((c === '.' || c === '!' || c === '?' || c === '\u2026') && s.charAt(i + 1) === ' ') { cut = i + 1; len = 1; }
      if (cut >= 0) { parts.push(s.substring(start, cut), s.substr(cut, len)); start = i = cut + len; }
      else i++;
    }
    if (!parts.length) return null;
    parts.push(s.substring(start));
    /* parts: sentence, what stands between, sentence, ... An entry may be several sentences long:
       the longest run of sentences that is an entry wins */
    var out = '', hit = false, last = parts.length - 1, p = 0;
    while (p <= last) {
      var found = false;
      if (/[A-Za-z]{2}/.test(parts[p])) {
        for (var q = last; q >= p && !found; q -= 2) {
          if (p === 0 && q === last) continue; /* the whole text was looked up before */
          var piece = q === p ? parts[p] : parts.slice(p, q + 1).join('');
          if (!balanced(piece)) continue;
          var r = single(piece);
          if (r != null) { out += r; hit = found = true; p = q + 1; }
        }
      }
      if (!found) out += parts[p++];
      if (p <= last) out += parts[p++];
    }
    return hit ? out : null;
  }
  function translate(s) {
    var r = single(s);
    if (r != null) return r;
    var m = /^<(b|i|em|strong|u)>([\s\S]+)<\/\1>$/.exec(s); /* bold as a whole: looked up without the tags */
    if (m && m[2].indexOf('<' + m[1] + '>') < 0 && m[2].indexOf('</' + m[1] + '>') < 0) {
      r = translate(m[2]);
      return r == null ? null : '<' + m[1] + '>' + r + '</' + m[1] + '>';
    }
    return bySentence(s);
  }
  api.translate = function (s) { return T ? translate(s) : null; };

  /* ---------- the page ---------- */
  var SIMPLE = { B: 1, I: 1, EM: 1, STRONG: 1, U: 1, BR: 1, KBD: 1 };
  var SKIP = { SCRIPT: 1, STYLE: 1, SVG: 1, PRE: 1, TEXTAREA: 1, CODE: 1 };
  /* what the user named (games, folders, songs, words): never looked up. OWN: the whole element; OWN_TEXT: its
     own text, what is inside its buttons and labels is looked up; ROW: a <span> without a class right inside
     one; SIDE: the small label of a choice, a folder of the USB drive when it has a title; TITLE_ID: the value
     of an <option> that stands for a game or an app */
  var OWN = /(^|\s)(name|pn|was|ph)(\s|$)/;
  var OWN_TEXT = /(^|\s)(wchip|pickc)(\s|$)/;
  var ROW = /(^|\s)trow(\s|$)/;
  var SIDE = /(^|\s)other(\s|$)/;
  var TITLE_ID = /^[A-Z]{4}[0-9]{5}$/;
  var ATTRS = ['title', 'aria-label', 'placeholder', 'alt'];
  var DONE = {}; /* texts this block wrote, or looked up without a result */
  var first = true; /* the page as it was written, before it has loaded anything from the console */
  var WS = /[ \t\r\n\f]+/g;

  function letters(s) { return /[A-Za-z]{2}/.test(s); }
  function mark(s) { DONE['$' + s] = 1; }
  function marked(s) { return DONE['$' + s] === 1; }
  function split(s) {
    var m = /^([ \u00a0\t\r\n]*)([\s\S]*?)([ \u00a0\t\r\n]*)$/.exec(s);
    return { lead: m[1], core: m[2], tail: m[3] };
  }
  function miss(s) {
    if (api.missCount < 400 && !api.misses[s]) { api.misses[s] = 1; api.missCount++; }
  }
  function simple(el) { return SIMPLE[el.tagName.toUpperCase()] === 1 && el.attributes.length === 0; }
  function cls(el) { return el && typeof el.className === 'string' ? el.className : ''; }
  function skipped(el) {
    var tag = el.tagName.toUpperCase();
    return SKIP[tag] === 1 || OWN.test(cls(el)) || (tag === 'SPAN' && !cls(el) && ROW.test(cls(el.parentNode))) ||
      (SIDE.test(cls(el)) && el.getAttribute('title') != null) ||
      (tag === 'OPTION' && TITLE_ID.test(el.getAttribute('value') || '')) ||
      (!first && el.id === 'title'); /* the folder page's heading: "Folder" as written, then the folder's name */
  }
  function inSkipped(el) {
    for (var e = el; e && e.nodeType === 1; e = e.parentNode) if (skipped(e)) return true;
    return false;
  }
  /* 0: other tags inside, 1: text only, 2: text with plain <b>, <i>, <br> ... in it */
  function kindOf(el) {
    var all = el.getElementsByTagName('*');
    for (var i = 0; i < all.length; i++) if (!simple(all[i])) return 0;
    return all.length ? 2 : 1;
  }
  function ser(el) {
    var out = '';
    for (var c = el.firstChild; c; c = c.nextSibling) {
      if (c.nodeType === 3) out += c.data.replace(WS, ' ');
      else if (c.nodeType === 1) {
        var tag = c.tagName.toLowerCase();
        out += tag === 'br' ? '<br>' : '<' + tag + '>' + ser(c) + '</' + tag + '>';
      }
    }
    return out;
  }
  function build(el, s) {
    while (el.firstChild) el.removeChild(el.firstChild);
    var re = /<(\/?)(b|i|em|strong|u|kbd)>|<br>/g, at = 0, cur = el, m;
    while ((m = re.exec(s))) {
      if (m.index > at) cur.appendChild(document.createTextNode(s.substring(at, m.index)));
      at = re.lastIndex;
      if (m[0] === '<br>') cur.appendChild(document.createElement('br'));
      else if (!m[1]) cur = cur.appendChild(document.createElement(m[2]));
      else if (cur !== el) cur = cur.parentNode;
    }
    if (at < s.length) cur.appendChild(document.createTextNode(s.substring(at)));
  }
  function doText(node) {
    var raw = node.data;
    if (!raw || marked(raw)) return;
    if (lang === 'fr' && raw.charAt(0) === ':' && node.previousSibling && node.previousSibling.nodeType === 1) {
      raw = '\u00a0' + raw; /* French: a no-break space before the colon that the page puts after a label */
      mark(raw);
      node.data = raw;
      return;
    }
    var t = split(raw.replace(WS, ' '));
    if (!t.core || !letters(t.core)) return;
    var r = single(t.core);
    if (r == null && raw.indexOf('\n') >= 0) { /* line breaks that are shown (the pop-up near the bottom) */
      var lines = raw.split('\n'), hit = false;
      for (var i = 0; i < lines.length; i++) {
        var l = split(lines[i].replace(WS, ' '));
        var lr = l.core && letters(l.core) ? translate(l.core) : null;
        if (lr != null) { lines[i] = l.lead + lr + l.tail; hit = true; }
      }
      if (hit) { r = lines.join('\n'); mark(r); node.data = r; return; }
    }
    if (r == null) r = bySentence(t.core);
    if (r == null) { miss(t.core); mark(raw); return; }
    r = t.lead + r + t.tail;
    mark(r);
    node.data = r;
  }
  function doBlock(el) {
    var s = ser(el);
    if (marked(s)) return;
    var t = split(s);
    if (!letters(t.core.replace(/<[^>]*>/g, ''))) return;
    var r = translate(t.core);
    if (r == null) { /* the texts next to the bold parts, one by one */
      miss(t.core);
      for (var c = el.firstChild; c; c = c.nextSibling) if (c.nodeType === 3) doText(c);
      mark(ser(el));
      return;
    }
    build(el, t.lead + r + t.tail);
    mark(ser(el));
  }
  function doAttrs(el) {
    for (var i = 0; i < ATTRS.length; i++) {
      var v = el.getAttribute(ATTRS[i]);
      if (!v || marked(v) || !letters(v)) continue;
      var t = split(v.replace(WS, ' ')), r = translate(t.core);
      if (r == null) { mark(v); continue; }
      mark(r);
      el.setAttribute(ATTRS[i], r);
    }
  }
  function walk(el) {
    if (skipped(el)) return;
    doAttrs(el);
    if (!el.firstChild) return;
    var kind = kindOf(el), own = OWN_TEXT.test(cls(el));
    if (kind === 2 && !own) { doBlock(el); return; }
    for (var c = el.firstChild, next; c; c = next) {
      next = c.nextSibling;
      if (c.nodeType === 3) { if (!own) doText(c); }
      else if (c.nodeType !== 1) continue;
      else if (!simple(c)) walk(c);
      else if (kindOf(c) !== 1 || !c.firstChild || c.firstChild.nextSibling) continue;
      else if (first) doText(c.firstChild);
      else lone(c);
    }
  }
  /* later a bold text standing alone is a name the user gave: looked up only when an entry is written with the
     tags around it ("<b>Welcome</b>": the name of a tile that the program gives) */
  function lone(el) {
    var tag = el.tagName.toLowerCase(), node = el.firstChild, key = '<' + tag + '>' + node.data + '</' + tag + '>';
    if (marked(node.data)) return; /* written by this block before */
    var r = Object.prototype.hasOwnProperty.call(EXACT, key) ? T[EXACT[key]] : null;
    if (r == null) { api.kept[node.data] = 1; return; }
    r = r.replace(/^<[a-z]+>|<\/[a-z]+>$/g, '');
    mark(r);
    node.data = r;
  }
  function start(el) {
    if (!el || el.nodeType !== 1 || !document.documentElement.contains(el)) return;
    while (simple(el) && el.parentNode && el.parentNode.nodeType === 1) el = el.parentNode;
    if (!inSkipped(el)) walk(el);
  }
  function title() {
    var t = document.title, r = t && !marked(t) ? lookup(t) : null;
    if (r != null) { mark(r); document.title = r; }
  }

  /* ---------- the language switch (the menu only) ---------- */
  function picker() {
    var after = document.getElementById('themeBtn');
    if (!PICKER || !after || document.getElementById('hsmLang')) return;
    var sel = document.createElement('select');
    sel.id = 'hsmLang';
    sel.className = 'hsm-lang';
    sel.setAttribute('aria-label', 'Language');
    /* next to the light/dark button; on a narrow screen (a phone) in a row of its own below it, so that the
       head of the page keeps the room it had */
    var css = document.createElement('style');
    css.textContent = '.hsm-lang{margin-left:8px;min-height:36px;max-width:150px;padding:4px 8px;border-radius:10px;' +
      'border:1px solid var(--line);background:var(--surface);color:var(--text);font:inherit;font-size:.85em}' +
      '.hsm-break{display:none}' +
      '@media (max-width:760px){header{flex-wrap:wrap}header h1{flex:1 1 0;min-width:0}' +
      'header .hsm-break{display:block;flex-basis:100%;height:0}header .hsm-lang{margin:6px 0 0 auto}}';
    (document.head || document.documentElement).appendChild(css);
    var gap = document.createElement('span');
    gap.className = 'hsm-break';
    var auto = document.createElement('option');
    auto.value = '';
    auto.textContent = 'Auto (' + NAMES[hint || detected()] + ')';
    sel.appendChild(auto);
    for (var i = 0; i < ORDER.length; i++) {
      if (!known(ORDER[i])) continue;
      var o = document.createElement('option');
      o.value = ORDER[i];
      o.textContent = NAMES[ORDER[i]];
      sel.appendChild(o);
    }
    sel.value = chosen;
    sel.onchange = function () {
      try {
        if (sel.value) localStorage.setItem(STORE, sel.value); else localStorage.removeItem(STORE);
        if (sel.value) sessionStorage.removeItem(STORE);
      } catch (e) {}
      location.reload();
    };
    mark('Auto (' + NAMES[hint || detected()] + ')');
    for (var n in NAMES) if (Object.prototype.hasOwnProperty.call(NAMES, n)) mark(NAMES[n]);
    after.parentNode.insertBefore(sel, after.nextSibling);
    after.parentNode.insertBefore(gap, sel);
  }

  picker();
  /* one line in the program's log (Troubleshooting & More > Copy log): the language, and where it comes from */
  if (PICKER) {
    try {
      var says = navigator.languages && navigator.languages.length ? navigator.languages.join(',') : navigator.language;
      var x = new XMLHttpRequest();
      x.open('POST', '/api/clientlog?msg=' + encodeURIComponent('language ' + lang + (chosen ? ', chosen in the menu'
        : hint ? ', asked for by the link' : ', automatic') + ' (the browser says ' + String(says).slice(0, 60) + ')'), true);
      x.send('');
    } catch (e) {}
  }
  if (!T) return;
  compile();
  walk(document.body || document.documentElement);
  first = false;
  title();
  if (window.MutationObserver) {
    new MutationObserver(function (list) {
      var todo = [], i;
      for (i = 0; i < list.length; i++) {
        var m = list[i], el = m.type === 'characterData' ? m.target.parentNode : m.target;
        if (!el || el.nodeType !== 1) continue;
        if (m.type === 'attributes') { if (!inSkipped(el)) doAttrs(el); continue; }
        if (el.tagName === 'TITLE') continue; /* by now the name of a folder */
        if (todo.indexOf(el) < 0) todo.push(el);
      }
      for (i = 0; i < todo.length; i++) start(todo[i]);
    }).observe(document.documentElement, {
      subtree: true, childList: true, characterData: true, attributes: true, attributeFilter: ATTRS
    });
  }
  document.addEventListener('DOMContentLoaded', function () { walk(document.body); });
})();
