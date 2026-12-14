// Area 476's driver: the app's own page in headless Chrome on the demo's PETs board with three boards, one archived, for
// what Copy to board lists and how the search's result line names an archived board, printed as one JSON line. Run by
// tests/areas/a476_archive_search.py: node a476_archive_search.mjs <server address> (archivesearch, 14 December 2026).
import { launch } from '../../packaging/motion/chrome.mjs';
import { guards } from './guard.mjs';

const url = process.argv[2];
const shotPath = process.argv[3] || '';
const out = {};
const G = guards(out);
const b = await G.within(launch(), 'launching Chrome').catch((e) => G.hang(e.message));
try {
  const p = G.guarded(await G.within(b.newPage({ width: 1280, height: 900 }), 'opening a page'));
  await p.goto(url);
  await p.wait(1800);
  await p.evaluate(() => [...document.querySelectorAll('a,button,[role=button]')].filter((e) => /^PETs/.test(e.textContent.trim()))[0].click());
  await p.wait(2200);
  await p.evaluate(() => thMakeBoard('new'));
  await p.wait(1500);
  await p.evaluate(() => thMakeBoard('new'));
  await p.wait(1500);
  // the board on the canvas is the last made; the first board is the one Copy to is asked from, the second gets a note
  const names = await p.evaluate(() => TH.boards.map((v) => v.name));
  const second = await p.evaluate(() => TH.boards[1].id);
  const first = await p.evaluate(() => TH.boards[0].id);
  await p.evaluate((id) => api('/api/themes-versions', { workbook: TH.path, op: 'note', id, note: 'zebrafinch marker' }), second);
  const menu = (from) => p.evaluate((f) => thCopyTargets(TH.boards, f, false).map((x) => x.name), from);
  const found = () => p.evaluate(async () => {
    const got = await api('/api/search', { q: 'zebrafinch', scope: 'case', path: TH.path });
    SEARCH.scope = 'case';
    return got.results.filter((r) => r.kind === 'boardnote').map((r) => searchWhereLine(r));
  });
  out.names = names;
  out.before = await menu(first);
  const plain = await found();
  out.plainLines = plain.length;
  out.plainMarked = plain.some((l) => /Archived/.test(l));
  await p.evaluate((id) => api('/api/themes-versions', { workbook: TH.path, op: 'archive', id }), second);
  await p.evaluate(async () => { thTakeBoards(await api('/api/themes-versions', { workbook: TH.path, op: 'switch', id: TH.boards[0].id })); });
  out.archivedMenu = await menu(first);
  out.archivedName = names[1];
  if (shotPath) {
    // the Search card on this participant's PETs, widened to every board, as it names the archived board
    await p.cdp('Input.dispatchKeyEvent', { type: 'rawKeyDown', key: 'f', code: 'KeyF', modifiers: 4 | 2, windowsVirtualKeyCode: 70 });
    await p.cdp('Input.dispatchKeyEvent', { type: 'keyUp', key: 'f', code: 'KeyF', modifiers: 4 | 2 });
    await p.wait(600);
    await p.evaluate(() => { const f = document.getElementById('search-text'); f.focus(); });
    await p.cdp('Input.insertText', { text: 'zebrafinch' });
    await p.wait(300);
    out.scopes = await p.evaluate(() => [...document.getElementById('search-scope').options].map((o) => o.value));
    await p.evaluate(() => { const s = document.getElementById('search-scope'); s.value = 'case'; s.dispatchEvent(new Event('change', { bubbles: true })); });
    await p.wait(1200);
    await p.evaluate(() => { [...document.querySelectorAll('#search-filters label')].filter((l) => /Board notes/.test(l.textContent))[0].querySelector('input').click(); });
    await p.wait(1000);
    out.card = await p.evaluate(() => document.getElementById('search').innerText.slice(0, 400));
    const box = await p.evaluate(() => { const r = document.getElementById('search').getBoundingClientRect(); return { x: Math.max(0, r.left - 10), y: Math.max(0, r.top - 10), width: r.width + 20, height: r.height + 20 }; });
    await p.shot(shotPath, box);
    await p.evaluate(() => document.getElementById('search-close').click());
    await p.wait(300);
  }
  const marked = await found();
  out.searchLine = marked;
  out.searchCount = marked.length;
  out.searchMarked = marked.length === 1 && /Archived/.test(marked[0]) && marked[0].includes(names[1]);
  await p.evaluate((id) => api('/api/themes-versions', { workbook: TH.path, op: 'unarchive', id }), second);
  await p.evaluate(async () => { thTakeBoards(await api('/api/themes-versions', { workbook: TH.path, op: 'switch', id: TH.boards[0].id })); });
  out.afterMenu = await menu(first);
  const again = await found();
  out.afterCount = again.length;
  out.searchStillMarked = again.some((l) => /Archived/.test(l));
  out.errors = p.errors.slice(0, 3);
} catch (e) {
  await G.hang(e.message);
}
await G.finish(b);
