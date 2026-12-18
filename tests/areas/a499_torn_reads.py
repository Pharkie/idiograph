"""Area 499: every read of a torn workbook gives the person the one recovery line, never a raw zip error (tornread,
18 December 2026, idg-ciic).

Since train 401 (idg-ect) a workbook save keeps a copy of the old bytes beside it, and `workbook.whole` and
`workbook.checked` refuse a torn workbook with the line that names the copy (`server.workbook_recovery`). Two readers
still did not give it, found by driving every route and command at a torn demo copy: the search of one case
(`idiograph_find.workbook_items` opened the path with no check, raised a raw `BadZipFile`, and `app_search.held` took the
error for a workbook that holds nothing, so This case and `search --case`, and the MCP's search, answered with the hits of
the case's boards alone and never the line) and `turn show`, whose reader wrapped the refusal in "<file> could not be
read: <the line>".

What is checked, on a copy of the demo (never real data) with Rowan's workbook torn by a save cut off after the copy was
made, as area 484 tears one: the page's search of the case, the command line's `search --case` and the MCP's `search`
refuse with the line itself (the same words `workbook.recovery_error` gives, no second copy of the wording, no zip error
and no prefix), `turn show` and the MCP's `turn_show` give the line alone, `idiograph_find.workbook_items` refuses
directly, nothing in the project is written by any of them (every file's bytes the same before and after, the recovery
copy still there), the other readers that already gave the line still give it, a project's search of the other
participants still answers, and once the workbook is whole again the case's search finds its passages."""
from __future__ import annotations

import hashlib
import json
import shutil
from pathlib import Path

from . import support
from .a465_archive import make_project
from .support import check


def snapshot(folder: Path) -> dict:
    """Every file under the folder by its contents, so a run that writes nothing is seen to. The case lock's marker is
    left out: it is no data, and a reader that looks for a writer makes it."""
    return {str(p): hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(Path(folder).rglob("*"))
            if p.is_file() and p.name != ".idiograph.lock"}


