/* Collects every text the editor shows, for tools/build_catalog.py.

   1. python -I tools/harvest_collector.py lang/_harvest_raw.json        (leave it running)
   2. python -I app/server.py, open http://127.0.0.1:4444/ in a browser tab you keep in front
   3. in the page's console: localStorage.setItem('ztI18nCollect', '1'); location.reload()
   4. paste this file into the console and wait for "done"
   5. python -I -X utf8 tools/build_catalog.py

   (Keep the tab visible: a hidden tab slows its timers and the crawl takes much longer.) */
(async () => {
  const sleep = ms => new Promise(r => setTimeout(r, ms));
  const tabs = () => [...document.querySelectorAll('nav#tabs button.tab')];
  const adv = document.getElementById('advSwitch');
  if (adv && !adv.checked) { adv.click(); await sleep(400); }

  // every tab, all <details> open
  for (let i = 0; i < tabs().length; i++) {
    tabs()[i].click(); await sleep(450);
    document.querySelectorAll('details').forEach(d => d.open = true);
    await sleep(120);
  }

  // Info: its sub-tabs; the Theme list
  tabs()[tabs().length - 1].click(); await sleep(500);
  for (const name of ['Code', 'About', 'Logs']) {
    const b = [...document.querySelectorAll('#tabhead button')].find(x => x.innerText.trim() === name);
    if (b) { b.click(); await sleep(450); }
  }
  const themes = document.getElementById('btnThemes');
  if (themes) { themes.click(); await sleep(400); themes.click(); await sleep(150); }

  // Screen tab: the options of every element
  tabs()[0].click(); await sleep(700);
  const chips = () => [...document.querySelectorAll('.vpanel .list button')];
  const total = chips().length;
  for (let i = 0; i < total; i++) {
    if (!chips()[i]) { const back = document.querySelector('.vpanel .back'); if (back) { back.click(); await sleep(200); } }
    const c = chips()[i]; if (!c) continue;
    c.click(); await sleep(250);
    document.querySelectorAll('.vpanel details').forEach(d => d.open = true);
    const back = document.querySelector('.vpanel .back'); if (back) { back.click(); await sleep(180); }
  }

  const d = ZT_I18N.dump();
  await fetch('http://127.0.0.1:4455/dump', {
    method: 'POST', mode: 'no-cors', headers: { 'Content-Type': 'text/plain' },
    body: JSON.stringify({ seen: d.seen, missing: d.missing, lang: ZT_I18N.lang(), at: new Date().toISOString() })
  });
  console.log('done: ' + d.seen.length + ' texts sent');
})();
