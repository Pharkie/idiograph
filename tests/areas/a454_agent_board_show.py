"""Area 454: an agent's new board or copy leaves the researcher's canvas where it was, unless it asks (agentshow,
12 December 2026). A researcher who groups a participant blind before looking at an agent's boards had an agent's
`board duplicate` put the copy on the canvas of their open app, showing them the agent's grouping.

What is checked, on the demo made a project: with a board on the canvas, an agent's `board duplicate`, `board fresh`
and `board new` leave it there and leave the Current board as it was, and with `--show` the new board is the one on the
canvas; the same for `gets duplicate` and `gets fresh`; MCP's `show` does what `--show` does; the page's own New board
and Duplicate, PETs and GETs, still open the new board; and a dry run still writes nothing. Each import an agent can
make, `qdpx --pets` and MCP's `import_qdpx` (PETs, GETs, LPETs, LGETs and a thematic analysis's Themes, from a .qdpx
the check exports from a demo), `board import` and `gets import`, leaves every open board on the canvas and puts the
imported one there with `--show` (MCP `show`)."""
from __future__ import annotations

import csv
import io
import json
import os
import shutil
from pathlib import Path

from .support import check
from . import support


AGENTS = {"allowed": True, "at": "2026-12-22T09:00:00+00:00"}


