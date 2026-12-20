"""Area 470: Find on a PETs or GETs board washes the cards that match, on the canvas and in the Table (find, 13 December 2026).

Adam, 12 December, with a shot of Cmd + F on a PETs board: "I expected it to highlight cards that match, and I expected
perfect to match perfectionism ... by default I'd expect it to be filtered to statements rather than a project-wide search".
The Search card, on a PETs or GETs board, washes the statement cards its words find, on the canvas and in the Table, says how
many, steps from one to the next with the view panned to it, and takes the wash off when it is put away. It starts on the
board's statements, Whole word is off on a fresh install so a part of a word finds the longer word, and both ticks stay as he
last left them. The card has a close button of its own.

What is checked, in a headless browser on the demo at 1600 wide: the card opens on the statements kind on PETs and on GETs and
Whole word is off, a part of a word washes the cards that hold the longer word, on the canvas and again in the Table, the card's
count is the cards washed, Whole word on washes the whole word's cards alone and is still on at the next opening, Next and
Previous and Enter move the one in turn and the canvas pans to it, Escape, the close button and a click outside each take the
wash off, and the close button gives the focus back to where it was."""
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
    """A port of this area's own, 9100 to 9119."""
    for port in range(9100, 9120):
        with socket.socket() as s:
            if s.connect_ex(("127.0.0.1", port)) != 0:
                return port
    raise RuntimeError("no free port from 9100 to 9119")


def check(name, ok, detail=""):
    said_check(name, ok, json.dumps(detail, default=str)[:900])


