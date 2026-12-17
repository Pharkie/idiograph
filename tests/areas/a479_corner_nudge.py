"""Area 479: a PET's corner sets the width it lays its cards out at, and a drop nudges only the cards in the way (idg-731 and
idg-azn, 14 December 2026).

Adam, 14 December, by eye from the drawings: a grip at every PET's and sub-PET's bottom-right corner, "Yes, as drawn":
dragging it re-flows the cards into more or fewer columns as it goes, in the order they read, never narrower than the widest
card or shorter than the cards need, the width kept with the board and used by Auto-arrange, which stays a press ("A: wait
for a press"), the first drag replacing a hand layout with the grid, one step of Undo, neighbours sent clear on let go. And
for a drop, "Nothing re-flows on a drop": only the cards in the way move aside, along their row, and a drop in clear space
stays where it was let go. An agent sets and clears the width with `arrange` and `width` in board apply.

What is checked: in Python, the server's arranger lays a label's grid out at its kept width and never narrower than its
widest card, a save keeps the width and a page that sends none clears it, and board apply sets it, clears it and refuses a
width that is no width; in a headless browser on the demo at 1600 wide, every frame has a grip, a sub-PET's corner dragged
wider re-flows it into more columns before it is let go and narrower stops at the widest card, in the order it read and
with no pair nearer than the margin, Esc puts it back, Undo takes back each drag, the width survives a save and the board
opened again, Auto-arrange lays it out at it and at the agent's, a PET's corner re-flows its sub-PETs as blocks, a statement
let go over a card moves only the cards after it on that row, and one let go in clear space stays where it was let go."""
from __future__ import annotations

import json
import os
import shutil
import socket
import subprocess
from pathlib import Path

from . import support
from .support import check as said_check, skip, DEMO_QUESTION


def free_port() -> int:
    """A port of this area's own, 9480 to 9499."""
    for port in range(9480, 9500):
        with socket.socket() as s:
            if s.connect_ex(("127.0.0.1", port)) != 0:
                return port
    raise RuntimeError("no free port from 9480 to 9499")


def check(name, ok, detail=""):
    said_check(name, ok, json.dumps(detail, default=str)[:900])


def _server_side(scratch: Path) -> None:
    import themes as themes_mod
    cards = {f"S:{i}:0": {"x": 0, "y": i * 120, "text": f"card {i}"} for i in range(2, 9)}
    board = {"id": "v1", "name": "Board 1", "cards": cards, "discarded": [],
             "groups": [{"id": "g1", "label": "A label", "members": list(cards), "x": 0, "y": -40}]}

    def cols(v):
        ys = [v["cards"][k]["y"] for k in cards]
        return sum(1 for y in ys if y == min(ys))

    plain = themes_mod.arrange(board, "g1", "grid")
    wide = dict(board, groups=[dict(board["groups"][0], width=4 * themes_mod.CARD_W + 3 * themes_mod.MARGIN)])
    four = themes_mod.arrange(wide, "g1", "grid")
    thin = themes_mod.arrange(dict(board, groups=[dict(board["groups"][0], width=5)]), "g1", "grid")
    order = lambda v: themes_mod.theme_order(v, "g1")
    check("479: the server's grid lays a label out at its kept width, four to a row, the width kept on the label, and a width "
          "under one card's lays one to a row, never narrower than the card; the order reads as it did",
          cols(plain) == 3 and cols(four) == 4 and cols(thin) == 1 and four["groups"][0].get("width") == 4 * themes_mod.CARD_W + 30
          and order(plain) == order(four) == order(thin) == list(cards),
          [cols(plain), cols(four), cols(thin), four["groups"][0]])
    held = [themes_mod.label_kept(dict(board["groups"][0], width=620), "g1")]
    sent_none = themes_mod.fields_kept({"groups": [dict(board["groups"][0])]}, [dict(board["groups"][0])], held)
    sent_one = themes_mod.fields_kept({"groups": [themes_mod.label_kept(dict(board["groups"][0], width=410), "g1")]},
                                      [dict(board["groups"][0], width=410)], held)
    check("479: the file keeps a label's width; a page's save that sends none clears it, as Undo of the first drag needs, and "
          "one it sends is kept",
          held[0].get("width") == 620 and "width" not in sent_none["groups"][0] and sent_one["groups"][0].get("width") == 410,
          [held, sent_none["groups"], sent_one["groups"]])


def test_corner_nudge(scratch: Path):
    """Runs with the settings file a Path of its own in the scratch folder, put back after, so no area run before it
    can leave this area a CONFIG_PATH that is not one (the full gate, 14 December 2026)."""
    import server as server_mod
    was = server_mod.CONFIG_PATH
    server_mod.CONFIG_PATH = scratch / "479-settings.json"
    try:
        _corner_nudge(scratch)
    finally:
        server_mod.CONFIG_PATH = was


