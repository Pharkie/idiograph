// Area 490: three follow-ups to the save fixes on the statements tab (savefollow, 16 December 2026, idg-pj8, idg-r8n, idg-c8o).
// Driven in a headless browser on a disposable copy of the demo. A save that moves a statement to an earlier passage is made
// by the page's own commit with the server's answer rewritten, as area 469's, so the card that holds their words is the real one.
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
    throw Error('Waiting for ' + label);
  };
  const c = (name, ok, seen) => out.checks.push({ name, ok: !!ok, seen });
  await p.goto(url);
  await wait('the project', () => !!document.querySelector('#hp-list [data-act="statements"]'));
  // The lesson only holds a step number. Exercise it at narrow width as well as desktop.
  const lesson = await p.evaluate(() => {
    const home = S.home;
    const d = $('follow-lesson');
    const page = () => d.querySelector('.lesson-page:not([hidden])');
    const click = (what) => d.querySelector(`[data-lesson="${what}"]:not([hidden])`);
    const next = () => page().querySelector('button').click();
    const sample = () => page().textContent;
    S.home = DEMO_ID;
    try {
      followLesson();
      click('reset').click();
      const steps = [sample()];
      next();
      d.close();
      followLesson();
      steps.push(sample());
      next(); steps.push(sample());
      d.style.width = '320px';
      next(); steps.push(sample());
      const fits = d.scrollWidth <= d.clientWidth + 1;
      next(); steps.push(sample());
      next();
      const done = !$('lesson-done').hidden && sample() === steps[4];
      click('compare').click();
      const compare = sample() === steps[3];
      click('reset').click();
      return { fits, done, compare, reset: sample() === steps[0],
        thread: steps.every((v) => v.includes('at full stretch is worth more')),
        match: steps[1].includes("The dog's joy worth the worry") && steps[2].includes('Caught')
          && steps[3].includes('Mabel') && steps[3].includes('Rowan') && steps[4].includes('Changed by the dog') };
    } finally { d.close(); S.home = home; d.style.width = ''; }
  });
  c('the five-step demo resumes, compares, finishes on the GET and resets only its own step',
    Object.values(lesson).every(Boolean), lesson);
  await p.evaluate(() => document.querySelector('#hp-list [data-act="statements"]').click());
  await wait('the passage', () => !$('work').hidden && !!S.data && S.flat.length);

  // Change the words and quote in one real save. Juno's ES10 moves from 21 to 19.
  const mixed = await p.evaluate(async () => {
    const start = S.at;
    const src = rowByKey('Initial:21');
    const dst = rowByKey('Initial:19');
    const before = [moveVersion(src), moveVersion(dst)];
    const old = rowPairs(src)[0];
    const id = stmtIds(src)[0];
    S.at = src.pos;
    drawTurn();
    const text = 'Worrying while the dog enjoys the field';
    pairEls()[0].querySelector('.pair-es').value = text;
    pairEls()[0].querySelector('.pair-kq').value = 'But there is something about how much she is enjoying it.';
    S.dirty = true;
    await commit(src, false);
    const entry = S.undoStack.at(-1);
    const moved = () => rowPairs(dst).some((pair, i) => pair.es === text && stmtIds(dst)[i] === id);
    if (!entry?.move || !moved()) return { moved: false, id, refused: S.refusedWith, dirty: S.dirty, src: rowPairs(src), move: entry?.move, path: S.data.path.split('/').pop() };
    const target = rowPairs(dst)[entry.move.line];
    dst.pairs[entry.move.line].es = 'Another edit';
    let refused = false;
    try { await reverseTransfer(entry, true); } catch { refused = true; }
    dst.pairs[entry.move.line].es = target.es;
    await reverseTransfer(entry, true);
    const restored = moveVersion(src) === before[0] && moveVersion(dst) === before[1]
      && rowPairs(src)[0].es === old.es && rowPairs(src)[0].kq === old.kq;
    await reverseTransfer(entry, false);
    const redone = moved();
    await reverseTransfer(entry, true);
    S.at = start;
    drawTurn();
    return { moved: true, refused, restored, redone };
  });
  c('a reworded statement moves with its quote, refuses stale undo and reverses both edits together',
    mixed.moved && mixed.refused && mixed.restored && mixed.redone, mixed);

  // helpers in the page
  await p.evaluate(`
    window.__real = window.fetch;
    window.__calls = [];
    window.__type = (el, words) => { el.value = words; el.dispatchEvent(new Event('input', { bubbles: true })); };
    window.__wait = (ms) => new Promise((r) => setTimeout(r, ms));
    // the passage with one empty pair, nothing held, the undo stacks empty, a clean fetch
    window.__reset = async () => {
      window.fetch = window.__real;
      window.__calls = [];
      await distilSavePending();
      hideStale();
      S.undoStack = []; S.redoStack = [];
      // the page's versions as the server holds them, after a save another window made
      const open = await api('/api/open', { path: S.data.path });
      S.data.numbers = open.numbers;
      for (const r of open.sheets.flatMap((sh) => sh.rows)) {
        const mine = S.flat.find((x) => x.sheet === r.sheet && x.row === r.row);
        if (mine) mine.v = r.v;
      }
      if (S.at < 3) S.at = 3;
      drawTurn();
      drawPairs([{ es: '', kq: '' }]);
      S.dirty = false;
      $('toast').hidden = true;
      toastWords = '';
    };
    // a save that moves a statement to a neighbour: the page's own commit, the server's answer rewritten to say the first
    // pair went; \`during\` types while the save is on its way; the card that holds their words is left on screen
    window.__hold = async (during) => {
      await window.__reset();
      const row = current();
      const other = S.flat.find((r) => r !== row && r.sheet === row.sheet);
      let release;
      const gate = new Promise((r) => { release = r; });
      let first = true;
      window.fetch = (u, o) => {
        if (!String(u).includes('/api/commit')) return window.__real(u, o);
        window.__calls.push(JSON.parse(o.body));
        if (!first) return window.__real(u, o);
        first = false;
        return gate.then(() => window.__real(u, o)).then(async (r) => {
          const j = await r.json();
          j.move = { row: other.row, target: {}, ref: 'x', line: 0, from: 0 };
          j.pairs = j.pairs.slice(1);
          return new Response(JSON.stringify(j), { status: 200, headers: { 'Content-Type': 'application/json' } });
        });
      };
      window.__type(pairEls()[0].querySelector('.pair-es'), 'The statement the neighbour takes.');
      window.__type(pairEls()[0].querySelector('.pair-kq'), 'neighbour quote');
      insertPair({ es: 'The statement that stays.', kq: '' });
      pairEls()[1].querySelector('.pair-es').dispatchEvent(new Event('input', { bubbles: true }));
      const done = commit(row, false);
      await window.__wait(150);
      during();
      release();
      await done;
      window.fetch = window.__real;
      return { row: row.key, at: S.at, other: other.key };
    };
    window.__state = () => ({ at: S.at, shown: !$('stale').hidden, held: !!(S.stale && S.stale.holds), mine: !!(S.stale && S.stale.mine),
      said: toastWords, text: $('stale-pairs').textContent, notes: $('stale-notes').textContent, dirty: S.dirty });
  `);
  const edit = `() => {
    window.__type(pairEls()[0].querySelector('.pair-es'), 'The statement the neighbour takes, edited.');
  }`;

  // ── idg-pj8: the card holding their words
  await p.evaluate(`window.__hold(${edit})`);
  const a0 = await p.evaluate(() => window.__state());
  c('a save that moves a statement while they edit it holds their words under a card', a0.shown && a0.held && a0.text.includes('edited.'), a0);
  const leave = await p.evaluate(async () => {
    const data = S.data;
    const event = new Event('beforeunload', { cancelable: true });
    window.dispatchEvent(event);
    const library = await toLibraryNow();
    const pending = await distilSavePending();
    const reopen = startCase(data);
    return { library, pending, reopen, warned: event.defaultPrevented, held: holdsWords() };
  });
  c('Library, changing participant, refreshing and closing the window all guard the held words',
    leave.library === false && leave.pending === false && leave.reopen === false && leave.warned && leave.held, leave);
  const goes = await p.evaluate(async () => {
    const at = S.at;
    const to = at > 0 ? at - 1 : at + 1;
    await goTo(to);
    const first = Object.assign(window.__state(), { stayed: S.at === at, line: toastWords === t('distil.save.words_held') });
    toastWords = '';
    await goTo(to);
    const again = Object.assign(window.__state(), { stayed: S.at === at, line: toastWords === t('distil.save.words_held') });
    await staleBack();
    await goTo(to);
    return { first, again, after: Object.assign(window.__state(), { moved: S.at === to }) };
  });
  c('a click to another passage stays on the passage with a line while the card holds their words, the words under the card',
    goes.first.stayed && goes.first.line && goes.first.shown && goes.first.text.includes('edited.'), goes.first);
  c('the same click again stays and says so again: nothing lets the words go but saving or putting them back',
    goes.again.stayed && goes.again.line && goes.again.shown && goes.again.text.includes('edited.'), goes.again);
  c('with the words put back the move goes, the way a move off typed words goes once they are saved', goes.after.moved && !goes.after.shown, goes.after);

  await p.evaluate(`window.__hold(${edit})`);
  const undo = await p.evaluate(async () => {
    const entry = S.undoStack[S.undoStack.length - 1];
    const at = S.at;
    window.__calls = [];
    window.fetch = (u, o) => { window.__calls.push([String(u), o && o.body ? JSON.parse(o.body) : null]); return window.__real(u, o); };
    const out = [];
    for (let k = 0; k < 2; k += 1) {
      toastWords = '';
      await undoStep(true);
      out.push(Object.assign(window.__state(), { stayed: S.at === at, line: toastWords === t('distil.save.words_held'),
        kept: S.undoStack[S.undoStack.length - 1] === entry, writes: window.__calls.filter((x) => String(x[0]).includes('/api/commit')).length }));
    }
    window.fetch = window.__real;
    return out;
  });
  c('an Undo of the move stays with a line while the card holds their words, writes nothing and keeps the entry, each time',
    undo.every((u) => u.stayed && u.line && u.kept && u.writes === 0 && u.shown && u.text.includes('edited.')), undo);
  // an Undo whose entry belongs to another passage: the line is the held line, not "not saved yet", and the card stays each time
  await p.evaluate(`window.__hold(${edit})`);
  const other = await p.evaluate(async () => {
    let ran = 0;
    const row = current();
    const elsewhere = S.flat.find((r) => r.stop && r !== row && r.sheet === row.sheet);
    S.undoStack.push({ key: elsewhere.key, what: 'x', undo: async () => { ran += 1; }, redo: async () => { ran += 1; } });
    const out = [];
    for (let k = 0; k < 2; k += 1) {
      toastWords = '';
      await undoStep(true);
      out.push(Object.assign(window.__state(), { line: toastWords === t('distil.save.words_held'), ran, here: current() === row }));
    }
    return out;
  });
  c('an Undo of another passage\'s entry says the held line, never "not saved yet", does nothing and keeps the card, each time',
    other.every((u) => u.line && u.ran === 0 && u.shown && u.here && u.text.includes('edited.')), other);

  // a later save refused as changed elsewhere does not replace the card
  await p.evaluate(`window.__hold(${edit})`);
  const refused = await p.evaluate(async () => {
    const row = current();
    // another window saves the passage, so this page's version is old
    await api('/api/commit', { path: S.data.path, sheet: row.sheet, row: row.row, round: row.round, en: 'Another window ' + Math.random() + '.', v: row.v });
    window.__type($('en'), 'Typed after the card.');
    await commit(row, false);
    return Object.assign(window.__state(), { line: toastWords === t('distil.save.stale'), typed: $('en').value });
  });
  c('a later save refused as changed elsewhere leaves the card with their words and the fields as typed',
    refused.shown && refused.held && refused.text.includes('edited.') && refused.line && refused.typed === 'Typed after the card.' && refused.dirty, refused);

  // Next says why it stays
  await p.evaluate(`window.__hold(${edit})`);
  const next = await p.evaluate(async () => {
    const at = S.at;
    await commit(current(), true);
    return Object.assign(window.__state(), { stayed: S.at === at, line: toastWords === t('distil.save.words_held_next') });
  });
  c('Next stays while the card holds their words and says why in one line', next.stayed && next.line && next.shown, next);

  // Skip is Next's other face, on a passage with nothing written
  await p.evaluate(`window.__hold(${edit})`);
  const skip = await p.evaluate(async () => {
    const at = S.at;
    window.__calls = [];
    window.fetch = (u, o) => { window.__calls.push(String(u)); return window.__real(u, o); };
    toastWords = '';
    await skipTurn();
    window.fetch = window.__real;
    return Object.assign(window.__state(), { stayed: S.at === at, line: toastWords === t('distil.save.words_held_next'), calls: window.__calls.length });
  });
  c('Skip stays while the card holds their words, says why and records nothing', skip.stayed && skip.line && skip.shown && skip.calls === 0 && skip.text.includes('edited.'), skip);

  // Reload's card: a click away and Next are stopped the same
  const reload = await p.evaluate(async () => {
    await window.__reset();
    const row = current();
    window.__type($('en'), 'Typed before Reload.');
    const now = { v: row.v, es: row.es, en: row.en, kq: row.kq, pairs: row.pairs, unpaired: row.unpaired };
    showStale(row, now);
    staleReload();
    const at = S.at;
    await goTo(at > 0 ? at - 1 : at + 1);
    const click = Object.assign(window.__state(), { stayed: S.at === at, line: toastWords === t('distil.save.words_held') });
    toastWords = '';
    await commit(current(), true);
    const next = Object.assign(window.__state(), { stayed: S.at === at, line: toastWords === t('distil.save.words_held_next') });
    return { click, next };
  });
  c('Reload\'s card with their words under it is not put away by a click to another passage either',
    reload.click.stayed && reload.click.line && reload.click.shown && reload.click.notes === 'Typed before Reload.', reload.click);
  c('and Next with Reload\'s card stays and says why', reload.next.stayed && reload.next.line && reload.next.shown && reload.next.notes === 'Typed before Reload.', reload.next);

  // Reload's card used as it is meant: the words copied into the reloaded fields and Next. The save carries them, so the
  // card goes and Next goes on (review2 1a)
  const reloadCard = `(async (typed) => {
    await window.__reset();
    const row = current();
    window.__type($('en'), typed);
    const now = { v: row.v, es: row.es, en: row.en, kq: row.kq, pairs: row.pairs, unpaired: row.unpaired };
    showStale(row, now);
    staleReload();
    return row.key;
  })`;
  const merged = await p.evaluate(`(async () => {
    const key = await ${reloadCard}('Held words to copy across.');
    const at = S.at;
    const held = window.__state();
    window.__type($('en'), 'My own merge. Held words to copy across.');
    toastWords = '';
    await commit(current(), true);
    const open = await api('/api/open', { path: S.data.path });
    const was = rowByKey(key);
    const saved = open.sheets.flatMap((sh) => sh.rows.map((r) => Object.assign({ sheet: sh.name }, r))).find((r) => r.sheet === was.sheet && r.row === was.row);
    return { held, after: Object.assign(window.__state(), { moved: S.at !== at, saved: saved && saved.en }) };
  })()`);
  c('Reload\'s card, its words copied into the fields and Next: the save carries them, the card goes and Next goes on',
    merged.held.shown && merged.after.moved && !merged.after.shown && merged.after.saved === 'My own merge. Held words to copy across.', merged);

  // a short held word inside a longer saved one is not saved: "ok" in "Looking back on it." keeps the card (review3 1)
  const inside = await p.evaluate(`(async () => {
    // a passage with others after it, so Next has somewhere to go
    S.at = 5;
    await ${reloadCard}('ok');
    const at = S.at;
    window.__type($('en'), 'Looking back on it.');
    toastWords = '';
    await commit(current(), true);
    const part = Object.assign(window.__state(), { stayed: S.at === at, line: toastWords === t('distil.save.words_held_next') });
    window.__type($('en'), 'Looking back on it, ok.');
    await commit(current(), true);
    return { part, whole: Object.assign(window.__state(), { moved: S.at !== at }) };
  })()`);
  c('a held word found only inside a longer saved word ("ok" in "Looking") keeps the card, Next staying with its line',
    inside.part.stayed && inside.part.shown && inside.part.line && inside.part.notes === 'ok', inside.part);
  c('and the same word saved whole puts the card away and Next goes on', inside.whole.moved && !inside.whole.shown, inside.whole);

  // a click to another passage saves typed words first, as any move does: with the held words in them the card goes and the
  // move goes, and with other words the save stands and the move stays with the held line
  const clicks = await p.evaluate(`(async () => {
    await ${reloadCard}('Held words for a click.');
    let at = S.at;
    let to = at > 0 ? at - 1 : at + 1;
    window.__type($('en'), 'Other words first.');
    toastWords = '';
    await goTo(to);
    const other = Object.assign(window.__state(), { stayed: S.at === at, line: toastWords === t('distil.save.words_held') });
    window.__type($('en'), 'Other words first. Held words for a click.');
    await goTo(to);
    const carried = Object.assign(window.__state(), { moved: S.at === to });
    return { other, carried };
  })()`);
  c('a click away with other words typed saves them and stays with the held line, the card kept',
    clicks.other.stayed && clicks.other.line && clicks.other.shown && !clicks.other.dirty, clicks.other);
  c('a click away with the held words copied into the fields saves them, puts the card away and goes',
    clicks.carried.moved && !clicks.carried.shown && !clicks.carried.dirty, clicks.carried);

  // Put my words back over words saved since the card appeared asks first, and Cancel leaves the saved words in the fields
  const putBack = await p.evaluate(`(async () => {
    await ${reloadCard}('Old words typed before Reload.');
    const asked = [];
    let answer = false;
    window.confirm = (m) => { asked.push(m); return answer; };
    window.__type($('en'), 'Merged words saved after the card.');
    await commit(current(), false);
    const saved = window.__state();
    await staleBack();
    const kept = Object.assign(window.__state(), { field: $('en').value, asked: asked.slice() });
    answer = true;
    await staleBack();
    const back = Object.assign(window.__state(), { field: $('en').value, asked: asked.length });
    // and with the fields as the card found them nothing is asked
    await ${reloadCard}('Words held, fields untouched.');
    asked.length = 0;
    await staleBack();
    const plain = Object.assign(window.__state(), { field: $('en').value, asked: asked.length });
    return { saved, kept, back, plain, ask: t('distil.save.put_back_ask') };
  })()`);
  c('a save that goes through with other words in the fields leaves the card, the held words not in what was saved',
    putBack.saved.shown && !putBack.saved.dirty, putBack.saved);
  c('Put my words back over words saved since asks first, and Cancel keeps the saved words and the card',
    putBack.kept.asked.length === 1 && putBack.kept.asked[0] === putBack.ask && putBack.kept.field === 'Merged words saved after the card.' && putBack.kept.shown, putBack.kept);
  c('and OK puts the held words back, unsaved, the card away',
    putBack.back.field === 'Old words typed before Reload.' && !putBack.back.shown && putBack.back.dirty, putBack.back);
  c('Put my words back over fields unchanged since the card asks nothing',
    putBack.plain.asked === 0 && putBack.plain.field === 'Words held, fields untouched.' && !putBack.plain.shown, putBack.plain);

  // Let my words go: a second plain button, on the researcher's own say, and then the way on is open (review2 1b)
  await p.evaluate(`window.__hold(${edit})`);
  const letGo = await p.evaluate(async () => {
    const asked = [];
    let answer = false;
    window.confirm = (m) => { asked.push(m); return answer; };
    const button = $('stale-drop');
    const visible = !!button && button.offsetParent !== null && button.textContent.trim() === 'Let my words go';
    const before = fieldsNow();
    button.click();
    await window.__wait(50);
    const cancelled = Object.assign(window.__state(), { asked: asked.length });
    answer = true;
    button.click();
    await window.__wait(50);
    const gone = Object.assign(window.__state(), { asked: asked.slice(), same: fieldsNow() === before });
    const at = S.at;
    const to = at > 0 ? at - 1 : at + 1;
    await goTo(to);
    return { visible, cancelled, gone, moved: S.at === to, ask: t('distil.save.let_go_ask') };
  });
  c('the card has Let my words go beside Put my words back, and Cancel on its question keeps the card and the words',
    letGo.visible && letGo.cancelled.asked === 1 && letGo.cancelled.shown && letGo.cancelled.text.includes('edited.'), letGo);
  c('OK lets the held words go, the fields as they were, and the move off the passage goes',
    !letGo.gone.shown && letGo.gone.same && letGo.gone.asked[1] === letGo.ask && letGo.moved, letGo);

  // an Undo of an entry on a turn that is not a stop (an interviewer note) never leaves the passage, so it goes on (review2 2)
  await p.evaluate(`window.__hold(${edit})`);
  const note = await p.evaluate(async () => {
    let ran = 0;
    const row = current();
    // the demo's interviewer turns are not in the passages' list, so one of another passage's rows stands in for one, as
    // a turn that is not a stop, for the length of the Undo
    const turn = S.flat.find((r) => !r.stop) || S.flat.find((r) => r !== row && r.sheet === row.sheet);
    const was = turn.stop;
    turn.stop = false;
    S.undoStack.push({ key: turn.key, fieldless: true, what: 'x', undo: async () => { ran += 1; }, redo: async () => { ran += 1; } });
    toastWords = '';
    try { await undoStep(true); } finally { turn.stop = was; }
    return Object.assign(window.__state(), { ran, here: current() === row, found: !!turn, moved: S.redoStack.length === 1 });
  });
  c('an Undo of an interviewer note\'s entry while the card holds is made, the card and the passage kept',
    note.found && note.ran === 1 && note.moved && note.here && note.shown && note.text.includes('edited.'), note);

  // an assignment and its Undo reload the case, which would put the card away: both stay with the held line
  await p.evaluate(`window.__hold(${edit})`);
  const assign = await p.evaluate(async () => {
    const seen = [];
    window.fetch = (u, o) => { seen.push(String(u)); return window.__real(u, o); };
    toastWords = '';
    await runAssign({ sheet: current().sheet, row: current().row, to: 'Someone', start: 0, end: 3 });
    const apply = Object.assign(window.__state(), { line: toastWords === t('distil.save.words_held') });
    S.undoStack.push({ anywhere: true, what: 'x', result: { id: 'x', block: { sheet: current().sheet, first: 1, before: 1, after: 1, backup: 'x' } }, undo: (e) => assignRestore(e), redo: async () => {} });
    toastWords = '';
    await undoStep(true);
    const undo = Object.assign(window.__state(), { line: toastWords === t('distil.save.words_held') });
    window.fetch = window.__real;
    return { apply, undo, rows: seen.filter((u) => /\/api\/(rows|trim|open)/.test(u)).length };
  });
  c('an assignment and the Undo of one stay with the held line while the card holds, nothing asked of the server',
    assign.apply.line && assign.apply.shown && assign.undo.line && assign.undo.shown && assign.rows === 0, assign);

  // ── idg-r8n: the moved statement, found when the count changed
  const variant = async (during) => {
    await p.evaluate(`window.__hold(${during})`);
    return p.evaluate(async () => {
      const s = window.__state();
      const mine = S.stale && S.stale.mine;
      await staleBack();
      const back = pairsNow().map((q) => q.es);
      return { s, back, moved: mine && mine.moved && mine.moved.es, unsure: mine && (mine.unsure || []).map((q) => q.es) };
    });
  };
  const byKq = await variant(`() => {
    insertPair({ es: 'Added during the save.', kq: '' }, 0);
    pairEls()[0].querySelector('.pair-es').dispatchEvent(new Event('input', { bubbles: true }));
    window.__type(pairEls()[1].querySelector('.pair-es'), 'The statement the neighbour takes, edited.');
  }`);
  c('the count changed and the moved statement edited: it is found by its quote, shown as moved and not in what is put back',
    byKq.moved === 'The statement the neighbour takes, edited.' && byKq.s.text.includes('Moved to an earlier passage')
    && byKq.back.join('|') === 'Added during the save.|The statement that stays.' && !byKq.unsure.length, byKq);
  const byEs = await variant(`() => {
    insertPair({ es: 'Added during the save.', kq: '' }, 0);
    pairEls()[0].querySelector('.pair-es').dispatchEvent(new Event('input', { bubbles: true }));
    window.__type(pairEls()[1].querySelector('.pair-kq'), 'a different quote');
  }`);
  c('the count changed and its quote edited: it is found by its words',
    byEs.moved === 'The statement the neighbour takes.' && byEs.back.join('|') === 'Added during the save.|The statement that stays.', byEs);
  const unsure = await variant(`() => {
    insertPair({ es: 'Added during the save.', kq: '' }, 0);
    pairEls()[0].querySelector('.pair-es').dispatchEvent(new Event('input', { bubbles: true }));
    window.__type(pairEls()[1].querySelector('.pair-es'), 'Both reworded.');
    window.__type(pairEls()[1].querySelector('.pair-kq'), 'and its quote');
  }`);
  c('neither its quote nor its words match: every pair is put back, nothing is dropped, and the card says one may be the moved one',
    unsure.s.text.includes('One of these may be the statement that moved to an earlier passage, where it is now') && !unsure.moved
    && unsure.back.join('|') === 'Added during the save.|Both reworded.|The statement that stays.', unsure);
  const twice = await variant(`() => {
    insertPair({ es: 'Added during the save.', kq: 'neighbour quote' }, 0);
    pairEls()[0].querySelector('.pair-es').dispatchEvent(new Event('input', { bubbles: true }));
    window.__type(pairEls()[1].querySelector('.pair-es'), 'The statement the neighbour takes, edited.');
  }`);
  c('two pairs share its quote: all are put back and the card says one may be the moved one',
    twice.s.text.includes('One of these may be the statement that moved') && !twice.moved
    && twice.back.join('|') === 'Added during the save.|The statement the neighbour takes, edited.|The statement that stays.', twice);

  // ── idg-c8o: Assign's and Trim's restore, and Redo, over a save that is refused
  const guardRestore = (what, run) => p.evaluate(async ([what, run]) => {
    await window.__reset();
    const row = current();
    await api('/api/commit', { path: S.data.path, sheet: row.sheet, row: row.row, round: row.round, en: 'Another window ' + Math.random() + '.', v: row.v });
    const seen = [];
    window.fetch = (u, o) => { seen.push([String(u), o && o.body ? JSON.parse(o.body) : null]); return window.__real(u, o); };
    window.__type($('en'), 'Typed on a passage whose save is refused.');
    let thrown = '';
    const before = S.data;
    try { await (0, eval)(run)(row); } catch (err) { thrown = err.message; }
    window.fetch = window.__real;
    return { what, thrown, dirty: S.dirty, field: $('en').value, same: S.data === before,
      writes: seen.filter((x) => /\/api\/(rows|trim)/.test(x[0]) && x[1] && x[1].op !== 'preview').map((x) => x[0] + ':' + (x[1].op || '')),
      commits: seen.filter((x) => /\/api\/commit/.test(x[0]) && x[1] && x[1].restoreMove).length };
  }, [what, run]);
  const notUndone = await p.evaluate(() => t('distil.undo.not_here_undo'));
  const typed = 'Typed on a passage whose save is refused.';
  const aRestore = await guardRestore('assign restore', `(async () => assignRestore({ result: { id: 'x', block: { sheet: current().sheet, first: 1, before: 1, after: 1, backup: 'x' } } }))`);
  c('Assign\'s restore stops over a refused save, with nothing asked of the server and the words in the fields',
    aRestore.thrown === notUndone && !aRestore.writes.length && aRestore.dirty && aRestore.field === typed && aRestore.same, aRestore);
  const tRestore = await guardRestore('trim restore', `(async () => trimRestore({ result: { id: 'x' } }))`);
  c('Trim\'s restore stops over a refused save, with nothing asked of the server and the words in the fields',
    tRestore.thrown === notUndone && !tRestore.writes.length && tRestore.dirty && tRestore.field === typed && tRestore.same, tRestore);
  const aRedo = await guardRestore('assign redo', `(async () => assignRedo({ req: { sheet: current().sheet, row: current().row, to: 'X', start: 0, end: 1 } }))`);
  c('Redo of an assignment over a refused save stops with the words in the fields and nothing assigned',
    aRedo.dirty && aRedo.field === typed && !aRedo.writes.some((w) => w.endsWith('assign')) && aRedo.same, aRedo);
  const tRedo = await guardRestore('trim redo', `(async () => trimRedo({ req: { sheet: current().sheet, row: current().row, direction: 'before' } }))`);
  c('Redo of a trim over a refused save stops with the words in the fields and nothing cut',
    tRedo.dirty && tRedo.field === typed && !tRedo.writes.length && tRedo.same, tRedo);
  const mRedo = await guardRestore('move redo', `(async (row) => reverseTransfer({ source: current().key, dest: current().key, move: { line: 0, from: 0, ref: 'x', before: '', after: '' } }, false))`);
  c('Redo of a move over a refused save stops with the words in the fields and writes no move',
    mRedo.dirty && mRedo.field === typed && mRedo.commits === 0 && mRedo.same, mRedo);

  // a busy refusal before a restore: the words stay and the line says it was busy
  const busy = await p.evaluate(async () => {
    await window.__reset();
    window.fetch = (u, o) => (String(u).includes('/api/commit')
      ? Promise.resolve(new Response(JSON.stringify({ error: 'The app is busy with another save.' }), { status: 503, headers: { 'Content-Type': 'application/json' } }))
      : window.__real(u, o));
    window.__type($('en'), 'Typed while busy.');
    S.undoStack.push({ anywhere: true, what: 'x', result: { id: 'x', block: { sheet: current().sheet, first: 1, before: 1, after: 1, backup: 'x' } }, undo: (e) => assignRestore(e), redo: async () => {} });
    toastWords = '';
    await undoStep(true);
    window.fetch = window.__real;
    return { said: toastWords, field: $('en').value, dirty: S.dirty };
  });
  c('a busy refusal before a restore keeps the words and the line still says it was busy', busy.said === 'The app is busy with another save.' && busy.field === 'Typed while busy.' && busy.dirty, busy);

  await p.evaluate(`window.fetch = window.__real`);
  out.finished = true;
  out.errors = p.errors;
} catch (err) {
  out.failure = String(err.stack || err);
}
await G.finish(browser);
