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
on an empty or an unsaved statement."""
from __future__ import annotations

import json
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

        _check_restore(book, numbers)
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
        pet_file.write_text(json.dumps(pet_data), encoding="utf-8")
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
        a, b = passage(15), passage(17)
        original = numbers()[0]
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
