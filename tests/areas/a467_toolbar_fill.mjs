// Area 467: the board toolbar is a priority-plus bar and the stack menu says which card goes on top (toolbar, 13 December 2026).
// Driven in a headless browser on a copy of the demo, waiting for the app's own state before each step.
import { guards } from './guard.mjs';

const [, , url, executable, shots] = process.argv;
process.env.IDIOGRAPH_CHROME = executable;
const { launch } = await import('../../packaging/motion/chrome.mjs');
const out = { checks: [] };
const G = guards(out);
const browser = await G.within(launch(), 'opening Chrome').catch((e) => G.hang(e.message));
try {
  const p = G.guarded(await G.within(browser.newPage({ width: 1280, height: 900 }), 'opening a page'));
  const wait = async (label, test, arg) => {
    const until = Date.now() + 15000;
    do {
      if (await p.evaluate(test, arg)) return;
      await p.wait(60);
    } while (Date.now() < until);
    throw Error('Waiting for ' + label);
  };
  const click = async (sel) => {
    await wait(sel, (s) => !!document.querySelector(s)?.getClientRects().length, sel);
    await p.evaluate((s) => document.querySelector(s).click(), sel);
  };
  const width = async (w) => {
    await p.cdp('Emulation.setDeviceMetricsOverride', { width: w, height: 900, deviceScaleFactor: 1, mobile: false });
    await p.evaluate(() => new Promise((done) => requestAnimationFrame(() => requestAnimationFrame(() => done()))));
    // the observers have run once the bar's own state says it has been fitted to this width
    await p.wait(250);
  };
  // the bar as the person sees it: the eight on it and under the dots, their number, whether anything is left over, and
  // whether the next one, put on the bar, would no longer fit
  const bar = () => p.evaluate(() => {
    const pal = document.getElementById('th-palette');
    const shown = (e) => !!e && e.getClientRects().length > 0;
    const all = [...pal.querySelectorAll('[data-align], [data-spread]')];
    const way = (b) => b.dataset.align || b.dataset.spread;
    const on = all.filter(shown).map(way);
    const dots = document.getElementById('th-pal-more');
    const dotsShown = shown(dots);
    let under = [];
    if (dotsShown) {
      dots.click();
      under = [...document.querySelectorAll('.th-tbmenu [data-tbpick]')].map((r) => r.textContent.trim().toLowerCase());
      thMenuClose();
    }
    const over = pal.scrollWidth > pal.clientWidth + 1;
    const keep = pal.className;
    let room = null;
    const next = all.find((b) => !shown(b));
    if (next) {
      const set = next.closest('.th-pal-set');
      const rule = set && set.previousElementSibling;
      const bits = [next, set, rule].filter((e) => e && e.classList.contains('th-pal-off'));
      for (const e of bits) e.classList.remove('th-pal-off');
      const gap = pal.querySelector('.th-pal-space');
      const gapWas = gap && gap.classList.contains('th-pal-off');
      if (gapWas) gap.classList.remove('th-pal-off');
      room = pal.scrollWidth <= pal.clientWidth + 1;
      for (const e of bits) e.classList.add('th-pal-off');
      if (gapWas) gap.classList.add('th-pal-off');
    }
    const lead = ['th-sticky', 'th-group', 'th-selall', 'th-arrange', 'th-undo', 'th-redo'].every((id) => shown(document.getElementById(id)));
    return { on, under, dotsShown, over, room, lead, cls: keep, w: innerWidth, bar: pal.clientWidth };
  });
  const shot = async (file) => {
    if (!shots) return;
    const r = await p.evaluate(() => { const b = document.getElementById('th-dock').getBoundingClientRect(); return { x: 0, y: Math.max(0, b.top - 4), width: innerWidth, height: b.height + 8 }; });
    await p.shot(shots + '/' + file + '.png', r);
  };
  await p.goto(url);
  await click('#hp-list [data-act="pets"]');
  await wait('PETs board', () => TH.live && !TH.busy && TH.meta && TH.mode !== 'gets');
  const order = ['left', 'centre', 'right', 'top', 'middle', 'bottom', 'across', 'down'];
  for (const [screen, step] of [['PETs', null], ['GETs', '#th-step-gets']]) {
    out.screen = screen;
    const check = (name, ok, seen) => out.checks.push({ name: screen + ' ' + name, ok: !!ok, seen });
    if (step) {
      await click(step);
      await wait('GETs board', () => TH.live && !TH.busy && TH.meta && TH.mode === 'gets');
    }
    const seen = {};
    for (const w of [1600, 1100, 720]) {
      await width(w);
      if (screen === 'PETs') await shot(w === 1600 || w === 1100 ? 'bar-' + w : 'bar-' + w);
      seen[w] = await bar();
      const s = seen[w];
      check(`at ${w} the buttons on the bar and those under the dots are the eight once each, in order`,
        [...s.on, ...s.under].join() === order.join() && s.on.join() === order.slice(0, s.on.length).join(), s);
      check(`at ${w} nothing runs past the bar, the other tools are all there and the dots show only with some left out`,
        !s.over && s.lead && s.dotsShown === (s.under.length > 0), s);
      check(`at ${w} no room is left for the next button`, s.room === null || s.room === false, s);
    }
    check('the bar holds more as the window grows', seen[1600].on.length >= seen[1100].on.length && seen[1100].on.length >= seen[720].on.length
      && seen[1600].on.length > seen[720].on.length, Object.fromEntries(Object.entries(seen).map(([k, v]) => [k, v.on.length])));
    // a panel opening or shutting beside the canvas leaves the bar fitted to the room it has: the Inspector at the right,
    // and on GETs Not placed at the left, at three widths
    for (const [door, name] of [['#th-open-side', 'Inspector'], ['#th-open-cases', 'Not placed']]) {
      if (await p.evaluate((d) => document.querySelector(d).hidden, door)) continue;
      for (const w of [1500, 1100, 720]) {
        await width(w);
        await click(door);
        await p.wait(400);
        const s = await bar();
        check(`with ${name} open at ${w} the buttons on the bar and under the dots are the eight in order, nothing runs past the bar and no room is left`,
          [...s.on, ...s.under].join() === order.join() && !s.over && s.lead && s.dotsShown === (s.under.length > 0)
          && (s.room === null || s.room === false), s);
        await click(door);
        await p.wait(400);
      }
    }
    if (screen === 'PETs') {
      await width(1000);
      await shot('bar-1000');
      await width(1600);
    }
  }
  // the stack menu: with the clicked card among the selected it says the others go under it
  out.screen = 'PETs stack';
  await click('#th-step-pets');
  await wait('PETs board', () => TH.live && !TH.busy && TH.meta && TH.mode !== 'gets');
  await width(1280);
  const words = await p.evaluate(() => {
    const v = TH.v;
    const keys = Object.keys(v.cards).filter((k) => thOnCanvas(v, k));
    const label = (sel) => {
      TH.sel.cards = new Set(sel);
      return thStackItems(v, keys[0]).filter((i) => i.act === 'stackhere').map((i) => i.label);
    };
    return { stackable: !!TH.stackable, two: label(keys.slice(0, 2)), three: label(keys.slice(0, 3)), five: label(keys.slice(0, 5)),
      alone: label(keys.slice(0, 1)), notIn: label(keys.slice(1, 3)) };
  });
  const c = (name, ok, seen) => out.checks.push({ name, ok: !!ok, seen });
  c('the clicked card and one more selected: the menu says the other statement goes under this one',
    words.stackable && words.two.join() === 'Stack the other statement under this one', words);
  c('the clicked card and two more or four more selected: the others are counted without the clicked card',
    words.three.join() === 'Stack the other 2 under this one' && words.five.join() === 'Stack the other 4 under this one', words);
  c('the clicked card alone, or not among the selected, has no stack item', words.alone.length === 0 && words.notIn.length === 0, words);
  out.finished = true;
  out.errors = p.errors;
} catch (err) {
  out.failure = out.screen + ' ' + err.stack;
}
await G.finish(browser);
