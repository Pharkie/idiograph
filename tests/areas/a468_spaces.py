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
    import idiograph_routes as routes
    import mcp_server
    import server as server_mod
    import spaces
    import themes
    import trajectories
    import workbook as wb

    check("468: one folds a line, line breaks and all, and lines keeps the line breaks",
          spaces.one("  a   b \n  c  ") == "a b c" and spaces.lines("  a   b  \n   c  d \n\n e  ") == "a b \n c d \n\n e", "")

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
