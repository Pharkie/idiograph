"""Area 453: a statement's number is its ES id, and the card steps by statement (esnav, 10 December 2026).

A statement's short id is ES1 on, in the order `themes.short_ids` numbers them: the one source the Inspector, the command
line and the MCP server share and each statement's box on the card reads its ES23 from (`statement_numbers`, sent with the open
and again with every save, so a statement added or deleted renumbers them). The command line takes ES12 and no longer
S12. The card's arrows go to the previous and the next passage that holds a saved statement, past passages with none and
other speakers' turns, and are disabled at the first and the last.

What is checked: the ids `short_ids` gives and the passage-by-passage numbers the route sends are the same ones, in
order; a save that deletes a statement renumbers every later one in its answer, and so does the open; the command line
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
out.noStatements = (() => { mk([['a:2', []], ['a:3', []]]); return at(0); })();
console.log(JSON.stringify(out));
"""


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

        # a passage holding two or more statements, and one after it, to delete a statement from
        case = wb_mod.read_case(book)
        sheet = next(s for s in case["sheets"] if s["name"] == DEMO_SHEET)
        many = [r for r in sheet["rows"] if len(got.get(f"{r['sheet']}:{r['row']}", [])) >= 2]
        row = many[0] if many else None
        if row is None:
            skip("453: a statement deleted renumbers the rest", "the demo has no passage of two statements")
        else:
            key = f"{row['sheet']}:{row['row']}"
            before = got[key]
            pairs = [dict(p) for p in row["pairs"]]
            answer = idiograph_routes.api_commit({"path": str(book), "sheet": row["sheet"], "row": row["row"],
                                                  "en": row["en"], "v": row["v"], "pairs": pairs[1:]})
            after, now = numbers()
            check("453: a save that deletes a statement answers the renumbered ES ids, and the open sends the same, "
                  "one fewer in all and the ids still running from ES1 without a gap",
                  answer["numbers"] == after and len(now) == len(listed) - 1
                  and sorted(now, key=lambda s: int(s[2:])) == [f"ES{i}" for i in range(1, len(listed))]
                  and len(after[key]) == len(before) - 1 and idiograph_routes.case_payload(book)["numbers"] == after)

        # the command line and the MCP server name a statement by its ES id, and no longer by S12
        reread = themes_mod.read_cards(book)
        sids, keys = idiograph_cli.ids_of(reread)
        first = reread["cards"][11]["key"]
        check("453: a statement named ES12, in either case, is the twelfth, and S12 names nothing",
              idiograph_cli.statement_key("ES12", reread, keys) == first
              and idiograph_cli.statement_key("es12", reread, keys) == first
              and idiograph_cli.statement_key(first, reread, keys) == first
              and idiograph_cli.statement_key("S12", reread, keys) is None and sids[first] == "ES12")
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
