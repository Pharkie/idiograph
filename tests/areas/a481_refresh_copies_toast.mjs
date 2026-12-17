// Area 481: the save line's Refresh copies (agentonly, 14 December 2026, idg-b9u). On a disposable copy of the demo, the
// project's GETs file is made unreadable, a new statement is saved on a passage, and the line says the copy does not hold
// it, names no agent's op and carries a Refresh copies button. The file put back, the button brings the copy in line and
// the line says what it did, the statement now in the GETs file. A save every copy took has no button.
import { readFileSync, writeFileSync } from 'node:fs';
import { guards } from './guard.mjs';

const [, , url, executable, getsFile, shotPath] = process.argv;
process.env.IDIOGRAPH_CHROME = executable;
const { launch } = await import('../../packaging/motion/chrome.mjs');
const out = { checks: [] };
const G = guards(out);
const browser = await G.within(launch(), 'opening Chrome').catch((e) => G.hang(e.message));
const original = readFileSync(getsFile);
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
    const row = S.stops.map((i) => S.flat[i]).filter((r) => !r.other)[0];
    window.__row = row;
    S.at = S.stops.indexOf(S.flat.indexOf(row));
    drawTurn();
    window.__add = async (words) => {
      drawPairs([...pairsNow(), { es: words, kq: '' }]);
      pairsChanged();
      await commit(row, false);
    };
  });
  await wait('the fields', () => pairEls().length >= 1);

  // 1. the GETs file cannot be read, the new statement is saved: the line and its button
  const WORDS = 'A made-up statement for the copies to lack.';
  writeFileSync(getsFile, '{ this is not a project file');
  const said = await p.evaluate(async (w) => {
    await __add(w);
    const el = $('toast');
    // the line takes its words a frame after it shows (say in shell.js)
    for (let i = 0; i < 50 && !el.textContent; i += 1) await new Promise((r) => setTimeout(r, 60));
    const button = el.querySelector('.toast-undo');
    return { text: el.textContent, hidden: el.hidden, button: button ? button.textContent : null };
  }, WORDS);
  c('a save whose new statement a copy could not take says so on the line', !said.hidden && said.text.includes('does not hold it yet'), said);
  c('the line names no agent op', !/copies refresh/i.test(said.text) && !said.text.includes('Copies refresh adds'), said);
  c('and carries a Refresh copies button', said.button === 'Refresh copies', said);
  await p.evaluate((band) => {
    const el = document.createElement('div');
    el.textContent = band;
    el.style.cssText = 'position:fixed;top:0;left:0;right:0;z-index:99999;background:#1d2b3a;color:#fff;padding:10px 16px;font:15px/1.35 system-ui,sans-serif';
    document.body.appendChild(el);
  }, 'The save line after a statement a copy could not take: it says so in plain words, and carries a Refresh copies button. Check the words name no agent op, and the button sits after them, as Undo does on other lines.');
  await p.shot(shotPath);
  await p.evaluate(() => { const band = document.body.lastChild; if (band && band.style.position === 'fixed') band.remove(); });

  // 2. the file put back, the button runs the refresh for this participant and says what it did
  writeFileSync(getsFile, original);
  const ran = await p.evaluate(async () => {
    const button = $('toast').querySelector('.toast-undo');
    button.click();
    const until = Date.now() + 8000;
    while (Date.now() < until && (!$('toast').textContent || $('toast').textContent.includes('does not hold it yet'))) await new Promise((r) => setTimeout(r, 60));
    return { text: $('toast').textContent, hidden: $('toast').hidden, button: !!$('toast').querySelector('.toast-undo') };
  });
  c('the button brings the copies in line and the line says what it did', /Refreshed the copies: 1 statement added\./.test(ran.text) && !ran.button, ran);
  const held = readFileSync(getsFile, 'utf8');
  c('and the GETs file now holds the statement the copy lacked', held.includes(WORDS), held.length);

  // 3. a save every copy takes has no button
  const again = await p.evaluate(async () => {
    $('toast').hidden = true;
    await __add('A second made-up statement, which every copy takes.');
    await new Promise((r) => setTimeout(r, 400));
    const el = $('toast');
    return { hidden: el.hidden, button: !!el.querySelector('.toast-undo'), text: el.textContent };
  });
  c('a save every copy took carries no Refresh copies button', !again.button, again);

  // 4. the button refreshes the participant that was saved, not the one open when it is pressed
  writeFileSync(getsFile, '{ broken again');
  const mine = await p.evaluate(async () => {
    window.__posts = [];
    const f = window.fetch.bind(window);
    window.fetch = (u, o) => { if (String(u).includes('copies-refresh')) __posts.push(o && o.body); return f(u, o); };
    await __add('A third made-up statement, for the path check.');
    for (let i = 0; i < 50 && !$('toast').textContent; i += 1) await new Promise((r) => setTimeout(r, 60));
    window.__mine = S.data.path;
    S.data.path = S.data.path + '-another-participant';
    return window.__mine;
  });
  writeFileSync(getsFile, original);
  const posted = await p.evaluate(async () => {
    $('toast').querySelector('.toast-undo').click();
    const until = Date.now() + 8000;
    while (Date.now() < until && !__posts.length) await new Promise((r) => setTimeout(r, 60));
    S.data.path = __mine;
    await new Promise((r) => setTimeout(r, 600));
    let sent = null;
    try { sent = JSON.parse(__posts[0]).path; } catch (e) { sent = String(__posts[0]); }
    return { sent, text: $('toast').textContent };
  });
  c('the button refreshes the participant that was saved, though another is open when it is pressed', posted.sent === mine, { mine, posted });

  // 5. on the last passage the button stays beside the "was last" line
  writeFileSync(getsFile, '{ broken a third time');
  const last = await p.evaluate(async () => {
    const rows = S.stops.map((i) => S.flat[i]).filter((r) => !r.other);
    const row = rows[rows.length - 1];
    S.at = S.stops.indexOf(S.flat.indexOf(row));
    drawTurn();
    drawPairs([...pairsNow(), { es: 'A statement on the last passage.', kq: '' }]);
    pairsChanged();
    await commit(row, true);
    const el = $('toast');
    for (let i = 0; i < 50 && !el.textContent; i += 1) await new Promise((r) => setTimeout(r, 60));
    const button = el.querySelector('.toast-undo');
    return { text: el.textContent, button: button ? button.textContent : null };
  });
  c('on the last passage the Refresh copies button stays beside the "was last" line', /last passage/.test(last.text) && last.button === 'Refresh copies', last);
  c('and the line keeps the words of what the copy did not take, before "was last"', last.text.includes('does not hold it yet') && last.text.indexOf('does not hold it yet') < last.text.indexOf('last passage'), last);
  if (shotPath) {
    await p.evaluate((band) => {
      const el = document.createElement('div');
      el.textContent = band;
      el.style.cssText = 'position:fixed;top:0;left:0;right:0;z-index:99999;background:#1d2b3a;color:#fff;padding:10px 16px;font:15px/1.35 system-ui,sans-serif';
      document.body.appendChild(el);
    }, 'Check: the line on the last passage, after a save whose copy did not take the statement, says what failed and then that it was the last passage, with the Refresh copies button.');
    await p.shot(shotPath.replace(/\.png$/, '-last.png'));
    await p.evaluate(() => { const band = document.body.lastChild; if (band && band.style.position === 'fixed') band.remove(); });
  }

  out.finished = true;
  out.errors = p.errors;
} catch (err) {
  out.failure = String(err.stack || err);
}
writeFileSync(getsFile, original);
await G.finish(browser);
