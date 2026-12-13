"""Area 458: a status bar toggle for the statement text on cards, Full or Short (cardtext, 13 December 2026).

Adam, 10 December, from a PETs card whose statement ended in an ellipsis: "really I need the full ES ... the default should be
full ES with an option to abbreviate it to make the cards shorter". The Text button stands just left of Quotes on the canvas
boards' status bar, two ways only, Full and Short, built through the same code as Quotes (cycleWire): a click takes the other
way, a right click opens the menu of the two, the tooltip names the way, and the choice is kept as `card_text_short` beside
`card_quotes`, so a settings file with no key reads as Full. Full lets a card grow to its statement's whole length, and the
room is made after the size change so no two card outlines meet.

What is checked: the setting is Full on a new install and in a file with no key, Short kept across a restart, and anything
but true reads as Full; in node the page reads the way from the settings, Full when there are none; and in a headless browser,
on the demo with long statements, that the button stands just left of Quotes, Full shows each statement whole with no card's
words cut and Short cuts the long ones at four lines, a click takes the other way and keeps it, the right click's menu lists
Full and Short and keeps the choice with the menu open, and in each way after Put all on the board, New board, Auto-arrange
and the quotes Off, Short and Full, no two card outlines meet. Agent parity: none, a view setting."""
from __future__ import annotations

import json
import os
import shutil
import socket
import subprocess
from pathlib import Path

from . import support
from .support import check as said_check, skip, DEMO_QUESTION
from .a455_cards_never_overlap import STUBS


def free_port() -> int:
    """A port of this area's own, 8900 to 8919 (455 has 8880 to 8899, 451 and 456 8841 to 8859, 457 8860 to 8879)."""
    for port in range(8900, 8920):
        with socket.socket() as s:
            if s.connect_ex(("127.0.0.1", port)) != 0:
                return port
    raise RuntimeError("no free port from 8900 to 8919")


def check(name, ok, detail=""):
    said_check(name, ok, json.dumps(detail, default=str)[:900])


HARNESS = r"""
const out = {};
TH.config = undefined; out.none = thTextWay();
TH.config = {}; out.empty = thTextWay();
TH.config = { card_text_short: true }; out.short = thTextWay();
TH.config = { card_text_short: 'yes' }; out.odd = thTextWay();
TH.config = { card_text_short: false, card_quotes: true }; out.quotes = [thTextWay(), thQuotesWay()];
console.log(JSON.stringify(out));
"""


