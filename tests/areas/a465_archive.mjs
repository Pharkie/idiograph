// Area 465's driver: the app's own page in headless Chrome at 1280 by 900, on the demo's PETs board, the board picker
// through Archive, the Archived section, choosing an archived board and Unarchive, printed as one JSON line. Run by
// tests/areas/a465_archive.py: node a465_archive.mjs <server address> [<shot path> [before | <the before shot's path>]]
// (archive, 13 December 2026). With a shot path and `before` it only makes three boards, opens the picker and takes its
// shot (run it on the code before archive existed); with the path of that shot it makes the After shot and puts the two
// together, Before above After.
import { readFileSync, unlinkSync } from 'node:fs';
import { launch } from '../../packaging/motion/chrome.mjs';
import { guards } from './guard.mjs';

const url = process.argv[2];
const shotPath = process.argv[3] || '';
const mode = process.argv[4] || '';
const out = {};
const G = guards(out);
const b = await G.within(launch(), 'launching Chrome').catch((e) => G.hang(e.message));
try {
  const p = G.guarded(await G.within(b.newPage({ width: 1280, height: 900 }), 'opening a page'));
  await p.goto(url);
  await p.wait(1800);
  await p.evaluate(() => [...document.querySelectorAll('a,button,[role=button]')].filter((e) => /^PETs/.test(e.textContent.trim()))[0].click());
  await p.wait(2200);
  // three boards: the one the participant has, and two new ones
  await p.evaluate(() => thMakeBoard('new'));
  await p.wait(1500);
  await p.evaluate(() => thMakeBoard('new'));
  await p.wait(1500);
  const open = async () => { await p.evaluate(() => { if (!TH.vmenu) thVmenu(true); }); await p.wait(400); };
  const clipShot = async (path) => {
    const r = await p.evaluate(() => { const m = document.getElementById('th-vmenu').getBoundingClientRect(); return { x: Math.max(0, m.left - 10), y: Math.max(0, m.top - 54), width: m.width + 20, height: Math.min(m.height + 64, innerHeight - m.top + 54) }; });
    await p.shot(path, r);
  };
  if (mode === 'before') {
    await open();
    await clipShot(shotPath);
    out.before = true;
    await G.finish(b);
  }
  // the picker's rows by kind
  const rows = () => p.evaluate(() => {
    const m = document.getElementById('th-vmenu');
    const name = (e) => (e.querySelector('.th-vlabel') || {}).textContent;
    const current = m.querySelector('.th-vitem.on');
    const archive = current?.querySelector('[data-vop="archive"]');
    const unarchive = current?.querySelector('[data-vop="unarchive"]');
    return {
      head: m.querySelector('.th-vhead')?.firstChild?.textContent.trim(),
      fold: m.querySelector('.th-vshelf') ? m.querySelector('.th-vshelf').textContent.replace(/^[^A-Za-z]+/, '') : null,
      expanded: m.querySelector('.th-vshelf') ? m.querySelector('.th-vshelf').getAttribute('aria-expanded') === 'true' : null,
      // Each archived row has its own Unarchive control. The active rows each have Archive.
      active: [...m.querySelectorAll('.th-vitem')].filter((e) => !e.querySelector('[data-vop="unarchive"]')).map(name),
      archived: [...m.querySelectorAll('.th-vitem')].filter((e) => e.querySelector('[data-vop="unarchive"]')).map(name),
      marks: m.querySelectorAll('[data-vop="unarchive"]').length,
      archiveOff: archive ? archive.disabled : null,
      hasUnarchive: !!unarchive,
      hasArchive: !!archive,
      tickedMark: !!current?.querySelector('.th-vcheck svg'),
    };
  });
  const toast = () => p.evaluate(() => (document.getElementById('toast-live') || document.getElementById('toast') || {}).textContent || '');
  await open();
  const r0 = await rows();
  out.head = r0.head;
  out.fold0 = r0.fold;
  out.onMany = r0.archiveOff === false;
  // Archive on the board on the canvas
  out.firstName = await p.evaluate(() => TH.meta.name);
  await p.evaluate(() => document.querySelector('#th-vmenu .th-vitem.on [data-vop="archive"]').click());
  await p.wait(1800);
  out.movedTo = await p.evaluate(() => TH.meta.name);
  out.toast = await toast();
  // and again, leaving one active board
  await open();
  await p.evaluate(() => document.querySelector('#th-vmenu .th-vitem.on [data-vop="archive"]').click());
  await p.wait(1800);
  await open();
  const r1 = await rows();
  out.fold1 = r1.fold;
  out.foldedOpen = r1.expanded;
  out.listed1 = r1.active;
  out.activeNames = await p.evaluate(() => TH.boards.filter((v) => !v.archived).map((v) => v.name));
  out.marksFolded = r1.marks;
  out.offOne = r1.archiveOff === true;
  // unfold
  await p.evaluate(() => document.querySelector('#th-vmenu .th-vshelf').click());
  await p.wait(400);
  const r2 = await rows();
  out.unfolded = r2.expanded === true;
  out.marksOpen = r2.marks;
  out.archivedListed = r2.archived;
  out.archivedNames = await p.evaluate(() => TH.boards.filter((v) => v.archived).map((v) => v.name));
  if (shotPath) {
    await clipShot(shotPath.replace(/\.png$/, '-after.png'));
  }
  // choose an archived board: it opens as normal
  await p.evaluate(() => document.querySelector('#th-vmenu [data-vop="unarchive"]').closest('.th-vitem').querySelector('[data-switch]').click());
  await p.wait(1800);
  out.opened = await p.evaluate(() => TH.meta.name);
  await open();
  const r3 = await rows();
  out.hasUnarchive = r3.hasUnarchive;
  out.hasArchive = r3.hasArchive;
  out.tickedMark = r3.tickedMark;
  // Unarchive
  await p.evaluate(() => document.querySelector('#th-vmenu .th-vitem.on [data-vop="unarchive"]').click());
  await p.wait(1500);
  const r4 = await rows();
  out.afterUn = { fold: r4.fold, active: r4.active, hasArchive: r4.hasArchive };
  out.errors = p.errors.slice(0, 3);
  if (shotPath && mode && mode !== 'before') {
    const img = (f) => `data:image/png;base64,${readFileSync(f).toString('base64')}`;
    const html = `<body style="margin:0;background:#f6f3ee;font-family:system-ui,sans-serif;color:#222"><h1 style="font-size:24px;margin:18px 24px 4px;font-weight:600">The board picker with two boards archived. Check: Archived boards are folded at the foot, each with its mark</h1><div style="padding:8px 24px"><figure style="margin:0 0 14px"><figcaption style="font-size:18px;margin-bottom:6px"><b>Before</b>: every board in one list, no Archive</figcaption><img style="width:440px;border:1px solid #bbb" src="${img(mode)}"></figure><figure style="margin:0"><figcaption style="font-size:18px;margin-bottom:6px"><b>After</b>: Active boards, then Archived (2) unfolded, each with Archived, and Archive on the board's own entries</figcaption><img style="width:440px;border:1px solid #bbb" src="${img(shotPath.replace(/\.png$/, '-after.png'))}"></figure></div></body>`;
    const q = await b.newPage({ width: 700, height: 2250 });
    await q.goto(`data:text/html;base64,${Buffer.from(html).toString('base64')}`);
    await q.wait(500);
    await q.shot(shotPath);
    unlinkSync(shotPath.replace(/\.png$/, '-after.png'));
  }
} catch (e) {
  await G.hang(e.message);
}
await G.finish(b);
