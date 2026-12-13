"""Area 461: the last card out of a group takes the emptied group away (lastcard, 13 December 2026).

Adam, 12 December, from a group holding one card: "I can't remove an ES card from a group if there's only one left ... that's
basically a synonym for binning the group, because a group can't exist with no ES in it." Dragging the last card out of a PET
or a sub-PET, however a card leaves a group (let go on another group, let go with Alt held to leave where it lands, sent to the
sidebar), moves the card where it is let go and removes the emptied group in the same step, so one Undo brings the group back
whole, with its title, colour, place, description and the sub-PET it sat in. The same function runs on PETs, GETs, LPETs and
the thematic analysis boards. A group is empty when it holds no member, a card or a sub-group, and no sticky note: one that
still holds either stays. No animation and no toast. Agent parity: a move from the command line or the MCP server of the last
statement out of a label removes the emptied label, and the answer says so.

What is checked, in node on the page's own code: the last card out by a drop on another group, by Alt, and into the sidebar
each leave no group, the card where it went, and one Undo (`thSnap` and `thPut`, the step's own) brings the group back with
every field; a group left with a sub-group, a sticky note or another card stays; a sub-PET emptied goes and its PET stays;
dropping a card back on its own group changes nothing. And in Python on the applier: a move of the last statement out removes
the label and says so, a label with a sticky note or another statement stays, and a move of the last statement into the label
it is in changes nothing."""
from __future__ import annotations

import json
import shutil
from pathlib import Path

from . import support
from .support import check as said_check, skip
from .a455_cards_never_overlap import STUBS


def check(name, ok, detail=""):
    said_check(name, ok, json.dumps(detail, default=str)[:900])


