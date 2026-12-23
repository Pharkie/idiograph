"""Area 453: a statement's number is its ES id, and the card steps by statement (esnav, 10 December 2026).

A statement's short id is ES1 on, in the order `themes.short_ids` numbers them: the one source the Inspector, the command
line and the MCP server share and each statement's box on the card reads its ES23 from (`statement_numbers`, sent with the open
and again with every save, so a new number appears without changing the others). The command line takes ES12 and no longer
S12. The card's arrows go to the previous and the next passage that holds a saved statement, past passages with none and
other speakers' turns, and are disabled at the first and the last.

What is checked: the ids `short_ids` gives and the passage-by-passage numbers the route sends are the same ones, in
order; a deletion retires its number across saves and opens; the command line
names a statement by ES12 in any case and takes no S12; and in node, on distil.js's own `stmtStop`, `drawStep` and `drawPills`, the
arrows' targets past empty passages and other speakers' turns, their ends disabled, and each box's own pill, none
on an empty or an unsaved statement.

And (22 December 2026, idg-iai, idg-12x) that a move keeps each copy's timepoint label, that an agent's `turn write`
moves a statement as the app does, undone whole, and that a QDPX import numbers what it adds to a numbered
participant."""
from __future__ import annotations

import json
import os
import re
import shutil

import workbook as wb_mod

from . import support
from .support import DEMO_QUESTION, DEMO_SHEET, check, skip
import idiograph_cli
import idiograph_routes


def whole(src: str, head: str) -> str:
    at = src.index(head)
    return src[at:src.index("\n}\n", at) + 3]


HARNESS = r"""
const els = {};
const $ = (id) => (els[id] = els[id] || { id, hidden: false, disabled: false, title: '', textContent: '', attrs: {},
  setAttribute(k, v) { this.attrs[k] = v; } });
const t = (key, v) => (v ? `${key}:${JSON.stringify(v)}` : key);
const keyName = (s) => s;
const S = { data: null, flat: [], stops: [], at: 0 };
const current = () => S.flat[S.stops[S.at]];
const box = (text) => { const pill = { hidden: true, textContent: '', setAttribute(k, v) { this[k] = v; } }, es = { value: text };
  return { dataset: {}, pill, es, querySelector(sel) { return sel === '.pair-pill' ? pill : es; } }; };
let BOXES = [];
const pairEls = () => BOXES;
const shown = () => BOXES.map((b) => (b.pill.hidden ? null : b.pill.textContent));
"""

TAIL = r"""
const mk = (spec) => {
  // spec: [key, ids, other]; a stop each
  S.flat = spec.map(([key, , other], i) => ({ i, key, other: !!other }));
  S.stops = S.flat.map((r) => r.i);
  S.data = { numbers: Object.fromEntries(spec.filter((x) => x[1].length).map(([k, ids]) => [k, ids])) };
};
const at = (n) => { S.at = n; drawStep(); return {
  up: $('es-up').disabled, down: $('es-down').disabled, upTitle: $('es-up').title, downTitle: $('es-down').title,
  labels: [$('es-up').attrs['aria-label'], $('es-down').attrs['aria-label']],
  to: [stmtStop(-1), stmtStop(1)] }; };
const out = {};
mk([['a:2', ['ES1']], ['a:3', []], ['a:4', ['ES2', 'ES3'], true], ['a:5', []], ['a:6', ['ES4', 'ES5', 'ES6']],
    ['a:7', []], ['a:8', ['ES7']]]);
out.first = at(0);
out.empty = at(1);
out.other = at(2);
out.range = at(4);
out.last = at(6);
out.pills = (() => {
  mk([['a:2', ['ES4', 'ES5']]]); S.at = 0;
  BOXES = [box('first'), box('second'), box('')];
  pairOrdinals(); drawStep();
  const saved = shown();
  BOXES[0].es.value = '  '; drawPills(current()); out.cleared = shown();
  BOXES[0].es.value = 'first'; drawPills(current()); out.restored = shown();
  // a statement added after the save has no ordinal, so no pill, and one deleted and saved renumbers the rest
  BOXES.push(box('typed since')); BOXES[3].dataset.ord = ''; drawStep();
  const added = shown();
  S.data.numbers['a:2'] = ['ES3']; BOXES = [BOXES[1]]; pairOrdinals(); drawStep();
  return { saved, added, deleted: shown() };
})();
out.pending = (() => {
  const sent = [box('first'), box('survivor')];
  BOXES = [sent[1], box('fresh')];
  pairOrdinals(sent);
  return BOXES.map((el) => el.dataset.ord);
})();
out.noStatements = (() => { mk([['a:2', []], ['a:3', []]]); return at(0); })();
console.log(JSON.stringify(out));
"""


REVERSE = r"""
const row = { key: 'a:17', sheet: 'a', row: 17, v: '1' };
const other = { key: 'a:15', sheet: 'a', row: 15, v: '2' };
const S = { data: { path: 'p' }, dirty: false };
const t = (k) => k;
const sent = [], said = [];
const rowByKey = (k) => (k === other.key ? other : row);
const moveVersion = () => '';
const rowPairs = () => [{ es: 'e', kq: 'q' }];
const stmtIds = () => ['ES1'];
const heldStays = () => '';
const say = (s) => said.push(s);
const move = { from: 0, line: 0, ref: 'ES1', before: 'q', after: 'q', beforeEs: 'e', afterEs: 'e' };
const api = async (url, body) => {
  sent.push(body.restoreMove.picks);
  return { pairs: rowPairs(), v: '3', progress: {}, move: { target: {}, dropped: sent.length < 3 ? [{ label: 'g2', key: 'a:15:1', to: sent.length === 1 ? 'a:15:0' : 'a:17:1' }] : [] } };
};
async function drive() {
  Object.assign(globalThis, { drawTurn() {}, repaintRow() {}, drawProgress() {} });
  const entry = { source: row.key, dest: other.key, rowVersion: '', otherVersion: '', move, dropped: [{ label: 'g1' }] };
  await reverseTransfer(entry, true);
  await reverseTransfer(entry, false);
  console.log(JSON.stringify([...sent.map((p) => p.map((x) => x.label)), ...said,
    picksDropped('ES1', [{ label: 'g', key: 'a:15:0', to: 'a:15:1' }], false),
    picksDropped('ES1', [{ label: 'g', key: 'a:17:0', to: 'a:15:0' }], true)]));
}
"""

COMMIT = r"""
const sent = [{ es: '', kq: 'waiting' }, { es: 'moving', kq: 'q' }];
let boxes = sent.map((p) => ({ ...p }));
const drawn = [];
const row = { key: 'a:17', sheet: 'a', row: 17, v: '1', pairs: sent, i: 1 };
const other = { key: 'a:15', sheet: 'a', row: 15, i: 0 };
const S = { data: { path: 'p', numbers: {} }, flat: [other, row], dirty: true };
const el = { value: '', textContent: '', classList: { add() {}, remove() {} } };
const $ = () => el;
const pairsNow = () => boxes.map((p) => ({ ...p }));
const pairEls = () => [];
const current = () => row;
const stmtIds = () => [];
const pairsToCells = () => ({});
const rowPairs = (r) => r.pairs;
const holdsWords = () => false;
const quoteRun = () => ({ rows: [] });
const cxOn = () => true;
const t = (k) => k;
let pendingRefresh = null;
const moveVersion = () => '';
const drawPairs = (p) => drawn.push(p);
const api = async () => {
  // a statement typed in a new box while the save is on its way
  boxes.push({ es: 'new', kq: '' });
  return { pairs: [{ es: '', kq: 'waiting' }], move: { from: 0, row: 15, line: 0, ref: 'ES1', target: {} }, v: '2' };
};
function drive() {
  const nothing = () => {};
  Object.assign(globalThis, { awayReset: nothing, awayTally: () => 0, hideStale: nothing, heldIn: () => false,
    repaintRow: nothing, markKeyQuotes: nothing, undoPush: nothing, clearPending: nothing, say: nothing,
    drawTurn: nothing, drawProgress: nothing, pairOrdinals: nothing, staleMineDraw: nothing, tMethodNow: () => 'ipa',
    setTimeout: nothing, refreshCopies: nothing });
  commit(row).then(() => console.log(JSON.stringify(drawn)));
}
"""


def _check_restore(book, numbers):
    import openpyxl
    from copy import deepcopy
    before = book.read_bytes()
    original = numbers()[0]
    rows = sorted(int(k.split(":")[1]) for k, v in original.items() if k.startswith(DEMO_SHEET + ":") and v)
    first, second = rows[:2]
    cut = wb_mod.trim_rows(book, DEMO_SHEET, first, "before")
    try:
        check("453: first trim on a legacy file keeps the following reference",
              numbers()[0][f"{DEMO_SHEET}:{second - cut['count']}"] == original[f"{DEMO_SHEET}:{second}"])
        wb_mod.restore_trim(book, DEMO_SHEET, 2, cut["count"], cut["backup"])
        check("453: undo recovers all legacy references without changing the archive",
              numbers()[0] == original and cut["backup"].read_bytes() == before)
    finally:
        book.write_bytes(before)

    wb = openpyxl.load_workbook(book)
    bk = openpyxl.load_workbook(book)
    try:
        text = "Identical words"
        key = f"{DEMO_SHEET}:15:0"
        ws = wb[DEMO_SHEET]
        ws.cell(15, wb_mod.detect_columns(ws)["es"]).value = text
        rec = [wb_mod.reference_id(), 1, wb_mod.es_digest(text)]
        current = {"1": {"last": 1, "live": {}, "retired": {"ES1": rec}}}
        prior = {"1": {"last": 1, "live": {key: rec}, "retired": {}}}
        wb_mod.write_es_index(wb, current)
        fork = deepcopy(prior)
        fork["1"]["live"][key][0] = wb_mod.reference_id()
        wb_mod.write_es_index(bk, fork)
        refused = False
        try:
            wb_mod.shift_references(wb, book, DEMO_SHEET, 15, 0, 1, bk)
        except wb_mod.WorkbookError:
            refused = True
        check("453: an offline fork cannot claim a retired number even with identical words",
              refused and wb_mod.es_index(wb) == current and book.read_bytes() == before)
        wb_mod.write_es_index(bk, prior)
        wb_mod.shift_references(wb, book, DEMO_SHEET, 15, 0, 1, bk)
        check("453: matching backup restores the exact identity", wb_mod.es_index(wb) == prior)
        for name, bad in (("retirement key", {"1": dict(current["1"], retired={"ES2": rec})}),
                          ("duplicate number", {"1": dict(current["1"], live=fork["1"]["live"])}),
                          ("invalid identity", {"1": dict(current["1"], retired={"ES1": ["", *rec[1:]]})})):
            wb_mod.write_es_index(wb, bad)
            try:
                wb_mod.es_index(wb)
            except wb_mod.WorkbookError:
                check("453: refuses " + name, True)
            else:
                check("453: refuses " + name, False)
    finally:
        wb.close()
        bk.close()


