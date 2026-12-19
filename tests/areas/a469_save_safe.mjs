// Area 469: what a board or a statement holds when the window goes (savesafe, 13 December 2026, idg-9j0 and idg-vdc).
// Driven in a headless browser on a disposable copy of the demo, waiting for the app's own state before each step: a page
// closed with a canvas not yet saved, with its save refused since the board changed under it, on a timepoint's PETs and on
// a participant's LPETs, and words typed in a statement while its save is on its way.
import { guards } from './guard.mjs';

const [, , url, executable, mode] = process.argv;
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
  const c = (name, ok, seen) => out.checks.push({ name, ok: !!ok, seen });
  // the board's file as the server holds it, read the way a second window would, with `extra` naming another canvas
  const readPage = `
    window.__read = async (extra) => {
      const route = TH.mode === 'gets' ? '/api/gets' : '/api/themes';
      const scope = TH.scope || {};
      const r = await fetch(route, { method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(Object.assign({ workbook: TH.path, board: TH.meta.id }, scope, extra || {})) });
      return r.json();
    };
    window.__card = (d, k) => (d.cards.find((x) => x.key === k) || {}).x;
    window.__until = async (test, ms) => { const end = Date.now() + (ms || 6000); while (Date.now() < end) { if (await test()) return true; await new Promise((r) => setTimeout(r, 80)); } return false; };`;
  const open = async (screen) => {
    if (screen === 'PETs') {
      await click('#hp-list [data-act="pets"]');
      await wait('PETs board', () => TH.live && !TH.busy && TH.meta && TH.mode !== 'gets');
    } else if (screen === 'GETs') {
      await click('#th-step-gets');
      await wait('GETs board', () => TH.live && !TH.busy && TH.meta && TH.mode === 'gets' && !TH.lpets);
    }
    await p.evaluate(readPage);
  };
  // a card moved and its save not yet sent, as when the window goes within the 300 ms: the debounce is stopped, the
  // window is told it is going the way the page is told by the browser and by the app's window, and the file is read
  const moveAndGo = async (name, extra) => {
    const moved = await p.evaluate(async () => {
      const k = Object.keys(TH.v.cards)[0];
      TH.v.cards[k].x += 55;
      thSoon();
      clearTimeout(TH.saveTimer);
      TH.saveTimer = null;
      const ask = new Event('beforeunload', { cancelable: true });
      window.dispatchEvent(ask);
      return { k, mine: Math.round(TH.v.cards[k].x), asked: ask.defaultPrevented };
    });
    c(name + ': a window closed with the canvas not saved is asked about it', moved.asked, moved);
    await p.evaluate(() => window.dispatchEvent(new Event('pagehide')));
    const seen = await p.evaluate(async (m) => {
      const ok = await window.__until(async () => window.__card(await window.__read(), m.k) === m.mine);
      return { ok, file: window.__card(await window.__read(), m.k), mine: m.mine };
    }, moved);
    c(name + ': the canvas is saved as the window goes, to the board it is on', seen.ok, seen);
    // the page did not go, so it takes the version the close wrote, as a page opened again would
    await p.evaluate(async () => { TH.meta.v = (await window.__read()).version.v; TH.dirty = false; });
  };
  // Both windows start from one version. Hold the first window's unsaved edit while the other saves:
  // a clean window could refresh to the other version during the read and then rightly save without a refusal.
  const staleThenGo = async (name, history) => {
    const before = await p.evaluate(async () => {
      const route = TH.mode === 'gets' ? '/api/gets-save' : '/api/themes-save';
      const body = structuredClone(thBody(thLiveV(), Object.assign({}, TH.meta)));
      const other = Object.keys(body.cards)[1];
      body.cards[other].x += 77;
      body.cards[other].y += 3;
      const k = Object.keys(TH.v.cards)[0];
      TH.v.cards[k].x += 55;
      thSoon();
      clearTimeout(TH.saveTimer);
      TH.saveTimer = null;
      const mine = { k, mine: Math.round(TH.v.cards[k].x) };
      await api(route, { workbook: TH.path, version: body });
      const d = await window.__read();
      return { other, otherX: window.__card(d, other), kept: (d.history || []).filter((h) => h.kind === 'reload_kept').length,
        mine, base: body.v, local: TH.meta.v, saved: d.version.v };
    });
    const mine = before.mine;
    c(name + ': the local edit still has the earlier version', !!before.base && before.local === before.base
      && !!before.saved && before.saved !== before.local, before);
    await p.evaluate(() => thSoon());
    await wait('the refused save', () => !!TH.stale);
    const asked = await p.evaluate(() => { const e = new Event('beforeunload', { cancelable: true }); window.dispatchEvent(e); return e.defaultPrevented; });
    c(name + ': a window closed over a refused save is asked about the canvas', asked, asked);
    const saved = await p.evaluate(() => distilSavePending());
    c(name + ': the way out does not take a refused save for a saved one', saved === false, saved);
    // Export over the refused save says why it did not go on
    const said = await p.evaluate(async () => {
      $('toast').hidden = true;
      // the transcript's Export needs a passage screen's data, which the board's own page has not read: a stand-in
      const had = S.data;
      if (!had) S.data = { path: TH.path };
      await esExportGo('md');
      if (!had) S.data = had;
      return toastWords;
    });
    // Linux temporarily detaches the live region for Orca. Check the actual visible line once it returns.
    await wait('the refused export warning', () => !$('toast').hidden && $('toast').textContent === 'Not saved');
    c(name + ': Export over a refused save says it is not saved', said === 'Not saved', said);
    await p.evaluate(() => window.dispatchEvent(new Event('pagehide')));
    const seen = await p.evaluate(async (b) => {
      const ok = await window.__until(async () => ((await window.__read()).history || []).filter((h) => h.kind === 'reload_kept').length > b.kept);
      const d = await window.__read();
      return { ok, otherX: window.__card(d, b.other), was: b.otherX, mineOnFile: window.__card(d, Object.keys(TH.v.cards)[0]) };
    }, before);
    c(name + ': the canvas is kept in the board\'s History as the window goes', seen.ok, seen);
    c(name + ': the board itself is left as the other window saved it', seen.otherX === seen.was && seen.mineOnFile !== mine.mine, { seen, mine });
    await p.evaluate(() => thStaleReload());
    await wait('after Reload', () => !TH.stale && !TH.dirty && !TH.busy);
  };

  // a board past the 64 KB a keepalive request may carry (bigclose, 14 December 2026, idg-pjo): the board's note made long, the
  // way a full study's cards make it, so the body is over the limit; `pad` is the note's length, and the close is the same as
  // moveAndGo's with only pagehide sent where the window never asked first (the app's shell), or with beforeunload first
  const bigAndGo = async (name, pad, asked, greek) => {
    const moved = await p.evaluate(async ([pad, greek]) => {
      TH.meta.note = (greek ? '\u03b1' : 'x').repeat(pad);
      const k = Object.keys(TH.v.cards)[0];
      TH.v.cards[k].x += 41;
      thSoon();
      clearTimeout(TH.saveTimer);
      TH.saveTimer = null;
      return { k, mine: Math.round(TH.v.cards[k].x), bytes: new Blob([thCloseBody().json]).size, keepalive: thCloseBody().keepalive };
    }, [pad, greek]);
    c(name + ': the way out knows the board is ' + (pad > 1000 ? 'over' : 'under') + ' a keepalive request\'s 64 KB', moved.keepalive === (pad < 1000) && (pad < 1000 ? moved.bytes < 65536 : moved.bytes > 65536), moved);
    if (asked) {
      const ran = await p.evaluate(async () => {
        window.dispatchEvent(new Event('beforeunload', { cancelable: true }));
        return !!TH.chain || !TH.dirty;
      });
      c(name + ': a board over the limit starts its save as the window is asked about closing', ran === (pad > 1000), ran);
    }
    const got = await p.evaluate(async () => {
      // what the browser does with a keepalive body over 64 KB: it refuses it with nothing sent
      const sent = window.__fetch0 || (window.__fetch0 = window.fetch);
      window.__refused = 0;
      window.fetch = (u, o) => {
        if (o && o.keepalive && new Blob([o.body]).size > 65536) { window.__refused++; return Promise.reject(new TypeError('keepalive body over 64 KB')); }
        return sent(u, o);
      };
      window.dispatchEvent(new Event('pagehide'));
      return true;
    });
    const seen = await p.evaluate(async (m) => {
      const ok = await window.__until(async () => window.__card(await window.__read(), m.k) === m.mine, 8000);
      window.fetch = window.__fetch0;
      return { ok, file: window.__card(await window.__read(), m.k), mine: m.mine, refused: window.__refused };
    }, moved);
    c(name + ': the canvas is saved as the window goes, whatever the board\'s size', seen.ok, seen);
    await p.evaluate(async () => { TH.meta.v = (await window.__read()).version.v; TH.dirty = false; });
  };

  await p.goto(url);
  if (mode === 'big') {
    await wait('the project', () => !!document.querySelector('#hp-list [data-act="pets"]'));
    await open('PETs');
    await bigAndGo('PETs under 64 KB', 10, false);
    await bigAndGo('PETs over 64 KB, pagehide alone with no prompt', 70000, false);
    await bigAndGo('PETs over 64 KB, the window asked first', 71000, true);
    // Greek letters are two bytes each: 35,000 are under 60,000 characters and over 64 KB
    await bigAndGo('PETs over 64 KB in Greek letters (bytes, not characters)', 35000, true, true);
    // the shells' way: savePending before the page goes, a save running when another act is made
    const shell = await p.evaluate(async () => {
      TH.meta.note = 'x'.repeat(73000);
      const k = Object.keys(TH.v.cards)[0];
      TH.v.cards[k].x += 29;
      thSoon();
      window.dispatchEvent(new Event('beforeunload', { cancelable: true }));
      TH.v.cards[k].x += 13;
      thSoon();
      window.dispatchEvent(new Event('beforeunload', { cancelable: true }));
      const done = await savePending();
      const mine = Math.round(TH.v.cards[k].x);
      const ok = await window.__until(async () => window.__card(await window.__read(), k) === mine);
      return { done, ok, dirty: TH.dirty, mine, file: window.__card(await window.__read(), k) };
    });
    c('a board over 64 KB with a save running and a later act is saved whole by the shells\' way out', shell.done && shell.ok && !shell.dirty, shell);
    await p.evaluate(async () => { TH.meta.v = (await window.__read()).version.v; TH.dirty = false; });
    await open('GETs');
    await bigAndGo('GETs over 64 KB', 72000, true);
  } else if (mode === 'dogs') {
    await wait('the project', () => !!document.querySelector('#hp-list [data-act="pets"]'));
    await open('PETs');
    for (const screen of ['PETs', 'GETs']) {
      if (screen === 'GETs') await open('GETs');
      await moveAndGo(screen, null);
      await staleThenGo(screen + ' refused save');
    }
  } else if (mode === 'words') {
    // the passage's words: typed while a save is on its way
    await click('#hp-list [data-act="statements"]');
    await wait('the passage', () => !$('work').hidden && !!S.data && S.flat.length);
    const held = await p.evaluate(async () => {
      const sent = window.fetch;
      let release;
      const gate = new Promise((r) => { release = r; });
      window.fetch = (u, o) => (String(u).includes('/api/commit') ? gate.then(() => sent(u, o)) : sent(u, o));
      const row = current();
      const type = (el, words) => { el.value = words; el.dispatchEvent(new Event('input', { bubbles: true })); };
      const es = pairEls()[0].querySelector('.pair-es');
      type($('en'), 'Notes as they were sent.');
      type(es, 'The statement as it was sent.');
      const done = commit(row, false);
      await new Promise((r) => setTimeout(r, 150));
      type($('en'), 'Notes as they were sent. And more typed during the save.');
      type(es, 'The statement as it was sent. And more typed during the save.');
      release();
      await done;
      window.fetch = sent;
      return { dirty: S.dirty, rowEn: row.en, field: $('en').value, key: [row.sheet, row.row] };
    });
    c('words typed while a save is on its way leave the passage unsaved, and the passage holds what was sent', held.dirty === true
      && held.rowEn === 'Notes as they were sent.' && held.field.endsWith('during the save.'), held);
    const asked = await p.evaluate(() => { const e = new Event('beforeunload', { cancelable: true }); window.dispatchEvent(e); return e.defaultPrevented; });
    c('a window closed then is asked about the words typed during the save', asked, asked);
    const after = await p.evaluate(async (key) => {
      const saved = await distilSavePending();
      const d = await api('/api/open', { path: S.data.path });
      const r = d.sheets.flatMap((s) => s.rows).find((x) => x.sheet === key[0] && x.row === key[1]);
      return { saved, dirty: S.dirty, en: r && r.en, es: r && r.es };
    }, held.key);
    c('the way out then saves the words typed during the save', after.saved && !after.dirty
      && after.en === 'Notes as they were sent. And more typed during the save.'
      && String(after.es).includes('And more typed during the save.'), after);
    // Next: the passage stays, with the words typed while its save was on its way
    const next = await p.evaluate(async () => {
      S.at = Math.max(0, S.at - 8);
      drawTurn();
      const sent = window.fetch;
      let release;
      const gate = new Promise((r) => { release = r; });
      window.fetch = (u, o) => (String(u).includes('/api/commit') ? gate.then(() => sent(u, o)) : sent(u, o));
      const row = current();
      const at = S.at;
      const type = (el, words) => { el.value = words; el.dispatchEvent(new Event('input', { bubbles: true })); };
      type($('en'), 'Sent with Next.');
      const done = commit(row, true);
      await new Promise((r) => setTimeout(r, 150));
      type($('en'), 'Sent with Next. Typed during the save.');
      release();
      await done;
      window.fetch = sent;
      return { stayed: S.at === at && current() === row, dirty: S.dirty, field: $('en').value };
    });
    c('Next leaves the passage on its words when more was typed during its save', next.stayed && next.dirty && next.field === 'Sent with Next. Typed during the save.', next);
    // a save that moves a statement to a neighbour and redraws the fields is not words left unsaved
    const moved = await p.evaluate(async () => {
      await distilSavePending();
      const sent = window.fetch;
      const row = current();
      const other = S.flat.find((r) => r !== row && r.sheet === row.sheet);
      window.fetch = (u, o) => (!String(u).includes('/api/commit') ? sent(u, o) : sent(u, o).then(async (r) => {
        const j = await r.json();
        j.move = { row: other.row, target: {}, ref: 'x', line: 0, from: 0 };
        j.pairs = j.pairs.map((q) => Object.assign({}, q, { es: '' }));
        return new Response(JSON.stringify(j), { status: 200, headers: { 'Content-Type': 'application/json' } });
      }));
      const es = pairEls()[0].querySelector('.pair-es');
      es.value = 'A statement the neighbour takes.';
      es.dispatchEvent(new Event('input', { bubbles: true }));
      await commit(row, false);
      window.fetch = sent;
      return { dirty: S.dirty };
    });
    c('a save that moves a statement to a neighbour leaves the passage saved', moved.dirty === false, moved);
    // words typed in Notes while such a save is on its way: the moved statement is out of the fields, the words stay unsaved,
    // and the next Next sends no pair that went to the neighbour (the move itself is the server's, held by its own areas)
    const moveCase = (variant) => p.evaluate(async (variant) => {
      await distilSavePending();
      drawPairs([{ es: '', kq: '' }]);
      hideStale();
      S.dirty = false;
      const sent = window.fetch;
      const row = current();
      const other = S.flat.find((r) => r.i > row.i && r.sheet === row.sheet && !r.other);
      let release;
      const gate = new Promise((r) => { release = r; });
      const bodies = [];
      let first = true;
      window.fetch = (u, o) => {
        if (!String(u).includes('/api/commit')) return sent(u, o);
        bodies.push(JSON.parse(o.body));
        if (!first) return sent(u, o);
        first = false;
        return gate.then(() => sent(u, o)).then(async (r) => {
          const j = await r.json();
          j.move = { row: other.row, target: {}, ref: 'x', line: 0, from: 0 };
          j.pairs = j.pairs.slice(1);
          return new Response(JSON.stringify(j), { status: 200, headers: { 'Content-Type': 'application/json' } });
        });
      };
      const type = (el, words) => { el.value = words; el.dispatchEvent(new Event('input', { bubbles: true })); };
      type(pairEls()[0].querySelector('.pair-es'), 'The statement the neighbour takes.');
      insertPair({ es: 'The statement that stays.', kq: '' });
      pairEls()[1].querySelector('.pair-es').dispatchEvent(new Event('input', { bubbles: true }));
      const at = S.at;
      const done = commit(row, true);
      await new Promise((r) => setTimeout(r, 150));
      if (variant === 'notes') type($('en'), 'Typed in Notes during the move save.');
      if (variant === 'insert') {
        insertPair({ es: 'Added during the save.', kq: '' }, 0);
        pairEls()[0].querySelector('.pair-es').dispatchEvent(new Event('input', { bubbles: true }));
      }
      if (variant === 'edit') type(pairEls()[0].querySelector('.pair-es'), 'The statement the neighbour takes, edited.');
      release();
      await done;
      const mid = { stayed: S.at === at, dirty: S.dirty, es: pairsNow().map((q) => q.es), en: $('en').value,
        card: !$('stale').hidden ? $('stale-pairs').textContent : '' };
      await commit(row, true);
      window.fetch = sent;
      const held = { shown: !$('stale').hidden, text: $('stale-pairs').textContent, at: S.at === at };
      staleBack();
      return { mid, held, back: pairsNow().map((q) => q.es), second: bodies[1] && bodies[1].pairs.map((q) => q.es), dirty: S.dirty };
    }, variant);
    const both = await moveCase('notes');
    c('a save that moves a statement while Notes are typed takes it out of the fields and keeps the words, and the next save does not send it back',
      both.mid.stayed && both.mid.dirty && both.mid.es.join('|') === 'The statement that stays.' && both.mid.en === 'Typed in Notes during the move save.'
      && both.second && both.second.join('|') === 'The statement that stays.', both);
    const added = await moveCase('insert');
    c('a pair added during a save that moves a statement is kept and the moved one, not the wrong one, is taken out',
      added.mid.dirty && added.mid.es.join('|') === 'Added during the save.|The statement that stays.'
      && added.second && added.second.join('|') === 'Added during the save.|The statement that stays.', added);
    const edited = await moveCase('edit');
    c('the moved statement edited during its save is shown under the card with the words, never dropped, and not sent back',
      edited.mid.stayed && edited.mid.es.join('|') === 'The statement that stays.' && edited.mid.card.includes('The statement the neighbour takes, edited.')
      && edited.second && edited.second.join('|') === 'The statement that stays.', edited);
    c('the card holding those words stays through the next save and Next, and Put my words back leaves the moved statement out',
      edited.held.shown && edited.held.at && edited.held.text.includes('Moved to the next passage')
      && edited.held.text.includes('The statement the neighbour takes, edited.') && edited.back.join('|') === 'The statement that stays.', edited);
  } else if (mode === 'lipa') {
    await wait('the project', () => !!document.querySelector('#hp-list [data-act="pets"][data-tp="2"]'));
    const t1 = async () => p.evaluate(async () => (await (await fetch('/api/themes', { method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ workbook: TH.path, board: TH.meta.id }) })).json()).version.v);
    await click('#hp-list [data-act="pets"][data-tp="2"]');
    await wait('PETs board', () => TH.live && !TH.busy && TH.meta && TH.mode !== 'gets' && TH.tp === 2);
    await p.evaluate(readPage);
    const was = await t1();
    await moveAndGo('timepoint 2 PETs', null);
    c('timepoint 1\'s board is left as it was by a close on timepoint 2', (await t1()) === was, { was, now: await t1() });
    await staleThenGo('timepoint 2 PETs refused save');
    c('timepoint 1\'s board is left as it was by a refused close on timepoint 2', (await t1()) === was, { was, now: await t1() });
  } else {
    // the participant's LPETs
    await click('#hp-list [data-act="lpets"]');
    await wait('LPETs board', () => TH.live && !TH.busy && TH.meta && TH.mode === 'gets' && TH.lpets);
    await p.evaluate(readPage);
    await moveAndGo('LPETs', null);
    await staleThenGo('LPETs refused save');
  }
  out.finished = true;
  out.errors = p.errors;
} catch (err) {
  out.failure = String(err.stack || err);
}
await G.finish(browser);
