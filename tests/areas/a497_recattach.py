"""Area 497: Add a recording and Replace recording on the screen, for an interview already in (recattach, 17 December 2026,
bead idg-101; and the table import named agent-only, idg-iqy).

Agents had `audio attach` since 9 November 2026 and the screen had nothing: a recording could be chosen only on the import
card, so a researcher who imported a transcript before the recording arrived, or wanted to swap a bad one, had to ask an
agent. Adam chose (17 December), from drawings, to put it under the transcript where the player stands: a sheet with none
says "No recording for this sheet." and offers Add a recording…, one with a recording offers Replace recording… after its
name and Offset, both opening one card with Recording (and Choose) and Offset, through `/api/audio-attach`, the route agents
use. The PETs board's player carries the same control.

What is checked, in headless Chrome on demo copies with the page's own scripts and styles: the statements screen's player
with none and with one; the card for Add (title, participant and sheet, fields, the line saying the copy's name, Cancel
writing nothing); Add on Juno copying the recording in as Juno.m4a with the offset kept beside it and the player showing it
without a reload; Replace on Mabel with the card filled with the offset there now, the empty file refused in the card's
own line, the old recording kept in the participant's Archive folder and the offset as it was; and the same card from the
PETs board's player on Rowan. On disk afterwards: the copy's bytes, the source left where it was, History's record the same
as the command line's `audio attach` leaves on a second copy (but for the agent's marks), and an agent's replace over the
page's recording undone from the Archive. The recordings are invented bytes with invented names; the three dog owners are
the demo's, copied."""
from __future__ import annotations

import json
import os
import shutil
import socket
import subprocess
import time
import urllib.request
from pathlib import Path

from . import support
from .support import check as said_check, skip, DEMO_QUESTION


def free_port() -> int:
    """A port of this area's own, 9800 to 9809."""
    for port in range(9800, 9810):
        with socket.socket() as s:
            if s.connect_ex(("127.0.0.1", port)) != 0:
                return port
    raise RuntimeError("no free port from 9800 to 9809")


def check(name, ok, detail=""):
    said_check(name, ok, json.dumps(detail, default=str)[:900])


def make_project(root: Path, server_mod, names=("Juno", "Mabel", "Rowan")) -> None:
    shutil.rmtree(root, ignore_errors=True)
    pristine = support.DEMO_SHIPPED
    for name in names:
        (root / name / "Working").mkdir(parents=True)
        shutil.copy2(pristine / f"{name} - EN & ES.xlsx", root / name / f"{name} - EN & ES.xlsx")
        for side in (pristine / "Working").glob(f"{name} - *"):
            shutil.copy2(side, root / name / "Working" / side.name)
    shutil.copy2(pristine / "idiograph-gets.json", root / "idiograph-gets.json")
    (root / server_mod.PROJECT_FILE).write_text(json.dumps({
        "name": "Dogs, a text project", "research_question": DEMO_QUESTION,
        "agents": {"allowed": True, "at": "2026-12-17T10:00:00+00:00"}}), encoding="utf-8")


def tidy(record: dict) -> dict:
    """A History record without what differs by the hour or by who made it: its time and the agent's marks."""
    return {k: v for k, v in record.items() if k not in ("when", "id", "by", "tool", "request")}


