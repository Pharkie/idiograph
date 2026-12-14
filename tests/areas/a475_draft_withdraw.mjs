// Area 475's page checks, run in node on review.js's own functions with the page's helpers stood in for: the draft
// being edited is drawn in the tray's list and under its passage with ids of their own, Save reads the boxes of the note
// it was pressed in, Undo after Remove restores by the body taken when it was removed, and Escape closes what lies over
// the Drafts list before the list. Prints one JSON line.
import fs from 'node:fs';
import vm from 'node:vm';

const src = fs.readFileSync(process.argv[2], 'utf8');
function fn(name) {
  const m = src.match(new RegExp(`^(async )?function ${name}\\(`, 'm'));
  if (!m) throw new Error(`no ${name}`);
  const start = m.index;
  const end = src.indexOf('\n}\n', start) + 2;
  return src.slice(start, end);
}
const calls = [];
const said = [];
let undo = null;
let screen = 'work';
const boxes = {};
const ctx = {
  RVW: { st: { drafts: [{ id: 'd1', case: 'Juno', on: 'statement', key: 'k', quote: 'q', text: 'old words' }], suggested: [] }, edit: { id: 'd1' }, busy: false, list: true },
  esc: (s) => String(s).replace(/[&<>]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;' }[c])),
  t: (k) => k,
  rvwHead: () => 'head', rvwSuggestHead: () => 'head',
  rvwBody: () => (screen === 'work' ? { path: 'p.xlsx', all: true } : null),
  rvwCall: async (b) => { calls.push(b); return b.op === 'draft_remove' ? { was: { id: 'd1', tool: 'Claude Code' } } : { changes: ['ok'] }; },
  rvwTick: async () => {},
  say: (m) => said.push(m),
  sayUndo: (m, f) => { undo = f; },
  $: (id) => boxes[id] || null,
  document: { activeElement: null },
  rvwDraw: () => {}, rvwReviewDraw: () => {}, rvwReviewClose: () => { ctx.closed = 'review'; },
  rvwEditorClose: () => {}, hide: (id) => { ctx.closed = id; },
};
ctx.escAttr = (s) => ctx.esc(s).replace(/"/g, '&quot;');
vm.createContext(ctx);
vm.runInContext([fn('rvwDraftHtml'), fn('rvwDraftOf'), fn('rvwDraftSave'), fn('rvwDraftRemove'), fn('rvwKeys')].join('\n'), ctx);

const out = {};
// 1. the same draft drawn in the list and under the passage: no id twice
const ids = (h) => [...h.matchAll(/ id="([^"]+)"/g)].map((m) => m[1]);
const all = ids(vm.runInContext('rvwDraftHtml(RVW.st.drafts[0], false, true)', ctx))
  .concat(ids(vm.runInContext('rvwDraftHtml(RVW.st.drafts[0], false, false)', ctx)));
out.ids = all.length > 0 && new Set(all).size === all.length;
// 2. Save reads the note it was pressed in
const note = (v) => ({ querySelector: (sel) => (sel === '.wt-edit-box' ? { value: v, focus() {} } : null) });
await vm.runInContext('rvwDraftSave("d1", NOTE)', Object.assign(ctx, { NOTE: note('words typed under the passage') }));
out.save = calls.length === 1 && calls[0].op === 'draft_edit' && calls[0].text === 'words typed under the passage';
// 3. Undo after Remove: the exact draft, by the screen it was removed on
calls.length = 0;
await vm.runInContext('rvwDraftRemove("d1")', ctx);
screen = 'elsewhere';
await undo();
out.undo = calls.length === 2 && calls[0].op === 'draft_remove' && calls[1].op === 'draft_restore'
  && calls[1].was && calls[1].was.id === 'd1' && calls[1].was.tool === 'Claude Code' && calls[1].path === 'p.xlsx';
// 4. Escape: the review card over the list closes first, then the list
ctx.RVW.edit = null;
ctx.RVW.list = true;
ctx.RVW.reply = null; ctx.RVW.decline = null; ctx.RVW.editor = null;
boxes['wt-tray-list'] = { hidden: false }; boxes['wt-review'] = { hidden: false }; boxes['wt-tray-drafts'] = { focus() {} };
const ev = { key: 'Escape', preventDefault() {} };
const first = vm.runInContext('rvwKeys(EV)', Object.assign(ctx, { EV: ev }));
out.escape = first === true && ctx.closed === 'review' && ctx.RVW.list === true;
console.log(JSON.stringify(out));
