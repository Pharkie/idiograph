// Area 458's driver: the app's own page in headless Chrome at 1280 by 800, on the demo with long statements, the status bar's
// Text button taken through Full and Short, the count of card outlines that meet and of statements cut short printed for each
// state as one JSON line. Run by tests/areas/a458_text_ways.py: node a458_text_ways.mjs <server address> (cardtext, 13 December 2026).
import { launch } from '../../packaging/motion/chrome.mjs';
import { guards } from './guard.mjs';

const url = process.argv[2];
const LONG = ' and I kept turning it over for weeks afterwards, in the kitchen, on the walk, in the car, long after the dog had stopped caring about it at all';
const OVER = `(() => {
  const els = [...document.querySelectorAll('#th-world .th-card')].filter((e) => getComputedStyle(e).display !== 'none');
  const bs = els.map((e) => ({ k: e.dataset.key, r: e.getBoundingClientRect() }));
  let n = 0;
  for (let i = 0; i < bs.length; i++) for (let j = i + 1; j < bs.length; j++) {
    const a = bs[i].r, c = bs[j].r;
    if (Math.min(a.right, c.right) - Math.max(a.left, c.left) > 1 && Math.min(a.bottom, c.bottom) - Math.max(a.top, c.top) > 1) n++;
  }
  const texts = els.map((e) => e.querySelector('.th-text')).filter(Boolean);
  const cut = texts.filter((t) => t.scrollHeight > t.clientHeight + 1).length;
  const tall = Math.max(...els.map((e) => e.getBoundingClientRect().height));
  return { cards: bs.length, over: n, cut, tall: Math.round(tall), way: thTextWay(), full: document.getElementById('th-stage').classList.contains('th-text-full') };
})()`;

const out = {};
// every wait names the step it is in, and a step that takes over 45 s, or the whole run over 150 s, ends it at once saying where
// (tests/areas/guard.mjs, which also ends node when the run is done)
const G = guards(out, { each: 45000 });
const b = await G.within(launch(), 'launching Chrome').catch((e) => G.hang(e.message));
try {
  const p = G.guarded(await G.within(b.newPage({ width: 1280, height: 800 }), 'opening a page'));
  await p.goto(url);
  await p.wait(1800);
  await p.evaluate(() => [...document.querySelectorAll('a,button,[role=button]')].filter((e) => /^PETs/.test(e.textContent.trim()))[0].click());
  await p.wait(2200);
  const rep = async (name, ms = 1200) => { await p.wait(ms); out[name] = await p.evaluate(OVER); };
  out.fresh = await p.evaluate(() => ({ way: thTextWay(), config: TH.config ? TH.config.card_text_short : null }));
  await p.evaluate(async (L) => { for (const k of Object.keys(TH.v.cards).filter((k, i) => i % 3 === 0)) await thStatementWrite(k, TH.v.cards[k].text, TH.v.cards[k].text + L, false); }, LONG);
  await p.evaluate(() => thMakeBoard('new')); await p.wait(1500);
  await p.evaluate(() => thSideAll()); await rep('full: put all', 1200);
  // the button, just left of Quotes, both showing, and its tooltip naming the way
  out.bar = await p.evaluate(() => {
    const t = document.getElementById('th-text-btn'), q = document.getElementById('th-quotes-btn');
    const a = t.getBoundingClientRect(), c = q.getBoundingClientRect();
    return { next: t.nextElementSibling === q, left: a.right <= c.left + 1, shown: a.width > 0 && c.width > 0, title: t.title, mark: t.dataset.text };
  });
  const click = () => p.evaluate(() => document.getElementById('th-text-btn').click());
  await click(); await rep('short: a click');
  out.shortBar = await p.evaluate(() => ({ title: document.getElementById('th-text-btn').title, saved: TH.config.card_text_short }));
  await p.evaluate(() => thMakeBoard('new-canvas')); await rep('short: new board', 1500);
  await click(); await rep('full: a click');
  await p.evaluate(() => thMakeBoard('new-canvas')); await rep('full: new board', 1500);
  await p.evaluate(() => { thSelectAll(); thArrangeTool(); }); await rep('full: arrange');
  for (const [i, way] of ['short', 'full', 'off'].entries()) { await p.evaluate((w) => thQuotesSet(w), way); await rep(`full text, quotes ${way} (${i + 1})`, 1000); }
  await p.evaluate(() => thQuotesSet('off')); await p.wait(500);
  // the menu of the two, from a right click, the choice kept with the menu left open, Esc putting it away
  await p.evaluate(() => { const b = document.getElementById('th-text-btn'); const r = b.getBoundingClientRect();
    b.dispatchEvent(new MouseEvent('contextmenu', { bubbles: true, cancelable: true, clientX: r.left + 4, clientY: r.top + 4 })); });
  await p.wait(300);
  out.menu = await p.evaluate(() => { const m = document.getElementById('th-tmenu'); return { open: !m.hidden, rows: [...m.querySelectorAll('[data-cway]')].map((e) => e.textContent.trim()), on: m.querySelector('.on') && m.querySelector('.on').dataset.cway }; });
  await p.evaluate(() => document.querySelector('#th-tmenu [data-cway="short"]').click()); await rep('short: from the menu', 1200);
  out.menuAfter = await p.evaluate(() => { const m = document.getElementById('th-tmenu'); return { open: !m.hidden, on: m.querySelector('.on') && m.querySelector('.on').dataset.cway }; });
  await p.evaluate(() => document.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true, cancelable: true })));
  await p.wait(300);
  out.menuShut = await p.evaluate(() => document.getElementById('th-tmenu').hidden);
  out.errors = p.errors.slice(0, 3);
} catch (e) {
  await G.hang(e.message);
}
await G.finish(b);
