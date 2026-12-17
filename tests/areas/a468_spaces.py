"""Area 468: one space between words, the most (spaces, 13 December 2026, idg-nb7, Adam: "one space between words should be the
maximum"). In every field a person writes in, a space typed after a space is ignored and a run of spaces on paste or on save is one
space; a line break stays; the transcript as imported, Find and Find and replace keep what is typed.

What is checked: the server's one rule (`family/spaces.py`) on a line and on lines; each save path on the demo made a project, a
passage's statements, quotes and exploratory notes, the interviewer's note, a statement edited on PETs, a board's labels, notes and
description, a board's name and note, sticky notes, a code's name and description, a Trajectories note, with the transcript's text
left as it is; a passage already holding a double space is not rewritten by a save that changes nothing in it; the agents' command
line and MCP writes follow the same rule; and in a browser on the demo, typing two spaces in a statement and in an interviewer's note
gives one, a paste collapses, the caret stays where it should, and Find keeps what is typed."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import time
import urllib.request
from pathlib import Path

from . import support
from .a465_archive import free_port, make_project
from .support import check as said, skip


def check(name, ok, detail=""):
    said(name, ok, json.dumps(detail, default=str)[:700])


def test_spaces(scratch: Path):
    print("\n468. One space between words: typing, paste and every save path (spaces, 13 December 2026, idg-nb7)")
    import agent_changes
    import agent_log
    import cli
    import codes
    import gets
    import idiograph_routes as routes
    import mcp_server
    import server as server_mod
    import spaces
    import themes
    import trajectories
    import workbook as wb

    check("468: one folds a line, line breaks and all, and lines keeps the line breaks",
          spaces.one("  a   b \n  c  ") == "a b c" and spaces.lines("  a   b  \n   c  d \n\n e  ") == "a b \n c d \n\n e", "")

    # a run of spaces at the start of a line is closed up on the server and the page says so (idg-6z6)
    header = (Path(__file__).resolve().parents[2] / "family" / "static" / "spaces.js").read_text(encoding="utf-8").split("(function", 1)[0]
    check("468: the page's header and the server say alike what becomes of a line's indentation",
          spaces.lines("  - item\n    - sub") == "- item\n - sub" and "start of a line is closed up" in header
          and "indentation" not in header.replace("an indented list", ""), header[-400:])

    base = scratch / "spaces-468"
    shutil.rmtree(base, ignore_errors=True)
    root, config_file = make_project(base, server_mod)
    log = base / "agent-log.json"
    held_server = (server_mod.ROOT_OVERRIDE, server_mod.CONFIG_PATH)
    kept = (agent_changes.ALL_OPS, os.environ.get(agent_log.PLACE))
    agent_changes.ALL_OPS = None
    os.environ[agent_log.PLACE] = str(log)
    book = next((root / "Rowan").glob("*.xlsx"))
    sheet = "Initial"
    held = json.loads(config_file.read_text(encoding="utf-8"))
    held["interviewer"] = "Adam"
    config_file.write_text(json.dumps(held), encoding="utf-8")

    def row_of(n: int) -> dict:
        d = wb.read_case(book)
        return next(r for s in d["sheets"] for r in s["rows"] if s["name"] == sheet and int(r["row"]) == n)

    def run(*args):
        code, out, err = cli.run(["--config", str(config_file), "--root", str(root), "--json", *args, "--tool", "Claude Code"])
        return code, out, err

    try:
        server_mod.ROOT_OVERRIDE, server_mod.CONFIG_PATH = str(root), config_file
        # ── 1. a passage's cells
        talk = row_of(3)["text"]
        wb.save_turn(book, sheet, 3, None, None, None,
                     pairs=[{"es": "The  dog   gone, but  still here", "kq": '"She  went in   the summer"'}])
        now = row_of(3)
        check("468: a passage's statement and quote are saved with one space between words",
              now["es"] == "The dog gone, but still here" and now["kq"] == '"She went in the summer"', [now["es"], now["kq"]])
        wb.save_turn(book, sheet, 3, None, "Tense   trouble\n\nand    more", None)
        check("468: an exploratory note is saved with one space and its entries kept apart",
              row_of(3)["en"] == "Tense trouble\nand more", row_of(3)["en"])
        wb.save_turn(book, sheet, 3, "One  line\nTwo   lines", None, None)
        check("468: statements saved as lines are collapsed line by line", row_of(3)["es"] == "One line\nTwo lines", row_of(3)["es"])
        check("468: the participant's words, the transcript, are not touched by a save", row_of(3)["text"] == talk, "")
        # a cell already holding a double space (Excel's, an older Idiograph's) is not rewritten by a save that changes nothing
        import openpyxl
        w = openpyxl.load_workbook(book, rich_text=True)
        ws = w[sheet]
        cols = wb.detect_columns(ws)
        ws.cell(5, cols["es"]).value = "Left  as  it was"
        w.save(book)
        w.close()
        before = book.stat().st_mtime_ns
        time.sleep(0.05)
        out = wb.save_turn(book, sheet, 5, None, None, None, pairs=row_of(5)["pairs"])
        check("468: a save that changes nothing leaves a double space already in the file, and writes nothing",
              not out["changed"] and book.stat().st_mtime_ns == before and row_of(5)["es"] == "Left  as  it was", out["changed"])
        # ── 2. the interviewer's note and a statement edited in place
        out = wb.save_interviewer_note(book, sheet, 2, "Asked  twice,   then   waited", "Adam")
        check("468: the interviewer's note is saved with one space", out["text"] == "Asked twice, then waited", out["text"])
        out = wb.edit_statement(book, sheet, 3, 0, "A   statement  edited")
        check("468: a statement edited on PETs is saved with one space", out["text"] == "A statement edited", out["text"])
        # ── 3. a board: labels, their notes and descriptions, sticky notes, the board's name and note
        board = themes.normalise({"groups": [{"id": "g1", "label": " Two   words  ", "note": "a  b\n  c   d ", "description": "x   y",
                                              "members": [], "x": 0, "y": 0}],
                                  "notes": [{"id": "n1", "text": "Sticky   note\n  here ", "x": 0, "y": 0}], "cards": []})
        g = board["groups"][0]
        check("468: a label's title, note and description are kept with one space",
              g["label"] == "Two words" and g["note"] == "a b\n c d" and g["description"] == "x y", g)
        was = {"groups": [{"id": "g1", "label": "Old  title", "note": "n  o", "members": []}, {"id": "g2", "label": "Same", "members": []}],
               "notes": [{"id": "n1", "text": "Old   sticky"}]}
        sent = themes.normalise({"groups": [{"id": "g1", "label": "Old  title", "note": "n  o", "members": []},
                                            {"id": "g2", "label": "Changed  now", "members": []}],
                                 "notes": [{"id": "n1", "text": "Old   sticky", "x": 0, "y": 0}]})
        sent = themes.spaces_untouched(sent, was)
        check("468: a save leaves an untouched label, note and sticky note as the file holds them, and closes up what it changed",
              sent["groups"][0]["label"] == "Old  title" and sent["groups"][0]["note"] == "n  o" and sent["notes"][0]["text"] == "Old   sticky"
              and sent["groups"][1]["label"] == "Changed now", sent["groups"])
        check("468: a sticky note is kept with one space and its line break", board["notes"][0]["text"] == "Sticky note\n here", board["notes"])
        check("468: a board's name is given one space between words", themes.board_name([], "My   new  board") == "My new board", "")
        code, out, err = run("board", "fresh", "Rowan", "--name", "Wide   name", "--note", "Make it")
        data = json.loads(themes.themes_path(book).read_text(encoding="utf-8"))
        made = next((b for b in data["boards"] if b["name"].startswith("Wide")), {})
        code2, out2, err2 = run("board", "note", "Rowan", made.get("id", "v2"), "A   note   on it", "--note", "Make it")
        data = json.loads(themes.themes_path(book).read_text(encoding="utf-8"))
        made = next((b for b in data["boards"] if b["name"].startswith("Wide")), {})
        check("468: the command line's new board and its note follow the same rule",
              code == 0 and code2 == 0 and made.get("name") == "Wide name" and made.get("note") == "A note on it",
              (err, err2, out2[:200], made.get("name"), made.get("note")))
        # ── 4. the agents' command line and MCP: a passage, an interviewer's note
        code, out, err = run("turn", "interviewer-note", "Rowan", sheet, "4", "--text", "Said   it  again", "--note", "Make it")
        check("468: the command line's interviewer note is saved with one space",
              code == 0 and row_of(4)["note"] == "Said it again", (err, row_of(4)["note"]))
        mcp = mcp_server.Server(root=str(root), config=str(config_file))
        said_note = mcp.call(mcp.by_name["turn_interviewer_note"],
                             {"case": "Rowan", "sheet": sheet, "row": 6, "text": "By   the  MCP", "request": "Make it"})
        check("468: the MCP server's interviewer note is saved with one space", row_of(6)["note"] == "By the MCP",
              (row_of(6)["note"], str(said_note)[:300]))
        said_turn = mcp.call(mcp.by_name["turn_write"], {"case": "Rowan", "sheet": sheet, "row": 7, "statements": ["Via   the  MCP"],
                                                          "quotes": ['"If   she saw one,  even right across the park"'], "request": "Make it"})
        check("468: the MCP server's passage write is saved with one space",
              row_of(7)["es"] == "Via the MCP" and row_of(7)["kq"] == '"If she saw one, even right across the park"',
              (row_of(7)["es"], row_of(7)["kq"][:40], str(said_turn)[:300]))
        # ── 5. codes and Trajectories notes
        data = codes.fresh("2026-12-13T10:00:00+00:00")
        codes.apply(data, [], [{"op": "new", "name": "A  code", "description": "Words   in  it\n  here"}])
        check("468: a new code's name and description are kept with one space",
              data["codes"][0]["name"] == "A code" and data["codes"][0]["description"] == "Words in it\n here", data["codes"])
        codes.apply(data, [], [{"op": "describe", "code": "A code", "description": "Again   so"}])
        check("468: a described code's description is kept with one space", data["codes"][0]["description"] == "Again so", data["codes"])
        check("468: a code list read back keeps a description's old double space until a write changes it",
              codes.normal({"codes": [{"id": "c1", "name": "X", "description": "old  one"}]})["codes"][0]["description"] == "old  one", "")
        check("468: Trajectories' notes are not rewritten on a read",
              trajectories.normal({"note": "a   note"}).get("note") == "a   note", "")
        # ── 5b. a board copied or restored, and an agent's change, never respace a label nobody touched (idg-2dz)
        themes_file = themes.themes_path(book)
        code, out, err = run("board", "duplicate", "Rowan", "v1", "--note", "Make it")
        raw = json.loads(themes_file.read_text(encoding="utf-8"))
        two = next((b["id"] for b in raw["boards"] if b["name"] == "Board 1 copy"), "")
        spaced = {"g1": "Giving  her up,   and not knowing", "g2": "Still  holding   on", "g3": "The best  company he has had"}
        for b in raw["boards"]:
            for g in b["groups"]:
                if b["id"] in ("v1", two) and g["id"] in spaced:
                    g["label"] = spaced[g["id"]]
                    g["note"] = "A  note   on " + g["id"]
        themes_file.write_text(json.dumps(raw), encoding="utf-8")

        def board_labels(bid: str, key: str = "label") -> dict:
            held = json.loads(themes_file.read_text(encoding="utf-8"))
            return {g["id"]: g.get(key) for g in next(b for b in held["boards"] if b["id"] == bid)["groups"]}

        check("468: the board made to try on holds the double spaces a file can hold",
              code == 0 and bool(two) and board_labels(two)["g2"] == spaced["g2"], (err, two, board_labels(two)))
        themes.board_op(book, "copy", {"id": "v1", "to": two, "group": "g1"}, "Rowan")
        after_copy = board_labels(two)
        fresh = [g for g in after_copy if g not in ("g1", "g2", "g3") and after_copy[g] == spaced["g1"]]
        check("468: a theme copied to another board leaves every label the target held as the file had it, notes too",
              after_copy["g2"] == spaced["g2"] and after_copy["g3"] == spaced["g3"]
              and board_labels(two, "note")["g2"] == "A  note   on g2", after_copy)
        fid = fresh[0] if fresh else "g11"
        check("468: and the theme copied has the spacing it had on its source",
              len(fresh) == 1 and board_labels(two, "note")[fid] == "A  note   on g1", after_copy)
        made_rev = themes.board_op(book, "revision", {"id": two, "name": "Try"}, "Rowan")["revision"]["id"]
        ops_file = base / "ops-468.json"
        ops_file.write_text(json.dumps({"request": "Retitle one", "operations": [{"op": "retitle", "label": fid, "title": "Another title"}]}), encoding="utf-8")
        run("board", "apply", "Rowan", two, "--ops", str(ops_file))
        check("468: an agent's change to one label leaves the spacing of every other label of the board",
              board_labels(two)[fid] == "Another title" and board_labels(two)["g2"] == spaced["g2"]
              and board_labels(two)["g3"] == spaced["g3"], board_labels(two))
        themes.board_op(book, "restore", {"id": two, "revision": made_rev}, "Rowan")
        restored = board_labels(two)
        check("468: a restore returns the spacing the revision kept, including a label since retitled",
              restored["g2"] == spaced["g2"] and restored["g3"] == spaced["g3"] and restored[fid] == spaced["g1"], restored)
        ops_file.write_text(json.dumps({"request": "Mend the spacing", "operations": [{"op": "retitle", "label": "g2", "title": "Still holding on"}]}), encoding="utf-8")
        code, out, err = run("board", "apply", "Rowan", two, "--ops", str(ops_file))
        held_now = board_labels(two)
        check("468: an agent's retitle that changes spacing alone stands, and leaves the labels beside it as they were",
              code == 0 and held_now["g2"] == "Still holding on" and held_now["g3"] == spaced["g3"], (err, out[:200], held_now))
        check("468: and its answer says the spacing was closed up, not that the title was retitled as itself",
              "closed up the spacing of 'Still holding on'" in json.loads(out)["said"]["untrusted_text"].replace("C", "c", 1) and "retitled" not in json.loads(out)["said"]["untrusted_text"], json.loads(out).get("said"))
        said_again = mcp.call(mcp.by_name["board_apply"], {"case": "Rowan", "board": two, "request": "Mend the spacing of the next",
                                                           "operations": [{"op": "retitle", "label": "g3", "title": "The best company he has had"}]})
        held_now = board_labels(two)
        check("468: the same through the MCP server, and the label it left alone stays",
              held_now["g3"] == "The best company he has had" and held_now[fid] == spaced["g1"] and held_now["g2"] == "Still holding on", (held_now, str(said_again)[:200]))
        # a sticky note's spacing alone, in a change with another operation, stands and the answer is true to it
        raw = json.loads(themes_file.read_text(encoding="utf-8"))
        target = next(b for b in raw["boards"] if b["id"] == two)
        target.setdefault("notes", []).append({"id": "n77", "text": "Sticky  with   gaps", "x": 40, "y": 40, "colour": "yellow"})
        target.setdefault("notes", []).append({"id": "n78", "text": "Kept  as   it is", "x": 400, "y": 40, "colour": "yellow"})
        themes_file.write_text(json.dumps(raw), encoding="utf-8")

        def sticky_texts() -> dict:
            held = json.loads(themes_file.read_text(encoding="utf-8"))
            return {n["id"]: n.get("text") for n in next(b for b in held["boards"] if b["id"] == two).get("notes") or []}

        ops_file.write_text(json.dumps({"request": "Mend a sticky note", "operations": [
            {"op": "sticky_text", "id": "n77", "text": "Sticky with gaps"}]}), encoding="utf-8")
        code, out, err = run("board", "apply", "Rowan", two, "--ops", str(ops_file))
        kept_texts = sticky_texts()
        check("468: an agent's sticky_text that changes spacing alone stands, says so, and leaves the note beside it as it was",
              code == 0 and json.loads(out).get("changed") is not False and kept_texts.get("n77") == "Sticky with gaps"
              and kept_texts.get("n78") == "Kept  as   it is", (err, out[:300], kept_texts))
        check("468: and its answer says the sticky note's spacing was closed up, not that it was left as it was",
              "closed up the spacing of sticky note n77" in json.loads(out)["said"]["untrusted_text"].lower() and "as it was, since" not in out, json.loads(out).get("said"))
        # words sent back exactly as board show gives them are no change: a note held with a trailing space and a line break
        raw = json.loads(themes_file.read_text(encoding="utf-8"))
        next(b for b in raw["boards"] if b["id"] == two)["notes"].append({"id": "n79", "text": "Plan\r\nNext ", "x": 800, "y": 40, "colour": "yellow"})
        themes_file.write_text(json.dumps(raw), encoding="utf-8")
        ops_file.write_text(json.dumps({"request": "Same words", "operations": [{"op": "sticky_text", "id": "n79", "text": "Plan\nNext"}]}), encoding="utf-8")
        code, out, err = run("board", "apply", "Rowan", two, "--ops", str(ops_file))
        check("468: a sticky note's words sent back as they were shown are no change and write nothing",
              code == 0 and json.loads(out).get("changed") is False and sticky_texts().get("n79") == "Plan\r\nNext ", (err, out[-700:], sticky_texts()))
        ops_file.write_text(json.dumps({"request": "Mend the spacing", "operations": [{"op": "retitle", "label": "g2", "title": "Still holding on"}]}), encoding="utf-8")
        code, out, err = run("board", "apply", "Rowan", two, "--ops", str(ops_file))
        check("468: a retitle that reads as the file already does still says nothing to change",
              code == 0 and json.loads(out).get("changed") is False, (err, out[:200]))
        ops_file.write_text(json.dumps({"request": "Rename twice", "operations": [
            {"op": "retitle", "label": fid, "title": "Another title"},
            {"op": "retitle", "label": fid, "title": spaces.one(spaced["g1"])},
        ]}), encoding="utf-8")
        code, out, err = run("board", "apply", "Rowan", two, "--ops", str(ops_file))
        words = json.loads(out)["said"]["untrusted_text"] if code == 0 else err
        check("468: changing a title and then changing it back describes two retitles",
              code == 0 and words.lower().count("retitled") == 2 and "closed up the spacing" not in words.lower(), words)

        gets_file = gets.gets_path(root)
        raw_gets = json.loads(gets_file.read_text(encoding="utf-8"))
        get_board = gets.boards_of(raw_gets)[0]
        get_board["groups"].extend([
            {"id": "G70", "label": "First  group", "members": [], "x": 40, "y": 40},
            {"id": "G71", "label": "Second  group", "note": "Note  untouched", "members": [], "x": 450, "y": 40},
        ])
        gets_file.write_text(json.dumps(raw_gets), encoding="utf-8")
        ops_file.write_text(json.dumps({"request": "Mend GET spacing", "operations": [
            {"op": "retitle", "label": "G70", "title": "First group"},
        ]}), encoding="utf-8")
        code, out, err = run("gets", "apply", get_board["id"], "--ops", str(ops_file))
        landed_gets = themes.find_version(gets.load(root), get_board["id"])
        labels = {g["id"]: g for g in landed_gets["groups"]}
        check("468: gets apply closes the spacing of the named GET alone",
              code == 0 and labels["G70"]["label"] == "First group" and labels["G71"]["label"] == "Second  group"
              and labels["G71"]["note"] == "Note  untouched", (err, out[:200], labels))
    finally:
        server_mod.ROOT_OVERRIDE, server_mod.CONFIG_PATH = held_server
        agent_changes.ALL_OPS = kept[0]
        if kept[1] is None:
            os.environ.pop(agent_log.PLACE, None)
        else:
            os.environ[agent_log.PLACE] = kept[1]

    # ── 6. in a browser
    node, chrome = shutil.which("node"), support.browser()
    if not node or not chrome or not support.source("packaging/motion/chrome.mjs").is_file():
        skip("468: typing and paste in a real browser", "no node or Chromium browser on this computer")
        return
    web = scratch / "spaces-468-web"
    root, cfg = make_project(web, server_mod)
    home = web / "home"
    (home / "Documents").mkdir(parents=True, exist_ok=True)
    env = dict(os.environ, HOME=str(home), USERPROFILE=str(home), IDIOGRAPH_STAY_OPEN="1")
    port = free_port()
    url = f"http://127.0.0.1:{port}/"
    book = next((root / "Rowan").glob("*.xlsx"))
    themes_file = themes.themes_path(book)
    seeded = json.loads(themes_file.read_text(encoding="utf-8"))
    target = themes.find_version(seeded, "v1")
    by_id = {g["id"]: g for g in target["groups"]}
    by_id["g1"].update(label="Spacing  here", note="Old  note", description="Old  description")
    by_id["g2"]["label"] = "Another  label"
    target.setdefault("notes", []).append({"id": "n77", "text": "A  sticky note", "x": 40, "y": 40, "colour": "yellow"})
    themes_file.write_text(json.dumps(seeded), encoding="utf-8")
    with (web / "server.log").open("w", encoding="utf-8") as logf:
        server = subprocess.Popen([support.sys.executable, str(support.source("server.py")),
                                   "--port", str(port), "--no-browser", "--root", str(root), "--config", str(cfg)],
                                  env=env, stdout=logf, stderr=logf)
        try:
            for _ in range(60):
                try:
                    with urllib.request.urlopen(url, timeout=2):
                        break
                except OSError:
                    if server.poll() is not None:
                        raise RuntimeError("spaces server stopped before opening")
                    time.sleep(0.5)
            else:
                raise RuntimeError("spaces server never opened")
            driver = support.source("tests/areas/a468_spaces.mjs")
            ran = support.run_browser([node, str(driver), url, str(chrome), str(book)], timeout=200)
        finally:
            server.terminate()
            try:
                server.wait(timeout=10)
            except subprocess.TimeoutExpired:
                server.kill()
                server.wait()
    try:
        report = json.loads(ran.stdout.strip().splitlines()[-1])
    except (ValueError, IndexError):
        check("468: the browser driver reports its results", False, (ran.stdout + ran.stderr)[-1000:])
        return
    check("468: the browser finished without errors", ran.returncode == 0 and report.get("finished") and not report.get("errors"),
          str(report.get("step") or report.get("failure") or report.get("errors"))[:1000])
    for item in report.get("checks", []):
        check("468: " + item["name"], item["ok"], str(item["seen"])[:700])
    saved = themes.find_version(themes.load(book), "v1")
    by_id = {g["id"]: g for g in saved["groups"]}
    sticky = next(n for n in saved["notes"] if n["id"] == "n77")
    check("468: editing spacing alone in the browser keeps just those edits in the board file",
          by_id["g1"]["label"] == "Spacing here" and by_id["g1"]["note"] == "Old note"
          and by_id["g1"]["description"] == "Old description" and sticky["text"] == "A sticky note"
          and by_id["g2"]["label"] == "Another  label", (by_id["g1"], by_id["g2"]["label"], sticky["text"]))
