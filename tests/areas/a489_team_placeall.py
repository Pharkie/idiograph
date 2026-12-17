"""Area 489: an incoming Working together version is put in place whole or not at all (placeall, 16 December 2026,
idg-h5f). A read-only audit of 13 December found that `team_sync.place` wrote a version's files one at a time, so an
error part way (a full disk, a file not downloaded from iCloud, a refused replace) left a workbook that did not match
its boards, and the message was marked read and never tried again. Three installs in one process, each its own
settings folder, device file and project, over the loopback stand-in (never the relay): Ada the lead, Bo who works on
the participants, Cy. A write error on the second file of a version that Ada's computer takes leaves every file of that
participant as it was and nothing of it noted as taken, the page says so, the version is tried again at each look and
placed whole once the fault is gone; a fault that never clears holds no other participant's version back, and a
version that has failed for LATER_DAYS is given up. Every fixture is invented."""
from __future__ import annotations

import json
import os
import shutil
import time
import zipfile
from pathlib import Path

from . import support
from .support import check, skip

PEOPLE = ("Wren", "Fern")


def install(scratch: Path, name: str, project: str, people=()) -> dict:
    home = scratch / f"team-489-{name}"
    shutil.rmtree(home, ignore_errors=True)
    root = home / project
    root.mkdir(parents=True)
    (root / "idiograph-project.json").write_text(json.dumps({"name": project}), encoding="utf-8")
    pristine = support.source("demo/pristine")
    for n, who in enumerate(people, 1):
        case = root / f"P{n} - {who}"
        (case / "Working").mkdir(parents=True)
        stem = f"P{n} {who} - EN & ES"
        shutil.copy2(pristine / "Juno - EN & ES.xlsx", case / f"{stem}.xlsx")
        for tail in (".themes.json", ".progress.json"):
            shutil.copy2(pristine / "Working" / f"Juno - EN & ES{tail}", case / "Working" / f"{stem}{tail}")
    if people:
        shutil.copy2(pristine / "idiograph-gets.json", root / "idiograph-gets.json")
    config = home / "config.json"
    config.write_text(json.dumps({"projects": [{"root": str(root)}]}), encoding="utf-8")
    return {"home": home, "root": root, "config": config}


