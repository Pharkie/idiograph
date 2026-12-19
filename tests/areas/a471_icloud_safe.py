"""Area 471: a board file iCloud Drive keeps apart is refused, never started afresh, and board files are written in place (icloudsafe, 14 December 2026).

On 13 November iCloud Drive kept a workbook that had been replaced by rename apart as `<name> 2` and left the name empty
(wbguard, area 384). Every board file was still written to a temporary file and renamed over the old one, and with the
name empty a read saw no boards and the next save wrote a fresh file holding only the open board, every other board lost
from view and its History swept later (read-only audit, 13 December).

What is checked on copies of the demos, never real data: each kind of board file (a participant's PETs, the project's
GETs, a participant's LPETs, the project's LGETs, Trajectories and a participant's progress file) with its name gone and
a numbered copy beside it is refused on read and on write in one line naming it and the copy, nothing written, no file
made at the name, the copy kept as it was, and read again once the name is put back; so are the page's save route, the
command line's board, gets and trajectories operations; a PETs file whose name is gone with no copy but its History
still holding boards is refused too; a participant who has never had a board, a project with no GETs or Trajectories
file yet, still saves a first file; a write goes into the same file (its inode kept, no temporary file left) and one that
fails part way at the flush puts the old bytes back."""
from __future__ import annotations

import json
import os
import shutil
from pathlib import Path

from . import support
from .support import DEMO_QUESTION, check


def ck(name: str, condition, detail="") -> None:
    check(name, bool(condition), "" if condition else str(detail)[:600])


