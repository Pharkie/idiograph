// Area 500's driver: the app's own page in headless Chrome at 1280 by 800 on a member's demo copy of a project, the drafts of
// Working together on Juno's first passage drawn in the tray's list and under the passage, and Remove, the foot's Undo, Edit,
// Cancel and Save pressed on each, what the page and the drafts file show printed as one JSON line.
// Run by tests/areas/a500_draft_buttons.py: node a500_draft_buttons.mjs <server address> <JSON of the fixture> (draftundo,
// 18 December 2026). Every wait is for a state of the page.
import { launch } from '../../packaging/motion/chrome.mjs';
import { guards } from './guard.mjs';
import { readFileSync, writeFileSync, mkdirSync, rmSync, renameSync, existsSync } from 'node:fs';
import { dirname } from 'node:path';

const url = process.argv[2];
const spec = JSON.parse(process.argv[3]);
const out = {};
const G = guards(out, { each: 45000 });
const file = () => readFileSync(spec.file, 'utf8');
const stored = () => JSON.parse(file());
const b = await G.within(launch(), 'launching Chrome').catch((e) => G.hang(e.message));
try {
  const p = G.guarded(await G.within(b.newPage({ width: 1280, height: 800 }), 'opening a page'));
  await p.goto(url);
  const until = (what, cond) => p.evaluate(`new Promise((ok, no) => { const t0 = Date.now(); const tick = () => { let v = false; try { v = (${cond}); } catch {} if (v) ok(true); else if (Date.now() - t0 > 20000) no(new Error(${JSON.stringify('waiting for ' + what)})); else setTimeout(tick, 50); }; tick(); })`);
  const diag = () => p.evaluate(() => ({ st: RVW.st ? { on: RVW.st.on, mine: RVW.st.mine, drafts: (RVW.st.drafts || []).length, suggested: (RVW.st.suggested || []).length, case: RVW.st.case } : null,
    screen: rvwScreen(), es: document.querySelectorAll('#wt-es .wt-note[data-draft]').length, esHidden: document.getElementById('wt-es') && document.getElementById('wt-es').hidden,
    row: typeof current === 'function' && current() ? current().key : null, toast: document.getElementById('toast').textContent.slice(0, 120), tray: document.getElementById('wt-tray') && document.getElementById('wt-tray').hidden })).catch(() => null);
  globalThis.__diag = diag;
  const ids = spec.ids;
  const all = Object.values(ids);
  await until('Home', `typeof openCase === 'function' && typeof S !== 'undefined' && !!S.lib && document.querySelectorAll('button').length > 3`);
  await p.evaluate((a) => { window.__calls = []; const call = window.rvwCall; window.rvwCall = async (body) => { const got = await call(body); window.__calls.push({ op: body.op, got }); return got; }; }, 0);
  await p.evaluate((a) => openCase(a.path), { path: spec.juno });
  // the passage the drafts are on, stepped to as Next steps to one
  await until('the case open', `typeof current === 'function' && !!current() && S.stops.length > 3`);
  out.landed = await p.evaluate((a) => { const i = S.stops.findIndex((k) => S.flat[k].key === `${a.sheet}:${a.row}`); if (i < 0) return false; S.at = i; drawTurn(); return true; }, { sheet: spec.sheet, row: spec.row });
  await until('the passage and the drafts', `RVW.st && RVW.st.on && (RVW.st.drafts || []).length === 2 && (RVW.st.suggested || []).length === 2 && document.querySelectorAll('#wt-es .wt-note[data-draft]').length === 4`);
  // the tray's Drafts button opens the list
  await p.evaluate(() => document.getElementById('wt-tray-drafts').click());
  await until('the tray list', `!document.getElementById('wt-tray-list').hidden && document.querySelectorAll('#wt-tray-list .wt-note[data-draft]').length === 4`);
  const where = { tray: '#wt-tray-list', passage: '#wt-es' };
  const note = (place, id) => `${where[place]} .wt-note[data-draft="${id}"]`;
  const press = (place, id, act) => p.evaluate((q) => document.querySelector(q).click(), `${note(place, id)} [data-wt="${act}"]`);
  const drawn = (place, id) => p.evaluate((q) => !!document.querySelector(q), note(place, id));
  out.drawn = await p.evaluate((sel) => ({
    tray: document.querySelectorAll(`${sel.tray} .wt-note[data-draft]`).length,
    passage: document.querySelectorAll(`${sel.passage} .wt-note[data-draft]`).length,
    buttons: document.querySelectorAll(`${sel.tray} [data-wt="edit"], ${sel.tray} [data-wt="remove"], ${sel.passage} [data-wt="edit"], ${sel.passage} [data-wt="remove"]`).length,
    agentSaid: [...document.querySelectorAll(`${sel.tray} .wt-said b`)].map((x) => x.textContent.replace(/:$/, '')).filter((x) => /Claude/.test(x)).sort(),
  }), where);
  const toastIs = () => p.evaluate(() => ({ words: document.getElementById('toast').hidden ? '' : (document.getElementById('toast').firstChild || {}).nodeValue || '', undo: !!document.querySelector('#toast .toast-undo') }));
  // A Linux browser puts the live region back before drawing its words and button.
  const removedNotice = (name) => until(`${name} removal notice with Undo`,
    `!document.getElementById('toast').hidden && document.getElementById('toast').textContent.includes(${JSON.stringify(name + ' removed.')}) && !!document.querySelector('#toast .toast-undo')`);
  const names = { mineC: 'a person\'s comment', agentC: 'an agent\'s comment', mineS: 'a person\'s suggestion', agentS: 'an agent\'s suggestion' };

  // Remove then the foot's Undo, on each draft in each place: the file is the same bytes afterwards
  out.undo = { tray: {}, passage: {} };
  for (const place of ['tray', 'passage']) {
    for (const [name, id] of Object.entries(ids)) {
      const before = file();
      await press(place, id, 'remove');
      await until(`${name} gone from the ${place}`, `!document.querySelector(${JSON.stringify(note(place, id))}) && !RVW.st.drafts.concat(RVW.st.suggested).some((d) => d.id === ${JSON.stringify(id)})`);
      const gone = !stored().drafts.concat(stored().suggestions).some((d) => d.id === id);
      await removedNotice(name.endsWith('C') ? 'Comment' : 'Suggestion');
      const toast = await toastIs();
      await p.evaluate(() => document.querySelector('#toast .toast-undo').click());
      await until(`${name} drawn again in the ${place}`, `!!document.querySelector(${JSON.stringify(note(place, id))})`);
      const after = file();
      const d = await p.evaluate((i) => RVW.st.drafts.concat(RVW.st.suggested).find((x) => x.id === i), id);
      out.undo[place][names[name]] = { gone, toast: /removed/.test(toast.words) && toast.undo, same: after === before, drawn: await drawn(place, id) && !!d && (name.startsWith('agent') ? d.tool === 'Claude Code' : !d.tool) };
    }
  }

  // Edit: the words open in place, Cancel writes nothing, Save changes that draft alone
  const words = (id) => { const s = stored(); return [...s.drafts, ...s.suggestions].find((d) => d.id === id); };
  out.edit = {};
  for (const place of ['tray', 'passage']) {
    const id = place === 'tray' ? ids.mineC : ids.mineS;
    const others = all.filter((x) => x !== id);
    const before = file();
    const beforeOthers = JSON.stringify(others.map((x) => words(x)));
    await press(place, id, 'edit');
    const box = place === 'tray' ? 'wt-edit-l' : 'wt-edit-e';
    await until('the edit box', `!!document.getElementById('${box}')`);
    const boxOpen = await p.evaluate((i) => document.getElementById(i).value.length > 0, box);
    await p.evaluate((i) => { document.getElementById(i).value = 'typed and cancelled'; }, box);
    await p.evaluate((q) => document.querySelector(q).click(), `${where[place]} [data-wt="edit-cancel"]`);
    await until('the box gone', `!document.getElementById('${box}')`);
    const cancelSame = file() === before;
    const text = place === 'tray' ? 'My comment, reworded in the tray' : 'My wording, reworded under the passage';
    await press(place, id, 'edit');
    await until('the edit box', `!!document.getElementById('${box}')`);
    await p.evaluate((a) => { document.getElementById(a.box).value = a.text; }, { box, text });
    await p.evaluate((q) => document.querySelector(q).click(), `${where[place]} [data-wt="edit-save"]`);
    await until('saved', `RVW.st.drafts.concat(RVW.st.suggested).some((d) => d.id === ${JSON.stringify(id)} && (d.text === ${JSON.stringify(text)} || d.suggested === ${JSON.stringify(text)})) && !document.getElementById('${box}')`);
    const now = words(id);
    out.edit[place] = { boxOpen, cancelSame, saved: !!now && now.text === text, othersSame: JSON.stringify(others.map((x) => words(x))) === beforeOthers,
      idKept: !!now && now.id === id };
  }
  // a person's Save over an agent's comment clears its mark
  await press('tray', ids.agentC, 'edit');
  await until('the edit box', `!!document.getElementById('wt-edit-l')`);
  await p.evaluate(() => { document.getElementById('wt-edit-l').value = 'The person\'s own words over the agent\'s'; });
  await p.evaluate(() => document.querySelector('#wt-tray-list [data-wt="edit-save"]').click());
  await until('saved over the agent', `RVW.st.drafts.some((d) => d.id === ${JSON.stringify(ids.agentC)} && d.text.startsWith('The person'))`);
  out.edit.marks = { agentC: words(ids.agentC).tool, mineC: words(ids.mineC).tool || '' };

  // an Undo whose draft is back already is refused in the foot's line, the file untouched
  await press('tray', ids.mineC, 'remove');
  await until('removed', `!RVW.st.drafts.some((d) => d.id === ${JSON.stringify(ids.mineC)})`);
  await removedNotice('Comment');
  const was = await p.evaluate(() => { const c = window.__calls.filter((x) => x.op === 'draft_remove').pop(); if (!c) throw new Error('no removal was recorded'); return c.got.was; });
  await p.evaluate((w) => rvwCall(Object.assign({ op: 'draft_restore', draft_kind: 'comment', was: w }, rvwBody())), was);
  const afterFirst = file();
  await p.evaluate(() => document.querySelector('#toast .toast-undo').click());
  await until('the refusal', `!document.getElementById('toast').hidden && /No draft/.test(document.getElementById('toast').textContent)`);
  const said = await p.evaluate(() => document.getElementById('toast').firstChild.nodeValue || document.getElementById('toast').textContent);
  await rvwSettle(p);
  out.refuse = { said, same: file() === afterFirst, undo: await p.evaluate(() => !!document.querySelector('#toast .toast-undo')),
    drawnOnce: await p.evaluate((i) => document.querySelectorAll(`#wt-tray-list .wt-note[data-draft="${i}"]`).length === 1, ids.mineC) };

  // an Undo refused because the participant's workbook is not on this Mac yet (an iCloud placeholder in its place), a
  // state that mends by waiting, says so with its Undo again, writes nothing, and that Undo pressed once the workbook is
  // there puts the draft back, once (draftundo3)
  const beforeS = file();
  await press('passage', ids.mineS, 'remove');
  await until('the suggestion removed', `!RVW.st.suggested.some((d) => d.id === ${JSON.stringify(ids.mineS)})`);
  await removedNotice('Suggestion');
  const removedS = file();
  const book = readFileSync(spec.book);
  renameSync(spec.book, spec.aside);
  writeFileSync(spec.placeholder, '');
  let unread;
  try {
    await p.evaluate(() => document.querySelector('#toast .toast-undo').click());
    await until('the unreadable refusal', `!document.getElementById('toast').hidden && /just now/.test(document.getElementById('toast').textContent)`);
    unread = await p.evaluate(() => ({ said: document.getElementById('toast').firstChild.nodeValue || '', undo: !!document.querySelector('#toast .toast-undo') }));
    unread.same = file() === removedS;
  } finally {
    rmSync(spec.placeholder, { force: true });
    if (existsSync(spec.aside)) renameSync(spec.aside, spec.book);
  }
  await rvwSettle(p);
  unread.undoStill = await p.evaluate(() => !!document.querySelector('#toast .toast-undo'));
  await p.evaluate(() => document.querySelector('#toast .toast-undo').click());
  await until('the suggestion back', `RVW.st.suggested.some((d) => d.id === ${JSON.stringify(ids.mineS)}) && !!document.querySelector(${JSON.stringify(note('passage', ids.mineS))})`);
  unread.back = file() === beforeS;
  unread.drawnOnce = await p.evaluate((q) => document.querySelectorAll(q).length === 1, note('passage', ids.mineS));
  unread.undoAfter = await p.evaluate(() => !!document.querySelector('#toast .toast-undo'));
  out.unread = unread;

  // a torn workbook with its recovery copy beside it will not mend by waiting: Undo says the recovery line, with no
  // Undo to press again, and writes nothing (draftundo3 round 4)
  await press('passage', ids.mineS, 'remove');
  await until('the suggestion removed again', `!RVW.st.suggested.some((d) => d.id === ${JSON.stringify(ids.mineS)})`);
  await removedNotice('Suggestion');
  const removedT = file();
  let torn;
  try {
    writeFileSync(spec.book, book.subarray(0, Math.floor(book.length / 2)));
    mkdirSync(dirname(spec.copy), { recursive: true });
    writeFileSync(spec.copy, book);
    await p.evaluate(() => document.querySelector('#toast .toast-undo').click());
    await until('the recovery line', `!document.getElementById('toast').hidden && !/removed/.test(document.getElementById('toast').textContent)`);
    await rvwSettle(p);
    torn = await p.evaluate(() => ({ said: document.getElementById('toast').firstChild.nodeValue || '', undo: !!document.querySelector('#toast .toast-undo') }));
    torn.same = file() === removedT;
  } finally {
    writeFileSync(spec.book, book);
    rmSync(spec.copy, { force: true });
  }
  out.torn = torn;

  // iCloud's copy `<stem> 2.xlsx` standing where the workbook went: wbguard's own line, with no Undo again (round 5)
  await rvwSettle(p);
  await p.evaluate((w) => rvwCall(Object.assign({ op: 'draft_restore', draft_kind: 'suggestion', was: w.was, was_at: w.was_at }, rvwBody())),
    await p.evaluate(() => window.__calls.filter((x) => x.op === 'draft_remove').pop().got));
  await p.evaluate(() => rvwTick());
  await until('the suggestion back for the copy check', `RVW.st.suggested.some((d) => d.id === ${JSON.stringify(ids.mineS)}) && !!document.querySelector(${JSON.stringify(note('passage', ids.mineS))})`);
  await press('passage', ids.mineS, 'remove');
  await until('the suggestion removed a third time', `!RVW.st.suggested.some((d) => d.id === ${JSON.stringify(ids.mineS)})`);
  await removedNotice('Suggestion');
  const removedC = file();
  let copied;
  try {
    renameSync(spec.book, spec.standIn);
    await p.evaluate(() => document.querySelector('#toast .toast-undo').click());
    await until('wbguard\'s line', `!document.getElementById('toast').hidden && /Rename/.test(document.getElementById('toast').textContent)`);
    await rvwSettle(p);
    copied = await p.evaluate(() => ({ said: document.getElementById('toast').firstChild.nodeValue || '', undo: !!document.querySelector('#toast .toast-undo') }));
    copied.same = file() === removedC;
  } finally {
    if (existsSync(spec.standIn)) renameSync(spec.standIn, spec.book);
  }
  out.copied = copied;
  await G.finish(b);
} catch (e) {
  out.diag = await (async () => { try { return await G.within(Promise.resolve(globalThis.__diag ? globalThis.__diag() : null), 'diag', 5000); } catch { return null; } })();
  out.error = String(e && e.message || e);
  await G.finish(b);
}
async function rvwSettle(p) { await p.evaluate(() => new Promise((r) => setTimeout(r, 400))); }