def _corner_nudge(scratch: Path):
    print("\n479. A PET's corner grip sets the width it lays its cards out at, live as it is dragged, kept with the board and "
          "used by Auto-arrange and agents; a drop moves only the cards in the way along their row (idg-731, idg-azn, "
          "14 December 2026)")
    import server as server_mod
    import cli
    import themes as themes_mod

    _server_side(scratch)
    base = scratch / "corner-nudge-479"
    shutil.rmtree(base, ignore_errors=True)
    base.mkdir(parents=True)
    pristine = support.DEMO_SHIPPED
    root = base / "Dogs"
    for name in ("Juno", "Mabel", "Rowan"):
        (root / name / "Working").mkdir(parents=True)
        shutil.copy2(pristine / f"{name} - EN & ES.xlsx", root / name / f"{name} - EN & ES.xlsx")
        for side in (pristine / "Working").glob(f"{name} - *"):
            shutil.copy2(side, root / name / "Working" / side.name)
    shutil.copy2(pristine / "idiograph-gets.json", root / "idiograph-gets.json")
    (root / server_mod.PROJECT_FILE).write_text(json.dumps({
        "name": "Dogs, a corner project", "research_question": DEMO_QUESTION,
        "agents": {"allowed": True, "at": "2026-12-14T10:00:00+00:00"}}), encoding="utf-8")
    home = base / "home"
    (home / "Documents").mkdir(parents=True)
    cfg = base / "config.json"
    cfg.write_text(json.dumps({"projects": [], "interviewer": "Ada", "corpus": "", "gravity_reference": "",
                               "corpus_exclude": [], "updates_url": "http://127.0.0.1:9/updates",
                               "feedback_url": "http://127.0.0.1:9/feedback"}), encoding="utf-8")
    book = root / "Juno" / "Juno - EN & ES.xlsx"

    # an agent's width, set, then a width that is none refused whole, then cleared and set again (board apply)
    saved = server_mod.ROOT_OVERRIDE, server_mod.STATE_PATH, server_mod.STATE_MEMORY
    try:
        def apply(ops, *more):
            path = base / "ops.json"
            path.write_text(json.dumps({"operations": ops}), encoding="utf-8")
            return cli.run(["--root", str(root), "--config", str(cfg), "board", "apply", "Juno", "v1", "--ops", str(path),
                            "--note", "Widths", "--tool", "Claude Code", *more])
        group = lambda gid: next(g for g in themes_mod.current_version(themes_mod.load(book))["groups"] if g["id"] == gid)
        three = 3 * themes_mod.CARD_W + 2 * themes_mod.MARGIN
        set_one = apply([{"op": "arrange", "label": "g6", "way": "grid", "width": 2000}])
        wide = group("g6").get("width")
        before_bad = themes_mod.load(book)
        bad = apply([{"op": "arrange", "label": "g6", "way": "grid", "width": "wide"}])
        refused = themes_mod.load(book) == before_bad
        cleared = apply([{"op": "arrange", "label": "g6", "way": "grid", "width": None}])
        gone = "width" not in group("g6")
        again = apply([{"op": "arrange", "label": "g6", "way": "grid", "width": three}])
        laid = themes_mod.current_version(themes_mod.load(book))
        tops = [laid["cards"][k]["y"] for k in group("g6")["members"] if k in laid["cards"]]
        check("479: board apply's arrange with width keeps the width on the label and lays it out there, a width that is no "
              "width is refused with nothing written, and null clears it",
              set_one[0] == 0 and wide and wide > three and bad[0] != 0 and refused and "width" in (bad[1] + bad[2])
              and cleared[0] == 0 and gone and again[0] == 0 and group("g6").get("width") == three
              and sum(1 for y in tops if y == min(tops)) == 3,
              [set_one, wide, bad, cleared, gone, again, group("g6"), tops])
        # the edges: a width with a column or a row, true or false, or on an arrange that names no label, each refused
        # with nothing written; the width kept is the width the rows came to, as the page keeps; the reply says plainly
        # what was cleared
        edges = []
        for op in ({"op": "arrange", "label": "g6", "way": "column", "width": 620},
                   {"op": "arrange", "label": "g6", "way": "row", "width": 620},
                   {"op": "arrange", "label": "g6", "way": "grid", "width": True},
                   {"op": "arrange", "label": "g6", "way": "grid", "width": False},
                   {"op": "arrange", "way": "grid", "width": 620}):
            before_edge = themes_mod.load(book)
            ran = apply([op])
            edges.append([ran[0], themes_mod.load(book) == before_edge, ran[2].strip().splitlines()[:1]])
        members = [k for k in group("g6")["members"] if k in laid["cards"]]
        per = min(len(members), (2000 + themes_mod.MARGIN) // (themes_mod.CARD_W + themes_mod.MARGIN))
        row = per * themes_mod.CARD_W + (per - 1) * themes_mod.MARGIN
        wrote = cleared[1] + cleared[2]
        check("479: board apply refuses a width with a column or a row, true or false, and on an arrange naming no label, "
              "nothing written; the width kept is the rows' own, as the page keeps, and the reply on clearing reads plainly",
              all(e[0] != 0 and e[1] for e in edges) and wide == row
              and "cleared the kept width of '" in wrote.lower() and "''s" not in wrote,
              [edges, wide, row, wrote])
    finally:
        server_mod.ROOT_OVERRIDE, server_mod.STATE_PATH, server_mod.STATE_MEMORY = saved
    check("479: the server reads a kept width as the page does, rounded half up, none under 1, and true, false or text "
          "none at all",
          [themes_mod.kept_width({"width": w}) for w in (620, 620.5, 0.6, 0.4, 2.5, True, False, "620", None, float("inf"))]
          == [620, 621, 1, 0, 3, 0, 0, 0, 0, 0])

    node = shutil.which("node")
    exe = support.browser()
    if not node or exe is None or not (support.source("packaging/motion/chrome.mjs")).is_file():
        skip("479: the corner and the nudge in a real browser", "no node, or no Chrome, Chromium, Brave or Edge on this computer")
        return
    port = free_port()
    env = dict(os.environ, HOME=str(home), USERPROFILE=str(home), IDIOGRAPH_STAY_OPEN="1")
    log = (base / "server.log").open("w", encoding="utf-8")
    server = subprocess.Popen([support.sys.executable, str(support.source("server.py")), "--port", str(port), "--no-browser",
                               "--root", str(root), "--config", str(cfg)], env=env, stdout=log, stderr=log)
    try:
        import time
        import urllib.request
        for _ in range(60):
            try:
                urllib.request.urlopen(f"http://127.0.0.1:{port}/", timeout=2).read(10)
                break
            except OSError:
                time.sleep(0.5)
        driver = support.source("tests/areas/a479_corner_nudge.mjs")
        ran = support.run_browser([node, str(driver), f"http://127.0.0.1:{port}/", "g8", "g2", "g6"], timeout=200, chrome=exe)
        try:
            s = json.loads(ran.stdout.strip().splitlines()[-1])
        except (ValueError, IndexError):
            check("479: the page's states in a real browser run", False, (ran.stdout + ran.stderr)[-900:])
            return
    finally:
        server.terminate()
        try:
            server.wait(timeout=10)
        except subprocess.TimeoutExpired:
            server.kill()
        log.close()
    if s.get("hung"):
        said_check("479: the page's states in a real browser run to the end", False,
                   json.dumps({"step": s.get("step"), "held": (s.get("out") or {}).get("held")}, default=str) + json.dumps(s, default=str)[-900:])
        return

    g = s["grips"]
    check("479: every PET's and sub-PET's frame has a grip on its corner", g["grips"] == g["frames"] and g["frames"] > 3, g)
    st, wd, nr = s["start"], s["wider"], s["narrower"]
    check("479: the sub-PET's corner dragged wider re-flows its cards into more columns while it is dragged, before it is let "
          "go, and on let go into more columns and fewer rows, in the order they read, the width kept, nothing overlapping, "
          "one step of Undo",
          wd["mid"]["cols"] > st["cols"] and wd["mid"]["undo"] == st["undo"] and wd["cols"] > st["cols"]
          and wd["body"]["h"] < st["body"]["h"] and wd["order"] == st["order"] and wd["width"] == round(wd["body"]["w"])
          and not wd["clashes"] and wd["undo"] == st["undo"] + 1,
          [st["cols"], wd["mid"], wd["cols"], st["body"], wd["body"], wd["width"], wd["clashes"], wd["undo"]])
    check("479: dragged narrower past the narrowest it goes, it stops at one column the widest card wide, as tall as its cards "
          "need, the frame no narrower than its title, in the same order and with nothing overlapping",
          nr["cols"] == 1 and nr["width"] == s["least"] and nr["body"]["w"] == s["least"] and nr["order"] == st["order"]
          and nr["frame"]["w"] >= nr["label"]["w"] and not nr["clashes"] and nr["body"]["h"] > st["body"]["h"],
          [nr["cols"], nr["width"], s["least"], nr["body"], nr["frame"], nr["label"], nr["clashes"]])
    esc = s["escaped"]
    check("479: Esc while the corner is dragged puts it back as it was and makes no step",
          esc["spots"] == nr["spots"] and esc["width"] == nr["width"] and esc["undo"] == nr["undo"], [esc["width"], esc["undo"], nr["undo"]])
    held, bl = s["held"], s["blurred"]
    check("479: while a corner is dragged, another window's change is not taken in and no stamp is asked for, the room "
          "makes no view moves, and the window losing the focus puts the drag back with no step",
          held["gripped"] and held["asked"] == [] and held["room"] == 0 and held["same"] and not held["after"]
          and bl["spots"] == nr["spots"] and bl["width"] == nr["width"] and bl["undo"] == nr["undo"],
          [held, bl["width"], bl["undo"], nr["undo"]])
    check("479: a read-only board shows no corner grip, and one that can be changed shows them again",
          s["locked"]["locked"] == 0 and s["locked"]["open"] > 0, s["locked"])
    check("479: Undo takes each corner drag back in turn, the width with it, to none before the first",
          s["undoNarrower"]["spots"] == wd["spots"] and s["undoNarrower"]["width"] == wd["width"]
          and s["undoWider"]["spots"] == st["spots"] and s["undoWider"]["width"] is None,
          [s["undoNarrower"]["width"], s["undoWider"]["width"]])
    rl = s["reload"]
    check("479: the width is saved with the board, and the board opened again lays the sub-PET out as it was",
          rl["after"]["width"] == rl["before"]["width"] == wd["width"] and rl["after"]["spots"] == rl["before"]["spots"]
          and rl["after"]["cols"] == wd["cols"], [rl["before"]["width"], rl["after"]["width"], rl["after"]["cols"]])
    ar = s["arranged"]
    check("479: Auto-arrange lays the sub-PET out at its kept width, its columns as the corner left them, in the same order",
          ar["cols"] == wd["cols"] and ar["width"] == wd["width"] and ar["order"] == wd["order"] and not ar["clashes"],
          [ar["cols"], wd["cols"], ar["width"]])
    ag, aa = s["agent"], s["agentArranged"]
    check("479: the page reads the width an agent set, and Auto-arrange lays that label out at it, three to a row",
          ag["width"] == 3 * 200 + 20 and ag["cols"] == 3 and aa["cols"] == 3 and aa["width"] == ag["width"],
          [ag["width"], ag["cols"], aa["cols"]])
    ps, pn, pu = s["petStart"], s["petNarrow"], s["petUndo"]
    check("479: a PET's corner dragged narrower re-flows its sub-PETs as blocks, one to a row, in their order, nothing "
          "overlapping, and Undo puts it back",
          ps["cols"] > 1 and pn["cols"] == 1 and pn["order"] == ps["order"] and not pn["clashes"] and pu["spots"] == ps["spots"],
          [ps["cols"], pn["cols"], ps["order"], pn["order"], pn["clashes"]])
    n = s["nudge"]
    b4, af = n["before"], n["after"]
    row1 = [m for m in b4["order"] if abs(b4["spots"][m][1] - b4["spots"][b4["order"][0]][1]) < 40]
    moved = sorted(k for k in b4["spots"] if k != n["other"] and b4["spots"][k] != af["spots"].get(k))
    after_it = sorted(row1[1:])
    check("479: a statement let go over the left half of a sub-PET's second card joins it in that card's place, level with the "
          "row, and only the cards from there on along that row move right, nothing else, nothing overlapping, the order "
          "reading with it second",
          n["parent"] == "g8" and af["spots"][n["other"]] == b4["spots"][n["second"]] and moved == after_it
          and all(af["spots"][k][1] == b4["spots"][k][1] and af["spots"][k][0] > b4["spots"][k][0] for k in after_it)
          and af["order"][:2] == [b4["order"][0], n["other"]] and not af["clashes"],
          [n["parent"], af["spots"].get(n["other"]), b4["spots"][n["second"]], moved, after_it, af["order"], af["clashes"]])
    check("479: the hand shows the final row while held and joins the target only on release",
          all(n["during"]["displayed"][key] == af["spots"][key] for key in [*b4["order"], n["other"]])
          and n["during"]["parent"] != n["parent"], n["during"])
    check("479: Undo puts the nudge back, every card where it stood",
          all(s["nudgeUndo"]["spots"][k] == b4["spots"][k] for k in b4["spots"]), "")
    c = s["clear"]
    others = sorted(k for k in c["before"]["spots"] if k != c["last"] and c["before"]["spots"][k] != c["after"]["spots"][k])
    check("479: a statement let go in clear space inside its sub-PET stays where it was let go, nothing else moves and nothing "
          "overlaps, the frame stretching to hold it",
          c["parent"] == "g8" and abs(c["after"]["spots"][c["last"]][0] - c["want"][0]) <= 2
          and abs(c["after"]["spots"][c["last"]][1] - c["want"][1]) <= 2 and not others and not c["after"]["clashes"]
          and c["after"]["frame"]["w"] >= c["before"]["frame"]["w"],
          [c["parent"], c["after"]["spots"][c["last"]], c["want"], others, c["after"]["clashes"]])
    check("479: no page errors", not s.get("errors"), s.get("errors"))
