// Area 455's driver: the app's own page in headless Chrome at 1280 by 800, on the demo with long statements, taken through
// every state a card's outline can change in, the count of card outlines that meet printed for each as one JSON line.
// Run by tests/areas/a455_cards_never_overlap.py: node a455_overlap_states.mjs <server address> (nooverlap, 12 December 2026).
import { launch } from '../../packaging/motion/chrome.mjs';
import { guards } from './guard.mjs';

const url = process.argv[2];
const LONG = ' and I kept turning it over for weeks afterwards, in the kitchen, on the walk, in the car, long after the dog had stopped caring about it at all';
// the pairs of card outlines on the canvas that meet by more than a pixel each way, the stack's cards under its top counted
const OVER = `(() => {
  const els = [...document.querySelectorAll('#th-world .th-card')].filter((e) => getComputedStyle(e).display !== 'none');
  const bs = els.map((e) => ({ k: e.dataset.key, r: e.getBoundingClientRect() }));
  let n = 0;
  const sample = [];
  for (let i = 0; i < bs.length; i++) for (let j = i + 1; j < bs.length; j++) {
    const a = bs[i].r, c = bs[j].r;
    if (Math.min(a.right, c.right) - Math.max(a.left, c.left) > 1 && Math.min(a.bottom, c.bottom) - Math.max(a.top, c.top) > 1) { n++; sample.push(bs[i].k + '/' + bs[j].k); }
  }
  return { cards: bs.length, over: n, sample: sample.slice(0, 4) };
})()`;

// the same for the places the file keeps, the room's view moves taken back, of the cards in no PET: what the page saves
const FILE = `(() => {
  const v = TH.v; const u = thUnshifted(v); const par = thParents(v);
  const ks = Object.keys(u.cards).filter((k) => thOnCanvas(v, k) && par[k] === undefined);
  let n = 0;
  for (let i = 0; i < ks.length; i++) for (let j = i + 1; j < ks.length; j++) {
    const a = u.cards[ks[i]], c = u.cards[ks[j]], sa = thBaseSize(ks[i]), sc = thBaseSize(ks[j]);
    if (Math.min(a.x + sa.w, c.x + sc.w) - Math.max(a.x, c.x) > 1 && Math.min(a.y + sa.h, c.y + sc.h) - Math.max(a.y, c.y) > 1) n++;
  }
  return { cards: ks.length, over: n, total: Object.keys(u.cards).length, canvas: Object.keys(u.cards).filter((k) => thOnCanvas(v, k)).length };
})()`;

