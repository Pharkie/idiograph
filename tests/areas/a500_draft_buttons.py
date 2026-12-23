"""Area 500: the draft buttons of Working together in a real browser: Edit, Save, Remove and the foot's Undo on a draft
comment and a draft suggestion, in the tray's list and under the passage (draftundo, 18 December 2026, beads idg-2rq and
idg-0b0).

Area 475 holds the ops in Python and the page's functions in node with the page's helpers stood in for. This one drives the
page itself, in headless Chrome on a demo copy that is a member's (Curt's, joined to Adam's team as areas 343 and 475 join
them), with two draft comments and two draft suggestions on Juno's first passage, one of each written by an agent
(`--tool Claude Code`) and one of each by the person. For each draft, in the tray's list and then under the passage, Remove
goes at once, the foot says so with an Undo, and Undo puts the draft back as it was: the drafts file is the same bytes as
before, so the id, the time, the agent's mark, the passage and the words are all kept (an Undo that wrote a new draft would
give a new id and the time now). Edit opens the words in their place, Cancel leaves the file alone, and Save changes that
draft's words alone, the others left as they were. An Undo for a draft that is back already is refused in the foot's
own line, with no Undo to press again, and writes nothing. An Undo refused because the participant's workbook is not on
this Mac yet (an iCloud placeholder in its place) says so with its Undo again, and that Undo, pressed once the workbook is
there, puts the draft back; one refused by the workbook's own guard (torn with its recovery copy, iCloud's copy standing
in its place) says the guard's line with no Undo (draftundo3). Area 475 holds every state at the route.

The team's relay is never reached: the child server's team transport is a loopback folder of the area's own. The fixture is
the demo's three dog owners, copied."""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import socket
import subprocess
import time
import urllib.request
from pathlib import Path

from . import support
from .support import DEMO_SHIPPED, check as said_check, skip

ASKED = "Draft a comment for Adam."


def free_port() -> int:
    """A port of this area's own, 9820 to 9829."""
    for port in range(9820, 9830):
        with socket.socket() as s:
            if s.connect_ex(("127.0.0.1", port)) != 0:
                return port
    raise RuntimeError("no free port from 9820 to 9829")


def check(name, ok, detail=""):
    said_check(name, ok, json.dumps(detail, default=str)[:900])


def make_project(root: Path) -> None:
    shutil.rmtree(root, ignore_errors=True)
    root.mkdir(parents=True)
    for name in ("Juno", "Rowan", "Mabel"):
        case = root / name
        (case / "Working").mkdir(parents=True)
        shutil.copy2(DEMO_SHIPPED / f"{name} - EN & ES.xlsx", case / f"{name} - EN & ES.xlsx")
        for kind in ("progress", "themes"):
            side = DEMO_SHIPPED / "Working" / f"{name} - EN & ES.{kind}.json"
            if side.exists():
                shutil.copy2(side, case / "Working" / side.name)
    shutil.copy2(DEMO_SHIPPED / "idiograph-gets.json", root / "idiograph-gets.json")
    (root / "idiograph-project.json").write_text(json.dumps({
        "name": "Living with a dog", "agents": {"allowed": True, "at": "2026-12-18T09:00:00+00:00"}}), encoding="utf-8")


