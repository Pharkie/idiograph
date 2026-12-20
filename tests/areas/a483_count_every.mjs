// Area 483: Every 1, 5 or 10 under the count's tick in Configure view, on the PETs board ("N left") and the statements tab
// ("12 / 40"), on a disposable copy of the demo (countevery, 15 December 2026, idg-0kv3): the row's buttons shown, greyed
// with the tick off, kept across a reload; the board's count only at marks, past a mark when several are placed at once, at
// every placing with 1, the last line and the confetti as they were; the statements tab the same at its marks with Halfway
// and Last one kept. The shots carry a band across the top saying what to check.
import { writeFileSync } from 'node:fs';
import { guards } from './guard.mjs';

const [, , url, executable, shotDir] = process.argv;
process.env.IDIOGRAPH_CHROME = executable;
const { launch } = await import('../../packaging/motion/chrome.mjs');
const out = { checks: [] };
const G = guards(out);
const browser = await G.within(launch(), 'opening Chrome').catch((e) => G.hang(e.message));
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


async function boardOpen(p) {
  await p.evaluate(() => document.querySelector('#hp-list [data-act="statements"]').click());
  await p.waitFor('the passage', () => !$('work').hidden && !!S.data && S.flat.length);
  await p.waitFor('the PETs tab', () => !NAV.busy && !$('es-step-pets').disabled && $('es-step-pets').getClientRects().length > 0);
  await p.evaluate(() => document.getElementById('es-step-pets').click());
  await p.waitFor('the board', () => $('work').hidden && !$('themes').hidden && !!TH.live && !!TH.v && !!TH.v.groups.length);
}
const band = (p, text) => p.evaluate((t) => {
  let b = document.getElementById('shot-band');
  if (!b) { b = document.createElement('div'); b.id = 'shot-band'; b.style.cssText = 'position:fixed;top:0;left:0;right:0;z-index:99999;padding:10px 16px;background:#2a2118;color:#fff;font:600 14px/1.35 system-ui;'; document.body.appendChild(b); }
  b.textContent = t;
}, text);
const everyRow = (p, id) => p.evaluate((rid) => {
  const row = document.getElementById(rid);
  return { shown: row.getClientRects().length > 0, words: row.textContent.replace(/\s+/g, ' ').trim(),
    pressed: [...row.querySelectorAll('[data-every]')].filter((b) => b.getAttribute('aria-pressed') === 'true').map((b) => b.dataset.every),
    disabled: [...row.querySelectorAll('[data-every]')].map((b) => b.disabled) };
}, id);
const boardFlash = (p, left, was) => p.evaluate(([l, w]) => {
  const f = document.getElementById('th-flash');
  f.classList.remove('on'); f.innerHTML = '';
  thFlash(l, w);
  return { on: f.classList.contains('on'), text: f.textContent };
}, [left, was]);