def test_recattach(scratch: Path):
    print("\n497. Add a recording and Replace recording on the screen: under the transcript where the player stands and on the PETs "
          "board's player, one card, through the route agents use, the copy, History and the Archive as the agent's (recattach, "
          "idg-101, 17 December 2026)")
    import audio as audio_mod
    import cli
    import idiograph_routes as routes
    import rounds as rounds_mod
    import server as server_mod

    base = scratch / "recattach-497"
    shutil.rmtree(base, ignore_errors=True)
    base.mkdir(parents=True)
    node = shutil.which("node")
    exe = support.browser()
    chrome = Path(exe) if exe else None
    if not node or chrome is None or not support.source("packaging/motion/chrome.mjs").is_file():
        skip("497: the card in a real browser", "no node, or no Chrome, Chromium, Brave or Edge on this computer")
        return
    root = base / "Dogs"
    make_project(root, server_mod)
    given = base / "given"
    given.mkdir()
    juno = root / "Juno" / "Juno - EN & ES.xlsx"
    mabel = root / "Mabel" / "Mabel - EN & ES.xlsx"
    rowan = root / "Rowan" / "Rowan - EN & ES.xlsx"
    # Mabel has a recording already, at an offset of 2.5, put there as an agent's `audio attach` puts one
    old = given / "Delphine Arkwright old take.m4a"
    old.write_bytes(b"\x00\x00\x00\x18ftypM4A mabel the first take")
    routes.attach_audio(mabel, str(old), None, None, False, 2.5)
    # the recordings the cards offer, beside each participant's workbook
    juno_file = root / "Juno" / "Interview 3, 12 March.m4a"
    juno_file.write_bytes(b"\x00\x00\x00\x18ftypM4A juno interview three")
    mabel_file = root / "Mabel" / "Interview 1, second take.mp3"
    mabel_file.write_bytes(b"ID3 mabel the second take")
    (root / "Mabel" / "silence.m4a").write_bytes(b"")
    rowan_file = root / "Rowan" / "Rowan interview.m4a"
    rowan_file.write_bytes(b"\x00\x00\x00\x18ftypM4A rowan interview")
    rowan_file2 = root / "Rowan" / "Rowan, better take.mp3"
    rowan_file2.write_bytes(b"ID3 rowan the better take")
    # a second copy of Juno for the agent's own attach, to set beside the page's record
    twin = base / "Twin"
    make_project(twin, server_mod, ("Juno",))
    shutil.copy2(juno_file, twin / "Juno" / "Interview 3, 12 March.m4a")

    home = base / "home"
    (home / "Documents").mkdir(parents=True)
    cfg_browser = base / "config.json"
    cfg_browser.write_text(json.dumps({"projects": [], "interviewer": "Ada", "corpus": "", "gravity_reference": "",
                                       "corpus_exclude": [], "updates_url": "http://127.0.0.1:9/updates",
                                       "feedback_url": "http://127.0.0.1:9/feedback"}), encoding="utf-8")
    before_juno = sorted(p.relative_to(root).as_posix() for p in (root / "Juno").rglob("*"))
    spec = {"juno": str(juno), "mabel": str(mabel), "rowan": str(rowan), "junoFile": juno_file.name, "junoName": "Juno.m4a",
            "mabelName": "Mabel.m4a", "mabelEmpty": "silence.m4a", "mabelFile": mabel_file.name, "mabelNew": "Mabel.mp3",
            "rowanFile": rowan_file.name, "rowanName": "Rowan.m4a", "rowanFile2": rowan_file2.name, "rowanName2": "Rowan.mp3",
            "rowanDir": str(root / "Rowan")}
    # the page's Undo takes the copy to the Trash, which a child server cannot reach in the suite (the real Bin is refused
    # there): the server is launched through a few lines that put the suite's own scratch Trash in its place
    bin_dir = base / "child-trash"
    bin_dir.mkdir()
    launcher = base / "serve_with_bin.py"
    launcher.write_text(
        "import runpy, shutil, sys\nfrom pathlib import Path\n"
        "repo, bin_dir, *rest = sys.argv[1:]\nsys.path.insert(0, repo)\nimport boot\nboot.setup()\nimport trash\n"
        "def stand_in(path):\n    target, n = Path(bin_dir) / Path(path).name, 1\n"
        "    while target.exists():\n        n += 1\n        target = Path(bin_dir) / f'{Path(path).name}.{n}'\n"
        "    shutil.move(str(path), str(target))\n    trash.LAST_PATH = str(target)\n"
        "    if target.name == 'Rowan.mp3':\n        raise OSError('mock move took copy then raised')\n    return trash.where()\n"
        "trash.TRASH = stand_in\nsys.argv = [str(Path(repo) / 'server.py'), *rest]\n"
        "runpy.run_path(str(Path(repo) / 'server.py'), run_name='__main__')\n", encoding="utf-8")
    port = free_port()
    env = dict(os.environ, HOME=str(home), USERPROFILE=str(home), IDIOGRAPH_STAY_OPEN="1")
    log = (base / "server.log").open("w", encoding="utf-8")
    server = subprocess.Popen([support.sys.executable, str(launcher), str(support.source("server.py").parent), str(bin_dir),
                               "--port", str(port), "--no-browser", "--root", str(root), "--config", str(cfg_browser)],
                              env=env, stdout=log, stderr=log)
    try:
        for _ in range(60):
            try:
                urllib.request.urlopen(f"http://127.0.0.1:{port}/", timeout=2).read(10)
                break
            except OSError:
                time.sleep(0.5)
        driver = support.source("tests/areas/a497_recattach.mjs")
        ran = support.run_browser([node, str(driver), f"http://127.0.0.1:{port}/", json.dumps(spec)], timeout=200, chrome=exe)
        try:
            o = json.loads(ran.stdout.strip().splitlines()[-1])
        except (ValueError, IndexError):
            check("497: the page's states in a real browser run", False, (ran.stdout + ran.stderr)[-900:])
            return
    finally:
        server.terminate()
        try:
            server.wait(timeout=10)
        except subprocess.TimeoutExpired:
            server.kill()
        log.close()
    if o.get("hung") or o.get("error"):
        check("497: the page's states in a real browser run to the end", False, o)
        return

    none = "No recording for this sheet."
    check("497: a sheet with no recording shows its line under the transcript, where the player stands, with Add a recording…, "
          "no bar and no Offset",
          o["junoNone"]["wrap"] and not o["junoNone"]["bar"] and o["junoNone"]["note"] == none
          and o["junoNone"]["rec"] == "Add a recording…" and o["junoNone"]["offset"] == "" and o["junoNone"]["src"] == "",
          o["junoNone"])
    c = o["addOpen"]
    check("497: Add a recording opens the card titled Add a recording, the participant and sheet under it, Recording with None "
          "first and the recording beside the transcript, Offset (seconds) at 0, Add held until one is chosen",
          c["open"] and c["title"] == "Add a recording" and c["of"] == "Juno · Initial sheet"
          and c["options"][0] == "None" and juno_file.name in c["options"] and "Offset (seconds)" in c["labels"]
          and "Recording" in c["labels"] and c["offset"] == "0" and c["go"] == "Add" and c["goOff"] and not c["copy"] and not c["keep"]
          and c["cancel"] == "Cancel" and c["pick"] == c["chooseRoot"], c)
    check("497: Cancel closes the card and writes nothing", not o["addCancelled"]["open"], o["addCancelled"])
    check("497: a recording chosen says the name the copy will take and that the file stays where it is, and holds the offset",
          o["chose"] and o["addReady"]["copy"] == "A copy goes into Juno’s folder as Juno.m4a. Your file stays where it is."
          and not o["addReady"]["goOff"] and o["addReady"]["offset"] == "1.5", o["addReady"])
    check("497: Add puts the recording on the interview and the player shows it at once, the card shut, its Offset the one "
          "typed and Replace recording… after the name",
          o["addDone"]["bar"] and o["addDone"]["note"] == "Juno.m4a" and o["addDone"]["offset"] == "Offset +1.5 s"
          and o["addDone"]["rec"] == "Replace recording…" and o["addDone"]["src"].startswith("/audio?")
          and not o["addDoneCard"]["open"], {"player": o["addDone"], "card": o["addDoneCard"]})
    copied = root / "Juno" / "Source" / "Initial" / "Source" / "Juno.m4a"
    after_juno = sorted(p.relative_to(root).as_posix() for p in (root / "Juno").rglob("*"))
    made = sorted(set(after_juno) - set(before_juno))
    record = (rounds_mod.load_progress(juno).get("imports") or [{}])[-1]
    check("497: on disk the copy is Juno.m4a with the source's bytes, the source is where it was, the file's own name is nowhere, "
          "and the offset is kept beside it",
          copied.is_file() and copied.read_bytes() == juno_file.read_bytes() and juno_file.is_file()
          and audio_mod.offset_for(juno, "Initial") == 1.5
          and not [m for m in made if "Interview" in m and not m.startswith("Juno/Source")]
          and "Interview 3" not in json.dumps(record), made)
    # the agent's own attach on a second copy leaves the same record as the page's but for its marks
    twin_juno = twin / "Juno" / "Juno - EN & ES.xlsx"
    config = base / "agent.json"
    config.write_text(json.dumps({"root": str(twin), "interviewer": "Researcher"}), encoding="utf-8")
    code, _out, err = cli.run(["--root", str(twin), "--config", str(config), "--json", "audio", "attach", "Juno", "--file",
                               str(twin / "Juno" / juno_file.name), "--offset", "1.5", "--note", "The interview came later"])
    twin_record = (rounds_mod.load_progress(twin_juno).get("imports") or [{}])[-1]
    check("497: History keeps the page's attach as it keeps the agent's, the same record under imports (attach, the copy's name, "
          "the sheet, the timepoint, nothing replaced) without the agent's marks",
          code == 0 and record.get("attach") is True and tidy(record) == tidy(twin_record) and twin_record.get("by") == "agent"
          and "by" not in record and "tool" not in record and record.get("recording") == "Juno.m4a"
          and record.get("replaced") is None, f"{err} {record} {twin_record}")
    check("497: the page's attach leaves the same files as the agent's, the copy and the offset beside it",
          sorted(p.relative_to(twin / "Juno").as_posix() for p in (twin / "Juno" / "Source").rglob("*") if p.is_file())
          == sorted(p.relative_to(root / "Juno").as_posix() for p in (root / "Juno" / "Source").rglob("*") if p.is_file()),
          [p.relative_to(root / "Juno").as_posix() for p in (root / "Juno" / "Source").rglob("*")])

    check("497: a sheet with a recording shows Replace recording… after its name and Offset",
          o["mabelHas"]["note"] == "Mabel.m4a" and o["mabelHas"]["offset"] == "Offset +2.5 s"
          and o["mabelHas"]["rec"] == "Replace recording…" and o["mabelHas"]["recTip"] == "Put another recording in place of this one"
          and o["mabelHas"]["bar"], o["mabelHas"])
    c = o["repOpen"]
    check("497: Replace opens the same card titled Replace recording, filled with the offset there now, saying where the old "
          "recording goes, and not offering the recording the sheet has",
          c["title"] == "Replace recording" and c["of"] == "Mabel · Initial sheet" and c["offset"] == "2.5" and c["go"] == "Replace"
          and c["keep"] == "Mabel.m4a, the recording there now, goes to Mabel’s Archive folder."
          and "Mabel.m4a" not in c["options"] and mabel_file.name in c["options"], c)
    check("497: a file that is empty is refused in the card's own line, the button held and the card kept open",
          o["repRefused"]["open"] and "silence.m4a is empty" in o["repRefused"]["said"] and o["repRefused"]["goOff"], o["repRefused"])
    check("497: a good file clears the line and says the copy's name, with the offset still 2.5",
          o["chose2"] and o["repReady"]["copy"] == "A copy goes into Mabel’s folder as Mabel.mp3. Your file stays where it is."
          and not o["repReady"]["said"] and o["repReady"]["offset"] == "2.5" and not o["repReady"]["goOff"], o["repReady"])
    check("497: Replace shows the new recording in the player at once, the offset as it was",
          o["repDone"]["note"] == "Mabel.mp3" and o["repDone"]["offset"] == "Offset +2.5 s" and o["repDone"]["src"].startswith("/audio?")
          and o["repDone"]["rec"] == "Replace recording…", o["repDone"])
    archived = sorted((root / "Mabel" / "_Archive").glob("Mabel before *.m4a"))
    sheet_dir = root / "Mabel" / "Source" / "Initial" / "Source"
    mabel_record = (rounds_mod.load_progress(mabel).get("imports") or [{}])[-1]
    check("497: on disk the old recording is in Mabel's Archive folder byte for byte, the sheet holds the new one alone with its "
          "bytes, the source files are where they were, the offset is 2.5 and History says what was replaced",
          len(archived) == 1 and archived[0].read_bytes() == old.read_bytes() and old.is_file() and mabel_file.is_file()
          and sorted(q.name for q in sheet_dir.glob("*.m*")) == ["Mabel.mp3"]
          and (sheet_dir / "Mabel.mp3").read_bytes() == mabel_file.read_bytes()
          and audio_mod.offset_for(mabel, "Initial") == 2.5
          and mabel_record.get("attach") is True and mabel_record.get("recording") == "Mabel.mp3"
          and mabel_record.get("replaced") == "Mabel.m4a" and "by" not in mabel_record, [str(a) for a in archived] + [mabel_record])

    check("497: the PETs board's player with no recording says so and offers Add a recording…, the same card opens for the "
          "participant and sheet, and Add shows the recording in that player",
          o["boardNone"]["wrap"] and not o["boardNone"]["bar"] and o["boardNone"]["note"] == none
          and o["boardNone"]["rec"] == "Add a recording…" and o["boardOpen"]["title"] == "Add a recording"
          and o["boardOpen"]["of"] == "Rowan · Initial sheet" and rowan_file.name in o["boardOpen"]["options"]
          and o["boardDone"]["note"] == "Rowan.m4a" and o["boardDone"]["bar"] and o["boardDone"]["rec"] == "Replace recording…"
          and o["boardDone"]["src"].startswith("/audio?"),
          {k: o[k] for k in ("boardNone", "boardOpen", "boardDone")})

    # undo: an agent's replace over the page's recording is undone from the Archive, the page's recording back byte for byte
    def tree() -> dict:
        # the project's files but for the working files, the restore store and the Archive, where an undo leaves its copy
        return {p.relative_to(root).as_posix(): p.read_bytes() for p in sorted(root.rglob("*")) if p.is_file()
                and not p.name.startswith("idiograph-agent-changes") and not any(part.startswith(".") or part in ("Working", "_Archive") for part in p.relative_to(root).parts)}
    config_root = base / "agent-root.json"
    config_root.write_text(json.dumps({"root": str(root), "interviewer": "Researcher"}), encoding="utf-8")
    run = lambda *argv: cli.run(["--root", str(root), "--config", str(config_root), "--json", *argv, "--tool", "Claude Code"])
    pages = tree()
    third = given / "Delphine Arkwright third take.wav"
    third.write_bytes(b"RIFF mabel the third take")
    code, _o, err = run("audio", "attach", "Mabel", "--file", str(third), "--replace", "--run", "swap497", "--note", "Swap it")
    swapped = tree()
    from agent_changes import read as changes_read
    rid = changes_read(root)[-1]["run"]
    code_u, _u, err_u = run("agents", "undo-run", rid, "--note", "Put the page's recording back")
    check("497: an agent's replace over the page's recording keeps it in the Archive, and its undo puts the page's recording back "
          "byte for byte",
          code == 0 and swapped != pages and code_u == 0 and tree() == pages
          and (sheet_dir / "Mabel.mp3").read_bytes() == mabel_file.read_bytes() and not (sheet_dir / "Mabel.wav").exists()
          and any(q.read_bytes() == old.read_bytes() for q in (root / "Mabel" / "_Archive").glob("Mabel before *.m4a")),
          f"{err} {err_u} {sorted(set(tree()) ^ set(pages))}"[:300])
    # ── the review's findings (17 December 2026, round 2)
    check("497: after Add or Replace the line at the foot says so and carries Undo",
          o["addToast"]["undo"] and "Recording added to Juno’s Initial sheet." in o["addToast"]["words"]
          and o["repToast"]["undo"] and "replaced" in o["repToast"]["words"] and o["boardToast"]["undo"], [o["addToast"], o["repToast"]])
    one, two = o["rowanUndo1"], o["rowanUndo2"]
    binned = sorted(q.name for q in bin_dir.iterdir())
    check("497: the person's Undo of an Add takes the copy and the offset away and leaves the participant's files as they were, "
          "byte for byte, the copy in the Trash",
          one["added"] != one["before"] and one["undone"] == one["before"] and "Rowan.m4a" in binned
          and (bin_dir / "Rowan.m4a").read_bytes() == rowan_file.read_bytes(), {"bin": binned, "added": one["added"], "before": one["before"]})
    check("497: the person's Undo of a Replace takes the new copy to the Trash, brings the old recording back from the Archive "
          "under its name and its offset back, the files byte for byte as before the Replace and nothing left in the Archive",
          two["replaced"] != two["again"] and two["undone"] == two["again"] and "Rowan.mp3" in binned
          and not any("_Archive" in k for k in two["undone"]), {"again": two["again"], "undone": two["undone"]})
    check("497: the board player refreshes after an Undo that restored the recording but got a Trash warning, and the warning "
          "is shown without another Undo",
          "reported an error" in two["toast"]["words"] and "Look for that copy" in two["toast"]["words"]
          and not two["toast"]["undo"] and (bin_dir / "Rowan.mp3").read_bytes() == rowan_file2.read_bytes(),
          two["toast"])
    check("497: an Undo that comes while the board's player is drawn for another sheet is done on disk and draws nothing there",
          o["boardElsewhere"]["note"] == "Rowan.m4a" and o["boardElsewhere"]["files"] == one["before"], o["boardElsewhere"])
    rowan_imports = rounds_mod.load_progress(rowan).get("imports") or []
    check("497: and each Undo takes the attach's line out of History's imports, the one Add left standing",
          [(r.get("recording"), r.get("replaced")) for r in rowan_imports] == [("Rowan.m4a", None)], rowan_imports)
    check("497: the keyboard opens the card with Enter on the button, focus on Recording, Esc leaves it while the copy is being "
          "made and closes it otherwise with focus back on the transcript, and the shell holds it against a click out while busy",
          o["keyFocus"] == "player-rec" and o["keyOpen"] == {"focus": "recattach-file", "title": "Replace recording"}
          and o["keyBusy"] == {"open": True, "held": True} and o["keyShut"] == {"focus": "transcript", "ctx": True},
          {k: o[k] for k in ("keyFocus", "keyOpen", "keyBusy", "keyShut")})
    # idg-ffe6: after the card closes by Cancel, Esc, Add or Replace the screen's keys work at once (E opens the editor, Space
    # plays), focus is not left on the button that swallows them and reopens the card, and the button is still in the Tab order
    works = {"focus": "transcript", "editor": True, "cardOpen": False}
    check("497: after Cancel, Esc, Add and Replace close the card the screen's keys work at once: focus on the transcript, E opens "
          "the editor, Space plays the recording and does not reopen the card",
          all({k: o[n][k] for k in works} == works for n in ("keysCancel", "keysAdd", "keysEsc", "keysReplace"))
          and o["keysAdd"]["plays"] == 1 and o["keysEsc"]["plays"] == 1 and o["keysReplace"]["plays"] == 1,
          {n: o[n] for n in ("keysCancel", "keysAdd", "keysEsc", "keysReplace")})
    check("497: the player's Add and Replace button stays in the Tab order for a keyboard user", o["recTab"] == 0, o["recTab"])
    check("497: the card says before Replace that another recording in the sheet's folder would play first, names it, holds "
          "Replace and shows no copy line, and the dry run moved nothing",
          o["winnerDry"]["open"] and "Big old.mp3" in o["winnerDry"]["said"] and o["winnerDry"]["goOff"] and not o["winnerDry"]["copy"]
          and o["winnerSame"], o["winnerDry"])
    check("497: an Undo pressed with another participant's player in front, a sheet of the same name, is done on disk and redraws "
          "nothing there, while the same Undo with the participant in front redraws their player",
          o["otherToast"]["undo"] and o["otherUndo"]["loads"] == 0 and o["otherUndo"]["note"] == "Mabel.mp3" and o["otherFiles"]
          and o["sameUndo"]["loads"] == 1 and o["sameUndo"]["note"] == "Rowan.m4a" and o["sameFiles"],
          {k: o[k] for k in ("otherToast", "otherUndo", "otherFiles", "sameUndo", "sameFiles")})
    check("497: an offset the field cannot read is refused in the card's line, the card kept open, never taken as 0: Juno's offset "
          "stays 1.5",
          o["noOffset"]["open"] and "seconds" in o["noOffset"]["said"] and audio_mod.offset_for(juno, "Initial") == 1.5, o["noOffset"])
    check("497: Choose pressed before the list of recordings has come keeps the list",
          o["racedList"]["open"] and juno_file.name in o["racedList"]["options"], o["racedList"])

    # server side: a demo interview is refused, a sheet named with doubled spaces attaches, an empty offset is refused, and the
    # route's Undo leaves the files as they were
    import openpyxl
    from errors import WorkbookError
    rel = server_mod.rel_path
    try:
        routes.attach_audio(routes.demo_workbooks()[0], str(juno_file), None, None, True, 0, True)
        refused_demo = ""
    except Exception as exc:                        # noqa: BLE001 (the one line is the point)
        refused_demo = str(exc)
    check("497: an attach on a demo participant's interview is refused in one line, since the player plays the demo's own recording",
          "demo" in refused_demo and "project of your own" in refused_demo, refused_demo)
    prev_override = server_mod.ROOT_OVERRIDE
    try:
        odd = base / "Odd"
        make_project(odd, server_mod, ("Juno",))
        server_mod.ROOT_OVERRIDE = odd
        odd_book = odd / "Juno" / "Juno - EN & ES.xlsx"
        wb = openpyxl.load_workbook(odd_book)
        wb["Initial"].title = "Follow up  2"
        wb.save(odd_book)
        odd_file = odd / "Juno" / "Spare.m4a"
        odd_file.write_bytes(b"\x00\x00\x00\x18ftypM4A odd")
        try:
            made_odd = routes.api_audio_attach({"path": rel(odd_book), "sheet": "Follow up  2", "file": str(odd_file), "offset": "0"})
            odd_said = ""
        except Exception as exc:                        # noqa: BLE001
            made_odd, odd_said = {}, str(exc)
        check("497: a sheet named with doubled spaces takes a recording from the page, named as the sheet itself",
              made_odd.get("attached") is True and made_odd.get("sheet") == "Follow up  2", odd_said or made_odd)
        try:
            routes.api_audio_attach({"path": rel(odd_book), "sheet": "Follow up  2", "file": str(odd_file), "offset": "", "replace": True})
            empty_said = ""
        except Exception as exc:                        # noqa: BLE001
            empty_said = str(exc)
        check("497: an empty offset with a sheet is refused by the route, as the Offset card refuses it", "seconds" in empty_said, empty_said)

        def files(dir_: Path) -> dict:
            return {q.relative_to(dir_).as_posix(): q.read_bytes() for q in sorted(dir_.rglob("*")) if q.is_file()
                    and ("Source" in q.relative_to(dir_).parts or "_Archive" in q.relative_to(dir_).parts)}
        other = odd / "Juno" / "Other.mp3"
        other.write_bytes(b"ID3 other")
        held_state = files(odd / "Juno")
        swap = routes.api_audio_attach({"path": rel(odd_book), "sheet": "Follow up  2", "file": str(other), "offset": "3", "replace": True})
        swapped_state = files(odd / "Juno")
        gone = routes.api_audio_attach({"path": rel(odd_book), "sheet": "Follow up  2", "op": "undo", "undo": swap["undo"]})
        back_state = files(odd / "Juno")
        try:
            routes.api_audio_attach({"path": rel(odd_book), "sheet": "Follow up  2", "op": "undo", "undo": swap["undo"]})
            twice = ""
        except Exception as exc:                        # noqa: BLE001
            twice = str(exc)
        check("497: the route's Undo of a Replace leaves the participant's files byte for byte as before it, and a second Undo is "
              "refused in one line", gone.get("undone") is True and swapped_state != held_state and back_state == held_state
              and "has changed since" in twice, [sorted(back_state), twice])
        # a stale Undo takes away only the copy its own attach made, an Undo only its own History line, an offset file that will not read
        # does not fail an attach that went through
        import contextlib
        from unittest import mock

        @contextlib.contextmanager
        def unreadable_offset():
            # an offset file that will not read, the same on every platform (chmod(0) is only read-only on Windows,
            # where the file still reads and cannot be put over)
            real_read = Path.read_bytes

            def read_bytes(self):
                if self.name == "offset.json":
                    raise PermissionError(13, "Permission denied", str(self))
                return real_read(self)
            with mock.patch.object(Path, "read_bytes", read_bytes):
                yield

        @contextlib.contextmanager
        def readonly_offset():
            # what chmod(0) does on Windows, forced here: the offset file reads and cannot be written or put over, and
            # the rollback's write of it fails again
            real_write = Path.write_bytes

            def refused(*a, **kw):
                raise PermissionError(13, "Permission denied", "offset.json")

            def write_bytes(self, data):
                if self.name == "offset.json":
                    refused()
                return real_write(self, data)
            with mock.patch.object(audio_mod, "write_offset", refused), mock.patch.object(Path, "write_bytes", write_bytes):
                yield
        third_a, third_b = odd / "Juno" / "A.m4a", odd / "Juno" / "B.m4a"
        third_a.write_bytes(b"\x00\x00\x00\x18ftypM4A first")
        third_b.write_bytes(b"\x00\x00\x00\x18ftypM4A second")
        os.utime(third_a, (1_700_000_000, 1_700_000_000))
        os.utime(third_b, (1_700_000_500, 1_700_000_500))
        imports_n = len(rounds_mod.load_progress(odd_book).get("imports") or [])
        first = routes.api_audio_attach({"path": rel(odd_book), "sheet": "Follow up  2", "file": str(third_a), "offset": "1", "replace": True})
        routes.api_audio_attach({"path": rel(odd_book), "sheet": "Follow up  2", "file": str(third_b), "offset": "2", "replace": True})
        sheet_dir_odd = odd / "Juno" / "Source" / "Follow up  2" / "Source"
        state_b = files(odd / "Juno")
        try:
            routes.api_audio_attach({"path": rel(odd_book), "sheet": "Follow up  2", "op": "undo", "undo": first["undo"]})
            stale = ""
        except Exception as exc:                        # noqa: BLE001
            stale = str(exc)
        check("497: a stale Undo, the recording replaced since by another attach of the same name, is refused in one line and sends "
              "nothing to the Trash, the newer recording and its offset left as they are",
              "has changed since" in stale and files(odd / "Juno") == state_b and audio_mod.offset_for(odd_book, "Follow up  2") == 2.0,
              stale)
        done_ids = [r.get("id") for r in rounds_mod.load_progress(odd_book).get("imports") or []]
        check("497: History's attach lines carry an id of their own, and an Undo takes out its own line alone, two attaches in the "
              "same second both keeping theirs",
              len(done_ids) == imports_n + 2 and len(set(done_ids)) == len(done_ids) and all(done_ids)
              and len(rounds_mod.load_progress(odd_book).get("imports") or []) == imports_n + 2, done_ids)
        second = routes.api_audio_attach({"path": rel(odd_book), "sheet": "Follow up  2", "file": str(other), "offset": "5", "replace": True})
        routes.api_audio_attach({"path": rel(odd_book), "sheet": "Follow up  2", "op": "undo", "undo": second["undo"]})
        check("497: the Undo of the last attach leaves the line of the one before it in History",
              len(rounds_mod.load_progress(odd_book).get("imports") or []) == imports_n + 2, "")
        try:
            with unreadable_offset():
                unreadable = routes.api_audio_attach({"path": rel(odd_book), "sheet": "Follow up  2", "file": str(other), "offset": "6", "replace": True})
        except Exception as exc:                        # noqa: BLE001
            unreadable = {"error": str(exc)}
        check("497: an offset file that will not read does not fail an attach that went through: it answers attached, says the "
              "offset was not kept and gives no Undo", unreadable.get("attached") is True and unreadable.get("offset_kept") is False
              and unreadable.get("undo") is None, unreadable)
        # on Windows the offset file reads and cannot be put over: the attach is refused in the app's own line, never the system's,
        # and the files, History and the held recording are all as they were (a rollback step that fails stops no other)
        before_ro = (files(odd / "Juno"), json.dumps(rounds_mod.load_progress(odd_book).get("imports")), audio_mod.offset_for(odd_book, "Follow up  2"))
        try:
            with readonly_offset():
                routes.api_audio_attach({"path": rel(odd_book), "sheet": "Follow up  2", "file": str(third_b), "offset": "7", "replace": True})
            ro_said = ""
        except WorkbookError as exc:
            ro_said = str(exc)
        except Exception as exc:                        # noqa: BLE001
            ro_said = "RAISED " + repr(exc)
        after_ro = (files(odd / "Juno"), json.dumps(rounds_mod.load_progress(odd_book).get("imports")), audio_mod.offset_for(odd_book, "Follow up  2"))
        check("497: an offset file that cannot be written (read-only, as chmod(0) leaves it on Windows) refuses the attach in the app's "
              "own line, no system error, and the files, History, offset and held recording are as they were",
              "could not be saved" in ro_said and "Errno" not in ro_said and "Permission" not in ro_said and after_ro == before_ro,
              [ro_said, sorted(before_ro[0]) == sorted(after_ro[0])])
        # a rollback step that fails is never followed by "nothing was changed": the line says where the held recording is, and it is
        # there. The move back of the held recording is forced to fail (an indexer's lock), after the attach's own move aside
        real_move = shutil.move
        moves = []

        def move_once(src, dst, *a, **kw):
            moves.append((src, dst))
            if len(moves) == 2:
                raise PermissionError(13, "Permission denied", src)
            return real_move(src, dst, *a, **kw)
        try:
            with readonly_offset(), mock.patch.object(shutil, "move", move_once):
                routes.api_audio_attach({"path": rel(odd_book), "sheet": "Follow up  2", "file": str(third_b), "offset": "7", "replace": True})
            stuck_said = ""
        except WorkbookError as exc:
            stuck_said = str(exc)
        except Exception as exc:                        # noqa: BLE001
            stuck_said = "RAISED " + repr(exc)
        kept_at = Path(moves[0][1]) if moves else None
        check("497: an attach whose rollback cannot move the held recording back says where it is, never that nothing was changed, "
              "and the recording is there", "_Archive" in stuck_said and "nothing was changed" not in stuck_said
              and kept_at is not None and kept_at.name in stuck_said and kept_at.is_file(), [stuck_said, kept_at])
        if kept_at is not None and kept_at.is_file():
            real_move(str(kept_at), moves[0][0])
        check("497: and moved back by hand the sheet's files are as they were", files(odd / "Juno") == before_ro[0],
              sorted(files(odd / "Juno")))
        # and when the new copy cannot be taken away either, the line names it beside the held recording's place
        moves.clear()
        real_unlink = Path.unlink

        def unlink_refused(self, *a, **kw):
            if self.parent == sheet_dir_odd and self.name != "offset.json":
                raise PermissionError(13, "Permission denied", str(self))
            return real_unlink(self, *a, **kw)
        try:
            with readonly_offset(), mock.patch.object(shutil, "move", move_once), mock.patch.object(Path, "unlink", unlink_refused):
                routes.api_audio_attach({"path": rel(odd_book), "sheet": "Follow up  2", "file": str(third_b), "offset": "7", "replace": True})
            both_said = ""
        except WorkbookError as exc:
            both_said = str(exc)
        except Exception as exc:                        # noqa: BLE001
            both_said = "RAISED " + repr(exc)
        kept_at = Path(moves[0][1]) if moves else None
        copy_left = [q for q in sheet_dir_odd.iterdir() if q.is_file() and q.name != "offset.json"] if sheet_dir_odd.is_dir() else []
        check("497: an attach whose rollback can neither move the held recording back nor take the new copy away says both, where "
              "the held recording is and the copy left in the Source folder", kept_at is not None and kept_at.name in both_said
              and "_Archive" in both_said and len(copy_left) == 1 and "Check these files" in both_said
              and copy_left[0].name in both_said.split("Check these files", 1)[1]
              and "nothing was changed" not in both_said, [both_said, copy_left])
        for q in copy_left:
            q.unlink()
        if kept_at is not None and kept_at.is_file():
            real_move(str(kept_at), moves[0][0])
        check("497: and put back by hand the sheet's files are as they were again", files(odd / "Juno") == before_ro[0],
              sorted(files(odd / "Juno")))
        # two copies of one source file look the same by size and time (copy2 keeps the source's): the Undo of the first tells them
        # apart by inode and leaves the later attach's copy alone
        tw = {"path": rel(odd_book), "sheet": "Follow up  2", "replace": True, "offset": "1"}
        one_a = routes.api_audio_attach(dict(tw, file=str(third_a)))
        routes.api_audio_attach(dict(tw, file=str(third_a)))
        state_c = files(odd / "Juno")
        try:
            routes.api_audio_attach({"path": rel(odd_book), "sheet": "Follow up  2", "op": "undo", "undo": one_a["undo"]})
            twin_said = ""
        except Exception as exc:                        # noqa: BLE001
            twin_said = str(exc)
        check("497: an Undo is refused for the copy of a later attach of the very same file (same size, same time, another inode), "
              "nothing sent to the Trash", "has changed since" in twin_said and files(odd / "Juno") == state_c, twin_said)
        # an offset saved since the attach is the person's: the Undo is refused, the offset kept
        one_b = routes.api_audio_attach(dict(tw, file=str(third_b)))
        audio_mod.write_offset(sheet_dir_odd, 9)
        try:
            routes.api_audio_attach({"path": rel(odd_book), "sheet": "Follow up  2", "op": "undo", "undo": one_b["undo"]})
            late_said = ""
        except Exception as exc:                        # noqa: BLE001
            late_said = str(exc)
        check("497: an Undo is refused when the offset was saved again since the attach, and that offset stays",
              "has changed since" in late_said and audio_mod.offset_for(odd_book, "Follow up  2") == 9.0, late_said)
        # a recording already in the sheet's own folder is not offered and is refused, in a line
        zoom = sheet_dir_odd / "zoom.m4a"
        zoom.write_bytes(b"\x00\x00\x00\x18ftypM4A zoom")
        offered = [f["name"] for f in routes.audio_attach_choices(odd_book, "Follow up  2")["audio_found"]]
        try:
            routes.api_audio_attach(dict(tw, file=str(zoom)))
            own_said = ""
        except Exception as exc:                        # noqa: BLE001
            own_said = str(exc)
        check("497: a recording already in the sheet's own folder is left out of the choices and refused in one line, the old "
              "recording never left playing under another name",
              "zoom.m4a" not in offered and "already in" in own_said and zoom.is_file(), [offered, own_said])
        zoom.unlink()
        # round 5: the copy must be the recording the player finds, a malformed Undo is a line, an Undo finishes or leaves all as it
        # was, a failed attach leaves the offset file as it was and its rollback removes no folder
        import trash as trash_mod
        route = lambda **kw: routes.api_audio_attach(dict({"path": rel(odd_book), "sheet": "Follow up  2"}, **kw))
        # a held recording of 2000 bytes, another file of 300 beside it, and a new copy of 10: the 300 would play
        biggish = odd / "Juno" / "Biggish.m4a"
        biggish.write_bytes(b"\x00\x00\x00\x18ftypM4A" + b"x" * 2000)
        route(file=str(biggish), offset="4", replace=True)
        tiny = odd / "Juno" / "Tiny.m4a"
        tiny.write_bytes(b"\x00\x00\x00\x18ftypM4A.")
        big = sheet_dir_odd / "Big old.mp3"
        big.write_bytes(b"ID3 " + b"x" * 300)
        imports_before = json.dumps(rounds_mod.load_progress(odd_book).get("imports"))
        files_before = files(odd / "Juno")
        offset_before = audio_mod.offset_for(odd_book, "Follow up  2")
        try:
            route(file=str(tiny), offset="4", replace=True)
            wins_said = ""
        except Exception as exc:                        # noqa: BLE001
            wins_said = str(exc)
        check("497: a Replace whose copy would not be the recording the player finds (a larger recording left in the sheet's folder) "
              "is refused naming that file, everything put back: files, offset and History as they were",
              "Big old.mp3" in wins_said and files(odd / "Juno") == files_before
              and audio_mod.offset_for(odd_book, "Follow up  2") == offset_before
              and json.dumps(rounds_mod.load_progress(odd_book).get("imports")) == imports_before, wins_said)
        # If a failed attach's offset cannot be restored, leave the newly written offset whole and say which file failed.
        rollback_original = (sheet_dir_odd / "offset.json").read_bytes()
        real_offset_write = Path.write_bytes

        def fail_offset_restore(self, data):
            if data == rollback_original and (self.name == "offset.json" or self.name.startswith(".offset.json.")):
                with self.open("wb") as fh:
                    fh.write(data[:3])
                raise OSError(28, "No space left on device", str(self))
            return real_offset_write(self, data)

        try:
            with mock.patch.object(Path, "write_bytes", fail_offset_restore):
                route(file=str(tiny), offset="5", replace=True)
            rollback_said = ""
        except WorkbookError as exc:
            rollback_said = str(exc)
        check("497: a partial write during a failed attach's offset put-back leaves the new offset whole and reports the failure",
              "offset.json" in rollback_said and audio_mod.offset_for(odd_book, "Follow up  2") == 5.0
              and {k: v for k, v in files(odd / "Juno").items() if not k.endswith("/offset.json")}
                  == {k: v for k, v in files_before.items() if not k.endswith("/offset.json")}
              and not list(sheet_dir_odd.glob(".offset.json.*.tmp"))
              and json.dumps(rounds_mod.load_progress(odd_book).get("imports")) == imports_before, rollback_said)
        audio_mod.put_offset_bytes(sheet_dir_odd, rollback_original)
        # the same attach with an offset file that will not read: it is left exactly as it was
        offset_json = sheet_dir_odd / "offset.json"
        raw_offset = offset_json.read_bytes()
        try:
            with unreadable_offset():
                route(file=str(tiny), offset="4", replace=True)
        except Exception:                               # noqa: BLE001
            pass
        check("497: a failed attach leaves an offset file that would not read exactly as it was", offset_json.read_bytes() == raw_offset,
              offset_json.read_bytes())
        # and the same where the file only cannot be written (Windows), the held recording back where the player finds it
        try:
            with readonly_offset():
                route(file=str(tiny), offset="4", replace=True)
        except Exception:                               # noqa: BLE001
            pass
        check("497: a failed attach whose offset file cannot be written leaves the offset as it was and the held recording the one "
              "the player finds, Big old.mp3 not the only recording in the sheet's folder", offset_json.read_bytes() == raw_offset
              and audio_mod.for_sheet(odd_book, "Follow up  2") is not None
              and audio_mod.for_sheet(odd_book, "Follow up  2").name != "Big old.mp3", audio_mod.for_sheet(odd_book, "Follow up  2"))
        big.unlink()
        for token in (["x"], "abc", 7, {"recording": 1}, {"recording": "A.m4a", "held": None, "kept": None, "id": "i", "stat": ["1"],
                                                          "offset_after": "!!", "offset_was": None}):
            try:
                route(op="undo", undo=token)
                bad = ""
            except WorkbookError as exc:
                bad = str(exc)
            except Exception as exc:                    # noqa: BLE001
                bad = "RAISED " + type(exc).__name__
            if "has changed since" not in bad:
                break
        check("497: a malformed Undo token of any shape is refused in the one plain line, never an error", "has changed since" in bad, bad)
        # idg-ffe6: the dry run says before Replace what Replace would refuse (another file in the sheet's folder plays first), and
        # an Undo token whose id is no uuid's hex, or whose aside folder is already there, is the one plain line
        big2 = sheet_dir_odd / "Big old.mp3"
        big2.write_bytes(b"ID3 " + b"x" * 400)
        try:
            route(file=str(tiny), offset="4", replace=True, dry_run=True)
            dry_said = ""
        except WorkbookError as exc:
            dry_said = str(exc)
        check("497: the dry run refuses a Replace whose copy would not be the recording the player finds, naming that file, the "
              "same line the Replace gives", "Big old.mp3" in dry_said and dry_said == wins_said, dry_said)
        big2.unlink()
        fits = route(file=str(tiny), offset="4", replace=True, dry_run=True)
        check("497: and the dry run of one that would be the recording answers as before", fits.get("dry_run") is True
              and fits.get("attached") is False and fits["recording"].endswith(".m4a"), fits)

        def gone(self, other_file):
            raise FileNotFoundError(2, "No such file", str(self))
        try:
            with mock.patch.object(Path, "samefile", gone):
                vanished = route(file=str(tiny), offset="4", replace=True, dry_run=True)
        except WorkbookError as exc:
            vanished = {"line": str(exc)}
        except Exception as exc:                        # noqa: BLE001
            vanished = {"error": repr(exc)}
        check("497: a held recording that goes while the dry run looks (iCloud taking it away) is answered, in the dry run's answer or "
              "the app's own line, never a raw error", "error" not in vanished and ("line" in vanished or vanished.get("dry_run") is True),
              vanished)
        # the dry run says what the attach would on a read-only offset file (a copy from a read-only volume or an archive leaves
        # one): run both on the same file and they must agree, on whatever platform this runs. On Mac and Linux both go
        # through (`os.replace` asks only the folder), on Windows both refuse in the one line; then Windows forced here
        offset_file = sheet_dir_odd / "offset.json"
        import stat as stat_mod

        def dry_and_real():
            state = (files(odd / "Juno"), json.dumps(rounds_mod.load_progress(odd_book).get("imports")), offset_file.read_bytes())
            offset_file.chmod(stat_mod.S_IREAD)
            try:
                out = []
                for dry in (True, False):
                    try:
                        got = route(file=str(tiny), offset="4", replace=True, dry_run=dry)
                        out.append("ok" if got.get("attached") is not dry else repr(got))
                    except WorkbookError as exc:
                        out.append(str(exc))
                    except Exception as exc:            # noqa: BLE001
                        out.append("RAISED " + repr(exc))
                    if not dry and out[-1] == "ok":
                        route(op="undo", undo=got["undo"])
            finally:
                offset_file.chmod(stat_mod.S_IREAD | stat_mod.S_IWRITE)
            return out, state == (files(odd / "Juno"), json.dumps(rounds_mod.load_progress(odd_book).get("imports")),
                                  offset_file.read_bytes())
        ro_here, ro_here_same = dry_and_real()
        check("497: on a read-only offset file the dry run and the attach agree on this platform, both through or both refused in "
              "the app's own line, and the sheet is as it was after (the Undo taking back one that went through)",
              ro_here[0] == ro_here[1] and (ro_here[0] == "ok" or "could not be saved" in ro_here[0]) and ro_here_same, ro_here)
        with mock.patch.object(audio_mod, "REPLACE_NEEDS_WRITABLE_TARGET", True):
            ro_win, ro_win_same = dry_and_real()
        check("497: and with Windows forced (a read-only file cannot be put over) both refuse in the same line, nothing changed",
              ro_win[0] == ro_win[1] and "could not be saved" in ro_win[0] and ro_win_same, ro_win)
        # a temporary offset file is not left behind by a write that fails
        scratch_off = odd / "Juno" / "offset-scratch"
        scratch_off.mkdir()
        try:
            with mock.patch.object(os, "replace", side_effect=PermissionError(13, "Permission denied")):
                audio_mod.write_offset(scratch_off, 3.0)
            tmp_said = ""
        except PermissionError:
            tmp_said = "raised"
        check("497: a write of the offset that fails leaves no temporary file in the folder and says so by raising",
              tmp_said == "raised" and not list(scratch_off.iterdir()), [tmp_said, [q.name for q in scratch_off.iterdir()]])
        stale = scratch_off / ".offset.json.tmp"
        stale.write_bytes(b"stale, leave alone")
        stale.chmod(stat_mod.S_IREAD)
        try:
            with mock.patch.object(audio_mod, "REPLACE_NEEDS_WRITABLE_TARGET", True):
                audio_mod.write_offset(scratch_off, 3.0)
            check("497: an abandoned temporary file is not touched by a new offset write",
                  stale.read_bytes() == b"stale, leave alone" and audio_mod.offset_in(scratch_off) == 3.0
                  and sorted(q.name for q in scratch_off.iterdir()) == [".offset.json.tmp", "offset.json"])
        finally:
            stale.chmod(stat_mod.S_IREAD | stat_mod.S_IWRITE)
            stale.unlink()
            (scratch_off / "offset.json").unlink(missing_ok=True)
        scratch_off.rmdir()
        base_attach = route(file=str(other), offset="3", replace=True)
        state_attach = (files(odd / "Juno"), json.dumps(rounds_mod.load_progress(odd_book).get("imports")),
                        (sheet_dir_odd / "offset.json").read_bytes())
        shapes = {}
        for shape, bad_id in (("slash", "../" + base_attach["undo"]["id"]), ("dots", ".." ), ("empty", ""), ("not hex", "zz" * 16)):
            try:
                route(op="undo", undo=dict(base_attach["undo"], id=bad_id))
                shapes[shape] = ""
            except WorkbookError as exc:
                shapes[shape] = str(exc)
            except Exception as exc:                    # noqa: BLE001
                shapes[shape] = "RAISED " + type(exc).__name__
        left = sheet_dir_odd / f".undo-{base_attach['undo']['id'][:8]}"
        left.mkdir()
        try:
            route(op="undo", undo=base_attach["undo"])
            left_said = ""
        except WorkbookError as exc:
            left_said = str(exc)
        except Exception as exc:                        # noqa: BLE001
            left_said = "RAISED " + type(exc).__name__
        kept_folder = left.is_dir()
        left.rmdir()
        check("497: an Undo token with an id that is no uuid's hex (a slash, dots, nothing) or whose aside folder was left by an "
              "Undo that was interrupted is refused in the one plain line, nothing moves, and the folder left there stays",
              all("has changed since" in v for v in shapes.values()) and "has changed since" in left_said and kept_folder
              and (files(odd / "Juno"), json.dumps(rounds_mod.load_progress(odd_book).get("imports")),
                   (sheet_dir_odd / "offset.json").read_bytes()) == state_attach, [shapes, left_said])
        route(op="undo", undo=base_attach["undo"])
        # an Undo that cannot finish leaves everything as it was: the Trash refusing it
        last = route(file=str(other), offset="7", replace=True)
        before_undo = (files(odd / "Juno"), json.dumps(rounds_mod.load_progress(odd_book).get("imports")),
                       (sheet_dir_odd / "offset.json").read_bytes())
        # idg-41x7: only a folder already there is "changed since"; any other trouble making the aside folder is its own plain line
        real_mkdir = Path.mkdir
        def mkdir_refused(self, *a, **k):
            if self.name.startswith(".undo-"):
                raise PermissionError(13, "Permission denied")
            return real_mkdir(self, *a, **k)
        Path.mkdir = mkdir_refused
        try:
            route(op="undo", undo=last["undo"])
            mk_said = ""
        except WorkbookError as exc:
            mk_said = str(exc)
        except Exception as exc:                        # noqa: BLE001
            mk_said = "RAISED " + type(exc).__name__
        finally:
            Path.mkdir = real_mkdir
        check("497: an Undo whose aside folder cannot be made (not because one is there) says so in its own plain line, never that "
              "the sheet has changed, and nothing moves",
              mk_said and "has changed since" not in mk_said and "recording of" in mk_said and "could not be set aside" in mk_said and not mk_said.startswith("RAISED")
              and (files(odd / "Juno"), json.dumps(rounds_mod.load_progress(odd_book).get("imports")),
                   (sheet_dir_odd / "offset.json").read_bytes()) == before_undo, mk_said)
        real_trash = trash_mod.TRASH
        def refuses(_path):
            raise OSError("no")
        trash_mod.TRASH = refuses
        try:
            route(op="undo", undo=last["undo"])
            half_said = ""
        except Exception as exc:                        # noqa: BLE001
            half_said = str(exc)
        finally:
            trash_mod.TRASH = real_trash
        after_undo = (files(odd / "Juno"), json.dumps(rounds_mod.load_progress(odd_book).get("imports")),
                      (sheet_dir_odd / "offset.json").read_bytes())
        check("497: an Undo the Trash refuses leaves the files, the offset and History exactly as they were, and says so in a line",
              half_said and after_undo == before_undo and not list(sheet_dir_odd.glob(".undo-*")), half_said)
        route(op="undo", undo=last["undo"])
        # a failing step after the copy: the rollback takes the copy away, removes no folder (the error is the step's own)
        fresh = base / "Fresh"
        make_project(fresh, server_mod, ("Juno",))
        server_mod.ROOT_OVERRIDE = fresh
        fresh_book = fresh / "Juno" / "Juno - EN & ES.xlsx"
        fresh_file = fresh / "Juno" / "Fresh.m4a"
        fresh_file.write_bytes(b"\x00\x00\x00\x18ftypM4A fresh")
        real_save = rounds_mod.save_progress
        def boom(*a, **k):
            raise RuntimeError("boom")
        rounds_mod.save_progress = boom
        try:
            routes.api_audio_attach({"path": rel(fresh_book), "sheet": "Initial", "file": str(fresh_file), "offset": "1"})
            boom_said = ""
        except Exception as exc:                        # noqa: BLE001
            boom_said = f"{type(exc).__name__}: {exc}"
        finally:
            rounds_mod.save_progress = real_save
        check("497: a failure after the copy rolls back with the step's own error, the copy gone and no recording left",
              boom_said == "RuntimeError: boom" and audio_mod.for_sheet(fresh_book, "Initial") is None, boom_said)
        # idg-41x7: the dry run of a Replace says what the real one says when another file already has the copy's name (the held
        # one is moved out first and does not count), and a recording gone between the listing and the look is skipped
        clash = base / "Clash"
        make_project(clash, server_mod, ("Juno",))
        server_mod.ROOT_OVERRIDE = clash
        clash_book = clash / "Juno" / "Juno - EN & ES.xlsx"
        clash_dir = audio_mod.source_folder(clash_book, "Initial")
        clash_dir.mkdir(parents=True, exist_ok=True)
        (clash_dir / "held.m4a").write_bytes(b"\x00\x00\x00\x18ftypM4A" + b"x" * 500)
        clash_new = clash / "Juno" / "New.m4a"
        clash_new.write_bytes(b"\x00\x00\x00\x18ftypM4A.")
        call = lambda **kw: routes.api_audio_attach(dict({"path": rel(clash_book), "sheet": "Initial", "file": str(clash_new),
                                                          "offset": "1", "replace": True}, **kw))
        clear = call(dry_run=True)
        check("497: the dry run of a Replace with no other file of the copy's name answers as before",
              clear.get("dry_run") is True and clear["replaces"] == "held.m4a", clear)
        # A locked target may fail samefile before either file can be inspected. Refuse the preview plainly.
        state = files(clash / "Juno")
        with mock.patch.object(Path, "samefile", side_effect=PermissionError(13, "Permission denied")):
            try:
                call(dry_run=True)
                locked_said = ""
            except WorkbookError as exc:
                locked_said = str(exc)
            except Exception as exc:                    # noqa: BLE001
                locked_said = "RAISED " + repr(exc)
        check("497: the dry run of a Replace whose files cannot be checked is refused in one plain line, nothing changed",
              "could not be checked" in locked_said and "Nothing was changed" in locked_said
              and files(clash / "Juno") == state, locked_said)

        blocker = clash_dir / clear["recording"]
        blocker.write_bytes(b"\x00\x00\x00\x18ftypM4A!")
        audio_mod.write_offset(clash_dir, 0.0)
        readonly = clash_dir / "offset.json"
        state = files(clash / "Juno")
        readonly.chmod(stat_mod.S_IREAD)
        try:
            said = {}
            with mock.patch.object(audio_mod, "REPLACE_NEEDS_WRITABLE_TARGET", True):
                for kind, kw in (("dry", {"dry_run": True}), ("real", {})):
                    try:
                        call(**kw)
                        said[kind] = ""
                    except WorkbookError as exc:
                        said[kind] = str(exc)
            check("497: with Windows forced and a read-only offset, a conflicting recording still takes precedence in both calls",
                  "another " in said["dry"] and said["dry"] == said["real"] and files(clash / "Juno") == state, said)
        finally:
            readonly.chmod(stat_mod.S_IREAD | stat_mod.S_IWRITE)
            readonly.unlink()
            blocker.unlink()
        for how, blocker_name in (("the same name", clear["recording"]), ("the name in other letters", clear["recording"].swapcase())):
            blocker = clash_dir / blocker_name
            blocker.write_bytes(b"\x00\x00\x00\x18ftypM4A!")
            said = {}
            for kind, kw in (("dry", {"dry_run": True}), ("real", {})):
                try:
                    call(**kw)
                    said[kind] = ""
                except WorkbookError as exc:
                    said[kind] = str(exc)
            names_left = sorted(f.name for f in clash_dir.iterdir())
            blocker.unlink()
            if how == "the same name":
                check("497: the dry run of a Replace refuses when another file has the same name, in the line the Replace gives, and "
                      "the held recording stays",
                      "another " in said["dry"] and said["dry"] == said["real"] and "held.m4a" in names_left, [said, names_left])
            else:
                # whatever the disk says of letter case (a Mac's same file, a case-sensitive disk's other one), the dry run and the
                # real Replace agree, in the line too
                check("497: the dry run of a Replace and the real one agree when a file has the name in other letters, whatever the disk",
                      said["dry"] == said["real"] and (said["dry"] == "" or "another " in said["dry"]), [said, names_left])
        # a recording that goes between the listing and the look is skipped, not an error
        gone_dir = base / "Gone"
        gone_dir.mkdir()
        (gone_dir / "a.m4a").write_bytes(b"\x00\x00\x00\x18ftypM4A a")
        (gone_dir / "b.m4a").write_bytes(b"\x00\x00\x00\x18ftypM4A bb")
        real_stat, real_is_file = Path.stat, Path.is_file
        def stat_gone(self, *a, **k):
            if self.name == "a.m4a":
                raise FileNotFoundError(2, "gone", str(self))
            return real_stat(self, *a, **k)
        Path.stat, Path.is_file = stat_gone, (lambda self, *a, **k: True if self.name == "a.m4a" else real_is_file(self, *a, **k))
        try:
            listed = audio_mod._recordings(gone_dir)
            chosen = audio_mod.choose(gone_dir, "Initial")
        except Exception as exc:                        # noqa: BLE001
            listed, chosen = "RAISED " + repr(exc), None
        finally:
            Path.stat, Path.is_file = real_stat, real_is_file
        check("497: a recording that is gone between the listing and the look is skipped, the others still listed",
              isinstance(listed, list) and [n for n, _ in listed] == ["b.m4a"] and chosen is not None and chosen.name == "b.m4a", [listed, chosen])
        # idg-b8xh: every writer of offset.json asks the one test the attach's write asks, so on Windows a read-only offset file
        # is said in one plain line, by the screen and by an agent alike, with nothing changed; and an Undo's put-backs each stand alone
        offw = base / "Offw"
        make_project(offw, server_mod, ("Juno",))
        server_mod.ROOT_OVERRIDE = offw
        offw_book = offw / "Juno" / "Juno - EN & ES.xlsx"
        offw_dir = audio_mod.source_folder(offw_book, "Initial")
        offw_dir.mkdir(parents=True, exist_ok=True)
        (offw_dir / "held.m4a").write_bytes(b"\x00\x00\x00\x18ftypM4A" + b"h" * 300)
        offw_side = offw_dir / "offset.json"
        audio_mod.write_offset(offw_dir, 1.0)
        offw_new = offw / "Juno" / "Fresh.m4a"
        offw_new.write_bytes(b"\x00\x00\x00\x18ftypM4A.")
        offw_ask = lambda **kw: routes.api_audio_offset(dict({"path": rel(offw_book), "sheet": "Initial"}, **kw))
        offw_route = lambda **kw: routes.api_audio_attach(dict({"path": rel(offw_book), "sheet": "Initial"}, **kw))
        forced = mock.patch.object(audio_mod, "REPLACE_NEEDS_WRITABLE_TARGET", True)

        @contextlib.contextmanager
        def read_only(target):
            target.chmod(stat_mod.S_IREAD)
            try:
                yield
            finally:
                if target.exists():
                    target.chmod(stat_mod.S_IREAD | stat_mod.S_IWRITE)

        def said_of(call):
            try:
                return "ok:" + json.dumps(call(), default=str)[:120]
            except WorkbookError as exc:
                return str(exc)
            except Exception as exc:                    # noqa: BLE001
                return "RAISED " + repr(exc)

        def offw_state():
            return (files(offw / "Juno"), json.dumps(rounds_mod.load_progress(offw_book).get("imports")),
                    [q.name for q in offw_dir.iterdir()])

        # the offset card's write (the screen's route and an agent's `audio offset`, one function)
        with mock.patch.object(routes, "case_label", wraps=routes.case_label) as lookup:
            dry_offset = offw_ask(offset=2, dry_run=True)
            real_offset = offw_ask(offset=2)
            no_label = not lookup.called
        check("497: successful offset writes and dry runs need no case label", no_label
              and dry_offset["changed"] and real_offset["changed"])
        audio_mod.write_offset(offw_dir, 1.0)
        was_state = offw_state()
        with forced, read_only(offw_side):
            screen_said = {"real": said_of(lambda: offw_ask(offset=3)), "dry": said_of(lambda: offw_ask(offset=3, dry_run=True))}
            agent_said = {"real": said_of(lambda: routes.set_audio_offset(offw_book, "Initial", 3)),
                          "dry": said_of(lambda: routes.set_audio_offset(offw_book, "Initial", 3, dry_run=True))}
            same_said = said_of(lambda: offw_ask(offset=1))
        check("497: with Windows forced, a new offset over a read-only offset file is refused in the one plain line, by the screen's "
              "route and an agent's call, the real write and the dry run alike, and nothing changes",
              all("could not be saved" in v for v in [*screen_said.values(), *agent_said.values()])
              and screen_said == agent_said and offw_state() == was_state, [screen_said, agent_said])
        check("497: and an offset the same as the one held is no write, so it is not refused", same_said.startswith("ok:"), same_said)
        with forced:
            writable = said_of(lambda: offw_ask(offset=2))
        check("497: with Windows forced, a writable offset file is written as ever", writable.startswith("ok:")
              and audio_mod.offset_in(offw_dir) == 2.0, writable)
        # Mac and Linux, nothing forced: a read-only file is put over (the replace asks only the folder), Windows refuses
        with read_only(offw_side):
            here = said_of(lambda: offw_ask(offset=3))
        check("497: with nothing forced, a read-only offset file is put over on Mac and Linux and refused only on Windows",
              (here.startswith("ok:") and audio_mod.offset_in(offw_dir) == 3.0) if os.name != "nt"
              else ("could not be saved" in here and audio_mod.offset_in(offw_dir) == 2.0), here)
        audio_mod.write_offset(offw_dir, 1.0)
        # the card's Undo of an offset: the file made read-only after, the Undo refused in the same line, kept, and run once it is writable
        changed = offw_ask(offset=5)
        with read_only(offw_side):
            undo_dry = said_of(lambda: offw_ask(undo=changed["undo"], dry_run=True))
            undo_real = said_of(lambda: offw_ask(undo=changed["undo"]))
            held_5 = audio_mod.offset_in(offw_dir)
        undone = said_of(lambda: offw_ask(undo=changed["undo"]))
        check("497: an Undo of an offset over a read-only offset file is refused in the one plain line, dry run and real, the offset "
              "kept and the Undo kept for when the file can be written",
              "could not be saved" in undo_dry and "could not be saved" in undo_real and held_5 == 5.0
              and undone.startswith("ok:") and audio_mod.offset_in(offw_dir) == 1.0, [undo_dry, undo_real, held_5, undone])

        # Windows refuses the card's offset Undo before trying an in-place write or removal, even when forced on the Mac.
        for had_offset in (True, False):
            if not had_offset:
                offw_side.unlink()
            changed = offw_ask(offset=5)
            before = offw_state()
            with forced, read_only(offw_side), mock.patch.object(routes.locks, "write_over", wraps=routes.locks.write_over) as writer, \
                    mock.patch.object(Path, "unlink", autospec=True, side_effect=Path.unlink) as unlinker:
                undo_dry = said_of(lambda: offw_ask(undo=changed["undo"], dry_run=True))
                undo_real = said_of(lambda: offw_ask(undo=changed["undo"]))
                touched = writer.called or any(c.args[0] == offw_side for c in unlinker.call_args_list)
            check("497: Windows offset Undo with previous file " + str(had_offset) + " refuses before writing or deleting, and both "
                  "calls agree without losing the Undo",
                  "could not be saved" in undo_dry and undo_dry == undo_real and not touched and offw_state() == before
                  and said_of(lambda: offw_ask(undo=changed["undo"])).startswith("ok:"), [undo_dry, undo_real, touched])
        audio_mod.write_offset(offw_dir, 1.0)

        # the Undo of an attach (`unattach_audio`) over a read-only offset file: refused before anything moves, in a line of its own
        offw_side.unlink()
        att = offw_route(file=str(offw_new), offset="2", replace=True)
        att_state = offw_state()
        with forced, read_only(offw_side):
            win_undo = said_of(lambda: offw_route(op="undo", undo=att["undo"]))
            win_state = offw_state()
        check("497: with Windows forced, the Undo of an attach over a read-only offset file is refused in one plain line before "
              "anything moves, the copy, the Archive, the offset and History as they were",
              "could not be put back" in win_undo and "Undo changed nothing" in win_undo and win_state == att_state, win_undo)
        if not offw_side.exists():
            # (the Undo went through, as it did on the old code: the attach again, so the next checks still run)
            att = offw_route(file=str(offw_new), offset="2", replace=True)
            att_state = offw_state()
        with read_only(offw_side):
            here_undo = said_of(lambda: offw_route(op="undo", undo=att["undo"]))
        check("497: and with nothing forced the Undo goes through on Mac and Linux, where taking away a file asks only the folder",
              (here_undo.startswith("ok:") and offw_state() != att_state) if os.name != "nt" else "could not be put back" in here_undo,
              here_undo)
        if not here_undo.startswith("ok:"):
            routes.api_audio_attach({"path": rel(offw_book), "sheet": "Initial", "op": "undo", "undo": att["undo"]})

        # each put-back of a failed Undo stands on its own: the Trash refusing, the offset's put-back failing, the rest still done
        def trash_fails_with(patches):
            att2 = offw_route(file=str(offw_new), offset="2", replace=True)
            before = offw_state()
            names_before = sorted(files(offw / "Juno"))
            real_trash = trash_mod.TRASH

            def refuses(_path):
                raise OSError("no")
            trash_mod.TRASH = refuses
            try:
                with contextlib.ExitStack() as stack:
                    for p in patches:
                        stack.enter_context(p)
                    out = said_of(lambda: offw_route(op="undo", undo=att2["undo"]))
            finally:
                trash_mod.TRASH = real_trash
            return att2, before, names_before, out

        real_write_bytes = Path.write_bytes

        def offset_path(p):
            return p.name == "offset.json" or (p.name.startswith(".offset.json.") and p.name.endswith(".tmp"))

        def write_bytes_failing(self, data):
            if offset_path(self):
                raise PermissionError(13, "Permission denied", str(self))
            return real_write_bytes(self, data)
        att2, before, names_before, out = trash_fails_with([mock.patch.object(Path, "write_bytes", write_bytes_failing)])
        left_names = sorted(files(offw / "Juno"))
        folders_left = sorted(q.name for q in offw_dir.iterdir() if q.is_dir())
        check("497: an Undo that fails at the Trash with the offset's put-back failing still puts the copy and the earlier recording "
              "back and says which file is left, never nothing",
              "offset.json" in out and "put back exactly" in out and not folders_left
              and "changed nothing" not in out and "nothing was" not in out
              and [n for n in names_before if not n.endswith("offset.json")] == [n for n in left_names if not n.endswith("offset.json")],
              [out, folders_left, names_before, left_names])
        # the History's put-back failing does not stop the others either
        real_save_progress, calls = rounds_mod.save_progress, []

        def save_second_fails(book, data):
            calls.append(1)
            if len(calls) == 2:
                raise OSError("no")
            return real_save_progress(book, data)
        offw_side.unlink(missing_ok=True)
        att3 = offw_route(file=str(offw_new), offset="2", replace=True)
        names_before3 = sorted(files(offw / "Juno"))
        real_trash = trash_mod.TRASH
        trash_mod.TRASH = lambda _p: (_ for _ in ()).throw(OSError("no"))
        try:
            with mock.patch.object(rounds_mod, "save_progress", save_second_fails):
                out3 = said_of(lambda: offw_route(op="undo", undo=att3["undo"]))
        finally:
            trash_mod.TRASH = real_trash
        check("497: an Undo whose History put-back fails says so, and the copy and the earlier recording are still back",
              "History could not be put back" in out3 and sorted(files(offw / "Juno")) == names_before3
              and not [q for q in offw_dir.iterdir() if q.is_dir()], [out3, names_before3])
        # review of idg-b8xh: the copy is never moved back over the earlier recording when that one could not go back to the Archive
        def same_name_pair(tag):
            proj = base / tag
            make_project(proj, server_mod, ("Juno",))
            server_mod.ROOT_OVERRIDE = proj
            book = proj / "Juno" / "Juno - EN & ES.xlsx"
            sdir = audio_mod.source_folder(book, "Initial")
            sdir.mkdir(parents=True, exist_ok=True)
            one, two = proj / "Juno" / "One.m4a", proj / "Juno" / "Two.m4a"
            one.write_bytes(b"\x00\x00\x00\x18ftypM4A first copy")
            two.write_bytes(b"\x00\x00\x00\x18ftypM4A second copy longer")
            ask = lambda **kw: routes.api_audio_attach(dict({"path": rel(book), "sheet": "Initial"}, **kw))
            ask(file=str(one), offset="1")
            second = ask(file=str(two), offset="2", replace=True)
            return proj, sdir, ask, second

        real_move = shutil.move

        def move_not_to_archive(src, dst, *a, **k):
            if Path(dst).parent.name == "_Archive":
                raise PermissionError(13, "Permission denied", str(dst))
            return real_move(src, dst, *a, **k)

        def everything_bytes(proj):
            return [q.read_bytes() for q in sorted((proj / "Juno").rglob("*.m4a"))]
        proj_a, dir_a, ask_a, second_a = same_name_pair("OffwA")
        real_trash = trash_mod.TRASH
        trash_mod.TRASH = lambda _p: (_ for _ in ()).throw(OSError("no"))
        try:
            with mock.patch.object(shutil, "move", move_not_to_archive):
                out_a = said_of(lambda: ask_a(op="undo", undo=second_a["undo"]))
        finally:
            trash_mod.TRASH = real_trash
        held_bytes = b"\x00\x00\x00\x18ftypM4A first copy"
        check("497: an Undo that fails at the Trash while the earlier recording cannot go back to the Archive never puts the copy "
              "over it (the same name): both stay, and the line says where each was left",
              held_bytes in everything_bytes(proj_a) and b"\x00\x00\x00\x18ftypM4A second copy longer" in everything_bytes(proj_a)
              and "could not be moved back" in out_a and "hidden folder .undo-" in out_a and "changed nothing" not in out_a, [out_a, [q.name for q in (proj_a / "Juno").rglob("*.m4a")]])
        # the Undo's own reason stays in front of what was left
        proj_b, dir_b, ask_b, second_b = same_name_pair("OffwB")
        with mock.patch.object(shutil, "move", move_not_to_archive), mock.patch.object(Path, "write_bytes", write_bytes_failing):
            out_b = said_of(lambda: ask_b(op="undo", undo=second_b["undo"]))
        check("497: and the Undo's own reason is kept in the line, in front of what was left, never saying Undo changed nothing",
              out_b.startswith("The offset beside") and "stopped part way" in out_b and "changed nothing" not in out_b
              and "could not be moved back" in out_b and held_bytes in everything_bytes(proj_b), out_b)
        # a read-only offset file that the Undo would have to write over is refused before anything moves, on every platform
        proj_c, dir_c, ask_c, second_c = same_name_pair("OffwC")
        moves = []

        def counting_move(src, dst, *a, **k):
            moves.append(dst)
            return real_move(src, dst, *a, **k)
        with read_only(dir_c / "offset.json"), mock.patch.object(shutil, "move", counting_move):
            out_c = said_of(lambda: ask_c(op="undo", undo=second_c["undo"]))
            offset_c = audio_mod.offset_in(dir_c)
        # round 3: the offset is put in place through a temporary file, which Mac and Linux put over a read-only file as the
        # attach's own write does (the replace asks only the folder), so only Windows refuses, before any file moves
        check("497: an Undo that writes the earlier offset over a read-only offset file goes through on Mac and Linux, as the "
              "attach's write does, and is refused on Windows before any file moves",
              (out_c.startswith("ok:") and offset_c == 1.0) if os.name != "nt" else ("could not be put back" in out_c and not moves),
              [out_c, offset_c, moves])
        proj_d, dir_d, ask_d, second_d = same_name_pair("OffwD")
        moves.clear()
        state_d = files(proj_d / "Juno")
        with forced, read_only(dir_d / "offset.json"), mock.patch.object(shutil, "move", counting_move):
            out_d = said_of(lambda: ask_d(op="undo", undo=second_d["undo"]))
        check("497: and with Windows forced that Undo is refused in its line before any file moves, nothing changed",
              "could not be put back" in out_d and "Undo changed nothing" in out_d and not moves and files(proj_d / "Juno") == state_d,
              [out_d, moves])
        # round 3: an offset write that fails part way (a full disk) leaves the attach's offset file whole, so "Undo changed
        # nothing" is true: on round 2 the file was opened over and left cut short
        proj_e, dir_e, ask_e, second_e = same_name_pair("OffwE")
        offset_e = (dir_e / "offset.json").read_bytes()
        state_e = files(proj_e / "Juno")

        def write_bytes_part_way(self, data):
            if offset_path(self):
                with open(self, "wb") as fh:
                    fh.write(data[:3])
                raise OSError(28, "No space left on device", str(self))
            return real_write_bytes(self, data)
        with mock.patch.object(Path, "write_bytes", write_bytes_part_way):
            out_e = said_of(lambda: ask_e(op="undo", undo=second_e["undo"]))
        check("497: an Undo whose offset write fails part way leaves the offset file whole and no temporary file, so its line "
              "that Undo changed nothing is true",
              "Undo changed nothing" in out_e and (dir_e / "offset.json").read_bytes() == offset_e
              and not list(dir_e.glob(".offset.json.*.tmp")) and files(proj_e / "Juno") == state_e,
              [out_e, (dir_e / "offset.json").read_bytes(), offset_e])
        # round 3: the Trash refusing, everything put back, is said as the Undo's own line, never the Trash's line of an export
        proj_f, dir_f, ask_f, second_f = same_name_pair("OffwF")
        state_f = files(proj_f / "Juno")
        real_trash = trash_mod.TRASH
        trash_mod.TRASH = lambda _p: (_ for _ in ()).throw(OSError("no"))
        try:
            out_f = said_of(lambda: ask_f(op="undo", undo=second_f["undo"]))
        finally:
            trash_mod.TRASH = real_trash
        check("497: an Undo the Trash refuses, everything put back, says so in its own line that Undo changed nothing",
              "could not be moved to the" in out_f and "Undo changed nothing" in out_f and "exported" not in out_f
              and files(proj_f / "Juno") == state_f, [out_f])
        # round 3: the Trash taking the copy and then answering with an error: the line says where to look, never nothing changed
        proj_g, dir_g, ask_g, second_g = same_name_pair("OffwG")
        caught = base / "OffwG-trash"
        caught.mkdir()

        def takes_then_fails(target):
            shutil.move(str(target), str(caught / Path(target).name))
            raise OSError("no")
        trash_mod.TRASH = takes_then_fails
        try:
            out_g = ask_g(op="undo", undo=second_g["undo"])
        finally:
            trash_mod.TRASH = real_trash
        book_g = proj_g / "Juno" / "Juno - EN & ES.xlsx"
        imports_g = rounds_mod.load_progress(book_g).get("imports") or []
        old_g = audio_mod.for_sheet(book_g, "Initial")
        check("497: an Undo whose Trash took the copy and then failed keeps the earlier recording, its offset and History "
              "restored, returns success with a warning and tells the person where to look for the copy",
              out_g.get("undone") is True and "reported an error" in out_g.get("warning", "")
              and "Look for that copy" in out_g.get("warning", "") and "changed nothing" not in out_g.get("warning", "")
              and "exported" not in out_g.get("warning", "") and "no longer in the sheet's Source folder" not in out_g.get("warning", "")
              and old_g is not None and old_g.read_bytes() == held_bytes
              and audio_mod.offset_in(dir_g) == 1.0 and len(imports_g) == 1
              and imports_g[0].get("id") != second_g["undo"]["id"]
              and not list(dir_g.glob(".undo-*"))
              and not server_mod.abs_path(second_g["undo"]["kept"]).exists()
              and [q.name for q in caught.iterdir()] == [Path(second_g["undo"]["recording"]).name]
              and (caught / second_g["undo"]["recording"]).read_bytes() == b"\x00\x00\x00\x18ftypM4A second copy longer",
              [out_g, imports_g, [q.name for q in caught.iterdir()]])
        # A failed copy-and-unlink move of the earlier recording can leave it at both names. Keep both files,
        # even if the Source one is incomplete, and leave the replacement in the hidden aside rather than overwrite it.
        for direction in ("forward", "back"):
            proj, target, ask, second = same_name_pair("OffwPartial" + direction)
            book = proj / "Juno" / "Juno - EN & ES.xlsx"
            history = rounds_mod.load_progress(book)
            kept = server_mod.abs_path(second["undo"]["kept"])
            old = target / second["undo"]["held"]
            hidden = target / (".undo-" + second["undo"]["id"][:8]) / second["undo"]["recording"]

            def move_partly(src, dst, *a, **k):
                if ((direction == "forward" and Path(src) == kept)
                        or (direction == "back" and Path(dst) == kept)):
                    # simulate a copy followed by a failed unlink, and keep exact distinguishable bytes at both names
                    shutil.copy2(src, dst)
                    raise OSError("source unlink refused")
                return real_move(src, dst, *a, **k)

            def refuse_trash(_):
                if direction == "forward":
                    raise AssertionError("Trash should not be reached")
                raise OSError("no")

            with mock.patch.object(shutil, "move", move_partly), mock.patch.object(trash_mod, "TRASH", refuse_trash):
                out_partial = said_of(lambda: ask(op="undo", undo=second["undo"]))
            check("497: an Undo whose earlier recording's " + direction + " move leaves both names keeps both and "
                  "the replacement in its hidden aside, reporting each location",
                  "stopped part way" in out_partial and "changed nothing" not in out_partial
                  and "Source folder" in out_partial and "_Archive folder" in out_partial and kept.name in out_partial
                  and hidden.parent.name in out_partial and "hidden folder" in out_partial
                  and old.read_bytes() == kept.read_bytes() == held_bytes
                  and hidden.read_bytes() == b"\x00\x00\x00\x18ftypM4A second copy longer"
                  and audio_mod.offset_in(target) == 2.0 and rounds_mod.load_progress(book) == history, out_partial)
        # The other failures before Trash have plain Undo refusals and restore the exact original files.
        for stage in ("aside", "old", "progress"):
            proj, target, ask, second = same_name_pair("OffwFailure" + stage)
            state = files(proj / "Juno")
            book = proj / "Juno" / "Juno - EN & ES.xlsx"
            history = rounds_mod.load_progress(book)

            def move_fails(src, dst, *a, **k):
                if ((stage == "aside" and Path(dst).parent.name.startswith(".undo-"))
                        or (stage == "old" and Path(src).parent.name == "_Archive")):
                    raise OSError("raw move failure")
                return real_move(src, dst, *a, **k)

            def progress_fails(book, data):
                if stage == "progress":
                    raise OSError("raw History failure")
                return real_save_progress(book, data)

            with mock.patch.object(shutil, "move", move_fails), mock.patch.object(rounds_mod, "save_progress", progress_fails), \
                    mock.patch.object(trash_mod, "TRASH", side_effect=AssertionError("Trash should not be reached")):
                out_failed = said_of(lambda: ask(op="undo", undo=second["undo"]))
            check("497: an Undo whose " + stage + " step fails and rolls back gives a plain refusal, with nothing changed",
                  "Undo changed nothing" in out_failed and "raw" not in out_failed
                  and files(proj / "Juno") == state and rounds_mod.load_progress(book) == history
                  and not list(target.glob(".undo-*")), out_failed)
        # Interrupts remain interrupts, with the rollback outcome attached to the exception.
        proj_i, dir_i, ask_i, second_i = same_name_pair("OffwInterrupt")
        state_i = files(proj_i / "Juno")
        book_i = proj_i / "Juno" / "Juno - EN & ES.xlsx"
        history_i = rounds_mod.load_progress(book_i)
        interrupted = KeyboardInterrupt()
        notes = []
        with mock.patch.object(rounds_mod, "save_progress", side_effect=interrupted), \
                mock.patch.object(trash_mod, "TRASH", side_effect=AssertionError("Trash should not be reached")):
            try:
                ask_i(op="undo", undo=second_i["undo"])
            except KeyboardInterrupt as exc:
                if exc is interrupted:
                    notes = exc.__notes__
        check("497: an interrupted Undo restores the files and preserves the interrupt with its outcome",
              any("Undo changed nothing" in note for note in notes) and files(proj_i / "Juno") == state_i
              and rounds_mod.load_progress(book_i) == history_i and not list(dir_i.glob(".undo-*")), notes)
        proj_j, dir_j, ask_j, second_j = same_name_pair("OffwExit")
        stopped = SystemExit(3)
        notes_j = []
        with mock.patch.object(shutil, "move", move_not_to_archive), \
                mock.patch.object(trash_mod, "TRASH", side_effect=stopped):
            try:
                ask_j(op="undo", undo=second_j["undo"])
            except SystemExit as exc:
                if exc is stopped:
                    notes_j = exc.__notes__
        check("497: a SystemExit with an incomplete rollback preserves the exit and describes the copies left behind",
              any("stopped part way" in note and "hidden folder" in note and "changed nothing" not in note
                  for note in notes_j) and held_bytes in everything_bytes(proj_j)
              and b"\x00\x00\x00\x18ftypM4A second copy longer" in everything_bytes(proj_j), notes_j)
    finally:
        server_mod.ROOT_OVERRIDE = prev_override
    check("497: the page raised no error", not o.get("errors"), o.get("errors"))
