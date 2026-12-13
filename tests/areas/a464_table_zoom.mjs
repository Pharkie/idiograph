// Area 464's driver: the app's own page in headless Chrome at 1600 by 900, on the demo, the PETs Table and the GETs Table taken
// through the status bar's zoom, Option with the wheel, a pinch and Fit, what the page measures printed as one JSON line.
// Run by tests/areas/a464_table_zoom.py: node a464_table_zoom.mjs <server address> [<folder for shots>] (tablezoom, 13 December 2026).
import { launch } from '../../packaging/motion/chrome.mjs';
import { guards } from './guard.mjs';

const url = process.argv[2];
const shots = process.argv[3] || '';
// what the table is, measured in the page: the zoom the page holds, the page's own laid out width and the width it shows,
// the lines each statement breaks into and the type size, the scroll room both ways and the text size setting
const STATE = `(() => {
  const box = document.getElementById('th-table');
  const page = box.querySelector('.tb-page');
  const r = page.getBoundingClientRect();
  const b = box.getBoundingClientRect();
  const texts = [...box.querySelectorAll('.tb-text')];
  const lines = texts.map((e) => Math.round(e.offsetHeight / parseFloat(getComputedStyle(e).lineHeight)));
  const sizes = [...new Set(texts.map((e) => getComputedStyle(e).fontSize))];
  return {
    z: TH.tz, fit: TH.tzFit, label: document.getElementById('th-zoom-level').textContent, laidW: page.offsetWidth, laidH: page.offsetHeight,
    shownW: Math.round(r.width), left: Math.round(r.left - b.left), right: Math.round(b.right - r.right),
    rows: texts.length, lines, sizes, boxW: box.clientWidth, scrollW: box.scrollWidth, scrollH: box.scrollHeight, boxH: box.clientHeight,
    sl: box.scrollLeft, st: box.scrollTop, root: getComputedStyle(document.documentElement).fontSize,
    transform: getComputedStyle(page).transform, face: TH.face,
  };
})()`;

const out = {};
const G = guards(out, { each: 45000 });
const b = await G.within(launch(), 'launching Chrome').catch((e) => G.hang(e.message));
try {
  const p = G.guarded(await G.within(b.newPage({ width: 1600, height: 900 }), 'opening a page'));
  await p.goto(url);
  await p.wait(1800);
  const state = async (name) => { await p.wait(350); out[name] = await p.evaluate(STATE); };
  const click = (id) => p.evaluate((i) => document.getElementById(i).click(), id);
  const wheel = (opts) => p.cdp('Input.dispatchMouseEvent', { type: 'mouseWheel', x: 800, y: 450, deltaX: 0, deltaY: 0, ...opts });
  const toTable = async (word) => {
    await p.evaluate((w) => [...document.querySelectorAll('a,button,[role=button]')].filter((e) => new RegExp(`^${w}`).test(e.textContent.trim()))[0].click(), word);
    await p.wait(2200);
    await p.evaluate(() => thFace('table'));
    await p.waitVisible('#th-table .tb-page');
    await p.wait(500);
  };
  await toTable('PETs');
  out.bar = await p.evaluate(() => ['th-zoom-out', 'th-zoom-level', 'th-zoom-in', 'th-fit', 'th-mode-hand', 'th-map-btn'].map((i) => {
    const e = document.getElementById(i); const r = e.getBoundingClientRect(); return [i, r.width > 0 && r.height > 0];
  }));
  out.canvasZ0 = await p.evaluate(() => TH.view.z);
  await state('open');
  const rectOf = () => p.evaluate(() => { const a = document.getElementById('th-zoom-out').getBoundingClientRect(); const f = document.getElementById('th-fit').getBoundingClientRect(); return { x: Math.round(a.left - 6), y: Math.round(a.top - 3), w: Math.round(f.right - a.left + 12), h: Math.round(a.height + 6) }; });
  if (shots) { out.boxBefore = await rectOf(); await p.shot(`${shots}/before-100.png`); }
  // the status bar's plus, twice
  await click('th-zoom-in'); await click('th-zoom-in');
  await state('plus2');
  // a plain wheel scrolls and never zooms
  await wheel({ deltaY: 120 }); await state('plain wheel');
  // Option with the wheel zooms about the pointer
  await wheel({ deltaY: -100, modifiers: 1 }); await state('option wheel in');
  await wheel({ deltaY: 100, modifiers: 1 }); await state('option wheel out');
  // a pinch is the wheel with Control held
  await wheel({ deltaY: -80, modifiers: 2 }); await state('pinch');
  // the most zoom, the page scrolls both ways
  for (let i = 0; i < 6; i++) await click('th-zoom-in');
  await state('most');
  await p.evaluate(() => { const bx = document.getElementById('th-table'); bx.scrollLeft = 100000; bx.scrollTop = 100000; });
  await state('most, scrolled to the far corner');
  await click('th-zoom-out'); await state('minus');
  // Fit, then the window changed with Fit on, then the level button back to the page as laid out
  await click('th-fit'); await state('fit');
  if (shots) { await p.evaluate(() => { document.getElementById('th-table').scrollTop = 0; }); await p.wait(300); out.boxAfter = await rectOf(); await p.shot(`${shots}/after-fit.png`); }
  const width = (w) => p.cdp('Emulation.setDeviceMetricsOverride', { width: w, height: 900, deviceScaleFactor: 1, mobile: false });
  await width(1200); await state('fit at 1200');
  await width(1600); await state('fit at 1600 again');
  await click('th-zoom-level'); await state('level');
  // print: the browser's own printing of the table is unzoomed
  await click('th-zoom-in'); await click('th-zoom-in');
  await p.cdp('Emulation.setEmulatedMedia', { media: 'print' });
  await state('print, zoomed');
  await p.cdp('Emulation.setEmulatedMedia', { media: '' });
  // the canvas: its zoom is its own, and the table's stays
  await p.evaluate(() => thFace('canvas')); await p.wait(500);
  out.canvasLabel = await p.evaluate(() => document.getElementById('th-zoom-level').textContent);
  await click('th-zoom-in'); await p.wait(200);
  out.canvasPlus = await p.evaluate(() => ({ z: TH.view.z, label: document.getElementById('th-zoom-level').textContent, tz: TH.tz }));
  await click('th-fit'); await p.wait(200);
  out.canvasFit = await p.evaluate(() => ({ z: TH.view.z, label: document.getElementById('th-zoom-level').textContent, tz: TH.tz }));
  await p.evaluate(() => thFace('table')); await p.wait(500);
  await state('back on the table');
  // a board never opened here is at 100%, and the first keeps its own
  await p.evaluate(() => thMakeBoard('new')); await p.wait(1800);
  await p.evaluate(() => thFace('table')); await p.waitVisible('#th-table .tb-page'); await p.wait(500);
  await state('a new board');
  out.keys = await p.evaluate(() => Object.fromEntries(Object.entries(TH.tzs).map(([k, v]) => [k.split('|').pop(), Math.round(v.z * 100)])));
  // the GETs table has the same controls
  await toTable('GETs');
  out.getsBar = await p.evaluate(() => ['th-zoom-out', 'th-zoom-level', 'th-zoom-in', 'th-fit'].map((i) => { const r = document.getElementById(i).getBoundingClientRect(); return r.width > 0; }));
  await state('gets open');
  await click('th-zoom-in'); await click('th-zoom-in'); await state('gets plus2');
  await click('th-fit'); await state('gets fit');
  out.errors = p.errors.slice(0, 3);
} catch (e) {
  await G.hang(e.message);
}
await G.finish(b);