try {
  // 1. PETs: the row under the tick, 5 pressed on a fresh install
  const p = await open(1600, 1000);
  await boardOpen(p);
  await p.evaluate(() => thFace('canvas'));
  await p.evaluate(() => document.getElementById('th-view').click());
  await p.waitFor('the menu', () => !document.getElementById('th-viewmenu').hidden);
  const tickWords = await p.evaluate(() => document.getElementById('th-view-count').closest('label').textContent.trim());
  const row = await everyRow(p, 'th-view-every');
  c('the board\'s tick reads "The count of what is left"', tickWords === 'The count of what is left', tickWords);
  c('under it a row "Every 1 5 10 placed", 5 pressed and all three enabled',
    row.shown && row.words === 'Every 1 5 10 placed' && row.pressed.join() === '5' && row.disabled.every((d) => d === false), row);
  await band(p, 'PETs, Configure view: the tick reads "The count of what is left", under it Every 1 5 10 placed with 5 pressed. Check the row is indented under the tick and 5 looks pressed.');
  await p.wait(800);
  await p.shot(`${shotDir}/pets-configure-5.png`);

  // 2. with the tick off the three are disabled; the choice is kept
  await p.evaluate(() => { const b = document.getElementById('th-view-count'); b.checked = false; b.dispatchEvent(new Event('change', { bubbles: true })); });
  await p.wait(400);
  const off = await everyRow(p, 'th-view-every');
  c('with the tick off the three buttons are disabled and 5 stays pressed', off.disabled.every((d) => d === true) && off.pressed.join() === '5', off);
  await band(p, 'PETs, Configure view with the tick off: the row is greyed out, 5 still marked. Check the three buttons look disabled.');
  await p.wait(800);
  await p.shot(`${shotDir}/pets-configure-off.png`);
  await p.evaluate(() => document.querySelector('#th-view-every [data-every="10"]').click());
  await p.wait(300);
  c('a disabled button does nothing', (await p.evaluate(() => TH.config.board_count_every)) !== 10, await p.evaluate(() => TH.config.board_count_every));
  await p.evaluate(() => { const b = document.getElementById('th-view-count'); b.checked = true; b.dispatchEvent(new Event('change', { bubbles: true })); });
  await p.wait(300);
  await p.evaluate(() => document.querySelector('#th-view-every [data-every="10"]').click());
  await p.wait(400);
  const ten = await everyRow(p, 'th-view-every');
  c('with the tick on, 10 can be chosen and is pressed alone', ten.pressed.join() === '10' && ten.disabled.every((d) => d === false), ten);
  await p.goto(url);
  await p.waitFor('the project', () => !!document.querySelector('#hp-list [data-act="statements"]'));
  await boardOpen(p);
  await p.evaluate(() => document.getElementById('th-view').click());
  await p.waitFor('the menu', () => !document.getElementById('th-viewmenu').hidden);
  const kept = await everyRow(p, 'th-view-every');
  c('the choice is kept across a reload', kept.pressed.join() === '10', kept);

  // 3. the marks on a board, by the rule, with 10, 5 and 1
  const rule = async (every, was, left) => {
    await p.evaluate((n) => { TH.config.board_count_every = n; }, every);
    return (await boardFlash(p, left, was)).on;
  };
  c('with 10: from 37 to 36 shows nothing, to 30 shows, to 25 shows (it passes 30)',
    !(await rule(10, 37, 36)) && (await rule(10, 37, 30)) && (await rule(10, 37, 25)), 10);
  c('with 5: from 37 nothing at 36, "35 left" at 35, "34 left" at 34 (three placed passes 35)',
    !(await rule(5, 37, 36)) && (await rule(5, 37, 35)) && (await rule(5, 37, 34)), 5);
  c('with 5: from 35 to 34 shows nothing, since 35 was shown on the way down, and 30 shows', !(await rule(5, 35, 34)) && (await rule(5, 35, 30)), 5);
  c('with 5 the text is the count where you land', (await boardFlash(p, 34, 37)).text.replace(/\s+/g, ' ').trim() === '34 left', await boardFlash(p, 34, 37));
  c('with 1 every placing shows as it did', (await rule(1, 37, 36)) && (await rule(1, 36, 35)) && (await rule(1, 7, 3)), 1);
  await p.evaluate(() => { TH.config.board_count_every = 5; });
  const last = await boardFlash(p, 0, 3);
  c('the last line shows whatever Every says', last.on && last.text.length > 0, last);

  // a real placing through thMomentum: pull cards out of the PET, then place them again, three at once past a mark
  const real = await p.evaluate(() => {
    const out = {};
    const u0 = thCounts(TH.v).unplaced;
    const popped = [];
    // pull one card at a time out of the PETs until what is left stands at 5m + 2 and at least three are out
    const pullOne = () => {
      for (const g of TH.v.groups) {
        const at = (g.members || []).findIndex((m) => TH.v.cards[m] && !(TH.v.discarded || []).includes(m));
        if (at >= 0 && g.members.length > 1) { popped.push([g, g.members.splice(at, 1)[0]]); return true; }
      }
      return false;
    };
    while ((thCounts(TH.v).unplaced % 5 !== 2 || popped.length < 3) && popped.length < 40 && pullOne());
    out.u0 = u0; out.was = thCounts(TH.v).unplaced; out.popped = popped.length;
    const place = (n) => {
      const before = JSON.parse(JSON.stringify(TH.v));
      for (let i = 0; i < n; i += 1) { const [g, m] = popped.pop(); g.members.push(m); }
      const f = document.getElementById('th-flash'); f.classList.remove('on'); f.innerHTML = '';
      thMomentum(before);
      return { on: f.classList.contains('on'), text: f.textContent.replace(/\s+/g, ' ').trim(), left: thCounts(TH.v).unplaced };
    };
    out.one = place(1);     // was -> was-1, no mark crossed
    out.three = place(3);   // was-1 -> was-4, passes the mark
    TH.config.board_count_every = 1;
    out.every1 = place(1);
    out.rest = popped.length;
    return out;
  });
  c('a real placing: one placed shows nothing, three at once past a mark shows the count where it lands, and with 1 each shows',
    real.popped >= 5 && !real.one.on && real.three.on && real.three.text === `${real.three.left} left` && real.every1.on, real);
  const confettiRuns = await p.evaluate(() => { let n = 0; const orig = window.confetti; window.confetti = (...a) => { n += 1; return orig && orig(...a); }; try { confetti(1); } finally { window.confetti = orig; } return n; });
  c('confetti still runs', confettiRuns === 1, confettiRuns);
  await p.evaluate(() => { TH.config.board_count_every = 5; });

  // 4. the statements tab
  await p.evaluate(() => thViewMenu(false));
  // The Home cards and the inactive screen's rail also name Experiential statements. Use the visible PETs rail.
  await p.waitFor('the statements tab', () => TH.live && !TH.busy && !NAV.busy
    && !$('th-step-es').disabled && $('th-step-es').getClientRects().length > 0);
  await p.evaluate(() => document.getElementById('th-step-es').click());
  await p.waitFor('the passage', () => $('themes').hidden && !$('work').hidden && !!S.data && S.flat.length && !!current());
  await p.evaluate(() => document.getElementById('btn-view').click());
  await p.waitFor('the menu', () => !document.getElementById('view-menu').hidden);
  const es = await everyRow(p, 'view-every');
  c('the statements tab\'s Configure view has the row "Every 1 5 10 passages" under its tick, 5 pressed',
    es.shown && es.words === 'Every 1 5 10 passages' && es.pressed.join() === '5' && es.disabled.every((d) => d === false), es);
  await band(p, 'Statements tab, Configure view: under "The count after each passage" the row Every 1 5 10 passages, 5 pressed. The word "passages" waits on Adam.');
  await p.wait(800);
  await p.shot(`${shotDir}/statements-configure.png`);
  await p.evaluate(() => { const b = document.getElementById('view-count'); b.checked = false; b.dispatchEvent(new Event('change', { bubbles: true })); });
  await p.wait(400);
  const esOff = await everyRow(p, 'view-every');
  c('with its tick off the statements tab\'s three are disabled', esOff.disabled.every((d) => d === true), esOff);
  await p.evaluate(() => { const b = document.getElementById('view-count'); b.checked = true; b.dispatchEvent(new Event('change', { bubbles: true })); });
  await p.wait(300);
  const sweep = () => p.evaluate(() => {
    const out = [];
    const f = document.getElementById('count-flash');
    for (let i = 0; i < S.stops.length; i += 1) {
      S.at = i;
      f.classList.remove('on'); f.innerHTML = '';
      flashCount(true);
      out.push(f.classList.contains('on') ? f.textContent.replace(/\s+/g, ' ').trim() : null);
    }
    return out;
  });
  const plain = (a) => a.filter((x) => x && /^\d+ \/ \d+$/.test(x)).map((x) => Number(x.split(' ')[0]));
  const word = (a) => a.filter((x) => x && !/^\d+ \/ \d+/.test(x));
  await p.evaluate(() => document.querySelector('#view-every [data-every="1"]').click());
  await p.wait(300);
  const s1 = await sweep();
  await p.evaluate(() => document.querySelector('#view-every [data-every="5"]').click());
  await p.wait(300);
  const s5 = await sweep();
  await p.evaluate(() => document.querySelector('#view-every [data-every="10"]').click());
  await p.wait(300);
  const s10 = await sweep();
  c('with 1 the statements tab counts every place as before', plain(s1).length > 10, s1);
  c('with 5 a plain count shows at multiples of 5 alone, and all of those that 1 showed',
    plain(s5).length > 0 && plain(s5).every((n) => n % 5 === 0) && plain(s1).filter((n) => n % 5 === 0).join() === plain(s5).join(), { s5: plain(s5), s1: plain(s1) });
  c('with 10 a plain count shows at multiples of 10 alone', plain(s10).length > 0 && plain(s10).every((n) => n % 10 === 0)
    && plain(s1).filter((n) => n % 10 === 0).join() === plain(s10).join(), plain(s10));
  c('Halfway and Last one show at their own moments with 1, 5 and 10 alike', word(s1).length > 0 && word(s1).join() === word(s5).join() && word(s1).join() === word(s10).join(),
    { w1: word(s1), w5: word(s5), w10: word(s10) });
  await p.goto(url);
  await p.waitFor('the project', () => !!document.querySelector('#hp-list [data-act="statements"]'));
  await p.evaluate(() => document.querySelector('#hp-list [data-act="statements"]').click());
  await p.waitFor('the passage', () => !$('work').hidden && !!S.data && S.flat.length);
  const esKept = await p.evaluate(() => S.data.config.es_count_every);
  c('the statements tab\'s choice is kept across a reload', esKept === 10, esKept);
  await p.evaluate(() => setView('es_count_every', 5));
  await p.wait(300);
  out.errors = [...(p.errors || [])];
} catch (err) {
  out.failure = String(err.stack || err);
}
out.finished = !out.failure;
await G.finish(browser);
