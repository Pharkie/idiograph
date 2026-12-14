// Area 480: Home's line for a project an agent removed, with Put back and a cross (removeback, 14 December 2026, idg-6r6).
// Driven in a headless browser on disposable copies of the demo: two removals by an agent are already in the app's record,
// one with the folder in the stand-in Trash and one left in its folder. Home shows a line for each. Put back on the first
// brings its card back and the line goes; the cross on the second clears its line and the project stays off Home.
import { guards } from './guard.mjs';

const [, , url, executable, shots] = process.argv;
process.env.IDIOGRAPH_CHROME = executable;
const { launch } = await import('../../packaging/motion/chrome.mjs');
const out = { checks: [] };
const G = guards(out);
const browser = await G.within(launch(), 'opening Chrome').catch((e) => G.hang(e.message));
try {
  const p = G.guarded(await G.within(browser.newPage({ width: 1180, height: 900 }), 'opening a page'));
  const wait = async (label, test, arg) => {
    const until = Date.now() + 15000;
    do {
      if (await p.evaluate(test, arg)) return;
      await p.wait(60);
    } while (Date.now() < until);
    throw Error('Waiting for ' + label + ': ' + (await p.evaluate(() => document.body.innerText.slice(0, 400).replace(/\s+/g, ' '))));
  };
  const c = (name, ok, seen) => out.checks.push({ name, ok: !!ok, seen });
  // a band across the top of a picture saying what it shows and what to check
  const shot = async (file, title, check) => {
    if (!shots) return;
    await p.evaluate((t) => {
      let b = document.getElementById('shot-band');
      if (!b) { b = document.createElement('div'); b.id = 'shot-band'; document.body.prepend(b); }
      b.style.cssText = 'position:sticky;top:0;z-index:99999;background:#1d3557;color:#fff;font:600 15px/1.45 system-ui,sans-serif;padding:10px 18px;';
      b.innerHTML = '<div>' + t[0] + '</div><div style="font-weight:400">Check: ' + t[1] + '</div>';
    }, [title, check]);
    await p.wait(200);
    await p.shot(`${shots}/${file}`);
    await p.evaluate(() => { const b = document.getElementById('shot-band'); if (b) b.remove(); });
  };
  await p.goto(url);
  await wait('the lines', () => document.querySelectorAll('#removed-agent .hc-removal').length === 2 && !document.getElementById('removed-agent').hidden);
  await wait('the cards', () => document.querySelectorAll('#projects .home-card-li').length >= 1);
  const first = await p.evaluate(() => ({
    lines: [...document.querySelectorAll('#removed-agent .hc-removal')].map((r) => ({
      said: r.querySelector('.hc-agents-said').textContent, put: r.querySelector('.hc-putback').textContent,
      cross: !!r.querySelector('.hc-seen') })),
    cards: [...document.querySelectorAll('#projects .hc-name')].map((e) => e.textContent.trim()),
    above: document.getElementById('removed-agent').compareDocumentPosition(document.getElementById('projects'))
      & Node.DOCUMENT_POSITION_FOLLOWING,
    paper: getComputedStyle(document.querySelector('#removed-agent .hc-agents')).backgroundColor,
  }));
  c('Home shows a line for each removal, newest first, in the words of the brief',
    first.lines.length === 2 && first.lines[0].said === 'An agent removed Cats (left in its folder).'
    && /^An agent removed Dogs, archive \(moved to the (Bin|Trash|Recycle Bin|Rubbish Bin)\)\.$/.test(first.lines[1].said), first.lines);
  c('each line has Put back and a cross, above the cards, and the removed projects have no card',
    first.lines.every((l) => l.put === 'Put back' && l.cross) && first.above && !first.cards.includes('Dogs, archive')
    && !first.cards.includes('Cats'), first);
  await shot('removeback-1-home-lines.png', 'Home with a line for each project an agent removed',
    'a line above the cards for Cats (left in its folder) and for Dogs, archive (moved to the Bin), each with Put back and a cross; neither project has a card');

  // Put back on the second line: Dogs, archive, its folder out of the Trash
  await p.evaluate(() => [...document.querySelectorAll('#removed-agent .hc-removal')][1].querySelector('.hc-putback').click());
  await wait('Dogs back', () => [...document.querySelectorAll('#projects .hc-name')].some((e) => e.textContent.trim() === 'Dogs, archive')
    && document.querySelectorAll('#removed-agent .hc-removal').length === 1);
  const second = await p.evaluate(() => ({
    cards: [...document.querySelectorAll('#projects .hc-name')].map((e) => e.textContent.trim()),
    lines: [...document.querySelectorAll('#removed-agent .hc-removal .hc-agents-said')].map((e) => e.textContent),
  }));
  c('Put back adds the project to Home again and its line goes, the other line staying',
    second.cards.includes('Dogs, archive') && second.lines.length === 1 && second.lines[0].includes('Cats'), second);
  await shot('removeback-2-home-put-back.png', 'Home after Put back on the Dogs, archive line',
    'Dogs, archive has its card again and its line is gone; the line for Cats (left in its folder) is still there');

  // the cross on the other one
  await p.evaluate(() => document.querySelector('#removed-agent .hc-removal .hc-seen').click());
  await wait('the line cleared', () => document.getElementById('removed-agent').hidden);
  const third = await p.evaluate(() => ({
    cards: [...document.querySelectorAll('#projects .hc-name')].map((e) => e.textContent.trim()) }));
  c('the cross clears the line and puts nothing back, the project staying off Home', !third.cards.includes('Cats'), third);

  // a reload still has none, the record closed
  await p.goto(url);
  await wait('Home again', () => document.querySelectorAll('#projects .home-card-li').length >= 2);
  await p.wait(600);
  c('after a reload no line is left, the put back and the cleared both closed in the record',
    await p.evaluate(() => document.getElementById('removed-agent').hidden), '');
  out.finished = true;
  out.errors = p.errors;
} catch (err) {
  out.failure = String(err.stack || err);
}
await G.finish(browser);
