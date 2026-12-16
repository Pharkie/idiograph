"""Area 491. Four follow-ups from the icloudsafe review (icloudfollow, 16 December 2026, idg-cx8, idg-3me, idg-3ym, idg-p9g),
each on demo copies and each reproduced first: (1) the undo of an agent's run puts a workbook back by the workbook's own
protected write into the same file, never a rename over it, and so does the put-back of a failed Add; (2) a progress file that
will not read stops the participant's screens with a line naming it and the way past, which is the same route the page's
confirm, the command line and MCP reach: the file moved aside into the participant's `_Archive`, never deleted, and their
progress started afresh; (3) `locks.read_whole` waits while a writer holds the file's lock, as `workbook.whole` does, up to
`locks.WAIT`; (4) a participant whose PETs file is kept apart is left out of the GETs, the rest built, the one named in a plain
line and nothing written for them."""
from __future__ import annotations

import json
import os
import shutil
import threading
import time
from pathlib import Path

from . import support
from .a465_archive import make_project
from .support import check

REQUEST = "Tidy Juno before supervision"


def test_icloud_follow(scratch: Path):
    print("\n491. Workbooks put back in place, an unreadable progress file moved aside on a click, read_whole waiting for a "
          "writer, and the GETs built around a participant whose PETs file is kept apart (icloudfollow, idg-cx8 idg-3me "
          "idg-3ym idg-p9g)")
    import agent_changes
    import agent_log
    import cli
    import gets as gets_mod
    import idiograph_routes as routes
    import locks
    import mcp_server
    import rounds as rounds_mod
    import server as server_mod
    import themes as themes_mod
    from errors import WorkbookError

    base = scratch / "icloud-follow-491"
    shutil.rmtree(base, ignore_errors=True)
    root, cfg = make_project(base, server_mod)
    juno = root / "Juno" / "Juno - EN & ES.xlsx"
    kept = (agent_changes.ALL_OPS, os.environ.get(agent_log.PLACE), server_mod.CONFIG_PATH, server_mod.ROOT_OVERRIDE,
            server_mod.STATE_MEMORY, os.replace, locks.replace)
    agent_changes.ALL_OPS = None
    os.environ[agent_log.PLACE] = str(base / "agent-log.json")
    server_mod.CONFIG_PATH, server_mod.ROOT_OVERRIDE, server_mod.STATE_MEMORY = cfg, str(root), {"recent": []}

    def digest(at: Path) -> dict:
        return {p.relative_to(at).as_posix(): p.read_bytes() for p in sorted(at.rglob("*"))
                if p.is_file() and p.name != locks.NAME and ".idiograph-restore" not in p.parts
                and "idiograph-agent" not in p.name and p.name != "idiograph-history.json"}

    def refused(fn, *args):
        try:
            fn(*args)
        except WorkbookError as exc:
            return exc
        return None

    def run(*args):
        tool = ["--tool", "Claude Code"] if "--note" in args else []
        code, out, err = cli.run(["--config", str(cfg), "--root", str(root), "--json", *args, *tool])
        return code, (support.plain(json.loads(out)) if out.strip() else {}), err + (out if code else "")

    try:
        # ── 1. idg-cx8: a workbook goes back in place, never by a rename over its name
        srv = mcp_server.Server(root=str(root), config=str(cfg))
        srv.client = "Claude Desktop"
        mcp = lambda tool, **given: support.plain_result(srv.call(srv.by_name[tool], given))
        start_book = juno.read_bytes()
        made = mcp("turn_write", case="Juno", sheet="Initial", row=15, statements=["A homebody by choice"], quotes=[""],
                   request=REQUEST)
        assert made["isError"] is False, made["content"][0]["text"]
        check("491: the agent's write changed Juno's workbook", juno.read_bytes() != start_book)
        run_id = agent_changes.read(root)[-1]["run"]
        inode = juno.stat().st_ino
        renames = []

        def no_rename_over_workbook(source, target, *a, **k):
            if str(target).endswith(".xlsx"):
                renames.append(str(target))
                raise OSError("a rename over a workbook is refused here")
            return kept[5](source, target, *a, **k)

        os.replace = no_rename_over_workbook
        locks.replace = lambda source, target, wait=2.0: no_rename_over_workbook(source, target)
        try:
            undone = mcp("agent_undo_run", run=run_id, request=REQUEST)
        finally:
            os.replace, locks.replace = kept[5], kept[6]
        check("491: undoing the run puts the workbook back as it was, written into the same file, no rename over it",
              undone["isError"] is False and juno.read_bytes() == start_book and juno.stat().st_ino == inode and not renames
              and not [p for p in juno.parent.iterdir() if ".restore" in p.name],
              support.unfenced(undone["content"][0]["text"])[:300] + json.dumps(renames))
        check("491: and no copy of the old bytes is left beside the workbook once the write is whole",
              not [p for p in (juno.parent / "Working").rglob("*") if "previous" in p.name and p.name.endswith(".bak")])

        # a failed Add's put-back of an annotated workbook is the same in-place write
        scrap = base / "unadd"
        scrap.mkdir()
        book = scrap / "Zed - EN & ES.xlsx"
        shutil.copy2(juno, book)
        backup = scrap / "backup.xlsx"
        shutil.copy2(juno, backup)
        book.write_bytes(book.read_bytes() + b"x")
        book_inode = book.stat().st_ino
        os.replace = no_rename_over_workbook
        try:
            routes.unadd([], [("book", book, backup)])
        finally:
            os.replace = kept[5]
        check("491: a failed Add's put-back of the workbook goes into the same file too", book.read_bytes() == start_book
              and book.stat().st_ino == book_inode and not backup.exists())

        # ── 2. idg-3me: an unreadable progress file, the way past it, on a click, the command line and MCP
        progress = rounds_mod.progress_path(juno)
        good = progress.read_bytes()
        progress.write_bytes(b'{"version": 1, "rows": {"Initial:3"')
        asked = refused(routes.api_open, {"path": str(juno)})
        check("491: with the progress file torn the participant will not open, and the line names the file and the way past, "
              "with the code the page's open tests",
              asked is not None and progress.name in str(asked) and "_Archive" in str(asked)
              and getattr(asked, "code", "") == "progress_unreadable", str(asked))
        dry = routes.api_progress_aside({"workbook": str(juno), "dry_run": True})
        check("491: its dry run names the file and writes nothing", dry.get("file") == progress.name
              and progress.read_bytes() == b'{"version": 1, "rows": {"Initial:3"'
              and not list((juno.parent / "_Archive").glob(f"{progress.stem}*")), json.dumps(dry))
        torn_inode = progress.stat().st_ino
        done = routes.api_progress_aside({"workbook": str(juno)})
        aside = juno.parent / "_Archive" / done["kept"]
        check("491: on the click the torn file is kept whole in _Archive, never deleted, and a fresh progress file is written "
              "into the same file", aside.is_file() and aside.read_bytes() == b'{"version": 1, "rows": {"Initial:3"'
              and progress.stat().st_ino == torn_inode and rounds_mod.load_progress(juno)["rows"] == {},
              json.dumps(done)[:300])
        opened = routes.api_open({"path": str(juno)})
        check("491: the participant opens again", bool(opened.get("path") or opened.get("sheets")))
        again = refused(routes.api_progress_aside, {"workbook": str(juno)})
        check("491: a progress file that reads is never moved aside: refused in one line, nothing changed",
              again is not None and "reads fine" in str(again) and progress.read_bytes() == json.dumps(
                  rounds_mod.fresh_progress(), indent=1, ensure_ascii=False).encode("utf-8"), str(again))
        progress.write_bytes(b"not json at all")
        before = digest(root / "Juno")
        code, dry_out, err = run("participant", "progress-aside", "Juno", "--dry-run")
        check("491: the command line's dry run names the file and writes nothing", code == 0 and digest(root / "Juno") == before,
              err + json.dumps(dry_out)[:200])
        code, out, err = run("participant", "progress-aside", "Juno", "--note", REQUEST)
        check("491: the command line moves it aside with the researcher's request, its copy named in the answer",
              code == 0 and out.get("kept") and (juno.parent / "_Archive" / out["kept"]).read_bytes() == b"not json at all"
              and rounds_mod.load_progress(juno)["version"] == 1, err + json.dumps(out)[:200])
        progress.write_bytes(b"[1, 2")
        got = mcp("participant_progress_aside", case="Juno", request=REQUEST)
        check("491: MCP's tool does the same", got["isError"] is False and progress.read_bytes() != b"[1, 2"
              and any(p.read_bytes() == b"[1, 2" for p in (juno.parent / "_Archive").glob("*progress set aside*")),
              support.unfenced(got["content"][0]["text"])[:300])
        # every route an agent meets gives the same code, and `cases` marks the participant's progress, never null
        progress.write_bytes(b"{torn")
        said_complete = refused(routes.api_complete, {"workbook": str(juno), "op": "mark"})
        said_dry = refused(routes.api_complete, {"workbook": str(juno), "op": "mark", "dry_run": True})
        check("491: participant complete on a torn progress file gives the progress_unreadable line naming the way past, a dry run too",
              all(x is not None and getattr(x, "code", "") == "progress_unreadable" and "_Archive" in str(x)
                  for x in (said_complete, said_dry)), f"{said_complete} {said_dry}")
        code, listed, err = run("cases")
        row = next((r for r in listed.get("cases", listed.get("participants", [])) if r.get("case") == "Juno"), {})
        check("491: cases marks that participant's progress as unreadable with the line, in place of null",
              row.get("progress") == {"unreadable": True} and "_Archive" in (row.get("progress_unreadable") or ""),
              err + json.dumps(row)[:300] + json.dumps(sorted(listed))[:200])
        progress.write_bytes(good)

        # ── 3. idg-3ym: read_whole waits while a writer holds the lock, and still gives up when none does
        scrap = base / "waiting"
        (scrap / "Working").mkdir(parents=True)
        target = scrap / "Working" / "board.json"
        target.write_text('{"half', encoding="utf-8")
        t0 = time.monotonic()
        try:
            locks.read_whole(target)
            free = "read"
        except ValueError:
            free = "refused"
        spent = time.monotonic() - t0
        check("491: with no writer the torn file is refused after the few short reads, as before",
              free == "refused" and spent < 3, f"{free} {spent:.2f}")
        holding, finished = threading.Event(), threading.Event()

        def slow_writer():
            with locks.held(scrap / "Working" / locks.NAME):
                holding.set()
                time.sleep(1.6)
                locks.write_over(target, b'{"whole": true}')
            finished.set()

        thread = threading.Thread(target=slow_writer)
        thread.start()
        holding.wait(5)
        t0 = time.monotonic()
        try:
            got_whole = locks.read_whole(target)
        except ValueError:
            got_whole = None
        spent = time.monotonic() - t0
        thread.join()
        check("491: a writer holding the lock past 0.4 s is waited for: the whole file is read, never reported unreadable",
              got_whole == {"whole": True} and spent > 1.0, f"{got_whole} {spent:.2f}")

        # ── 4. idg-p9g: a participant whose PETs file is kept apart is left out, the rest built, nothing written for them
        for f in root.glob("idiograph-gets*"):
            shutil.rmtree(f) if f.is_dir() else f.unlink()
        themes_file = themes_mod.themes_path(juno)
        copy = themes_file.with_name(themes_file.name[:-len(".json")] + " 2.json")
        themes_file.rename(copy)
        before = digest(root / "Juno")
        state = routes.api_gets({})
        by_case = {c["case"]: c["status"] for c in state["cases"]}
        check("491: with Juno's PETs file kept apart the GETs screen opens, Juno unread and the others to come in",
              by_case == {"Juno": "unread", "Mabel": "pending", "Rowan": "pending"}, json.dumps(by_case))
        code, shown, err = run("gets", "show")
        left = shown.get("left_out") or []
        check("491: gets show names the participant left out in one plain line, with the file and its copy",
              code == 0 and [x["case"] for x in left] == ["Juno"] and copy.name in left[0]["said"], err + json.dumps(left)[:300] + json.dumps(sorted(shown))[:300])
        code, made_board, err = run("gets", "fresh", "--note", REQUEST)
        data = json.loads((root / gets_mod.FILE).read_text(encoding="utf-8")) if (root / gets_mod.FILE).exists() else {}
        check("491: the board is built for the rest, and nothing is recorded for Juno: no copy, no place in the study",
              code == 0 and sorted(data.get("cases") or {}) == ["Mabel", "Rowan"] and "Juno" not in (data.get("study") or {}),
              err + json.dumps(sorted(data.get("cases") or {})))
        check("491: and Juno's folder is as it was, the copy kept apart untouched, no fresh PETs file at its name",
              digest(root / "Juno") == before and not themes_file.exists() and copy.is_file())
        copy.rename(themes_file)
        later = {c["case"]: c["status"] for c in routes.api_gets({})["cases"]}
        check("491: put back under its name, Juno is the one to come in, as a participant never taken in", later["Juno"] == "pending"
              and later["Mabel"] == "in", json.dumps(later))
    finally:
        os.replace, locks.replace = kept[5], kept[6]
        agent_changes.ALL_OPS = kept[0]
        if kept[1] is None:
            os.environ.pop(agent_log.PLACE, None)
        else:
            os.environ[agent_log.PLACE] = kept[1]
        server_mod.CONFIG_PATH, server_mod.ROOT_OVERRIDE, server_mod.STATE_MEMORY = kept[2], kept[3], kept[4]