def _check_external_rows(root):
    import openpyxl
    from copy import deepcopy

    import zipfile
    from unittest.mock import patch

    folder = root / "Synthetic external edits"
    folder.mkdir()
    path = folder / "Synthetic.xlsx"
    def make(rows, indexed=True):
        book = openpyxl.Workbook()
        ws = book.active
        ws.title = "Initial"
        ws.append(wb_mod.HEADER)
        for i, statements in enumerate(rows, 1):
            ws.append(["Synthetic", f"00:00:{i:02}", wb_mod.join_entries(statements),
                       f"Synthetic transcript {i}"])
        state = wb_mod.indexed_statements(book, path) if indexed else {}
        if indexed:
            wb_mod.write_es_index(book, state)
        book.save(path)
        book.close()
        return deepcopy(state.get("1"))

    def edit(row, entries):
        book = openpyxl.load_workbook(path)
        book["Initial"].cell(row, 3).value = wb_mod.join_entries(entries)
        book.save(path)
        book.close()

    def stored():
        book = openpyxl.load_workbook(path)
        try:
            return wb_mod.es_index(book)["1"]
        finally:
            book.close()

    for before, after in ((["same", "same"], ["same"]), (["same"], ["same", "same"])):
        original = make([before, ["stable"]])
        edit(2, after)
        book = openpyxl.load_workbook(path)
        try:
            state = wb_mod.indexed_statements(book, path)["1"]
        finally:
            book.close()
        check("453: external duplicate count change retires every ambiguous reference",
              all(state["retired"].get(f"ES{rec[1]}") == rec for key, rec in original["live"].items()
                  if key.startswith("Initial:2:"))
              and all(state["live"][f"Initial:2:{i}"][1] > original["last"] for i in range(len(after)))
              and state["live"]["Initial:3:0"] == original["live"]["Initial:3:0"])

    original = make([["same", "same"], ["same"]])
    edit(2, ["same"])
    book = openpyxl.load_workbook(path)
    try:
        state = wb_mod.indexed_statements(book, path)["1"]
    finally:
        book.close()
    check("453: external duplicate deletion does not retire the same text at another passage",
          state["live"]["Initial:2:0"][1] > original["last"]
          and state["live"]["Initial:3:0"] == original["live"]["Initial:3:0"])

    original = make([["before"], ["changed"], ["surviving"]])
    edit(3, ["replacement"])
    snapshot = path.read_bytes()
    cut = wb_mod.trim_rows(path, "Initial", 3, "before")
    state = stored()
    replacement = state["retired"].get("ES4")
    check("453: trim retires the reconciled external replacement and preserves the surviving identity",
          state["live"] == {"Initial:2:0": original["live"]["Initial:4:0"]}
          and state["retired"].get("ES2") == original["live"]["Initial:3:0"]
          and replacement is not None and replacement[2] == wb_mod.es_digest("replacement"))
    edit(2, ["changed survivor"])
    wb_mod.restore_trim(path, "Initial", 2, cut["count"], cut["backup"])
    restored = stored()
    check("453: undo reconciles a survivor edited after trim and restores exact archived identities",
          restored["live"]["Initial:2:0"] == original["live"]["Initial:2:0"]
          and replacement is not None and restored["live"]["Initial:3:0"] == replacement
          and restored["live"]["Initial:4:0"][1:] == [5, wb_mod.es_digest("changed survivor")]
          and restored["retired"].get("ES3") == original["live"]["Initial:4:0"]
          and cut["backup"].read_bytes() == snapshot)

    def archives():
        return set((folder / "_Archive").glob("*.xlsx"))

    make([["legacy"]], indexed=False)
    snapshot, prior_archives = path.read_bytes(), archives()
    check("453: deliberately opening a legacy workbook leaves its bytes and archives unchanged",
          wb_mod.reconcile_open(path) is None and path.read_bytes() == snapshot and archives() == prior_archives)

    original = make([["first"], ["stable"]])
    snapshot, prior_archives = path.read_bytes(), archives()
    check("453: deliberately opening an unchanged indexed workbook writes nothing",
          wb_mod.reconcile_open(path) is None and path.read_bytes() == snapshot and archives() == prior_archives)

    previous = original["live"]["Initial:2:0"]
    for number, new in enumerate(("second", "third", "first"), start=3):
        edit(2, [new])
        snapshot, prior_archives = path.read_bytes(), archives()
        backup = wb_mod.reconcile_open(path)
        state = stored()
        check("453: participant open reconciles an external edit, with its own exact archive and fresh identity",
              backup is not None and backup.read_bytes() == snapshot and archives() == prior_archives | {backup}
              and state["live"]["Initial:2:0"][1:] == [number, wb_mod.es_digest(new)]
              and state["retired"].get(f"ES{previous[1]}") == previous
              and state["live"]["Initial:3:0"] == original["live"]["Initial:3:0"])
        previous = state["live"]["Initial:2:0"]
        snapshot, prior_archives = path.read_bytes(), archives()
        check("453: reopening the reconciled workbook does not write or archive it again",
              wb_mod.reconcile_open(path) is None and path.read_bytes() == snapshot and archives() == prior_archives)

    edit(2, ["outside the app"])
    snapshot, prior_archives = path.read_bytes(), archives()
    request = {"path": str(path)}
    background = idiograph_routes.api_open(dict(request, reconcile="true"))
    check("453: a refresh or query string leaves an externally changed workbook alone",
          "esBackup" not in background and path.read_bytes() == snapshot and archives() == prior_archives)
    opened = idiograph_routes.api_open(dict(request, reconcile=True))
    saved = folder / "_Archive" / opened["esBackup"]
    with zipfile.ZipFile(saved) as old, zipfile.ZipFile(path) as new:
        check("453: the deliberate open names the backup, returns permanent numbers and changes only properties",
              not wb_mod.written_here(path) and saved.read_bytes() == snapshot and opened["numbers"]["Initial:2"] == ["ES6"]
              and old.namelist() == new.namelist()
              and all(old.read(name) == new.read(name) for name in old.namelist() if name != "docProps/custom.xml"))

    edit(2, ["interrupted"])
    write = wb_mod.write_protected
    def competing_edit(*args, **kwargs):
        edit(2, ["a later edit"])
        return write(*args, **kwargs)

    with patch.object(wb_mod, "write_protected", competing_edit):
        try:
            wb_mod.reconcile_open(path)
        except wb_mod.WorkbookError:
            refused = True
        else:
            refused = False
    book = openpyxl.load_workbook(path)
    try:
        check("453: an edit arriving after the backup is never overwritten",
              refused and book["Initial"].cell(2, 3).value == "a later edit" and stored()["last"] == 6)
    finally:
        book.close()

    edit(2, ["Excel holds this edit"])
    snapshot, prior_archives = path.read_bytes(), archives()
    lock = wb_mod.lock_file(path)
    lock.write_bytes(b"pretend Excel lock")
    refused = False
    try:
        wb_mod.reconcile_open(path)
    except wb_mod.WorkbookError:
        refused = True
    finally:
        lock.unlink()
    check("453: open reconciliation refuses while Excel holds the workbook, before any archive or mutation",
          refused and path.read_bytes() == snapshot and archives() == prior_archives)

    project_file = root / "idiograph-project.json"
    project_bytes = project_file.read_bytes()
    project_file.write_text(json.dumps(dict(json.loads(project_bytes), method="ta")), encoding="utf-8")
    try:
        check("453: deliberate open never reconciles references in a thematic analysis project",
              wb_mod.reconcile_open(path) is None and path.read_bytes() == snapshot and archives() == prior_archives)
    finally:
        project_file.write_bytes(project_bytes)

    import gets as gets_mod
    import themes as themes_mod

    make([["first"], ["stable"]])
    edit(2, ["replacement"])
    check("453: sparse ES fixture reconciles its replacement", wb_mod.reconcile_open(path) is not None)
    read = themes_mod.read_cards(path)
    board = themes_mod.blank_version(read["cards"])
    outline = themes_mod.outline(read, board)
    sparse = {"Initial:2:0": "ES3", "Initial:3:0": "ES2"}
    snap = gets_mod.snapshot_read(path)
    check("453: PET outline, GET snapshot and incremental row copy carry persisted sparse references",
          {s["key"]: s.get("sid") for s in outline["unplaced"]} == sparse
          and {k: line.get("sid") for k, line in snap["lines"].items()} == sparse
          and gets_mod.row_lines(path, "Initial", 2)["Initial:2:0"].get("sid") == "ES3")
    card_key = gets_mod.card_of(folder.name, "es", "Initial:2:0")
    card = {"text": "replacement", "x": 0, "y": 0}
    shown = gets_mod.cards_shown({"cards": {card_key: card}}, {"cases": {folder.name: snap}})
    item = gets_mod.item_of(snap, card_key, card)
    check("453: copied statement reference appears on both GET card and table item",
          shown[0].get("sid") == item.get("sid") == "ES3")

    legacy_copy = deepcopy(snap)
    for line in legacy_copy["lines"].values():
        line.pop("sid", None)
    check("453: absent references leave older GETs hashes and copy identities untouched",
          gets_mod.snap_hash(legacy_copy) == gets_mod.snap_hash(snap)
          and not gets_mod.changed_references(legacy_copy, snap)
          and "sid" not in gets_mod.item_of(legacy_copy, card_key, card))
    replacement_copy = deepcopy(snap)
    replacement_copy["lines"]["Initial:2:0"]["sid"] = "ES4"
    check("453: equal words with a different persisted identity still mark a copy changed",
          gets_mod.changed_references(snap, replacement_copy)
          and gets_mod.copy_counts(folder.name, snap, replacement_copy, {})["statements_changed"] == [card_key])

    data = {"cases": {folder.name: replacement_copy},
            "boards": [{"id": "b1", "cards": {card_key: card}}]}
    with patch.object(gets_mod, "held_of", return_value=(data, [{"case": folder.name}])):
        refreshed = gets_mod.copies_refreshed(root, path, gets_mod.workbook_lines(path), dry=True)
    check("453: refreshing a copy never overwrites a different ES at the same position",
          refreshed["missing"] == ["Initial:2:0"] and not refreshed["statements"]
          and refreshed["boards"][0]["missing"] == [card_key])

    edit(2, ["replacement", "replacement"])
    pending_bytes = path.read_bytes()
    pending = themes_mod.read_cards(path)
    transient = [c for c in pending["cards"] if c["row"] == 2]
    pending_outline = themes_mod.outline(pending, board)
    pending_snap = gets_mod.snapshot_read(path)
    check("453: a transient reconciliation never supplies permanent references to new copied slots",
          len(transient) == 2 and all(c.get("sid_pending") for c in transient)
          and all("sid" not in line for line in pending_snap["lines"].values() if line["row"] == 2)
          and all("sid" not in line for line in gets_mod.row_lines(path, "Initial", 2).values())
          and all("sid" not in st for st in pending_outline["unplaced"] if st["key"].startswith("Initial:2:"))
          and pending_snap["lines"]["Initial:3:0"].get("sid") == "ES2")

    ids, keys = idiograph_cli.ids_of(pending)
    answer, lines = idiograph_cli.statements_at({"case": folder.name}, path)
    shown = idiograph_cli.shown_board(pending, board, ids)
    check("453: CLI and MCP previews retain the stable id and use position keys for transient statements",
          ids == {"Initial:3:0": "ES2"} and keys == {"ES2": "Initial:3:0"}
          and {s["key"]: s["id"] for s in answer["statements"]}
          == {"Initial:2:0": None, "Initial:2:1": None, "Initial:3:0": "ES2"}
          and {s["key"]: s["id"] for s in shown["unplaced"]}
          == {"Initial:2:0": None, "Initial:2:1": None, "Initial:3:0": "ES2"}
          and all(any(line.startswith(f"  {c['key']}  ") for line in lines)
                  and idiograph_cli.statement_key(c["sid"], pending, keys) is None
                  and idiograph_cli.statement_key(c["key"], pending, keys) == c["key"]
                  for c in transient)
          and path.read_bytes() == pending_bytes)

    background = idiograph_routes.case_payload(path)
    preview = themes_mod.state(path, folder.name, read=pending)
    merged = themes_mod.merge(pending["cards"], board, pending["quotes"])
    check("453: read-only previews keep pending passage slots blank and omit transient Inspector ids",
          background["numbers"] == {"Initial:2": ["", ""], "Initial:3": ["ES2"]}
          and preview["sids"] == {"Initial:3:0": "ES2"}
          and all({c["key"]: c["sid"] for c in shown["cards"] if "sid" in c}
                  == {"Initial:3:0": "ES2"}
                  and all("sid_pending" not in c for c in shown["cards"])
                  for shown in (preview, merged))
          and all(c.get("sid") and c.get("sid_pending") for c in transient)
          and path.read_bytes() == pending_bytes)

    make([["legacy one"], ["legacy two"]], indexed=False)
    legacy = themes_mod.read_cards(path)
    legacy_answer, _ = idiograph_cli.statements_at({"case": folder.name}, path)
    check("453: CLI and MCP preserve transcript-order ids for an untouched legacy workbook",
          idiograph_cli.ids_of(legacy)[0] == {"Initial:2:0": "ES1", "Initial:3:0": "ES2"}
          and [s["id"] for s in legacy_answer["statements"]] == ["ES1", "ES2"])