def boards_on_disk(root: Path) -> dict:
    """Every file of boards under a project, by its path from the root: the board on its canvas, its Current board
    and each board's id."""
    found = {}
    for path in sorted(root.rglob("*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(data, dict) and isinstance(data.get("boards"), list):
            found[path.relative_to(root).as_posix()] = (str(data.get("current")), data.get("chosen"),
                                                       [str(b.get("id")) for b in data["boards"]])
    return found


def kind_of(name: str) -> str:
    """What the boards in a file are."""
    if name == "idiograph-gets.json":
        return "GETs"
    if name == "idiograph-lgets.json":
        return "LGETs"
    return "LPETs" if name.endswith(".lpets.json") else "PETs"


def canvases_check(label: str, before: dict, after: dict, kinds: set, show: bool, err: str = ""):
    """Every kind named gained a board, and with `show` it is the board on the canvas of each file that gained one,
    every file that was there keeping its Current board; without it every file keeps the board that was on its canvas and its Current board (a new file opens on its own
    empty Board 1, never the imported board)."""
    grew, wrong = set(), []
    for name, (current, chosen, ids) in after.items():
        was_current, was_chosen, was_ids = before.get(name, ("", None, []))
        new = [i for i in ids if i not in was_ids]
        if name not in before and len(new) > 1:
            new = new[1:]  # Board 1, the empty one an open offers, seeded beside the imported board
        if not new:
            if current != was_current and name in before:
                wrong.append(f"{name} moved to {current} with no board added")
            continue
        grew.add(kind_of(name))
        if show:
            if current != new[-1]:
                wrong.append(f"{name} has {current} on the canvas, not the imported {new[-1]}")
            if name in before and chosen != was_chosen:
                wrong.append(f"{name} had Current {was_chosen} and has {chosen}")
        elif current in new or (name in before and (current != was_current or chosen != was_chosen)):
            wrong.append(f"{name} was on {was_current} and is on {current}, Current {was_chosen} now {chosen}")
    check(label, grew >= kinds and not wrong and not [n for n in before if n not in after],
          f"{err} grew {sorted(grew)} {wrong}"[:600])


def imports_leave_canvas(base: Path, config_file: Path):
    """Each import an agent can make, on a project whose researcher has boards open."""
    import cli
    import make_demo
    import mcp_server

    def project(name: str, demo: Path) -> Path:
        root = base / name
        shutil.rmtree(root, ignore_errors=True)
        (root / "Imports").mkdir(parents=True)
        held = json.loads((demo / "idiograph-project.json").read_text(encoding="utf-8"))
        held["agents"] = AGENTS
        (root / "idiograph-project.json").write_text(json.dumps(held), encoding="utf-8")
        make_demo.fill(demo / "pristine", root)
        return root

    def run(root: Path, *args):
        code, out, err = cli.run(["--config", str(config_file), "--root", str(root), "--json", *args,
                                  "--tool", "Claude Code"])
        return code, (support.plain(json.loads(out)) if out.strip() else {}), err + (out if code else "")

    # ── a .qdpx of each demo. Brought in once into a new project, the researcher has boards open (a demo's own folders
    # are not numbered, so an import cannot join them). IPA makes PETs and GETs, brought in again as a second
    # interview of the same participants, who have PETs open. The longitudinal demo makes PETs, LPETs and LGETs and
    # thematic analysis Themes, brought in again as other participants, the project's LGETs or Themes board open
    # (a joining interview makes no LPETs, LGETs or Themes draft, idg-x9vr). IPA's second interview makes no GETs
    # either, those participants' own PETs board being the one GETs take, so it also comes in as other participants:
    # with --show the imported board is their only one and a GETs draft is made, and without it the Board 1 their
    # import keeps is what GETs take, so the open GETs board must still be the one on the canvas.
    demo = support.source("demo")
    for label, source, kinds in (("IPA", demo, {"PETs"}), ("longitudinal", demo / "lipa", {"PETs", "LPETs", "LGETs"}),
                                 ("thematic analysis", demo / "ta", {"GETs"})):
        package = base / f"{label}.qdpx"
        code, _, err = run(project(f"{label} out", source), "project", "export-qdpx", "--to", str(package))
        check(f"454: the {label} demo goes out as a .qdpx", code == 0 and package.is_file(), err)
        held = json.loads((source / "idiograph-project.json").read_text(encoding="utf-8"))
        opened = base / f"{label} open"
        shutil.rmtree(opened, ignore_errors=True)
        (opened / "Imports").mkdir(parents=True)
        (opened / "idiograph-project.json").write_text(json.dumps(
            {k: held[k] for k in ("name", "method", "timepoints") if k in held} | {"agents": AGENTS}), encoding="utf-8")
        shutil.copy2(package, opened / "Imports" / "trip.qdpx")
        code, dry, err = run(opened, "qdpx", "Imports/trip.qdpx", "--dry-run")

        def rows(again: bool, renamed: bool = False) -> list[dict]:
            out, others = [], {}
            for s in dry.get("sources") or []:
                who, _, sheet = s["name"].partition(" - ")
                row = {"source": s["source"], "pseudonym": who, "interview": "Again" if again else "First"}
                if label == "longitudinal":
                    tp = sheet if sheet[:1] == "T" and sheet[1:].isdigit() else "T1"
                    row.update(timepoint=tp, interview=f"{row['interview']} {tp[1:]}")
                if again and (renamed or label != "IPA"):
                    others.setdefault(who, ("Wren", "Hazel", "Sorrel", "Ash")[len(others)])
                    row["pseudonym"] = others[who]
                out.append(row)
            return out

        def spec(again: bool, renamed: bool = False) -> str:
            return ",".join(f"{r['source']}={r['pseudonym']}::{r.get('timepoint', '')}:{r['interview']}"
                            for r in rows(again, renamed))

        if label != "IPA":  # IPA's first import makes no GETs
            root = base / f"{label} first"
            shutil.rmtree(root, ignore_errors=True)
            shutil.copytree(opened, root)
            code, _, err = run(root, "qdpx", "Imports/trip.qdpx", "--sources", spec(False), "--pets", "--note", "First")
            family = {n: v for n, v in boards_on_disk(root).items() if kind_of(n) != "PETs"}
            names = {kind_of(n) for n in family}
            said = "also marks the imported board Current, while the empty Board 1 stays on the canvas"
            check(f"454: the {label} demo's first qdpx makes the imported GETs-family board Current and keeps Board 1 on "
                  "the canvas, as docs/agents.md says",
                  code == 0 and names == ({"LPETs", "LGETs"} if label == "longitudinal" else {"GETs"})
                  and all(len(ids) == 2 and current == ids[0] and chosen == ids[1] for current, chosen, ids in family.values())
                  and said in " ".join(support.source("docs/agents.md").read_text(encoding="utf-8").split()),
                  f"{err} {family}"[:600])
        code, _, err = run(opened, "qdpx", "Imports/trip.qdpx", "--sources", spec(False), "--pets", "--show", "--note", "First")
        check(f"454: the {label} demo comes into a new project, whose boards are then open",
              code == 0 and boards_on_disk(opened), err)
        ways = [("qdpx", False, False), ("qdpx --show", True, False), ("MCP import_qdpx", False, False),
                ("MCP import_qdpx with show", True, False)]
        if label == "IPA":
            ways += [(way, show, True) for way, show, _ in ways]
        if label == "IPA":
            check("454: the IPA project has a GETs board open before its second imports",
                  "idiograph-gets.json" in boards_on_disk(opened), str(list(boards_on_disk(opened))))
        for way, show, renamed in ways:
            root = base / f"{label} in"
            shutil.rmtree(root, ignore_errors=True)
            shutil.copytree(opened, root)
            before = boards_on_disk(root)
            if way.startswith("MCP"):
                mcp = mcp_server.Server(root=str(root), config=str(config_file))
                res = mcp.call(mcp.by_name["import_qdpx"], {"file": "Imports/trip.qdpx", "sources": rows(True, renamed),
                                                            "pets": True, "request": "Bring it in",
                                                            **({"show": True} if show else {})})
                code, err = int(bool(res.get("isError"))), json.dumps(res)[:300]
            else:
                code, _, err = run(root, "qdpx", "Imports/trip.qdpx", "--sources", spec(True, renamed), "--pets", "--note",
                                   "Bring it in", *(["--show"] if show else []))
            made = kinds | ({"GETs"} if renamed and show else set())
            what = "Themes" if label == "thematic analysis" else ", ".join(sorted(made))
            canvases_check(f"454: {way} of the {label} demo ({what}{', as other participants' if renamed else ''}) "
                           + ("puts each imported board on the canvas" if show else "leaves each open board on the canvas"),
                           before, boards_on_disk(root), made, show, err if code else "")

    # ── the researcher's own tables: board import (PETs) and gets import (LPETs)
    import themes

    first = themes.read_cards(next((demo / "pristine").glob("Rowan*.xlsx")))["cards"][0]["text"]
    table = io.StringIO()
    csv.writer(table).writerows([["PET", "Sub-theme", "Experiential statements", "Location", "Quote"],
                                 ["Walking together", "", first, "", ""]])
    table = table.getvalue()
    lpets = "LPET,T1,T2,T3\n\"Growing into it\nA plot becomes theirs\",alone,neighbours,at home\n"
    for way, demo_root, text, command, kinds in (
            ("board import", demo, table, ["board", "import", "Rowan"], {"PETs"}),
            ("gets import", demo / "lipa", lpets, ["gets", "import", "--lpets", "Arlo"], {"LPETs"})):
        for show in (False, True):
            root = project("table in", demo_root)
            (root / "Imports" / "table.csv").write_text(text, encoding="utf-8")
            before = boards_on_disk(root)
            file = ["--from", "Imports/table.csv"]
            code, _, err = run(root, *command, *file, "--note", "From my table", *(["--show"] if show else []))
            canvases_check(f"454: {way}" + (" --show puts the imported board on the canvas" if show else
                                             " leaves the board that was on the canvas there and makes its own"),
                           before, boards_on_disk(root), kinds, show, err if code else "")


def test_agent_board_show(scratch: Path):
    print("\n454. An agent's new board or copy leaves the canvas on the board that was open, --show and MCP's show put it "
          "there, and the page's own New board and Duplicate still open the new board (agentshow, 12 December)")
    import agent_changes
    import agent_log
    import cli
    import idiograph_routes as routes
    import mcp_server
    import server as server_mod
    import themes

    base = scratch / "agent-board-show-454"
    shutil.rmtree(base, ignore_errors=True)
    root = base / "Dogs at home"
    root.mkdir(parents=True)
    (root / server_mod.PROJECT_FILE).write_text(json.dumps({
        "name": "Dogs at home", "research_question": support.DEMO_QUESTION,
        "agents": {"allowed": True, "at": "2026-12-12T09:00:00+00:00"}}), encoding="utf-8")
    shipped = support.DEMO_SHIPPED
    for book in sorted(shipped.glob("*.xlsx")):
        who = book.name.split(" - ")[0]
        (root / who / "Working").mkdir(parents=True)
        shutil.copy2(book, root / who / book.name)
        for side in sorted((shipped / "Working").glob(f"{book.stem}.*")):
            shutil.copy2(side, root / who / "Working" / side.name)
    shutil.copy2(shipped / "idiograph-gets.json", root / "idiograph-gets.json")
    config_file = base / "config.json"
    config_file.write_text(json.dumps({"projects": [{"root": str(root)}], "interviewer": "Interviewer",
                                       "corpus": "", "gravity_reference": "", "corpus_exclude": []}), encoding="utf-8")
    log = base / "agent-log.json"
    was = (server_mod.ROOT_OVERRIDE, server_mod.CONFIG_PATH)
    kept = (agent_changes.ALL_OPS, os.environ.get(agent_log.PLACE))
    agent_changes.ALL_OPS = None
    os.environ[agent_log.PLACE] = str(log)

    def run(*args, tool="Claude Code"):
        given = ["--config", str(config_file), "--root", str(root), "--json", *args]
        if tool is not None:
            given += ["--tool", tool]
        code, out, err = cli.run(given)
        return code, (support.plain(json.loads(out)) if out.strip() else {}), err + (out if code else "")

    book = next((root / "Rowan").glob("*.xlsx"))
    gets_path = root / "idiograph-gets.json"

    def pets() -> dict:
        return json.loads(themes.themes_path(book).read_text(encoding="utf-8"))

    def gets() -> dict:
        return json.loads(gets_path.read_text(encoding="utf-8"))

    def canvas_of(data: dict) -> str:
        return str(data.get("current"))

    try:
        first = canvas_of(pets())
        chosen = pets().get("chosen")
        named = lambda data, name: next((b["id"] for b in data["boards"] if b["name"] == name), None)

        # ── 1. PETs: an agent's copy and new board leave the canvas and the Current board alone
        code, dry, err = run("board", "duplicate", "Rowan", first, "--name", "Agent copy", "--note", "Try a copy", "--dry-run")
        check("454: a dry run of board duplicate writes nothing and says the canvas stays",
              code == 0 and canvas_of(pets()) == first and named(pets(), "Agent copy") is None
              and "leave the canvas" in dry.get("said", ""), err + json.dumps(dry)[:200])
        code, out, err = run("board", "duplicate", "Rowan", first, "--name", "Agent copy", "--note", "Try a copy")
        check("454: an agent's board duplicate leaves the board that was on the canvas there, and the Current board as it was",
              code == 0 and named(pets(), "Agent copy") and canvas_of(pets()) == first and pets().get("chosen") == chosen
              and "not on the canvas" in out.get("said", ""), err + json.dumps(out)[:300])
        code, out, err = run("board", "fresh", "Rowan", "--name", "Agent fresh", "--note", "A clean board")
        check("454: an agent's board fresh leaves it there too",
              code == 0 and named(pets(), "Agent fresh") and canvas_of(pets()) == first and pets().get("chosen") == chosen, err)
        spec = base / "board.json"
        spec.write_text(json.dumps({"pets": [{"title": "Something to find out", "members": ["ES1", "ES2"]}]}), encoding="utf-8")
        code, out, err = run("board", "new", "Rowan", "--from", str(spec), "--note", "One PET")
        check("454: an agent's board new leaves it there too",
              code == 0 and out.get("id") and canvas_of(pets()) != out["id"] and canvas_of(pets()) == first, err + json.dumps(out)[:200])

        # ── 2. --show puts the new board on the canvas, as before
        code, out, err = run("board", "duplicate", "Rowan", first, "--name", "Shown copy", "--show", "--note", "Show it")
        shown_copy = named(pets(), "Shown copy")
        check("454: board duplicate --show puts the copy on the canvas", code == 0 and shown_copy and canvas_of(pets()) == shown_copy, err)
        run("board", "canvas", "Rowan", first, "--note", "Back to the first")
        code, out, err = run("board", "fresh", "Rowan", "--name", "Shown fresh", "--show", "--note", "Show it")
        check("454: board fresh --show puts the new board on the canvas",
              code == 0 and canvas_of(pets()) == named(pets(), "Shown fresh"), err)
        run("board", "canvas", "Rowan", first, "--note", "Back to the first")
        code, out, err = run("board", "new", "Rowan", "--from", str(spec), "--show", "--note", "One PET")
        check("454: board new --show puts the new board on the canvas", code == 0 and canvas_of(pets()) == out.get("id"), err)
        run("board", "canvas", "Rowan", first, "--note", "Back to the first")

        # ── 3. GETs
        gfirst = canvas_of(gets())
        code, out, err = run("gets", "duplicate", gfirst, "--name", "Agent GETs copy", "--note", "Try a copy")
        check("454: an agent's gets duplicate leaves the GETs board that was on the canvas there",
              code == 0 and named(gets(), "Agent GETs copy") and canvas_of(gets()) == gfirst, err + json.dumps(out)[:200])
        code, out, err = run("gets", "fresh", "--name", "Agent GETs fresh", "--note", "A clean board")
        check("454: an agent's gets fresh leaves it there too",
              code == 0 and named(gets(), "Agent GETs fresh") and canvas_of(gets()) == gfirst, err)
        code, out, err = run("gets", "duplicate", gfirst, "--name", "Shown GETs copy", "--show", "--note", "Show it")
        check("454: gets duplicate --show puts the copy on the canvas",
              code == 0 and canvas_of(gets()) == named(gets(), "Shown GETs copy"), err)
        run("gets", "canvas", gfirst, "--note", "Back to the first")
        code, out, err = run("gets", "fresh", "--name", "Shown GETs fresh", "--show", "--note", "Show it")
        check("454: gets fresh --show puts the new board on the canvas",
              code == 0 and canvas_of(gets()) == named(gets(), "Shown GETs fresh"), err)
        run("gets", "canvas", gfirst, "--note", "Back to the first")

        # ── 3b. a participant with no board yet: the agent's board comes beside the empty Board 1, which stays
        mabel = next((root / "Mabel").glob("*.xlsx"))
        themes.themes_path(mabel).unlink(missing_ok=True)
        code, out, err = run("board", "new", "Mabel", "--from", str(spec), "--note", "One PET")
        stored = json.loads(themes.themes_path(mabel).read_text(encoding="utf-8"))
        check("454: board new on a participant with no board seeds Board 1, keeps it on the canvas and puts the board beside it",
              code == 0 and [b["name"] for b in stored["boards"]][0] == "Board 1" and len(stored["boards"]) == 2
              and stored["current"] == stored["boards"][0]["id"] and out.get("name") == "Board 2", err + json.dumps(out)[:200])
        themes.themes_path(mabel).unlink()
        code, out, err = run("board", "new", "Mabel", "--from", str(spec), "--show", "--note", "One PET")
        stored = json.loads(themes.themes_path(mabel).read_text(encoding="utf-8"))
        check("454: with --show the board is the participant's first and on the canvas",
              code == 0 and len(stored["boards"]) == 1 and stored["current"] == stored["boards"][0]["id"], err)
        # a project with no GETs file: gets fresh keeps the first board, --show makes the one board
        gets_path.rename(base / "gets-aside.json")
        code, out, err = run("gets", "fresh", "--name", "Mine", "--note", "A clean board")
        check("454: gets fresh with no GETs file makes the first board and puts the board beside it, the first on the canvas",
              code == 0 and len(gets()["boards"]) == 2 and canvas_of(gets()) == gets()["boards"][0]["id"], err)
        gets_path.unlink()
        code, out, err = run("gets", "fresh", "--name", "Mine", "--show", "--note", "A clean board")
        check("454: gets fresh --show with no GETs file makes the one board", code == 0 and len(gets()["boards"]) == 1, err)
        gets_path.unlink()
        (base / "gets-aside.json").rename(gets_path)

        # ── 4. MCP's show
        mcp = mcp_server.Server(root=str(root), config=str(config_file))
        said = lambda res: support.plain(res.get("structuredContent") or {}) if not res.get("isError") else {}
        tools = ("board_duplicate", "board_fresh", "board_new", "board_import", "gets_fresh", "gets_duplicate", "gets_import",
                 "import_qdpx")
        missing = [t for t in tools if "show" not in (mcp.by_name[t]["inputSchema"].get("properties") or {})]
        check("454: every MCP tool that makes a board takes show", not missing, str(missing))
        said(mcp.call(mcp.by_name["board_duplicate"], {"case": "Rowan", "board": first, "name": "MCP copy",
                                                          "request": "Try a copy"}))
        stays = canvas_of(pets()) == first and named(pets(), "MCP copy")
        said(mcp.call(mcp.by_name["board_duplicate"], {"case": "Rowan", "board": first, "name": "MCP shown copy",
                                                          "show": True, "request": "Show it"}))
        check("454: MCP's board_duplicate leaves the canvas, and with show true puts the copy on it",
              stays and canvas_of(pets()) == named(pets(), "MCP shown copy"), "")
        run("board", "canvas", "Rowan", first, "--note", "Back to the first")

        # ── 5. the page's own New board and Duplicate (and the GETs screen's) still open the new board
        path = str(book)
        server_mod.ROOT_OVERRIDE, server_mod.CONFIG_PATH = str(root), config_file
        made = routes.api_themes_versions({"workbook": path, "op": "duplicate", "id": first})
        check("454: the page's own Duplicate opens the copy", canvas_of(pets()) != first and made.get("op") == "duplicate",
              json.dumps(made)[:200])
        before = canvas_of(pets())
        routes.api_themes_versions({"workbook": path, "op": "new"})
        check("454: the page's own New board opens the new board", canvas_of(pets()) != before, "")
        routes.api_themes_versions({"workbook": path, "op": "switch", "id": first})
        gbefore = canvas_of(gets())
        routes.api_gets_ops({"workbook": path, "op": "duplicate", "id": gbefore})
        gafter = canvas_of(gets())
        routes.api_gets_ops({"workbook": path, "op": "new"})
        check("454: the GETs screen's own Duplicate and New board open the new board",
              gafter != gbefore and canvas_of(gets()) != gafter, "")

        # ── 6. imports
        imports_leave_canvas(base / "imports", config_file)
    finally:
        server_mod.ROOT_OVERRIDE, server_mod.CONFIG_PATH = was
        agent_changes.ALL_OPS = kept[0]
        if kept[1] is None:
            os.environ.pop(agent_log.PLACE, None)
        else:
            os.environ[agent_log.PLACE] = kept[1]
        agent_log.flush()
