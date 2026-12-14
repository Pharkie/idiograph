"""Area 480. A project an agent removes shows on Home with Put back: the record kept beside the settings, Home's line for each, Put back and the cross, and the same for agents (removeback, 14 December 2026, idg-6r6)."""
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
from .a465_archive import make_project
from .support import check, skip


def free_port() -> int:
    for port in range(9500, 9520):
        with socket.socket() as s:
            if s.connect_ex(("127.0.0.1", port)) != 0:
                return port
    raise RuntimeError("no free port from 9500 to 9519")


def drive(base: Path, cfg: Path, node: str, chrome: Path, shots: str) -> dict:
    home = base / "home"
    (home / "Documents").mkdir(parents=True, exist_ok=True)
    env = dict(os.environ, HOME=str(home), USERPROFILE=str(home), IDIOGRAPH_STAY_OPEN="1")
    port = free_port()
    url = f"http://127.0.0.1:{port}/"
    with (base / "server.log").open("w", encoding="utf-8") as log:
        server = subprocess.Popen([support.sys.executable, str(support.source("server.py")),
                                   "--port", str(port), "--no-browser", "--config", str(cfg)],
                                  env=env, stdout=log, stderr=log)
        try:
            for _ in range(60):
                try:
                    with urllib.request.urlopen(url, timeout=2):
                        break
                except OSError:
                    if server.poll() is not None:
                        raise RuntimeError("removeback server stopped before opening")
                    time.sleep(0.5)
            else:
                raise RuntimeError("removeback server never opened")
            driver = support.source("tests/areas/a480_removed_by_agent.mjs")
            ran = support.run_browser([node, str(driver), url, str(chrome), shots], timeout=200)
        finally:
            server.terminate()
            try:
                server.wait(timeout=10)
            except subprocess.TimeoutExpired:
                server.kill()
                server.wait()
    try:
        return json.loads(ran.stdout.strip().splitlines()[-1])
    except (ValueError, IndexError):
        return {"unreadable": (ran.stdout + ran.stderr)[-1000:], "errors": ["no report"]}