def _check_external_timepoints(root):
    import openpyxl
    import themes
    from unittest.mock import patch

    folder = root / "Synthetic timepoints"
    working = folder / "Working"
    working.mkdir(parents=True)
    path = folder / "Synthetic.xlsx"
    progress = working / "Synthetic.progress.json"
    mapping = json.dumps({"timepoints": {"Later": 2}})
    project_file = root / "idiograph-project.json"
    project_bytes = project_file.read_bytes()

    def stored():
        book = openpyxl.load_workbook(path)
        try:
            return wb_mod.es_index(book)
        finally:
            book.close()

    def archives():
        return set((folder / "_Archive").glob("*.xlsx"))

    try:
        project_file.write_text(json.dumps(dict(json.loads(project_bytes), method="ipa",
                                                timepoints=[{"label": "T1"}, {"label": "T2"}])), encoding="utf-8")
        progress.write_text(mapping, encoding="utf-8")
        book = openpyxl.Workbook()
        book.active.title = "Initial"
        book.create_sheet("Later")
        for sheet in book.worksheets:
            sheet.append(wb_mod.HEADER)
            for n in (1, 2):
                sheet.append(["Synthetic", f"00:00:0{n}", f"Statement {n}", "Synthetic transcript"])
        wb_mod.write_es_index(book, wb_mod.indexed_statements(book, path))
        book.save(path)
        book.close()

        original = stored()
        first, later = original["1"]["live"]["Initial:2:0"], original["2"]["live"]["Later:2:0"]
        check("453: both timepoints have their own ES1 with distinct permanent identities",
              first[1] == later[1] == 1 and first[0] != later[0])
        book = openpyxl.load_workbook(path)
        book["Later"].cell(2, 3).value = "External replacement"
        book.save(path)
        book.close()
        snapshot, prior_archives = path.read_bytes(), archives()

        for name, broken in (("missing progress", None), ("torn progress", '{"timepoints":'),
                             ("empty assignments", '{"timepoints": {}}'),
                             ("swapped assignments", '{"timepoints": {"Initial": 2}}')):
            if broken is None:
                progress.unlink()
            else:
                progress.write_text(broken, encoding="utf-8")
            for action in (themes.read_cards, wb_mod.reconcile_open):
                try:
                    action(path)
                except wb_mod.WorkbookError as exc:
                    refused = "timepoints" in str(exc)
                else:
                    refused = False
                check(f"453: {action.__name__} refuses {name} without changing ES references",
                      refused and path.read_bytes() == snapshot and stored() == original and archives() == prior_archives)

        progress.write_text(mapping, encoding="utf-8")
        archive = wb_mod.archive_copy

        def lose_progress(*args, **kwargs):
            kept = archive(*args, **kwargs)
            progress.unlink()
            return kept

        with patch.object(wb_mod, "archive_copy", lose_progress):
            try:
                wb_mod.reconcile_open(path)
            except wb_mod.WorkbookError:
                refused = True
            else:
                refused = False
        copies = archives() - prior_archives
        check("453: losing progress during the backup leaves the workbook intact",
              refused and path.read_bytes() == snapshot and len(copies) == 1
              and next(iter(copies)).read_bytes() == snapshot)
        prior_archives = archives()
        progress.write_text(mapping, encoding="utf-8")
        backup = wb_mod.reconcile_open(path)
        state = stored()
        check("453: restoring the timepoint assignment lets reconciliation change only the affected scope",
              backup is not None and backup.read_bytes() == snapshot and archives() == prior_archives | {backup}
              and state["1"] == original["1"] and state["2"]["last"] == 3
              and state["2"]["retired"] == {"ES1": later}
              and state["2"]["live"]["Later:3:0"] == original["2"]["live"]["Later:3:0"]
              and state["2"]["live"]["Later:2:0"][1:] == [3, wb_mod.es_digest("External replacement")])
    finally:
        project_file.write_bytes(project_bytes)


def _check_timepoint_cite(scratch):
    """A statement moved with its quote at T2 keeps "T2, " on every copy that cites its timepoint (idg-iai)."""
    import server as server_mod
    import themes as themes_mod

    root = scratch / "es-ids-lipa"
    shutil.rmtree(root, ignore_errors=True)
    source = support.source("demo/lipa/pristine")
    root.mkdir(parents=True)
    shutil.copy2(support.source("demo/lipa/idiograph-project.json"), root / "idiograph-project.json")
    for name in source.glob("idiograph-*.json"):
        shutil.copy2(name, root / name.name)
    for who in ("Arlo", "Hollis", "Nell"):
        (root / who / "Working").mkdir(parents=True)
        shutil.copy2(source / f"{who} - EN & ES.xlsx", root / who / f"{who} - EN & ES.xlsx")
        for side in (source / "Working").glob(f"{who}*"):
            shutil.copy2(side, root / who / "Working" / side.name)
    config = scratch / "es-ids-lipa-config.json"
    config.write_text(json.dumps({"root": str(root), "interviewer": "Adam"}), encoding="utf-8")
    kept = (server_mod.CONFIG_PATH, server_mod.ROOT_OVERRIDE, server_mod.STATE_MEMORY)
    try:
        server_mod.CONFIG_PATH, server_mod.ROOT_OVERRIDE = config, str(root)
        server_mod.STATE_MEMORY = {"recent": []}
        book = root / "Nell" / "Nell - EN & ES.xlsx"
        lgets = root / "idiograph-lgets.json"
        lpets = next((root / "Nell" / "Working").glob("*.lpets.json"))
        sheets = {sheet["name"]: sheet["rows"] for sheet in wb_mod.read_case(book)["sheets"]}
        placed = themes_mod.placed_sheets(book)
        found = None
        for key in json.loads(lgets.read_text(encoding="utf-8"))["cases"]["Nell"]["lines"]:
            sheet, row, line = themes_mod.split_card_key(key)
            if placed.get(sheet, 1) != 2:
                continue
            rows = sheets[sheet]
            at = next(n for n, r in enumerate(rows) if r["row"] == row)
            back = at - 1
            while back >= 0 and rows[back]["name"].strip() == "Adam":
                back -= 1
            if back < 0 or rows[back]["name"].strip() != rows[at]["name"].strip() or not rows[at]["pairs"]:
                continue
            if any(not pair["es"] for pair in rows[back]["pairs"] + rows[at]["pairs"]):
                continue
            found = (sheet, rows[back], rows[at], line)
            break
        if not found:
            skip("453: a move at T2 keeps each copy's timepoint label", "the longitudinal demo has no such passage")
            return
        sheet, before, after, line = found
        pairs = [dict(pair) for pair in after["pairs"]]
        pairs[line]["kq"] = " ".join(before.get("text", before.get("turn", "")).split()[:7])
        answer = idiograph_routes.api_commit({"path": str(book), "sheet": sheet, "row": after["row"], "v": after["v"],
                                              "pairs": pairs, "neighbours": {str(before["row"]): before["v"]}})
        move = answer.get("move") or {}
        key = themes_mod.card_key(sheet, move.get("row", 0), move.get("line", 0))
        line_of = json.loads(lgets.read_text(encoding="utf-8"))["cases"]["Nell"]["lines"].get(key) or {}
        copy = json.loads(lpets.read_text(encoding="utf-8"))["cases"]["T2"]["lines"].get(key) or {}
        check("453: the LGETs' and LPETs' lines of a statement moved at T2 keep its timepoint in their time",
              bool(move) and all(str(x.get("time", "")).startswith("T2, ") for x in (line_of, copy)),
              f"{line_of.get('time')} {copy.get('time')}")
    finally:
        server_mod.CONFIG_PATH, server_mod.ROOT_OVERRIDE, server_mod.STATE_MEMORY = kept


