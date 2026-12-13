"""Area 464: a view zoom on the Table views, from the status bar, Option with the wheel and Fit (tablezoom, 13 December 2026).

Adam, 12 December, with a shot of a PETs Table on his wide monitor: "I don't want to increase the text size. I just want to
zoom in on the text as it is ... it is a view setting, whereas at the moment in the status bar Table has no view zoom, whereas
the Canvas has." The Table of PETs, GETs, LPETs, LGETs and thematic analysis boards, all one page drawn by thTableDraw, takes
the status bar's minus, level, plus and Fit, a pinch and Option with the wheel, from the canvas's own button wiring. The page
is laid out at its own width as ever, so the line breaks and type sizes never change, and is then scaled, its margins making
the scroll room so a zoomed page scrolls both ways. Fit fits its width to the window and follows the window. The zoom is kept
by board while the page is open, as the canvas's view is, and never touches the text size setting, the print view or the
exports, which are made on the server from the board. Agent parity: none, a view setting.

What is checked, in a headless browser on the demo at 1600 wide: the controls stand on the Table's status bar, the plus
steps and the level agree with the page's scale, the line count of every statement and the type size are the same at every
zoom, a plain wheel scrolls and never zooms while Option and Ctrl with the wheel do, at the most zoom the page scrolls both ways
and reaches its far corner, Fit makes the page's width the window's and follows a resize, the level button is the page as
laid out with nothing set on it, the browser's own print of a zoomed page is unzoomed, the canvas's zoom is its own and
unchanged, the Table's is kept across a switch to the canvas and back, a new board opens at 100%, and the GETs Table has the
same controls."""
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
    """A port of this area's own, 9020 to 9039."""
    for port in range(9020, 9040):
        with socket.socket() as s:
            if s.connect_ex(("127.0.0.1", port)) != 0:
                return port
    raise RuntimeError("no free port from 9020 to 9039")


def check(name, ok, detail=""):
    said_check(name, ok, json.dumps(detail, default=str)[:900])


