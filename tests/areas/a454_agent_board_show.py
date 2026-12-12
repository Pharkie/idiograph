"""Area 454: an agent's new board or copy leaves the researcher's canvas where it was, unless it asks (agentshow,
12 December 2026). A researcher who groups a participant blind before looking at an agent's boards had an agent's
`board duplicate` put the copy on the canvas of their open app, showing them the agent's grouping.

What is checked, on the demo made a project: with a board on the canvas, an agent's `board duplicate`, `board fresh`
and `board new` leave it there and leave the Current board as it was, and with `--show` the new board is the one on the
canvas; the same for `gets duplicate` and `gets fresh`; MCP's `show` does what `--show` does; the page's own New board
and Duplicate, PETs and GETs, still open the new board; and a dry run still writes nothing."""
from __future__ import annotations

import json
import os
import shutil
from pathlib import Path

from .support import check
from . import support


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
        tools = ("board_duplicate", "board_fresh", "board_new", "board_import", "gets_fresh", "gets_duplicate", "gets_import")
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
    finally:
        server_mod.ROOT_OVERRIDE, server_mod.CONFIG_PATH = was
        agent_changes.ALL_OPS = kept[0]
        if kept[1] is None:
            os.environ.pop(agent_log.PLACE, None)
        else:
            os.environ[agent_log.PLACE] = kept[1]
        agent_log.flush()