def _check_agent_move_and_import(scratch):
    """An agent's `turn write` moves a statement as the app does, and a QDPX import that joins a numbered participant
    numbers what it adds (idg-iai, idg-12x)."""
    import agent_changes
    import agent_log
    import cli
    import make_demo
    import openpyxl
    import server as server_mod
    import themes as themes_mod
    from .a244_qdpx import atlas
    from .a465_archive import make_project

    base = scratch / "es-ids-agent"
    shutil.rmtree(base, ignore_errors=True)
    root, cfg = make_project(base, server_mod)
    held = json.loads((root / server_mod.PROJECT_FILE).read_text(encoding="utf-8"))
    held["timepoints"] = [{"label": "T1", "description": "Before"}, {"label": "T2", "description": "Later"}]
    (root / server_mod.PROJECT_FILE).write_text(json.dumps(held), encoding="utf-8")
    book = root / "Juno" / "Juno - EN & ES.xlsx"
    pet_file = themes_mod.themes_path(book)
    get_file = root / "idiograph-gets.json"
    kept = (server_mod.ROOT_OVERRIDE, server_mod.CONFIG_PATH, server_mod.STATE_MEMORY, agent_changes.ALL_OPS,
            os.environ.get(agent_log.PLACE))
    server_mod.ROOT_OVERRIDE, server_mod.STATE_MEMORY = None, {"recent": []}
    agent_changes.ALL_OPS = None
    os.environ[agent_log.PLACE] = str(base / "agent-log.json")

    def run(*args):
        code, out, err = cli.run(["--config", str(cfg), "--json", *args])
        return code, (support.plain(json.loads(out)) if out.strip() else {}), err + (out if code else "")

    spec = base / "spec.json"

    def write(row, pairs, *flags):
        spec.write_text(json.dumps({"pairs": pairs, "request": "trim"}), encoding="utf-8")
        return run("turn", "write", "Juno", DEMO_SHEET, str(row), "--from", str(spec), *flags)

    def passage(n):
        return next(r for sh in wb_mod.read_case(book)["sheets"] if sh["name"] == DEMO_SHEET
                    for r in sh["rows"] if r["row"] == n)

    def heads():
        return book.read_bytes(), pet_file.read_bytes(), get_file.read_bytes()

    try:
        wb = openpyxl.load_workbook(book)
        ws = wb[DEMO_SHEET]
        cols = wb_mod.detect_columns(ws)
        for r, text, es, kq in ((15, "The early words live here", "statement 15", "early words"),
                                (17, "These later words come last", "statement 17", "later words")):
            for name, value in (("name", "Juno"), ("transcript", text), ("en", f"note {r}"), ("es", es), ("kq", kq)):
                ws.cell(r, cols[name]).value = value
        ws.cell(16, cols["name"]).value = "Ada"
        state = wb_mod.indexed_statements(wb, book)
        wb_mod.write_es_index(wb, state)
        wb.save(book)
        wb.close()
        number = lambda: idiograph_routes.statement_numbers(book)
        ref = number()[f"{DEMO_SHEET}:17"][0]
        start = heads()
        trimmed = [{"statement": "statement 17", "quote": "early words", "key": f"{DEMO_SHEET}:17:0"}]

        code, out, err = write(17, trimmed, "--dry-run")
        check("453: a turn write's dry run says the statement would move with its quote, and writes nothing",
              code == 0 and (out.get("moved") or {}).get("ref") == ref and out["moved"]["to_row"] == 15
              and heads() == start, err + json.dumps(out)[:300])
        code, out, err = write(17, [{"statement": "reworded", "quote": "early words"}])
        check("453: a reword without the statement's key that would move it is refused whole",
              code != 0 and "key" in err and heads() == start, err[-300:])
        code, out, err = write(17, trimmed)
        moved = out.get("moved") or {}
        record = agent_changes.read(root)
        run_id = record[-1].get("run") if record else None
        check("453: an agent's turn write moves a statement whose quote lies in the earlier passage, keeping its ES "
              "id, and says so",
              code == 0 and moved.get("ref") == ref and moved.get("key") == f"{DEMO_SHEET}:15:1"
              and [p["es"] for p in passage(15)["pairs"]] == ["statement 15", "statement 17"]
              and not passage(17)["pairs"] and number()[f"{DEMO_SHEET}:15"][-1] == ref
              and passage(17)["en"] == "note 17", err + json.dumps(out)[:300])
        board = json.loads(pet_file.read_text(encoding="utf-8"))["boards"][0]
        copy = json.loads(get_file.read_text(encoding="utf-8"))["cases"]["Juno"]["lines"]
        check("453: its card and its GETs copy follow, the board marked changed in a conversation",
              f"{DEMO_SHEET}:15:1" in board["cards"] and f"{DEMO_SHEET}:17:0" not in board["cards"]
              and board.get("changed", {}).get("by") == "agent" and copy[f"{DEMO_SHEET}:15:1"]["row"] == 15)
        code, out, err = run("agents", "undo-run", run_id or "none")
        check("453: one undo-run puts the workbook, the board and the copy back whole",
              code == 0 and heads() == start, err[-300:])

        code, out, err = write(15, [{"statement": "statement 15", "quote": "early words … later words",
                                     "key": f"{DEMO_SHEET}:15:0"}])
        check("453: a quote that now ends in the later passage takes its statement on to it",
              code == 0 and (out.get("moved") or {}).get("to_row") == 17 and not passage(15)["pairs"]
              and [p["es"] for p in passage(17)["pairs"]] == ["statement 15", "statement 17"],
              err + json.dumps(out)[:300])
        run("agents", "undo-run", agent_changes.read(root)[-1].get("run") or "none")

        code, out, err = write(17, [{"statement": "statement 17", "quote": "later words", "key": f"{DEMO_SHEET}:17:0"},
                                    {"statement": "", "quote": "These later"}])
        code, out, err = write(17, trimmed + [{"statement": "", "quote": "These later"}])
        check("453: a passage with a quote waiting to be paired still moves its other statement, the quote staying",
              code == 0 and (out.get("moved") or {}).get("to_row") == 15
              and passage(17)["pairs"] == [{"es": "", "kq": '"These later"'}], err + json.dumps(out)[:300])
        both = [{"statement": "statement 15", "quote": "later words"}, {"statement": "statement 17", "quote": "later words"}]
        now = heads()
        code, out, err = write(15, both)
        check("453: two statements moving in one write are refused with nothing written",
              code != 0 and "one statement at a time" in err and heads() == now,
              err[-300:])

        # a QDPX import joining a numbered participant numbers what it adds at once
        # a numbered folder, so the package's participant of that name joins them; the name is taken from the demo's
        # own order, never written out, so area 74's names check never reads it as one (as area 487 does)
        who = make_demo.WRITTEN[0]
        (root / who).rename(root / f"P3 - {who}")
        rowan = root / f"P3 - {who}" / f"{who}{make_demo.EN_ES}"
        wb = openpyxl.load_workbook(rowan, rich_text=True)
        state = wb_mod.indexed_statements(wb, rowan)
        # a number left where the import will write, by a sheet of the same name since deleted in Excel
        state["2"] = {"last": 9, "live": {"Interview:3:0": ["a" * 32, 5, wb_mod.es_digest("an old statement")]},
                      "retired": {}}
        wb_mod.write_es_index(wb, state)
        wb_mod._atomic_save(wb, rowan)
        wb.close()
        was = idiograph_routes.statement_numbers(rowan)
        (root / "Imports").mkdir()
        (root / "Imports" / "atlas.qdpx").write_bytes(atlas())
        code, out, err = run("qdpx", str(root / "Imports" / "atlas.qdpx"), "--sources", f"1={who}::T2",
                             "--note", "their T2")
        read = themes_mod.read_cards(rowan)
        with themes_mod.scoped(2):
            later = themes_mod.read_cards(rowan)["cards"]
        now_numbers = idiograph_routes.statement_numbers(rowan)
        check("453: a QDPX import that joins a numbered participant gives its new statements ES numbers at once, the "
              "others' unchanged",
              code == 0 and later and all(c.get("sid") and not c.get("sid_pending") for c in later)
              and all(now_numbers[k] == v for k, v in was.items()),
              err[-300:] + json.dumps([(c["key"], c.get("sid")) for c in later])[:300] + str(len(read["cards"])))
        wb = openpyxl.load_workbook(rowan)
        scope = wb_mod.es_index(wb).get("2") or {"live": {}, "retired": {}}
        wb.close()
        new = (scope["live"].get("Interview:3:0") or [None, 0])[1]
        check("453: an import over a number left by other words retires it, never to be reused, and numbers the new "
              "statement",
              code == 0 and "ES5" in scope["retired"] and new > 9
              and [c.get("sid") for c in later if c["key"] == "Interview:3:0"] == [f"ES{new}"],
              err[-300:] + str(scope)[:300])
    finally:
        (server_mod.ROOT_OVERRIDE, server_mod.CONFIG_PATH, server_mod.STATE_MEMORY, agent_changes.ALL_OPS) = kept[:4]
        if kept[4] is None:
            os.environ.pop(agent_log.PLACE, None)
        else:
            os.environ[agent_log.PLACE] = kept[4]