HARNESS = r"""
const keep = (x) => JSON.parse(JSON.stringify(x));
const out = {};
const board = () => ({
  cards: { 'a:1:0': { x: 40, y: 40 }, 'a:2:0': { x: 40, y: 400 }, 'a:3:0': { x: 700, y: 40 }, 'a:4:0': { x: 700, y: 400 } },
  groups: [
    { id: 'g1', label: 'Time', note: 'about time', description: 'How time went', x: 20, y: 0, hue: 200, members: ['a:1:0'] },
    { id: 'g2', label: 'Place', x: 600, y: 0, members: ['a:3:0', 'a:4:0'] },
    { id: 'g3', label: 'Parent', x: 20, y: 300, members: ['g4', 'a:2:0'] },
    { id: 'g4', label: 'Child', x: 40, y: 340, members: [] },
  ],
  discarded: [], stacks: {}, stickies: [], picks: {}, waits: false,
});
const names = (v) => v.groups.map((g) => g.id);
const step = (v, fn) => { const before = thSnap(v, new Set()); const r = fn(); return { before, r }; };

// 1. the last card out, let go on another group
let v = board();
let s = step(v, () => thDrop(v, new Set(['a:1:0']), 'g2', null, false));
out.onto = keep({ gone: s.r.gone || [], groups: names(v), in2: thGroup(v, 'g2').members });
thPut(v, s.before);
const back = thGroup(v, 'g1');
out.undo = keep({ groups: names(v), g1: back, card: thParents(v)['a:1:0'] });

// 2. the last card out with Alt, where it lands
v = board();
s = step(v, () => thDrop(v, new Set(['a:1:0']), null, null, true));
out.alt = keep({ gone: s.r.gone || [], left: s.r.left, groups: names(v), parent: thParents(v)['a:1:0'] === undefined });
thPut(v, s.before);
out.altUndo = keep({ groups: names(v), members: thGroup(v, 'g1').members, note: thGroup(v, 'g1').note });

// 3. a group left with another card, a sub-group, a sticky note stays
v = board();
s = step(v, () => thDrop(v, new Set(['a:3:0']), null, null, true));
out.another = keep({ gone: s.r.gone || [], groups: names(v) });
v = board();
v.groups[0].members = ['a:1:0'];
v.groups[3].members = ['a:1:0'];
v.groups[0].members = ['g5'];
v.groups.push({ id: 'g5', label: 'Sub', x: 20, y: 60, members: ['a:1:0'] });
v.groups[3].members = [];
s = step(v, () => thDrop(v, new Set(['a:1:0']), 'g2', null, false));
out.sub = keep({ gone: s.r.gone || [], groups: names(v), g1: thGroup(v, 'g1').members });
v = board();
v.stickies = [{ id: 'n1', text: 'a note', x: 60, y: 60, in: 'g1' }];
s = step(v, () => thDrop(v, new Set(['a:1:0']), 'g2', null, false));
out.note = keep({ gone: s.r.gone || [], groups: names(v) });

// 4. a sub-PET emptied goes, its PET stays, one step back
v = board();
v.groups[3].members = ['a:3:0'];
v.groups[1].members = ['a:4:0'];
s = step(v, () => thDrop(v, new Set(['a:3:0']), 'g2', null, false));
out.subgone = keep({ gone: s.r.gone || [], groups: names(v), parent: thGroup(v, 'g3').members });
thPut(v, s.before);
out.subback = keep({ groups: names(v), parent: thGroup(v, 'g3').members, child: thGroup(v, 'g4').members });

// 5. a card dropped back on its own group changes nothing
v = board();
s = step(v, () => thDrop(v, new Set(['a:1:0']), 'g1', null, false));
out.same = keep({ gone: s.r.gone || [], groups: names(v), joined: s.r.joined });
v = board();
s = step(v, () => thDrop(v, new Set(['a:1:0']), 'g1', null, true));
out.altSame = keep({ gone: s.r.gone || [], groups: names(v) });

// 6. sent to the sidebar
v = board();
const homes = [thParents(v)['a:1:0']];
thDiscard(v, ['a:1:0']);
out.aside = keep({ gone: thEmptied(v, homes), groups: names(v), discarded: v.discarded });

// 7. a label dragged along with its card is not taken away
v = board();
const dragging = thMoving(v, new Set(['a:1:0']), new Set(['g1']));
s = step(v, () => thDrop(v, dragging, 'g2', null, false));
out.label = keep({ gone: s.r.gone || [], groups: names(v) });

// 8. a group whose every member is dragged goes along, unless Alt is held from the start, when the last card leaves it
v = board();
out.carry = [thMoving(v, ['a:1:0'], []).has('g1'), thMoving(v, ['a:1:0'], [], [], false).has('g1'),
  thMoving(v, [], ['g1'], [], false).has('g1')];
const alone = thMoving(v, ['a:1:0'], [], [], false);
s = step(v, () => thDrop(v, alone, null, null, true));
out.alone = keep({ gone: s.r.gone || [], groups: names(v) });

// 9. the group that goes along with its only card is set down while Alt is held and goes along again when it is let go
v = board();
TH.v = v;
const mv = thMoving(v, ['a:1:0'], []);
const drag = { moving: mv, implied: ['g1'], impliedOut: false, starts: { 'g1': { x: 20, y: 0 }, 'a:1:0': { x: 40, y: 40 } }, dx: 50, dy: 60 };
v.groups[0].x = 70; v.groups[0].y = 60;
thImplied(drag, true);
const down = [mv.has('g1'), v.groups[0].x, v.groups[0].y];
thImplied(drag, true);
thImplied(drag, false);
out.implied = keep({ down, up: [mv.has('g1'), v.groups[0].x, v.groups[0].y] });
thImplied(drag, true);
s = step(v, () => thDrop(v, mv, null, null, true));
out.impliedDrop = keep({ gone: s.r.gone || [], groups: names(v), left: s.r.left });

// 10. a stack takes the last card out of its group, and a label gone leaves the selection and the Inspector
v = board();
TH.v = v;
v.cards['a:1:0'].x = 40; v.stacks = {};
TH.sel.groups = new Set(['g1', 'g2']);
TH.lastPick = { kind: 'group', id: 'g1' };
let hm = thHomes(v, ['a:1:0']);
const stacked = thStackOnto(v, ['a:1:0'], 'a:3:0');
out.stack = keep({ stacked, gone: thEmptied(v, hm), groups: names(v), sel: [...TH.sel.groups], pick: TH.lastPick });

// 11. take out, back to Unplaced and set aside each take the emptied group
for (const way of ['leave', 'wait', 'aside']) {
  v = board();
  v.waits = true;
  hm = thHomes(v, ['a:1:0']);
  if (way === 'leave') thLeave(v, 'a:1:0');
  else if (way === 'wait') thSendWaiting(v, ['a:1:0']);
  else thDiscard(v, ['a:1:0']);
  out['via_' + way] = keep({ gone: thEmptied(v, hm), groups: names(v) });
}
// a sticky note keeps the group of a card taken out
v = board();
v.stickies = [{ id: 'n1', x: 1, y: 1, in: 'g1' }];
hm = thHomes(v, ['a:1:0']);
thLeave(v, 'a:1:0');
out.leaveNote = keep({ gone: thEmptied(v, hm), groups: names(v) });
console.log(JSON.stringify(out));
"""


