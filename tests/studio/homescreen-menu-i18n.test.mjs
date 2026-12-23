// The languages of Home Screen Manager's menu (build/homescreen_i18n/): the block that translates what the page
// shows, run here on a small stand-in for a browser page. node --test tests/studio
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { dirname, join } from 'node:path';
import vm from 'node:vm';

const dir = join(dirname(fileURLToPath(import.meta.url)), '..', '..', 'build', 'homescreen_i18n');
const LANGS = ['de', 'es', 'fr', 'it'];
const RUNTIME = readFileSync(join(dir, 'runtime.js'), 'utf8');
const TABLES = Object.fromEntries(LANGS.map(c => [c, JSON.parse(readFileSync(join(dir, c + '.json'), 'utf8'))]));
const KEYS = Object.keys(TABLES.de);
const FOLDER = JSON.parse(readFileSync(join(dir, 'folder.json'), 'utf8'));
const dataFor = keys => ({ k: keys, t: Object.fromEntries(LANGS.map(c => [c, keys.map(k => TABLES[c][k])])) });

// ---- a page: just what the block uses of one
class Text {
  constructor(data) { this.nodeType = 3; this.data = data; this.parentNode = null; }
  get nextSibling() { return sibling(this); }
  get previousSibling() { return sibling(this, -1); }
}
function sibling(n, step = 1) { const p = n.parentNode; return p ? p.childNodes[p.childNodes.indexOf(n) + step] || null : null; }
class El {
  constructor(tag, attrs = {}) {
    this.nodeType = 1; this.tagName = tag.toUpperCase(); this.attrs = { ...attrs }; this.childNodes = [];
    this.parentNode = null; this.style = {}; this.value = '';
  }
  get id() { return this.attrs.id || ''; }
  set id(v) { this.attrs.id = v; }
  get className() { return this.attrs.class || ''; }
  set className(v) { this.attrs.class = v; }
  get attributes() { return Object.keys(this.attrs); }
  getAttribute(n) { return n in this.attrs ? this.attrs[n] : null; }
  setAttribute(n, v) { this.attrs[n] = String(v); }
  get firstChild() { return this.childNodes[0] || null; }
  get nextSibling() { return sibling(this); }
  get options() { return this.childNodes.filter(c => c.nodeType === 1); }
  appendChild(c) { return this.insertBefore(c, null); }
  removeChild(c) { this.childNodes.splice(this.childNodes.indexOf(c), 1); c.parentNode = null; return c; }
  insertBefore(c, ref) {
    if (c.parentNode) c.parentNode.removeChild(c);
    c.parentNode = this;
    this.childNodes.splice(ref ? this.childNodes.indexOf(ref) : this.childNodes.length, 0, c);
    return c;
  }
  getElementsByTagName() {
    const out = [];
    (function down(e) { for (const c of e.childNodes) if (c.nodeType === 1) { out.push(c); down(c); } })(this);
    return out;
  }
  contains(n) { for (let e = n; e; e = e.parentNode) if (e === this) return true; return false; }
  find(id) { return this.getElementsByTagName().find(e => e.id === id) || null; }
  get textContent() { return this.childNodes.map(c => c.nodeType === 3 ? c.data : c.textContent).join(''); }
  set textContent(v) { this.childNodes = []; this.appendChild(new Text(String(v))); }
  get html() {
    return this.childNodes.map(c => {
      if (c.nodeType === 3) return c.data;
      const tag = c.tagName.toLowerCase(), open = `<${tag}${c.attributes.map(a => ` ${a}="${c.attrs[a]}"`).join('')}>`;
      return VOID.test(tag) ? open : `${open}${c.html}</${tag}>`;
    }).join('');
  }
  set html(source) { this.childNodes = []; parse(source, this); }
}
const VOID = /^(br|input|img)$/i;
function parse(source, into) {
  const re = /<(\/?)([a-z0-9]+)((?:\s+[a-z-]+="[^"]*")*)\s*>|([^<]+)/gi;
  let cur = into, m;
  while ((m = re.exec(source))) {
    if (m[4] !== undefined) cur.appendChild(new Text(m[4]));
    else if (m[1]) cur = cur.parentNode;
    else {
      const attrs = {};
      for (const a of m[3].matchAll(/([a-z-]+)="([^"]*)"/gi)) attrs[a[1]] = a[2];
      const el = cur.appendChild(new El(m[2], attrs));
      if (!VOID.test(m[2])) cur = el;
    }
  }
  return into;
}

// the block in a page; body: the page as written (the block runs at its end)
function page(body, { lang = 'de', search = '', stored = null, kept = null, picker = false, keys = KEYS, observer = true, title = 'Home Screen Manager' } = {}) {
  const root = new El('html', { lang: 'en' });
  const bodyEl = root.appendChild(new El('body'));
  bodyEl.html = body;
  const store = start => {
    const data = { ...start };
    return { data, getItem: k => k in data ? data[k] : null, setItem: (k, v) => { data[k] = String(v); }, removeItem: k => { delete data[k]; } };
  };
  const posted = [];
  class Observer { constructor(cb) { win.changed = list => cb(list); } observe() {} }
  class Request { open(method, url) { posted.push(method + ' ' + decodeURIComponent(url)); } send() {} }
  const win = {
    localStorage: store(stored ? { hsm_lang: stored } : {}), sessionStorage: store(kept ? { hsm_lang: kept } : {}),
    navigator: { languages: Array.isArray(lang) ? lang : [lang] },
    location: { search, reload() { win.reloaded = (win.reloaded || 0) + 1; } },
    document: {
      documentElement: root, body: bodyEl, title, getElementById: id => root.find(id),
      createElement: tag => new El(tag), createTextNode: data => new Text(data), addEventListener() {},
    },
    XMLHttpRequest: Request,
  };
  if (observer) win.MutationObserver = Observer;
  Object.defineProperty(root, 'lang', { get() { return root.attrs.lang; }, set(v) { root.attrs.lang = v; } });
  win.window = win;
  vm.runInNewContext(RUNTIME.replace('/*HSM_I18N_DATA*/{ k: [], t: {} }', JSON.stringify(dataFor(keys)))
    .replace('/*HSM_I18N_PICKER*/false', String(picker)), win);
  const api = win.hsmI18n;
  return {
    win, root, body: bodyEl, api, posted, tr: s => api.translate(s),
    // the page changed something inside el: what a browser would tell the block
    set(el, source) { el.html = source; win.changed([{ type: 'childList', target: el }]); return el.html; },
  };
}

test('the block is put into the page with its two marks, and names no language the tables lack', () => {
  assert.equal(RUNTIME.split('/*HSM_I18N_DATA*/{ k: [], t: {} }').length, 2);
  assert.equal(RUNTIME.split('/*HSM_I18N_PICKER*/false').length, 2);
  assert.ok(!/<\/script/i.test(RUNTIME) && !RUNTIME.includes('<!--'));
  const code = RUNTIME.replace(/\/\*[\s\S]*?\*\//g, '');
  assert.ok(!/=>|\blet\b|\bconst\b|`|\(\?<[=!]/.test(code), 'written for the PS5 browser: no arrow functions, let, const, template strings');
  for (const code of LANGS) assert.match(RUNTIME, new RegExp(`\\b${code}: '`));
  assert.ok(KEYS.length > 800);
});

test('the language: chosen in the menu, else asked for by the link, else the browser, else English', () => {
  assert.equal(page('', { lang: 'fr' }).api.lang, 'fr');
  assert.equal(page('', { lang: 'de-CH' }).api.lang, 'de');
  assert.equal(page('', { lang: ['pt-BR', 'it-IT', 'de'] }).api.lang, 'it');        // the first one the menu has
  assert.equal(page('', { lang: 'ja' }).api.lang, 'en');
  assert.equal(page('', { lang: 'fr', search: '?lang=es' }).api.lang, 'es');
  assert.equal(page('', { lang: 'fr', search: '?a=1&lang=IT&b=2' }).api.lang, 'it');
  assert.equal(page('', { lang: 'fr', search: '?lang=xx' }).api.lang, 'fr');        // not a language of the menu
  assert.equal(page('', { lang: 'fr', search: '?lang=deu' }).api.lang, 'fr');
  assert.equal(page('', { lang: 'fr', search: '?lang=es', stored: 'it' }).api.lang, 'it');
  assert.equal(page('', { lang: 'fr', stored: 'en' }).api.lang, 'en');
  assert.equal(page('', { lang: 'fr', stored: 'xx' }).api.lang, 'fr');
  // the link's wish holds for the tab: the next page of it (a folder) needs no ?lang=
  const p = page('', { lang: 'fr', search: '?lang=de' });
  assert.equal(p.win.sessionStorage.data.hsm_lang, 'de');
  assert.equal(page('', { lang: 'fr', kept: 'de' }).api.lang, 'de');
  assert.equal(p.root.attrs.lang, 'de');
  assert.equal(page('<p>Cancel</p>', { lang: 'en' }).body.html, '<p>Cancel</p>');
});

test('every entry of every language is found again, with its numbers and names in place', () => {
  for (const code of LANGS) {
    const p = page('', { lang: code });
    for (const key of KEYS) {
      const vals = {};
      const en = key.replace(/\{(\d)(?::([tn]))?\}/g, (w, n, kind) => (vals[n] = kind === 'n' ? String(20 + +n) : 'Zq' + n));
      const want = TABLES[code][key].replace(/\{(\d)\}/g, (w, n) => vals[n]);
      assert.equal(p.tr(en), want, `${code}: ${key}`);
    }
  }
});

test('texts the page puts together are translated piece by piece', () => {
  const p = page('');
  const de = TABLES.de;
  assert.equal(p.tr('Done: 3 folders removed, 2 tiles shown again, home screen order cleared.'),
    'Fertig: 3 Ordner entfernt, 2 Kacheln wieder eingeblendet, Reihenfolge des Startbildschirms gelöscht.');
  assert.equal(p.tr('Saved. The home screen refreshes now.'), de['Saved.'] + ' ' + de['The home screen refreshes now.']);
  // an entry of two sentences inside a longer text
  assert.equal(p.tr("Couldn't save the folder: The list is full. Take a picture out of it first."),
    de["Couldn't save the folder: {0:t}"].replace('{0}', de['The list is full. Take a picture out of it first.']));
  assert.equal(p.tr('Saved. The list is full. Take a picture out of it first. Nothing is deleted.'),
    [de['Saved.'], de['The list is full. Take a picture out of it first.'], de['Nothing is deleted.']].join(' '));
  assert.equal(p.tr('Putting the original names back… 3 of 12 · 12 s'), de['Putting the original names back…'] + ' 3 von 12 · 12 s');
  assert.equal(p.tr('Applying the background… 1 min 5 s · 3 of 12'), de['Applying the background…'] + ' 1 min 5 s · 3 von 12');
  assert.equal(p.tr('Importing… 12 s · folder 1 of 3'), de['Importing…'] + ' 12 s · Ordner 1 von 3');
  assert.equal(p.tr('Creating folder… 5 s. This can take about 90 seconds depending on your firmware'),
    de['Creating folder…'] + ' 5 s. ' + de['This can take about 90 seconds depending on your firmware']);
  assert.equal(p.tr('2 folders: Sport (3 games), RPG (1 game, 2 not installed)<br>1 hidden tile<br>your settings'),
    '2 Ordner: Sport (3 Spiele), RPG (1 Spiel, 2 nicht installiert)<br>1 ausgeblendete Kachel<br>deine Einstellungen');
  assert.equal(p.tr('Opens as <b>Trophies</b>.'), 'Öffnet als <b>Trophäen</b>.');
  assert.equal(p.tr('<b>The console\'s own fonts are back.</b>'), '<b>' + de["The console's own fonts are back."] + '</b>');
  // a number is a number: "3 folders removed, 2" is not the count of anything
  assert.equal(p.tr('x tiles shown again'), null);
  assert.equal(p.tr('3 folders removed, 2 tiles shown again'), '3 Ordner entfernt, 2 Kacheln wieder eingeblendet');
  // what nobody translated stays as it is, and a half-known list is left alone
  assert.equal(p.tr('A text nobody has translated'), null);
  assert.equal(p.tr('3 folders removed, something else'), null);
  assert.equal(p.tr('Saved. A text nobody has translated.'), de['Saved.'] + ' A text nobody has translated.');
});

const HINT = 'Your games, apps and folders, grouped by the tab they sit on. Press <b>Edit</b> on any one to rename it, ' +
  'change its picture or background, or move it to the other tab. <b>Create a New Folder</b> groups games under one tile.';

test('the page as written: texts, bold parts and the attributes that are shown', () => {
  const p = page('<h1>Home Screen Manager</h1><div class="hint">' + HINT + '</div>' +
    '<input placeholder="Search by name or title ID" value="Cancel"><button title="Move earlier" aria-label="Move earlier">▲</button>' +
    '<label><b>Volume</b><input id="v"></label><script>var a = "Cancel";</script><pre>Cancel</pre>');
  const de = TABLES.de;
  assert.ok(p.body.html.includes('<div class="hint">' + de[HINT] + '</div>'));
  assert.ok(p.body.html.includes(`placeholder="${de['Search by name or title ID']}" value="Cancel"`));
  assert.ok(p.body.html.includes(`title="${de['Move earlier']}" aria-label="${de['Move earlier']}"`));
  assert.ok(p.body.html.includes('<b>' + de.Volume + '</b>'));          // a label of the page itself
  assert.ok(p.body.html.includes('<script>var a = "Cancel";</script><pre>Cancel</pre>'));
  assert.equal(p.root.attrs.lang, 'de');
});

test('what the page shows later is translated when it appears, once', () => {
  const p = page('<div id="list"></div><div id="toast"></div><div id="msg"></div>');
  const de = TABLES.de;
  const list = p.root.find('list');
  p.set(list, '<button class="ghost">Edit</button><span class="badge">Hidden by the system</span>');
  assert.equal(list.html, `<button class="ghost">${de.Edit}</button><span class="badge">${de['Hidden by the system']}</span>`);
  const before = list.html;
  p.win.changed([{ type: 'childList', target: list }]);                 // told again (its own change): nothing moves
  assert.equal(list.html, before);
  // the pop-up keeps its line break
  const toast = p.root.find('toast');
  toast.textContent = 'Your folder has been successfully created.\nPlease check the PS5 home screen to see the result.';
  p.win.changed([{ type: 'childList', target: toast }]);
  assert.equal(toast.textContent, de['Your folder has been successfully created.'] + '\n' + de['Please check the PS5 home screen to see the result.']);
  // a text next to an element with a class: the text node alone
  const msg = p.root.find('msg');
  p.set(msg, '<span class="spin"></span>\u00a0 Importing… 12 s · folder 1 of 3');
  assert.equal(msg.html, '<span class="spin"></span>\u00a0 ' + de['Importing…'] + ' 12 s · Ordner 1 von 3');
  // a changed text node, and a changed attribute
  msg.childNodes[1].data = 'Saved.';
  p.win.changed([{ type: 'characterData', target: msg.childNodes[1] }]);
  assert.equal(msg.childNodes[1].data, de['Saved.']);
  list.firstChild.setAttribute('title', 'Move later');
  p.win.changed([{ type: 'attributes', target: list.firstChild }]);
  assert.equal(list.firstChild.getAttribute('title'), de['Move later']);
  assert.deepEqual(Object.keys(p.api.misses), []);
});

test('names the user gave are never looked up, whatever they are called', () => {
  // "Folders", "Open", "Name" and "Media Gallery" are entries: as the name of a game they must stay
  const p = page('<div id="list"></div><h1 id="title">Folder</h1>', { keys: KEYS });
  const de = TABLES.de;
  const list = p.root.find('list');
  assert.equal(p.root.find('title').html, de.Folder);                  // the page as written
  for (const [source, same] of [
    ['<div class="name">Folders</div>', true],
    ['<span class="pn">Open</span>', true],
    ['<span class="was">Name</span>', true],
    ['<span class="ph">Hidden</span>', true],
    ['<label class="trow"><input type="checkbox"><span>Media Gallery</span> <span class="badge">games</span></label>', false],
    ['<div class="trow"><b>Folders</b><span class="was">Open</span><span class="badge">by hand</span></div>', false],
    ['<span class="wchip">Open<button aria-label="Remove">×</button></span>', false],
    ['<span class="other" title="Folders">Folders</span>', true],          // a folder of the USB drive
    ['<option value="NPXS40037">Media Gallery</option>', true],            // an app of the console, in a list to choose from
    ['<div class="row"><div class="txt"><b>Hidden</b><div class="hint">Choose a link first.</div></div></div>', false],
  ]) {
    const got = p.set(list, source);
    if (same) assert.equal(got, source);
    else assert.notEqual(got, source);
  }
  assert.equal(p.set(list, '<label class="trow"><input type="checkbox"><span>Media Gallery</span> <span class="badge">games</span></label>'),
    `<label class="trow"><input type="checkbox"><span>Media Gallery</span> <span class="badge">${de.games}</span></label>`);
  assert.equal(p.set(list, '<div class="trow"><b>Folders</b><span class="was">Open</span><span class="badge">by hand</span></div>'),
    `<div class="trow"><b>Folders</b><span class="was">Open</span><span class="badge">${de['by hand']}</span></div>`);
  assert.equal(p.set(list, '<span class="wchip">Open<button aria-label="Remove">×</button></span>'),
    `<span class="wchip">Open<button aria-label="${de.Remove}">×</button></span>`);
  assert.equal(p.set(list, '<div class="row"><div class="txt"><b>Hidden</b><div class="hint">Choose a link first.</div></div></div>'),
    `<div class="row"><div class="txt"><b>Hidden</b><div class="hint">${de['Choose a link first.']}</div></div></div>`);
  // a choice: the song's name stays, what stands next to it is translated
  assert.equal(p.set(list, '<button class="pickc sel"><span class="chk">✓</span> Open<span class="hint" style="margin-left:10px">3:21 · volume +2 dB · 2 channel stereo</span></button>'),
    '<button class="pickc sel"><span class="chk">✓</span> Open<span class="hint" style="margin-left:10px">3:21 · Lautstärke +2 dB · 2-Kanal-Stereo</span></button>');
  assert.equal(p.set(list, '<span class="other">changed</span><span class="other">Also in Sport, RPG</span>'),
    `<span class="other">${de.changed}</span><span class="other">${de['Also in {0}'].replace('{0}', 'Sport, RPG')}</span>`);
  assert.equal(p.set(list, '<option value="">Choose a link…</option><option value="3">Media Gallery</option><option value="PPSA01325">Open</option>'),
    `<option value="">${de['Choose a link…']}</option><option value="3">${de['Media Gallery']}</option><option value="PPSA01325">Open</option>`);
  // the tile the program itself names is the one exception, written with its tags in the tables
  assert.equal(p.set(list, '<div class="txt"><b>Welcome</b><div class="hint">Choose a link first.</div></div>'),
    `<div class="txt"><b>Willkommen</b><div class="hint">${de['Choose a link first.']}</div></div>`);
  // the folder page's heading and title: by now the name of a folder
  const title = p.root.find('title');
  p.set(title, 'Folder');
  assert.equal(title.html, 'Folder');
  p.win.document.title = 'Folder';
  p.win.changed([{ type: 'childList', target: Object.assign(new El('title'), { parentNode: p.root }) }]);
  assert.equal(p.win.document.title, 'Folder');
});

test('the title of the page as written is translated, a name is not', () => {
  assert.equal(page('', { keys: FOLDER, title: 'Folder' }).win.document.title, TABLES.de.Folder);
  assert.equal(page('', { title: 'Home Screen Manager' }).win.document.title, 'Home Screen Manager');
});

test('the menu gets the language switch, the folder page none', () => {
  const menu = '<header><button id="themeBtn">Light mode</button></header>';
  const p = page(menu, { lang: 'it', picker: true });
  const sel = p.root.find('hsmLang');
  // right after the light/dark button, with the mark where a narrow screen breaks the row, and its own styles
  assert.deepEqual(sel.parentNode.childNodes.map(c => c.id || c.className), ['themeBtn', 'hsm-break', 'hsmLang']);
  assert.equal(sel.className, 'hsm-lang');
  const css = p.root.getElementsByTagName().find(e => e.tagName === 'STYLE');
  assert.match(css.textContent, /^\.hsm-lang\{.*@media \(max-width:760px\)\{header\{flex-wrap:wrap\}/);
  assert.deepEqual(sel.options.map(o => `${o.value}=${o.textContent}`),
    ['=Auto (Italiano)', 'de=Deutsch', 'en=English', 'es=Español', 'fr=Français', 'it=Italiano']);
  assert.equal(sel.value, '');
  assert.equal(p.root.find('themeBtn').html, TABLES.it['Light mode']);
  assert.deepEqual(p.posted, ['POST /api/clientlog?msg=language it, automatic (the browser says it)']);
  // choosing one keeps it in this browser and loads the page again; "Auto" forgets it
  sel.value = 'fr';
  sel.onchange();
  assert.equal(p.win.localStorage.data.hsm_lang, 'fr');
  assert.equal(p.win.reloaded, 1);
  sel.value = '';
  sel.onchange();
  assert.ok(!('hsm_lang' in p.win.localStorage.data));
  const chosen = page(menu, { lang: 'it', stored: 'en', picker: true });
  assert.equal(chosen.root.find('hsmLang').value, 'en');                // English: the switch is there, nothing is translated
  assert.equal(chosen.root.find('themeBtn').html, 'Light mode');
  assert.deepEqual(chosen.posted, ['POST /api/clientlog?msg=language en, chosen in the menu (the browser says it)']);
  const folder = page(menu, { lang: 'it', keys: FOLDER });
  assert.equal(folder.root.find('hsmLang'), null);
  assert.equal(folder.root.getElementsByTagName().find(e => e.tagName === 'STYLE'), undefined);
  assert.deepEqual(folder.posted, []);
  // a browser without MutationObserver still gets the page as written
  assert.equal(page('<p>Cancel</p>', { observer: false }).body.html, `<p>${TABLES.de.Cancel}</p>`);
});

test('the folder page has every text it shows', () => {
  for (const code of LANGS) {
    const p = page('', { lang: code, keys: FOLDER });
    // the one label whose colon the page writes itself: French puts a no-break space before it
    const opt = '<button><span id="optName">Tiles per row</span>: <b id="optLbl">6</b></button>';
    assert.equal(page(opt, { lang: code, keys: FOLDER }).body.html,
      `<button><span id="optName">${TABLES[code]['Tiles per row']}</span>${code === 'fr' ? '\u00a0' : ''}: <b id="optLbl">6</b></button>`);
    for (const en of ['Folder', 'Sort by:', 'Most Recent', 'Name', 'View:', 'Icon', 'Compact', 'List', 'Tiles per row', 'Columns', 'All: 12',
      'Edit this folder in Home Screen Manager', 'Close it and start', 'Cancel', 'Folder not found.', 'Starting Astro Bot…',
      'This folder is empty. Add games to it in Home Screen Manager.', '<b>A</b> is running. Close it and start <b>B</b>?',
      "Anything you haven't saved in A will be lost.", 'Home Screen Manager is not running. Start it from Payload Manager, then open this folder again.']) {
      assert.notEqual(p.tr(en), null, `${code}: ${en}`);
    }
    // what the server answers to the folder page: its notes and errors, as the page shows them
    for (const en of ["That folder doesn't exist.", 'Switching to Astro Bot…', 'Menu will open', 'Insert the game disc first.',
      'The console couldn\'t start it. (error 0x80940031)', 'Database error: disk I/O error']) {
      assert.notEqual(p.tr(en), null, `${code}: ${en}`);
    }
  }
});

test('what the program answers to the menu is translated too: notes, errors and progress', () => {
  // these texts are in the C code of Home Screen Manager, not in its pages; the menu shows them as they come
  const p = page('', { lang: 'de' });
  assert.equal(p.tr('Background saved.'), 'Hintergrund gespeichert.');
  assert.equal(p.tr('Menu will open.'), 'Das Menü wird geöffnet.');                  // the menu adds the full stop
  assert.equal(p.tr('Folder created. Taken out of the list. '), 'Ordner erstellt. Aus der Liste genommen. ');
  assert.equal(p.tr("Couldn't save the folder: That folder doesn't exist."), 'Der Ordner ließ sich nicht speichern: Diesen Ordner gibt es nicht.');
  assert.equal(p.tr("The console can't find this app. It may have been uninstalled. (error 0x80940031)"),
    'Die Konsole findet diese App nicht. Vielleicht wurde sie deinstalliert. (Fehler 0x80940031)');
  assert.equal(p.tr('Give the folder a name (up to 32 characters).'), 'Gib dem Ordner einen Namen (bis zu 32 Zeichen).');
  assert.equal(p.tr('Done 100% · 1 min 5 s'), 'Fertig 100% · 1 min 5 s');
  for (const code of LANGS) {
    for (const en of ['Picture saved.', 'Name saved.', 'Original background back.', 'This tile is hidden. Show it first, then move it.',
      'Changes are waiting to be shown. Press Refresh Home Screen Manually first; the switch turns off by itself after that.',
      'You already have the maximum of 50 folders.', 'Out of memory', 'Out of memory.']) {
      assert.notEqual(page('', { lang: code }).tr(en), null, `${code}: ${en}`);
    }
  }
});
