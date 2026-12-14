"""Area 474: a member with two computers under Working together (teamtwo, 14 December 2026, idg-2v1). A read-only audit
of 13 December found that a member's, or the lead's, own versions sent from his other computer were dropped as his
own, and the next number was counted from this install's own sent and held counts, so the two computers never
took each other's work, and the one that sent more often replaced the other's everywhere without a word. Three
installs in one process, each its own settings folder, device file and project, over the loopback stand-in (never
the relay): Ada, the lead, and Bo with his two computers. What matters: a version from Bo's other computer is
taken in like anyone's, by the same count, the files it replaces copied into the participant's _Archive first;
a computer's next number is above what it holds, never one already used; and when both computers changed the
participant from the same version neither's work is lost without a word, a kept copy in the _Archive and a line
on the page. One computer for each member behaves as it did. Every fixture is invented."""
from __future__ import annotations

import hashlib
import json
import shutil
import time
from pathlib import Path

from . import support
from .support import check, skip

PEOPLE = ("Wren", "Fern")


def sha(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def install(scratch: Path, name: str, project: str, people=()) -> dict:
    home = scratch / f"team-474-{name}"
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


def progress(who: dict, n: int, name: str) -> Path:
    return who["root"] / f"P{n} - {name}" / "Working" / f"P{n} {name} - EN & ES.progress.json"


def book(who: dict, n: int, name: str) -> Path:
    return who["root"] / f"P{n} - {name}" / f"P{n} {name} - EN & ES.xlsx"


def test_team_twin_computers(scratch: Path):
    print("\n474. A member's two computers under Working together: his other computer's version taken in like "
          "anyone's, the next number above what a computer holds, both changing from one version keeping both "
          "(teamtwo)")
    try:
        import cryptography  # noqa: F401
    except ImportError:
        return skip("474: a member's two computers", "no cryptography in this Python")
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
    fern = "P2 - Fern"

    def at(who):
        server_mod.CONFIG_PATH = who["config"]
        server_mod.ROOT_OVERRIDE = None
        team.DEVICE_PATH = None

    def call(who, **body):
        at(who)
        return routes.api_team(dict(body, root=str(who["root"])))

    def mark(who, op):
        at(who)
        return routes.api_complete({"workbook": str(book(who, 2, "Fern")), "op": op})

    def state(who):
        at(who)
        return team_sync.load_state(who["root"])

    def round_(order):
        for who in order:
            call(who, op="send")

    def settle():
        round_((ada, bo, bo2, ada, bo, bo2, ada))

    def archived(who):
        folder = who["root"] / fern / "_Archive"
        return sorted(p.name for p in folder.glob("*.progress*")) if folder.is_dir() else []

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
        check("474: Bo's second computer is on the list, and the lead's first full copy gave both of his computers Fern",
              sha(progress(ada, 2, "Fern")) == sha(progress(bo, 2, "Fern")) == sha(progress(bo2, 2, "Fern")),
              json.dumps({"ada": state(ada)["held"], "bo": state(bo)["held"], "bo2": state(bo2)["held"]}))

        # 1. Bo changes Fern on the desk: the laptop and the lead take it in
        mark(bo, "reopen")
        mark(bo, "mark")
        settle()
        want = sha(progress(bo, 2, "Fern"))
        check("474: Bo's change to Fern on his first computer reaches his other computer and the lead",
              sha(progress(bo2, 2, "Fern")) == want and sha(progress(ada, 2, "Fern")) == want,
              json.dumps({"bo2": state(bo2)["held"], "ada": state(ada)["held"], "bo": state(bo)["sent"].get(fern, {}).get("n")}))
        n_desk = int(state(bo)["sent"][fern]["n"])

        # 2. the laptop's next number is above what it took in, so the lead takes it and the desk too
        time.sleep(1.1)
        mark(bo2, "reopen")
        settle()
        want = sha(progress(bo2, 2, "Fern"))
        n_laptop = int(state(bo2)["sent"][fern]["n"])
        check("474: the laptop's next change goes numbered above the desk's, and the lead and the desk take it in",
              n_laptop > n_desk and sha(progress(ada, 2, "Fern")) == want and sha(progress(bo, 2, "Fern")) == want,
              json.dumps({"desk": n_desk, "laptop": n_laptop, "ada": state(ada)["held"].get(fern)}))

        # 3. both change Fern from one version before either has sent: neither's work is lost
        time.sleep(1.1)
        mark(bo, "mark")
        time.sleep(1.1)
        mark(bo2, "mark")
        desk_text = progress(bo, 2, "Fern").read_text(encoding="utf-8")
        laptop_text = progress(bo2, 2, "Fern").read_text(encoding="utf-8")
        settle()
        settle()
        files = {"ada": progress(ada, 2, "Fern"), "bo": progress(bo, 2, "Fern"), "bo2": progress(bo2, 2, "Fern")}
        ends = {k: sha(p) for k, p in files.items()}
        texts = {k: p.read_text(encoding="utf-8") for k, p in files.items()}
        every = {}
        for k, who in (("ada", ada), ("bo", bo), ("bo2", bo2)):
            folder = who["root"] / fern / "_Archive"
            every[k] = [p.read_text(encoding="utf-8") for p in folder.rglob("*") if p.is_file()] if folder.is_dir() else []

        def kept_somewhere(text):
            return any(text == t for k in every for t in every[k]) or any(text == t for t in texts.values())

        pages = {k: team_sync.status(who["root"]) for k, who in (("bo", bo), ("bo2", bo2))}
        check("474: both computers changed Fern from one version: the three installs end on one copy",
              len(set(ends.values())) == 1, json.dumps(ends))
        check("474: neither computer's work is lost: each changed copy is the live one or kept in an _Archive",
              kept_somewhere(desk_text) and kept_somewhere(laptop_text), json.dumps({k: len(v) for k, v in every.items()}))
        said = {k: [c["kept"] for c in (p or {}).get("clashes") or []] for k, p in pages.items()}
        check("474: and Bo is told on the page of each computer, which kept its own and which took the other's, "
              "naming the other computer",
              sorted(v for x in said.values() for v in x) == ["theirs", "yours"]
              and all(c["computer"] for p in pages.values() for c in (p or {}).get("clashes") or []),
              json.dumps({k: (p or {}).get("clashes") for k, p in pages.items()}))

        # 4. one computer for each member behaves as before: Ada's own change to Wren reaches Bo, Bo's laptop too
        call(ada, op="send")
        mark_book = routes.api_complete
        at(ada)
        mark_book({"workbook": str(book(ada, 1, "Wren")), "op": "reopen"})
        settle()
        check("474: the lead's change to a participant of her own still reaches both of Bo's computers, once each",
              sha(progress(ada, 1, "Wren")) == sha(progress(bo, 1, "Wren")) == sha(progress(bo2, 1, "Wren")),
              json.dumps({"bo": state(bo)["held"], "bo2": state(bo2)["held"]}))

        # 5. the lead's page says nothing of Bo's crossing, and an ordinary version from Bo's other computer made no
        # copy in anyone's _Archive (the review's REAL 1 and MINOR 3)
        check("474: the lead changed nothing, so her page has no line about Bo's two computers",
              team_sync.status(ada["root"])["clashes"] == [], json.dumps(team_sync.status(ada["root"])["clashes"]))
        before = {k: len(archived(w)) for k, w in (("ada", ada), ("bo", bo), ("bo2", bo2))}
        time.sleep(1.1)
        mark(bo, "reopen")
        settle()
        after = {k: len(archived(w)) for k, w in (("ada", ada), ("bo", bo), ("bo2", bo2))}
        check("474: an ordinary version from the other computer, nothing crossing, makes no copy in any _Archive",
              before == after and sha(progress(bo2, 2, "Fern")) == sha(progress(bo, 2, "Fern")),
              json.dumps({"before": before, "after": after}))

        # 6. both send the same number before either looks (the tie): the lower id keeps, the other takes it with its
        # own put aside, the lead says nothing, and one copy ends everywhere
        def ident(who):
            at(who)
            return team.device()["id"]

        low, high = (bo, bo2) if ident(bo) < ident(bo2) else (bo2, bo)
        time.sleep(1.1)
        mark(low, "mark")
        time.sleep(1.1)
        mark(high, "mark")
        for who in (low, high):
            at(who)
            team_sync.push(who["root"], now=True)
        low_text = progress(low, 2, "Fern").read_text(encoding="utf-8")
        high_text = progress(high, 2, "Fern").read_text(encoding="utf-8")
        for who in (ada, low, high):
            at(who)
            team_sync.pull(who["root"])
        mid_high = progress(high, 2, "Fern").read_text(encoding="utf-8")
        mid_low = progress(low, 2, "Fern").read_text(encoding="utf-8")
        check("474: the tie: the computer with the lower id keeps its copy and the other takes what came",
              mid_low == low_text and mid_high == low_text and low_text != high_text,
              json.dumps({"low_kept": mid_low == low_text, "high_took": mid_high == low_text}))
        # REAL 2: the computer that took the winner's copy edits at once, and the winner's re-send, which carries the
        # very files its edit was made on, is no crossing
        at(low)
        team_sync.push(low["root"], now=True)
        time.sleep(1.1)
        mark(high, "reopen")
        gone = len(archived(high)), len(archived(low))
        round_((high, ada, low, high, ada, low, ada))
        end = {k: sha(progress(w, 2, "Fern")) for k, w in (("ada", ada), ("low", low), ("high", high))}
        said = {k: sorted(c["kept"] for c in team_sync.status(w["root"])["clashes"])
                for k, w in (("ada", ada), ("low", low), ("high", high))}
        check("474: the winner's re-send carrying what the loser's later edit was made on is no new crossing, and the "
              "edit goes out and ends on all three",
              len(set(end.values())) == 1 and end["ada"] == sha(progress(high, 2, "Fern"))
              and progress(high, 2, "Fern").read_text(encoding="utf-8") not in (low_text, high_text)
              and (len(archived(high)), len(archived(low))) == gone, json.dumps({"ends": len(set(end.values())), "new": progress(high, 2, "Fern").read_text(encoding="utf-8") not in (low_text, high_text), "archives": gone, "now": (len(archived(high)), len(archived(low))), "high_is": "bo" if high is bo else "bo2"}))
        check("474: the tie says so on both of Bo's computers and the lead's page has none",
              said["ada"] == [] and said["low"] == ["yours"] and said["high"] == ["theirs"], json.dumps(said))

        # 6b. the same tie, and the loser sends its edit of the winner's copy before the winner's re-send has gone
        # (lid shut, no connection): the winner takes the edit, which is made on its own copy, and nothing is put aside
        time.sleep(1.1)
        mark(low, "mark")
        time.sleep(1.1)
        mark(high, "mark")
        for who in (low, high):
            at(who)
            team_sync.push(who["root"], now=True)
        for who in (ada, low, high):
            at(who)
            team_sync.pull(who["root"])
        time.sleep(1.1)
        mark(high, "reopen")
        at(high)
        team_sync.push(high["root"], now=True)
        edit_text = progress(high, 2, "Fern").read_text(encoding="utf-8")
        aside_low = len(archived(low))
        at(low)
        team_sync.pull(low["root"])
        took = progress(low, 2, "Fern").read_text(encoding="utf-8") == edit_text
        round_((low, ada, high, low, ada, high))
        final = {k: progress(w, 2, "Fern").read_text(encoding="utf-8") for k, w in (("ada", ada), ("low", low), ("high", high))}
        check("474: the winner's re-send not yet gone, the loser's edit of the winner's copy reaches the winner and "
              "is live on all three, nothing set aside on the winner",
              took and set(final.values()) == {edit_text} and len(archived(low)) == aside_low,
              json.dumps({"took": took, "same": len(set(final.values())), "live": edit_text in final.values(),
                          "aside": [aside_low, len(archived(low))]}))

        # 8. the GETs board with the lead's two Macs
        gets_path = ada["root"] / "idiograph-gets.json"
        ada2 = install(scratch, "ada2", "Pond walkers, Ada's laptop")
        own = call(ada, op="invite", own=True)
        call(ada2, op="join", words=own["link"], name="Ada")
        call(ada, op="admit", invite=own["invite"], match=True)
        call(ada2, op="joined", invite=own["invite"])
        round_((ada, ada2, bo, bo2, ada, ada2, bo, bo2))
        first = sha(ada2["root"] / "idiograph-gets.json") == sha(gets_path)

        def edit_gets(who, text):
            f = who["root"] / "idiograph-gets.json"
            doc = json.loads(f.read_text(encoding="utf-8"))
            doc["note474"] = text
            f.write_text(json.dumps(doc), encoding="utf-8")

        time.sleep(1.1)
        edit_gets(ada, "from the lead's first Mac")
        edit_gets(ada2, "from the lead's second Mac")
        round_((ada, ada2, bo, bo2, ada, ada2, bo, bo2, ada, ada2))
        ends = {k: sha(w["root"] / "idiograph-gets.json") for k, w in (("ada", ada), ("ada2", ada2), ("bo", bo), ("bo2", bo2))}
        notes = [json.loads((w["root"] / "idiograph-gets.json").read_text(encoding="utf-8")).get("note474") for w in (ada, ada2)]
        aside = []
        for w in (ada, ada2):
            folder = w["root"] / "_Archive"
            aside += [p.read_text(encoding="utf-8") for p in folder.glob("idiograph-gets*")] if folder.is_dir() else []
        both = "from the lead's first Mac" in "".join(aside + notes) and "from the lead's second Mac" in "".join(aside + notes)
        check("474: the lead's two Macs, a first copy reaching the second, then both changing the GETs board from one "
              "version: all four installs end on one copy, each Mac's work live or in an _Archive, and Bo's page silent",
              first and len(set(ends.values())) == 1 and both
              and [c for c in team_sync.status(bo["root"])["clashes"] if c["gets"]] == [] and any(team_sync.status(w["root"])["clashes"] for w in (ada, ada2)),
              json.dumps({"first": first, "ends": len(set(ends.values())), "notes": notes, "aside": [(json.loads(a).get("note474") if a.startswith("{") else a[:30]) for a in aside], "kept": [c["kept"] for w in (ada, ada2) for c in team_sync.status(w["root"])["clashes"]]}))
    finally:
        server_mod.CONFIG_PATH, server_mod.ROOT_OVERRIDE, team.DEVICE_PATH, transport.OVERRIDE = kept