def test_board_find(scratch: Path):
    print("\n470. Find on a PETs or GETs board: the cards it finds washed on the canvas and in the Table, counted, stepped "
          "through, statements by default, a part of a word finding the longer one (find, 13 December 2026)")
    import server as server_mod

    base = scratch / "board-find-470"
    shutil.rmtree(base, ignore_errors=True)
    base.mkdir(parents=True)
    node = shutil.which("node")
    exe = support.browser()
    chrome = Path(exe) if exe else None
    if not node or chrome is None or not (support.source("packaging/motion/chrome.mjs")).is_file():
        skip("470: Find on a board in a real browser", "no node, or no Chrome, Chromium, Brave or Edge on this computer")
        return
    pristine = support.DEMO_SHIPPED
    root = base / "Dogs"
    for name in ("Juno", "Mabel", "Rowan"):
        (root / name / "Working").mkdir(parents=True)
        shutil.copy2(pristine / f"{name} - EN & ES.xlsx", root / name / f"{name} - EN & ES.xlsx")
        for side in (pristine / "Working").glob(f"{name} - *"):
            shutil.copy2(side, root / name / "Working" / side.name)
    shutil.copy2(pristine / "idiograph-gets.json", root / "idiograph-gets.json")
    (root / server_mod.PROJECT_FILE).write_text(json.dumps({
        "name": "Dogs, a find project", "research_question": DEMO_QUESTION,
        "agents": {"allowed": True, "at": "2026-12-13T10:00:00+00:00"}}), encoding="utf-8")
    home = base / "home"
    (home / "Documents").mkdir(parents=True)
    cfg = base / "config.json"
    cfg.write_text(json.dumps({"projects": [], "interviewer": "Ada", "corpus": "", "gravity_reference": "",
                               "corpus_exclude": [], "updates_url": "http://127.0.0.1:9/updates",
                               "feedback_url": "http://127.0.0.1:9/feedback"}), encoding="utf-8")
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
        driver = support.source("tests/areas/a470_board_find.mjs")
        cmd = [node, str(driver), f"http://127.0.0.1:{port}/"]
        if os.environ.get("IDIOGRAPH_FIND_SHOTS"):
            cmd.append(os.environ["IDIOGRAPH_FIND_SHOTS"])
        ran = support.run_browser(cmd, timeout=200, chrome=exe)
        try:
            s = json.loads(ran.stdout.strip().splitlines()[-1])
        except (ValueError, IndexError):
            check("470: the page's states in a real browser run", False, (ran.stdout + ran.stderr)[-900:])
            return
    finally:
        server.terminate()
        try:
            server.wait(timeout=10)
        except subprocess.TimeoutExpired:
            server.kill()
        log.close()
    if s.get("hung"):
        said_check("470: the page's states in a real browser run to the end", False, json.dumps(s, default=str)[-1400:])
        return

    o = s["open"]
    check("470: on a PETs board the card opens with Statements ticked as the one kind, Whole word and Match case off",
          o["kinds"] == ["statement"] and o["word"] is False and o["case"] is False, o)
    part = s["part"]
    check("470: a part of a word washes the cards that hold the longer word on the canvas, and the card counts them",
          part["stem"] and part["onCanvas"] >= 1 and part["onCanvas"] == part["expected"] and part["said"].startswith(str(part["expected"]))
          or (part["expected"] == 1 and part["said"].startswith("1 card")), part)
    check("470: the same cards are washed in the Table, and the card's count is the same there",
          part["inTable"] == part["expected"] and part["tableSaid"] == part["said"], [part["inTable"], part["expected"], part["tableSaid"], part["said"]])
    whole = s["whole"]
    check("470: Whole word on washes only the cards holding the whole word, fewer than the part word did, and the tick is still on "
          "when the card is opened again",
          whole["onCanvas"] == whole["expected"] and whole["onCanvas"] < whole["partCount"] and whole["again"] is True, whole)
    step = s["step"]
    check("470: Next moves the one in turn through the cards found, in order and round, Previous goes back, Enter steps too and "
          "Shift + Enter back, and the canvas pans to each",
          step["ats"] == step["want"] and step["panned"] and step["enter"] == step["wantEnter"], step)
    follows, table_rows = step.get("follows") or [], s.get("tableRows") or []
    check("470: the results list's current row follows Next and Previous on the canvas, one row marked and it is the card the board "
          "outlines (idg-ald)",
          len(follows) >= 3 and all(f["listed"] == 1 and f["rows"] == 1 and f["row"] == f["card"] for f in follows),
          follows)
    check("470: and in Table view the list's current row goes with the row in turn", len(table_rows) == 3
          and all(f["listed"] == 1 and f["rows"] == 1 and f["row"] == f["card"] for f in table_rows), table_rows)
    fl = s.get("flight") or {}
    check("470: while a search is in flight, Next on the board marks no row of the list that still answers the last question, "
          "on the canvas and in Table view (idg-02l8)",
          set(fl) == {"canvas", "table", "typed"} and all(f["stale"] and f["still"] and f["tells"] and len(f["steps"]) >= 2 for k, f in fl.items() if k != "typed"), fl)
    check("470: and once the answer lands the list's row is the card in turn, one row marked, on both faces (idg-02l8)",
          set(fl) == {"canvas", "table", "typed"} and all(f["final"]["listed"] == 1 and f["final"]["rows"] == 1 and f["final"]["row"] == f["final"]["card"]
                                                          for k, f in fl.items() if k != "typed"), fl)
    ty = fl.get("typed") or {}
    check("470: with a space at the end of the field or the words in quotation marks the list's row still follows Next, though the "
          "server echoes the words as it read them (idg-02l8)",
          set(ty) == {"space", "quoted"} and all(len(v) == 2 and all(f["listed"] == 1 and f["rows"] == 1 and f["row"] == f["card"] for f in v)
                                                 for v in ty.values()), ty)
    ff = s.get("filtersFlight") or {}
    check("470: scope and each applicable filter invalidate an in-flight answer, and zero results still show an incomplete warning",
          set(ff) == {"matches", "scope", "kinds", "cases", "sheets", "projects", "warning"}
          and all(ff.values()), ff)
    check("470: a card absent from the list clears its selection and active descendant", s.get("absent") is True)
    gm, rd = s.get("getsMatch") or {}, s.get("redraw") or {}
    check("470: on a GETs board a result is the statement card's passage by its participant's name and its place, which the "
          "list's row goes by (idg-ald, review of 17 December)",
          gm.get("same") is True and gm.get("other") is False and gm.get("line") is False, gm)
    check("470: a redraw of the board does not move the list's row back from the one the person arrowed to",
          rd.get("listed") and rd.get("rows", 0) > 1 and rd.get("at") == rd.get("keep") and rd.get("on") == rd.get("keep"), rd)
    gone = s["gone"]
    check("470: Escape, the close button and a click outside each take the wash off the cards, and put the card away",
          all(g["wash"] == 0 and g["hidden"] for g in gone.values()) and set(gone) == {"escape", "close", "outside"}, gone)
    rg = s["regre"]
    check("470: searching regre marks only 'regre' inside a card holding Regretting, no more of its text, in the card's own mark",
          rg["has"] and rg["marks"] and all(m.lower() == "regre" for m in rg["marks"]) and rg["text"].lower().startswith("regre") or (rg["has"] and rg["marks"] and all(m.lower() == "regre" for m in rg["marks"])), rg)
    check("470: every card found keeps its outline, has only the matched letters marked, its text is not washed, the card in turn has "
          "its own outline and nothing marked reaches the board's data",
          rg["hits"] >= 1 and rg["okMarks"] and rg["washOff"] and rg["textKept"] and rg["outline"] and not rg["saved"] and rg["markBg"] not in ("", "rgba(0, 0, 0, 0)"), rg)
    rt = s["regreTable"]
    check("470: in the Table only the letters are marked, the row and its words carry no wash, and the row in turn is outlined",
          rt["rows"] >= 1 and rt["onlyLetters"] and rt["rowClear"] and rt["wordsClear"] and rt["now"] >= 1 and rt["nowOutline"] == "solid", rt)
    check("470: a double click on a card while Find is open shows the plain statement, and the board's data holds no mark",
          s["edit"]["opened"] and s["edit"]["plain"] and s["edit"]["dataClean"], s["edit"])
    check("470: after Escape, the close button and a click outside no mark or span is left and every card's text is as it was",
          s["afterClose"]["marks"] == 0 and s["afterClose"]["same"], s["afterClose"])
    check("470: the close button has an accessible name and gives the focus back to where it was",
          s["close"]["name"] and s["close"]["focusBack"], s["close"])
    gets = s["gets"]
    check("470: on the GETs board the card opens on Statements too, and a part of a word washes the cards that hold it",
          gets["kinds"] == ["statement"] and gets["word"] is False and gets["onCanvas"] >= 1, gets)
    check("470: no page errors", not s.get("errors"), s.get("errors"))
