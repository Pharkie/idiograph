"""Area 486: a change of owner under Working together never loses the old owner's unsent work (handover, 16 December
2026, idg-yuv). A read-only audit of 13 December found that when the lead hands a participant to another member,
the old owner's changes that have not gone are never sent (his next look takes the new list first, and the guard
then refuses his writes), and the new owner's version, sent from an older copy, replaces his files with no copy
kept. Three installs in one process, each its own settings folder, device file and project, over the loopback
stand-in (never the relay): Ada, the lead, Bo who works on the participants, Cy who is given them. What matters: a participant handed on with nothing unsent keeps no copy anywhere; one handed on
with changes not sent has them sent as a last version, taken in where nothing of the new owner's has come, set
aside where it has; where that last version cannot be sent, the new owner's version keeps the old owner's changes
in the participant's _Archive and the page says so. Every fixture is invented."""
from __future__ import annotations

import json
import shutil
import time
from pathlib import Path

from . import support
from .support import check, skip

PEOPLE = ("Wren", "Fern", "Mira", "Sol", "Ivy", "Kit")


def install(scratch: Path, name: str, project: str, people=()) -> dict:
    home = scratch / f"team-486-{name}"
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


def case_of(who: dict, n: int, name: str) -> Path:
    return who["root"] / f"P{n} - {name}"


def progress(who: dict, n: int, name: str) -> Path:
    return case_of(who, n, name) / "Working" / f"P{n} {name} - EN & ES.progress.json"


def book(who: dict, n: int, name: str) -> Path:
    return case_of(who, n, name) / f"P{n} {name} - EN & ES.xlsx"