const out = {};
// guarded as areas 457 and 458 are (tests/areas/guard.mjs): a stuck step names itself and node ends when the run is
// done, and the page's own state is waited for, not a fixed time, since under load the board was not yet drawn
// (13 December 2026)
const G = guards(out, { each: 45000 });
const b = await G.within(launch(), 'launching Chrome').catch((e) => G.hang(e.message));
const until = async (test, label) => { G.at(label); let last; for (let i = 0; i < 150; i++) { last = await p.evaluate(test); if (last) return; await p.wait(200); } throw new Error(`${label}: not after 30 s (${JSON.stringify(last)}, ${await p.evaluate(() => typeof TH === 'undefined' ? 'no TH' : JSON.stringify({ v: !!TH.v, keys: TH.v ? Object.keys(TH.v).slice(0, 8) : null }))})`); };
let p;
try {
  p = G.guarded(await G.within(b.newPage({ width: 1280, height: 800 }), 'opening a page'));
  await p.goto(url);
  await until(() => [...document.querySelectorAll('a,button,[role=button]')].some((e) => /^PETs/.test(e.textContent.trim())), 'waiting for the PETs tab');
  await p.evaluate(() => [...document.querySelectorAll('a,button,[role=button]')].filter((e) => /^PETs/.test(e.textContent.trim()))[0].click());
  // the tab is in the page before the app has wired it, so a click that came too soon is made again until the board is up
  await until(() => { if (typeof TH !== 'undefined' && TH.v && TH.v.cards && Object.keys(TH.v.cards).length) return true; const t = [...document.querySelectorAll('a,button,[role=button]')].filter((e) => /^PETs/.test(e.textContent.trim()))[0]; if (t) t.click(); return false; }, 'waiting for the board');
  await p.wait(600);
  const rep = async (name, ms = 900, file = false) => { await p.wait(ms); out[name] = await p.evaluate(OVER); if (file) out[`${name} (file)`] = await p.evaluate(FILE); };
  await p.evaluate(() => thQuotesSet('off')); await p.wait(700);
  await p.evaluate(async (L) => { for (const k of Object.keys(TH.v.cards).filter((k, i) => i % 3 === 0)) await thStatementWrite(k, TH.v.cards[k].text, TH.v.cards[k].text + L, false); }, LONG);
  // a new board with every statement waiting in the sidebar, for Put all on the board to lay out
  await p.evaluate(() => thMakeBoard('new')); await p.wait(1500);
  out.waiting = await p.evaluate(() => thWaitingKeys(TH.v, TH.sheets).length);
  out.loose = await p.evaluate(() => thLooseCards(TH.v).length); await rep('all loose', 900, true);
  await p.evaluate(() => thMakeBoard('new-canvas')); await rep('new board', 1500, true);
  for (const [i, way] of ['short', 'full', 'off', 'short', 'full'].entries()) { await p.evaluate((w) => thQuotesSet(w), way); await rep(`quotes ${way} (${i + 1})`, 1500); }
  await p.evaluate(() => { for (const [i, k] of Object.keys(TH.v.cards).entries()) { TH.v.cards[k].x = (i % 3) * 30; TH.v.cards[k].y = i * 7; } thRender(); }); await rep('scrambled', 500);
  await p.evaluate(() => { thSelectAll(); thArrangeTool(); }); await rep('arrange loose selected', 1200, true);
  await p.evaluate(() => { thClearSel(); thArrangeTool(); }); await rep('arrange loose, none selected', 1200, true);
  await p.evaluate(() => { const ks = thLooseCards(TH.v); TH.sel.cards = new Set(ks.slice(0, 8)); thDrawSel(); thGroupKey(); }); await rep('a PET made');
  await p.evaluate(() => { const ks = thLooseCards(TH.v); TH.sel.cards = new Set(ks.slice(0, 6)); thDrawSel(); thGroupKey(); }); await rep('a second PET made');
  await p.evaluate(() => { thClearSel(); thArrangeTool(); }); await rep('arrange the board', 1200);
  await p.evaluate(() => thQuotesSet('short')); await rep('quotes short with PETs', 1500);
  await p.evaluate(async (L) => { const k = TH.v.groups[0].members.find((m) => TH.v.cards[m]); await thStatementWrite(k, TH.v.cards[k].text, TH.v.cards[k].text + L + L + L, false); }, LONG);
  await rep('a PET card gains lines');
  await p.evaluate(async (L) => { const k = thLooseCards(TH.v)[3]; await thStatementWrite(k, TH.v.cards[k].text, TH.v.cards[k].text + L + L + L, false); }, LONG);
  await rep('a loose card gains lines');
  await p.evaluate(() => { const ks = thLooseCards(TH.v); window.__top = ks[2]; thStackDo([ks[3], ks[4], ks[5]], ks[2]); }); await rep('stacked');
  await p.evaluate(() => thStackShow(window.__top)); await rep('stack opened', 1200);
  await p.evaluate(() => thStackShow(window.__top)); await rep('stack closed', 1200);
  // drags: what is dragged moves, nothing else does, and a drop on an occupied place settles clear
  const rect = (k) => p.evaluate((k) => { const r = TH.els.cards[k].getBoundingClientRect(); return [r.left, r.top, r.width, r.height]; }, k);
  const pos = () => p.evaluate(() => JSON.stringify(Object.values(TH.els.cards).map((e) => { const r = e.getBoundingClientRect(); return [e.dataset.key, Math.round(r.left), Math.round(r.top)]; })));
  const mouse = (type, x, y) => p.cdp('Input.dispatchMouseEvent', { type, x, y, button: 'left', buttons: type === 'mouseReleased' ? 0 : 1, clickCount: 1 });
  async function drag(from, to, name) {
    const start = new Map(JSON.parse(await pos()).map(([key, x, y]) => [key, [x, y]]));
    await p.cdp('Input.dispatchMouseEvent', { type: 'mouseMoved', x: from[0], y: from[1] });
    await mouse('mousePressed', from[0], from[1]);
    for (let i = 1; i <= 12; i++) { await mouse('mouseMoved', from[0] + (to[0] - from[0]) * i / 12, from[1] + (to[1] - from[1]) * i / 12); await p.wait(30); }
    // A loaded browser can still be processing the final pointer sample or
    // sliding a neighbour back after 400 ms. Observe the resting preview
    // before release. A neighbour left displaced still fails the comparison.
    // At rest is no move waiting and no frame asked for: the page may keep
    // d.seen, the board as last shown, after a slide has ended, so that is
    // not waited for (idg-823c, the hosted Mac's "Drag preview did not settle").
    await p.evaluate(async () => {
      const until = performance.now() + 5000;
      for (;;) {
        await new Promise(requestAnimationFrame);
        const d = TH.drag;
        if (!d) throw new Error('Drag ended before the position check');
        if (!d.next && !d.step && !d.raf) return;
        if (performance.now() >= until) throw new Error('Drag preview did not settle');
      }
    });
    const mid = JSON.parse(await pos());
    if (mid.length !== start.size || mid.some(([key]) => !start.has(key))) throw new Error('Cards changed during drag');
    const moved = mid.filter(([key, x, y]) => x !== start.get(key)[0] || y !== start.get(key)[1]);
    out[`${name}, cards moved during the drag`] = moved.length;
    await mouse('mouseReleased', to[0], to[1]);
    await rep(name, 1200);
  }
  await p.evaluate(() => { thClearSel(); thFit(); }); await p.wait(900);
  const keys = await p.evaluate(() => ({ loose: thLooseCards(TH.v), pet: TH.v.groups[0].members.filter((m) => TH.v.cards[m]) }));
  const a = await rect(keys.loose[0]); const t1 = await rect(keys.pet[1]);
  await drag([a[0] + a[2] / 2, a[1] + Math.min(15, a[3] / 2)], [t1[0] + t1[2] - 15, t1[1] + 14], 'a drop on a PET card\'s edge');
  const l1 = await rect(keys.loose[1]); const l2 = await rect(keys.loose[2]);
  await drag([l1[0] + l1[2] / 2, l1[1] + Math.min(15, l1[3] / 2)], [l2[0] + l2[2] - 10, l2[1] + 12], 'a drop on a loose card\'s edge');
  const l3 = await rect(keys.loose[3]); const l4 = await rect(keys.loose[4]);
  const target = await rect(keys.loose[4]);
  await drag([l3[0] + l3[2] / 2, l3[1] + Math.min(15, l3[3] / 2)], [l4[0] + l4[2] / 2, l4[1] + l4[3] / 2], 'a drop on a card\'s middle');
  out.stacked = await p.evaluate((k) => (thStacks(TH.v)[k] || []).length, keys.loose[4]);
  const after = await rect(keys.loose[4]);
  out.targetMoved = Math.abs(after[0] - target[0]) + Math.abs(after[1] - target[1]) > 2;
  out.errors = p.errors.slice(0, 3);
} catch (e) {
  await G.hang(e.message);
}
await G.finish(b);
