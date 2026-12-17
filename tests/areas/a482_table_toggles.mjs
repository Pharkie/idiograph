// Area 482: Table view's Unplaced and Set aside toggles, Export and Print starting from them, Include without
// "statements", and the count's tick in Configure view (tabletoggles, 14 December 2026, idg-iv4, idg-6e0). On a disposable
// copy of the demo: three statements taken to Unplaced and two set aside on the PETs board, then the toggles, their
// words and icons at 1600 and 720, kept across a reload, Export's ticks, the Configure view ticks on PETs and on the
// statements tab, and the confetti left alone.
import { writeFileSync } from 'node:fs';
import { guards } from './guard.mjs';

const [, , url, executable, shotDir] = process.argv;
process.env.IDIOGRAPH_CHROME = executable;
const { launch } = await import('../../packaging/motion/chrome.mjs');
const out = { checks: [] };
const G = guards(out);
const browser = await G.within(launch(), 'opening Chrome', 45000).catch((e) => G.hang(e.message));
const c = (name, ok, seen) => out.checks.push({ name, ok: !!ok, seen });

async function open(width, height) {
  const p = G.guarded(await G.within(browser.newPage({ width, height }), 'opening a page'));
  p.waitFor = async (label, test, arg) => {
    const until = Date.now() + 15000;
    do {
      if (await p.evaluate(test, arg)) return;
      await p.wait(60);
    } while (Date.now() < until);
    throw Error('Waiting for ' + label);
  };
  await p.goto(url);
  await p.waitFor('the project', () => !!document.querySelector('#hp-list [data-act="statements"]'));
  return p;
}

// the PETs board part-way through: three statements out of a PET to Unplaced and two set aside, on the page alone
async function petsTable(p) {
  await p.evaluate(() => document.querySelector('#hp-list [data-act="statements"]').click());
  await p.waitFor('the passage', () => !$('work').hidden && !!S.data && S.flat.length);
  await p.evaluate(() => [...document.querySelectorAll('a,button,[role=button]')].filter((e) => /^PETs/.test(e.textContent.trim()))[0].click());
  await p.waitFor('the board', () => !!TH.live && !!TH.v && !!TH.v.groups.length);
  await p.evaluate(() => {
    const v = TH.v;
    if (!v.discarded.length) {
      const [g4, g6, g12] = ['g4', 'g6', 'g12'].map((id) => v.groups.find((g) => g.id === id));
      g4.members.splice(2, 2);
      g6.members.splice(3, 1);
      v.discarded.push(...g12.members.splice(2, 2));
    }
    thRender();
    thFace('table');
  });
  await p.waitFor('the table', () => TH.face === 'table' && !!document.querySelector('#th-table .tb-pets'));
}

const foot = (p) => p.evaluate(() => [...document.querySelectorAll('#th-table .tb-rest-head')].map((e) => e.textContent.trim()));
const state = (p) => p.evaluate(() => {
  const r = (id) => { const e = document.getElementById(id); const b = e.getBoundingClientRect(); const w = e.querySelector('.th-btn-word'); return { shown: e.getClientRects().length > 0, pressed: e.getAttribute('aria-pressed'), right: Math.round(b.right), tip: e.title, word: !!w && w.getClientRects().length > 0 }; };
  return { unplaced: r('th-tb-unplaced'), binned: r('th-tb-binned'), win: innerWidth };
});
const ticks = (p) => p.evaluate(() => {
  const m = document.getElementById('th-xmenu');
  const row = (key) => { const b = m.querySelector(`[data-include="${key}"]`); return { on: b.checked, words: b.closest('label').textContent.trim() }; };
  return { open: !m.hidden, unplaced: row('export_not_placed'), binned: row('export_binned'), stacked: row('export_stacked') };
});
// The controls draw optimistically. Wait for each actual settings write before the next change or reload.
const settingsAction = (p, selector, key, value) => p.evaluate(async ({ selector, key, value }) => {
  const apiCall = window.api;
  const writes = [];
  window.api = (path, body) => {
    const result = apiCall(path, body);
    if (path === '/api/settings' && body && body.op !== 'read') writes.push({ body, result });
    return result;
  };
  try {
    const control = document.querySelector(selector);
    if (control.type === 'checkbox') {
      control.checked = value;
      control.dispatchEvent(new Event('change', { bubbles: true }));
    } else {
      control.click();
    }
  } finally {
    window.api = apiCall;
  }
  if (key && !writes.some(({ body }) => body[key] === value)) {
    throw new Error(`${selector} did not send ${key}=${value}`);
  }
  for (const { body, result } of writes) {
    const { config } = await result;
    for (const [name, chosen] of Object.entries(body)) {
      if (config?.[name] !== chosen) throw new Error(`Settings did not save ${name}=${chosen}`);
    }
  }
}, { selector, key, value });
// the shot as the page stands: the band across its top that says what it shows is put on by the person making the shots
const band = async (p, _text, file) => { await p.shot(`${shotDir}/${file}`); };