def test_team_placeall(scratch: Path):
    print("\n489. An incoming Working together version is put in place whole or not at all, and tried again when it "
          "could not be (placeall)")
    try:
        import cryptography  # noqa: F401
    except ImportError:
        return skip("489: an incoming version whole or not at all", "no cryptography in this Python")
    import idiograph_routes as routes
    import locks
    import server as server_mod
    import team
    import team_sync
    import transport

    ada = install(scratch, "ada", "Pond walkers", PEOPLE)
    bo = install(scratch, "bo", "Pond walkers, Bo's desk")
    cy = install(scratch, "cy", "Pond walkers, Cy's desk")
    di = install(scratch, "di", "Pond walkers, Di's desk")
    kept = (server_mod.CONFIG_PATH, server_mod.ROOT_OVERRIDE, team.DEVICE_PATH, transport.OVERRIDE, locks.write_over,
            team_sync.LATER_DAYS, locks.replace, transport.Loopback.get_blob)
    real_aside, real_kept = team_sync.keep_aside, team_sync.write_kept
    hub = transport.Hub()
    transport.OVERRIDE = lambda dev, data: transport.Loopback(dev.get("id") or "", hub=hub)
    names = {n: f"P{n} - {who}" for n, who in enumerate(PEOPLE, 1)}
    fault = {"on": False, "folder": "", "writes": [], "tried": 0, "suffix": ".themes.json", "putback": None,
             "replace": False, "protected": 0}
    blobs = {"n": 0}

    def at(who):
        server_mod.CONFIG_PATH = who["config"]
        server_mod.ROOT_OVERRIDE = None
        team.DEVICE_PATH = None

    def call(who, **body):
        at(who)
        return routes.api_team(dict(body, root=str(who["root"])))

    def state(who):
        at(who)
        return team_sync.load_state(who["root"])

    def case_of(who, n):
        return who["root"] / names[n]

    def book(who, n):
        return case_of(who, n) / f"P{n} {PEOPLE[n - 1]} - EN & ES.xlsx"

    def files_of(who, n) -> dict:
        """Every file of a participant, by its path in the folder, with its bytes."""
        folder = case_of(who, n)
        return {str(p.relative_to(folder)): p.read_bytes() for p in sorted(folder.rglob("*")) if p.is_file()
                and "_Archive" not in p.parts}

    def stray(who) -> list:
        return [p.name for p in who["root"].rglob("*") if p.is_file() and (p.name.endswith(".incoming") or p.name.endswith(".tmp"))]

    def edit(who, n, tag, big=False):
        """A change to a participant: marked complete, or reopened when it was, and a note in the workbook's zip, so the
        workbook's bytes differ from the others'."""
        at(who)
        path = case_of(who, n) / "Working" / f"P{n} {PEOPLE[n - 1]} - EN & ES.progress.json"
        done = bool(json.loads(path.read_text(encoding="utf-8")).get("complete"))
        routes.api_complete({"workbook": str(book(who, n)), "op": "reopen" if done else "mark"})
        with zipfile.ZipFile(book(who, n), "a") as z:
            z.writestr(f"docProps/note489-{len(z.namelist())}.txt", tag)
            if big:
                # random bytes, kept as they are, so the version is over what a message holds and goes as a blob
                z.writestr(zipfile.ZipInfo(f"docProps/big489-{len(z.namelist())}.bin"), os.urandom(700 * 1024),
                           compress_type=zipfile.ZIP_STORED)
        time.sleep(1.1)

    def round_(order):
        for who in order:
            call(who, op="send")

    def faulty(target, data, *a, **k):
        """The in-place write, failing for the lead's computer's armed participant: on its `suffix` file, the second
        or third of its version, after the first was written; and, with `putback` set to bytes, on the put-back of
        the progress file to them."""
        fault["writes"].append(Path(target).name)
        if str(target).endswith(".xlsx") and k.get("before_write") is not None:
            fault["protected"] += 1
        # Windows can spell the same temp directory RUNNER~1 or runneradmin.
        # Match the resolved case on the intended computer, never a substring.
        here = Path(target).resolve().is_relative_to((ada["root"] / fault["folder"]).resolve())
        if fault["on"] and here and Path(target).name.endswith(fault["suffix"]):
            fault["tried"] += 1
            raise OSError(28, "No space left on device")
        if fault["putback"] is not None and here and Path(target).name.endswith(".progress.json") \
                and data == fault["putback"]:
            raise OSError(5, "put-back refused")
        return kept[4](target, data, *a, **k)

    def faulty_replace(source, target, *a, **k):
        if fault["replace"] and Path(target).resolve().is_relative_to(di["root"].resolve()) and Path(target).name.endswith(".themes.json"):
            fault["tried"] += 1
            raise OSError(13, "Permission denied")
        return kept[6](source, target, *a, **k)

    def counted(self, *a, **k):
        blobs["n"] += 1
        return kept[7](self, *a, **k)

    def says(who) -> str:
        at(who)
        return str(team_sync.status(who["root"])["held"])

    try:
        call(ada, op="on", name="Ada")
        for who, name in ((bo, "Bo"), (cy, "Cy")):
            made = call(ada, op="invite")
            call(who, op="join", words=made["link"], name=name)
            call(ada, op="admit", invite=made["invite"], match=True)
            call(who, op="joined", invite=made["invite"])
        call(ada, op="set", owners={names[1]: "Bo", names[2]: "Bo"})
        call(ada, op="take")
        for _ in range(2):
            round_((ada, bo, cy, ada, bo, cy, ada))
        check("489: Bo, Cy and the lead hold the same files of each participant to begin with",
              all(files_of(bo, n) == files_of(ada, n) == files_of(cy, n) for n in (1, 2)),
              json.dumps({"held": state(ada)["held"]}))

        # 1. a write error on the second file of Bo's version of Wren, on the lead's computer
        locks.write_over = faulty
        fault.update(on=True, folder=names[1])
        was = files_of(ada, 1)
        held_then = dict(state(ada)["held"])
        edit(bo, 1, "first change")
        round_((bo, ada))
        round_((cy,))
        now = files_of(ada, 1)
        check("489: an error writing the second file of a version leaves every file of that participant as it was on "
              "the lead's computer, byte for byte (the fault is the lead's alone), with no temporary file left",
              now == was and files_of(bo, 1) != was and not stray(ada) and fault["tried"] >= 1
              and fault["writes"][:1] and any(w.endswith(".xlsx") for w in fault["writes"]),
              json.dumps({"changed": [k for k in now if now[k] != was.get(k)], "stray": stray(ada),
                          "writes": fault["writes"][-4:], "tried": fault["tried"]}))
        check("489: nothing of it is noted as taken: the held count did not move, and the page says in one line that a "
              "version from Bo could not be put in place and will be tried again",
              state(ada)["held"] == held_then and "Bo" in says(ada) and "could not be put in place" in says(ada)
              and "tries again" in says(ada) and len(state(ada)["unplaced"]) == 1,
              json.dumps({"held": state(ada)["held"], "said": says(ada), "unplaced": state(ada)["unplaced"]}))
        check("489: Cy, whose disk had no fault, put the same version in place whole",
              files_of(cy, 1) == files_of(bo, 1), json.dumps({"differs": [k for k, v in files_of(cy, 1).items()
                                                                          if v != files_of(bo, 1).get(k)]}))

        # 2. a fault that never clears holds no other participant's version back, and the failed one is tried again
        tried = fault["tried"]
        edit(bo, 2, "second participant")
        round_((bo, ada))
        check("489: Fern's version, sent after Wren's that cannot be put in place, is placed whole on the lead's "
              "computer, and Wren's files are still as they were",
              files_of(ada, 2) == files_of(bo, 2) and files_of(ada, 1) == was and state(ada)["held"].get(names[1])
              == held_then.get(names[1]) and state(ada)["held"].get(names[2]) == state(bo)["sent"][names[2]]["n"],
              json.dumps({"held": state(ada)["held"], "sent": {k: v.get("n") for k, v in state(bo)["sent"].items()}}))
        check("489: Wren's version was tried again at that look, and still counts as waiting, no more than once",
              fault["tried"] > tried and len(state(ada)["unplaced"]) == 1,
              json.dumps({"tried": fault["tried"], "was": tried, "unplaced": state(ada)["unplaced"]}))

        # 3. the fault clears: the next look puts the version in place whole
        fault["on"] = False
        round_((ada,))
        check("489: once the fault is gone the next look puts Wren's version in place whole, the held count moves, the "
              "line is gone and no temporary file is left",
              files_of(ada, 1) == files_of(bo, 1) and state(ada)["held"][names[1]] == state(bo)["sent"][names[1]]["n"]
              and not state(ada)["unplaced"] and says(ada) == "" and not stray(ada),
              json.dumps({"differs": [k for k, v in files_of(ada, 1).items() if v != files_of(bo, 1).get(k)],
                          "held": state(ada)["held"], "said": says(ada), "stray": stray(ada)}))
        check("489: the workbook was written as the app's own save writes it (room checked, the old bytes kept until the "
              "new are flushed), not by a bare write into it", fault["protected"] >= 1, json.dumps(fault["writes"][-6:]))
        check("489: and the version already placed is not placed again or kept twice: no _Archive on the lead's computer",
              not (case_of(ada, 1) / "_Archive").is_dir() and not (case_of(ada, 2) / "_Archive").is_dir(),
              json.dumps({"archive": [p.name for p in ada["root"].rglob("_Archive/*")]}))

        # 4. a version that has failed for LATER_DAYS is given up, and the next one comes whole
        fault.update(on=True, tried=0)
        edit(bo, 1, "third change")
        round_((bo, ada))
        failing = state(ada)["unplaced"]
        team_sync.LATER_DAYS = 0
        round_((ada,))
        team_sync.LATER_DAYS = kept[5]
        log = (ada["root"] / ".idiograph-team" / "log.jsonl").read_text(encoding="utf-8")
        check("489: a version that has failed for the days it is tried again, counted from this computer's first failure, "
              "is given up: noted in the log, said on the page in one plain line, and the files still as they were",
              len(failing) == 1 and not state(ada)["unplaced"] and "could_not_place" in log
              and "given up" in says(ada) and files_of(ada, 1) != files_of(bo, 1),
              json.dumps({"failing": failing, "unplaced": state(ada)["unplaced"], "said": says(ada)}))
        fault["on"] = False
        edit(bo, 1, "fourth change")
        round_((bo, ada, bo, ada))
        check("489: Bo's next version of Wren then comes whole, and the line about the one given up is gone",
              files_of(ada, 1) == files_of(bo, 1) and not stray(ada) and says(ada) == "",
              json.dumps({"differs": [k for k, v in files_of(ada, 1).items() if v != files_of(bo, 1).get(k)]}))

        # 5. a blob version (over what a message holds) that cannot be put in place for 12 looks: fetched from the route
        # once, kept here and tried from that copy, and another participant's later version is taken meanwhile
        transport.Loopback.get_blob = counted
        fault.update(on=True, tried=0, suffix=".themes.json")
        before = blobs["n"]
        edit(bo, 1, "fifth change", big=True)
        round_((bo, ada))
        first_fetch = blobs["n"] - before
        round_((ada,) * 6)
        edit(bo, 2, "meanwhile")
        round_((bo, ada))
        round_((ada,) * 6)
        check("489: a blob version that fails 12 looks running is fetched from the route once, tried again from the "
              "copy kept on this computer at every look, and the relay's limit on files is never reached",
              first_fetch == 1 and blobs["n"] - before == 1 and fault["tried"] >= 12 and not state(ada).get("stuck")
              and "will not give" not in says(ada) and len(state(ada)["unplaced"]) == 1,
              json.dumps({"fetched": blobs["n"] - before, "tried": fault["tried"], "said": says(ada),
                          "stuck": state(ada).get("stuck")}))
        check("489: and Fern's later version is taken meanwhile, whole",
              files_of(ada, 2) == files_of(bo, 2), json.dumps({"held": state(ada)["held"]}))
        fault["on"] = False
        round_((ada,))
        check("489: once the fault is gone the version is put in place whole from the copy kept, with no more fetch, "
              "and the copy kept is gone",
              files_of(ada, 1) == files_of(bo, 1) and blobs["n"] - before == 1 and not state(ada)["unplaced"]
              and not list((ada["root"] / ".idiograph-team" / "pending").glob("*")) and says(ada) == "",
              json.dumps({"differs": [k for k, v in files_of(ada, 1).items() if v != files_of(bo, 1).get(k)]}))

        # 6. a newer version of the same participant that arrives while one is kept supersedes it
        fault.update(on=True, tried=0, folder=names[2])
        edit(bo, 2, "sixth change")
        round_((bo, ada))
        kept_n = [e["n"] for e in state(ada)["unplaced"].values()]
        edit(bo, 2, "seventh change")
        round_((bo, ada))
        newer_n = [e["n"] for e in state(ada)["unplaced"].values()]
        fault["on"] = False
        round_((ada,))
        log = (ada["root"] / ".idiograph-team" / "log.jsonl").read_text(encoding="utf-8")
        check("489: a newer version of the same participant that fails too takes the place of the one kept, and once "
              "the fault is gone only the newer is put in place, whole, the other said in the log",
              len(kept_n) == 1 and len(newer_n) == 1 and newer_n[0] > kept_n[0] and files_of(ada, 2) == files_of(bo, 2)
              and not state(ada)["unplaced"] and "superseded_unplaced" in log,
              json.dumps({"kept": kept_n, "newer": newer_n}))
        fault["folder"] = names[1]

        # 6b. a newer version that arrives and is put in place while an older one is kept drops the older: a look that
        # takes in what comes without trying the kept ones first (`pull` alone)
        fault.update(on=True, tried=0, folder=names[2])
        edit(bo, 2, "eighth, kept")
        round_((bo, ada))
        was_kept = [e["n"] for e in state(ada)["unplaced"].values()]
        fault["on"] = False
        edit(bo, 2, "ninth, in place")
        round_((bo,))
        at(ada)
        team_sync.pull(ada["root"])
        check("489: a newer version put in place drops the older one kept, said in the log, whichever look took it in",
              len(was_kept) == 1 and not state(ada)["unplaced"] and files_of(ada, 2) == files_of(bo, 2)
              and not list((ada["root"] / ".idiograph-team" / "pending").glob("*")),
              json.dumps({"kept": was_kept, "unplaced": state(ada)["unplaced"]}))
        fault["folder"] = names[1]

        # 7. the lead's first full copy to a new member that cannot be put in place, new files all of them, is tried
        # again as the first copy (the participant's owner is Bo, who sends nothing more), with no temporary left
        locks.replace = faulty_replace
        made = call(ada, op="invite")
        call(di, op="join", words=made["link"], name="Di")
        call(ada, op="admit", invite=made["invite"], match=True)
        call(di, op="joined", invite=made["invite"])
        fault.update(replace=True, tried=0)
        round_((ada, di, ada, di))
        first_state = state(di)["unplaced"]
        check("489: the lead's first full copy of a participant Bo works on, met by an error on the second new file, "
              "leaves none of its files on the new member's computer, no temporary, and the copy is kept to try again",
              fault["tried"] >= 1 and not book(di, 1).exists() and not stray(di)
              and any(e.get("first") for e in first_state.values()),
              json.dumps({"tried": fault["tried"], "unplaced": first_state, "stray": stray(di)}))
        fault["replace"] = False
        round_((di,))
        log = (di["root"] / ".idiograph-team" / "log.jsonl")
        log = log.read_text(encoding="utf-8") if log.is_file() else ""
        check("489: and the next look puts the first copy in place whole though Bo sends nothing, not dropped as "
              "from someone who does not work on it",
              files_of(di, 1) == files_of(ada, 1) and "not_owner" not in log and not state(di)["unplaced"],
              json.dumps({"log": log[-300:], "unplaced": state(di)["unplaced"]}))

        # 8. a put-back that fails too leaves the participant's files mixed: the page says so plainly, and the next look
        # puts the version in place whole
        fault.update(on=True, tried=0, suffix=".themes.json", folder=names[1],
                     putback=(case_of(ada, 1) / "Working" / f"P1 {PEOPLE[0]} - EN & ES.progress.json").read_bytes())
        edit(bo, 1, "eighth change")
        round_((bo, ada))
        said_mixed = says(ada)
        check("489: when the put-back fails too the page says in one plain line that the participant's files are partly "
              "the old version's and partly the new one's, and what to do",
              "partly the old version's" in said_mixed and "do not change" in said_mixed,
              json.dumps({"said": said_mixed}))
        fault.update(on=False, putback=None)
        round_((ada,))
        check("489: and the next look puts the version in place whole, and the line is gone",
              files_of(ada, 1) == files_of(bo, 1) and says(ada) == "",
              json.dumps({"said": says(ada)}))

        # 9. a version that meets the participant's lock busy (the app or an agent writing) is kept and tried again,
        # never dropped as busy and read (idg-xv5a)
        fault.update(on=False, replace=False, putback=None)
        round_((bo, ada, bo, ada))
        log_was = (ada["root"] / ".idiograph-team" / "log.jsonl").read_text(encoding="utf-8").count('"busy"')
        edit(bo, 2, "busy change")
        wait_was, locks.WAIT = locks.WAIT, 0.2
        round_((bo,))
        held_then = dict(state(ada)["held"])
        try:
            with locks.held(case_of(ada, 2) / "Working" / locks.NAME):
                round_((ada,))
                round_((ada,))
                kept_busy = dict(state(ada)["unplaced"])
                log_busy = (ada["root"] / ".idiograph-team" / "log.jsonl").read_text(encoding="utf-8").count('"busy"')
        finally:
            locks.WAIT = wait_was
        check("489: a version met while the participant's lock is busy is kept to try again, not dropped as busy: the "
              "files and the held count are as they were, one is waiting, and nothing is noted as busy in the log",
              len(kept_busy) == 1 and files_of(ada, 2) != files_of(bo, 2) and state(ada)["held"] == held_then
              and log_busy == log_was and "could not be put in place" in says(ada),
              json.dumps({"unplaced": kept_busy, "log_busy": log_busy, "was": log_was, "said": says(ada)}))
        round_((ada,))
        check("489: and once the lock is free the next look puts it in place whole, with its kept copy and its line gone",
              files_of(ada, 2) == files_of(bo, 2) and not state(ada)["unplaced"] and says(ada) == "" and not stray(ada),
              json.dumps({"unplaced": state(ada)["unplaced"], "said": says(ada)}))

        # 10. the _Archive cannot take the copy of what is in place (a full disk): the version is kept to try again, not
        # dropped as unread (idg-56uh)
        def full_archive(*_a, **_k):
            raise OSError(28, "No space left on device")

        team_sync.keep_aside = full_archive
        try:
            edit(bo, 2, "archive full")
            round_((bo, ada))
            log = (ada["root"] / ".idiograph-team" / "log.jsonl").read_text(encoding="utf-8")
            check("489: a copy the _Archive cannot take is kept to try again like a version that could not be put in "
                  "place: the files are as they were, one is waiting, and nothing is logged as unread",
                  len(state(ada)["unplaced"]) == 1 and files_of(ada, 2) != files_of(bo, 2) and log.count("could_not_read") == 0,
                  json.dumps({"unplaced": state(ada)["unplaced"], "log": log[-200:]}))
        finally:
            team_sync.keep_aside = real_aside
        round_((ada,))
        check("489: and once the _Archive can take it the next look puts the version in place whole",
              files_of(ada, 2) == files_of(bo, 2) and not state(ada)["unplaced"], json.dumps(state(ada)["unplaced"]))

        # 11. a version given up at once because its copy could not be kept says that, and one given up with the files
        # left mixed says that; a failing version's kept copy is not written again at each look, and a kept copy that
        # no line names is taken away (idg-56uh)
        def no_room(*_a, **_k):
            raise OSError(28, "No space left on device")

        fault.update(on=True, tried=0, suffix=".themes.json", folder=names[1], putback=None)
        team_sync.write_kept = no_room
        try:
            edit(bo, 1, "no room to keep")
            round_((bo, ada))
        finally:
            team_sync.write_kept = real_kept
        once_said = says(ada)
        check("489: a version given up at once because its copy could not be kept says so, not that it was tried for "
              "days",
              not state(ada)["unplaced"] and "no room to keep" in once_said and "given up" in once_said
              and "days" not in once_said, json.dumps({"said": once_said}))
        fault.update(on=False)
        edit(bo, 1, "clears the line")
        round_((bo, ada, bo, ada))
        check("489: and the next version of it comes whole, the line gone",
              files_of(ada, 1) == files_of(bo, 1) and says(ada) == "", json.dumps({"said": says(ada)}))
        fault.update(on=True, tried=0, putback=(case_of(ada, 1) / "Working" / f"P1 {PEOPLE[0]} - EN & ES.progress.json").read_bytes())
        edit(bo, 1, "left mixed")
        round_((bo, ada))
        pending = ada["root"] / ".idiograph-team" / "pending"
        stamps = {p.name: p.stat().st_mtime_ns for p in pending.iterdir()}
        stray_env = pending / "stray-no-line.env"
        stray_env.write_bytes(b"x")
        (pending / "stray-no-line.bin").write_bytes(b"x")
        time.sleep(0.05)
        round_((ada,))
        again = {p.name: p.stat().st_mtime_ns for p in pending.iterdir()}
        check("489: a kept copy that fails again at the next look is not written out again, and one no line names is "
              "taken away while the one that has a line stays",
              stamps and again == stamps and not stray_env.exists() and len(state(ada)["unplaced"]) == 1,
              json.dumps({"was": stamps, "now": again}))
        team_sync.LATER_DAYS = 0
        round_((ada,))
        team_sync.LATER_DAYS = kept[5]
        mixed_said = says(ada)
        check("489: a version given up while the files were left partly the old version's and partly the new one's says "
              "so, not that the files are as they were",
              "partly the old version's" in mixed_said and "given up" in mixed_said and "as they were" not in mixed_said,
              json.dumps({"said": mixed_said}))
        # a lower number that fails after a higher one was kept is let go as older, the higher one's copy kept; and a
        # give-up that left files mixed is said before a plain one that comes first
        fresh = {"unplaced": {}, "gave_up": {}}
        top = team_sync.Unplaced("full", names[1], "m1", "d1", 5, b"high bytes", "v:" + names[1])
        low = team_sync.Unplaced("full", names[1], "m1", "d1", 3, b"low bytes", "v:" + names[1])
        team_sync.keep_unplaced(ada["root"], fresh, b"env5", top)
        team_sync.keep_unplaced(ada["root"], fresh, b"env3", low)
        kept_env, kept_blob = team_sync.pending_paths(ada["root"], "v:" + names[1])
        check("489: a lower number that fails after a higher one was kept is let go as older, the higher one's copy and "
              "line kept",
              fresh["unplaced"]["v:" + names[1]]["n"] == 5 and kept_blob.read_bytes() == b"high bytes"
              and kept_env.read_bytes() == b"env5", json.dumps(fresh))
        mixed_low = team_sync.Unplaced("full", names[1], "m1", "d1", 3, b"low mixed", "v:" + names[1], mixed=True)
        team_sync.keep_unplaced(ada["root"], fresh, b"env3", mixed_low)
        check("489: a lower number that left the files mixed marks the kept higher one mixed, so the page says so",
              fresh["unplaced"]["v:" + names[1]]["mixed"] is True and kept_blob.read_bytes() == b"high bytes",
              json.dumps(fresh))
        # the same version's copy that cannot be written again leaves the kept one as it was, whole and named by its
        # line; a newer version's that cannot be kept is given up at once and said, never lost behind the older one
        again5 = team_sync.Unplaced("full", names[1], "m1", "d1", 5, b"other bytes", "v:" + names[1])
        newer = team_sync.Unplaced("full", names[1], "m1", "d1", 6, b"newer bytes", "v:" + names[1])
        team_sync.write_kept = no_room
        try:
            team_sync.keep_unplaced(ada["root"], fresh, b"env5b", again5)
            same_ok = (fresh["unplaced"]["v:" + names[1]]["n"] == 5 and kept_blob.read_bytes() == b"high bytes"
                       and kept_env.read_bytes() == b"env5" and not fresh["gave_up"])
            team_sync.keep_unplaced(ada["root"], fresh, b"env6", newer)
        finally:
            team_sync.write_kept = real_kept
        check("489: a copy of the same version that cannot be written leaves the kept one as it was", same_ok,
              json.dumps(fresh))
        check("489: a newer version whose copy cannot be kept is given up at once and said, not lost behind the older one",
              "v:" + names[1] not in fresh["unplaced"] and fresh["gave_up"].get(names[1], {}).get("once") is True,
              json.dumps(fresh))
        team_sync.drop_pending(ada["root"], "v:" + names[1])
        team_sync.gave_up(fresh, names[2], "m1")
        team_sync.gave_up(fresh, names[1], "m1", mixed=True)
        fresh["unplaced"].clear()
        line = team_sync.unplaced_line(ada["root"], {}, fresh)
        check("489: a give-up that left files mixed is said before a plain one that comes first",
              "partly the old version's" in line, line)
        fresh["unplaced"]["v:" + names[2]] = {"what": names[2], "member": "m1", "device": "d1", "n": 1,
                                              "kind": "version", "first": False, "mixed": False}
        line = team_sync.unplaced_line(ada["root"], {"members": [{"id": "m1", "name": "Mo"}]}, fresh)
        check("489: and is said while another participant's version is kept to try again",
              "partly the old version's" in line, line)
        fault.update(on=False, putback=None)
        edit(bo, 1, "last")
        round_((bo, ada, bo, ada))
    finally:
        (server_mod.CONFIG_PATH, server_mod.ROOT_OVERRIDE, team.DEVICE_PATH, transport.OVERRIDE, locks.write_over,
         team_sync.LATER_DAYS, locks.replace, transport.Loopback.get_blob) = kept
        team_sync.keep_aside, team_sync.write_kept = real_aside, real_kept