def test_icloud_safe(scratch: Path):
    print("\n471. A board file iCloud Drive keeps apart is refused, never started afresh, and board files are written "
          "in place (icloudsafe, 14 December 2026)")
    import cli
    import board_history
    import gets as gets_mod
    import idiograph_routes as routes
    import locks
    import rounds as rounds_mod
    import server as server_mod
    import themes as themes_mod
    import trajectories as traj_mod
    from errors import WorkbookError

    base = scratch / "icloudsafe-471"
    shutil.rmtree(base, ignore_errors=True)
    base.mkdir(parents=True)

    # ── the demo project, copied: three participants, their PETs, the GETs
    shipped = support.DEMO_SHIPPED
    dogs = base / "Dogs"
    for name in ("Juno", "Mabel", "Rowan"):
        (dogs / name / "Working").mkdir(parents=True)
        shutil.copy2(shipped / f"{name} - EN & ES.xlsx", dogs / name / f"{name} - EN & ES.xlsx")
        for side in (shipped / "Working").glob(f"{name} - *"):
            if side.is_dir():
                shutil.copytree(side, dogs / name / "Working" / side.name)
            else:
                shutil.copy2(side, dogs / name / "Working" / side.name)
    shutil.copy2(shipped / "idiograph-gets.json", dogs / "idiograph-gets.json")
    for side in shipped.glob("idiograph-gets.*"):
        if side.is_dir():
            shutil.copytree(side, dogs / side.name)
    (dogs / server_mod.PROJECT_FILE).write_text(json.dumps({
        "name": "Dogs, a scratch project", "research_question": DEMO_QUESTION,
        "agents": {"allowed": True, "at": "2026-12-14T10:00:00+00:00"}}), encoding="utf-8")

    # ── the longitudinal demo, copied: a participant's LPETs, the LGETs, Trajectories
    lipa = support.source("demo/lipa")
    allot = base / "Allotment"
    (allot / "Arlo" / "Working").mkdir(parents=True)
    held = json.loads((lipa / server_mod.PROJECT_FILE).read_text(encoding="utf-8"))
    held["agents"] = {"allowed": True, "at": "2026-12-14T09:00:00+00:00"}
    (allot / server_mod.PROJECT_FILE).write_text(json.dumps(held), encoding="utf-8")
    shutil.copy2(lipa / "pristine" / "Arlo - EN & ES.xlsx", allot / "Arlo" / "Arlo - EN & ES.xlsx")
    for one in sorted((lipa / "pristine" / "Working").glob("Arlo - EN & ES.*")):
        if one.is_dir():
            shutil.copytree(one, allot / "Arlo" / "Working" / one.name)
        else:
            shutil.copy2(one, allot / "Arlo" / "Working" / one.name)
    for one in sorted((lipa / "pristine").glob("idiograph-*")):
        if one.is_dir():
            shutil.copytree(one, allot / one.name)
        else:
            shutil.copy2(one, allot / one.name)

    def files(at: Path) -> dict:
        return {p.relative_to(at).as_posix(): p.read_bytes() for p in sorted(at.rglob("*"))
                if p.is_file() and p.name != locks.NAME}

    def refused(fn, *args):
        try:
            fn(*args)
        except WorkbookError as exc:
            return str(exc)
        return None

    import project_pack
    bh = board_history
    target = base / "interrupted" / "idiograph-gets.json"
    folder = bh.folder_of(target)
    folder.mkdir(parents=True)
    chunk = folder / "0123456789abcdef.0.123456789abc.jsonl"
    chunk.write_bytes(b"{}")
    ck("471: fresh History from an existing or received board still protects the missing file", bool(bh.displaced(target)))
    chunk.unlink()
    bh._write_new(chunk, b"{}", bh.FirstChunks())
    ck("471: a first write interrupted before the board exists can be retried", not bh.displaced(target))
    os.utime(chunk, (1, 1))
    ck("471: old history still guards a missing file", bool(bh.displaced(target)))
    os.utime(chunk, None)
    first = b'{"boards": []}'
    bh.write_file(target, first, {chunk.name})
    target.unlink()
    ck("471: losing a successfully saved file is guarded even with fresh chunks", bool(bh.displaced(target)))
    target.write_bytes(first)
    bh.write_file(target, b'{"boards": [1]}', {chunk.name})
    ck("471: a completed board write leaves no extra project files", not bh.recovery_dir(target).exists())
    # Interrupt after the preimage has been flushed, before write_over can return.
    target.write_bytes(first)
    from unittest.mock import patch

    def interrupted(path, data, guard, before_write):
        before_write(path.read_bytes())
        path.write_bytes(data[:4])
        raise InterruptedError()

    with patch.object(locks, "write_over", interrupted):
        try:
            bh.write_file(target, b'{"boards": [2]}', {chunk.name})
        except InterruptedError:
            pass
    previous = bh.recovery_copy(target)
    ck("471: the prior bytes are recoverable and private", previous and previous.read_bytes() == first
       and project_pack.never_sent(previous.relative_to(base)))
    target.write_bytes(b'{"bo')
    error = refused(bh.read_board, target)
    ck("471: a torn board names its checked copy and cannot replace it", error and previous.name in error
       and refused(bh.write_file, target, first, {chunk.name}) and previous.read_bytes() == first
       and target.read_bytes() == b'{"bo', error)
    # Undo of a first board removes both its head and History. An untracked copy alone cannot block a new board.
    target.unlink()
    chunk.unlink()
    ck("471: a recovery folder alone does not obstruct a new board after undo", not bh.displaced(target))
    previous.write_bytes(b'{"boards": [9]}')
    ck("471: never recommend an altered recovery file", bh.recovery_copy(target) is None)

    def split(path: Path) -> Path:
        """What iCloud Drive does: the file kept apart as `<name> 2`, the name left empty."""
        copy = path.with_name(path.name[:-len(".json")] + " 2.json")
        path.rename(copy)
        return copy

    juno = dogs / "Juno" / "Juno - EN & ES.xlsx"
    mabel = dogs / "Mabel" / "Mabel - EN & ES.xlsx"
    rowan = dogs / "Rowan" / "Rowan - EN & ES.xlsx"
    arlo = allot / "Arlo" / "Arlo - EN & ES.xlsx"
    config_file = base / "config.json"
    config_file.write_text(json.dumps({"root": str(dogs), "interviewer": "Adam"}), encoding="utf-8")

    def run(root: Path, *args):
        return cli.run(["--root", str(root), "--config", str(config_file), *args])

    def spec(name: str, value) -> str:
        path = base / f"{name}.json"
        path.write_text(json.dumps(value), encoding="utf-8")
        return str(path)

    kept = (server_mod.CONFIG_PATH, server_mod.ROOT_OVERRIDE, server_mod.STATE_MEMORY)
    try:
        server_mod.CONFIG_PATH = config_file
        server_mod.ROOT_OVERRIDE = str(dogs)
        server_mod.STATE_MEMORY = {"recent": []}

        # the page's body for a PETs save, taken while the file is whole
        state = routes.api_themes({"workbook": str(juno)})
        page = {**state["version"], "cards": {c["key"]: {"x": c["x"], "y": c["y"], "text": c["text"]}
                                              for c in state["cards"]},
                "groups": [], "discarded": [], "picks": {}}
        ck("471: the demo participant starts with a themes file of several boards or one, and a progress file",
           themes_mod.themes_path(juno).exists() and rounds_mod.progress_path(juno).exists())

        with gets_mod.lpets(arlo, {}):
            lpets_file = gets_mod.gets_path(allot)
        lgets_file = allot / gets_mod.LGETS_FILE
        traj_file = traj_mod.path_of(allot)
        gets_file = gets_mod.gets_path(dogs)

        def lpets_read():
            with gets_mod.lpets(arlo, {}):
                return gets_mod.load(allot)

        def lpets_write():
            with gets_mod.lpets(arlo, {}):
                return gets_mod.write(allot, {"schema": 1, "boards": []})

        def lgets_read():
            with gets_mod.lgets(allot, {}):
                return gets_mod.load(allot)

        def lgets_write():
            with gets_mod.lgets(allot, {}):
                return gets_mod.write(allot, {"schema": 1, "boards": []})

        kinds = [
            ("PETs", themes_mod.themes_path(juno), lambda: themes_mod.load(juno),
             lambda: themes_mod.write(juno, {"boards": [], "current": "v1"}), dogs),
            ("GETs", gets_file, lambda: gets_mod.load(dogs),
             lambda: gets_mod.write(dogs, {"schema": 1, "boards": []}), dogs),
            ("LPETs", lpets_file, lpets_read, lpets_write, allot),
            ("LGETs", lgets_file, lgets_read, lgets_write, allot),
            ("Trajectories", traj_file, lambda: traj_mod.load(allot),
             lambda: traj_mod.write(allot, traj_mod.fresh("2026-12-14T10:00:00+00:00")), allot),
            ("progress", rounds_mod.progress_path(juno), lambda: rounds_mod.load_progress(juno),
             lambda: rounds_mod.save_progress(juno, {"version": 1, "rows": {"x": {}}}), dogs),
        ]
        for label, path, read, write, top in kinds:
            ck(f"471: the {label} file is there to start with", path.is_file(), str(path))
            was = files(top)
            copy = split(path)
            ck(f"471: {label}: split as iCloud does, the name is empty and the copy stands", not path.exists() and copy.is_file())
            held_apart = files(top)
            said_read, said_write = refused(read), refused(write)
            ck(f"471: {label}: a read of the file with the name empty is refused, never taken for no boards",
               said_read is not None and path.name in said_read and copy.name in said_read, said_read)
            ck(f"471: {label}: a write with the name empty is refused in the same line, not a fresh file",
               said_write is not None and path.name in said_write and copy.name in said_write, said_write)
            ck(f"471: {label}: nothing written, no file made at the name, the copy kept as it was",
               not path.exists() and files(top) == held_apart, sorted(set(files(top)) ^ set(held_apart)))
            copy.rename(path)
            ck(f"471: {label}: put back under its name, it reads again and the folder is as it was",
               read() is not None and files(top) == was, sorted(set(files(top)) ^ set(was)))

        # A send must not leave behind the only usable copy of a torn board (idg-5pf9).
        sent_file = base / "torn-board.idiograph"
        for label, path, _read, _write, top in kinds:
            old = path.read_bytes()
            previous = bh.protect_board(path, old)
            path.write_bytes(b'{"bo')
            line = str(bh.recovery_error(path))
            before = files(top)
            who = "Juno" if top == dogs else "Arlo"
            # The longitudinal fixture has only Arlo's workbook but the project's LGETs
            # and Trajectories refer to other participants, so a chosen send omits them.
            partial = {"leave_out": ["audio"]} if label in ("LGETs", "Trajectories") else {"participants": [who]}
            options = [{}, {"boards": "current"}, partial]
            if label == "progress":
                options.append({"participants": [who], "leave_out": ["pets", "gets"]})
            for choice in options:
                for dry in (True, False):
                    try:
                        routes.send_project(top, sent_file, dry_run=dry, **choice)
                    except WorkbookError as exc:
                        said = str(exc)
                    else:
                        said = None
                    ck(f"471: torn {label}, {choice}, dry={dry}: Send refuses with the recovery line",
                       said == line and not sent_file.exists() and files(top) == before, said)
                    # Keep independent checks independent when the regression is still present.
                    sent_file.unlink(missing_ok=True)
                    (top / server_mod.PROJECT_FILE).write_bytes(before[server_mod.PROJECT_FILE])
            if label in ("PETs", "LPETs", "GETs", "LGETs", "Trajectories"):
                omitted = "pets" if label in ("PETs", "LPETs") else "gets"
                choice = {"participants": [who], "leave_out": [omitted]}
                ck(f"471: torn {label}, an omitted kind does not obstruct a dry run",
                   routes.send_project(top, sent_file, dry_run=True, **choice).get("dry_run") is True
                   and files(top) == before)
                ck(f"471: torn {label}, an omitted kind does not obstruct Send",
                   routes.send_project(top, sent_file, **choice).get("sent") is True)
                sent_file.unlink()
                (top / server_mod.PROJECT_FILE).write_bytes(before[server_mod.PROJECT_FILE])
            if label in ("PETs", "progress"):
                ck(f"471: torn {label}, an omitted participant does not obstruct Send",
                   routes.send_project(top, sent_file, participants=["Mabel"]).get("sent") is True)
                sent_file.unlink()
                (top / server_mod.PROJECT_FILE).write_bytes(before[server_mod.PROJECT_FILE])
            path.write_bytes(old)
            ck(f"471: restored {label} can be sent while its recovery copy still stands",
               routes.send_project(top, sent_file, dry_run=True).get("dry_run") is True
               and previous.read_bytes() == old)
            previous.unlink()
            previous.parent.rmdir()
            if not any(previous.parent.parent.iterdir()):
                previous.parent.parent.rmdir()

        # Rename keeps the on-disk folder, but the chosen send transforms names in the pack.
        project = dogs / server_mod.PROJECT_FILE
        saved = project.read_bytes()
        data = json.loads(saved)
        project.write_text(json.dumps(dict(data, names={"Juno": "Wren"})), encoding="utf-8")
        ck("471: a renamed participant is picked by its new name", any(
            p["folder"] == "Juno" and p["label"] == "Wren" for p in routes.send_participants(dogs)))
        for path, choice in ((themes_mod.themes_path(juno), {"participants": ["Wren"]}),
                             (rounds_mod.progress_path(juno), {"participants": ["Wren"], "blind": True})):
            old = path.read_bytes()
            previous = bh.protect_board(path, old)
            path.write_bytes(b'{"bo')
            line = str(bh.recovery_error(path))
            before = files(dogs)
            for dry in (True, False):
                ck(f"471: renamed participant's torn {path.name}, dry={dry}: Send refuses before transformation",
                   refused(lambda: routes.send_project(dogs, sent_file, dry_run=dry, **choice)) == line
                   and not sent_file.exists() and files(dogs) == before)
            path.write_bytes(old)
            # An unreadable file with a copy must also refuse, rather than transform to empty JSON.
            read_whole = locks.read_whole
            def unreadable(file, *args, **kwargs):
                if Path(file) == path:
                    raise PermissionError(path.name)
                return read_whole(file, *args, **kwargs)
            with patch.object(locks, "read_whole", unreadable):
                ck(f"471: renamed participant's unreadable {path.name} also refuses",
                   refused(lambda: routes.send_project(dogs, sent_file, dry_run=True, **choice)) == line
                   and not sent_file.exists())
            previous.unlink()
            previous.parent.rmdir()
            if not any(previous.parent.parent.iterdir()):
                previous.parent.parent.rmdir()
        project.write_bytes(saved)

        # ── the page's route and the command line, on the PETs file and the project's GETs
        was = files(dogs)
        copy = split(themes_mod.themes_path(juno))
        with routes.route_scope("/api/themes-save", {"workbook": str(juno)}):
            said = refused(routes.api_themes_save, {"workbook": str(juno), "version": page})
        ck("471: the page's save of a board is refused, nothing written and no fresh themes file", said is not None
           and copy.name in said and not themes_mod.themes_path(juno).exists(), said)
        with routes.route_scope("/api/themes", {"workbook": str(juno)}):
            said_open = refused(routes.api_themes, {"workbook": str(juno)})
        ck("471: opening the participant's boards is refused with the same line", said_open == said, said_open)
        code, _out, err = run(dogs, "board", "new", "Juno", "--from", spec("board", {
            "pets": [{"title": "A walk", "members": [state["cards"][0]["key"]]}]}), "--note", "x")
        ck("471: the command line's board new is refused with the line, no fresh file", code == 1 and copy.name in err
           and not themes_mod.themes_path(juno).exists(), err)
        code, _out, err = run(dogs, "board", "list", "Juno")
        ck("471: the command line's board list is refused too, never answering no boards", code == 1 and copy.name in err, err)
        copy.rename(themes_mod.themes_path(juno))
        ck("471: the page's route and the command line left the participant's folder as it was", files(dogs) == was,
           sorted(set(files(dogs)) ^ set(was)))

        copy = split(gets_file)
        code, _out, err = run(dogs, "gets", "show")
        ck("471: the command line's gets show is refused where the GETs file is kept apart", code == 1 and copy.name in err, err)
        with routes.route_scope("/api/gets-save", {}):
            said = refused(routes.api_gets_save, {"version": {"id": "b1"}})
        ck("471: the page's GETs save is refused, no fresh GETs file", said is not None and copy.name in said
           and not gets_file.exists(), said)
        copy.rename(gets_file)

        server_mod.ROOT_OVERRIDE = str(allot)
        copy = split(traj_file)
        code, _out, err = run(allot, "trajectories", "show")
        ck("471: the command line's trajectories show is refused where the file is kept apart", code == 1 and copy.name in err, err)
        with routes.route_scope("/api/trajectories-ops", {}):
            said = refused(routes.api_trajectories_ops, {"ops": [{"op": "add", "title": "Steady"}]})
        ck("471: the page's change to Trajectories is refused, no fresh file", said is not None and copy.name in said
           and not traj_file.exists(), said)
        copy.rename(traj_file)
        server_mod.ROOT_OVERRIDE = str(dogs)

        # ── a PETs file whose name is gone with no copy, its History still holding boards, is refused too
        mabel_file = themes_mod.themes_path(mabel)
        history = board_history.folder_of(mabel_file)
        shown = routes.api_themes({"workbook": str(mabel)})
        cards = {c["key"]: {"x": c["x"], "y": c["y"], "text": c["text"]} for c in shown["cards"]}
        for turn in range(2):
            # a board moved and saved with a revision kept: its History goes to chunks beside the file
            moved = {k: dict(v, x=v["x"] + 40 * (turn + 1)) for k, v in cards.items()}
            current = routes.api_themes({"workbook": str(mabel)})
            with routes.route_scope("/api/themes-save", {"workbook": str(mabel)}):
                routes.api_themes_save({"workbook": str(mabel), "revision": "auto", "version": {
                    **current["version"], "cards": moved, "groups": [], "discarded": [], "picks": {}}})
        chunks = [n for n in os.listdir(history) if board_history.CHUNK_NAME.match(n)] if history.is_dir() else []
        ck("471: a participant's History folder holds boards' chunks", bool(chunks), str(history))
        saved_bytes = mabel_file.read_bytes()
        mabel_file.rename(base / "elsewhere.json")
        said = refused(lambda: themes_mod.load(mabel))
        said_write = refused(lambda: themes_mod.write(mabel, {"boards": [], "current": "v1"}))
        ck("471: the name gone with no copy but the History still naming boards, a read and a write are refused",
           said is not None and said_write is not None and not mabel_file.exists(), (said, said_write))
        (base / "elsewhere.json").rename(mabel_file)
        ck("471: and the file put back reads as before", mabel_file.read_bytes() == saved_bytes and themes_mod.load(mabel))

        # ── a participant who has never had a board, a project with no GETs or Trajectories file, still saves
        for stale in (rowan.parent / "Working").glob("Rowan - EN & ES.themes*"):
            shutil.rmtree(stale) if stale.is_dir() else stale.unlink()
        ck("471: a participant with no PETs file and no History reads as no boards", themes_mod.load(rowan) is None)
        fresh_state = routes.api_themes({"workbook": str(rowan)})
        fresh_page = {**fresh_state["version"], "cards": {c["key"]: {"x": c["x"], "y": c["y"], "text": c["text"]}
                                                          for c in fresh_state["cards"]},
                      "groups": [], "discarded": [], "picks": {}}
        with routes.route_scope("/api/themes-save", {"workbook": str(rowan)}):
            saved = routes.api_themes_save({"workbook": str(rowan), "version": fresh_page})
        ck("471: a first board on a participant who has never had one saves a fresh file",
           saved.get("saved") is True and themes_mod.themes_path(rowan).is_file()
           and len(themes_mod.boards_of(themes_mod.load(rowan))) == 1, saved)
        fresh_gets = base / "Fresh"
        fresh_gets.mkdir()
        gets_mod.write(fresh_gets, {"schema": 1, "boards": []})
        traj_mod.write(fresh_gets, traj_mod.fresh("2026-12-14T10:00:00+00:00"))
        ck("471: a project with no GETs or Trajectories file yet writes a first one",
           (fresh_gets / gets_mod.FILE).is_file() and (fresh_gets / traj_mod.FILE).is_file())
        scratch_case = base / "New" / "Zed" / "Zed - EN & ES.xlsx"
        scratch_case.parent.mkdir(parents=True)
        rounds_mod.save_progress(scratch_case, {"version": 1, "rows": {}})
        ck("471: a participant with no progress file yet writes a first one", rounds_mod.progress_path(scratch_case).is_file())

        # ── written in place: the same file, no temporary one left, and a write that fails puts the old bytes back
        for label, path, write in (("PETs", themes_mod.themes_path(juno), lambda: themes_mod.write(juno, themes_mod.load(juno))),
                                   ("GETs", gets_file, lambda: gets_mod.write(dogs, gets_mod.load(dogs))),
                                   ("Trajectories", traj_file, lambda: traj_mod.write(allot, traj_mod.load(allot))),
                                   ("progress", rounds_mod.progress_path(juno),
                                    lambda: rounds_mod.save_progress(juno, dict(rounds_mod.load_progress(juno), last="x")))):
            inode = path.stat().st_ino
            write()
            ck(f"471: {label}: a write goes into the same file, its inode kept, no temporary file left",
               path.stat().st_ino == inode and not [p for p in path.parent.iterdir() if p.name.endswith(".tmp")],
               sorted(p.name for p in path.parent.iterdir()))
        for label, path, write in (("PETs", themes_mod.themes_path(juno),
                                    lambda: themes_mod.write(juno, dict(themes_mod.load(juno), case="changed"))),
                                   ("GETs", gets_file, lambda: gets_mod.write(dogs, dict(gets_mod.load(dogs), changed="x")))):
            before = path.read_bytes()
            real = os.fsync

            def broken(fd):
                raise OSError("the disk went")
            os.fsync = broken
            try:
                said = None
                try:
                    write()
                except OSError as exc:
                    said = str(exc)
            finally:
                os.fsync = real
            ck(f"471: {label}: a write that fails at the flush raises and leaves the file's old bytes", said is not None
               and path.read_bytes() == before, said)

        # ── a first save that fails after its History chunks are written leaves nothing that refuses the next one
        zed = base / "Dogs" / "Zed" / "Zed - EN & ES.xlsx"
        (zed.parent / "Working").mkdir(parents=True)
        shutil.copy2(rowan, zed)
        zed_state = routes.api_themes({"workbook": str(zed)})
        zed_page = {**zed_state["version"], "cards": {c["key"]: {"x": c["x"], "y": c["y"], "text": c["text"]}
                                                      for c in zed_state["cards"]},
                    "groups": [], "discarded": [], "picks": {}}
        real_write = locks.write_over

        def cut(target, data, wait=2.0, guard=None, **kwargs):
            raise OSError("the disk is full")
        locks.write_over = cut
        try:
            with routes.route_scope("/api/themes-save", {"workbook": str(zed)}):
                try:
                    routes.api_themes_save({"workbook": str(zed), "revision": "auto", "version": zed_page})
                except OSError:
                    pass
        finally:
            locks.write_over = real_write
        zed_file = themes_mod.themes_path(zed)
        ck("471: a first save cut at the file's write leaves no file and no History chunk behind",
           not zed_file.exists() and not board_history.chunk_names(zed_file), sorted(board_history.chunk_names(zed_file)))
        with routes.route_scope("/api/themes-save", {"workbook": str(zed)}):
            again = routes.api_themes_save({"workbook": str(zed), "revision": "auto", "version": zed_page})
        ck("471: and the participant can save again, never refused for a History with no file",
           again.get("saved") is True and zed_file.is_file(), again)

        # ── a file read while it is being written is read again, never taken for empty or refused
        import threading
        progress_file = rounds_mod.progress_path(juno)
        whole = progress_file.read_bytes()
        progress_file.write_bytes(whole[:len(whole) // 2])
        threading.Timer(0.15, lambda: progress_file.write_bytes(whole)).start()
        got = rounds_mod.load_progress(juno)
        ck("471: a progress file read while it is half written is read again once whole", got.get("rows") == json.loads(whole)["rows"],
           str(got)[:200])
        progress_file.write_bytes(whole[:len(whole) // 2])
        said = refused(lambda: rounds_mod.load_progress(juno))
        ck("471: a progress file that stays unreadable is refused, never read as empty progress", said is not None, said)
        said_themes = None
        torn = themes_mod.themes_path(mabel)
        keep_bytes = torn.read_bytes()
        torn.write_bytes(keep_bytes[:len(keep_bytes) // 2])
        threading.Timer(0.15, lambda: torn.write_bytes(keep_bytes)).start()
        ck("471: a PETs file read while half written is read again once whole", themes_mod.load(mabel) is not None)
        progress_file.write_bytes(whole)

        # ── the writers that put a file back or take one in write in place too, and a displaced name is refused again
        import codes as codes_mod
        codes_root = base / "TACodes"
        codes_root.mkdir()
        codes_file = codes_mod.path_of(codes_root)
        codes_mod.write(codes_root, codes_mod.fresh("2026-12-14T10:00:00+00:00"))
        inode = codes_file.stat().st_ino
        codes_mod.write(codes_root, codes_mod.fresh("2026-12-14T11:00:00+00:00"))
        ck("471: the thematic analysis codes file is written in place", codes_file.stat().st_ino == inode)
        copy = split(codes_file)
        said_codes = refused(lambda: codes_mod.load(codes_root))
        said_codes_w = refused(lambda: codes_mod.write(codes_root, codes_mod.fresh("2026-12-14T12:00:00+00:00")))
        ck("471: and refused where its name is empty and a numbered copy stands", said_codes is not None
           and said_codes_w is not None and not codes_file.exists(), (said_codes, said_codes_w))
        copy.rename(codes_file)

        import clear_made_notes
        import clear_format
        tf = themes_mod.themes_path(juno)
        inode = tf.stat().st_ino
        clear_made_notes.write_file(tf, themes_mod.load(juno))
        ck("471: clear made notes writes a board file in place", tf.stat().st_ino == inode)

        # the race: the name empties between the guard and the write
        late = themes_mod.themes_path(juno)
        copy = late.with_name(late.name[:-len(".json")] + " 2.json")
        real_guard = board_history.guard_place
        calls = []

        def racing(path):
            calls.append(1)
            if len(calls) == 1:
                Path(path).rename(copy)
            return real_guard(path)
        board_history.guard_place = racing
        try:
            said = refused(lambda: themes_mod.write(juno, themes_mod.load(juno)))
        finally:
            board_history.guard_place = real_guard
        ck("471: a name emptied between the guard and the write is refused at the write, no fresh file", said is not None
           and not late.exists(), said)
        if copy.exists():
            copy.rename(late)

        # one participant's displaced progress file never refuses the whole of Home
        pcopy = split(rounds_mod.progress_path(juno))
        try:
            card = routes.turns_of(juno, "Adam")
            ck("471: a participant whose progress file is kept apart shows no counts and Home goes on", card is None
               and refused(lambda: rounds_mod.load_progress(juno)) is not None)
        finally:
            pcopy.rename(rounds_mod.progress_path(juno))
    finally:
        server_mod.CONFIG_PATH, server_mod.ROOT_OVERRIDE, server_mod.STATE_MEMORY = kept
