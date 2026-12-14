"""Area 476: archived boards in search and Copy to another board (archivesearch, 14 December 2026, idg-3ou). Adam ruled that
an archived board is still found by the search across boards, marked Archived, and that Copy to another board leaves it out,
for the page's menu and for the agents' `board copy` and `board_copy` alike, which refuse it plainly and write nothing.

What is checked, on the demo made a project with one board archived: Search finds the archived board's note on the command
line and in the page's own search route, marked Archived in where it is, and the same for a GETs board; the page's list of
boards a theme can be copied to leaves it out, the agents' copy into it is refused with the reason and nothing written, the
dry run included, and the MCP tool refuses it; after Unarchive the search no longer marks it, the page lists it and the copy
goes through."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import socket
from pathlib import Path

from . import support
from .support import check as said_check, skip, DEMO_QUESTION
from .a465_archive import make_project


def check(name, ok, detail=""):
    said_check(name, ok, json.dumps(detail, default=str)[:900])


def free_port() -> int:
    for port in range(9350, 9370):
        with socket.socket() as s:
            if s.connect_ex(("127.0.0.1", port)) != 0:
                return port
    raise RuntimeError("no free port from 9350 to 9369")


def test_archive_search(scratch: Path):
    print("\n476. Archived boards: search still finds them, marked Archived, and Copy to another board leaves them out "
          "(archivesearch, 14 December 2026)")
    import agent_changes
    import agent_log
    import cli
    import mcp_server
    import server as server_mod
    import themes

    base = scratch / "archive-476"
    shutil.rmtree(base, ignore_errors=True)
    root, config_file = make_project(base, server_mod)
    log = base / "agent-log.json"
    was = (server_mod.ROOT_OVERRIDE, server_mod.CONFIG_PATH)
    kept = (agent_changes.ALL_OPS, os.environ.get(agent_log.PLACE))
    agent_changes.ALL_OPS = None
    os.environ[agent_log.PLACE] = str(log)
    book = next((root / "Rowan").glob("*.xlsx"))

    def run(*args, tool="Claude Code"):
        given = ["--config", str(config_file), "--root", str(root), "--json", *args]
        if tool is not None:
            given += ["--tool", tool]
        code, out, err = cli.run(given)
        return code, (support.plain(json.loads(out)) if out.strip() else {}), err + (out if code else "")

    def pets() -> dict:
        return json.loads(themes.themes_path(book).read_text(encoding="utf-8"))

    try:
        server_mod.ROOT_OVERRIDE, server_mod.CONFIG_PATH = str(root), config_file
        run("board", "fresh", "Rowan", "--name", "Shelved board", "--note", "Make it")
        run("board", "fresh", "Rowan", "--name", "Spare board", "--note", "Make it")
        data = pets()
        ids = {b["name"]: b["id"] for b in data["boards"]}
        first = data["boards"][0]
        label = next((g["label"] for g in (first.get("groups") or []) if g.get("label")), "")
        check("476: the demo's first board has a label to copy", bool(label), first.get("name"))
        gid = next(g["id"] for g in first["groups"] if g.get("label"))
        path = str(book)
        import idiograph_routes as routes
        routes.api_themes_versions({"workbook": path, "op": "note", "id": ids["Shelved board"], "note": "zebrafinch marker"})

        def search(word):
            code, out, err = run("search", word, "--case", "Rowan", tool=None)
            return code, out, err

        def hits(word):
            code, out, err = search(word)
            return [h for h in out.get("hits", out.get("results", [])) if "zebrafinch" in json.dumps(h).lower()], err

        before, err = hits("zebrafinch")
        check("476: an active board's note is found and not marked Archived",
              len(before) == 1 and "Archived" not in before[0]["where"] and not before[0].get("archived"), (before, err))
        routes.api_themes_versions({"workbook": path, "op": "archive", "id": ids["Shelved board"]})
        after, err = hits("zebrafinch")
        check("476: the archived board's note is still found, marked Archived",
              len(after) == 1 and "Shelved board" in after[0]["where"] and "Archived" in after[0]["where"]
              and after[0].get("archived") is True, (after, err))
        with support.as_app("idiograph"):
            got = server_mod.api_search({"q": "zebrafinch", "scope": "case", "path": path})
        pg = [r for r in got["results"] if r["kind"] == "boardnote"]
        check("476: the page's search route carries the archived flag, which the page draws as the mark, and not in where",
              len(pg) == 1 and pg[0]["go"].get("archived") is True and "Archived" not in pg[0]["where"], pg)

        # Copy to: the page's list
        shown = (routes.api_themes_versions({"workbook": path, "op": "switch", "id": ids[first["name"]]})["versions"])
        check("476: the board list the page gets says which is archived",
              [v["name"] for v in shown if v.get("archived")] == ["Shelved board"], [v["name"] for v in shown])

        # Copy to: the agents' op
        code, out, err = run("board", "copy", "Rowan", first["id"], gid, "--to", ids["Shelved board"], "--note", "Copy")
        state = pets()
        check("476: board copy into an archived board is refused plainly and nothing is written",
              code != 0 and "archived" in err.lower() and "Unarchive" in err
              and not any(r for r in next(b for b in state["boards"] if b["id"] == ids["Shelved board"]).get("history", [])
                          if "copied" in str(r.get("name", ""))), err[:300])
        code, out, err = run("board", "copy", "Rowan", first["id"], gid, "--to", ids["Shelved board"], "--dry-run", "--note", "Copy")
        check("476: and so is its dry run", code != 0 and "archived" in err.lower(), err[:300])
        mcp = mcp_server.Server(root=str(root), config=str(config_file))
        res = mcp.call(mcp.by_name["board_copy"], {"case": "Rowan", "board": first["id"], "label": label,
                                                    "to": ids["Shelved board"], "request": "Copy"})
        check("476: the MCP tool board_copy refuses it too", bool(res.get("isError")) and "archived" in json.dumps(res).lower(), json.dumps(res)[:300])
        check("476: the archived board's file is as it was", pets() == state, "")

        # the board's own History back onto itself is not a copy to another board, archived or not
        run("board", "duplicate", "Rowan", first["id"], "--name", "Dup", "--note", "Copy")
        dup = next(b["id"] for b in pets()["boards"] if b["name"] == "Dup")
        code, out, err = run("board", "revision", "Rowan", dup, "--name", "Kept", "--note", "Keep")
        rev = (out.get("revision") or {}).get("id")
        dgid = next(g["id"] for g in next(b for b in pets()["boards"] if b["id"] == dup)["groups"] if g.get("label"))
        routes.api_themes_versions({"workbook": path, "op": "archive", "id": dup})
        code, out, err = run("board", "copy", "Rowan", dup, dgid, "--to", dup, "--revision", rev, "--note", "Back")
        check("476: a label from an archived board's History comes back onto that same board", code == 0, err[:300])
        dgid = next(g["id"] for g in next(b for b in pets()["boards"] if b["id"] == dup)["groups"] if g.get("label"))
        code, out, err = run("board", "copy", "Rowan", dup, dgid, "--to", dup, "--note", "Same")
        check("476: copying onto the same archived board with no History says it is already there, not that it is archived",
              code != 0 and "already" in err.lower() and "archived" not in err.lower(), err[:300])
        routes.api_themes_versions({"workbook": path, "op": "unarchive", "id": dup})
        # a GETs board
        run("gets", "fresh", "--name", "GETs shelf", "--note", "Make it")
        gid2 = next(b["id"] for b in json.loads((root / "idiograph-gets.json").read_text(encoding="utf-8"))["boards"] if b["name"] == "GETs shelf")
        routes.api_gets_ops({"workbook": path, "op": "note", "id": gid2, "note": "quokka marker"})
        def gethits():
            c, o, e = run("search", "quokka", tool=None)
            return [h for h in o.get("hits", o.get("results", [])) if "quokka" in json.dumps(h).lower()], e
        g0, e = gethits()
        check("476: a GETs board's note is found, not archived", len(g0) == 1 and not g0[0].get("archived"), (g0, e))
        routes.api_gets_ops({"workbook": path, "op": "archive", "id": gid2})
        g1, e = gethits()
        check("476: archived, the GETs board's note is found with the archived flag and the mark",
              len(g1) == 1 and g1[0].get("archived") is True and "Archived" in g1[0]["where"], (g1, e))
        routes.api_gets_ops({"workbook": path, "op": "unarchive", "id": gid2})
        routes.api_themes_versions({"workbook": path, "op": "unarchive", "id": ids["Shelved board"]})
        after, err = hits("zebrafinch")
        check("476: unarchived, the search no longer marks it", len(after) == 1 and "Archived" not in after[0]["where"], after)
        code, out, err = run("board", "copy", "Rowan", first["id"], gid, "--to", ids["Shelved board"], "--note", "Copy")
        check("476: unarchived, the copy goes through", code == 0, err[:300])
    finally:
        server_mod.ROOT_OVERRIDE, server_mod.CONFIG_PATH = was
        agent_changes.ALL_OPS = kept[0]
        if kept[1] is None:
            os.environ.pop(agent_log.PLACE, None)
        else:
            os.environ[agent_log.PLACE] = kept[1]
        agent_log.flush()

    # the page's Copy to list in a real browser
    exe = support.browser()
    node = shutil.which("node")
    if not node or not exe or not support.source("packaging/motion/chrome.mjs").is_file():
        skip("476: the Copy to list in a real browser", "no node or no Chrome, Chromium, Brave or Edge on this computer")
        return
    root, cfg = make_project(base / "page", server_mod)
    home = base / "home"
    (home / "Documents").mkdir(parents=True)
    port = free_port()
    env = dict(os.environ, HOME=str(home), USERPROFILE=str(home), IDIOGRAPH_STAY_OPEN="1")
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
        argv = [node, str(support.source("tests/areas/a476_archive_search.mjs")), f"http://127.0.0.1:{port}/"]
        if os.environ.get("ARCHIVE_SHOT"):
            argv.append(os.environ["ARCHIVE_SHOT"])
        ran = support.run_browser(argv, timeout=200, chrome=exe)
        try:
            s = json.loads(ran.stdout.strip().splitlines()[-1])
        except (ValueError, IndexError):
            check("476: the page in a real browser runs", False, (ran.stdout + ran.stderr)[-900:])
            return
    finally:
        server.terminate()
        try:
            server.wait(timeout=10)
        except subprocess.TimeoutExpired:
            server.kill()
        logf.close()
    if s.get("hung"):
        check("476: the page in a real browser runs to the end", False, {k: s.get(k) for k in ("step", "out")})
        return
    n = s["names"]
    check("476: the label's Copy to board menu lists the other boards, then leaves the archived one out",
          s["before"] == n[1:] and s["archivedMenu"] == [n[2]] and s["plainLines"] == 1 and not s["plainMarked"],
          {k: s.get(k) for k in ("names", "before", "archivedMenu", "plainMarked")})
    check("476: the search's result line names the archived board with Archived", s["searchMarked"] and s["searchCount"] == 1, s.get("searchLine"))
    check("476: unarchived, the menu lists it again and the search does not mark it",
          s["afterMenu"] == n[1:] and s["afterCount"] == 1 and not s["searchStillMarked"], {k: s.get(k) for k in ("afterMenu", "searchStillMarked")})
    check("476: the page threw nothing", not s["errors"], s["errors"])