def test_text_ways(scratch: Path):
    print("\n458. Statement text on cards, Full or Short, from a status bar button beside Quotes: Full on every install, kept "
          "across a restart, the cards measured and the room made so no two outlines meet in either way (cardtext, 13 December 2026)")
    import server as server_mod

    cfg = scratch / "text-ways-config.json"
    cfg.write_text(json.dumps({"projects": [], "interviewer": "Adam"}), encoding="utf-8")
    kept = (server_mod.CONFIG_PATH, server_mod.ROOT_OVERRIDE, server_mod.STATE_MEMORY)
    try:
        server_mod.CONFIG_PATH, server_mod.ROOT_OVERRIDE = cfg, None
        server_mod.STATE_MEMORY = {"recent": []}
        fresh = server_mod.merge_config({})
        server_mod.api_settings({"card_text_short": True})
        saved = json.loads(cfg.read_text(encoding="utf-8"))
        restarted = server_mod.merge_config(saved)
        server_mod.api_settings({"card_text_short": False})
        back = server_mod.merge_config(json.loads(cfg.read_text(encoding="utf-8")))
        odd = server_mod.merge_config({"card_text_short": "yes"})
        check("458: the statement text is Full on a new install and in a file with no key, Short kept in the settings file "
              "beside the interviewer and read back after a restart, Full again when chosen, and anything but true reads as Full",
              fresh["card_text_short"] is False and saved.get("card_text_short") is True and saved.get("interviewer") == "Adam"
              and restarted["card_text_short"] is True and back["card_text_short"] is False and odd["card_text_short"] is False,
              {"fresh": fresh.get("card_text_short"), "saved": saved.get("card_text_short"), "back": back.get("card_text_short")})
    finally:
        server_mod.CONFIG_PATH, server_mod.ROOT_OVERRIDE, server_mod.STATE_MEMORY = kept

    base = scratch / "text-ways-458"
    shutil.rmtree(base, ignore_errors=True)
    base.mkdir(parents=True)
    node = shutil.which("node")
    if not node:
        skip("458: the page's way in node", "node is not on this machine")
        return
    script = support.i18n_js() + STUBS + support.text("apps/idiograph/static/themes.js") + HARNESS
    ran = support.run_node(script, base, "text-458.js", timeout=120)
    try:
        o = json.loads(ran.stdout.strip().splitlines()[-1])
    except (ValueError, IndexError):
        check("458: the page's own code runs in node", False, (ran.stdout + ran.stderr)[-900:])
        return
    check("458: the page reads Full with no settings at all, with none kept, and for anything but a true Short, and Short "
          "when it is kept, whatever the quotes show",
          o == {"none": "full", "empty": "full", "short": "short", "odd": "full", "quotes": ["full", "short"]}, o)

    exe = support.browser()
    chrome = Path(exe) if exe else None
    if chrome is None or not (support.source("packaging/motion/chrome.mjs")).is_file():
        skip("458: the button in a real browser", "no Chrome, Chromium, Brave or Edge on this computer")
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
        driver = support.source("tests/areas/a458_text_ways.mjs")
        ran = support.run_browser([node, str(driver), f"http://127.0.0.1:{port}/"], timeout=200)
        try:
            states = json.loads(ran.stdout.strip().splitlines()[-1])
        except (ValueError, IndexError):
            check("458: the page's states in a real browser run", False, (ran.stdout + ran.stderr)[-900:])
            return
    finally:
        server.terminate()
        try:
            server.wait(timeout=10)
        except subprocess.TimeoutExpired:
            server.kill()
        log.close()
    if states.get("hung"):
        check("458: the page's states in a real browser run to the end", False, states)
        return
    saved_file = json.loads(cfg_browser.read_text(encoding="utf-8")) if cfg_browser.is_file() else {}
    counts = {k: v for k, v in states.items() if isinstance(v, dict) and "over" in v}
    fulls = {k: v for k, v in counts.items() if k.startswith("full")}
    shorts = {k: v for k, v in counts.items() if k.startswith("short")}
    check("458: on a new install the board is Full, the button standing just left of Quotes with its tooltip naming the way "
          "and a mark of four lines",
          states["fresh"] == {"way": "full", "config": False} and states["bar"]["next"] and states["bar"]["left"]
          and states["bar"]["shown"] and states["bar"]["mark"] == "full" and "full" in states["bar"]["title"].lower(), [states["fresh"], states["bar"]])
    check("458: in Full every statement shows whole, no card's words cut, and in Short the long ones are cut at four lines, "
          "a card taller in Full than in Short",
          fulls and shorts and all(v["cut"] == 0 and v["full"] and v["way"] == "full" for v in fulls.values())
          and all(v["cut"] > 0 and not v["full"] and v["way"] == "short" for v in shorts.values())
          and counts["full: put all"]["tall"] > counts["short: a click"]["tall"], {k: (v["cut"], v["tall"]) for k, v in counts.items()})
    check("458: a click on the button takes the other way and keeps it, and its tooltip says Short",
          states["shortBar"]["saved"] is True and "short" in states["shortBar"]["title"].lower(), states["shortBar"])
    check("458: in each way, after Put all on the board, New board, Auto-arrange and the quotes Off, Short and Full, no two "
          "card outlines meet",
          len(counts) >= 10 and all(v["over"] == 0 and v["cards"] >= 30 for v in counts.values()),
          {k: (v["over"], v["cards"]) for k, v in counts.items() if v["over"] or v["cards"] < 30} or len(counts))
    check("458: a right click on the button opens the menu of Full and Short with the one in use ticked, a choice from it is "
          "kept and the menu stays open, and Esc puts it away",
          states["menu"]["open"] and states["menu"]["rows"] == ["Full", "Short"] and states["menu"]["on"] == "full"
          and states["menuAfter"] == {"open": True, "on": "short"} and states["menuShut"] is True and saved_file.get("card_text_short") is True,
          {"menu": states["menu"], "after": states["menuAfter"], "shut": states["menuShut"], "file": saved_file.get("card_text_short"), "errors": states.get("errors")})
