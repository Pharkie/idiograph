"""Area 463: each board keeps its own canvas view (boardview, idg-9st, 13 December 2026).

Adam, 12 December, comparing a participant's boards: scroll the canvas on board A, switch to B, scroll there, switch back to
A, and A opened at B's view. Now each board of a participant's canvas keeps the view it was left in, its scroll and zoom, and
on the Table where it was scrolled to: a switch away notes it (`thViewKept`, in `TH.views`, in the page's memory for as long
as the participant is open, as the single view always was) and a switch back finds it (`thLand`). A board not opened before
opens fitted, whatever the view of the board left, and a copy opens where its original was.

Checked in a headless browser on the demo, every wait on a state of the page: board A scrolled and zoomed, a new board B
opened fitted and then given a view of its own, a switch back to A finding A's and to B finding B's, a third board fitted
though A and B had views of their own, the three again in another order, Fit all and the zoom buttons as before, and the
Table scrolled on A, B on the canvas, back to A with the table where it was left. Agent parity: none, a view."""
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
    """A port of this area's own, 9000 to 9019."""
    for port in range(9000, 9020):
        with socket.socket() as s:
            if s.connect_ex(("127.0.0.1", port)) != 0:
                return port
    raise RuntimeError("no free port from 9000 to 9019")


def check(name, ok, detail=""):
    said_check(name, ok, json.dumps(detail, default=str)[:900])


def test_board_views(scratch: Path):
    print("\n463. Each board keeps its own canvas view: a switch away and back finds the scroll and zoom it was left at, on the "
          "canvas and on the Table, and a board not opened before opens fitted (boardview, idg-9st, 13 December 2026)")
    import server as server_mod

    base = scratch / "board-views-463"
    shutil.rmtree(base, ignore_errors=True)
    base.mkdir(parents=True)
    node = shutil.which("node")
    exe = support.browser()
    chrome = Path(exe) if exe else None
    if not node or chrome is None or not (support.source("packaging/motion/chrome.mjs")).is_file():
        skip("463: the boards' views in a real browser", "no node, or no Chrome, Chromium, Brave or Edge on this computer")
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
        "name": "Dogs, a text project", "research_question": DEMO_QUESTION,
        "agents": {"allowed": True, "at": "2026-12-12T10:00:00+00:00"}}), encoding="utf-8")
    home = base / "home"
    (home / "Documents").mkdir(parents=True)
    cfg_browser = base / "config.json"
    cfg_browser.write_text(json.dumps({"projects": [], "interviewer": "Ada", "corpus": "", "gravity_reference": "",
                                       "corpus_exclude": [], "updates_url": "http://127.0.0.1:9/updates",
                                       "feedback_url": "http://127.0.0.1:9/feedback"}), encoding="utf-8")
    port = free_port()
    env = dict(os.environ, HOME=str(home), USERPROFILE=str(home), IDIOGRAPH_STAY_OPEN="1")
    log = (base / "server.log").open("w", encoding="utf-8")
    server = subprocess.Popen([support.sys.executable, str(support.source("server.py")), "--port", str(port), "--no-browser",
                               "--root", str(root), "--config", str(cfg_browser)], env=env, stdout=log, stderr=log)
    try:
        import time
        import urllib.request
        for _ in range(60):
            try:
                urllib.request.urlopen(f"http://127.0.0.1:{port}/", timeout=2).read(10)
                break
            except OSError:
                time.sleep(0.5)
        driver = support.source("tests/areas/a463_board_views.mjs")
        ran = support.run_browser([node, str(driver), f"http://127.0.0.1:{port}/"], timeout=200, chrome=exe)
        try:
            o = json.loads(ran.stdout.strip().splitlines()[-1])
        except (ValueError, IndexError):
            check("463: the page's states in a real browser run", False, (ran.stdout + ran.stderr)[-900:])
            return
    finally:
        server.terminate()
        try:
            server.wait(timeout=10)
        except subprocess.TimeoutExpired:
            server.kill()
        log.close()
    if o.get("hung") or o.get("error"):
        check("463: the page's states in a real browser run to the end", False, o)
        return
    v = lambda s: (s["x"], s["y"], s["z"])
    check("463: a board not opened before opens fitted, as Fit all gives it, whatever view the board left was at",
          v(o["B0"]) == v(o["B0fit"]) and v(o["C0"]) == v(o["C0fit"]) and v(o["B0"]) != v(o["A1"]) and v(o["C0"]) != v(o["B1"]),
          {k: v(o[k]) for k in ("A1", "B0", "B0fit", "B1", "C0", "C0fit")})
    check("463: back to A finds A's view, scrolled and zoomed, not B's, and back to B finds B's own",
          v(o["A2"]) == v(o["A1"]) == (-300, -140, 0.6) and v(o["B2"]) == v(o["B1"]) == (40, 90, 1.3) and o["A2"]["board"] != o["B2"]["board"],
          {k: v(o[k]) for k in ("A1", "A2", "B1", "B2")})
    check("463: three boards each come back on the view they were left in, in another order, the third one fitted as it was left",
          v(o["A3"]) == v(o["A1"]) and v(o["B3"]) == v(o["B1"]) and v(o["C1"]) == v(o["C0"]),
          {k: v(o[k]) for k in ("A3", "B3", "C1", "C0")})
    check("463: Fit all and the zoom buttons work as before on a board with a view of its own: Fit all refits, plus zooms in, "
          "the percentage back to 100%",
          v(o["fitClick"]) == v(o["refit"]) and v(o["fitClick"]) != v(o["B3"]) and o["zoomIn"]["z"] > o["fitClick"]["z"] and o["zoom100"]["z"] == 1 and o["zoom100"]["shown"] == "100%",
          {k: o[k] for k in ("fitClick", "refit", "zoomIn", "zoom100")})
    check("463: on the Table, A scrolled and left comes back scrolled to where it was, though B's table was at the top",
          o["At"]["face"] == "table" and o["At"]["ts"] > 0 and o["Bface"]["face"] == "canvas"
          and o["At2"]["face"] == "table" and o["At2"]["ts"] == o["At"]["ts"], {k: o[k] for k in ("At", "Bface", "At2")})
    check("463: the page raised no error", not o.get("errors"), o.get("errors"))
