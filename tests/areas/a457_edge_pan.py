"""Area 457: dragging a card to the edge of the canvas pans the canvas (edgepan, 13 December 2026).

Adam, 10 December, with a card dragged near the top of a PETs canvas: "If I drag the card beyond the viewport of the card area,
the card area should scroll so that I can keep hold of the card ... and then I can drop it where I'm intending to move it."

What is checked, in the page's own code under node, the speed of the pan: none away from the edges, more the nearer and
the further past an edge, both ways at a corner. And in headless Chrome, on the demo's PETs board: a card held in the band at
the right edge with the pointer still pans the canvas on its own, keeps its place under the pointer, lands where the pointer
is at the drop in one step of undo, and the pan stops at the drop, with Esc (the card back where it stood, no step of undo)
and as the pointer comes back; a corner pans both ways, and a drag that never reaches the band never pans."""
from __future__ import annotations

import json
import os
import shutil
import socket
import subprocess
from pathlib import Path

from . import support
from .support import check as said_check, skip, DEMO_QUESTION


def check(name, ok, detail=""):
    said_check(name, ok, json.dumps(detail, default=str)[:900])


STUBS = """
const TH = { view: { x: 0, y: 0, z: 1 } };
"""

HARNESS = r"""
const g = { box: { left: 100, top: 50, right: 1100, bottom: 750 }, blocked: () => false, x: 600, y: 400 };
const at = (x, y) => { g.x = x; g.y = y; return thEdgeLean(g); };
const out = {};
out.middle = at(600, 400);
out.atEdge = at(1100 - 56 + 56 * 0.5, 400);
out.right = [at(1100 - 56 + 14, 400).x, at(1100 - 56 + 28, 400).x, at(1100, 400).x, at(1180, 400).x, at(1400, 400).x];
out.left = at(100, 400).x;
out.top = at(600, 50).y;
out.bottomPast = at(600, 790).y;
out.corner = at(1100, 750);
out.justOutside = at(1100 - 57, 400).x;
g.blocked = () => true;
out.blocked = at(1100, 400);
console.log(JSON.stringify(out));
"""


def free_port() -> int:
    for port in range(8860, 8880):
        with socket.socket() as s:
            if s.connect_ex(("127.0.0.1", port)) != 0:
                return port
    raise RuntimeError("no free port from 8860 to 8879")


