// Area 457's driver: the app's own page in headless Chrome at 1280 by 800, on the demo's PETs board, a card dragged to the
// stage's edge and held there with the pointer still, to see the canvas pan with the card under the pointer, the drop, Esc,
// the pointer coming back and the corner, printed as one JSON line. Run by tests/areas/a457_edge_pan.py: node
// a457_edge_pan.mjs <server address> [<shot path>] (edgepan, 13 December 2026).
import { readFileSync, unlinkSync } from 'node:fs';
import { launch } from '../../packaging/motion/chrome.mjs';
import { guards } from './guard.mjs';

const url = process.argv[2];
const shotPath = process.argv[3] || '';
const out = {};
// every wait names the step it is in, and a step that takes over 25 s, or the whole run over 150 s, ends it at once saying where
// (tests/areas/guard.mjs, which also ends node when the run is done)
const G = guards(out);
const b = await G.within(launch(), 'launching Chrome', 45000).catch((e) => G.hang(e.message));
try {
  const p = G.guarded(await G.within(b.newPage({ width: 1280, height: 800 }), 'opening a page'));
  await p.goto(url);
  const readyBy = Date.now() + 30000;
  for (;;) {
    const ready = await p.evaluate(() => {
      if (typeof TH !== 'undefined' && TH.live && TH.v && document.querySelector('#th-world .th-card')) return true;
      const library = document.getElementById('library');
      if (library && !library.hidden) {
        [...library.querySelectorAll('a,button,[role=button]')].find((e) => /^PETs/.test(e.textContent.trim()))?.click();
      }
      return false;
    });
    if (ready) break;
    if (Date.now() >= readyBy) throw new Error('The PETs board did not draw');
    await p.wait(200);
  }
  // a new board with every statement on the canvas, in no PET, so each card stands on empty canvas
  await p.evaluate(async () => {
    const previous = TH.meta.id;
    await thMakeBoard('new-canvas');
    if (TH.meta.id === previous) throw new Error('The new canvas board did not open');
  });
  await p.evaluate(() => { thClearSel(); thFit(); });
  await p.wait(900);
  const mouse = (type, x, y) => p.cdp('Input.dispatchMouseEvent', { type, x, y, button: 'left', buttons: type === 'mouseReleased' ? 0 : 1, clickCount: 1 });
  const key = (type) => p.cdp('Input.dispatchKeyEvent', { type, key: 'Escape', code: 'Escape', windowsVirtualKeyCode: 27 });
  const view = () => p.evaluate(() => ({ x: TH.view.x, y: TH.view.y, z: TH.view.z }));
  const stage = await p.evaluate(() => { const r = thStage().getBoundingClientRect(); return { l: r.left, t: r.top, r: r.right, b: r.bottom }; });
  const card = (k) => p.evaluate((k) => { const r = TH.els.cards[k].getBoundingClientRect(); return { l: r.left, t: r.top, w: r.width, h: r.height }; }, k);
  const k = await p.evaluate(() => { const ks = thLooseCards(TH.v); return ks[Math.floor(ks.length / 3)]; });
  if (!k) await G.hang('no loose card on the board');
  out.key = k;
  const c0 = await card(k);
  const start = await p.evaluate((k) => ({ x: TH.v.cards[k].x, y: TH.v.cards[k].y, undo: TH.undo.length }), k);
  const grab = [c0.l + 30, c0.t + 14];
  async function toward(from, to, steps = 12) {
    for (let i = 1; i <= steps; i += 1) { await mouse('mouseMoved', from[0] + (to[0] - from[0]) * i / steps, from[1] + (to[1] - from[1]) * i / steps); await p.wait(30); }
  }
  await p.cdp('Input.dispatchMouseEvent', { type: 'mouseMoved', x: grab[0], y: grab[1] });
  await mouse('mousePressed', grab[0], grab[1]);
  const edge = [stage.r - 6, grab[1]];
  await toward(grab, [stage.l + (stage.r - stage.l) / 2, grab[1]]);
  const v0 = await view();
  await toward([stage.l + (stage.r - stage.l) / 2, grab[1]], edge);
  out.dragging = await p.evaluate(() => !!TH.drag);
  // held still in the band for a second: the canvas goes on moving with no pointer move
  // a ring where the pointer is, for the shot only
  if (shotPath) await p.evaluate((e) => { const r = document.createElement('div'); r.id = 'shot-ring'; r.style.cssText = `position:fixed;left:${e[0] - 12}px;top:${e[1] - 12}px;width:20px;height:20px;border:2px solid #c0392b;border-radius:50%;z-index:99999;pointer-events:none`; document.body.appendChild(r); }, edge);
  if (shotPath) { await p.wait(150); await p.shot(shotPath.replace(/\.png$/, '-before.png')); }
  await p.wait(1000);
  const v1 = await view();
  const during = await card(k);
  out.panned = v0.x - v1.x;
  out.vertical = Math.abs(v0.y - v1.y);
  // the card stays under the pointer in canvas space: its place from the pointer is what it was
  out.grab = [grab[0] - c0.l, grab[1] - c0.t];
  out.held = [edge[0] - during.l, edge[1] - during.t];
  if (shotPath) await p.shot(shotPath.replace(/\.png$/, '-after.png'));
  if (shotPath) await p.evaluate(() => document.getElementById('shot-ring').remove());
  // still going: a further half second pans further
  await p.wait(500);
  const v2 = await view();
  out.stillPanning = v1.x - v2.x;
  // the pointer coming back stops it
  await toward(edge, [stage.l + (stage.r - stage.l) / 2, grab[1]], 6);
  await p.wait(200);
  const v3 = await view();
  await p.wait(500);
  const v4 = await view();
  out.stoppedAfterReturn = Math.abs(v3.x - v4.x) < 0.01 && Math.abs(v3.y - v4.y) < 0.01;
  // back in the band, then let go: the card lands where the pointer is, in the world, one step of undo
  await toward([stage.l + (stage.r - stage.l) / 2, grab[1]], edge, 6);
  await p.wait(2200);
  const pointerWorld = await p.evaluate((e) => thToWorld(e[0], e[1]), edge);
  const grabWorld = out.grab;
  await mouse('mouseReleased', edge[0], edge[1]);
  await p.wait(1000);
  const vd = await view();
  await p.wait(400);
  const ve = await view();
  out.stoppedAtDrop = Math.abs(vd.x - ve.x) < 0.01;
  const end = await p.evaluate((k) => ({ x: TH.v.cards[k].x, undo: TH.undo.length, drag: !!TH.drag }), k);
  // the pointer's place in the world at the drop, less where the card was grabbed
  const finalPointer = await p.evaluate((e) => thToWorld(e[0], e[1]), edge);
  out.dropX = [end.x, Math.round(finalPointer.x - grabWorld[0] / ve.z)];
  out.undoSteps = end.undo - start.undo;
  out.afterDrop = end.drag;
  // Esc: a card held at the edge then Esc goes back where it stood and the pan stops
  await p.evaluate(() => { thFit(); }); await p.wait(900);
  const s2 = await p.evaluate((k) => ({ x: TH.v.cards[k].x, y: TH.v.cards[k].y, undo: TH.undo.length, view: TH.view.x }), k);
  const c2 = await card(k);
  const g2 = [c2.l + 30, c2.t + 14];
  await p.cdp('Input.dispatchMouseEvent', { type: 'mouseMoved', x: g2[0], y: g2[1] });
  await mouse('mousePressed', g2[0], g2[1]);
  await toward(g2, [stage.l + (stage.r - stage.l) / 2, g2[1]]);
  await toward([stage.l + (stage.r - stage.l) / 2, g2[1]], [stage.r - 6, g2[1]]);
  await p.wait(600);
  const panned2 = (await view()).x;
  await key('keyDown'); await key('keyUp');
  await p.wait(500);
  const e1 = (await view()).x;
  out.escPanned = panned2 - s2.view;
  await p.wait(500);
  const e2 = (await view()).x;
  const back = await p.evaluate((k) => ({ x: TH.v.cards[k].x, y: TH.v.cards[k].y, undo: TH.undo.length, drag: !!TH.drag }), k);
  await mouse('mouseReleased', stage.r - 6, g2[1]);
  await p.wait(300);
  out.escPan = [s2.view, panned2];
  out.escBack = back.x === s2.x && back.y === s2.y && back.undo === s2.undo && !back.drag;
  out.escStopped = Math.abs(e1 - e2) < 0.01;
  // the corner pans both ways
  await p.evaluate(() => { thFit(); }); await p.wait(900);
  const c3 = await card(k);
  const g3 = [c3.l + 30, c3.t + 14];
  await p.cdp('Input.dispatchMouseEvent', { type: 'mouseMoved', x: g3[0], y: g3[1] });
  await mouse('mousePressed', g3[0], g3[1]);
  const vc0 = await view();
  await toward(g3, [stage.r - 6, stage.b - 6], 16);
  await p.wait(800);
  const vc1 = await view();
  out.cornerX = vc0.x - vc1.x;
  out.cornerY = vc0.y - vc1.y;
  await key('keyDown'); await key('keyUp');
  await mouse('mouseReleased', stage.r - 6, stage.b - 6);
  await p.wait(300);
  // a drag that never reaches the band never pans
  await p.evaluate(() => { thFit(); }); await p.wait(900);
  // the card nearest the middle of the stage
  const k4 = await p.evaluate((st) => { let best = null, bd = 1e9; for (const [key, el] of Object.entries(TH.els.cards)) { const r = el.getBoundingClientRect(); const d = Math.hypot(r.left + r.width / 2 - (st.l + st.r) / 2, r.top + r.height / 2 - (st.t + st.b) / 2); if (d < bd) { bd = d; best = key; } } return best; }, stage);
  const c4 = await card(k4);
  const g4 = [c4.l + 30, c4.t + 14];
  const vq0 = await view();
  await p.cdp('Input.dispatchMouseEvent', { type: 'mouseMoved', x: g4[0], y: g4[1] });
  await mouse('mousePressed', g4[0], g4[1]);
  await toward(g4, [g4[0] + 60, g4[1] + 40], 8);
  await p.wait(500);
  const vq1 = await view();
  await mouse('mouseReleased', g4[0] + 60, g4[1] + 40);
  out.quietPan = Math.abs(vq0.x - vq1.x) + Math.abs(vq0.y - vq1.y);
  out.errors = p.errors.slice(0, 3);
  if (shotPath) {
    const img = (f) => `data:image/png;base64,${readFileSync(shotPath.replace(/\.png$/, f)).toString('base64')}`;
    const html = `<body style="margin:0;background:#f6f3ee;font-family:system-ui,sans-serif;color:#222"><h1 style="font-size:26px;margin:20px 24px 4px;font-weight:600">Dragging to the edge pans the canvas. Check: the card stays under the pointer</h1><div style="display:flex;gap:16px;padding:16px 24px"><figure style="margin:0"><figcaption style="font-size:18px;margin-bottom:6px"><b>Before</b>: the card has just reached the right edge</figcaption><img style="width:620px;border:1px solid #bbb" src="${img('-before.png')}"></figure><figure style="margin:0"><figcaption style="font-size:18px;margin-bottom:6px"><b>After</b>: a second later, the pointer not moved</figcaption><img style="width:620px;border:1px solid #bbb" src="${img('-after.png')}"></figure></div></body>`;
    const q = await b.newPage({ width: 1360, height: 560 });
    await q.goto(`data:text/html;base64,${Buffer.from(html).toString('base64')}`);
    await q.wait(500);
    await q.shot(shotPath);
    for (const f of ['-before.png', '-after.png']) unlinkSync(shotPath.replace(/\.png$/, f));
  }
} catch (e) {
  await G.hang(e.message);
}
await G.finish(b);