def _check_move_review(scratch):
    """The review of the round above (22 December 2026): Undo past a waiting quote, a bare quote sent back unchanged,
    the copies' boards kept, marked and their bold carried, and the page's place for the statement that moved."""
    import agent_changes
    import agent_log
    import board_history
    import cli
    import gets as gets_mod
    import openpyxl
    import server as server_mod
    import themes as themes_mod
    from .a465_archive import make_project

    kept = (server_mod.ROOT_OVERRIDE, server_mod.CONFIG_PATH, server_mod.STATE_MEMORY, agent_changes.ALL_OPS,
            os.environ.get(agent_log.PLACE))
    sheet = DEMO_SHEET
    base = scratch / "es-ids-review"
    early, later = ("The early words live here", "These later words come last")

    def setup(name, first=("statement 15", "early words"), last=("statement 17", "later words")):
        place = base / name
        shutil.rmtree(place, ignore_errors=True)
        root, cfg = make_project(place, server_mod)
        server_mod.ROOT_OVERRIDE, server_mod.CONFIG_PATH, server_mod.STATE_MEMORY = None, cfg, {"recent": []}
        os.environ[agent_log.PLACE] = str(place / "agent-log.json")
        book = root / "Juno" / "Juno - EN & ES.xlsx"
        wb = openpyxl.load_workbook(book)
        ws = wb[sheet]
        cols = wb_mod.detect_columns(ws)
        for r, text, (es, kq) in ((15, early, first), (17, later, last)):
            for col, value in (("name", "Juno"), ("transcript", text), ("en", f"note {r}"), ("es", es), ("kq", kq)):
                ws.cell(r, cols[col]).value = value
        ws.cell(16, cols["name"]).value = "Ada"
        wb_mod.write_es_index(wb, wb_mod.indexed_statements(wb, book))
        wb.save(book)
        wb.close()
        # the GETs' copy of the two passages as the workbook now reads
        get_file = root / "idiograph-gets.json"
        data = json.loads(get_file.read_text(encoding="utf-8"))
        lines = data["cases"]["Juno"]["lines"]
        for r in (15, 17):
            for key in [k for k in lines if k.startswith(f"{sheet}:{r}:")]:
                del lines[key]
            lines.update(gets_mod.row_lines(book, sheet, r))
        get_file.write_text(json.dumps(data), encoding="utf-8")
        return root, cfg, book

    def passage(book, n):
        return next(r for sh in wb_mod.read_case(book)["sheets"] if sh["name"] == sheet
                    for r in sh["rows"] if r["row"] == n)

    def pairs(book, n):
        return [dict(p) for p in passage(book, n)["pairs"]]

    def change(book, row, ps, **extra):
        nums = idiograph_routes.statement_numbers(book)
        refs = lambda r: nums.get(f"{sheet}:{r}", [])
        other = 15 if row == 17 else 17
        restore = extra.pop("restore", None)
        seen = passage(book, other)["v"]
        body = {"path": str(book), "sheet": sheet, "row": row, "v": passage(book, row)["v"], "pairs": ps,
                "refs": refs(row), "expectedRefs": refs(row),
                "neighbours": {str(other): seen if restore else {"v": seen, "expectedRefs": refs(other)}}}
        if restore:
            body["restoreMove"] = dict(restore, expectedRefs=refs(restore["row"]))
        try:
            return idiograph_routes.api_commit(body)
        except wb_mod.WorkbookError as exc:
            return {"error": str(exc)}

    def write(cfg, row, spec, *flags):
        place = cfg.parent / "spec.json"
        place.write_text(json.dumps({"pairs": spec, "request": "trim"}), encoding="utf-8")
        code, out, err = cli.run(["--config", str(cfg), "--json", "turn", "write", "Juno", sheet, str(row), "--from",
                                  str(place), *flags])
        return code, (support.plain(json.loads(out)) if out.strip() else {}), err + (out if code else "")

    load = lambda path: json.loads(path.read_text(encoding="utf-8"))
    chosen_of = lambda path, gid: load(path)["boards"][0]["picks"].get(gid)
    move17 = [{"statement": "statement 17", "quote": "early words", "key": f"{sheet}:17:0"}]
    try:
        agent_changes.ALL_OPS = None
        # Undo, and Redo, of a move out of a passage with a quote waiting to be paired, a pick of that quote following it
        root, cfg, book = setup("lone", last=("statement 17\n\nsecond", "later words\n\ncome\n\nlast"))
        pet_file = themes_mod.themes_path(book)

        def pick(path, cards, quote):
            """The first label of the board holding `cards`, `quote` picked for it."""
            data = load(path)
            board = data["boards"][0]
            for g in board["groups"]:
                g["members"] = [m for m in g.get("members") or [] if m not in cards]
            board["groups"][0]["members"] += cards
            board.setdefault("picks", {})[board["groups"][0]["id"]] = [quote]
            path.write_text(json.dumps(data), encoding="utf-8")
            return board["groups"][0]["id"]

        group = pick(pet_file, [f"{sheet}:17:0", f"{sheet}:17:1"], f"{sheet}:17:2")
        was = (pairs(book, 15), pairs(book, 17), idiograph_routes.statement_numbers(book))
        moved = pairs(book, 17)
        moved[0]["kq"] = "early words"
        answer = change(book, 17, moved)
        move = answer.get("move") or {}
        check("453: a pick of a waiting quote follows it when the statement above it moves away",
              load(pet_file)["boards"][0]["picks"].get(group) == [f"{sheet}:17:1"],
              str(load(pet_file)["boards"][0]["picks"].get(group)))
        back = pairs(book, 15)
        back[move.get("line", 1)] = {"es": move.get("beforeEs"), "kq": move.get("before")}
        undone = change(book, 15, back, restore={"row": 17, "line": move.get("from"), "ref": move.get("ref")})
        check("453: Undo of a move puts the statement back above the quote waiting in the passage it left",
              (pairs(book, 15), pairs(book, 17), idiograph_routes.statement_numbers(book)) == was
              and load(pet_file)["boards"][0]["picks"].get(group) == [f"{sheet}:17:2"],
              str(undone.get("error") or (pairs(book, 17))))
        again = pairs(book, 17)
        again[0]["kq"] = move.get("after")
        redone = change(book, 17, again, restore={"row": 15, "line": move.get("line"), "ref": move.get("ref")})
        check("453: Redo moves it again, the waiting quote staying",
              bool(redone.get("move")) and [p["es"] for p in pairs(book, 17)] == ["second", ""], str(redone.get("error")))

        # a label's pick of a waiting quote, with no other card of the passage under the label, would be lost
        root, cfg, book = setup("lonepick", last=("statement 17", "later words\n\ncome last"))
        pet_file = themes_mod.themes_path(book)
        pick(pet_file, [f"{sheet}:17:0"], f"{sheet}:17:1")
        before = (book.read_bytes(), pet_file.read_bytes())
        answer = change(book, 17, [dict(pairs(book, 17)[0], kq="early words"), pairs(book, 17)[1]])
        check("453: a move that would lose a label's pick of a waiting quote is refused whole",
              "waiting" in str(answer.get("error")) and (book.read_bytes(), pet_file.read_bytes()) == before,
              str(answer)[:200])

        # a destination with a quote waiting is refused
        root, cfg, book = setup("lonedest", first=("statement 15", "early words\n\nlive here"))
        before = book.read_bytes()
        answer = change(book, 17, [dict(pairs(book, 17)[0], kq="early words")])
        check("453: a move into a passage with a quote waiting to be paired is refused, nothing written",
              bool(answer.get("error")) and book.read_bytes() == before, str(answer)[:200])

        # an agent's write: a quote held without inverted commas and sent back unchanged is unchanged
        root, cfg, book = setup("bare", first=("statement 15", "early words … later words"))
        code, out, err = write(cfg, 15, [{"statement": "reworded", "quote": "early words … later words",
                                          "key": f"{sheet}:15:0"}])
        check("453: an agent rewording a statement moves nothing when its bare quote comes back unchanged",
              code == 0 and not out.get("moved") and [p["es"] for p in pairs(book, 15)] == ["reworded"],
              err[-200:] + json.dumps(out.get("moved")))
        root, cfg, book = setup("sibling", last=("statement 17\n\nsecond", "later words\n\ncome last"))
        code, out, err = write(cfg, 17, move17 + [{"statement": "second", "quote": "come last",
                                                   "key": f"{sheet}:17:1"}])
        check("453: an agent moves a statement beside another whose bare quote is unchanged",
              code == 0 and bool(out.get("moved")) and [p["es"] for p in pairs(book, 17)] == ["second"], err[-200:])

        # every copy's board a move touches: kept in History first, marked changed last, the table's tick and bold
        root, cfg, book = setup("boards", first=("statement 15", "early words"), last=("statement 17", "later words"))
        get_file = root / "idiograph-gets.json"
        pet_file = themes_mod.themes_path(book)
        data = load(get_file)
        ticked = data["boards"][0]
        gid = ticked["groups"][0]["id"]
        key = f"{sheet}:15:0"
        ticked.setdefault("rows", {}).setdefault(gid, {})["Juno"] = {"quote": key, "note": "", "bold": [[0, 11]]}
        bare = dict(json.loads(json.dumps(ticked)), id="bare-board", name="Table alone")
        bare["cards"], bare["picks"], bare["discarded"] = {}, {}, []
        bare.pop("stacks", None)
        for g in bare["groups"]:
            g["members"] = []
        data["boards"].append(bare)
        get_file.write_text(json.dumps(data), encoding="utf-8")
        boards = lambda path: {str(b["id"]): b for b in load(path)["boards"]}
        count = lambda b: len(gets_mod.themes.history_known(b))
        kept_boards = lambda: {str(b["id"]): b for b in gets_mod.boards_of(gets_mod.load(root))}
        had = {i: count(b) for i, b in kept_boards().items()}
        # the PETs board's card holds the statement's words, so the reword lands on it
        data = load(pet_file)
        cards = data["boards"][0]["cards"]
        cards[key] = dict(next(iter(cards.values())), text="statement 15", x=4000, y=4000)
        pet_file.write_text(json.dumps(data), encoding="utf-8")
        code, out, err = write(cfg, 15, [{"statement": "statement 15 reworded",
                                          "quote": "The early words … later words", "key": key}])
        after = load(get_file)
        new_key = f"{sheet}:17:0"
        now = boards(get_file)
        check("453: an agent's move keeps each GETs board it touches in History first, one ticking the quote alone too",
              code == 0 and all(count(kept_boards()[i]) > had[i] for i in (str(ticked["id"]), "bare-board")),
              err[-200:] + str({i: (had[i], count(kept_boards()[i])) for i in had}))

        def unedited(board, state):
            return (board.get("changed") or {}).get("hash") == themes_mod.state_hash(themes_mod.made_state(state))

        check("453: each is marked changed in a conversation, its hash that of the board as the write left it",
              all(unedited(now[i], gets_mod.normal(now[i], after, hide=False)) for i in (str(ticked["id"]), "bare-board")))
        pet = load(pet_file)["boards"][0]
        check("453: and so is the PETs board, after the new words are on it",
              unedited(pet, themes_mod.normalise(pet)), str(pet.get("changed")))
        row = now["bare-board"]["rows"][gid]["Juno"]
        quote = after["cases"]["Juno"]["lines"].get(new_key, {}).get("quotes", [""])[0]
        check("453: the bold in a key quote stays on the same words through an agent's move",
              row.get("quote") == new_key and [quote[a:b] for a, b in row.get("bold") or []] == ["early words"],
              f"{row} {quote}")

        # a tick of a waiting quote on a passage the move would leave with no statement to keep it
        root, cfg, book = setup("tick", last=("statement 17", "later words\n\ncome last"))
        get_file = root / "idiograph-gets.json"
        data = load(get_file)
        gid = data["boards"][0]["groups"][0]["id"]
        data["boards"][0].setdefault("rows", {}).setdefault(gid, {})["Juno"] = {"quote": f"{sheet}:17:1", "note": ""}
        get_file.write_text(json.dumps(data), encoding="utf-8")
        heads = lambda: (book.read_bytes(), themes_mod.themes_path(book).read_bytes(), get_file.read_bytes())
        before = heads()
        code, out, err = write(cfg, 17, move17)
        check("453: a move that would lose the table's tick of a waiting quote is refused whole",
              code != 0 and "waiting" in err and heads() == before, err[-200:])
        code, out, err = write(cfg, 17, move17, "--dry-run")
        check("453: and its dry run refuses it too", code != 0 and "waiting" in err and heads() == before,
              str(code) + err[-200:] + json.dumps(out)[:200])
        root, cfg, book = setup("ticklonepick", last=("statement 17", "later words\n\ncome last"))
        pet_file = themes_mod.themes_path(book)
        pick(pet_file, [f"{sheet}:17:0"], f"{sheet}:17:1")
        code, out, err = write(cfg, 17, move17, "--dry-run")
        check("453: a dry run refuses a move that would lose a label's pick of a waiting quote",
              code != 0 and "waiting" in err, str(code) + err[-200:] + json.dumps(out)[:200])

        # a label with no other card of the passage picks the quote of a statement that stays
        def unpick_setup(name):
            root, cfg, book = setup(name, last=("statement 17\n\nsecond", "later words\n\ncome last"))
            pet_file = themes_mod.themes_path(book)
            gid = pick(pet_file, [f"{sheet}:17:0"], f"{sheet}:17:1")
            data = load(pet_file)
            data["boards"][0]["quoted"] = {f"{sheet}:17:1": '"come last"'}
            pet_file.write_text(json.dumps(data), encoding="utf-8")
            return root, cfg, book, pet_file, gid

        root, cfg, book, pet_file, gid = unpick_setup("unpick")
        chosen = lambda: (load(pet_file)["boards"][0]["picks"].get(gid), load(pet_file)["boards"][0].get("quoted"))
        was = chosen()
        answer = change(book, 17, [dict(pairs(book, 17)[0], kq="early words"), pairs(book, 17)[1]])
        move = answer.get("move") or {}
        dropped = move.get("dropped") or []
        check("453: a move that takes a label's pick of a quote that stays says which it took",
              [(d["label"], d["key"]) for d in dropped] == [(gid, f"{sheet}:17:1")] and not chosen()[0],
              str(answer.get("error") or move) + str(chosen()))
        back = pairs(book, 15)
        back[move.get("line", 1)] = {"es": move.get("beforeEs"), "kq": move.get("before")}
        undone = change(book, 15, back, restore={"row": 17, "line": move.get("from"), "ref": move.get("ref"),
                                                 "picks": dropped})
        check("453: and Undo puts the pick back as it was",
              chosen() == was and (undone.get("move") or {}).get("dropped") == [],
              str(undone.get("error") or chosen()))
        again = pairs(book, 17)
        again[0]["kq"] = move.get("after")
        redone = change(book, 17, again, restore={"row": 15, "line": move.get("line"), "ref": move.get("ref"),
                                                  "picks": (undone.get("move") or {}).get("dropped")})
        redrop = (redone.get("move") or {}).get("dropped") or []
        check("453: Redo takes it again, and says so",
              [d["key"] for d in redrop] == [f"{sheet}:17:1"] and not chosen()[0],
              str(redone.get("error") or redrop))
        back = pairs(book, 15)
        back[move.get("line", 1)] = {"es": move.get("beforeEs"), "kq": move.get("before")}
        change(book, 15, back, restore={"row": 17, "line": move.get("from"), "ref": move.get("ref"), "picks": redrop})
        check("453: and Undo after Redo puts it back again", chosen() == was, str(chosen()))

        # the agent's move says the same in the dry run and the answer, keeps the pick in History, and undo-run restores
        root, cfg, book, pet_file, gid = unpick_setup("unpickagent")
        had = pet_file.read_bytes()
        code, out, err = write(cfg, 17, move17 + [{"statement": "second", "quote": "come last",
                                                   "key": f"{sheet}:17:1"}], "--dry-run")
        check("453: an agent's dry run names the pick the move would take off",
              code == 0 and [p["key"] for p in out.get("picks") or []] == [f"{sheet}:17:1"]
              and pet_file.read_bytes() == had, err[-200:] + json.dumps(out)[:300])
        plain = cli.run(["--config", str(cfg), "turn", "write", "Juno", sheet, "17", "--from",
                         str(cfg.parent / "spec.json"), "--dry-run"])
        check("453: and says it in words", "would be taken off" in plain[1], plain[1][-300:] + plain[2][-200:])
        code, out, err = write(cfg, 17, move17 + [{"statement": "second", "quote": "come last",
                                                   "key": f"{sheet}:17:1"}])
        board = themes_mod.load(book)["boards"][0]
        held = [r for r in board_history.attached(board) if (r["state"].get("picks") or {}).get(gid)]
        check("453: and its answer names it, the board kept first in History with the pick",
              code == 0 and [p["key"] for p in out.get("picks") or []] == [f"{sheet}:17:1"]
              and not board["picks"].get(gid) and bool(held), err[-200:] + json.dumps(out.get("picks")))
        run_id = (agent_changes.read(root) or [{}])[-1].get("run")
        code, out, err = cli.run(["--config", str(cfg), "agents", "undo-run", run_id or "none"])
        check("453: and undo-run puts the pick back", code == 0 and chosen_of(pet_file, gid) == [f"{sheet}:17:1"],
              err[-200:])

        # a History revision keeps its pick through the move and its Undo
        root, cfg, book, pet_file, gid = unpick_setup("unpickrevision")
        data = themes_mod.load(book)
        themes_mod.kept_revision(data["boards"][0], name="mine", at=themes_mod.now_iso())
        themes_mod.write(book, data)

        def mine():
            board = themes_mod.load(book)["boards"][0]
            return [r["state"]["picks"].get(gid) for r in board_history.revisions(board) if r.get("name") == "mine"]

        had = mine()
        move = change(book, 17, [dict(pairs(book, 17)[0], kq="early words"), pairs(book, 17)[1]]).get("move") or {}
        back = pairs(book, 15)
        back[move.get("line", 1)] = {"es": move.get("beforeEs"), "kq": move.get("before")}
        change(book, 15, back, restore={"row": 17, "line": move.get("from"), "ref": move.get("ref"),
                                        "picks": move.get("dropped")})
        check("453: a History revision keeps its pick through a move and its Undo",
              had == [[f"{sheet}:17:1"]] and mine() == had, f"{had} {mine()}")

        # the pick that goes is the moving statement's own quote, the label holding the statement that stays
        both17 = move17 + [{"statement": "second", "quote": "come last", "key": f"{sheet}:17:1"}]
        root, cfg, book = setup("unpickmoved", last=("statement 17\n\nsecond", "later words\n\ncome last"))
        pet_file = themes_mod.themes_path(book)
        pick(pet_file, [f"{sheet}:17:1"], f"{sheet}:17:0")
        said = lambda out: " ".join(line for line in out.splitlines() if "the pick" in line)
        write(cfg, 17, both17, "--dry-run")
        plain = cli.run(["--config", str(cfg), "turn", "write", "Juno", sheet, "17", "--from",
                         str(cfg.parent / "spec.json"), "--dry-run"])
        check("453: a dry run that would drop the moving statement's own pick says its quote would move away",
              "quote would move with" in said(plain[1]) and "no card left" not in said(plain[1]),
              plain[1][-300:] + plain[2][-200:])
        (cfg.parent / "spec.json").write_text(json.dumps({"pairs": both17, "request": "trim"}), encoding="utf-8")
        done = cli.run(["--config", str(cfg), "turn", "write", "Juno", sheet, "17", "--from",
                        str(cfg.parent / "spec.json")])
        check("453: and the answer says it moved away",
              "quote moved with" in said(done[1]) and "no card left" not in said(done[1]),
              done[1][-300:] + done[2][-200:])

        # a dry run refuses what the write would: a History not all here, and a copy out of step
        for name, words, spoil in (("dryaway", "History is not on this computer", "away"), ("drystale", "Refresh", "stale")):
            root, cfg, book, pet_file, gid = unpick_setup(name)
            if spoil == "away":
                data = themes_mod.load(book)
                themes_mod.kept_revision(data["boards"][0], name="mine", at=themes_mod.now_iso())
                themes_mod.write(book, data)
                for chunk in board_history.folder_of(pet_file).rglob("*.jsonl"):
                    chunk.unlink()
                board_history.reset()
            else:
                get_file = root / "idiograph-gets.json"
                data = load(get_file)
                lines = data["cases"]["Juno"]["lines"]
                lines[f"{sheet}:15:1"] = dict(lines[f"{sheet}:15:0"], sid="ES999")
                get_file.write_text(json.dumps(data), encoding="utf-8")
            before = (book.read_bytes(), pet_file.read_bytes())
            code, out, err = write(cfg, 17, both17, "--dry-run")
            real_code, _, real_err = write(cfg, 17, both17)
            check(f"453: a dry run refuses a move as the write does ({spoil})",
                  code != 0 and words in err and real_code != 0 and words in real_err
                  and (book.read_bytes(), pet_file.read_bytes()) == before,
                  str(code) + err[-200:] + str(real_code) + real_err[-200:])

        # moves that fail part way never cost a board its saved History: the second, of a statement the board does not
        # hold, writes the revision as the first found it, so its chunk comes back from those put aside
        root, cfg, book = setup("failtwice", last=("statement 17", "later words come last"))
        pet_file = themes_mod.themes_path(book)
        pick(pet_file, [f"{sheet}:17:0"], f"{sheet}:17:0")
        data = themes_mod.load(book)
        board = data["boards"][0]
        board["cards"].pop(f"{sheet}:15:0", None)
        for g in board["groups"]:
            g["members"] = [m for m in g["members"] if m != f"{sheet}:15:0"]
        board["discarded"] = [m for m in board.get("discarded") or [] if m != f"{sheet}:15:0"]
        themes_mod.kept_revision(board, name="mine", at=themes_mod.now_iso())
        themes_mod.write(book, data)
        start = (book.read_bytes(), pet_file.read_bytes())
        real = gets_mod.write

        def fail(*args, **kwargs):
            raise wb_mod.WorkbookError("disk gone")

        gets_mod.write = fail
        try:
            first = change(book, 17, [dict(pairs(book, 17)[0], kq="early words")])
            second = change(book, 15, [dict(pairs(book, 15)[0], kq="come last")])
        finally:
            gets_mod.write = real
        board_history.reset()
        try:
            held = [r.get("name") for r in board_history.revisions(themes_mod.load(book)["boards"][0])]
        except wb_mod.WorkbookError as exc:
            held = str(exc)
        check("453: two moves that fail part way put everything back, the saved History still there",
              "disk gone" in str(first.get("error")) and "disk gone" in str(second.get("error"))
              and (book.read_bytes(), pet_file.read_bytes()) == start and held == ["mine"],
              f"{held} {first.get('error')} {second.get('error')}")
    finally:
        (server_mod.ROOT_OVERRIDE, server_mod.CONFIG_PATH, server_mod.STATE_MEMORY, agent_changes.ALL_OPS) = kept[:4]
        if kept[4] is None:
            os.environ.pop(agent_log.PLACE, None)
        else:
            os.environ[agent_log.PLACE] = kept[4]

    # the page: the server counts the statement that moved among the statements, the page finds it among its boxes
    if not shutil.which("node"):
        skip("453: the page's place for a moved statement, under node", "node is not on this machine")
        return
    js = support.text("apps/idiograph/static/distil.js")
    at = js.index("async function commit(row, advance) {")
    run = support.run_node("\n".join([COMMIT, js[at:js.index("\n}\n", at) + 3], "drive();"]), scratch,
                           "es-ids-commit.js")
    reverse = js[js.index("async function reverseTransfer(entry, back) {"):]
    back = support.run_node("\n".join([REVERSE, reverse[:reverse.index("\n}\n") + 3],
                                      js[js.index("function picksDropped("):][:js[js.index("function picksDropped("):]
                                          .index("\n}\n") + 3], "drive();"]), scratch, "es-ids-reverse.js")
    check("453: the page's Undo sends back the picks the move took off, keeps those it takes itself and says so",
          back.stdout.strip() == json.dumps(
              [["g1"], ["g2"], "distil.move.pick_dropped_redo", "distil.move.quote_unpicked",
               "distil.move.pick_dropped", "distil.move.quote_unpicked_redo"], separators=(",", ":")),
          back.stdout[-200:] + back.stderr[-400:])
    check("453: typing during a save that moves a statement below a waiting quote keeps the waiting quote's box",
          run.stdout.strip() == '[[{"es":"","kq":"waiting"},{"es":"new","kq":""}]]', run.stdout[-200:] + run.stderr[-400:])