def test_edge_pan(scratch: Path):
    print("\n457. A card dragged to the canvas's edge pans the canvas, the card staying under the pointer, one step of undo, "
          "stopping at the drop, with Esc and as the pointer comes back (edgepan, 13 December 2026)")
    import server as server_mod

    base = scratch / "edgepan-457"
    shutil.rmtree(base, ignore_errors=True)
    base.mkdir(parents=True)
    node = shutil.which("node")
    if not node:
        skip("457: the pan's speed under node", "node is not on this machine")
        return
    text = support.text("apps/idiograph/static/themes.js")
    a = text.index("const TH_EDGE_BAND")
    b = text.index("function thEdgeArm")
    c = text.index("/* how far into the band")
    d = text.index("/* each pointer move of the drag or the pull")
    script = STUBS + text[a:b] + text[c:d] + HARNESS
    ran = support.run_node(script, base, "edgepan-457.js", timeout=60)
    try:
        o = json.loads(ran.stdout.strip().splitlines()[-1])
    except (ValueError, IndexError):
        check("457: the page's own code runs in node", False, (ran.stdout + ran.stderr)[-900:])
        return
    r = o["right"]
    check("457: no pan in the middle of the canvas or just outside the band, and none over a sidebar's drop",
          o["middle"] == {"x": 0, "y": 0} and o["justOutside"] == 0 and o["blocked"] == {"x": 0, "y": 0}, o)
    check("457: the pan grows the nearer the pointer is to an edge and the further past it, up to a limit, toward the edge it is at",
          0 < r[0] < r[1] < r[2] < r[3] <= r[4] and r[4] <= 2 and o["left"] < 0 and o["top"] < 0 and o["bottomPast"] > 0, o)
    check("457: at a corner it pans both ways", o["corner"]["x"] > 0 and o["corner"]["y"] > 0, o["corner"])

    exe = support.browser()
    chrome = Path(exe) if exe else None
    if chrome is None or not (support.source("packaging/motion/chrome.mjs")).is_file():
        skip("457: the pan in a real browser", "no Chrome, Chromium, Brave or Edge on this computer")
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
        "name": "Dogs, a canvas project", "research_question": DEMO_QUESTION,
        "agents": {"allowed": True, "at": "2026-12-13T10:00:00+00:00"}}), encoding="utf-8")
    home = base / "home"
    (home / "Documents").mkdir(parents=True)
    cfg = base / "config.json"
    cfg.write_text(json.dumps({"projects": [], "interviewer": "Ada", "corpus": "", "gravity_reference": "",
                               "corpus_exclude": [], "updates_url": "http://127.0.0.1:9/updates",
                               "feedback_url": "http://127.0.0.1:9/feedback"}), encoding="utf-8")
    port = free_port()
    env = dict(os.environ, HOME=str(home), USERPROFILE=str(home), IDIOGRAPH_STAY_OPEN="1", IDIOGRAPH_CHROME=str(chrome))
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
        driver = support.source("tests/areas/a457_edge_pan.mjs")
        argv = [node, str(driver), f"http://127.0.0.1:{port}/"]
        if os.environ.get("EDGEPAN_SHOT"):
            argv.append(os.environ["EDGEPAN_SHOT"])
        ran = support.run_browser(argv, timeout=200)
        try:
            s = json.loads(ran.stdout.strip().splitlines()[-1])
        except (ValueError, IndexError):
            check("457: the page in a real browser runs", False, (ran.stdout + ran.stderr)[-900:])
            return
    finally:
        server.terminate()
        try:
            server.wait(timeout=10)
        except subprocess.TimeoutExpired:
            server.kill()
        log.close()
    if s.get("hung"):
        check("457: the page in a real browser runs to the end", False, {k: s.get(k) for k in ("step", "out")})
        return
    check("457: a card held in the right edge's band with the pointer still pans the canvas to the left on its own, further "
          "while it is held, and not up or down", s["dragging"] and s["panned"] > 150 and s["stillPanning"] > 100 and s["vertical"] < 1,
          {k: s.get(k) for k in ("dragging", "panned", "stillPanning", "vertical")})
    check("457: the card stays under the pointer as the canvas pans, where it was taken hold of",
          abs(s["held"][0] - s["grab"][0]) < 8 and abs(s["held"][1] - s["grab"][1]) < 8, {"grab": s["grab"], "held": s["held"]})
    check("457: the pointer coming back out of the band stops the pan", s["stoppedAfterReturn"], s)
    check("457: the drop lands the card where the pointer is, in the canvas, as one step of undo, and the pan stops at the drop",
          abs(s["dropX"][0] - s["dropX"][1]) <= 4 and s["undoSteps"] == 1 and not s["afterDrop"] and s["stoppedAtDrop"],
          {k: s.get(k) for k in ("dropX", "undoSteps", "afterDrop", "stoppedAtDrop")})
    check("457: Esc in the middle of a pan stops it, puts the card back where it stood and leaves no step of undo",
          s["escPan"][1] < s["escPan"][0] - 100 and s["escBack"] and s["escStopped"], {k: s.get(k) for k in ("escPan", "escBack", "escStopped")})
    check("457: a card held in the bottom right corner pans the canvas left and up together",
          s["cornerX"] > 60 and s["cornerY"] > 60, {k: s.get(k) for k in ("cornerX", "cornerY")})
    check("457: a drag that stays inside the canvas never pans it, and the page threw nothing",
          s["quietPan"] < 0.01 and not s["errors"], {"pan": s["quietPan"], "errors": s["errors"]})
