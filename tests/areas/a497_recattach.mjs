// Area 497's driver: the app's own page in headless Chrome at 1280 by 800 on demo copies, the Add a recording and Replace
// recording card opened from the statements screen's player and from the PETs board's, each state read back as one JSON
// line. Run by tests/areas/a497_recattach.py: node a497_recattach.mjs <server address> <JSON of the fixture's paths>
// (recattach, idg-101, 17 December 2026). Every wait is for a state of the page.
import { launch } from '../../packaging/motion/chrome.mjs';
import { guards } from './guard.mjs';
import { createHash } from 'node:crypto';
import { existsSync, readdirSync, readFileSync, statSync } from 'node:fs';

const url = process.argv[2];
const spec = JSON.parse(process.argv[3]);
const out = {};
const G = guards(out, { each: 45000 });
// the files under a participant's Source and _Archive folders, each by its bytes, to compare before and after an Undo
const snap = (dir) => {
  const got = {};
  const walk = (d) => { for (const n of readdirSync(d)) { const f = `${d}/${n}`; if (statSync(f).isDirectory()) walk(f); else got[f.slice(dir.length)] = createHash('sha1').update(readFileSync(f)).digest('hex'); } };
  for (const sub of ['Source', '_Archive']) if (existsSync(`${dir}/${sub}`)) walk(`${dir}/${sub}`);
  return got;
};
const b = await G.within(launch(), 'launching Chrome').catch((e) => G.hang(e.message));
try {
  const p = G.guarded(await G.within(b.newPage({ width: 1280, height: 800 }), 'opening a page'));
  await p.goto(url);
  const until = (what, cond) => p.evaluate(`new Promise((ok, no) => { const t0 = Date.now(); const tick = () => { let v = false; try { v = (${cond}); } catch {} if (v) ok(true); else if (Date.now() - t0 > 20000) no(new Error(${JSON.stringify('waiting for ' + what)})); else setTimeout(tick, 50); }; tick(); })`);
  await until('Home', `typeof openCase === 'function' && typeof S !== 'undefined' && !!S.lib && document.querySelectorAll('button').length > 3`);
  const player = () => p.evaluate(() => {
    const el = (id) => document.getElementById(id);
    const shown = (id) => (el(id).hidden ? '' : el(id).textContent);
    return { wrap: !el('player-wrap').hidden, bar: !el('player-bar').hidden, note: el('player-note').textContent, rec: shown('player-rec'),
      recTip: el('player-rec').title, offset: shown('player-offset'), src: el('player').getAttribute('src') || '' };
  });
  const board = () => p.evaluate(() => {
    const el = (id) => document.getElementById(id);
    return { wrap: !el('th-pwrap').hidden, bar: !el('th-pbar').hidden, note: el('th-pnote').textContent,
      rec: el('th-prec').hidden ? '' : el('th-prec').textContent, src: el('th-player').getAttribute('src') || '' };
  });
  const card = () => p.evaluate(() => {
    const el = (id) => document.getElementById(id);
    return { open: !el('recattach').hidden, title: el('recattach-title').textContent, of: el('recattach-of').textContent,
      options: [...el('recattach-file').options].map((o) => o.textContent), chosen: el('recattach-file').selectedOptions[0].textContent,
      copy: el('recattach-copy').hidden ? '' : el('recattach-copy').textContent,
      keep: el('recattach-keep').hidden ? '' : el('recattach-keep').textContent,
      said: el('recattach-said').hidden ? '' : el('recattach-said').textContent,
      go: el('recattach-go').textContent, goOff: el('recattach-go').disabled, cancel: el('recattach-cancel').textContent,
      offset: el('recattach-offset').value, pick: !el('recattach-pick').hidden, chooseRoot: !!S.chooseRoot,
      labels: [...document.querySelectorAll('#recattach label')].map((l) => l.textContent) };
  });
  const click = (id) => p.evaluate((i) => document.getElementById(i).click(), id);
  const choose = (name) => p.evaluate((n) => {
    const s = document.getElementById('recattach-file');
    const o = [...s.options].find((x) => x.textContent === n);
    s.value = o ? o.value : '';
    s.dispatchEvent(new Event('change'));
    return !!o;
  }, name);
  const key = async (name) => {
    const code = { Enter: 13, Escape: 27, Tab: 9 }[name];
    for (const type of [name === 'Enter' ? 'keyDown' : 'rawKeyDown', 'keyUp']) {
      await p.cdp('Input.dispatchKeyEvent', { type, key: name, code: name, windowsVirtualKeyCode: code, text: type === 'keyDown' ? '\r' : undefined });
    }
  };
  const setOffset = (v) => p.evaluate((x) => { document.getElementById('recattach-offset').value = x; }, v);
  const toast = () => p.evaluate(() => ({ words: document.getElementById('toast').hidden ? '' : document.getElementById('toast').firstChild?.nodeValue || '',
    undo: !!document.querySelector('#toast .toast-undo') }));
  const settle = () => p.evaluate(() => new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(r))));

  // ── the statements screen, a sheet with no recording (Juno): it says so and offers Add a recording
  await p.evaluate((path) => openCase(path), spec.juno);
  await until('Juno with no recording', `document.getElementById('player-rec').textContent === 'Add a recording…' && !document.getElementById('player-rec').hidden`);
  out.junoNone = await player();
  await click('player-rec');
  await until('the card', `!document.getElementById('recattach').hidden && document.getElementById('recattach-file').options.length > 1`);
  out.addOpen = await card();
  // Cancel writes nothing and closes it
  await click('recattach-cancel');
  out.addCancelled = await card();
  await click('player-rec');
  await until('the card again', `!document.getElementById('recattach').hidden && document.getElementById('recattach-file').options.length > 1`);
  out.chose = await choose(spec.junoFile);
  await until('the copy line', `!document.getElementById('recattach-copy').hidden`);
  await p.evaluate((v) => { document.getElementById('recattach-offset').value = v; }, '1.5');
  out.addReady = await card();
  await click('recattach-go');
  await until('the player showing the new recording', `document.getElementById('player-note').textContent === ${JSON.stringify(spec.junoName)} && document.getElementById('recattach').hidden`);
  out.addDone = await player();
  out.addDoneCard = await card();
  out.addToast = await toast();

  // ── the keyboard: Enter on the button opens the card with focus on Recording, Esc leaves it alone while the copy is being
  //    made and closes it otherwise, focus back on the button
  out.keyFocus = await p.evaluate(() => { document.getElementById('player-rec').focus(); return document.activeElement.id; });
  await key('Enter');
  await until('the card by keyboard', `!document.getElementById('recattach').hidden && document.getElementById('recattach-file').options.length > 1`);
  out.keyOpen = await p.evaluate(() => ({ focus: document.activeElement.id, title: document.getElementById('recattach-title').textContent }));
  await p.evaluate(() => { RECATTACH.busy = true; });
  await key('Escape');
  await p.wait(150);
  out.keyBusy = await p.evaluate(() => ({ open: !document.getElementById('recattach').hidden, held: distilCardBusy(document.getElementById('recattach')) }));
  await p.evaluate(() => { RECATTACH.busy = false; });
  await key('Escape');
  await until('the card shut by Esc', `document.getElementById('recattach').hidden`);
  out.keyShut = await p.evaluate(() => ({ focus: document.activeElement.id, ctx: RECATTACH.ctx === null }));
  // an offset the field cannot read is refused in the card's line, never taken as 0: Replace with it cleared
  await click('player-rec');
  await until('the card', `!document.getElementById('recattach').hidden && document.getElementById('recattach-file').options.length > 1`);
  await choose(spec.junoFile);
  await until('the copy line', `!document.getElementById('recattach-copy').hidden`);
  await setOffset('');
  await click('recattach-go');
  await until('the offset refusal', `!document.getElementById('recattach-said').hidden`);
  out.noOffset = await card();
  await click('recattach-cancel');
  // Choose pressed before the list of recordings has come keeps the list (the list's request has its own token)
  await p.evaluate(() => { window.__api = window.api; window.api = (u, b) => (b && b.op === 'found'
    ? new Promise((r) => setTimeout(r, 700)).then(() => window.__api(u, b)) : window.__api(u, b)); });
  await click('player-rec');
  await p.evaluate(() => recAttachChosen());
  await until('the list after a Choose', `document.getElementById('recattach-file').options.length > 1`);
  out.racedList = await card();
  await p.evaluate(() => { window.api = window.__api; });
  await click('recattach-cancel');

  // ── a sheet with a recording (Mabel): Replace recording after its name and Offset, the card filled with the offset there now
  await p.evaluate((path) => openCase(path), spec.mabel);
  await until('Mabel with their recording', `document.getElementById('player-rec').textContent === 'Replace recording…' && document.getElementById('player-note').textContent === ${JSON.stringify(spec.mabelName)}`);
  out.mabelHas = await player();
  await click('player-rec');
  await until('the replace card', `!document.getElementById('recattach').hidden && document.getElementById('recattach-file').options.length > 1`);
  out.repOpen = await card();
  // a file that is empty is refused in the card's own line, the button held, nothing written
  await choose(spec.mabelEmpty);
  await until('the refusal', `!document.getElementById('recattach-said').hidden`);
  out.repRefused = await card();
  out.chose2 = await choose(spec.mabelFile);
  await until('the copy line', `!document.getElementById('recattach-copy').hidden && document.getElementById('recattach-said').hidden`);
  out.repReady = await card();
  await click('recattach-go');
  await until('the player showing the new recording', `document.getElementById('player-note').textContent === ${JSON.stringify(spec.mabelNew)} && document.getElementById('recattach').hidden`);
  out.repDone = await player();
  out.repToast = await toast();

  // ── the PETs board's player carries the same control (Rowan, no recording)
  await p.evaluate((path) => openThemes(path, 'work', 'Rowan'), spec.rowan);
  await until('the board', `typeof TH !== 'undefined' && TH.live && TH.path === ${JSON.stringify(spec.rowan)}`);
  await p.evaluate(() => thAudioFor('Initial'));
  await until('the board player', `document.getElementById('th-prec').textContent === 'Add a recording…' && !document.getElementById('th-prec').hidden`);
  out.boardNone = await board();
  const rowanBefore = snap(spec.rowanDir);
  await click('th-prec');
  await until('the board card', `!document.getElementById('recattach').hidden && document.getElementById('recattach-file').options.length > 1`);
  out.boardOpen = await card();
  await choose(spec.rowanFile);
  await until('the copy line', `!document.getElementById('recattach-copy').hidden`);
  await click('recattach-go');
  await until('the board player with it', `document.getElementById('th-pnote').textContent === ${JSON.stringify(spec.rowanName)} && document.getElementById('recattach').hidden`);
  out.boardDone = await board();
  out.boardToast = await toast();
  const rowanAdded = snap(spec.rowanDir);
  // the toast's Undo: the copy away, the offset away, the board's player back to none
  // first with the board's player drawn for another sheet than the card's: the Undo is done on disk and the player is left alone
  await p.evaluate(() => { document.getElementById('th-prec').dataset.sheet = 'Elsewhere'; });
  await p.evaluate(() => document.querySelector('#toast .toast-undo').click());
  await p.wait(1200);
  out.boardElsewhere = { note: await p.evaluate(() => document.getElementById('th-pnote').textContent), files: snap(spec.rowanDir) };
  await p.evaluate(() => { TH.audioSheet = null; return thAudioFor('Initial'); });
  await until('the board player after Undo', `document.getElementById('th-prec').textContent === 'Add a recording…' && document.getElementById('th-pnote').textContent === 'No recording for this sheet.'`);
  const rowanUndone = snap(spec.rowanDir);
  out.rowanUndo1 = { before: rowanBefore, added: rowanAdded, undone: rowanUndone };
  // Add again, then Replace over it with another offset, and the Undo of the Replace
  await click('th-prec');
  await until('the board card', `!document.getElementById('recattach').hidden && document.getElementById('recattach-file').options.length > 1`);
  await choose(spec.rowanFile);
  await until('the copy line', `!document.getElementById('recattach-copy').hidden`);
  await setOffset('1.5');
  await click('recattach-go');
  await until('the board player with it again', `document.getElementById('th-pnote').textContent === ${JSON.stringify(spec.rowanName)} && document.getElementById('recattach').hidden`);
  const rowanAgain = snap(spec.rowanDir);
  await click('th-prec');
  await until('the replace card', `!document.getElementById('recattach').hidden && document.getElementById('recattach-title').textContent === 'Replace recording' && document.getElementById('recattach-file').options.length > 1`);
  await choose(spec.rowanFile2);
  await until('the copy line', `!document.getElementById('recattach-copy').hidden`);
  await setOffset('4');
  await click('recattach-go');
  await until('the board player with the second', `document.getElementById('th-pnote').textContent === ${JSON.stringify(spec.rowanName2)} && document.getElementById('recattach').hidden`);
  const rowanReplaced = snap(spec.rowanDir);
  await until('the Undo on the toast', `!!document.querySelector('#toast .toast-undo')`);
  await p.evaluate(() => document.querySelector('#toast .toast-undo').click());
  await until('the board player after the second Undo', `document.getElementById('th-pnote').textContent === ${JSON.stringify(spec.rowanName)} && document.getElementById('th-prec').textContent === 'Replace recording…'`);
  out.rowanUndo2 = { again: rowanAgain, replaced: rowanReplaced, undone: snap(spec.rowanDir) };
  await settle();
  out.errors = p.errors.slice(0, 3);
} catch (e) {
  out.error = String(e && e.message || e);
  await G.hang(e.message);
}
await G.finish(b);