def swap_run() -> dict:
    """A swap of two labels' contents in one change, and a label named by a later operation after it was emptied."""
    import themes_ai as ta
    b = {"items": ["a", "b", "c"], "quotes": {}, "picks": {},
         "groups": [{"id": "g1", "label": "Time", "members": ["a"]}, {"id": "g2", "label": "Place", "members": ["b", "c"]},
                    {"id": "g3", "label": "Parent", "members": []}, {"id": "g4", "label": "Child", "members": []}]}
    after, applied, refused, info = ta.revise_ops(b, [{"op": "move", "items": ["a"], "to": "g2"},
                                                      {"op": "move", "items": ["b"], "to": "g1"}])
    swap = {"refused": refused, "groups": [g["id"] for g in after["groups"]], "g1": after["groups"][0]["members"],
            "g2": after["groups"][1]["members"], "gone": info["gone"]}
    after, applied, refused, info = ta.revise_ops(b, [{"op": "move", "items": ["a"], "to": "g2"},
                                                      {"op": "retitle", "label": "g1", "title": "Later"}])
    named = {"refused": refused, "groups": [g["id"] for g in after["groups"]], "title": applied[1].get("title"),
             "emptied": applied[0].get("emptied")}
    return {"swap": swap, "named": named}


def agent_run() -> dict:
    """What the applier does with a move, as the command line and the MCP server run it."""
    import themes_ai as ta

    def board(**more):
        b = {"items": ["a", "b", "c", "d"], "quotes": {}, "picks": {},
             "groups": [{"id": "g1", "label": "Time", "members": ["a"]}, {"id": "g2", "label": "Place", "members": ["b", "c"]},
                        {"id": "g3", "label": "Parent", "members": ["g4", "d"]}, {"id": "g4", "label": "Child", "members": []}]}
        b.update(more)
        return b

    out = {}
    after, applied, refused, info = ta.revise_ops(board(), [{"op": "move", "items": ["a"], "to": "g2"}])
    out["last"] = {"groups": [g["id"] for g in after["groups"]], "g2": after["groups"][0]["members"], "applied": applied,
                   "refused": refused, "gone": info["gone"], "said": ta.change_line(applied, board())}
    after, applied, refused, info = ta.revise_ops(board(), [{"op": "move", "items": ["b"], "to": "g1"}])
    out["another"] = {"groups": [g["id"] for g in after["groups"]], "gone": info["gone"], "applied": applied}
    after, applied, refused, info = ta.revise_ops(board(noted=["g1"]), [{"op": "move", "items": ["a"], "to": "g2"}])
    out["note"] = {"groups": [g["id"] for g in after["groups"]], "gone": info["gone"], "applied": applied}
    after, applied, refused, info = ta.revise_ops(board(), [{"op": "move", "items": ["a"], "to": "g1"}])
    out["same"] = {"groups": [g["id"] for g in after["groups"]], "gone": info["gone"], "applied": applied}
    after, applied, refused, info = ta.revise_ops(board(), [{"op": "move", "items": ["a"], "to": None}])
    out["out"] = {"groups": [g["id"] for g in after["groups"]], "gone": info["gone"], "emptied": applied[0].get("emptied")}
    b = board()
    b["groups"][3]["members"] = ["a"]
    b["groups"][0]["members"] = []
    after, applied, refused, info = ta.revise_ops(b, [{"op": "move", "items": ["a"], "to": "g2"}])
    out["sub"] = {"groups": [g["id"] for g in after["groups"]], "parent": after["groups"][2]["members"], "gone": info["gone"]}
    return out


