// Area 477's driver: the app's own page in headless Chrome at 1400 by 900, on the demo, a stack made on a PETs board and its
// quote chosen from the Inspector and from the top card's Stack's quote button, what the page shows printed as one JSON line.
// Run by tests/areas/a477_stack_quote.py: node a477_stack_quote.mjs <server address> <top> <under,under,...> <chosen>
// (idg-j9g, 14 December 2026).
import { launch } from '../../packaging/motion/chrome.mjs';
import { guards } from './guard.mjs';

const [url, TOP, UNDER, KEY] = process.argv.slice(2);
const under = UNDER.split(',');
const out = {};
const G = guards(out, { each: 45000 });
const b = await G.within(launch(), 'launching Chrome').catch((e) => G.hang(e.message));
try {
  const p = G.guarded(await G.within(b.newPage({ width: 1400, height: 900 }), 'opening a page'));
  await p.goto(url);
  const until = async (what, fn, arg) => {
    const end = Date.now() + 20000;
    while (Date.now() < end) {
      if (await p.evaluate(fn, arg)) return;
      await p.wait(80);
    }
    throw new Error(`never: ${what}`);
  };
  const openPets = async () => {
    await until('Home drawn', () => [...document.querySelectorAll('a,button,[role=button]')].some((e) => /^PETs/.test(e.textContent.trim()) && e.offsetParent !== null));
    await p.evaluate(() => [...document.querySelectorAll('a,button,[role=button]')].filter((e) => /^PETs/.test(e.textContent.trim()) && e.offsetParent !== null)[0].click());
    await until('PETs board drawn', () => !document.getElementById('themes').hidden && typeof TH !== 'undefined' && TH.live && TH.v && document.querySelectorAll('#th-world .th-card').length > 3);
  };
  await openPets();
  // the scene: the quotes shown short, the stack made as S makes it, the top selected and in the Inspector
  const state = (a) => {
    const c = TH.els.cards[a.TOP];
    const kq = c && c.querySelector('.th-kq');
    const from = c && c.querySelector('.th-kq-from');
    const panel = document.getElementById('th-panel-body');
    const sq = panel.querySelector('.th-sq');
    const quoteOf = (k) => { const q = thCardQuote(TH.v, k); return q ? q.text : ''; };
    return {
      chosen: (TH.v.stack_quotes || {})[a.TOP] || null,
      kq: kq ? kq.textContent : '', from: from ? from.textContent : '',
      list: sq ? [...sq.querySelectorAll('[data-sqpick]')].map((x) => [x.dataset.sqpick, x.getAttribute('aria-checked')]) : [],
      head: sq ? sq.querySelector('.section-label').textContent : '',
      panelQuote: (panel.querySelector('.th-qlist .th-qtext') || {}).textContent || '',
      panelFrom: (panel.querySelector('.th-qfrom') || {}).textContent || '',
      own: quoteOf(a.TOP), key: quoteOf(a.KEY), sid: (TH.sids || {})[a.KEY], time: (thCardQuote(TH.v, a.KEY) || {}).time,
      button: !!(c && c.querySelector('.th-sqbtn')), undo: TH.undo.length,
    };
  };
  await p.evaluate((a) => {
    if (thQuotesWay() !== 'short') thQuotesSet('short');
    thStackDo(a.under, a.TOP);
    TH.sel.cards = new Set([a.TOP]); TH.sel.groups.clear(); thDrawSel(); thInspectorOpen({ kind: 'card', id: a.TOP });
  }, { TOP, under });
  await until('the Inspector lists the stack', () => !!document.querySelector('#th-panel-body .th-sq'));
  out.start = await p.evaluate(state, { TOP, KEY });
  // A: from the Inspector, a click on the chosen statement's round button
  await p.evaluate((k) => document.querySelector(`#th-panel-body [data-sqpick="${k}"]`).click(), KEY);
  await until('chosen in the Inspector', (a) => (TH.v.stack_quotes || {})[a.TOP] === a.KEY, { TOP, KEY });
  out.inspector = await p.evaluate(state, { TOP, KEY });
  // Undo puts the top's own back
  await p.evaluate(() => thUndo(true));
  out.undone = await p.evaluate(state, { TOP, KEY });
  // C: from the card, its Stack's quote button and the same list beside it
  await p.evaluate((a) => TH.els.cards[a.TOP].querySelector('.th-sqbtn').click(), { TOP });
  await until('the list over the board', () => !document.getElementById('th-kqpop').hidden && !!document.querySelector('#th-kqpop .th-sqlist'));
  out.pop = await p.evaluate((a) => ({ rows: [...document.querySelectorAll('#th-kqpop [data-sqpick]')].map((x) => x.dataset.sqpick),
    on: TH.els.cards[a.TOP].querySelector('.th-sqbtn').classList.contains('on') }), { TOP });
  await p.evaluate((k) => document.querySelector(`#th-kqpop [data-sqpick="${k}"]`).click(), KEY);
  await until('chosen from the card', (a) => (TH.v.stack_quotes || {})[a.TOP] === a.KEY, { TOP, KEY });
  out.card = await p.evaluate(state, { TOP, KEY });
  out.card.popChecked = await p.evaluate((k) => (document.querySelector(`#th-kqpop [data-sqpick="${k}"]`) || {}).getAttribute
    && document.querySelector(`#th-kqpop [data-sqpick="${k}"]`).getAttribute('aria-checked'), KEY);
  // Escape puts the list away
  await p.cdp('Input.dispatchKeyEvent', { type: 'keyDown', key: 'Escape', code: 'Escape', windowsVirtualKeyCode: 27 });
  await p.cdp('Input.dispatchKeyEvent', { type: 'keyUp', key: 'Escape', code: 'Escape' });
  out.escaped = await p.evaluate(() => document.getElementById('th-kqpop').hidden);
  // the Table carries the stack's quote on its top's row
  await p.evaluate(() => thFace('table'));
  await until('the Table drawn', (a) => !!document.querySelector(`#th-table [data-trow="${a.TOP}"]`), { TOP });
  out.table = await p.evaluate((a) => (document.querySelector(`#th-table [data-trow="${a.TOP}"] .tb-quote`) || {}).textContent || '', { TOP });
  await p.evaluate(() => thFace('canvas'));
  await until('the canvas again', (a) => !!TH.els.cards[a.TOP], { TOP });
  // the chosen statement taken out of the stack takes its quote out of the choice, and Undo puts it back
  const steps = await p.evaluate(() => TH.undo.length);
  await p.evaluate((k) => { thTakeOutDo(k); }, KEY);
  await until('taken out, one step of undo', (a) => !thStackOf(TH.v, a.TOP).includes(a.KEY) && TH.undo.length > a.steps && !TH.busy, { TOP, KEY, steps });
  out.out = await p.evaluate(state, { TOP, KEY });
  await p.evaluate(() => thUndo(true));
  await until('back in the stack', (a) => thStackOf(TH.v, a.TOP).includes(a.KEY), { TOP, KEY });
  out.back = await p.evaluate(state, { TOP, KEY });
  // saved, and read again after a reload
  await p.evaluate(() => thSave());
  await until('saved', () => !TH.dirty && !TH.chain, null);
  await p.goto(url);
  await openPets();
  out.reloaded = await p.evaluate((a) => ({ chosen: (TH.v.stack_quotes || {})[a.TOP] || null,
    from: ((TH.els.cards[a.TOP] || document).querySelector('.th-kq-from') || {}).textContent || '' }), { TOP });
  // the PET holding the top lists the stack by its quote, and a pick of it stays picked
  await p.evaluate((a) => { const gid = thParents(TH.v)[a.TOP]; TH.sel.cards.clear(); TH.sel.groups = new Set([gid]); thDrawSel(); thInspectorOpen({ kind: 'group', id: gid }); }, { TOP });
  await until('the PET in the Inspector', (k) => !!document.querySelector(`#th-panel-body [data-pick="${k}"]`), KEY);
  await p.evaluate((k) => document.querySelector(`#th-panel-body [data-pick="${k}"]`).click(), KEY);
  out.pet = await p.evaluate((a) => { const gid = thParents(TH.v)[a.TOP]; return { listed: !!document.querySelector(`#th-panel-body [data-pick="${a.KEY}"]`),
    own: !!document.querySelector(`#th-panel-body [data-pick="${a.TOP}"]`), picked: ((TH.v.picks || {})[gid] || []).includes(a.KEY) }; }, { TOP, KEY });
  // review 3: a pick kept on a statement of the stack stays in the PET's panel, to be seen and unticked, whichever quote
  // the stack carries, and the stack's row is named by its top's words
  out.picks = await p.evaluate((a) => {
    const gid = thParents(TH.v)[a.TOP];
    const listed = (k) => !!document.querySelector(`#th-panel-body [data-pick="${k}"]`);
    const picked = () => ((TH.v.picks || {})[gid] || []).slice();
    const panel = () => { TH.sel.cards.clear(); TH.sel.groups = new Set([gid]); thDrawSel(); thInspectorOpen({ kind: 'group', id: gid }); };
    const r = {};
    thSqPick(a.TOP, a.TOP); panel();
    r.ownBack = { key: listed(a.KEY), top: listed(a.TOP), picked: picked() };
    document.querySelector(`#th-panel-body [data-pick="${a.KEY}"]`).click(); panel();
    r.unticked = { key: listed(a.KEY), picked: picked() };
    document.querySelector(`#th-panel-body [data-pick="${a.TOP}"]`).click();
    thSqPick(a.TOP, a.KEY); panel();
    r.chosenAgain = { top: listed(a.TOP), key: listed(a.KEY), picked: picked(),
      words: [...document.querySelectorAll('#th-panel-body .th-qcards li')].map((x) => x.textContent), topWords: TH.v.cards[a.TOP].text,
      keyWords: TH.v.cards[a.KEY].text };
    return r;
  }, { TOP, KEY });
  // review 5: Show in passage on a stack's quote opens the passage of the statement the quote is from
  out.go = await p.evaluate((a) => {
    if (thQuotesWay() !== 'short') thQuotesSet('short');
    const was = thToPassage;
    let went = null;
    thToPassage = (k) => { went = k; };
    try { thKqOpen(a.TOP); thKqGo(); } finally { thToPassage = was; }
    return { went };
  }, { TOP });
  // review 2: a chosen statement whose quote or line has gone gives the top its own quote back on the page, and the
  // page will not choose a statement with no quote
  out.noquote = await p.evaluate((a) => {
    const other = a.under.find((k) => k !== a.KEY);
    const rows = [thRowOf(a.KEY), thRowOf(other)];
    const saved = rows.map((r) => JSON.stringify(TH.quotes[r]));
    for (const r of rows) TH.quotes[r].quotes = TH.quotes[r].quotes.filter((q) => q.key !== a.KEY && q.key !== other);
    thRender();
    const res = { shown: (thShownQuote(TH.v, a.TOP) || {}).key, from: !!TH.els.cards[a.TOP].querySelector('.th-kq-from'),
      chooses: thSetStackQuote(JSON.parse(JSON.stringify(TH.v)), a.TOP, other) };
    rows.forEach((r, i) => { TH.quotes[r] = JSON.parse(saved[i]); });
    TH.v.cards[a.KEY].missing = true;
    res.gone = (thShownQuote(TH.v, a.TOP) || {}).key;
    delete TH.v.cards[a.KEY].missing;
    thRender();
    res.back = (thShownQuote(TH.v, a.TOP) || {}).key;
    return res;
  }, { TOP, KEY, under });
  // review 8: the Table's row reads the board it is given, not the one on the canvas
  out.tableV = await p.evaluate((a) => {
    const real = TH.v;
    TH.v = Object.assign({}, real, { cards: {} });
    try { return thTableStatement(real, a.TOP); } finally { TH.v = real; }
  }, { TOP });
  // review 7: a second top's Stack's quote opened leaves the first one's button released
  const two = await p.evaluate((a) => {
    const others = Object.keys(TH.els.cards).filter((k) => k !== a.TOP && thOnCanvas(TH.v, k) && !thStackOf(TH.v, k).length && thParents(TH.v)[k]);
    thStackDo([others[1]], others[0]);
    return others[0];
  }, { TOP });
  await until('the second stack', (t2) => !TH.busy && !!(TH.els.cards[t2] && TH.els.cards[t2].querySelector('.th-sqbtn')), two);
  out.two = await p.evaluate((a) => {
    const btn = (k) => TH.els.cards[k].querySelector('.th-sqbtn');
    btn(a.TOP).click();
    const first = btn(a.TOP).classList.contains('on');
    btn(a.two).click();
    const r = { first, topOn: btn(a.TOP).classList.contains('on'), topExpanded: btn(a.TOP).getAttribute('aria-expanded'),
      twoOn: btn(a.two).classList.contains('on'), sqpop: TH.sqpop };
    thKqClose();
    return r;
  }, { TOP, two });
  out.errors = p.errors;
} catch (e) {
  out.failed = e.message;
}
await G.finish(b);