def test_torn_reads(scratch: Path):
    print("\n499. Every read of a torn workbook gives the one recovery line, never a raw zip error (tornread, 18 December 2026)")
    import cli
    import idiograph_find
    import idiograph_routes as routes
    import mcp_server
    import server as server_mod
    import workbook as wb_mod
    from errors import WorkbookError

    base = scratch / "torn-reads-499"
    shutil.rmtree(base, ignore_errors=True)
    root, config_file = make_project(base, server_mod)
    book = next((root / "Rowan").glob("*.xlsx"))
    was = (server_mod.ROOT_OVERRIDE, server_mod.CONFIG_PATH)
    server_mod.ROOT_OVERRIDE, server_mod.CONFIG_PATH = str(root), config_file

    def run(*args):
        code, out, err = cli.run(["--config", str(config_file), "--root", str(root), "--json", *args])
        return code, (support.plain(json.loads(out)) if out.strip() else {}), err

    def raw(said: str) -> bool:
        low = said.lower()
        return any(w in low for w in ("badzip", "not a zip", "zipfile", "traceback", "could not be read:"))

    try:
        # the whole workbook first: the checks below fail for the torn one and not for a lack of anything to find
        code, out, err = run("search", "--case", "Rowan", "dog")
        kinds = out.get("counts") or {}
        check("499: a search of a whole workbook's case finds its passages and statements (the baseline)",
              code == 0 and kinds.get("passage") and kinds.get("statement"), err + json.dumps(out)[:300])
        code, out, err = run("turn", "show", "Rowan", support.DEMO_SHEET, "3")
        check("499: and turn show reads its passage", code == 0 and out.get("turns"), err + json.dumps(out)[:200])

        # ── Rowan's workbook torn by a save cut off after the copy of the old bytes was kept
        old = book.read_bytes()
        wb_mod.protect(book, old)
        book.write_bytes(old[:len(old) // 3])
        copy = wb_mod.recovery_copy(book)
        line = str(wb_mod.recovery_error(book))
        check("499: the workbook is torn and a whole copy of the old bytes stands beside it",
              copy is not None and not wb_mod.is_whole(book.read_bytes()) and copy.read_bytes() == old and copy.name in line, line)
        before = snapshot(root)
        rel = server_mod.rel_path(book)

        # the page's Search, This case
        said = ""
        try:
            server_mod.api_search({"scope": "case", "path": rel, "q": "dog"})
        except WorkbookError as exc:
            said = str(exc)
        check("499: the page's search of the case is refused with the recovery line itself, never a zip error or half the hits",
              said == line and not raw(said), said)
        # the same, in a project's search, for the case alone: the page's This project leaves the participant out as Home does
        try:
            got = server_mod.api_search({"scope": "project", "path": rel, "q": "dog"})
            others = got.get("counts", {}).get("passage")
        except WorkbookError as exc:
            others = f"refused: {exc}"
        check("499: a project's search still answers from the participants that read", isinstance(others, int) and others > 0, str(others))

        # the command line
        code, out, err = run("search", "--case", "Rowan", "dog")
        said = out.get("error", "") or err
        check("499: the command line's search --case is refused with the recovery line itself, no hits, no zip error",
              code != 0 and said == line and not raw(said) and not out.get("results"), f"{code} {said} {json.dumps(out)[:200]}")
        code, out, err = run("search", "--case", "Rowan", "--kinds", "pet", "dog")
        check("499: even for kinds the boards hold, a case that will not read is not half answered",
              code != 0 and (out.get("error", "") or err) == line, f"{code} {json.dumps(out)[:200]}")
        code, out, err = run("turn", "show", "Rowan", support.DEMO_SHEET, "3")
        said = out.get("error", "") or err
        check("499: turn show gives the line alone, not wrapped in another 'could not be read'",
              code != 0 and said == line and not raw(said), f"{code} {said}")

        # the MCP's tools run the same code
        mcp = mcp_server.Server(root=str(root), config=str(config_file))
        got = mcp.call(mcp.by_name["search"], {"words": "dog", "case": "Rowan"})
        said = (got.get("structuredContent") or {}).get("error", "")
        check("499: the MCP's search of the case is refused with the recovery line itself",
              got.get("isError") and said == line and not raw(said), str(got)[:300])
        got = mcp.call(mcp.by_name["turn_show"], {"case": "Rowan", "sheet": support.DEMO_SHEET, "row": 3})
        said = (got.get("structuredContent") or {}).get("error", "")
        check("499: the MCP's turn_show gives the line alone", got.get("isError") and said == line and not raw(said), str(got)[:300])

        # the reader itself, for any caller that meets it
        try:
            idiograph_find.workbook_items(book)
            said = ""
        except WorkbookError as exc:
            said = str(exc)
        except Exception as exc:  # noqa: BLE001
            said = f"{type(exc).__name__}: {exc}"
        check("499: the search's own reader of the workbook refuses with the line, not BadZipFile", said == line, said)

        # the GETs audit trail and the reader of the LPET table's passages read a torn participant's transcript: the
        # line, never a trail with that transcript missing ("could not be read here") or a table with its passages
        # dropped (the LPETs screen itself is driven on a longitudinal copy below)
        import gets as gets_mod
        for label, fn in (("the GETs trail card", lambda: routes.api_gets_trail({"workbook": str(book), "get": "G1"})),
                          ("the reader of the LPET table's passages (the helper)", lambda: gets_mod.book_turns(book)("T1"))):
            try:
                fn()
                said = ""
            except WorkbookError as exc:
                said = str(exc)
            check(f"499: {label} is refused with the recovery line", said == line, said)
        outdir = base / "trail-out"
        outdir.mkdir()
        code, out, err = run("gets", "export", "--what", "trail", "--out", str(outdir))
        said = out.get("error", "") or err
        check("499: gets export --what trail is refused with the line, a non-zero exit and no PDF written",
              code != 0 and said == line and not list(outdir.glob("*")),
              f"{code} {said[:200]}")

        # the readers that gave the line already still do, through the routes and the commands a person meets
        for label, args in (("statements", ("statements", "Rowan")), ("board show", ("board", "show", "Rowan")),
                            ("transcript export", ("transcript", "export", "Rowan")),
                            ("participant export", ("participant", "export", "Rowan", "--dry-run")),
                            ("clear-formatting", ("clear-formatting", "--dry-run"))):
            code, out, err = run(*args)
            said = out.get("error", "") or err
            check(f"499: {label} still gives the recovery line", code != 0 and line in said and not raw(said), f"{code} {said[:200]}")
        code, out, err = run("validate")
        check("499: validate names the torn workbook with the line as a problem, never every file reading as its schema says",
              out.get("valid") is False and line in (out.get("problems") or []), f"{code} {json.dumps(out)[:300]}")
        for label, fn, body in (("open", routes.api_open, {"path": rel}), ("themes", routes.api_themes, {"path": rel}),
                                ("export", routes.api_export, {"path": rel})):
            try:
                fn(dict(body))
                said = ""
            except WorkbookError as exc:
                said = str(exc)
            check(f"499: the page's {label} still gives the recovery line", said == line, said)

        # nothing was written or repaired by any of it
        check("499: no read wrote or repaired anything: every file of the project is as it was, the torn workbook and the copy too",
              snapshot(root) == before and wb_mod.recovery_copy(book) == copy and not wb_mod.is_whole(book.read_bytes()),
              str([k for k in set(before) | set(snapshot(root)) if before.get(k) != snapshot(root).get(k)][:4]))

        # ── the workbook whole again: the case's search finds its passages once more
        book.write_bytes(old)
        wb_mod.clear_recovery(book)
        code, out, err = run("search", "--case", "Rowan", "dog")
        check("499: once the workbook is whole again the case's search finds its passages",
              code == 0 and (out.get("counts") or {}).get("passage"), err + json.dumps(out)[:200])
    finally:
        server_mod.ROOT_OVERRIDE, server_mod.CONFIG_PATH = was
    torn_trajectories(scratch)


def torn_trajectories(scratch: Path):
    """Trajectories and the LPETs screen on a copy of the longitudinal demo's Arlo, a passage of his transcript ticked
    as a key quote, then his workbook torn: the board, its turns, a change, Undo, the command line's show and export
    and the LPETs screen are refused with the line, never a board with the passage shown as not chosen, nothing
    written (tornread3, review 2 of idg-ciic)."""
    import cli
    import idiograph_routes as routes
    import server as server_mod
    import workbook as wb_mod
    from errors import WorkbookError

    base = scratch / "torn-traj-499"
    shutil.rmtree(base, ignore_errors=True)
    root = base / "Allotment"
    (root / "Arlo" / "Working").mkdir(parents=True)
    lipa = support.source("demo/lipa")
    held = json.loads((lipa / server_mod.PROJECT_FILE).read_text(encoding="utf-8"))
    held["agents"] = {"allowed": True, "at": "2026-12-18T09:00:00+00:00"}
    (root / server_mod.PROJECT_FILE).write_text(json.dumps(held), encoding="utf-8")
    arlo = root / "Arlo" / "Arlo - EN & ES.xlsx"
    shutil.copy2(lipa / "pristine" / "Arlo - EN & ES.xlsx", arlo)
    for one in sorted((lipa / "pristine" / "Working").glob("Arlo - EN & ES.*")):
        shutil.copy2(one, root / "Arlo" / "Working" / one.name)
    shutil.copy2(lipa / "pristine" / "idiograph-lgets.json", root / "idiograph-lgets.json")
    config_file = base / "config.json"
    config_file.write_text(json.dumps({"projects": [{"root": str(root)}], "interviewer": "Adam", "corpus": "",
                                       "gravity_reference": "", "corpus_exclude": []}), encoding="utf-8")
    was = (server_mod.ROOT_OVERRIDE, server_mod.CONFIG_PATH, server_mod.STATE_MEMORY)
    server_mod.ROOT_OVERRIDE, server_mod.CONFIG_PATH, server_mod.STATE_MEMORY = str(root), config_file, {"recent": []}
    body = {"workbook": str(arlo)}

    def run(*args):
        code, out, err = cli.run(["--config", str(config_file), "--root", str(root), "--json", *args])
        return code, (support.plain(json.loads(out)) if out.strip() else {}), err

    def cell(board: dict) -> dict:
        card = next(c for c in board["participants"] if c["case"] == "Arlo")
        return next(r for r in card["rows"] if r["id"] == "G1")["cells"]["T1"]

    def lpets() -> dict:
        given = dict(body, lpets=True)
        with routes.place_scope("/api/gets", given):
            return routes.api_gets(given)

    def refused(fn) -> str:
        try:
            fn()
        except WorkbookError as exc:
            return str(exc)
        except Exception as exc:  # noqa: BLE001
            return f"{type(exc).__name__}: {exc}"
        return ""

    try:
        turns = routes.api_trajectories_turns(dict(body, participant="Arlo", timepoint="T1"))["turns"]
        turn = next(t for t in turns if len(t["text"].split()) > 6)
        words = turn["text"].split()
        start = turn["text"].index(words[1])
        end = turn["text"].index(words[4]) + len(words[4])
        routes.api_trajectories_ops(dict(body, step=True, ops=[{"op": "quote", "participant": "Arlo", "lpet": "G1", "timepoint": "T1",
                                                     "passage": {"interview": "Before the season", "turn": turn["turn"],
                                                                 "start": start, "end": end}}]))
        whole = cell(routes.api_trajectories(dict(body)))
        lp = lpets()
        check("499: on a whole workbook Trajectories shows the passage ticked as Arlo's key quote, and the LPETs screen's "
              "table has it (the baseline)", whole["chosen"] is True and (whole.get("quote") or {}).get("source") == "transcript"
              and (lp.get("lpet_passages") or {}).get("G1", {}).get("T1"), f"{whole} {str(lp.get('lpet_passages'))[:200]}")

        old = arlo.read_bytes()
        wb_mod.protect(arlo, old)
        arlo.write_bytes(old[:len(old) // 3])
        line = str(wb_mod.recovery_error(arlo))
        before = snapshot(root)

        said = refused(lambda: routes.api_trajectories(dict(body)))
        check("499: Trajectories is refused with the recovery line, never the board with the ticked passage shown as not chosen",
              said == line, said)
        said = refused(lambda: routes.api_trajectories_turns(dict(body, participant="Arlo", timepoint="T1")))
        check("499: its transcript turns are refused with the line", said == line, said)
        for label, ops in (("a dry run", True), ("a change", False)):
            said = refused(lambda: routes.api_trajectories_ops(dict(body, dry_run=ops, ops=[
                {"op": "note", "participant": "Arlo", "note": "Kept going"}])))
            check(f"499: {label} on Trajectories is refused with the line before anything is written", said == line, said)
        said = refused(lambda: routes.api_trajectories_undo(dict(body)))
        check("499: Undo on Trajectories is refused with the line, the step left", said == line, said)
        said = refused(lpets)
        check("499: the LPETs screen is refused with the line, never its table with the ticked passage dropped",
              said == line, said)
        code, out, err = run("trajectories", "show")
        check("499: the command line's trajectories show is refused with the line", code != 0
              and (out.get("error", "") or err) == line, f"{code} {json.dumps(out)[:200]} {err[:200]}")
        code, out, err = run("trajectories", "export")
        check("499: trajectories export is refused with the line, no document written",
              code != 0 and line in (out.get("error", "") or err) and not list(root.glob("*.pdf")),
              f"{code} {json.dumps(out)[:200]} {err[:200]}")
        check("499: nothing on Trajectories wrote or repaired anything",
              snapshot(root) == before and not wb_mod.is_whole(arlo.read_bytes()),
              str([k for k in set(before) | set(snapshot(root)) if before.get(k) != snapshot(root).get(k)][:4]))

        arlo.write_bytes(old)
        wb_mod.clear_recovery(arlo)
        again = cell(routes.api_trajectories(dict(body)))
        check("499: once the workbook is whole again Trajectories shows the passage ticked once more",
              again["chosen"] is True and again.get("quote") == whole.get("quote"), str(again)[:300])
    finally:
        server_mod.ROOT_OVERRIDE, server_mod.CONFIG_PATH, server_mod.STATE_MEMORY = was
