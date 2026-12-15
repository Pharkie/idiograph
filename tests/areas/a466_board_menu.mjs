// Drive the visible board controls on both screens. Synchronise with the board state returned
// by the app, so a slow save cannot race the next action or turn into a false pass.
import { guards } from './guard.mjs';

const [, , url, executable] = process.argv;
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
    const state = await p.evaluate(() => [document.activeElement.id, document.activeElement.dataset.vop,
      document.getElementById('th-vmenu').innerText.slice(0, 230), TH.busy, TH.meta?.id]);
    throw Error('Waiting for ' + label + ', saw ' + JSON.stringify(state));
  };
  const visible = (sel) => wait(sel, (s) => !!document.querySelector(s)?.getClientRects().length, sel);
  const click = async (sel) => {
    await visible(sel);
    await p.evaluate((s) => document.querySelector(s).click(), sel);
  };
  const key = async (name) => {
    const code = { Enter: 13, Escape: 27, Tab: 9 }[name];
    for (const type of [name === 'Enter' ? 'keyDown' : 'rawKeyDown', 'keyUp']) {
      await p.cdp('Input.dispatchKeyEvent', { type, key: name, code: name, windowsVirtualKeyCode: code,
        text: type === 'keyDown' ? '\r' : undefined });
    }
  };
  const fill = async (sel, text) => {
    await visible(sel);
    await p.evaluate((s) => { const box = document.querySelector(s); box.focus(); box.select(); }, sel);
    await p.cdp('Input.insertText', { text });
  };
  const shot = async (file) => {
    if (!process.env.BOARD_MENU_SHOTS) return;
    const rect = await p.evaluate(() => {
      const r = document.getElementById('th-vmenu').getBoundingClientRect();
      return { x: Math.max(0, r.left - 18), y: Math.max(0, r.top - 55), width: r.width + 36, height: r.height + 75 };
    });
    await p.shot(process.env.BOARD_MENU_SHOTS + '/' + file + '.png', rect);
  };
  const menu = '#th-vmenu';
  const name = '#th-vedit-name';
  const description = '#th-vedit-note';
  const row = (id) => menu + ' .th-vitem[data-board="' + id + '"]';
  const action = (id, op) => row(id) + ' [data-vop="' + op + '"]';
  const open = async () => {
    if (await p.evaluate(() => document.getElementById('th-vmenu').hidden)) await click('#th-board');
    await visible(menu + ' .th-vitem.on');
  };
  const selection = () => p.evaluate(() => {
    const m = document.getElementById('th-vmenu');
    const ids = (s) => [...m.querySelectorAll(s)].map((e) => e.closest('.th-vitem').dataset.board);
    return { tick: ids('.th-vitem.on .th-vcheck svg'), radio: ids('input[name=th-primary]:checked') };
  });
  const board = (id) => p.evaluate((key) => TH.boards.find((x) => x.id === key), id);
  await p.goto(url);
  await click('#hp-list [data-act="pets"]');
  for (const screen of ['PETs', 'GETs']) {
    out.screen = screen;
    const check = (name, ok, seen) => out.checks.push({ name: screen + ' ' + name, ok: !!ok, seen });
    if (screen === 'GETs') await click('#th-step-gets');
    await visible('#th-board');
    await wait(screen, (gets) => TH.live && !TH.busy && TH.meta && (TH.mode === 'gets') === gets, screen === 'GETs');
    const original = await p.evaluate(() => TH.meta.id);
    // A revision made on the original must never appear in a new copy.
    if (await p.evaluate(() => document.getElementById('th-side').hidden)) await click('#th-open-side');
    await click('#th-tabs [data-tab="history"]');
    const revision = 'Before regrouping ' + screen;
    await fill('#th-rev-name', revision);
    await key('Enter');
    await wait('named revision in History', (text) => [...document.querySelectorAll('.th-rev-said')].some((e) => e.innerText === text), revision);
    // With History beside the canvas, and over it at the narrowest width, the status
    // bar must still contain its controls and keep the completion button in reach.
    const widths = [];
    for (const width of [940, 640, 1280]) {
      await p.cdp('Emulation.setDeviceMetricsOverride', { width, height: 900, deviceScaleFactor: 1, mobile: false });
      await p.evaluate(() => new Promise((done) => requestAnimationFrame(() => requestAnimationFrame(() => done()))));
      widths.push(await p.evaluate(() => {
        const bar = document.getElementById('th-status');
        const phase = bar.querySelector('#th-phase button');
        const rect = phase?.getBoundingClientRect();
        const box = bar.getBoundingClientRect();
        const visible = rect?.width > 0 && rect.height > 0 && rect.left >= box.left && rect.right <= Math.min(innerWidth, box.right)
          && phase.contains(document.elementFromPoint(rect.left + rect.width / 2, rect.top + rect.height / 2));
        return { width: innerWidth, bar: bar.clientWidth, overflow: bar.scrollWidth - bar.clientWidth, visible, text: phase?.innerText };
      }));
    }
    check('completion stays in reach on the canvas and the status bar fits at narrow widths',
      widths.every((w) => w.visible && w.overflow <= 1 && w.text.includes(screen)), widths);
    await p.evaluate(() => document.getElementById('th-board').focus());
    await key('Enter');
    await visible(row(original));
    const initial = await selection();
    const clean = await p.evaluate(() => {
      const m = document.getElementById('th-vmenu');
      return m.contains(document.activeElement) && !m.querySelector('#th-vedit-rev,[data-vop="revision"],[data-vop="window"],[data-vop="more"]')
        && !/More for this board|new window|Save a revision/i.test(m.innerText);
    });
    check('keyboard opens the menu with focus inside, named revisions stay in History and there is no More or window action',
      clean && initial.tick.join() === original && initial.radio.join() === original, initial);
    await click(action(original, 'choose'));
    const single = await selection();
    check('pressing the only selected radio cannot clear Primary', single.radio.join() === original, single);
    await key('Escape');
    await wait('Escape returns focus to the board button', () => document.activeElement.id === 'th-board' && !TH.vmenu);
    await open();
    await click(action(original, 'duplicate'));
    await wait('copy on canvas', (id) => !TH.busy && TH.meta.id !== id && TH.boards.length === 2, original);
    const copy = await p.evaluate(() => TH.meta.id);
    // Close any automatic rename, then start from the row as for an existing board.
    if (await p.evaluate(() => !!document.getElementById('th-vedit-name'))) await key('Escape');
    await open();
    await shot(screen + '-menu');
    const duplicate = await selection();
    const ownHistory = await p.evaluate((text) => !TH.history.some((r) => r.name === text), revision);
    check('duplicate opens with independent history and leaves Primary on its source',
      ownHistory && duplicate.tick.join() === copy && duplicate.radio.join() === original, duplicate);
    const actions = await p.evaluate((s) => [...document.querySelectorAll(s + ' [data-vop]')].map((e) => e.dataset.vop)
      .filter((k) => ['choose', 'duplicate', 'archive', 'delete'].includes(k)), row(copy));
    check('row actions are Primary, Duplicate, Archive and Delete', actions.join() === 'choose,duplicate,archive,delete', actions);
    await click(action(copy, 'edit'));
    await visible(name);
    const fields = await p.evaluate(() => {
      const text = document.getElementById('th-vedit-note');
      return [document.activeElement.id, text.tagName, text.maxLength];
    });
    check('edit opens both fields with focus on the name and a one-line, 50 character description',
      fields.join() === 'th-vedit-name,INPUT,50', fields);
    const title = screen + ' alternate grouping';
    const note = 'Compare these groupings at the next review meeting';
    await fill(name, title);
    await key('Tab');
    await wait('Tab reaches description', () => document.activeElement.id === 'th-vedit-note');
    await p.cdp('Input.insertText', { text: note + ' extra text' });
    await shot(screen + '-editor');
    await key('Enter');
    await wait('Enter on description saves both fields', ([n, d]) => !TH.busy && TH.meta.name === n && TH.meta.note === d, [title, note]);
    await open();
    await click(action(copy, 'edit'));
    await fill(description, 'Discard this');
    await fill(name, 'Discard this too');
    await key('Escape');
    await wait('Escape closes the editor', () => !document.getElementById('th-vedit-name'));
    const focused = await p.evaluate(() => document.activeElement.dataset.vop);
    check('Escape restores focus to the editable board title', focused === 'edit', focused);
    await open();
    await click(action(copy, 'edit'));
    const kept = await p.evaluate(() => [document.getElementById('th-vedit-name').value, document.getElementById('th-vedit-note').value]);
    check('Enter on description saves both fields and Escape discards changes to both', kept[0] === title && kept[1] === note, kept);
    await fill(description, 'For review');
    await fill(name, title + ' revised');
    await key('Enter');
    await wait('Enter on name saves both fields', (n) => !TH.busy && TH.meta.name === n && TH.meta.note === 'For review', title + ' revised');
    await open();
    await click(row(original) + ' [data-switch]');
    await wait('original on canvas', (id) => !TH.busy && TH.meta.id === id, original);
    await open();
    await click(action(copy, 'choose'));
    await wait('other board is Primary', (id) => !TH.busy && TH.chosen === id, copy);
    await open();
    const primary = await selection();
    check('a different Primary leaves the open tick in place, with just one radio selected',
      primary.tick.join() === original && primary.radio.join() === copy, primary);
    await click(action(copy, 'archive'));
    await wait('copy archived', (id) => !TH.busy && TH.boards.some((b) => b.id === id && b.archived), copy);
    await open();
    if (await p.evaluate(() => document.querySelector('#th-vmenu [data-vop="shelf"]').getAttribute('aria-expanded') === 'false')) {
      await click(menu + ' [data-vop="shelf"]');
    }
    await click(action(copy, 'unarchive'));
    await wait('copy active again', (id) => !TH.busy && TH.boards.some((b) => b.id === id && !b.archived), copy);
    const restored = await board(copy);
    check('Archive and Unarchive preserve the revised name, description and Primary',
      restored.name === title + ' revised' && restored.note === 'For review' && await p.evaluate((id) => TH.chosen === id, copy), restored.name);
    await open();
    await click(action(copy, 'delete'));
    await visible('#th-confirm-go');
    const line = await p.evaluate(() => document.getElementById('th-confirm-line').innerText);
    const cancel = await p.evaluate(() => document.activeElement.id === 'th-confirm-cancel');
    const replacement = await board(original);
    await click('#th-confirm-cancel');
    check('Delete names the target and replacement Primary, defaults to Cancel and keeps the board on cancel',
      line.includes(restored.name) && line.includes(replacement.name) && cancel && await board(copy), line);
    await open();
    await click(action(copy, 'delete'));
    await click('#th-confirm-go');
    await wait('confirmed deletion', () => !TH.busy && TH.boards.length === 1);
    await open();
    const final = await selection();
    const retained = await p.evaluate((text) => TH.history.some((r) => r.name === text), revision);
    check('deleting a duplicate leaves the original open and Primary with its named revision intact',
      final.tick.join() === original && final.radio.join() === original && retained, final);
    const starts = await p.evaluate(() => [...document.querySelectorAll('#th-vmenu [data-vop^="new"]')].map(el=>el.textContent.trim()));
    check('one New board action', starts.length === 1 && starts[0] === 'New board', starts);
    await click('#th-board');
    out.screen = screen + ' aside';
    const result = await p.evaluate(async () => {
      const v = TH.v;
      const shape = () => JSON.stringify(v.groups.map(g => [g.id, g.members]));
      const positions = () => JSON.stringify(Object.values(v.cards).map(c=>[c.x,c.y]));
      const gid = v.groups.find(g=>g.members.some(id=>thIsGroup(v,id)))?.id || v.groups[0].id;
      const before = shape();
      const count = () => thStatusNumbers(v, thGets()).binned;
      const n = count();
      thAsidePut([], [gid]);
      const hidden = thAsideMembers(v);
      const set = hidden.groups.has(gid) && count() > n && shape() === before;
      const visible = [...hidden.cards].every(k=>!thOnCanvas(v,k));
      const table = thGets() ? gtTableFace(v) : thTablePets(v);
      const foot = table.includes('data-return-group="' + gid + '"');
      const xy = positions();
      const bounds = JSON.stringify(thAsideBounds());
      TH.asideFrame.head.click();
      const folded = TH.asideFrame.folded && positions() === xy && JSON.stringify(thAsideBounds()) === bounds;
      // The frame is a movement-only selection. Lasso the folded header,
      // then add a real theme. Neither Undo nor Redo may change membership.
      const pick = (add) => {
        const r = TH.asideFrame.head.getBoundingClientRect();
        TH.lasso = { x0: r.left - 1, y0: r.top - 1, add, cards: [], stickies: [],
          groups: add ? [...TH.sel.groups] : [] };
        thLassoMove({clientX: r.right + 1, clientY: r.bottom + 1});
        TH.lasso = null;
        document.getElementById('th-lasso').hidden = true;
        return TH.sel.aside && TH.asideFrame.el.classList.contains('sel');
      };
      const alone = pick(false) && !TH.sel.groups.size && !TH.sel.cards.size;
      TH.asideFrame.head.click();
      const group = v.groups.find(g => TH.els.labels[g.id]);
      thSelectOnly({kind:'group', id:group.id});
      const mixed = pick(true) && TH.sel.groups.has(group.id);
      const point = () => [thAsideBounds().x, thAsideBounds().y, thGroup(TH.v, group.id).x, thGroup(TH.v, group.id).y];
      const start = point();
      const pull = {frame:TH.asideFrame, v, origin:thAsideBounds(), dx:0, dy:0,
        moving:thMoving(v, TH.sel.cards, TH.sel.groups, TH.sel.stickies)};
      thAsideDrop(pull, {x:start[0]+20000, y:start[1]+80});
      const end = point();
      const moved = end[0]-start[0] === end[2]-start[2] && end[1]-start[1] === end[3]-start[3]
        && end[0] !== start[0] && shape() === before;
      thUndo(true);
      const undo = JSON.stringify(point()) === JSON.stringify(start);
      thUndo(false);
      const redo = JSON.stringify(point()) === JSON.stringify(end);
      thUndo(true);
      thClearSel();
      const cleared = !TH.sel.aside;
      await thFlush();
      const saved = !TH.dirty && thBody(v, TH.meta).groups.some(g=>g.id===gid && g.aside);
      thAsideReturn([], [gid]);
      const restored = count() === n && shape() === before;
      await thFlush();
      return {set, visible, foot, folded, alone, mixed, moved, undo, redo, cleared, saved, restored, sidebar: document.getElementById('th-cpanel').hidden};
    });
    check('nested groups keep their members, fold without moving cards, save and restore', Object.values(result).every(Boolean), result);
    if (screen === 'PETs') {
      await open();
      await click(menu + ' [data-vop="new"]');
      await wait('new board', (id)=>TH.meta.id!==id && !TH.busy,original);
      const loose = await p.evaluate(()=>[Object.keys(TH.v.cards).length,thLooseCards(TH.v).length,thWaitingKeys(TH.v).length]);
      check('all statements start loose on the canvas', loose[0]>0 && loose[0]===loose[1] && loose[2]===0,loose);
      await key('Escape');
      await p.evaluate(async()=>{thVmenu(false);await thFlush();});
    }
  }
  out.finished = true;
  out.errors = p.errors;
} catch (err) {
  out.failure = out.screen + ' ' + err.stack;
}
await G.finish(browser);
