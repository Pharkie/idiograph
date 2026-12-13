"""Area 465: archived boards (archive, 13 December 2026, idg-9pk). Adam, comparing a participant's many boards: boards he
wants out of the way but not deleted. Archive is on a board's menu, PETs and GETs alike, and an agent's operation on the
command line and in the MCP server (`board archive` and `board unarchive`, `gets archive` and `gets unarchive`, tools
`board_archive`, `board_unarchive`, `gets_archive`, `gets_unarchive`). An archived board stays in the participant's file as
it was, with the time it was archived beside its name and note, and is left out of the main list, of the exports and of the
GETs' sources unless it is marked the Current board or named.

What is checked, on the demo made a project: archiving writes `archived` on the board and nothing else of what it holds, not
its `updated`; archiving the board on the canvas puts the board used most recently on it, and archiving the only active board
is refused with nothing written; Unarchive puts it back; a dry run writes nothing; the page's own save never puts a board's
`archived` back or takes it away; a copy of an archived board is active; `board list` says which boards are archived; the
same four operations as MCP tools; an export that names no board and the GETs' source do not take an archived board that is
on the canvas, and do when it is named or marked the Current board; and in the page in a real browser, the board picker
headed Active boards, the Archived section folded with its count, unfolded, a board chosen from it opening with the Archived
mark and Unarchive on its menu, and Archive off with one active board."""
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


def free_port() -> int:
    for port in range(9060, 9080):
        with socket.socket() as s:
            if s.connect_ex(("127.0.0.1", port)) != 0:
                return port
    raise RuntimeError("no free port from 9060 to 9079")


def make_project(base: Path, server_mod) -> tuple[Path, Path]:
    base.mkdir(parents=True, exist_ok=True)
    root = base / "Dogs"
    shutil.rmtree(root, ignore_errors=True)
    shipped = support.DEMO_SHIPPED
    for name in ("Juno", "Mabel", "Rowan"):
        (root / name / "Working").mkdir(parents=True)
        shutil.copy2(shipped / f"{name} - EN & ES.xlsx", root / name / f"{name} - EN & ES.xlsx")
        for side in (shipped / "Working").glob(f"{name} - *"):
            shutil.copy2(side, root / name / "Working" / side.name)
    shutil.copy2(shipped / "idiograph-gets.json", root / "idiograph-gets.json")
    (root / server_mod.PROJECT_FILE).write_text(json.dumps({
        "name": "Dogs, archive", "research_question": DEMO_QUESTION,
        "agents": {"allowed": True, "at": "2026-12-13T10:00:00+00:00"}}), encoding="utf-8")
    cfg = base / "config.json"
    cfg.write_text(json.dumps({"projects": [{"root": str(root)}], "interviewer": "Ada", "corpus": "", "gravity_reference": "",
                               "corpus_exclude": [], "updates_url": "http://127.0.0.1:9/updates",
                               "feedback_url": "http://127.0.0.1:9/feedback"}), encoding="utf-8")
    return root, cfg