def test_table_zoom(scratch: Path):
    print("\n464. A view zoom on the Table views: the status bar's zoom and Fit, Option with the wheel and a pinch, the page "
          "scaled as laid out so its line breaks and type sizes never change, kept by board (tablezoom, 13 December 2026)")
    import server as server_mod

    base = scratch / "table-zoom-464"
    shutil.rmtree(base, ignore_errors=True)
    base.mkdir(parents=True)
    node = shutil.which("node")
    exe = support.browser()
    chrome = Path(exe) if exe else None
    if not node or chrome is None or not (support.source("packaging/motion/chrome.mjs")).is_file():
        skip("464: the Table's zoom in a real browser", "no node, or no Chrome, Chromium, Brave or Edge on this computer")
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
        "name": "Dogs, a zoom project", "research_question": DEMO_QUESTION,
        "agents": {"allowed": True, "at": "2026-12-13T10:00:00+00:00"}}), encoding="utf-8")
    home = base / "home"
    (home / "Documents").mkdir(parents=True)
    cfg_browser = base / "config.json"
    cfg_browser.write_text(json.dumps({"projects": [], "interviewer": "Ada", "corpus": "", "gravity_reference": "",
                               "corpus_exclude": [], "updates_url": "http://127.0.0.1:9/updates",
                               "feedback_url": "http://127.0.0.1:9/feedback"}), encoding="utf-8")
    port = free_port()
    env = dict(os.environ, HOME=str(home), USERPROFILE=str(home), IDIOGRAPH_STAY_OPEN="1", IDIOGRAPH_CHROME=str(chrome))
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
        driver = support.source("tests/areas/a464_table_zoom.mjs")
        cmd = [node, str(driver), f"http://127.0.0.1:{port}/"]
        if os.environ.get("IDIOGRAPH_ZOOM_SHOTS"):
            cmd.append(os.environ["IDIOGRAPH_ZOOM_SHOTS"])
        ran = support.run_browser(cmd, timeout=200)
        try:
            s = json.loads(ran.stdout.strip().splitlines()[-1])
        except (ValueError, IndexError):
            check("464: the page's states in a real browser run", False, (ran.stdout + ran.stderr)[-900:])
            return
    finally:
        server.terminate()
        try:
            server.wait(timeout=10)
        except subprocess.TimeoutExpired:
            server.kill()
        log.close()
    if s.get("hung"):
        check("464: the page's states in a real browser run to the end", False, s)
        return

    def near(a, b, tol=2):
        return abs(a - b) <= tol

    check("464: the Table's status bar stands with minus, the level, plus and Fit, and not the hand or the minimap, and the "
          "table opens at 100% as the page is laid out, with nothing set on it",
          all(shown for i, shown in s["bar"] if i in ("th-zoom-out", "th-zoom-level", "th-zoom-in", "th-fit"))
          and not any(shown for i, shown in s["bar"] if i in ("th-mode-hand", "th-map-btn"))
          and s["open"]["z"] == 1 and s["open"]["label"] == "100%" and s["open"]["transform"] == "none"
          and near(s["open"]["shownW"], s["open"]["laidW"]), [s["bar"], s["open"]])
    two = s["plus2"]
    check("464: the plus twice zooms to 156%, the page shown at that scale of its laid out width, its height likewise",
          near(two["z"], 1.5625, 0.001) and two["label"] == "156%" and near(two["shownW"], two["laidW"] * 1.5625, 2)
          and two["scrollH"] >= two["laidH"] * 1.5625 - 2, two)
    states = {k: v for k, v in s.items() if isinstance(v, dict) and "lines" in v}
    base_lines = s["open"]["lines"]
    check("464: at every zoom the page is laid out as at 100%: its laid out width, the line count of every statement and the "
          "type size are the same, and the text size setting is untouched",
          len(states) >= 12 and s["open"]["rows"] >= 10 and all(v["lines"] == base_lines and v["sizes"] == s["open"]["sizes"]
                                                                  and v["root"] == s["open"]["root"] for k, v in states.items()
                                                                  if k.startswith(("plus", "plain", "option", "pinch", "most", "minus", "level", "back"))),
          {k: (v["z"], v["laidW"], v["sizes"]) for k, v in states.items()})
    check("464: a plain wheel scrolls the table and does not zoom, Option with the wheel zooms in and out, and a pinch "
          "(Ctrl with the wheel) zooms",
          s["plain wheel"]["z"] == two["z"] and s["option wheel in"]["z"] > two["z"]
          and s["option wheel out"]["z"] < s["option wheel in"]["z"] and s["pinch"]["z"] > s["option wheel out"]["z"],
          [two["z"], s["plain wheel"]["z"], s["option wheel in"]["z"], s["option wheel out"]["z"], s["pinch"]["z"]])
    most = s["most"]
    far = s["most, scrolled to the far corner"]
    check("464: at the most zoom, 250%, the page scrolls both ways and its far corner can be reached",
          near(most["z"], 2.5, 0.001) and most["scrollW"] > most["boxW"] + 100 and most["scrollH"] > most["boxH"]
          and far["sl"] > 0 and far["st"] > most["st"] and near(far["sl"], far["scrollW"] - far["boxW"], 2), [most["z"], most["scrollW"], most["boxW"], far["sl"], far["st"]])
    fit = s["fit"]
    check("464: Fit makes the page's width the window's, with nothing to scroll sideways, and it follows the window's width",
          fit["fit"] is True and fit["z"] > 1 and fit["sl"] == 0 and fit["scrollW"] <= fit["boxW"] + 1 and fit["shownW"] <= fit["boxW"]
          and s["fit at 1200"]["fit"] and s["fit at 1200"]["scrollW"] <= s["fit at 1200"]["boxW"] + 1 and s["fit at 1200"]["z"] < fit["z"]
          and near(s["fit at 1600 again"]["z"], fit["z"], 0.01), [fit["z"], fit["shownW"], fit["boxW"], s["fit at 1200"]["z"], s["fit at 1600 again"]["z"]])
    check("464: the level button is the page as laid out, 100% with nothing set on it, and the browser's own print of a zoomed "
          "page is unzoomed",
          s["level"]["z"] == 1 and s["level"]["transform"] == "none" and near(s["level"]["shownW"], s["level"]["laidW"])
          and s["print, zoomed"]["transform"] == "none" and s["print, zoomed"]["shownW"] <= 1120 and s["print, zoomed"]["z"] > 1,
          [s["level"], s["print, zoomed"]["transform"], s["print, zoomed"]["shownW"]])
    check("464: the canvas's zoom is its own: the bar shows its zoom there, its plus and Fit work as before and leave the "
          "Table's zoom alone, and the Table's is kept across a switch to the canvas and back",
          s["canvasLabel"] == f"{round(s['canvasZ0'] * 100)}%" and s["canvasPlus"]["z"] > s["canvasZ0"] * 1.2
          and s["canvasPlus"]["tz"] == s["print, zoomed"]["z"] and s["canvasFit"]["tz"] == s["canvasPlus"]["tz"]
          and s["back on the table"]["z"] == s["print, zoomed"]["z"] and s["back on the table"]["label"] == f"{round(s['print, zoomed']['z'] * 100)}%",
          [s["canvasLabel"], s["canvasZ0"], s["canvasPlus"], s["canvasFit"], s["back on the table"]["z"]])
    check("464: a board never opened here opens at 100% and the first board keeps its own zoom",
          s["a new board"]["z"] == 1 and s["a new board"]["label"] == "100%"
          and round(s["print, zoomed"]["z"] * 100) in s["keys"].values() and len(s["keys"]) >= 2, [s["a new board"]["z"], s["keys"]])
    check("464: the GETs Table has the same controls, the plus twice zooming it to 156% and Fit fitting its width, "
          "and the page showed no error",
          all(s["getsBar"]) and near(s["gets plus2"]["z"], 1.5625, 0.001) and s["gets fit"]["fit"] and s["gets fit"]["scrollW"] <= s["gets fit"]["boxW"] + 1
          and not s.get("errors"), [s["getsBar"], s["gets plus2"]["z"], s["gets fit"]["z"], s.get("errors")])