def test_draft_buttons(scratch: Path):
    print("\n500. The draft buttons in a real browser: Edit, Save, Remove and the foot's Undo on a draft comment and a draft "
          "suggestion, in the tray and under the passage, Undo putting back the same draft (draftundo)")
    import agent_changes
    import cli
    import idiograph_cli as icli
    import idiograph_routes as routes
    import server as server_mod
    import team
    import team_sync
    import themes
    import transport

    base = scratch / "draft-buttons-500"
    shutil.rmtree(base, ignore_errors=True)
    base.mkdir(parents=True)
    node = shutil.which("node")
    exe = support.browser()
    if not node or exe is None or not support.source("packaging/motion/chrome.mjs").is_file():
        skip("500: the draft buttons in a real browser", "no node, or no Chrome, Chromium, Brave or Edge on this computer")
        return
    # its servers are child processes, which run paused, so the page draws no drafts: skipped while Working together is
    # paused (idg-luxb, 21 December 2026), to be put back when the pause is lifted
    skip("500: the draft buttons in a real browser", "Working together is paused (idg-luxb): the child servers it starts "
         "run paused and draw no drafts; add when the pause is lifted")
    return
    homes = {}
    for who in ("adam", "curt"):
        root = base / who / "Dogs"
        make_project(root)
        cfg = base / who / "config.json"
        cfg.write_text(json.dumps({"projects": [{"root": str(root)}], "interviewer": "Adam", "your_name": who.title(),
                                   "corpus": "", "gravity_reference": "", "corpus_exclude": [],
                                   "updates_url": "http://127.0.0.1:9/updates", "feedback_url": "http://127.0.0.1:9/feedback"}),
                       encoding="utf-8")
        homes[who] = {"root": root, "config": cfg, "book": root / "Juno" / "Juno - EN & ES.xlsx"}
    C = homes["curt"]["root"]
    kept = (server_mod.CONFIG_PATH, server_mod.ROOT_OVERRIDE, server_mod.STATE_MEMORY, team.DEVICE_PATH,
            transport.OVERRIDE, os.environ.pop(transport.ENV, None), agent_changes.ALL_OPS)
    env0 = kept[5]
    hub = {"hub": transport.Hub()}
    transport.OVERRIDE = lambda dev, data: transport.Loopback(dev.get("id") or "", hub=hub["hub"])

    def at(who):
        server_mod.CONFIG_PATH = homes[who]["config"]
        server_mod.ROOT_OVERRIDE = None
        server_mod.STATE_MEMORY = {"recent": []}
        team.DEVICE_PATH = None

    def page(who, body):
        at(who)
        return routes.api_team_review(dict(body, root=routes.project_id(homes[who]["root"])))

    def wt(who, **body):
        at(who)
        return routes.api_team(dict(body, root=str(homes[who]["root"])))

    def sync(who):
        at(who)
        return team_sync.sync(homes[who]["root"])

    def run(who, *args):
        at(who)
        code, out, err = cli.run(["--config", str(homes[who]["config"]), "--root", str(homes[who]["root"]), "--json", *args])
        got = json.loads(out) if out.strip() else {}
        return code, support.plain(got), err

    server = None
    log = None
    try:
        agent_changes.ALL_OPS = True
        wt("adam", op="on", name="Adam")
        made = wt("adam", op="invite")
        wt("curt", op="on", name="Curt")
        wt("curt", op="join", words=made["words"], name="Curt")
        wt("adam", op="admit", invite=made["invite"], match=True)
        wt("curt", op="joined", invite=made["invite"])
        for who in ("curt", "adam", "curt"):
            sync(who)
        at("curt")
        rows, _ = icli.turns_of(homes["curt"]["book"], "Initial")
        turn = next(t for t in rows if len(t["statements"]) >= 2 and t["name"] != "Adam")
        row, said = turn["row"], turn["statements"]
        key = [themes.card_key("Initial", row, i) for i in (0, 1)]
        on = lambda i: ["--on", "statement", "--key", key[i], "--words", said[i]]
        page_on = lambda i: {"kind": "statement", "key": key[i], "words": said[i], "time": turn["time"]}
        mine_c = page("curt", {"op": "comment", "case": "Juno", "text": "My own comment on the first", "on": page_on(0)})
        code_c, agent_c, err_c = run("curt", "team", "comment", "Juno", *on(1), "--text", "The agent's comment on the second",
                                     "--note", ASKED, "--tool", "Claude Code")
        mine_s = page("curt", {"op": "suggest", "case": "Juno", "text": "My own wording of the first", "on": page_on(0)})
        code_s, agent_s, err_s = run("curt", "team", "suggest", "Juno", *on(1), "--text", "The agent's wording of the second",
                                     "--note", ASKED, "--tool", "Claude Code")
        if code_c or code_s:
            check("500: the drafts are made", False, err_c + err_s)
            return
        drafts_file = C / ".idiograph-team" / "drafts.json"
        ids = {"mineC": mine_c["id"], "agentC": agent_c["id"], "mineS": mine_s["id"], "agentS": agent_s["id"]}
        home = base / "home"
        (home / "Documents").mkdir(parents=True)
        loop = base / "loopback"
        loop.mkdir()
        port = free_port()
        child = dict(os.environ, HOME=str(home), USERPROFILE=str(home), IDIOGRAPH_STAY_OPEN="1",
                     **{transport.ENV: str(loop)})
        log = (base / "server.log").open("w", encoding="utf-8")
        server = subprocess.Popen([support.sys.executable, str(support.source("server.py")), "--port", str(port),
                                   "--no-browser", "--root", str(C), "--config", str(homes["curt"]["config"])],
                                  env=child, stdout=log, stderr=log)
        for _ in range(60):
            try:
                urllib.request.urlopen(f"http://127.0.0.1:{port}/", timeout=2).read(10)
                break
            except OSError:
                time.sleep(0.5)
        spec = {"juno": str(homes["curt"]["book"]), "book": str(homes["curt"]["book"]),
                "aside": str(base / "aside.xlsx"),
                "placeholder": str(homes["curt"]["book"].with_name(f".{homes['curt']['book'].name}.icloud")),
                "standIn": str(homes["curt"]["book"].with_name(f"{homes['curt']['book'].stem} 2.xlsx")),
                "copy": str(homes["curt"]["book"].parent / "Working" / "idiograph-recovery"
                            / f"{homes['curt']['book'].stem}.previous-{hashlib.sha256(homes['curt']['book'].read_bytes()).hexdigest()}.bak"),
                "sheet": "Initial", "row": row, "file": str(drafts_file), "ids": ids}
        driver = support.source("tests/areas/a500_draft_buttons.mjs")
        ran = support.run_browser([node, str(driver), f"http://127.0.0.1:{port}/", json.dumps(spec)], timeout=240, chrome=exe)
        try:
            o = json.loads(ran.stdout.strip().splitlines()[-1])
        except (ValueError, IndexError):
            check("500: the page's states in a real browser run", False, (ran.stdout + ran.stderr)[-900:])
            return
    finally:
        if server is not None:
            server.terminate()
            try:
                server.wait(timeout=10)
            except subprocess.TimeoutExpired:
                server.kill()
        if log is not None:
            log.close()
        (server_mod.CONFIG_PATH, server_mod.ROOT_OVERRIDE, server_mod.STATE_MEMORY, team.DEVICE_PATH,
         transport.OVERRIDE, _env, agent_changes.ALL_OPS) = kept
        if env0 is not None:
            os.environ[transport.ENV] = env0
    if o.get("hung") or o.get("error"):
        check("500: the page's states in a real browser run to the end", False,
              {"error": o.get("error"), "hung": o.get("hung"), "step": o.get("step"), "diag": o.get("diag")})
        return

    check("500: the page stepped to the passage the drafts are on", o.get("landed") is True, o.get("landed"))
    check("500: the page draws the four drafts in the tray's list and under the passage, each with Edit and Remove, and an "
          "agent's draft says the agent in place of You",
          o["drawn"]["tray"] == 4 and o["drawn"]["passage"] == 4 and o["drawn"]["buttons"] == 16
          and o["drawn"]["agentSaid"] == ["Claude Code", "Claude Code's wording"], o["drawn"])
    for place in ("tray", "passage"):
        for name, got in o["undo"][place].items():
            check(f"500: Remove in the {place} of {name} goes at once with the foot's Undo, and Undo puts back the same draft: "
                  "the drafts file is the same bytes (id, time, agent's mark, passage and words), once, and the page draws it again",
                  got["gone"] and got["toast"] and got["same"] and got["drawn"], got)
    for place in ("tray", "passage"):
        got = o["edit"][place]
        check(f"500: Edit in the {place} opens the words in their place, Cancel writes nothing, and Save changes that draft's "
              "words alone, its id kept, the others untouched",
              got["boxOpen"] and got["cancelSame"] and got["saved"] and got["othersSame"] and got["idKept"], got)
    check("500: a person's Save over an agent's comment clears its mark, and a Save over the person's own leaves it clear",
          o["edit"]["marks"] == {"agentC": "", "mineC": ""}, o["edit"]["marks"])
    ref = o["refuse"]
    check("500: an Undo whose draft is back already is refused in the foot's own line with no Undo to press again, and "
          "writes nothing", ref["said"] != "" and not ref["undo"] and ref["same"] and ref["drawnOnce"], ref)
    got = o["unread"]
    check("500: an Undo refused because the participant's workbook is an iCloud placeholder, not on this Mac yet, says so "
          "in the foot with its Undo again, writes nothing, and that Undo pressed once it is there puts the same draft "
          "back, once",
          got["said"] == "Juno could not be read just now, so the draft was not put back. Try Undo again in a moment."
          and got["undo"] and got["undoStill"] and got["same"] and got["back"] and got["drawnOnce"], got)
    got = o["copied"]
    check("500: an Undo refused because iCloud's copy stands where the workbook went says wbguard's own line in the foot, "
          "with no Undo to press again, and writes nothing",
          "Rename" in got["said"] and "could not be read just now" not in got["said"] and not got["undo"] and got["same"], got)
    got = o["torn"]
    check("500: an Undo refused because the workbook is torn with its recovery copy beside it says the recovery line in "
          "the foot with no Undo to press again, and writes nothing",
          "could not be read" not in got["said"] and "A previous copy is in" in got["said"] and not got["undo"] and got["same"],
          got)