def test_team_handover(scratch: Path):
    print("\n486. A change of owner under Working together: the old owner's unsent work sent as a last version, "
          "or kept in the _Archive where the new owner's version replaces it (handover)")
    try:
        import cryptography  # noqa: F401
    except ImportError:
        return skip("486: a change of owner", "no cryptography in this Python")
    import idiograph_routes as routes
    import server as server_mod
    import team
    import team_sync
    import transport

    ada = install(scratch, "ada", "Pond walkers", PEOPLE)
    bo = install(scratch, "bo", "Pond walkers, Bo's desk")
    cy = install(scratch, "cy", "Pond walkers, Cy's desk")
    everyone = (("ada", ada), ("bo", bo), ("cy", cy))
    kept = (server_mod.CONFIG_PATH, server_mod.ROOT_OVERRIDE, team.DEVICE_PATH, transport.OVERRIDE, team_sync.send_one)
    hub = transport.Hub()
    transport.OVERRIDE = lambda dev, data: transport.Loopback(dev.get("id") or "", hub=hub)
    names = {n: f"P{n} - {who}" for n, who in enumerate(PEOPLE, 1)}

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

    def edit(who, n, note=""):
        """A change to a participant through the app's own route: marked complete, or reopened when it was. With a
        `note`, a line added to the progress file instead, for a change unlike the other computer's."""
        at(who)
        path = progress(who, n, PEOPLE[n - 1])
        if note:
            doc = json.loads(path.read_text(encoding="utf-8"))
            doc["note486"] = note
            path.write_text(json.dumps(doc), encoding="utf-8")
            time.sleep(1.1)
            return path.read_text(encoding="utf-8")
        done = bool(json.loads(path.read_text(encoding="utf-8")).get("complete"))
        routes.api_complete({"workbook": str(book(who, n, PEOPLE[n - 1])), "op": "reopen" if done else "mark"})
        time.sleep(1.1)
        return path.read_text(encoding="utf-8")

    def text(who, n):
        return progress(who, n, PEOPLE[n - 1]).read_text(encoding="utf-8")

    def round_(order):
        for who in order:
            call(who, op="send")

    def settle():
        round_((ada, bo, cy, ada, bo, cy, ada))

    def archived(who, n):
        folder = case_of(who, n, PEOPLE[n - 1]) / "_Archive"
        return sorted(folder.glob("*.progress*")) if folder.is_dir() else []

    def anywhere(wanted, n):
        """Where a text is: live or in an _Archive, on which installs."""
        found = []
        for k, who in everyone:
            if text(who, n) == wanted:
                found.append(f"{k}:live")
            found += [f"{k}:archive" for p in archived(who, n) if p.read_text(encoding="utf-8") == wanted]
        return found

    def hand(n, to):
        call(ada, op="set", owners={names[n]: to})

    try:
        call(ada, op="on", name="Ada")
        for who, name in ((bo, "Bo"), (cy, "Cy")):
            made = call(ada, op="invite")
            call(who, op="join", words=made["link"], name=name)
            call(ada, op="admit", invite=made["invite"], match=True)
            call(who, op="joined", invite=made["invite"])
        call(ada, op="set", owners={names[n]: "Bo" for n in range(1, 7)})
        call(ada, op="take")
        settle()
        settle()
        check("486: Bo works on each participant, and he and Cy have the lead's first full copy",
              all(text(bo, n) == text(ada, n) == text(cy, n) for n in range(1, 7)),
              json.dumps({"bo": state(bo)["held"], "cy": state(cy)["held"]}))

        # 1. nothing unsent: Mira handed on, Cy changes her, Bo takes it: no copy anywhere
        edit(bo, 3)
        settle()
        before = {k: len(archived(w, 3)) for k, w in everyone}
        hand(3, "Cy")
        settle()
        cy_text = edit(cy, 3)
        settle()
        check("486: a participant handed on with nothing unsent keeps no copy: Cy's change reaches all, and no "
              "_Archive of Mira's has a file on any install",
              all(text(w, 3) == cy_text for _k, w in everyone) and {k: len(archived(w, 3)) for k, w in everyone} == before
              and not [c for c in team_sync.status(bo["root"])["clashes"]],
              json.dumps({"archives": {k: len(archived(w, 3)) for k, w in everyone},
                          "clashes": team_sync.status(bo["root"])["clashes"]}))

        # 2. unsent work, then handed on: Bo's next look sends it as a last version, before the new list takes over, and
        # where Cy has done nothing since, the lead and Cy take it in as the live copy, no copy kept
        bo_text = edit(bo, 4)
        hand(4, "Cy")
        round_((bo, ada, cy, bo, ada, cy))
        check("486: Bo's changes to Sol that had not gone are sent as a last version when the list hands her to Cy, "
              "and the lead and Cy take them in as the live copy",
              text(ada, 4) == bo_text and text(cy, 4) == bo_text,
              json.dumps({"found": anywhere(bo_text, 4), "bo_sent": state(bo)["sent"].get(names[4], {}).get("n")}))
        check("486: and nothing was put aside by it: no _Archive of Sol's on any install, no line on a page",
              all(not archived(w, 4) for _k, w in everyone)
              and all(not team_sync.status(w["root"])["clashes"] for _k, w in everyone),
              json.dumps({k: [p.name for p in archived(w, 4)] for k, w in everyone}))
        cy_text = edit(cy, 4)
        settle()
        check("486: Cy's change to Sol then reaches Bo with nothing kept: his work had gone",
              all(text(w, 4) == cy_text for _k, w in everyone) and not archived(bo, 4),
              json.dumps({k: len(archived(w, 4)) for k, w in everyone}))

        # 3. unsent work, handed on, Cy changes from his older copy and sends before Bo looks: Bo's last version goes
        # out and Bo's own files take Cy's with nothing kept (his work had gone), while Cy and the lead, who have Cy's
        # version already, set Bo's last version aside unwritten
        bo_text = edit(bo, 1)
        hand(1, "Cy")
        round_((cy,))
        cy_text = edit(cy, 1, note="Cy's change from the older copy")
        round_((cy, bo, ada, cy, bo, ada))
        found = anywhere(bo_text, 1)
        check("486: Bo's last version of Wren, sent after Cy's from his older copy, is set aside on the computers that "
              "took Cy's, and every install ends live on Cy's",
              all(text(w, 1) == cy_text for _k, w in everyone)
              and any(f in ("ada:archive", "cy:archive") for f in found) and not archived(bo, 1),
              json.dumps({"found": found, "live": {k: text(w, 1) == cy_text for k, w in everyone}}))
        said = {k: [c["kept"] for c in team_sync.status(w["root"])["clashes"]] for k, w in everyone}
        check("486: the page says it where Bo's last version was set aside, and has no line where nothing was",
              "last" in said["cy"] and said["bo"] == [], json.dumps(said))

        # 4. unsent work that cannot be sent: Fern handed on, Bo's last version fails to go (no connection), Cy sends,
        # and Cy's version put over Bo's files keeps his changes in Fern's _Archive, said on his page
        bo_text = edit(bo, 2)
        hand(2, "Cy")
        round_((cy,))
        cy_text = edit(cy, 2, note="Cy's change to Fern")
        round_((cy,))

        def refused(*_a, **_k):
            raise OSError("no connection")

        team_sync.send_one = refused
        try:
            round_((bo,))
        finally:
            team_sync.send_one = kept[4]
        found = anywhere(bo_text, 2)
        said = [c["kept"] for c in team_sync.status(bo["root"])["clashes"]]
        check("486: Bo's changes that could not be sent are kept in Fern's _Archive on his computer when Cy's version "
              "replaces them, and his page says so",
              text(bo, 2) == cy_text and "bo:archive" in found and said == ["handed"],
              json.dumps({"found": found, "said": said}))
        settle()
        check("486: every install ends on Cy's version, and nothing else of Fern's is set aside",
              all(text(w, 2) == cy_text for _k, w in everyone) and len(archived(bo, 2)) == 1,
              json.dumps({k: len(archived(w, 2)) for k, w in everyone}))

        # 5. the GETs board handed on with changes not sent
        gets = {k: w["root"] / "idiograph-gets.json" for k, w in everyone}
        call(ada, op="set", gets_owner="Bo")
        settle()
        doc = json.loads(gets["bo"].read_text(encoding="utf-8"))
        doc["note486"] = "Bo's board change"
        gets["bo"].write_text(json.dumps(doc), encoding="utf-8")
        time.sleep(1.1)
        call(ada, op="set", gets_owner="Cy")
        round_((cy,))
        doc = json.loads(gets["cy"].read_text(encoding="utf-8"))
        doc["note486"] = "Cy's board change"
        gets["cy"].write_text(json.dumps(doc), encoding="utf-8")
        time.sleep(1.1)
        round_((cy, bo, ada, cy, bo, ada))
        notes = {k: json.loads(p.read_text(encoding="utf-8")).get("note486") for k, p in gets.items()}
        aside = []
        for _k, w in everyone:
            folder = w["root"] / "_Archive"
            aside += [p.read_text(encoding="utf-8") for p in folder.glob("idiograph-gets*")] if folder.is_dir() else []
        check("486: the GETs board handed on with changes not sent: every install ends on Cy's, and Bo's change is "
              "kept in an _Archive",
              set(notes.values()) == {"Cy's board change"} and any("Bo's board change" in a for a in aside),
              json.dumps({"notes": notes, "aside": len(aside)}))

        # 6. a last version that fails to send is tried again at the next look: Ivy handed on, the send refused once
        bo_text = edit(bo, 5)
        hand(5, "Cy")
        team_sync.send_one = refused
        try:
            round_((bo,))
        finally:
            team_sync.send_one = kept[4]
        waiting_then = sorted(state(bo)["handing"])
        round_((bo, ada, cy, bo, ada, cy))
        check("486: a last version that could not be sent is kept to go, tried again at Bo's next look, and then "
              "live on every install with no copy in any _Archive",
              waiting_then == [names[5]] and not state(bo)["handing"]
              and all(text(w, 5) == bo_text for _k, w in everyone) and all(not archived(w, 5) for _k, w in everyone),
              json.dumps({"then": waiting_then, "now": state(bo)["handing"], "found": anywhere(bo_text, 5)}))

        # 7. the new owner looks first and changes nothing: his first look sends no unchanged copy at the number Bo's
        # last version will take, so it reaches the lead and Cy as the live copy
        bo_text = edit(bo, 6)
        hand(6, "Cy")
        round_((cy, cy, ada, cy))
        cy_sent = state(cy)["sent"].get(names[6], {}).get("n")
        round_((bo, ada, cy, bo, ada, cy))
        check("486: Cy looks first after Kit is handed to him and changes nothing: Bo's last version still reaches the "
              "lead and Cy as the live copy, and nothing is set aside",
              all(text(w, 6) == bo_text for _k, w in everyone) and all(not archived(w, 6) for _k, w in everyone)
              and all(not [c for c in team_sync.status(w["root"])["clashes"] if c["participant"] == "Kit"]
                      for _k, w in everyone),
              json.dumps({"cy_sent": cy_sent, "found": anywhere(bo_text, 6),
                          "clashes": {k: team_sync.status(w["root"])["clashes"] for k, w in everyone}}))

        # 7b. a last version that the route refuses as too large is not uploaded again at every look (idg-nc1s): Kit is
        # given back to Bo, Bo changes Kit, and Kit is handed on again with the route refusing the last version
        hand(6, "Bo")
        settle()
        bo_text = edit(bo, 6)
        hand(6, "Cy")
        tries = {"n": 0}

        def too_big(*_a, **_k):
            tries["n"] += 1
            raise type("Refused", (Exception,), {"status": 413, "error": "too large"})()

        team_sync.send_one = too_big
        try:
            round_((bo,))
            first_tries = tries["n"]
            round_((bo, bo, bo))
        finally:
            team_sync.send_one = kept[4]
        log = (bo["root"] / ".idiograph-team" / "log.jsonl").read_text(encoding="utf-8")
        check("486: a last version the route refuses as too large is tried once, not at every look, and the log says it",
              first_tries == 1 and tries["n"] == 1 and not state(bo)["handing"] and "too_large_handed" in log,
              json.dumps({"tries": tries["n"], "handing": state(bo)["handing"]}))
        settle()
        cy_text = edit(cy, 6)
        settle()
        check("486: and Cy's later version of Kit reaches every install, Bo's changes that could not be sent kept in "
              "Kit's _Archive on Bo's computer",
              all(text(w, 6) == cy_text for _k, w in everyone) and "bo:archive" in anywhere(bo_text, 6),
              json.dumps({"found": anywhere(bo_text, 6)}))

        # 8. a project from before this: no `placed` or `owners` in the lead's and Bo's sync.json. Cy's ordinary change to
        # Mira, which he has worked on for a while, keeps no copy and puts no line on their pages
        for who in (ada, bo):
            at(who)
            old = team_sync.load_state(who["root"])
            old["placed"], old["owners"], old["former"], old["clashes"] = {}, {}, {}, {}
            team_sync.save_state(who["root"], old)
        cy_text = edit(cy, 3)
        settle()
        check("486: with a sync.json from before, Cy's ordinary change to Mira reaches the lead and Bo with no copy kept "
              "and no line about a hand-over on their pages",
              all(text(w, 3) == cy_text for _k, w in everyone) and all(not archived(w, 3) for _k, w in everyone)
              and not team_sync.status(ada["root"])["clashes"] and not team_sync.status(bo["root"])["clashes"],
              json.dumps({"archives": {k: len(archived(w, 3)) for k, w in everyone},
                          "clashes": team_sync.status(bo["root"])["clashes"]}))
    finally:
        server_mod.CONFIG_PATH, server_mod.ROOT_OVERRIDE, team.DEVICE_PATH, transport.OVERRIDE, team_sync.send_one = kept
