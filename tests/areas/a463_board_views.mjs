// Area 463's driver: the app's own page in headless Chrome at 1280 by 800, on the demo, three boards of one canvas each taken to
// a view of its own and switched between, the views read back as one JSON line. Run by tests/areas/a463_board_views.py:
// node a463_board_views.mjs <server address> (boardview, idg-9st, 13 December 2026). Every wait is for a state of the page.
import { launch } from '../../packaging/motion/chrome.mjs';
import { guards } from './guard.mjs';

const url = process.argv[2];
const out = {};
const G = guards(out, { each: 45000 });
const b = await G.within(launch(), 'launching Chrome').catch((e) => G.hang(e.message));
try {
  const p = G.guarded(await G.within(b.newPage({ width: 1280, height: 800 }), 'opening a page'));
  await p.goto(url);
  // wait for a condition of the page, polled in the page itself
  const until = (what, cond) => p.evaluate(`new Promise((ok, no) => { const t0 = Date.now(); const tick = () => { let v = false; try { v = (${cond}); } catch {} if (v) ok(true); else if (Date.now() - t0 > 20000) no(new Error(${JSON.stringify('waiting for ' + what)} + ' ' + JSON.stringify({ th: typeof TH === 'undefined' ? null : { live: TH.live, meta: !!TH.meta, cards: TH.v ? Object.keys(TH.v.cards).length : -1 }, h1: document.title, vis: [...document.querySelectorAll('.screen:not([hidden])')].map((e) => e.id) }))); else setTimeout(tick, 50); }; tick(); })`);
  await until('the Home buttons', `[...document.querySelectorAll('a,button,[role=button]')].some((e) => /^PETs/.test(e.textContent.trim()))`);
  // the click is made again until the board is up, since the page may not have wired the button when it first shows
  await until('the canvas', `(() => { if (!(typeof TH !== 'undefined' && TH.live)) { const e = [...document.querySelectorAll('a,button,[role=button]')].find((e) => /^PETs/.test(e.textContent.trim())); if (e && !window.__clicked) { window.__clicked = Date.now(); e.click(); } else if (e && Date.now() - window.__clicked > 4000) { window.__clicked = Date.now(); e.click(); } } return true; })() && typeof TH !== 'undefined' && TH.live && TH.v && TH.meta && Object.keys(TH.v.cards).length > 20 && document.getElementById('th-world').children.length > 0`);
  const state = () => p.evaluate(() => ({
    board: TH.meta.id, face: TH.face, x: Math.round(TH.view.x), y: Math.round(TH.view.y), z: +TH.view.z.toFixed(4),
    shown: document.getElementById('th-zoom-level').textContent, cards: Object.keys(TH.v.cards).length,
    ts: TH.face === 'table' ? document.getElementById('th-table').scrollTop : null,
  }));
  const lands = (id) => until(`board ${id}`, `TH.live && TH.meta && TH.meta.id === ${JSON.stringify(id)} && TH.v && thStage().clientWidth > 0`);
  const switchTo = async (id) => { await p.evaluate((i) => thSwitch(i), id); await lands(id); await p.evaluate(() => new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(r)))); };
  const view = (x, y, z) => p.evaluate((a) => { TH.view = { x: a[0], y: a[1], z: a[2] }; thView(); }, [x, y, z]);
  const stage = await p.evaluate(() => ({ w: document.getElementById('th-stage').clientWidth, h: document.getElementById('th-stage').clientHeight }));
  out.stage = stage;
  // board A, the one the canvas opens on, fitted by the open, then scrolled and zoomed
  const A = await p.evaluate(() => TH.meta.id);
  out.A0 = await state();
  await view(-300, -140, 0.6);
  out.A1 = await state();
  // board B: New board with the cards on the canvas, a board not opened before, so fitted, whatever view A was left at
  await p.evaluate(() => thMakeBoard('new-canvas'));
  await until('a second board', `TH.meta && TH.meta.id !== ${JSON.stringify(A)} && TH.v && Object.keys(TH.v.cards).length > 20`);
  const B = await p.evaluate(() => TH.meta.id);
  await p.evaluate(() => new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(r))));
  out.B0 = await state();
  // what Fit all gives B, to compare the opening with
  await p.evaluate(() => thFit());
  out.B0fit = await state();
  await view(40, 90, 1.3);
  out.B1 = await state();
  // back to A: its own view, not B's; and to B: B's own
  await switchTo(A); out.A2 = await state();
  await switchTo(B); out.B2 = await state();
  // a third board, not opened before, fitted though A and B were left at views of their own
  await p.evaluate(() => thMakeBoard('new-canvas'));
  await until('a third board', `TH.meta && TH.meta.id !== ${JSON.stringify(A)} && TH.meta.id !== ${JSON.stringify(B)} && TH.v && Object.keys(TH.v.cards).length > 20`);
  const C = await p.evaluate(() => TH.meta.id);
  await p.evaluate(() => new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(r))));
  out.C0 = await state();
  await p.evaluate(() => thFit());
  out.C0fit = await state();
  // the three each on the view it was left in, in another order
  await switchTo(A); out.A3 = await state();
  await switchTo(C); out.C1 = await state();
  await switchTo(B); out.B3 = await state();
  // Fit all and the zoom buttons work as before on a board with a view of its own
  await p.evaluate(() => document.getElementById('th-fit').click());
  out.fitClick = await state();
  // Compare against Fit with the same stage dimensions, after the fonts and toolbar have settled.
  await p.evaluate(() => thFit());
  out.refit = await state();
  await p.evaluate(() => document.getElementById('th-zoom-in').click());
  out.zoomIn = await state();
  await p.evaluate(() => document.getElementById('th-zoom-level').click());
  out.zoom100 = await state();
  // the Table: A's table scrolled, B on the canvas, back to A with the table where it was left; a board not opened before at the top
  await switchTo(A);
  await p.evaluate(() => thFace('table'));
  await until('the table', `TH.face === 'table' && document.getElementById('th-table').scrollHeight > document.getElementById('th-table').clientHeight + 200`);
  await p.evaluate(() => { document.getElementById('th-table').scrollTop = 260; });
  out.At = await state();
  await switchTo(B);
  out.Bface = await state();
  await p.evaluate(() => { document.getElementById('th-table').scrollTop = 0; });
  await switchTo(A);
  out.At2 = await state();
  await p.evaluate(() => thFace('canvas'));
  out.errors = p.errors.slice(0, 3);
} catch (e) {
  out.error = String(e && e.message || e);
  await G.hang(e.message);
}
await G.finish(b);
