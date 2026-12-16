// Area 472: Undo never writes one passage's fields over another (undoguard, 14 December 2026, idg-b43).
// Driven in a headless browser on a disposable copy of the demo, waiting for the app's own state before each step: a quote
// put in passage B, then passage A with its save refused (the passage changed in another window) and words typed in it, then
// Undo of the quote: B is left as it was saved, A keeps its words unsaved. An ordinary Undo across passages still works.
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
  await p.evaluate(() => document.querySelector('#hp-list [data-act="statements"]').click());
  await wait('the passage', () => !$('work').hidden && !!S.data && S.flat.length);
  await p.evaluate(() => {
    window.__held = async (row) => {
      const d = await api('/api/open', { path: S.data.path });
      const r = d.sheets.flatMap((s) => s.rows).find((x) => x.sheet === row.sheet && x.row === row.row);
      return r ? { en: r.en, es: r.es, kq: r.kq } : null;
    };
    // two passages on the same sheet that take statements, B first and A after it, and the page on B
    const stops = S.stops.map((i) => S.flat[i]).filter((r) => !r.other);
    window.__B = stops[0];
    window.__A = stops[1];
    const at = (row) => { S.at = S.stops.indexOf(S.flat.indexOf(row)); drawTurn(); };
    window.__at = at;
    window.__quote = async (row, words) => {
      // as `q` does: the words in the first pair's quote, one step of undo, then the passage saved
      const el = pairEls()[0];
      const old = el.querySelector('.pair-kq').value;
      el.querySelector('.pair-kq').value = words;
      pairsChanged();
      undoPush({ key: row.key, what: 'the quote', quote: words, old, pieces: [], resaved: false, place: 0,
        undo: (e) => quotePut(e, false), redo: (e) => quotePut(e, true) });
      await commit(row, false);
    };
  });

  // 1. the ordinary case: Undo of a quote put on B, pressed on A, goes to B and takes it out; Redo puts it back
  const first = await p.evaluate(async () => {
    S.undoStack.length = 0; S.redoStack.length = 0;
    __at(__B);
    await __quote(__B, 'Quote one, put on B.');
    const saved = (await __held(__B)).kq;
    __at(__A);
    await undoStep(true);
    const undone = { on: current().key === __B.key, kq: (await __held(__B)).kq, redo: S.redoStack.length };
    await undoStep(false);
    const redone = { on: current().key === __B.key, kq: (await __held(__B)).kq };
    return { saved, undone, redone };
  });
  c('an ordinary Undo of an entry on another passage goes there and undoes it', first.saved.includes('Quote one, put on B.')
    && first.undone.on && !first.undone.kq.includes('Quote one') && first.undone.redo === 1, first);
  c('and Redo puts it back', first.redone.on && first.redone.kq.includes('Quote one, put on B.'), first);

  // 2. a quote on B, then A with its save refused and words typed in it, then Undo of the quote
  const before = await p.evaluate(async () => {
    S.undoStack.length = 0; S.redoStack.length = 0;
    __at(__B);
    await __quote(__B, 'Quote two, put on B.');
    __at(__A);
    await new Promise((r) => setTimeout(r, 50));
    // the passage changed in another window: the page's copy of it is now behind, so its save is refused
    const pairs = rowPairs(__A);
    await api('/api/commit', { path: S.data.path, sheet: __A.sheet, row: __A.row, round: __A.round, pairs, es: __A.es, en: 'Changed in another window.', kq: __A.kq, v: __A.v });
    const typed = $('en');
    typed.value = 'Words typed on A.';
    typed.dispatchEvent(new Event('input', { bubbles: true }));
    const refused = await commit(__A, false).then(() => ({ dirty: S.dirty, stale: !$('stale').hidden }));
    return { b: await __held(__B), refused, depth: S.undoStack.length };
  });
  c('a save refused on A leaves its words unsaved', before.refused.dirty && before.refused.stale, before);
  const after = await p.evaluate(async () => {
    $('toast').hidden = true;
    await undoStep(true);
    // The live region receives its words on the next frame (or the shell's
    // timer in a hidden window). A workbook read can finish before that.
    const until = Date.now() + 1500;
    while (($('toast').hidden || !$('toast').textContent) && Date.now() < until) {
      await new Promise(resolve => setTimeout(resolve, 20));
    }
    return { b: await __held(__B), on: current().key === __A.key, dirty: S.dirty, en: $('en').value,
      depth: S.undoStack.length, toast: $('toast').hidden ? '' : $('toast').textContent, want: t('distil.undo.not_here_undo'), aOnPage: __A.en };
  });
  c('Undo of an entry on B, with the save of A refused, writes nothing to B', JSON.stringify(after.b) === JSON.stringify(before.b), { before: before.b, after: after.b });
  c('and the page stays on A with its words in the field, unsaved', after.on && after.dirty && after.en === 'Words typed on A.', after);
  c('and says so in a line, with the entry still there to undo', after.toast === after.want && after.depth === before.depth, after);
  // the words on A are what the next save would write, and none of B's
  const fields = await p.evaluate(() => ({ pairs: pairsNow().map((q) => q.kq).join('|'), en: $('en').value }));
  c('A\'s fields hold no quote of B\'s', !fields.pairs.includes('Quote two'), fields);

  // 3. each of the three puts, called with the page on A, refuses on its own: the stop in undoStep is not what holds
  const direct = await p.evaluate(async () => {
    const mine = () => JSON.stringify([pairsNow(), $('en').value]);
    const theirs = async () => JSON.stringify(await __held(__B));
    const was = { fields: mine(), b: await theirs() };
    const tries = {
      pairPut: () => pairPut({ key: __B.key, place: 0, held: { es: 'A statement of B\'s.', kq: '' }, ref: '' }, true),
      quotePut: () => quotePut({ key: __B.key, what: 'the quote', quote: 'Quote two, put on B.', old: '', pieces: [], resaved: true, place: 0 }, false),
      statementPut: () => statementPut({ key: __B.key, what: 'the new pair', quote: 'Quote two, put on B.', pieces: [], resaved: true, place: 0, taken: false }, false),
    };
    const seen = {};
    for (const [name, run] of Object.entries(tries)) {
      let threw = '';
      try { await run(); } catch (e) { threw = e.message; }
      seen[name] = { threw, fieldsKept: mine() === was.fields, bKept: (await theirs()) === was.b, on: current().key === __A.key };
    }
    return { seen, line: t('distil.undo.not_here_undo') };
  });
  for (const [name, r] of Object.entries(direct.seen)) {
    c(`${name} refuses an entry of another passage, saves nothing and leaves the fields in front as they are`,
      r.threw === direct.line && r.fieldsKept && r.bKept && r.on, r);
  }
  // 4. an entry that works through the server alone is not held up by the unsaved words
  const plain = await p.evaluate(async () => {
    let ran = 0;
    undoPush({ key: __B.key, fieldless: true, what: 'the replace', undo: () => { ran += 1; }, redo: () => { ran += 10; } });
    await undoStep(true);
    return { ran, dirty: S.dirty, on: current().key === __A.key };
  });
  c('an entry that does not touch the fields goes on over an unsaved passage', plain.ran === 1 && plain.dirty, plain);

  out.finished = true;
  out.errors = p.errors;
} catch (err) {
  out.failure = String(err.stack || err);
}
await G.finish(browser);