def test_removed_by_agent(scratch: Path):
    print("\n480. A project an agent removed: its record beside the settings, a line on Home with Put back and a cross, and the "
          "same for agents with a dry run (removeback, idg-6r6)")
    import agent_changes
    import agent_log
    import cli
    import idiograph_cli
    import idiograph_mcp
    import idiograph_routes as routes
    import server as server_mod
    import trash

    base = scratch / "removeback-480"
    shutil.rmtree(base, ignore_errors=True)
    dogs, cfg = make_project(base, server_mod)
    bin_dir = base / ".Trash"   # named as a Trash is, so the server of the browser half knows it too
    bin_dir.mkdir(parents=True)

    def made(name):
        root = base / name
        (root / "P1 - Wren").mkdir(parents=True)
        (root / server_mod.PROJECT_FILE).write_text(json.dumps({
            "name": name, "research_question": "How do people live with it?",
            "agents": {"allowed": True, "at": "2026-12-14T09:00:00+00:00"}}), encoding="utf-8")
        (root / "P1 - Wren" / "notes.txt").write_text("A note.", encoding="utf-8")
        return root

    cats, bees, owls, moths = made("Cats"), made("Bees"), made("Owls"), made("Moths")
    held = json.loads(cfg.read_text(encoding="utf-8"))
    held["projects"] += [{"root": str(p)} for p in (cats, bees, owls, moths)]
    cfg.write_text(json.dumps(held), encoding="utf-8")

    def stand_in(folder):
        """the system's Trash stood in for: the folder renamed into the suite's own bin, its place noted as the Finder's
        resultingItemURL notes it"""
        target = bin_dir / Path(folder).name
        os.rename(folder, target)
        trash.LAST_PATH = str(target)
        return trash.where()

    log = base / "agent-log.json"
    # an earlier area can leave CONFIG_PATH a str (idg-20h), so this one holds a Path of its own and puts the old one back
    was_config = server_mod.CONFIG_PATH
    server_mod.CONFIG_PATH = base / "480-settings.json"
    kept = (was_config, server_mod.ROOT_OVERRIDE, server_mod.STATE_PATH, server_mod.STATE_MEMORY, trash.TRASH,
            agent_changes.ALL_OPS, os.environ.get(agent_log.PLACE))
    live = Path(was_config).read_bytes() if Path(was_config).exists() else None
    agent_changes.ALL_OPS = None
    os.environ[agent_log.PLACE] = str(log)
    try:
        server_mod.CONFIG_PATH, server_mod.ROOT_OVERRIDE = cfg, None
        server_mod.STATE_PATH, server_mod.STATE_MEMORY = base / "state.json", {"recent": []}
        trash.TRASH = stand_in
        names = lambda: [p["name"] for p in routes.projects_view()["projects"]]

        def agent(*args, tool="Claude Code"):
            code, out, err = cli.run(["--config", str(cfg), "--json", *args, *(["--tool", tool] if tool else [])])
            server_mod.CONFIG_PATH, server_mod.STATE_MEMORY = cfg, {"recent": []}
            return code, (support.plain(json.loads(out)) if out.strip() else {}), err + (out if code else "")

        where = trash.where()
        check("480: with nothing removed by an agent there is no line for Home", routes.api_removals({})["removals"] == [], "")

        # an agent removes a project with the Trash, one without, and the app's own removal is none of them
        code, gone, err = agent("project", "remove", "--project", "Dogs, archive", "--trash", "--note", "Clear the duplicate")
        code2, kept_in, err2 = agent("project", "remove", "--project", "Cats", "--note", "Tidy the list")
        ids = {p["name"]: p["id"] for p in routes.projects_view()["projects"]}
        mine = routes.api_projects({"op": "remove", "root": ids["Owls"], "trash": False})
        lines = routes.api_removals({"op": "list"})["removals"]
        by = {r["name"]: r for r in lines}
        check("480: an agent's project remove, with and without --trash, takes the project off the list as before",
              code == 0 and code2 == 0 and "Dogs, archive" not in names() and "Cats" not in names()
              and not dogs.exists() and (bin_dir / "Dogs").is_dir() and cats.is_dir(), str([code, code2, err, err2, names()])[:300])
        check("480: the removal is kept beside the settings, never in the project's folder, one line for each, naming which "
              "agent, when, the project's name and folder and where the folder went",
              trash.record_path(cfg).parent == cfg.parent and set(by) == {"Dogs, archive", "Cats"}
              and by["Dogs, archive"]["trash"] is True and by["Dogs, archive"]["by"].startswith("Claude Code")
              and by["Dogs, archive"]["folder"] == str(dogs.resolve()) and by["Dogs, archive"]["where"] == where
              and by["Dogs, archive"]["at"] and by["Cats"]["trash"] is False and by["Cats"]["where"] == ""
              and trash.records(cfg)[0]["kept_at"] == str(bin_dir / "Dogs") and trash.records(cfg)[1]["kept_at"] == "",
              json.dumps(lines)[:500])
        check("480: a removal by the person on screen is no line for Home",
              "Owls" not in by and mine.get("removed") is True and "Owls" not in names(), json.dumps(mine)[:200])
        code, listed, err = agent("project", "removed", tool=None)
        check("480: an agent lists the recent removals, newest first, with each id, through the command line",
              code == 0 and [r["name"] for r in listed.get("removals", [])] == ["Cats", "Dogs, archive"]
              and all(r["id"] for r in listed["removals"]), err + json.dumps(listed)[:300])

        # refusals, nothing moved
        dogs_id, cats_id = by["Dogs, archive"]["id"], by["Cats"]["id"]
        code, dry, err = agent("project", "put-back", dogs_id, "--dry-run")
        check("480: a dry run of project put-back checks and moves nothing, and says where the folder is now",
              code == 0 and dry.get("dry_run") is True and dry.get("put_back") is False and not dogs.exists()
              and (bin_dir / "Dogs").is_dir() and "Dogs, archive" not in names(), err + json.dumps(dry)[:300])
        code, no_note, err = agent("project", "put-back", dogs_id)
        check("480: a put-back with no request of the researcher's is refused", code != 0 and not dogs.exists(), err[:200])
        code, unknown, err = agent("project", "put-back", "nothere", "--note", "Put it back")
        check("480: an id that is not on the list is refused plainly", code != 0 and "not on the list of recent removals" in err, err[:300])
        dogs.mkdir()
        code, taken, err = agent("project", "put-back", dogs_id, "--note", "Put it back")
        taken_says = err
        dogs.rmdir()
        check("480: with something standing where the project was, Put back is refused plainly and the Trash still holds the folder",
              code != 0 and "Something stands at" in taken_says and (bin_dir / "Dogs").is_dir() and "Dogs, archive" not in names()
              and any(r["name"] == "Dogs, archive" for r in routes.removals_view()), taken_says[:300])
        os.rename(bin_dir / "Dogs", base / "elsewhere")
        code, gone_from, err = agent("project", "put-back", dogs_id, "--note", "Put it back")
        os.rename(base / "elsewhere", bin_dir / "Dogs")
        check("480: with the Trash no longer holding the folder, Put back is refused plainly and nothing is added",
              code != 0 and f"The {where} no longer holds" in err and not dogs.exists() and "Dogs, archive" not in names(), err[:300])

        # Put back moves only the project: what stands at the Trash path is checked first
        def refused_by(fn):
            try:
                fn()
            except Exception as exc:     # noqa: BLE001
                return str(exc)
            return ""
        held = bin_dir / "Dogs"
        os.rename(held, base / "real-dogs")
        (bin_dir / "Dogs").mkdir()
        (bin_dir / "Dogs" / "other.txt").write_text("not the project", encoding="utf-8")
        recycled = refused_by(lambda: routes.api_removals({"op": "put-back", "id": dogs_id}))
        check("480: a recycled Trash name, another folder under the project's name, is refused and not moved",
              "is not that project's folder" in recycled and (bin_dir / "Dogs" / "other.txt").exists() and not dogs.exists(), recycled)
        shutil.rmtree(bin_dir / "Dogs")
        os.symlink(base / "real-dogs", bin_dir / "Dogs")
        linked = refused_by(lambda: routes.api_removals({"op": "put-back", "id": dogs_id}))
        os.unlink(bin_dir / "Dogs")
        check("480: a link at the Trash path is refused and not followed", "is not that project's folder" in linked and not dogs.exists(), linked)
        os.rename(base / "real-dogs", bin_dir / "Dogs")
        outside = base / "not-a-trash" / "Dogs"
        outside.mkdir(parents=True)
        (outside / server_mod.PROJECT_FILE).write_text("{}", encoding="utf-8")
        forged = {"id": "forgedforged", "at": trash.datetime.now().astimezone().isoformat(timespec="seconds"), "app": server_mod.APP,
                  "name": "Forged", "folder": str(base / "forged-place"), "trash": True, "by": "Claude Code", "agent": True,
                  "kept_at": str(outside)}
        with open(trash.record_path(cfg), "a", encoding="utf-8") as fh:
            fh.write(json.dumps(forged) + "\n" + json.dumps({"id": "nullnull", "at": None, "agent": True}) + "\n")
        edited = refused_by(lambda: routes.api_removals({"op": "put-back", "id": "forgedforged"}))
        check("480: a record edited on disk to name a folder outside any Trash moves nothing, and a line with no time breaks no list",
              "is not that project's folder" in edited and outside.is_dir() and not (base / "forged-place").exists()
              and isinstance(routes.removals_view(), list), edited)
        trash.close(cfg, "forgedforged", "dismissed")
        # the project file the record names must be there
        marker_gone = bin_dir / "Dogs" / server_mod.PROJECT_FILE
        saved = marker_gone.read_bytes()
        marker_gone.unlink()
        lost = refused_by(lambda: routes.api_removals({"op": "put-back", "id": dogs_id}))
        marker_gone.write_bytes(saved)
        check("480: a folder in the Trash without the project's own file is refused", "is not that project's folder" in lost, lost)
        # a record with no identity is not trusted
        bare = {"id": "bareident123", "at": trash.datetime.now().astimezone().isoformat(timespec="seconds"), "app": server_mod.APP,
                "name": "Bare", "folder": str(base / "bare-place"), "trash": True, "by": "Claude Code", "agent": True,
                "kept_at": str(bin_dir / "Dogs"), "ident": {}}
        with open(trash.record_path(cfg), "a", encoding="utf-8") as fh:
            fh.write(json.dumps(bare) + "\n")
        unsure = refused_by(lambda: routes.api_removals({"op": "put-back", "id": "bareident123"}))
        trash.close(cfg, "bareident123", "dismissed")
        check("480: a record with no inode to match is refused plainly and nothing moves",
              "is not that project's folder" in unsure and (bin_dir / "Dogs").is_dir() and not (base / "bare-place").exists(), unsure)
        # the dry run foresees a parent that has become a project
        parent_cfg = json.loads(cfg.read_text(encoding="utf-8"))
        parent_cfg["projects"].append({"root": str(base)})
        cfg.write_text(json.dumps(parent_cfg), encoding="utf-8")
        foresee = refused_by(lambda: routes.api_removals({"op": "put-back", "id": dogs_id, "dry_run": True}))
        parent_cfg["projects"].pop()
        cfg.write_text(json.dumps(parent_cfg), encoding="utf-8")
        check("480: the dry run foresees that the add would be refused, and nothing moved",
              "inside" in foresee and (bin_dir / "Dogs").is_dir() and not dogs.exists(), foresee)

        # two Put backs at once: one wins, the other is told, the folder stays where the winner put it
        import threading
        results = []
        def go():
            results.append(refused_by(lambda: routes.api_removals({"op": "put-back", "id": dogs_id})) or "ok")
        threads = [threading.Thread(target=go) for _ in range(2)]
        for th in threads:
            th.start()
        for th in threads:
            th.join()
        check("480: two Put backs at once leave the project on the list with its folder in its place, never back in the Trash",
              len(results) == 2 and results.count("ok") == 1 and dogs.is_dir()
              and not (bin_dir / "Dogs").exists() and names().count("Dogs, archive") == 1, str(results))
        # a line whose project is back says so, offers no Put back, and its put-back refuses plainly
        removal_back = {"id": "backback1234", "at": trash.datetime.now().astimezone().isoformat(timespec="seconds"),
                        "app": server_mod.APP, "name": "Dogs, archive", "folder": str(dogs.resolve()), "trash": False,
                        "by": "Claude Code", "agent": True, "kept_at": ""}
        with open(trash.record_path(cfg), "a", encoding="utf-8") as fh:
            fh.write(json.dumps(removal_back) + "\n")
        view = {r["id"]: r for r in routes.removals_view()}
        said = refused_by(lambda: routes.api_removals({"op": "put-back", "id": "backback1234"}))
        check("480: a line whose project is on the list again is marked back, and its Put back refuses plainly and moves nothing",
              view["backback1234"]["back"] is True and "on Idiograph's list already" in said and dogs.is_dir(), said)
        routes.api_removals({"op": "dismiss", "id": "backback1234"})
        # the removal is put back by the app again below, from a fresh record
        agent("project", "remove", "--project", "Dogs, archive", "--trash", "--note", "Again")
        dogs_id = next(r["id"] for r in routes.removals_view() if r["name"] == "Dogs, archive")
        check("480: who put it back is kept in the record",
              any(r.get("closed") and r.get("by") for r in trash.records(cfg)), "")

        # put back, from the page's route and from an agent
        page = routes.api_removals({"op": "put-back", "id": dogs_id})
        check("480: Put back moves the folder out of the Trash to where it came from, adds the project to Home again and the "
              "line goes",
              page.get("put_back") is True and dogs.is_dir() and not (bin_dir / "Dogs").exists() and "Dogs, archive" in names()
              and [r["name"] for r in page["removals"]] == ["Cats"], json.dumps(page)[:400])
        check("480: the project's files are as they were put in the Trash",
              (dogs / "Rowan" / "Working").is_dir() and any((dogs / "Rowan").glob("*.xlsx")), "")
        code, back, err = agent("project", "put-back", cats_id, "--note", "Put it back")
        check("480: an agent puts back a project left in its folder, the folder never moved, and the line goes",
              code == 0 and back.get("put_back") is True and "Cats" in names() and cats.is_dir()
              and routes.removals_view() == [], err + json.dumps(back)[:300])
        code, again, err = agent("project", "put-back", cats_id, "--note", "Again")
        check("480: a removal put back is not on the list any more", code != 0 and "not on the list" in err, err[:200])

        # the cross clears the line and puts nothing back
        agent("project", "remove", "--project", "Bees", "--note", "Tidy")
        bees_line = routes.removals_view()[0]
        cleared = routes.api_removals({"op": "dismiss", "id": bees_line["id"]})
        check("480: the cross clears the line and puts nothing back, the project staying off the list",
              cleared["removals"] == [] and "Bees" not in names() and bees.is_dir(), json.dumps(cleared)[:200])

        # only recent removals show
        old = {"id": "oldoldold", "at": "2026-10-01T09:00:00+01:00", "app": server_mod.APP, "name": "Old", "folder": str(base / "Old"),
               "trash": False, "by": "Claude Code", "agent": True, "kept_at": ""}
        with open(trash.record_path(cfg), "a", encoding="utf-8") as fh:
            fh.write(json.dumps(old) + "\n")
        check("480: a removal from long ago is no line on Home, the record keeping it", routes.removals_view() == []
              and any(r.get("id") == "oldoldold" for r in trash.records(cfg)), "")

        # parity
        by_name = {t["name"]: t for t in idiograph_mcp.TOOLS}
        check("480: MCP has project_removed and project_put_back, the same ops, the second a writer with a dry run",
              by_name["project_removed"]["command"] == ("project", "removed")
              and by_name["project_removed"]["annotations"]["readOnlyHint"] is True
              and by_name["project_put_back"]["command"] == ("project", "put-back")
              and "dry_run" in by_name["project_put_back"]["inputSchema"]["properties"]
              and by_name["project_put_back"]["annotations"]["readOnlyHint"] is False
              and ("project", "put-back") in idiograph_cli.COMMANDS and ("project", "removed") in idiograph_cli.COMMANDS,
              str(by_name.get("project_put_back"))[:300])
        doc = support.text("docs/agents.md")
        check("480: docs/agents.md says an agent can list recent removals and put one back, and that Home shows each",
              "project removed" in doc and "project put-back" in doc and "Put back" in doc, "")

        # the Home page itself, in a real browser: two fresh removals, a line each
        agent("project", "remove", "--project", "Dogs, archive", "--trash", "--note", "Clear the duplicate")
        agent("project", "remove", "--project", "Cats", "--note", "Tidy the list")
        server_mod.CONFIG_PATH = cfg
        shown_before = [r["name"] for r in routes.removals_view()]
    finally:
        (server_mod.CONFIG_PATH, server_mod.ROOT_OVERRIDE, server_mod.STATE_PATH, server_mod.STATE_MEMORY, trash.TRASH,
         agent_changes.ALL_OPS, was_place) = kept
        if was_place is None:
            os.environ.pop(agent_log.PLACE, None)
        else:
            os.environ[agent_log.PLACE] = was_place
    check("480: the live settings file is exactly as it was",
          (Path(was_config).read_bytes() if Path(was_config).exists() else None) == live)
    if shown_before != ["Cats", "Dogs, archive"]:
        check("480: two lines wait for the browser", False, str(shown_before))
        return

    node, chrome = shutil.which("node"), support.browser()
    if not node or not chrome or not support.source("packaging/motion/chrome.mjs").is_file():
        skip("480: Home's line, Put back and the cross in a real browser", "no node or Chromium browser on this computer")
        return
    # the stand-in's bin is the suite's own: Put back in the browser moves the folder out of it
    shots = os.environ.get("IDIOGRAPH_SHOTS", "")
    report = drive(base, cfg, node, chrome, shots)
    if "unreadable" in report:
        check("480: the driver reports its results", False, report["unreadable"])
        return
    check("480: the browser finished without errors",
          report.get("finished") and not report.get("errors"), str(report.get("failure") or report.get("hung") or report.get("errors"))[:1000])
    for item in report.get("checks", []):
        check("480: " + item["name"], item["ok"], str(item["seen"])[:700])