def test_archive(scratch: Path):
    print("\n465. Archived boards: Archive and Unarchive on the board menu and as agents' operations, the picker's Active "
          "boards and Archived section, nothing on a board changing (archive, 13 December 2026)")
    import agent_changes
    import agent_log
    import cli
    import idiograph_cli as cli_mod
    import gets as gets_mod
    import idiograph_routes as routes
    import mcp_server
    import server as server_mod
    import themes

    base = scratch / "archive-465"
    shutil.rmtree(base, ignore_errors=True)
    root, config_file = make_project(base, server_mod)
    log = base / "agent-log.json"
    was = (server_mod.ROOT_OVERRIDE, server_mod.CONFIG_PATH)
    kept = (agent_changes.ALL_OPS, os.environ.get(agent_log.PLACE))
    agent_changes.ALL_OPS = None
    os.environ[agent_log.PLACE] = str(log)
    book = next((root / "Rowan").glob("*.xlsx"))
    gets_path = root / "idiograph-gets.json"

    def run(*args, tool="Claude Code"):
        given = ["--config", str(config_file), "--root", str(root), "--json", *args]
        if tool is not None:
            given += ["--tool", tool]
        code, out, err = cli.run(given)
        return code, (support.plain(json.loads(out)) if out.strip() else {}), err + (out if code else "")

    def pets() -> dict:
        return json.loads(themes.themes_path(book).read_text(encoding="utf-8"))

    def gets() -> dict:
        return json.loads(gets_path.read_text(encoding="utf-8"))

    def board_of(data: dict, name: str) -> dict:
        return next(b for b in data["boards"] if b["name"] == name)

    def held(b: dict) -> dict:
        """A board as it is kept less the one key archiving may write."""
        return {k: v for k, v in b.items() if k != "archived"}

    try:
        # ── 1. PETs: three boards, a canvas history, an archive of the board on the canvas
        for name in ("Board two", "Board three"):
            run("board", "fresh", "Rowan", "--name", name, "--note", "Make it")
        one = pets()["boards"][0]["name"]
        ids = {b["name"]: b["id"] for b in pets()["boards"]}
        run("board", "canvas", "Rowan", ids["Board two"], "--note", "Look")
        run("board", "canvas", "Rowan", ids["Board three"], "--note", "Look")
        run("board", "canvas", "Rowan", ids[one], "--note", "Look")
        before = pets()
        code, dry, err = run("board", "archive", "Rowan", ids[one], "--dry-run")
        check("465: a dry run of board archive writes nothing and says which board comes onto the canvas",
              code == 0 and pets() == before and dry.get("dry_run") and "Board three" in dry.get("said", ""), err + json.dumps(dry)[:300])
        code, out, err = run("board", "archive", "Rowan", ids["Board two"], "--note", "Tidy")
        two = board_of(pets(), "Board two")
        check("465: board archive writes the time on the board, and what the board holds, its updated and the canvas stay",
              code == 0 and two.get("archived") and held(two) == held(board_of(before, "Board two"))
              and pets()["current"] == ids[one], err + json.dumps(out)[:200])
        code, out, err = run("board", "archive", "Rowan", ids[one], "--note", "Tidy")
        after = pets()
        check("465: archiving the board on the canvas puts the most recently used active board on it, and says so",
              code == 0 and after["current"] == ids["Board three"] and board_of(after, one).get("archived")
              and "Board three" in out.get("said", "") and out.get("canvas") == "Board three", err + json.dumps(out)[:300])
        code, out, err = run("board", "archive", "Rowan", ids["Board three"], "--note", "Tidy")
        check("465: archiving the only active board is refused and nothing is written", code != 0 and pets() == after, err)
        code, out, err = run("board", "archive", "Rowan", ids["Board two"], "--note", "Tidy")
        check("465: archiving a board archived already changes nothing", code == 0 and not out.get("changed") and pets() == after, err)
        code, out, err = run("board", "list", "Rowan", tool=None)
        listed = {b["name"]: b["archived"] for b in out.get("boards", [])}
        check("465: board list says which boards are archived",
              code == 0 and bool(listed.get(one)) and bool(listed.get("Board two")) and listed.get("Board three") is False, listed)
        code, out, err = run("board", "unarchive", "Rowan", ids["Board two"], "--note", "Back")
        back = board_of(pets(), "Board two")
        check("465: board unarchive takes the key off and leaves what the board holds as it was",
              code == 0 and "archived" not in back and held(back) == held(board_of(before, "Board two")), err)
        run("board", "duplicate", "Rowan", ids[one], "--name", "Copy of the archived", "--note", "Copy")
        check("465: a copy of an archived board is active", "archived" not in board_of(pets(), "Copy of the archived"), "")

        # ── 2. the page's own save never puts back or takes away the key
        server_mod.ROOT_OVERRIDE, server_mod.CONFIG_PATH = str(root), config_file
        path = str(book)

        def page_of(name: str, **more) -> dict:
            raw = board_of(pets(), name)
            sent = themes.normalise(raw)
            sent["v"] = themes.board_version(raw)
            sent.pop("archived", None)
            sent.update(more)
            return sent

        routes.api_themes_save({"workbook": path, "version": page_of(one)})
        check("465: a save from a page that sent no archived leaves the board archived", bool(board_of(pets(), one).get("archived")), "")
        routes.api_themes_save({"workbook": path, "version": page_of("Board two", archived="2000-01-01T00:00:00+00:00")})
        check("465: a save from a page that sends archived on an active board does not archive it",
              "archived" not in board_of(pets(), "Board two"), "")
        st = routes.api_themes_versions({"workbook": path, "op": "switch", "id": ids[one]})
        check("465: the board on the canvas carries archived in its summary, and so does the list",
              bool(st["version"].get("archived")) and any(v.get("archived") for v in st["versions"]), st["version"].get("archived"))
        st = routes.api_themes_versions({"workbook": path, "op": "unarchive", "id": ids[one]})
        check("465: the page's own Unarchive op answers the board active", not st["version"].get("archived") and st["current"] == ids[one], "")
        st = routes.api_themes_versions({"workbook": path, "op": "archive", "id": ids[one]})
        check("465: the page's own Archive op, the route the board menu sends, archives and hands the canvas on",
              bool(board_of(pets(), one).get("archived")) and st["current"] != ids[one] and st["version"]["id"] == st["current"], st["current"])

        # ── 3. exports and sources leave an archived board out unless chosen
        data = pets()
        data["current"] = ids[one]
        data.pop("chosen", None)
        used = themes.pick_version(data)
        check("465: an export that names no board takes the most recently used active board when the one on the canvas is "
              "archived, never an archived one", used and not themes.archived_of(used), used and used.get("name"))
        named = themes.pick_version(data, ids[one])
        check("465: an archived board is exported when it is named", named and named["id"] == ids[one], "")
        data.pop("chosen", None)
        data.pop("complete", None)
        src, _ = gets_mod.source_board(data)
        check("465: the GETs' source is not an archived board that happens to be on the canvas",
              src is not None and not themes.archived_of(src), src and src.get("name"))
        data["chosen"] = ids[one]
        src, _ = gets_mod.source_board(data)
        check("465: the GETs' source is an archived board when it is the one marked Current",
              src is not None and src["id"] == ids[one], src and src.get("name"))

        # ── 3b. review fixes: delete, the Current mark and the agents' default board
        data = pets()
        act = [b for b in data["boards"] if not b.get("archived")]
        for b in act[1:]:
            routes.api_themes_versions({"workbook": path, "op": "archive", "id": b["id"]})
        data = pets()
        lone = next(b for b in data["boards"] if not b.get("archived"))
        routes.api_themes_versions({"workbook": path, "op": "switch", "id": lone["id"]})
        failed = False
        try:
            routes.api_themes_versions({"workbook": path, "op": "delete", "id": lone["id"]})
        except Exception:
            failed = True
        check("465: the only active board cannot be deleted while archived boards remain, nothing written",
              failed and any(b["id"] == lone["id"] for b in pets()["boards"]), "")
        other = next(b for b in pets()["boards"] if b["id"] != lone["id"])
        routes.api_themes_versions({"workbook": path, "op": "unarchive", "id": other["id"]})
        third = next(b for b in pets()["boards"] if b["id"] not in (lone["id"], other["id"]))
        routes.api_themes_versions({"workbook": path, "op": "switch", "id": other["id"]})
        routes.api_themes_versions({"workbook": path, "op": "switch", "id": lone["id"]})
        routes.api_themes_versions({"workbook": path, "op": "delete", "id": lone["id"]})
        check("465: deleting the board on the canvas hands it to the board before it as always, or the nearest active one, never an archived one",
              pets()["current"] == other["id"], pets()["current"])
        d = pets()
        d["current"] = third["id"]
        d.pop("chosen", None)
        check("465: an export that names no board follows the Current mark, even archived, and the agents' default board skips an archived canvas board",
              themes.pick_version(dict(d, chosen=third["id"]))["id"] == third["id"]
              and themes.usable_version(d)["id"] == other["id"]
              and cli_mod.pick_board(d, None)["id"] == other["id"], "")
        routes.api_themes_versions({"workbook": path, "op": "unarchive", "id": third["id"]})
        # ── 4. GETs
        gdata = gets()
        run("gets", "fresh", "--name", "GETs two", "--note", "Make it")
        gtwo = board_of(gets(), "GETs two")["id"]
        gfirst = gdata["boards"][0]["id"]
        gnow = gets()
        code, out, err = run("gets", "archive", gtwo, "--note", "Tidy")
        gafter = gets()
        check("465: gets archive writes the time on the GETs board and leaves the canvas where it was",
              code == 0 and board_of(gafter, "GETs two").get("archived") and gafter["current"] == gnow["current"],
              err + json.dumps(out)[:200])
        code, out, err = run("gets", "archive", gfirst, "--note", "Tidy")
        check("465: archiving the only active GETs board is refused", code != 0 and gets() == gafter, err)
        code, out, err = run("gets", "unarchive", gtwo, "--note", "Back")
        check("465: gets unarchive puts it back", code == 0 and "archived" not in board_of(gets(), "GETs two"), err)
        run("gets", "canvas", gtwo, "--note", "Look")
        code, out, err = run("gets", "archive", gtwo, "--note", "Tidy")
        check("465: archiving the GETs board on the canvas puts the most recently used active board on it",
              code == 0 and gets()["current"] == gfirst and out.get("canvas"), err + json.dumps(out)[:200])
        st = routes.api_gets_ops({"workbook": path, "op": "unarchive", "id": gtwo})
        check("465: the GETs screen's own Unarchive op answers each board's state", not any(v.get("archived") for v in st["versions"]), "")
        st = routes.api_gets_ops({"workbook": path, "op": "archive", "id": gtwo})
        check("465: and its Archive op answers it", any(v.get("archived") for v in st["versions"]), "")
        routes.api_gets_ops({"workbook": path, "op": "unarchive", "id": gtwo})

        # ── 5. MCP
        mcp = mcp_server.Server(root=str(root), config=str(config_file))
        tools = ("board_archive", "board_unarchive", "gets_archive", "gets_unarchive")
        check("465: the MCP server has the four tools", all(t in mcp.by_name for t in tools), [t for t in tools if t not in mcp.by_name])
        said = lambda res: support.plain(res.get("structuredContent") or {}) if not res.get("isError") else {}
        cur = pets()["current"]
        victim = next(b for b in pets()["boards"] if b["id"] != cur and not b.get("archived"))
        out = said(mcp.call(mcp.by_name["board_archive"], {"case": "Rowan", "board": victim["id"], "request": "Tidy"}))
        archived_now = bool(next(b for b in pets()["boards"] if b["id"] == victim["id"]).get("archived"))
        out2 = said(mcp.call(mcp.by_name["board_unarchive"], {"case": "Rowan", "board": victim["id"], "request": "Back"}))
        check("465: MCP's board_archive archives and board_unarchive brings back",
              archived_now and not next(b for b in pets()["boards"] if b["id"] == victim["id"]).get("archived"), [out, out2])
        said(mcp.call(mcp.by_name["gets_archive"], {"board": gtwo, "request": "Tidy"}))
        on = bool(board_of(gets(), "GETs two").get("archived"))
        said(mcp.call(mcp.by_name["gets_unarchive"], {"board": gtwo, "request": "Back"}))
        check("465: MCP's gets_archive and gets_unarchive archive and bring back", on and "archived" not in board_of(gets(), "GETs two"), "")
    finally:
        server_mod.ROOT_OVERRIDE, server_mod.CONFIG_PATH = was
        agent_changes.ALL_OPS = kept[0]
        if kept[1] is None:
            os.environ.pop(agent_log.PLACE, None)
        else:
            os.environ[agent_log.PLACE] = kept[1]
        agent_log.flush()

    # ── 6. the picker in a real browser
    exe = support.browser()
    node = shutil.which("node")
    if not node or not exe or not support.source("packaging/motion/chrome.mjs").is_file():
        skip("465: the board picker in a real browser", "no node or no Chrome, Chromium, Brave or Edge on this computer")
        return
    root, cfg = make_project(base / "page", server_mod)
    home = base / "home"
    (home / "Documents").mkdir(parents=True)
    port = free_port()
    env = dict(os.environ, HOME=str(home), USERPROFILE=str(home), IDIOGRAPH_STAY_OPEN="1", IDIOGRAPH_CHROME=str(exe))
    logf = (base / "server.log").open("w", encoding="utf-8")
    server = subprocess.Popen([support.sys.executable, str(support.source("server.py")), "--port", str(port), "--no-browser",
                               "--root", str(root), "--config", str(cfg)], env=env, stdout=logf, stderr=logf)
    try:
        import time
        import urllib.request
        for _ in range(60):
            try:
                urllib.request.urlopen(f"http://127.0.0.1:{port}/", timeout=2).read(10)
                break
            except OSError:
                time.sleep(0.5)
        argv = [node, str(support.source("tests/areas/a465_archive.mjs")), f"http://127.0.0.1:{port}/"]
        if os.environ.get("ARCHIVE_SHOT"):
            argv.append(os.environ["ARCHIVE_SHOT"])
        ran = support.run_browser(argv, timeout=200)
        try:
            s = json.loads(ran.stdout.strip().splitlines()[-1])
        except (ValueError, IndexError):
            check("465: the page in a real browser runs", False, (ran.stdout + ran.stderr)[-900:])
            return
    finally:
        server.terminate()
        try:
            server.wait(timeout=10)
        except subprocess.TimeoutExpired:
            server.kill()
        logf.close()
    if s.get("hung"):
        check("465: the page in a real browser runs to the end", False, {k: s.get(k) for k in ("step", "out")})
        return
    check("465: the board picker is headed Active boards and has no Archived section while nothing is archived",
          s["head"] == "Active boards" and s["fold0"] is None, {k: s.get(k) for k in ("head", "fold0")})
    check("465: Archive is on with boards to spare", s["onMany"], s.get("onMany"))
    check("465: Archive on the board on the canvas puts another active board on it and says so",
          s["movedTo"] and s["movedTo"] != s["firstName"] and "archived" in s["toast"].lower(),
          {k: s.get(k) for k in ("movedTo", "firstName", "toast")})
    check("465: the picker then lists the active boards, the Archived section folded with its count, the archived boards not shown",
          s["fold1"] == "Archived boards (2)" and s["foldedOpen"] is False and s["listed1"] == s["activeNames"] and s["marksFolded"] == 0,
          {k: s.get(k) for k in ("fold1", "foldedOpen", "listed1", "activeNames", "marksFolded")})
    check("465: Archive is off when one active board is left", s["offOne"], s.get("offOne"))
    check("465: unfolded, it lists the archived boards, each with its Unarchive control",
          s["unfolded"] and s["marksOpen"] == 2 and s["archivedListed"] == s["archivedNames"],
          {k: s.get(k) for k in ("unfolded", "marksOpen", "archivedListed", "archivedNames")})
    check("465: an archived board chosen opens as normal, with the open tick and Unarchive on its row and no Archive",
          s["opened"] == s["archivedNames"][0] and s["hasUnarchive"] and not s["hasArchive"] and s["tickedMark"],
          {k: s.get(k) for k in ("opened", "hasUnarchive", "hasArchive", "tickedMark")})
    check("465: Unarchive brings it back to the active boards and the count drops",
          s["afterUn"]["fold"] == "Archived boards (1)" and s["archivedNames"][0] in s["afterUn"]["active"], s["afterUn"])
    check("465: the page threw nothing", not s["errors"], s["errors"])