def test_es_ids(scratch):
    print("\n453. A statement's number is its ES id, and the card steps from statement to statement")
    import locks
    import server as server_mod
    import themes as themes_mod

    root = scratch / "es-ids-root"
    shutil.rmtree(root, ignore_errors=True)
    (root / "Juno" / "Working").mkdir(parents=True)
    book = root / "Juno" / "Juno - EN & ES.xlsx"
    shutil.copy2(support.DEMO_PRISTINE / "Juno - EN & ES.xlsx", book)
    for side in (support.DEMO_PRISTINE / "Working").glob("Juno - *"):
        shutil.copy2(side, root / "Juno" / "Working" / side.name)
    (root / server_mod.PROJECT_FILE).write_text(json.dumps({"name": "Dogs, an ES ids project",
                                                            "research_question": DEMO_QUESTION}), encoding="utf-8")
    config_file = scratch / "es-ids-config.json"
    config_file.write_text(json.dumps({"root": str(root), "interviewer": "Adam"}), encoding="utf-8")

    kept = (server_mod.CONFIG_PATH, server_mod.ROOT_OVERRIDE, server_mod.STATE_MEMORY, locks.WAIT)
    try:
        server_mod.CONFIG_PATH = config_file
        server_mod.ROOT_OVERRIDE = str(root)
        server_mod.STATE_MEMORY = {"recent": []}

        read = themes_mod.read_cards(book)
        ids = themes_mod.short_ids(read["cards"])
        flat = [ids[c["key"]] for c in read["cards"]]
        check("453: every statement's short id is ES1 on, in the order its cards are read, once each",
              flat == [f"ES{i}" for i in range(1, len(read["cards"]) + 1)] and len(read["cards"]) > 10)

        def numbers():
            got = idiograph_routes.statement_numbers(book)
            return got, [i for key in got for i in got[key]]
        got, listed = numbers()
        check("453: the numbers the route sends for each passage are those ids, passage by passage in the same order, "
              "and the open carries them",
              sorted(listed, key=lambda s: int(s[2:])) == flat and idiograph_routes.case_payload(book)["numbers"] == got
              and all(re.fullmatch(r"[^:]+:\d+", k) for k in got))

        _check_timepoint_cite(scratch)
        _check_agent_move_and_import(scratch)
        _check_move_review(scratch)
        server_mod.CONFIG_PATH = config_file
        server_mod.ROOT_OVERRIDE = str(root)
        _check_restore(book, numbers)
        _check_external_rows(root)
        _check_external_timepoints(root)
        # a passage holding two or more statements, and one after it, to delete a statement from
        case = wb_mod.read_case(book)
        sheet = next(s for s in case["sheets"] if s["name"] == DEMO_SHEET)
        many = [r for r in sheet["rows"] if len(got.get(f"{r['sheet']}:{r['row']}", [])) >= 2]
        row = many[0] if many else None
        if row is None:
            skip("453: a statement deleted retires its number", "the demo has no passage of two statements")
        else:
            key = f"{row['sheet']}:{row['row']}"
            before = got[key]
            pairs = [dict(p) for p in row["pairs"]]
            answer = idiograph_routes.api_commit({"path": str(book), "sheet": row["sheet"], "row": row["row"],
                                                  "en": row["en"], "v": row["v"], "pairs": pairs[1:]})
            after, now = numbers()
            check("453: a deletion retires its ES reference and reopening preserves the others",
                  answer["numbers"] == after and len(now) == len(listed) - 1
                  and now == [sid for sid in listed if sid != before[0]]
                  and len(after[key]) == len(before) - 1 and idiograph_routes.case_payload(book)["numbers"] == after)

        # the command line and the MCP server name a statement by its ES id, and no longer by S12
        reread = themes_mod.read_cards(book)
        sids, keys = idiograph_cli.ids_of(reread)
        first = next(k for k, sid in ids.items() if sid == "ES12")
        check("453: a statement named ES12, in either case, keeps its original key, and S12 names nothing",
              idiograph_cli.statement_key("ES12", reread, keys) == first
              and idiograph_cli.statement_key("es12", reread, keys) == first
              and idiograph_cli.statement_key(first, reread, keys) == first
              and idiograph_cli.statement_key("S12", reread, keys) is None and sids[first] == "ES12")
        # Synthetic adjacent passages, including the temporary loss of the last
        # words in the later passage. Never change an interviewer's notes.
        import openpyxl
        get_file = root / "idiograph-gets.json"
        shutil.copy2(support.DEMO_SHIPPED / get_file.name, get_file)
        pet_file = themes_mod.themes_path(book)
        pet_data = json.loads((support.DEMO_SHIPPED / "Working" / pet_file.name).read_text(encoding="utf-8"))
        board = pet_data["boards"][0]
        source_key, target_key = "Initial:17:0", "Initial:15:1"
        group = next(g["id"] for g in board["groups"] if source_key in g["members"])
        board["picks"][group] = [source_key]
        board["stacks"] = {source_key: ["Initial:17:1"]}
        board["cards"][source_key]["text"] = "statement 17"
        pet_file.write_text(json.dumps(pet_data), encoding="utf-8")
        get_data = json.loads(get_file.read_text(encoding="utf-8"))
        get_data["cases"]["Juno"]["lines"][source_key]["text"] = "statement 17"
        get_file.write_text(json.dumps(get_data), encoding="utf-8")
        wb = openpyxl.load_workbook(book)
        ws = wb[DEMO_SHEET]
        cols = wb_mod.detect_columns(ws)
        for r, text in [(15, "The early words live here"), (17, "These later words come last")]:
            for name, value in (("name", "Juno"), ("transcript", text), ("en", f"note {r}"),
                                ("es", f"statement {r}"), ("kq", "early words" if r == 15 else "early words … later words")):
                ws.cell(r, cols[name]).value = value
        ws.cell(16, cols["name"]).value = "Adam"
        wb.save(book)
        wb.close()
        def passage(n):
            return next(r for sh in wb_mod.read_case(book)["sheets"] if sh["name"] == DEMO_SHEET
                        for r in sh["rows"] if r["row"] == n)
        def change(src, dst, ps, **extra):
            return idiograph_routes.api_commit(dict(path=str(book), sheet=DEMO_SHEET, row=src["row"],
                v=src["v"], pairs=ps, neighbours={str(dst["row"]): dst["v"]}, **extra))
        # The fixture edited two already-numbered passages outside the app.
        # Only the deliberate open can establish references for the new words.
        opened = idiograph_routes.api_open({"path": str(book), "reconcile": True})
        a, b = passage(15), passage(17)
        original = numbers()[0]
        check("453: moving an externally edited statement starts with a saved reference",
              opened["numbers"] == original and bool(original[f"{DEMO_SHEET}:17"][0]))
        ref = original[f"{DEMO_SHEET}:17"][0]
        trimmed = [dict(b["pairs"][0], kq="early words")]
        snapshot = book.read_bytes()
        try:
            change(b, dict(a, v="stale"), trimmed)
        except wb_mod.WorkbookError:
            pass
        check("453: stale destination refuses both writes", snapshot == book.read_bytes())
        result = change(b, a, trimmed)
        check("453: trimming moves the same reference to the earlier passage and preserves both notes",
              result["move"]["ref"] == ref and not passage(17)["pairs"]
              and result["numbers"][f"{DEMO_SHEET}:15"][-1] == ref
              and passage(15)["en"] == "note 15" and passage(17)["en"] == "note 17")
        board = json.loads(pet_file.read_text(encoding="utf-8"))["boards"][0]
        copy = json.loads(get_file.read_text(encoding="utf-8"))["cases"]["Juno"]["lines"]
        check("453: the PET, stack, quote pick and GET copy follow the moved key",
              target_key in board["cards"] and source_key not in board["cards"]
              and target_key in next(g["members"] for g in board["groups"] if g["id"] == group)
              and board["picks"][group] == [target_key] and target_key in board["stacks"]
              and copy[target_key]["row"] == 15 and copy[target_key]["quotes"][1] == "early words")
        restored = change(passage(15), passage(17), a["pairs"] + b["pairs"],
                          restoreMove={"row": 17, "line": 0, "ref": ref})
        check("453: undo restores the exact pairs and references", restored["numbers"] == original
              and passage(17)["pairs"] == b["pairs"] and passage(15)["pairs"] == a["pairs"])
        change(passage(17), passage(15), trimmed)
        extended = change(passage(15), passage(17), a["pairs"] + b["pairs"])
        check("453: extending to the following passage keeps its reference", extended["numbers"] == original)
        earlier = [dict(b["pairs"][0], kq="The early words")]
        placed = change(passage(17), passage(15), earlier, refs=[ref], expectedRefs=[ref])
        ordered = placed["numbers"][f"{DEMO_SHEET}:15"]
        check("453: an earlier first word inserts before the existing quote and moves its neighbour's ID",
              placed["move"]["line"] == 0 and ordered == [ref] + original[f"{DEMO_SHEET}:15"]
              and passage(15)["pairs"] == earlier + a["pairs"])
        change(passage(15), passage(17), b["pairs"] + a["pairs"], refs=ordered, expectedRefs=ordered,
               restoreMove={"row": 17, "line": 0, "ref": ref, "expectedRefs": []})
        check("453: undo reverses the insertion and restores both passages in order", numbers()[0] == original)
        mixed = [{"es": "reworded statement 17", "kq": "early words"}]
        heads = lambda: (book.read_bytes(), pet_file.read_bytes(), get_file.read_bytes())
        snapshot = heads()
        stale = change(passage(17), passage(15), mixed, refs=[ref], expectedRefs=["ES0"])
        check("453: a mixed move with stale source ES identity refuses all writes",
              stale.get("status") == 409 and heads() == snapshot)
        try:
            change(passage(17), dict(passage(15), v="stale"), mixed, refs=[ref], expectedRefs=[ref])
        except wb_mod.WorkbookError:
            pass
        check("453: a mixed move with stale destination refuses all writes", heads() == snapshot)
        target = passage(15)
        refused = False
        try:
            change(passage(17), dict(target, v={"v": target["v"], "expectedRefs": ["ES0"]}),
                   mixed, refs=[ref], expectedRefs=[ref])
        except wb_mod.WorkbookError:
            refused = True
        check("453: identical destination words with stale ES references refuse the entire move",
              refused and heads() == snapshot)
        held_copy = get_file.read_bytes()
        outdated = json.loads(held_copy)
        outdated["cases"]["Juno"]["lines"][source_key]["sid"] = "ES99999"
        get_file.write_text(json.dumps(outdated), encoding="utf-8")
        snapshot = heads()
        try:
            change(passage(17), passage(15), mixed, refs=[ref], expectedRefs=[ref])
        except wb_mod.WorkbookError:
            pass
        check("453: a different ES in the board copy never inherits the moved words or reference", heads() == snapshot)
        get_file.write_bytes(held_copy)
        fresh_target = dict(target, v={"v": target["v"], "expectedRefs": original[f"{DEMO_SHEET}:15"]})
        combined = change(passage(17), fresh_target, mixed, refs=[ref], expectedRefs=[ref])
        check("453: rewording and trimming the same statement move its original ES with both changes",
              combined["move"]["beforeEs"] == b["pairs"][0]["es"]
              and combined["move"]["afterEs"] == mixed[0]["es"]
              and passage(15)["pairs"] == a["pairs"] + mixed and not passage(17)["pairs"]
              and combined["numbers"][f"{DEMO_SHEET}:15"][-1] == ref and numbers()[0] == combined["numbers"])
        board = json.loads(pet_file.read_text(encoding="utf-8"))["boards"][0]
        copy = json.loads(get_file.read_text(encoding="utf-8"))["cases"]["Juno"]["lines"]
        check("453: the moved PET card, stack, quote pick and GET copy take the combined edit",
              board["cards"][target_key]["text"] == mixed[0]["es"]
              and board["picks"][group] == [target_key] and target_key in board["stacks"]
              and copy[target_key]["text"] == mixed[0]["es"] and copy[target_key]["quotes"][1] == "early words")
        receiving_refs = combined["numbers"][f"{DEMO_SHEET}:15"]
        snapshot = heads()
        try:
            change(passage(15), passage(17), a["pairs"] + b["pairs"], refs=receiving_refs, expectedRefs=receiving_refs,
                   restoreMove={"row": 17, "line": 0, "ref": ref, "expectedRefs": ["ES0"]})
        except wb_mod.WorkbookError:
            pass
        check("453: reversing a mixed move with stale destination identity refuses all writes", heads() == snapshot)
        reversed_move = change(passage(15), passage(17), a["pairs"] + b["pairs"], refs=receiving_refs,
                               expectedRefs=receiving_refs,
                               restoreMove={"row": 17, "line": 0, "ref": ref, "expectedRefs": []})
        copy = json.loads(get_file.read_text(encoding="utf-8"))["cases"]["Juno"]["lines"]
        check("453: reversing a mixed move restores words, quote and original ES, including the GET copy",
              passage(15)["pairs"] == a["pairs"] and passage(17)["pairs"] == b["pairs"]
              and reversed_move["numbers"] == original and numbers()[0] == original
              and copy[source_key]["text"] == b["pairs"][0]["es"])
        first = passage(15)
        changed = change(first, passage(17), [{"es": "new early entry", "kq": ""}] + first["pairs"],
                         refs=[""] + original[f"{DEMO_SHEET}:15"])
        refs = changed["numbers"][f"{DEMO_SHEET}:15"]
        check("453: an earlier insert receives a new number and no old one changes",
              refs[1:] == original[f"{DEMO_SHEET}:15"] and refs[0] not in listed and ref in numbers()[1])
        change(passage(15), passage(17), first["pairs"], refs=refs[1:])
        undo = change(passage(15), passage(17), changed["pairs"], refs=refs)
        check("453: undo restores a retired number", undo["numbers"] == changed["numbers"])
        key = f"{DEMO_SHEET}:15"
        same = [{"es": "same words", "kq": "early words"}, {"es": "same words", "kq": "here"}]
        change(passage(15), passage(17), same, refs=refs)
        swapped = change(passage(15), passage(17), same[::-1], refs=refs[::-1], expectedRefs=refs)
        check("453: two identical statements keep their numbers when their quotes trade places",
              swapped["numbers"][key] == refs[::-1] and passage(15)["pairs"] == same[::-1])
        fresh = change(passage(15), passage(17), same[::-1], refs=["", refs[0]], expectedRefs=refs[::-1])
        new_ids = fresh["numbers"][key]
        check("453: a fresh box with identical text and quote retires the old reference",
              new_ids[0] not in refs and new_ids[1] == refs[0] and numbers()[0][key] == new_ids)
        after = json.loads(pet_file.read_text(encoding="utf-8"))["boards"][0]
        check("453: a replacement with identical words does not inherit the retired card’s PET",
              all("Initial:15:0" not in g["members"] for g in after["groups"]))
        prior = book.read_bytes()
        stale = change(passage(15), passage(17), same, refs=refs, expectedRefs=refs[::-1])
        check("453: a stale identity-only edit is refused even when cell text still agrees",
              stale.get("status") == 409 and prior == book.read_bytes())
        second = {"es": "another later statement", "kq": "later words"}
        added = change(passage(17), passage(15), b["pairs"] + [second], refs=[ref, ""], expectedRefs=[ref])
        two_refs = added["numbers"][f"{DEMO_SHEET}:17"]
        snapshot = heads()
        try:
            change(passage(17), passage(15), mixed + [dict(second, kq="here")], refs=two_refs, expectedRefs=two_refs)
        except wb_mod.WorkbookError:
            pass
        check("453: a save with two detectable transfers refuses the entire edit", heads() == snapshot)
        try:
            change(passage(17), passage(15), mixed + [dict(second, es="another edited statement")],
                   refs=two_refs, expectedRefs=two_refs)
        except wb_mod.WorkbookError:
            pass
        check("453: a transfer combined with rewording another statement refuses the entire edit", heads() == snapshot)
        # Both synthetic passages contain "words". The split quote can finish on either one.
        for ambiguous in ("words", "early … words"):
            original_target = passage(15)
            ps = [dict(b["pairs"][0], kq=ambiguous), second]
            stayed = change(passage(17), original_target, ps, refs=two_refs, expectedRefs=two_refs)
            check(f"453: ambiguous quote {ambiguous!r} keeps its original passage and both ES references",
                  not stayed.get("move") and passage(15) == original_target and passage(17)["pairs"] == ps
                  and stayed["numbers"][f"{DEMO_SHEET}:17"] == two_refs)
        # A passage can already hold a quote of another passage, for example
        # from a write that did not request automatic transfer. Swapping the
        # ES identities while keeping the quote slots still changes ownership.
        src = passage(17)
        ps = [dict(b["pairs"][0], kq="early words"), second]
        idiograph_routes.api_commit(dict(path=str(book), sheet=DEMO_SHEET, row=17,
            v=src["v"], pairs=ps, refs=two_refs, expectedRefs=two_refs))
        src, dst = passage(17), passage(15)
        swapped = [dict(ps[1], kq=ps[0]["kq"]), dict(ps[0], kq=ps[1]["kq"])]
        snapshot = heads()
        refused = False
        try:
            change(src, dst, swapped, refs=two_refs[::-1], expectedRefs=two_refs)
        except wb_mod.WorkbookError:
            refused = True
        check("453: a reordered ES receiving a cross-row quote in an unchanged quote cell refuses all writes",
              src["pairs"] == ps and refused and heads() == snapshot)
    finally:
        server_mod.CONFIG_PATH, server_mod.ROOT_OVERRIDE, server_mod.STATE_MEMORY, locks.WAIT = kept

    # the arrows and the pill, in node on the page's own functions
    if not shutil.which("node"):
        skip("453: the card's arrows and pill, under node", "node is not on this machine")
        return
    js = support.text("apps/idiograph/static/distil.js")
    at = js.index("const stmtIds = ")
    funcs = js[at:js.index("/* An arrow, or its key,", at)]
    run = support.run_node("\n".join([HARNESS, funcs, TAIL]), scratch, "es-ids-node.js")
    try:
        out = json.loads(run.stdout)
    except ValueError:
        out = None
    check("453: deleting a box while saving never hands its reference to the next box",
          out is not None and out.get("pending") == ["1", ""])
    check("453: the arrows' script ran", out is not None, run.stderr[-400:] + run.stdout[-200:])
    if out is None:
        return
    check("453: on the first statement up is disabled and down goes to the next passage with a statement, past an empty "
          "passage and an other speaker's turn, naming its first statement",
          out["first"]["up"] is True and out["first"]["down"] is False
          and out["first"]["to"] == [-1, 4] and "ES4" in out["first"]["downTitle"], str(out["first"]))
    check("453: from a passage of three statements up goes to the last statement before it and down to the first after it",
          out["range"]["to"] == [0, 6] and "ES1" in out["range"]["upTitle"] and "ES7" in out["range"]["downTitle"],
          str(out["range"]))
    check("453: from a passage with no statement both arrows stand, to the statements either side",
          out["empty"]["to"] == [0, 4] and out["empty"]["up"] is False and out["empty"]["down"] is False,
          str(out["empty"]))
    check("453: the last statement disables down, and a participant with none disables both",
          out["last"]["down"] is True and out["last"]["up"] is False and out["last"]["to"][1] == -1
          and out["noStatements"]["up"] is True and out["noStatements"]["down"] is True,
          str([out["last"], out["noStatements"]]))
    check("453: accessible arrow labels identify the target or say why the arrow is disabled",
          out["first"]["labels"][0] == "distil.step.no_previous" and "ES4" in out["first"]["labels"][1]
          and "ES6" in out["last"]["labels"][0] and out["last"]["labels"][1] == "distil.step.no_next")
    check("453: clearing a box hides its pill immediately and restoring its text brings the same id back",
          out["cleared"] == [None, "ES5", None] and out["restored"] == ["ES4", "ES5", None])
    check("453: another speaker's turn holding statements is passed, never landed on",
          out["other"]["to"] == [0, 4], str(out["other"]))
    check("453: each saved statement's own box carries its own ES id and an empty or unsaved one carries none, and after "
          "a deletion and a save the box left takes the number the server now gives it",
          out["pills"]["saved"] == ["ES4", "ES5", None] and out["pills"]["added"] == ["ES4", "ES5", None, None]
          and out["pills"]["deleted"] == ["ES3"], str(out["pills"]))