def test_last_card_out(scratch: Path):
    print("\n461. The last card out of a group takes the emptied group away, as one step one Undo brings back whole, on the "
          "canvas and for an agent (lastcard, 13 December 2026)")
    base = scratch / "last-card-461"
    shutil.rmtree(base, ignore_errors=True)
    base.mkdir(parents=True)
    node = shutil.which("node")
    if not node:
        skip("461: the page's own code in node", "node is not on this machine")
    else:
        script = support.i18n_js() + STUBS + support.text("apps/idiograph/static/themes.js") + HARNESS
        ran = support.run_node(script, base, "last-card-461.js", timeout=120)
        try:
            o = json.loads(ran.stdout.strip().splitlines()[-1])
        except (ValueError, IndexError):
            check("461: the page's own code runs in node", False, (ran.stdout + ran.stderr)[-900:])
            o = None
        if o:
            check("461: the last card let go on another group leaves no group behind, the card in the group it went to",
                  o["onto"]["gone"] == ["g1"] and "g1" not in o["onto"]["groups"] and "a:1:0" in o["onto"]["in2"], o["onto"])
            check("461: one Undo (the step's own snapshot put back) brings the group back whole: title, note, description, "
                  "colour, place, and the card in it",
                  o["undo"]["groups"] == ["g1", "g2", "g3", "g4"] and o["undo"]["g1"]["label"] == "Time"
                  and o["undo"]["g1"]["note"] == "about time" and o["undo"]["g1"]["description"] == "How time went"
                  and o["undo"]["g1"]["hue"] == 200 and (o["undo"]["g1"]["x"], o["undo"]["g1"]["y"]) == (20, 0)
                  and o["undo"]["g1"]["members"] == ["a:1:0"] and o["undo"]["card"] == "g1", o["undo"])
            check("461: the last card out with Alt held, let go where it lands, leaves no group, the card in none, and Undo "
                  "brings the group back with its card",
                  o["alt"]["gone"] == ["g1"] and o["alt"]["left"] == ["a:1:0"] and o["alt"]["parent"]
                  and o["altUndo"]["groups"] == ["g1", "g2", "g3", "g4"] and o["altUndo"]["members"] == ["a:1:0"]
                  and o["altUndo"]["note"] == "about time", [o["alt"], o["altUndo"]])
            check("461: a group with another card, a sub-group or a sticky note left in it stays",
                  o["another"]["gone"] == [] and "g2" in o["another"]["groups"] and o["sub"]["gone"] == ["g5"]
                  and "g1" in o["sub"]["groups"] and o["sub"]["g1"] == [] and o["note"]["gone"] == []
                  and "g1" in o["note"]["groups"], [o["another"], o["sub"], o["note"]])
            check("461: a sub-PET emptied goes and its PET stays, and Undo brings the sub-PET back inside it",
                  o["subgone"]["gone"] == ["g4"] and "g3" in o["subgone"]["groups"] and "g4" not in o["subgone"]["groups"]
                  and "g4" not in o["subgone"]["parent"] and o["subback"]["child"] == ["a:3:0"]
                  and "g4" in o["subback"]["parent"], [o["subgone"], o["subback"]])
            check("461: a group with every member dragged goes along with them, but with Alt held from the start only a label "
                  "dragged itself does, so the last card dragged out leaves its group and takes it away",
                  o["carry"] == [True, False, True] and o["alone"]["gone"] == ["g1"] and "g1" not in o["alone"]["groups"],
                  [o["carry"], o["alone"]])
            check("461: the group of a lone card is set down while Alt is held and goes along again when it is let go, so the "
                  "preview is the drop, and the card dropped with Alt takes the emptied group away",
                  o["implied"]["down"] == [False, 20, 0] and o["implied"]["up"] == [True, 70, 60]
                  and o["impliedDrop"]["gone"] == ["g1"] and o["impliedDrop"]["left"] == ["a:1:0"], [o["implied"], o["impliedDrop"]])
            check("461: stacking the last card of a group under another takes the emptied group away, and a label gone is out "
                  "of the selection and the Inspector's pick",
                  o["stack"]["stacked"] == ["a:1:0"] and o["stack"]["gone"] == ["g1"] and "g1" not in o["stack"]["groups"]
                  and o["stack"]["sel"] == ["g2"] and o["stack"]["pick"] is None, o["stack"])
            check("461: taking the last card out of its group, sending it back to Unplaced and setting it aside each take the "
                  "emptied group away, and a group still holding a sticky note stays",
                  all(o["via_" + w]["gone"] == ["g1"] and "g1" not in o["via_" + w]["groups"] for w in ("leave", "wait", "aside"))
                  and o["leaveNote"]["gone"] == [] and "g1" in o["leaveNote"]["groups"], [o["via_leave"], o["via_wait"], o["via_aside"], o["leaveNote"]])
            js = support.text("apps/idiograph/static/themes.js")
            fns = ["thDragEnd", "thLeaveThemes", "thWaitDo", "thDiscardKey", "thDiscardOne", "thStackDo"]
            body = lambda name: js[js.index(f"function {name}("):].split("\n}\n", 1)[0]
            check("461: every place a card leaves a group, the drop, Take out of PET, Backspace, Set aside and a stack, runs "
                  "the one rule", all("thEmptied(" in body(n) for n in fns), [n for n in fns if "thEmptied(" not in body(n)])
            check("461: a card let go on its own group takes nothing away, with Alt it leaves as it always did and the emptied "
                  "group goes; a label dragged along with its card stays; a card sent to the sidebar takes its emptied "
                  "group with it",
                  o["same"]["gone"] == [] and o["altSame"]["gone"] == ["g1"] and o["label"]["gone"] == []
                  and o["aside"]["gone"] == ["g1"] and o["aside"]["discarded"] == ["a:1:0"],
                  [o["same"], o["altSame"], o["label"], o["aside"]])
    # the agent's way, on the applier the command line and the MCP server share
    import idiograph_cli as cli_mod
    swapped = swap_run()
    check("461: a change that swaps two labels' contents applies as it did, no label being taken away until the whole change "
          "has run, and the label still empty after it is taken away once",
          swapped["swap"]["refused"] == [] and swapped["swap"]["groups"] == ["g1", "g2", "g3", "g4"]
          and swapped["swap"]["g1"] == ["b"] and sorted(swapped["swap"]["g2"]) == ["a", "c"] and swapped["swap"]["gone"] == {}
          and swapped["named"]["refused"] == [] and swapped["named"]["title"] == "Later"
          and swapped["named"]["groups"] == ["g2", "g3", "g4"] and swapped["named"]["emptied"] == ["g1"], swapped)
    book = {"groups": [{"id": "g1", "label": "Time", "members": []}, {"id": "g2", "label": "Place", "members": ["b"]},
                       {"id": "g3", "label": "Noted", "members": []}, {"id": "g4", "label": "Was empty", "members": []}],
            "picks": {"g1": ["q"]}, "notes": [{"id": "n1", "in": "g3"}]}
    said = cli_mod.take_emptied(book, {"g1", "g2", "g3"})
    check("461: the sidebar and stack operations of an agent take a label they emptied away as a move does, say so, keep one "
          "holding a sticky note, one with a statement and one that was empty before",
          [g["id"] for g in book["groups"]] == ["g2", "g3", "g4"] and said == ["removed 'Time', left empty"]
          and "g1" not in book["picks"], [book, said])
    a = agent_run()
    check("461: an agent's move of the last statement out of a label removes the emptied label, the answer says so, and "
          "the statement is in the label it went to",
          a["last"]["groups"] == ["g2", "g3", "g4"] and "a" in a["last"]["g2"] and a["last"]["gone"] == {"g1": None}
          and a["last"]["applied"][0].get("emptied") == ["g1"] and "removed 'Time', left empty" in a["last"]["said"],
          a["last"])
    check("461: a label with another statement, or a sticky note, is kept by an agent's move, and a move into the label "
          "the statement is in changes nothing, and a move to Unplaced removes the emptied label too",
          a["another"]["gone"] == {} and "g2" in a["another"]["groups"] and a["note"]["gone"] == {}
          and "g1" in a["note"]["groups"] and a["same"]["gone"] == {} and "g1" in a["same"]["groups"]
          and a["out"]["gone"] == {"g1": None} and a["out"]["emptied"] == ["g1"], [a["another"], a["note"], a["same"], a["out"]])
    check("461: an agent's move of the last statement out of a sub-label removes it and leaves its label holding what it held",
          a["sub"]["gone"] == {"g4": "g3"} and "g4" not in a["sub"]["groups"] and "g3" in a["sub"]["groups"]
          and "g4" not in a["sub"]["parent"], a["sub"])
