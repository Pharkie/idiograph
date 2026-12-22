// Area 479's driver: the app's own page in headless Chrome at 1600 by 900, on the demo's PETs board, a sub-PET's and a
// PET's corner grip dragged wider and narrower, the board saved and opened again, Auto-arrange, and statements let go
// over cards of a sub-PET and in clear space inside it, what the page shows printed as one JSON line.
// Run by tests/areas/a479_corner_nudge.py: node a479_corner_nudge.mjs <server address> <sub-PET> <its PET> <agent's label>
// (idg-731 and idg-azn, 14 December 2026).
import { launch } from '../../packaging/motion/chrome.mjs';
import { guards } from './guard.mjs';

const [url, SUB, PET, AGENT] = process.argv.slice(2);
const out = {};
const G = guards(out, { each: 45000 });
const b = await G.within(launch(), 'launching Chrome').catch((e) => G.hang(e.message));
try {
  const p = G.guarded(await G.within(b.newPage({ width: 1600, height: 900 }), 'opening a page'));
  // waiting for a state, never a fixed pause: the page's own condition, polled
  const until = async (what, fn, arg) => {
    const end = Date.now() + 20000;
    while (Date.now() < end) {
      if (await p.evaluate(fn, arg)) return;
      await p.wait(80);
    }
    throw new Error(`never: ${what}`);
  };
  const openPets = async () => {
    await p.goto(url);
    await until('Home drawn', () => [...document.querySelectorAll('a,button,[role=button]')].some((e) => /^PETs/.test(e.textContent.trim()) && e.offsetParent !== null));
    await p.evaluate(() => [...document.querySelectorAll('a,button,[role=button]')].filter((e) => /^PETs/.test(e.textContent.trim()) && e.offsetParent !== null)[0].click());
    await until('PETs board drawn', () => typeof TH !== 'undefined' && TH.live && TH.v && document.querySelectorAll('#th-world .th-card').length > 3);
    await p.wait(300);
  };
  const mouse = (type, x, y) => p.cdp('Input.dispatchMouseEvent', { type, x, y, button: 'left', buttons: type === 'mouseReleased' ? 0 : 1, clickCount: 1 });
  // a drag as a hand makes it, in steps, the pointer let go where it ends; `mid` reads the page before it is let go
  const drag = async (from, to, mid = null) => {
    await mouse('mouseMoved', from.x, from.y);
    await mouse('mousePressed', from.x, from.y);
    for (let i = 1; i <= 16; i += 1) { await mouse('mouseMoved', from.x + ((to.x - from.x) * i) / 16, from.y + ((to.y - from.y) * i) / 16); await p.wait(25); }
    await p.wait(250);
    const during = mid ? await mid() : null;
    await mouse('mouseReleased', to.x, to.y);
    await until('the drop settled', () => !TH.drag && !TH.grip && !TH.busy);
    await p.wait(450);
    return during;
  };
  // the board in view round `g`, at 0.8
  const view = (g) => p.evaluate((g) => {
    const f = thLayout(TH.v, thSize, null)[g].frame;
    TH.view = { x: 240 - f.x * 0.8, y: 150 - f.y * 0.8, z: 0.8 };
    thView();
  }, g);
  const grip = (g) => p.evaluate((g) => {
    const r = document.querySelector(`.th-grip[data-grip="${g}"]`).getBoundingClientRect();
    return { x: r.x + r.width / 2, y: r.y + r.height / 2 };
  }, g);
  // a label as it stands: what it holds in the order it reads, its columns (the distinct lefts of its own members), its
  // body and frame, its kept width, the pairs nearer than the margin on the whole board, and the steps of undo
  const state = (g) => p.evaluate((g) => {
    const v = TH.v;
    const lay = thLayout(v, thSize, null);
    const own = thThemeOrder(v, g, lay);
    const at = (m) => (thIsGroup(v, m) ? lay[m].frame : v.cards[m]);
    const rows = thReadOrder(own.map((m) => ({ id: m, x: at(m).x, y: at(m).y })));
    const firstRow = own.filter((m) => Math.abs(at(m).y - at(own[0]).y) < TH_ROW);
    return { order: own, rows, cols: firstRow.length, body: lay[g].body, frame: lay[g].frame, label: lay[g].label,
      width: thGroup(v, g).width === undefined ? null : thGroup(v, g).width, clashes: thClashes(v, thSize), undo: TH.undo.length,
      spots: Object.fromEntries(Object.entries(thSpots(v).cards).map(([k, s]) => [k, [s.x, s.y]])) };
  }, g);

  await openPets();
  out.grips = await p.evaluate(() => ({ grips: document.querySelectorAll('.th-frame .th-grip').length, frames: document.querySelectorAll('.th-frame').length }));
  // the agent's width, set through board apply before the page opened
  out.agent = await state(AGENT);
  // the sub-PET laid out as a grid first, as Auto-arrange does, so its rows are level
  await p.evaluate((g) => thArrangeGroup(g, 'grid'), SUB);
  await view(SUB);
  await p.wait(300);
  const start = await state(SUB);
  out.start = start;

  // the corner dragged wider: re-flowed as it goes, before it is let go
  let g0 = await grip(SUB);
  const midWide = await drag(g0, { x: g0.x + 420, y: g0.y }, () => p.evaluate((g) => {
    const v = TH.v; const lay = thLayout(v, thSize, null); const own = thThemeOrder(v, g, lay);
    return { cols: own.filter((m) => Math.abs(v.cards[m].y - v.cards[own[0]].y) < TH_ROW).length, undo: TH.undo.length };
  }, SUB));
  out.wider = Object.assign(await state(SUB), { mid: midWide });
  // and narrower, past the narrowest it goes
  g0 = await grip(SUB);
  await drag(g0, { x: g0.x - 1400, y: g0.y + 40 });
  out.narrower = await state(SUB);
  out.least = await p.evaluate((g) => Math.max(...thGroup(TH.v, g).members.filter((m) => TH.v.cards[m]).map((m) => thSize(m).w)), SUB);
  // Esc while a corner is dragged puts it back, and makes no step
  g0 = await grip(SUB);
  await mouse('mouseMoved', g0.x, g0.y);
  await mouse('mousePressed', g0.x, g0.y);
  for (let i = 1; i <= 8; i += 1) { await mouse('mouseMoved', g0.x + 60 * i, g0.y); await p.wait(25); }
  await p.cdp('Input.dispatchKeyEvent', { type: 'keyDown', key: 'Escape', code: 'Escape', windowsVirtualKeyCode: 27 });
  await p.cdp('Input.dispatchKeyEvent', { type: 'keyUp', key: 'Escape', code: 'Escape', windowsVirtualKeyCode: 27 });
  await mouse('mouseReleased', g0.x + 480, g0.y);
  await p.wait(400);
  out.escaped = await state(SUB);
  // while a corner is dragged, another window's change is not taken in (it waits for the let go), the room makes no
  // view moves, and the window losing the focus puts the drag back as Esc does (idg-731 review)
  g0 = await grip(SUB);
  await mouse('mouseMoved', g0.x, g0.y);
  await mouse('mousePressed', g0.x, g0.y);
  for (let i = 1; i <= 8; i += 1) { await mouse('mouseMoved', g0.x + 60 * i, g0.y); await p.wait(25); }
  out.held = await p.evaluate(async () => {
    const asked = [];
    const real = api;
    api = (path, body) => { asked.push(path); return real(path, body); };
    try {
      const gripped = !!TH.grip;
      const board = JSON.stringify(thSpots(TH.v));
      await thOwnLoad();
      await thStampTick(true);
      const room = thRoomClear(TH.v, thSize).length;
      const same = JSON.stringify(thSpots(TH.v)) === board && !!TH.grip;
      window.dispatchEvent(new Event('blur'));
      return { gripped, asked, room, same, after: !!TH.grip };
    } finally { api = real; }
  });
  await mouse('mouseReleased', g0.x + 480, g0.y);
  await p.wait(400);
  out.blurred = await state(SUB);
  // a board that cannot be changed shows no grip
  out.locked = await p.evaluate(() => {
    TH.v.readonly = true; thRender();
    const n = document.querySelectorAll('.th-grip').length;
    delete TH.v.readonly; thRender();
    return { locked: n, open: document.querySelectorAll('.th-grip').length };
  });
  // Undo takes each drag back in turn
  await p.evaluate(() => thUndo(true));
  await p.wait(300);
  out.undoNarrower = await state(SUB);
  await p.evaluate(() => thUndo(true));
  await p.wait(300);
  out.undoWider = await state(SUB);
  await p.evaluate(() => thUndo(false));
  await p.wait(300);

  // saved, and the board opened again: the width and the layout as they were
  await p.evaluate(async () => { await thFlush(); });
  const saved = await state(SUB);
  await openPets();
  out.reload = { before: saved, after: await state(SUB) };
  // Auto-arrange lays it out at its kept width
  await p.evaluate((g) => { const v = TH.v; const lay = thLayout(v, thSize, null); const own = thThemeOrder(v, g, lay);
    // its cards shuffled out of their rows a little first, keeping their order
    own.forEach((m, i) => { v.cards[m].y += i * 2; }); thRender(); thPlace(); }, SUB);
  await p.evaluate((g) => thArrangeGroup(g, 'grid'), SUB);
  await p.wait(300);
  out.arranged = await state(SUB);
  // and the agent's label too, at the width the agent gave
  await p.evaluate((g) => thArrangeGroup(g, 'grid'), AGENT);
  await p.wait(300);
  out.agentArranged = await state(AGENT);

  // a PET over sub-PETs: its corner dragged narrower re-flows its sub-PETs as blocks, one above the other
  // laid out wide first, so its sub-PETs stand side by side before the corner is dragged in
  await p.evaluate((g) => { thGroup(TH.v, g).width = 5000; thArrangeGroup(g, 'grid'); }, PET);
  await view(PET);
  await p.wait(300);
  out.petStart = await state(PET);
  g0 = await grip(PET);
  await drag(g0, { x: g0.x - 1400, y: g0.y });
  out.petNarrow = await state(PET);
  await p.evaluate(() => thUndo(true));
  await p.wait(300);
  out.petUndo = await state(PET);

  // the nudge: a statement from another label let go over the left half of the sub-PET's second card
  await p.evaluate((g) => { thGroup(TH.v, g).width = 3 * 200 + 2 * TH_MARGIN; thArrangeGroup(g, 'grid'); }, SUB);
  await view(SUB);
  await p.wait(300);
  const before = await state(SUB);
  const other = await p.evaluate((a) => {
    const v = TH.v; const parents = thParents(v);
    return Object.keys(v.cards).find((k) => thOnCanvas(v, k) && parents[k] !== undefined && parents[k] !== a.SUB
      && !thAncestors(v, k, parents).includes(a.SUB) && TH.els.cards[k] && (() => { const r = TH.els.cards[k].getBoundingClientRect(); return r.y > 60 && r.y < 820 && r.x > 10 && r.x < 1500; })());
  }, { SUB });
  const box = (k) => p.evaluate((k) => { const r = TH.els.cards[k].getBoundingClientRect(); return { x: r.x, y: r.y, w: r.width, h: r.height }; }, k);
  const second = before.order[1];
  const A = await box(other);
  const T = await box(second);
  const ids = [...before.order, other];
  const displayed = () => p.evaluate((ids) => Object.fromEntries(ids.map((id) => {
    const el = TH.els.cards[id];
    const off = el.style.translate.split(' ').map(parseFloat);
    return [id, [parseFloat(el.style.left) + (off[0] || 0), parseFloat(el.style.top) + (off[1] || 0)]];
  })), ids);
  const during = await drag({ x: A.x + A.w / 2, y: A.y + 12 }, { x: T.x + T.w * 0.12, y: T.y + T.h * 0.5 + 12 },
    async () => {
      // finished and drawn: a slide is over by the clock before the frame that draws its end, which a slow machine
      // takes late, so no frame is left to come either (idg-823c)
      await until('the row’s slides finished before release', () => TH.drag?.nudgeOffset && TH.drag.shownOffset?.done
        && [...TH.drag.slides.values()].every((s) => thWayAt(s, performance.now()).done)
        && !TH.drag.next && !TH.drag.step && !TH.drag.raf);
      return { displayed: await displayed(), parent: await p.evaluate((k) => thParents(TH.v)[k], other) };
    });
  const after = await state(SUB);
  out.nudge = { other, second, before, during, after, parent: await p.evaluate((k) => thParents(TH.v)[k], other) };
  await p.evaluate(() => thUndo(true));
  await p.wait(300);
  out.nudgeUndo = await state(SUB);

  // let go in clear space inside the sub-PET: it stays where it was let go, nothing else moves
  const last = before.order[before.order.length - 1];
  const L = await box(last);
  const lastRow = before.order.filter((m) => Math.abs(before.spots[m][1] - before.spots[last][1]) < 40);
  const room = await p.evaluate((a) => {
    // the place right of the last card of the last row, a card and a margin on, inside the frame
    const v = TH.v; const k = a.last; return { x: v.cards[k].x + thSize(k).w + 60, y: v.cards[k].y + 30 };
  }, { last });
  const z = await p.evaluate(() => TH.view.z);
  const toClient = (wx, wy) => p.evaluate((a) => ({ x: a.wx * TH.view.z + TH.view.x + thStage().getBoundingClientRect().left, y: a.wy * TH.view.z + TH.view.y + thStage().getBoundingClientRect().top }), { wx, wy });
  const lastAt = before.spots[last];
  const grabX = L.x + 20;
  const grabY = L.y + 10;
  const dest = await toClient(room.x + 20 / z, room.y + 10 / z);
  const clearBefore = await state(SUB);
  await drag({ x: grabX, y: grabY }, dest);
  const clearAfter = await state(SUB);
  out.clear = { last, lastRow, lastAt, want: [room.x, room.y], before: clearBefore, after: clearAfter,
    parent: await p.evaluate((k) => thParents(TH.v)[k], last) };
  out.errors = p.errors.slice(0, 3);
} catch (e) {
  await G.hang(e.message);
}
await G.finish(b);
