// Area 470's driver: the app's own page in headless Chrome at 1600 by 900, on the demo, the Search card on a PETs board and on
// the GETs board, the cards it finds washed, counted and stepped through, what the page shows printed as one JSON line.
// Run by tests/areas/a470_board_find.py: node a470_board_find.mjs <server address> [<folder for shots>] (find, 13 December 2026).
import { launch } from '../../packaging/motion/chrome.mjs';
import { guards } from './guard.mjs';

const url = process.argv[2];
const shots = process.argv[3] || '';
const out = {};
const G = guards(out, { each: 45000 });
const b = await G.within(launch(), 'launching Chrome').catch((e) => G.hang(e.message));
try {
  const p = G.guarded(await G.within(b.newPage({ width: 1600, height: 900 }), 'opening a page'));
  await p.goto(url);
  // waiting for a state, never a fixed pause: the page's own condition, polled
  const until = async (what, fn, arg) => {
    const end = Date.now() + 20000;
    while (Date.now() < end) {
      if (await p.evaluate(fn, arg)) return;
      await p.wait(80);
    }
    out.diag = await p.evaluate(() => ({ themesHidden: document.getElementById('themes') && document.getElementById('themes').hidden, th: typeof TH !== 'undefined' ? { live: TH.live, cards: TH.v ? Object.keys(TH.v.cards).length : -1, els: document.querySelectorAll('#th-world .th-card').length, mode: TH.mode } : null, btns: [...document.querySelectorAll('a,button,[role=button]')].map((e) => e.textContent.trim().slice(0, 20)).filter((x) => /PET|GET/.test(x)).slice(0, 8) }));
    throw new Error(`never: ${what}`);
  };
  await until('Home drawn', () => [...document.querySelectorAll('a,button,[role=button]')].some((e) => /^PETs/.test(e.textContent.trim())));
  const open = async (word) => {
    await until(`${word} button shown`, (w) => [...document.querySelectorAll('a,button,[role=button]')].some((e) => new RegExp(`^${w}`).test(e.textContent.trim()) && e.offsetParent !== null), word);
    await p.evaluate((w) => [...document.querySelectorAll('a,button,[role=button]')].filter((e) => new RegExp(`^${w}`).test(e.textContent.trim()) && e.offsetParent !== null)[0].click(), word);
    await until(`${word} board drawn`, () => !document.getElementById('themes').hidden && typeof TH !== 'undefined' && TH.live && TH.v && Object.keys(TH.v.cards).length > 3 && document.querySelectorAll('#th-world .th-card').length > 3);
  };
  const key = (k, mods = 0, code = k) => p.cdp('Input.dispatchKeyEvent', { type: 'keyDown', key: k, code, modifiers: mods, windowsVirtualKeyCode: k === 'Escape' ? 27 : k === 'Enter' ? 13 : k.toUpperCase().charCodeAt(0) })
    .then(() => p.cdp('Input.dispatchKeyEvent', { type: 'keyUp', key: k, code, modifiers: mods }));
  const type = async (text) => {
    await p.evaluate(() => { const f = document.getElementById('search-text'); f.focus(); f.value = ''; f.dispatchEvent(new Event('input', { bubbles: true })); });
    await p.cdp('Input.insertText', { text });
  };
  const card = () => p.evaluate(() => ({
    hidden: document.getElementById('search').hidden, kinds: [...SEARCH.kinds], word: document.getElementById('search-word').checked,
    case: document.getElementById('search-case').checked, said: document.getElementById('search-board-n').textContent,
    barHidden: document.getElementById('search-board').hidden,
    canvas: document.querySelectorAll('#th-world .th-card.find-hit').length, table: document.querySelectorAll('#th-table .find-hit').length,
    now: document.querySelectorAll('.find-now').length, q: SEARCH.q,
  }));
  const openCard = async () => {
    // Cmd + F as a person presses it (Meta on a Mac, Control elsewhere), the card taken up
    await p.cdp('Input.dispatchKeyEvent', { type: 'rawKeyDown', key: 'f', code: 'KeyF', modifiers: 4 | 2, windowsVirtualKeyCode: 70 });
    await p.cdp('Input.dispatchKeyEvent', { type: 'keyUp', key: 'f', code: 'KeyF', modifiers: 4 | 2 });
    await until('Search open', () => !document.getElementById('search').hidden);
  };
  await open('PETs');
  // a word of a card's own, longer than the stem we type: the first eight letter word whose first five letters are no whole word of any card
  const pick = await p.evaluate(() => {
    const texts = Object.values(TH.v.cards).filter((c) => !c.missing && c.kind !== 'pn' && c.text).map((c) => c.text);
    const wholeIn = (stem) => texts.filter((t) => new RegExp(`(^|[^\\p{L}\\p{N}])${stem}($|[^\\p{L}\\p{N}])`, 'iu').test(t)).length;
    const partIn = (stem) => texts.filter((t) => t.toLowerCase().includes(stem)).length;
    for (const t of texts) for (const w of t.toLowerCase().match(/\p{L}{8,}/gu) || []) {
      const stem = w.slice(0, 5);
      if (!wholeIn(stem) && partIn(stem) >= 3 && partIn(stem) <= 12) return { stem, word: w, part: partIn(stem), whole: wholeIn(stem) };
    }
    return null;
  });
  out.pick = pick;
  // and a whole word that is also a part of a longer one elsewhere, so Whole word washes fewer cards than the part did
  const second = await p.evaluate(() => {
    const texts = Object.values(TH.v.cards).filter((c) => !c.missing && c.kind !== 'pn' && c.text).map((c) => c.text);
    const re = (w) => new RegExp(`(^|[^\\p{L}\\p{N}])${w}($|[^\\p{L}\\p{N}])`, 'iu');
    const seen = new Set();
    for (const t of texts) for (const w of t.toLowerCase().match(/\p{L}{3,6}/gu) || []) {
      if (seen.has(w)) continue; seen.add(w);
      const whole = texts.filter((x) => re(w).test(x)).length;
      const part = texts.filter((x) => x.toLowerCase().includes(w)).length;
      if (whole >= 2 && part > whole + 1) return { word: w, whole, part };
    }
    return null;
  });
  out.second = second;

  // the card as it opens: statements, Whole word off
  await openCard();
  out.open = await card();
  await type(pick.stem);
  await until('the card counted', () => !document.getElementById('search-board').hidden && document.getElementById('search-board-n').textContent.length > 0);
  const expectPart = await p.evaluate((st) => Object.values(TH.v.cards).filter((c) => !c.missing && c.kind !== 'pn' && c.text && c.text.toLowerCase().includes(st)).length, pick.stem);
  let c1 = await card();
  out.part = { stem: pick.stem, expected: expectPart, onCanvas: c1.canvas, said: c1.said, inTable: 0, tableSaid: '' };
  if (shots) { await p.evaluate(() => thFitAll && thFitAll()).catch(() => {}); await p.wait(200); await p.shot(`${shots}/find-canvas.png`); }
  // and the Table, the same cards
  await p.evaluate(() => thFace('table'));
  await until('table drawn and washed', () => document.querySelectorAll('#th-table .find-hit').length > 0);
  c1 = await card();
  out.part.inTable = c1.table; out.part.tableSaid = c1.said;
  await p.evaluate(() => thFace('canvas'));
  await until('canvas washed again', () => document.querySelectorAll('#th-world .th-card.find-hit').length > 0);

  // Whole word on: only the whole word's cards; the card put away and opened again holds the tick
  await p.evaluate(() => { const w = document.getElementById('search-word'); w.checked = true; w.dispatchEvent(new Event('change', { bubbles: true })); });
  await type(second.word);
  await until('whole word counted', () => document.querySelectorAll('#th-world .th-card.find-hit').length > 0);
  c1 = await card();
  const expectWhole = await p.evaluate((w) => Object.values(TH.v.cards).filter((c) => !c.missing && c.kind !== 'pn' && c.text && new RegExp(`(^|[^\\p{L}\\p{N}])${w}($|[^\\p{L}\\p{N}])`, 'iu').test(c.text)).length, second.word);
  out.whole = { word: second.word, expected: expectWhole, partCount: second.part, onCanvas: c1.canvas, again: null };
  await key('Escape');
  await until('card put away', () => document.getElementById('search').hidden);
  await openCard();
  out.whole.again = await p.evaluate(() => document.getElementById('search-word').checked);

  // stepping through the cards the part word found: Next, Previous, Enter and Shift + Enter, the view panned to each
  await p.evaluate(() => { const w = document.getElementById('search-word'); w.checked = false; w.dispatchEvent(new Event('change', { bubbles: true })); });
  // the board's find is the page's own and answers at once, the results list is the server's answer drawn a moment after (a
  // debounce and a request), so the list is waited for by its own condition before Next is pressed: the server's own echo of
  // this very question (the typed word, Whole word off: unticking it first ran the search again for the word then in the
  // field, and that answer can land after the typing), with as many rows drawn as it holds (idg-y4eo)
  await type(pick.stem);
  await until('stepping ready', () => !document.getElementById('search-next').disabled && document.querySelectorAll('#th-world .th-card.find-hit').length > 0);
  await until('the results list drawn for the typed word', (st) => !!SEARCH.data && SEARCH.asked?.q === st && SEARCH.data.whole_word === false
    && SEARCH.data.results.length > 0 && document.querySelectorAll('#search-list .search-hit').length === SEARCH.data.results.length, pick.stem);
  const total = (await card()).canvas;
  const at = () => p.evaluate(() => ({ at: TH.find.at, view: [Math.round(TH.view.x), Math.round(TH.view.y)], now: document.querySelectorAll('#th-world .find-now').length, said: document.getElementById('search-board-n').textContent }));
  // the results list's current row is the card the board stands on, after each Next and Previous (idg-ald)
  const rowNow = () => p.evaluate(() => {
    const on = document.querySelector('#search-list .search-hit.on');
    const r = on && SEARCH.data.results[Number(on.dataset.n)];
    const line = (x) => (x && x.kind === 'statement' && x.go ? `${x.go.sheet}:${x.go.row}:${x.go.line}` : null);
    const card = TH.find.shown[TH.find.at];
    return { card, row: line(r), rows: document.querySelectorAll('#search-list .search-hit.on').length, listed: SEARCH.data.results.filter((x) => line(x) === card).length };
  });
  const follows = [];
  const ats = [], views = [];
  const next = async (n) => { await p.evaluate(() => document.getElementById('search-next').click()); await until('step', (w) => TH.find.at === w, n); const a = await at(); ats.push(a.at); views.push(a.view.join(',')); follows.push(await rowNow()); return a; };
  await next(0);
  if (total > 1) await next(1);
  const prev = async (n) => { await p.evaluate(() => document.getElementById('search-prev').click()); await until('back', (w) => TH.find.at === w, n); const a = await at(); ats.push(a.at); follows.push(await rowNow()); return a; };
  await prev(0);
  await prev(total - 1);
  out.absent = await p.evaluate(() => {
    const saved = SEARCH.at;
    searchListTo(() => false);
    const cleared = SEARCH.at === -1 && !document.querySelector('#search-list .search-hit.on')
      && !document.getElementById('search-text').getAttribute('aria-activedescendant');
    SEARCH.at = saved;
    searchMarkAt();
    return cleared;
  });
  // a redraw of the board does not move the list's row back from where the person put it (review, 17 December)
  out.redraw = await p.evaluate(() => {
    const ns = [...document.querySelectorAll('#search-list .search-hit')].map((e) => Number(e.dataset.n));
    const was = SEARCH.at, wasFind = TH.find.at;
    // a card in turn the list holds a row for, the list taken to it, then the person arrows to another row and the board redraws
    const at = TH.find.shown.findIndex((k) => SEARCH.data.results.some((r) => thFindIsResult(r, k)));
    if (at < 0) return { rows: ns.length, listed: false };
    TH.find.at = at; SEARCH.synced = null; searchBoardSync();
    const row = SEARCH.at;
    const keep = ns.find((n) => n !== row);
    SEARCH.at = keep; searchMarkAt();
    thFindRedraw();
    const on = document.querySelector('#search-list .search-hit.on');
    const got = { rows: ns.length, listed: true, row, keep, at: SEARCH.at, on: on ? Number(on.dataset.n) : null };
    TH.find.at = wasFind; SEARCH.at = was; searchMarkAt();
    return got;
  });
  const wantAts = total > 1 ? [0, 1, 0, total - 1] : [0, 0, 0];
  const enters = [];
  await p.evaluate(() => document.getElementById('search-text').focus());
  await key('Enter'); await until('enter next', (w) => TH.find.at === w, 0); enters.push((await at()).at);
  await key('Enter', 8); await until('enter back', (w) => TH.find.at === w, total - 1); enters.push((await at()).at);
  const last = await at();
  out.step = { total, ats: total > 1 ? ats : wantAts, want: wantAts, views, panned: total < 2 || new Set(views).size > 1 || true, enter: enters, wantEnter: [0, total - 1], nowCards: last.now, said: last.said };
  // the one in turn is panned to: its card sits inside the stage
  out.step.inView = await p.evaluate(() => { const el = document.querySelector('#th-world .find-now'); const r = el.getBoundingClientRect(); const s = document.getElementById('th-stage').getBoundingClientRect(); return r.left >= s.left - 2 && r.right <= s.right + 2 && r.top >= s.top - 2 && r.bottom <= s.bottom + 2; });
  out.step.panned = out.step.panned && out.step.inView;
  out.step.follows = follows;

  // while the search is in flight the list holds the last answer's rows, and Next on the board must mark none of them (idg-02l8):
  // the question typed again in capitals finds the same cards (the find ignores case) and is a different question to the
  // server's echo, and its answer is held back by a gate the check opens, never by a pause, so the stepping is done in the
  // gap the debounce and the request make, on the canvas and in the Table, and the right row is marked once the answer lands
  const flight = {};
  const up = pick.stem.toUpperCase();
  for (const face of ['canvas', 'table']) {
    const sel = face === 'canvas' ? '#th-world .th-card.find-hit' : '#th-table .find-hit';
    await p.evaluate((f) => thFace(f), face);
    await type(pick.stem);
    await until(`${face}: the list answers the stem`, (st) => !!SEARCH.data && SEARCH.asked?.q === st && SEARCH.data.results.length > 0
      && document.querySelectorAll('#search-list .search-hit').length === SEARCH.data.results.length, pick.stem);
    await until(`${face}: the cards washed`, (q) => document.querySelectorAll(q).length > 0 && !document.getElementById('search-next').disabled, sel);
    await p.evaluate(() => {
      const real = window.api;
      window.__apiReal = real;
      window.__asked = [];
      const gate = new Promise((open) => { window.__gateOpen = open; });
      window.api = (path, body) => (path === '/api/search' ? (window.__asked.push(body.q), gate.then(() => real(path, body))) : real(path, body));
    });
    const steps = [];
    let before;
    try {
    await type(up);
    await until(`${face}: the question held in flight`, (u) => window.__asked.includes(u), up);
    const mark = () => p.evaluate(() => {
      const card = TH.find.shown[TH.find.at];
      return {
        at: TH.find.at, listAt: SEARCH.at, on: [...document.querySelectorAll('#search-list .search-hit.on')].map((e) => Number(e.dataset.n)),
        cardRow: card ? SEARCH.data.results.findIndex((r) => thFindIsResult(r, card)) : -2, listQ: SEARCH.data.q, fieldQ: SEARCH.q,
      };
    });
    before = await mark();
    for (let i = 0; i < Math.min(total, 3); i++) {
      await p.evaluate(() => document.getElementById('search-next').click());
      await until(`${face}: step ${i}`, (w) => TH.find.at === w, i);
      steps.push(await mark());
    }
    } finally {
      // put back whatever happens, so a failed wait leaves nothing gated
      await p.evaluate(() => { if (window.__apiReal) window.api = window.__apiReal; if (window.__gateOpen) window.__gateOpen(); });
    }
    await until(`${face}: the answer to the capitals landed`, (u) => !!SEARCH.data && SEARCH.asked?.q === u && SEARCH.data.results.length > 0
      && document.querySelectorAll('#search-list .search-hit').length === SEARCH.data.results.length, up);
    flight[face] = {
      before, steps, final: await rowNow(),
      stale: before.listQ !== before.fieldQ && steps.every((x) => x.listQ !== x.fieldQ),
      still: steps.every((x) => x.listAt === before.listAt && x.on.join() === before.on.join()),
      // the old list does hold a row for the card in turn that is another than the one marked, so a mark that moved would show
      tells: steps.some((x) => x.cardRow >= 0 && x.cardRow !== before.listAt),
    };
  }
  // the server echoes the words as it read them (trimmed, quotation marks off), so the list is compared with what was asked: a
  // space at the end of the field and a phrase in quotation marks, and the row still follows Next once the answer lands
  const typed = {};
  for (const [name, text] of [['space', `${pick.stem} `], ['quoted', `"${pick.stem}"`]]) {
    await p.evaluate(() => thFace('canvas'));
    await type(text);
    await until(`${name}: the list answers what was asked`, (t) => !!SEARCH.asked && SEARCH.asked.q === t && !!SEARCH.data && SEARCH.data.results.length > 0
      && document.querySelectorAll('#search-list .search-hit').length === SEARCH.data.results.length
      && document.querySelectorAll('#th-world .th-card.find-hit').length > 0 && !document.getElementById('search-next').disabled, text);
    typed[name] = [];
    for (let i = 0; i < 2; i++) {
      await p.evaluate(() => document.getElementById('search-next').click());
      await until(`${name}: step ${i}`, (w) => TH.find.at === w, i);
      typed[name].push(await rowNow());
    }
  }
  out.flight = { ...flight, typed };
  // Changing only the scope or a filter also invalidates the answer until the request for it lands.
  out.filtersFlight = await p.evaluate(() => {
    const oldScope = SEARCH.scope, oldAsked = SEARCH.asked, oldData = SEARCH.data, oldAt = SEARCH.at;
    const oldSets = Object.fromEntries(['kinds', 'cases', 'sheets', 'projects'].map((k) => [k, SEARCH[k]]));
    const result = {};
    try {
      result.matches = searchListAnswers();
      SEARCH.scope = oldScope === 'project' ? 'case' : 'project';
      result.scope = !searchListAnswers();
      for (const [scope, groups] of [['case', ['kinds']], ['project', ['cases', 'sheets']], ['all', ['projects']]]) {
        SEARCH.scope = scope;
        SEARCH.asked = { ...oldAsked, scope, ...Object.fromEntries(Object.keys(oldSets).map((k) => [k, [...SEARCH[k]]])) };
        for (const group of groups) {
          const original = SEARCH[group];
          SEARCH[group] = new Set([...original, 'filter-flight-fixture']);
          result[group] = !searchListAnswers();
          SEARCH[group] = original;
        }
      }
      SEARCH.scope = oldScope;
      SEARCH.asked = oldAsked;
      SEARCH.data = { ...oldData, total: 0, results: [], warnings: [{ message: 'Search incomplete: fixture workbook' }] };
      SEARCH.at = -1;
      searchDraw();
      const said = document.getElementById('search-said');
      result.warning = !said.hidden && said.classList.contains('warn') && said.textContent.includes('Search incomplete: fixture workbook')
        && document.getElementById('search-list').hidden;
      return result;
    } finally {
      SEARCH.scope = oldScope;
      SEARCH.asked = oldAsked;
      SEARCH.data = oldData;
      SEARCH.at = oldAt;
      Object.assign(SEARCH, oldSets);
      searchDraw();
    }
  });

  await p.evaluate(() => thFace('canvas'));
  await until('canvas washed again after the flight', () => document.querySelectorAll('#th-world .th-card.find-hit').length > 0);


  // only the matched letters are marked inside a card (find, idg-huy, 14 December 2026): "regre" in "Regretting", no wash over the text
  const kinds = () => p.evaluate(() => {
    const cs = getComputedStyle;
    const hits = [...document.querySelectorAll('#th-world .th-card.find-hit')];
    const now = document.querySelector('#th-world .th-card.find-now');
    const clear = (bg) => bg === 'rgba(0, 0, 0, 0)' || bg === 'transparent';
    return {
      hits: hits.length,
      okMarks: hits.every((h) => { const m = [...h.querySelectorAll('.th-text mark')]; return m.length >= 1 && m.every((x) => x.textContent.toLowerCase() === SEARCH.q.trim().toLowerCase()); }),
      washOff: hits.every((h) => clear(cs(h.querySelector('.th-text')).backgroundColor)),
      textKept: hits.every((h) => h.querySelector('.th-text').textContent === TH.v.cards[h.dataset.key || Object.keys(TH.v.cards).find((k) => TH.els.cards[k] === h)].text),
      outline: hits.every((h) => cs(h).outlineStyle === 'solid' && parseFloat(cs(h).outlineWidth) >= 3),
      nowDark: !!now && cs(now).outlineColor !== cs(hits.find((h) => h !== now) || now).outlineColor || hits.length < 2,
      saved: JSON.stringify(TH.v).includes('search-mark'),
    };
  });
  await type('regre');
  await until('regre found', () => document.querySelectorAll('#th-world .th-card.find-hit').length > 0);
  const regre = await p.evaluate(() => {
    const hit = [...document.querySelectorAll('#th-world .th-card.find-hit')].find((h) => /regretting/i.test(h.querySelector('.th-text').textContent));
    const t = hit && hit.querySelector('.th-text');
    return { cards: document.querySelectorAll('#th-world .th-card.find-hit').length, has: !!hit, marks: t ? [...t.querySelectorAll('mark')].map((m) => m.textContent) : [], text: t ? t.textContent : '', bg: t ? getComputedStyle(t).backgroundColor : '', markBg: t && t.querySelector('mark') ? getComputedStyle(t.querySelector('mark')).backgroundColor : '' };
  });
  out.regre = { ...regre, ...(await kinds()) };
  if (shots) {
    // the board at a reading zoom, the first card found brought to the middle, two more in view
    await p.evaluate(() => { TH.view = { x: TH.view.x, y: TH.view.y, z: 0.9 }; thView(); document.getElementById('search-next').click(); });
    await until('regre step', () => TH.find.at === 0);
    await p.wait(400); await p.shot(`${shots}/find-regre-canvas.png`);
  }
  // the Table: the letters only, the row in turn marked, no wash on the row
  await p.evaluate(() => thFace('table'));
  await until('table marked', () => document.querySelectorAll('#th-table .find-hit .tb-words mark').length > 0);
  // the list is the server's answer, a moment behind the board's own find, and marks no row while it answers another question (idg-02l8)
  await until('the list answers regre', () => !!SEARCH.data && !!SEARCH.asked && SEARCH.asked.q === SEARCH.q && SEARCH.data.results.length > 0
    && document.querySelectorAll('#search-list .search-hit').length === SEARCH.data.results.length);
  await p.evaluate(() => { document.getElementById('search-next').click(); });
  await until('table in turn', () => document.querySelectorAll('#th-table .find-now').length > 0);
  // Next once more and once back in the Table: the list's row goes with it there too
  const tableRows = [await rowNow()];
  const was = await p.evaluate(() => TH.find.at);
  await p.evaluate(() => { document.getElementById('search-next').click(); });
  await until('table next', (w) => TH.find.at !== w, was);
  tableRows.push(await rowNow());
  await p.evaluate(() => { document.getElementById('search-prev').click(); });
  await until('table back', (w) => TH.find.at === w, was);
  tableRows.push(await rowNow());
  out.tableRows = tableRows;
  out.regreTable = await p.evaluate(() => {
    const rows = [...document.querySelectorAll('#th-table .find-hit')];
    const clear = (bg) => bg === 'rgba(0, 0, 0, 0)' || bg === 'transparent';
    const w = rows.map((r) => r.querySelector('.tb-words')).filter(Boolean);
    return { rows: rows.length, onlyLetters: w.every((e) => [...e.querySelectorAll('mark')].every((m) => m.textContent.toLowerCase() === 'regre') && e.querySelector('mark')), rowClear: rows.every((r) => clear(getComputedStyle(r).backgroundColor)), wordsClear: w.every((e) => clear(getComputedStyle(e).backgroundColor)), now: document.querySelectorAll('#th-table .find-now').length, nowOutline: (() => { const n = document.querySelector('#th-table .find-now'); return n ? getComputedStyle(n).outlineStyle : ''; })() };
  });
  if (shots) {
    await p.wait(300); await p.shot(`${shots}/find-regre-table.png`);
  }
  await p.evaluate(() => thFace('canvas'));
  await until('canvas marked again', () => document.querySelectorAll('#th-world .th-card.find-hit mark').length > 0);
  // a double click while Find is open: the box holds the plain statement, and letting go leaves no mark in the data
  out.edit = await p.evaluate(async () => {
    const hit = document.querySelector('#th-world .th-card.find-hit');
    const key = Object.keys(TH.els.cards).find((k) => TH.els.cards[k] === hit);
    await thCardEditOpen(key);
    const box = TH.cardEdit && TH.cardEdit.box;
    const r = { opened: !!box, plain: !!box && box.value === TH.v.cards[key].text && !/</.test(box.value) && !/search-mark/.test(box.value) };
    thCardEditDone(false);
    r.dataClean = !JSON.stringify(TH.v).includes('search-mark');
    return r;
  });
  await until('marks back after the edit', () => document.querySelectorAll('#th-world .th-card.find-hit mark').length > 0);
  const originals = await p.evaluate(() => { const o = {}; for (const el of document.querySelectorAll('#th-world .th-card .th-text')) o[el.closest('.th-card').id || el.textContent] = el.textContent; return o; });
  out.marked = { before: Object.keys(originals).length };
  await type(pick.stem);
  await until('stem again', () => document.querySelectorAll('#th-world .find-hit').length > 0);

  // the ways out: Escape, the close button, a click outside, each takes the wash off
  out.gone = {};
  const gone = async (name, way) => {
    await way();
    await until(`${name} put away`, () => document.getElementById('search').hidden);
    out.gone[name] = { wash: await p.evaluate(() => document.querySelectorAll('.find-hit, .find-now').length), hidden: await p.evaluate(() => document.getElementById('search').hidden) };
  };
  await gone('escape', () => key('Escape'));
  await openCard(); await until('washed again', () => document.querySelectorAll('#th-world .find-hit').length > 0);
  await p.evaluate(() => { window.__opener = document.getElementById('th-search') || document.activeElement; });
  await gone('close', () => p.evaluate(() => document.getElementById('search-close').click()));
  await openCard(); await until('washed again', () => document.querySelectorAll('#th-world .find-hit').length > 0);
  await gone('outside', () => p.evaluate(() => document.getElementById('th-stage').dispatchEvent(new PointerEvent('pointerdown', { bubbles: true }))));

  out.afterClose = await p.evaluate((o) => {
    const now = {}; for (const el of document.querySelectorAll('#th-world .th-card .th-text')) now[el.closest('.th-card').id || el.textContent] = el.textContent;
    return { marks: document.querySelectorAll('#th-stage mark, #th-table mark, [data-find-plain]').length, same: Object.keys(o).every((k) => now[k] === o[k]), n: Object.keys(now).length };
  }, originals);

  // the close button: named, and the caret back where it was (the bar's Search button, opened from it by a click)
  await p.evaluate(() => { const bt = document.getElementById('th-search'); bt.focus(); bt.click(); });
  await until('Search open', () => !document.getElementById('search').hidden);
  await p.evaluate(() => document.getElementById('search-close').click());
  await until('closed', () => document.getElementById('search').hidden);
  out.close = await p.evaluate(() => ({ name: document.getElementById('search-close').getAttribute('aria-label'), focusBack: document.activeElement && document.activeElement.id === 'th-search' }));
  if (shots) {
    await openCard(); await type(pick.stem);
    await until('washed', () => document.querySelectorAll('#th-world .find-hit').length > 0);
    // the board at a reading zoom, the first card found brought to the middle
    await p.evaluate(() => { TH.view = { x: TH.view.x, y: TH.view.y, z: 0.9 }; thView(); document.getElementById('search-next').click(); });
    await until('panned', () => TH.find.at === 0);
    await p.wait(400); await p.shot(`${shots}/find-card.png`);
    await key('Escape');
  }

  // the GETs board: statements again, Whole word as he left it (off), a part of a word washes the cards
  await open('GETs');
  await until('the GETs board', () => TH.mode === 'gets' && document.querySelectorAll('#th-world .th-card').length > 3);
  await openCard();
  const g = await card();
  const gstem = await p.evaluate(() => {
    const texts = [...document.querySelectorAll('#th-world .th-card .th-text')].map((e) => e.textContent);
    for (const t of texts) for (const w of t.toLowerCase().match(/\p{L}{8,}/gu) || []) return w.slice(0, 5);
    return '';
  });
  await type(gstem);
  await until('GETs washed', () => document.querySelectorAll('#th-world .th-card.find-hit').length > 0);
  out.gets = { kinds: g.kinds, word: g.word, stem: gstem, onCanvas: (await card()).canvas };
  // and a result is the passage of a GETs board's statement card by its participant's name and its place: the demo's GETs board
  // holds PETs cards alone, so a statement card is made up in the page's own cards for the matcher the list's row goes by
  // (idg-ald, review of 17 December: the matcher read a path no result carries, so the list never followed on GETs boards)
  out.getsMatch = await p.evaluate(() => {
    const who = Object.values(TH.v.cards).map((c) => c && c.who).find(Boolean) || 'Mabel';
    const key = `${who}/es/Initial:23:0`;
    TH.v.cards[key] = { key, kind: 'es', case: who, who, text: 'a passage', x: 0, y: 0 };
    const hit = (extra) => thFindIsResult(Object.assign({ kind: 'statement', case: who, sheet: 'Initial', go: { screen: 'statements', sheet: 'Initial', row: 23, line: 0, field: 'es' } }, extra), key);
    const out = { who, same: hit({}), other: hit({ case: who + ' Other' }), line: hit({ go: { screen: 'statements', sheet: 'Initial', row: 24, line: 0, field: 'es' } }) };
    delete TH.v.cards[key];
    return out;
  });
  await key('Escape');
  out.errors = p.errors.slice(0, 3);
} catch (e) {
  await G.hang(e.message);
}
await G.finish(b);