try {
  // 1. 1600 wide: both toggles after Fit all, pressed in, both sections at the foot, the words beside the icons
  const p = await open(1600, 1000);
  await petsTable(p);
  const wide = await state(p);
  const fit = await p.evaluate(() => Math.round(document.getElementById('th-fit').getBoundingClientRect().right));
  c('Table view has Unplaced and Set aside after Fit all, both pressed in, with their words at 1600',
    wide.unplaced.shown && wide.binned.shown && wide.unplaced.pressed === 'true' && wide.binned.pressed === 'true'
    && wide.unplaced.word && wide.binned.word && wide.unplaced.right > fit, { wide, fit });
  c('each names itself in its tooltip', /^Unplaced/.test(wide.unplaced.tip) && /^Set aside/.test(wide.binned.tip), wide);
  const both = await foot(p);
  c('and the table\'s foot shows Unplaced and Set aside', both.some((h) => /^Unplaced/.test(h)) && both.some((h) => /^Set aside/.test(h)), both);
  const counts = await p.evaluate(() => document.getElementById('th-status-counts').textContent);
  await band(p, 'Table view at 1600: Unplaced and Set aside both pressed in after Fit all (bottom right), the table\'s foot showing both sections.', 'both-on-1600.png');

  // 2. Unplaced off: its section goes, Set aside stays, and the counts are as they were
  await settingsAction(p, '#th-tb-unplaced', 'table_unplaced', false);
  await p.waitFor('the foot', () => !document.querySelector('#th-table .tb-loose'));
  const noUnplaced = await foot(p);
  const off = await state(p);
  c('Unplaced off hides its section and leaves Set aside, the toggle out', !noUnplaced.some((h) => /^Unplaced/.test(h))
    && noUnplaced.some((h) => /^Set aside/.test(h)) && off.unplaced.pressed === 'false' && off.binned.pressed === 'true', { noUnplaced, off });
  c('the status bar\'s counts do not change', (await p.evaluate(() => document.getElementById('th-status-counts').textContent)) === counts, counts);
  await settingsAction(p, '#th-tb-binned', 'table_binned', false);
  await p.waitFor('the foot', () => !document.querySelector('#th-table .tb-bin'));
  const neither = await foot(p);
  c('Set aside off as well leaves neither section', !neither.some((h) => /^(Unplaced|Set aside)/.test(h)), neither);
  await settingsAction(p, '#th-tb-unplaced', 'table_unplaced', true);
  await p.waitFor('the foot', () => !!document.querySelector('#th-table .tb-loose'));
  const onlyUnplaced = await foot(p);
  c('and each is independent: Unplaced back on with Set aside off shows Unplaced alone',
    onlyUnplaced.some((h) => /^Unplaced/.test(h)) && !onlyUnplaced.some((h) => /^Set aside/.test(h)), onlyUnplaced);

  // 3. Export opens with its ticks as the toggles show them, still changeable in the dialog
  await settingsAction(p, '#th-export');
  await p.waitFor('the menu', () => !document.getElementById('th-xmenu').hidden);
  const x1 = await ticks(p);
  c('Export opens with Unplaced ticked and Set aside not, as the toggles show', x1.unplaced.on === true && x1.binned.on === false, x1);
  c('its Include lines read Unplaced, Set aside and Stacked, without "statements"',
    x1.unplaced.words === 'Unplaced' && x1.binned.words === 'Set aside' && x1.stacked.words === 'Stacked', x1);
  await settingsAction(p, '#th-xmenu [data-include="export_binned"]', 'export_binned', true);
  const x2 = await ticks(p);
  c('a tick in the dialog can still be changed', x2.binned.on === true, x2);
  await p.evaluate(() => document.getElementById('th-export').click());
  await settingsAction(p, '#th-export');
  await p.waitFor('the menu', () => !document.getElementById('th-xmenu').hidden);
  const x3 = await ticks(p);
  c('and the next Export starts from the toggles again', x3.binned.on === false && x3.unplaced.on === true, x3);
  await band(p, 'Export from Table view: Include reads Unplaced, Set aside, Stacked, with its first two ticks as the status bar\'s toggles stand (Unplaced pressed in, Set aside out).', 'export-include.png');
  await p.evaluate(() => document.getElementById('th-export').click());
  // the toggle changed while Export is shut sets the ticks the next time too
  await settingsAction(p, '#th-tb-binned', 'table_binned', true);
  await settingsAction(p, '#th-export');
  await p.waitFor('the menu', () => !document.getElementById('th-xmenu').hidden);
  const x4 = await ticks(p);
  c('Set aside on again ticks it in the next Export', x4.binned.on === true && x4.unplaced.on === true, x4);
  await p.evaluate(() => document.getElementById('th-export').click());
  // leave Set aside off and Unplaced on for the reload
  await settingsAction(p, '#th-tb-binned', 'table_binned', false);

  // 4. kept across a reload
  await p.goto(url);
  await p.waitFor('the project', () => !!document.querySelector('#hp-list [data-act="statements"]'));
  await petsTable(p);
  const again = await state(p);
  const footAgain = await foot(p);
  c('the toggles are kept across a reload', again.unplaced.pressed === 'true' && again.binned.pressed === 'false'
    && footAgain.some((h) => /^Unplaced/.test(h)) && !footAgain.some((h) => /^Set aside/.test(h)), { again, footAgain });

  // 5. the canvas has neither toggle
  await p.evaluate(() => thFace('canvas'));
  await p.wait(300);
  const canvas = await state(p);
  c('the canvas shows neither toggle', !canvas.unplaced.shown && !canvas.binned.shown, canvas);
  await p.evaluate(() => thFace('table'));

  // 6. Configure view on the boards: the tick, the count, the confetti
  c('Configure view stands beside Guidance on PETs', await p.evaluate(() => {
    const v = document.getElementById('th-view'); const g = document.getElementById('th-guide');
    return v.getClientRects().length > 0 && v.nextElementSibling === g && /Configure view/.test(v.title);
  }), 'th-view');
  await p.evaluate(() => thFace('canvas'));
  await p.evaluate(() => document.getElementById('th-view').click());
  await p.waitFor('the menu', () => !document.getElementById('th-viewmenu').hidden);
  const menu = await p.evaluate(() => ({ head: document.querySelector('#th-viewmenu .view-head').textContent, ticked: document.getElementById('th-view-count').checked,
    words: document.getElementById('th-view-count').closest('label').textContent.trim() }));
  c('its menu holds one tick under Encouragement, ticked on a new install',
    menu.head === 'Encouragement' && menu.ticked && menu.words === 'The count of what is left', menu);
  const flashed = (left) => p.evaluate((n) => {
    const f = document.getElementById('th-flash');
    f.classList.remove('on'); f.innerHTML = '';
    thFlash(n, n + 1);
    return { on: f.classList.contains('on'), text: f.textContent, cheer: cheerOn() };
  }, left);
  const withCount = await flashed(5);
  c('with the tick on, a placing shows "5 left"', withCount.on && /5\s*left/.test(withCount.text), withCount);
  await p.wait(600);
  await band(p, 'PETs\' Configure view, new beside Guidance: one tick under Encouragement, the count of what is left after each placing.', 'configure-view.png');
  await settingsAction(p, '#th-view-count', 'board_count', false);
  const without = await flashed(5);
  c('with the tick off, no "N left" shows, and Settings\' Celebrations is as it was', !without.on && without.text === '' && without.cheer === withCount.cheer, without);
  const last = await flashed(0);
  c('the line for the last one and the confetti are left alone', last.on && last.text.length > 0, last);
  const confetti = await p.evaluate(() => { let n = 0; const real = window.confetti; window.confetti = (...a) => { n += 1; return real && real(...a); }; try { confetti(1); } finally { window.confetti = real; } return n; });
  c('confetti still runs', confetti === 1, confetti);
  await p.goto(url);
  await p.waitFor('the project', () => !!document.querySelector('#hp-list [data-act="statements"]'));
  await petsTable(p);
  const kept = await p.evaluate(() => { document.getElementById('th-view').click(); return { ticked: document.getElementById('th-view-count').checked, cfg: TH.config.board_count }; });
  c('the tick is kept across a reload', kept.ticked === false && kept.cfg === false, kept);
  await settingsAction(p, '#th-view-count', 'board_count', true);

  // 7. the statements tab's own tick
  await p.evaluate(() => [...document.querySelectorAll('a,button,[role=button]')].filter((e) => /^Experiential statements/.test(e.textContent.trim()))[0].click());
  await p.waitFor('the passage', () => !$('work').hidden && !!S.data && S.flat.length && !!current());
  await p.evaluate(() => { document.getElementById('btn-view').click(); });
  await p.waitFor('the menu', () => !document.getElementById('view-menu').hidden);
  const vm = await p.evaluate(() => { const m = document.getElementById('view-menu'); const first = m.firstElementChild;
    return { head: first.textContent.trim(), ticked: document.getElementById('view-count').checked, words: document.getElementById('view-count').closest('label').textContent.trim() }; });
  c('the statements tab\'s Configure view has the tick at its top under Encouragement, on on a new install',
    vm.head === 'Encouragement' && vm.ticked && vm.words === 'The count after each passage', vm);
  const counted = () => p.evaluate(() => { const f = document.getElementById('count-flash'); f.classList.remove('on'); f.innerHTML = ''; flashCount(true); return { on: f.classList.contains('on'), text: f.textContent }; });
  const esOn = await counted();
  c('with the tick on, a passage shows its count', esOn.on && esOn.text.length > 0, esOn);
  await settingsAction(p, '#view-count', 'es_count', false);
  const esOff = await counted();
  c('with the tick off, no count shows', !esOff.on && esOff.text === '', esOff);
  await p.goto(url);
  await p.waitFor('the project', () => !!document.querySelector('#hp-list [data-act="statements"]'));
  await p.evaluate(() => document.querySelector('#hp-list [data-act="statements"]').click());
  await p.waitFor('the passage', () => !$('work').hidden && !!S.data && S.flat.length);
  const esKept = await p.evaluate(() => ({ cfg: S.data.config.es_count }));
  c('and the tick is kept across a reload', esKept.cfg === false, esKept);
  await p.evaluate(() => document.getElementById('btn-view').click());
  await settingsAction(p, '#view-count', 'es_count', true);

  // 8. 720 wide: the words go, the icons stay, both inside the window
  const q = await open(720, 900);
  await petsTable(q);
  const narrow = await state(q);
  c('at 720 the two show as icons alone, each named in its tooltip, inside the window',
    narrow.unplaced.shown && narrow.binned.shown && !narrow.unplaced.word && !narrow.binned.word
    && narrow.binned.right <= narrow.win && /^Unplaced/.test(narrow.unplaced.tip) && /^Set aside/.test(narrow.binned.tip), narrow);
  await settingsAction(q, '#th-tb-binned', 'table_binned', true);
  const narrowFoot = await foot(q);
  c('and they work there', narrowFoot.some((h) => /^Set aside/.test(h)), narrowFoot);
  await q.evaluate(() => document.getElementById('th-table').scrollTo(0, 1e6));
  await band(q, 'Table view at 720: Unplaced and Set aside as icons alone after Fit all (bottom right); the words are in their tooltips, as Fit all\'s goes when the bar is short.', 'both-on-720.png');
  out.errors = [...(p.errors || []), ...(q.errors || [])];
} catch (err) {
  out.failure = String(err.stack || err);
}
out.finished = !out.failure;
await G.finish(browser);
