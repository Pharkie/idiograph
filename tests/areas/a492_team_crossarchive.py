"""Area 492: the other computer's edit that arrives with its own crossing version no longer replaces the winner's copy
with nothing kept (crossarchive, 16 December 2026, idg-0wj). When two computers of one member cross, the one with the
lower id keeps its copy and sends it again; until that re-send has gone, a version of the other computer's made on its
own copy, before it saw the winner's, and arriving in the same pull as its crossing version, replaced the winner's copy
there with no copy in the winner's _Archive (the winner's copy was kept elsewhere, so nothing was lost overall). Three
installs in one process, each its own settings folder, device file and project, over the loopback stand-in (never the
relay): Ada, the lead, and Bo with two computers. What matters: the winner's copy is kept in the participant's
_Archive on the winner and its page says so, all three end on the other computer's edit, and an ordinary version from
the other computer, with no re-send waiting, makes no copy. Every fixture is invented."""
from __future__ import annotations

import json
import shutil
import time
from pathlib import Path

from . import support
from .support import check, skip

PEOPLE = ("Wren", "Fern")


def install(scratch: Path, name: str, project: str, people=()) -> dict:
    home = scratch / f"team-492-{name}"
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


def test_team_crossarchive(scratch: Path):
    print("\n492. The other computer's edit arriving with its own crossing version keeps the winner's copy in the "
          "winner's _Archive (crossarchive)")
    try:
        import cryptography  # noqa: F401
    except ImportError:
        return skip("492: the winner's copy kept when the other computer's edit comes with its crossing version",
                    "no cryptography in this Python")
    import idiograph_routes as routes
    import server as server_mod
    import team
    import team_sync
    import transport

    ada = install(scratch, "ada", "Pond walkers", PEOPLE)
    bo = install(scratch, "bo", "Pond walkers, Bo's desk")
    bo2 = install(scratch, "bo2", "Pond walkers, Bo's laptop")
    kept = (server_mod.CONFIG_PATH, server_mod.ROOT_OVERRIDE, team.DEVICE_PATH, transport.OVERRIDE)
    hub = transport.Hub()
    transport.OVERRIDE = lambda dev, data: transport.Loopback(dev.get("id") or "", hub=hub)
    fern = f"P2 - {PEOPLE[1]}"

    def at(who):
        server_mod.CONFIG_PATH = who["config"]
        server_mod.ROOT_OVERRIDE = None
        team.DEVICE_PATH = None

    def call(who, **body):
        at(who)
        return routes.api_team(dict(body, root=str(who["root"])))

    def prog(who) -> Path:
        return who["root"] / fern / "Working" / "P2 Fern - EN & ES.progress.json"

    def text(who) -> str:
        return prog(who).read_text(encoding="utf-8")

    def mark(who):
        """A change to Fern: marked complete afresh (reopened first when it was complete), so that its time is new and
        the progress file differs from every other mark made a second or more apart."""
        at(who)
        book = str(who["root"] / fern / "P2 Fern - EN & ES.xlsx")
        if json.loads(text(who)).get("complete"):
            routes.api_complete({"workbook": book, "op": "reopen"})
            time.sleep(1.1)
        return routes.api_complete({"workbook": book, "op": "mark"})

    def state(who):
        at(who)
        return team_sync.load_state(who["root"])

    def push(who):
        at(who)
        team_sync.push(who["root"], now=True)

    def pull(who):
        at(who)
        team_sync.pull(who["root"])

    def round_(order):
        for who in order:
            call(who, op="send")

    def settle():
        round_((ada, bo, bo2, ada, bo, bo2, ada))

    def archived(who) -> list:
        folder = who["root"] / fern / "_Archive"
        return [p.read_text(encoding="utf-8") for p in sorted(folder.glob("*.progress*"))] if folder.is_dir() else []

    def ident(who):
        at(who)
        return team.device()["id"]

    try:
        call(ada, op="on", name="Ada")
        made = call(ada, op="invite")
        call(bo, op="join", words=made["link"], name="Bo")
        call(ada, op="admit", invite=made["invite"], match=True)
        call(bo, op="joined", invite=made["invite"])
        call(ada, op="set", owners={fern: "Bo"})
        own = call(bo, op="invite", own=True)
        call(bo2, op="join", words=own["link"], name="Bo")
        call(bo, op="admit", invite=own["invite"], match=True)
        call(bo2, op="joined", invite=own["invite"])
        call(ada, op="take")
        settle()
        check("492: Bo's second computer is on the list and both of Bo's computers hold Fern as the lead sent it",
              text(ada) == text(bo) == text(bo2), json.dumps({"bo": state(bo)["held"], "bo2": state(bo2)["held"]}))

        low, high = (bo, bo2) if ident(bo) < ident(bo2) else (bo2, bo)

        # 1. both change Fern from one version and send the same number; the lower id's computer takes the other's
        # crossing version, keeps its copy and has its re-send waiting
        time.sleep(1.1)
        mark(low)
        time.sleep(1.1)
        mark(high)
        low_copy, high_copy = text(low), text(high)
        check("492: the two computers' changes differ", low_copy != high_copy, "")
        push(low)
        push(high)
        # 2. before the winner has looked, the other computer edits its own copy again (it has not seen the winner's)
        # and sends that: both versions come to the winner in one pull
        time.sleep(1.1)
        mark(high)
        push(high)
        edit = text(high)
        gone = len(archived(low))
        pull(low)
        waiting = bool((state(low)["sent"].get(fern) or {}).get("resend"))
        check("492: the winner takes the other computer's edit of its own copy, and says it is the other's, with the "
              "winner's own copy kept in its _Archive first",
              text(low) == edit and low_copy in archived(low)[gone:] and high_copy != low_copy and edit != low_copy,
              json.dumps({"took": text(low) == edit, "kept": low_copy in archived(low), "new_copies": len(archived(low)) - gone,
                          "resend_waiting": waiting}))
        page = team_sync.status(low["root"])["clashes"]
        check("492: and its page has the line that the other computer's copy is now here and its own is kept",
              [c["kept"] for c in page] == ["theirs"], json.dumps(page))
        settle()
        settle()
        ends = {k: text(w) for k, w in (("ada", ada), ("low", low), ("high", high))}
        check("492: all three installs end on the edit, and the other computer's own copies are not archived "
              "away by what followed",
              set(ends.values()) == {edit} and low_copy in archived(low), json.dumps({k: v == edit for k, v in ends.items()}))

        # 3. an ordinary version from the other computer, no re-send waiting, makes no copy in any _Archive
        before = {k: len(archived(w)) for k, w in (("ada", ada), ("low", low), ("high", high))}
        time.sleep(1.1)
        mark(high)
        settle()
        after = {k: len(archived(w)) for k, w in (("ada", ada), ("low", low), ("high", high))}
        check("492: an ordinary version from the other computer with no re-send waiting makes no copy anywhere",
              before == after and text(low) == text(high), json.dumps({"before": before, "after": after}))
    finally:
        server_mod.CONFIG_PATH, server_mod.ROOT_OVERRIDE, team.DEVICE_PATH, transport.OVERRIDE = kept
