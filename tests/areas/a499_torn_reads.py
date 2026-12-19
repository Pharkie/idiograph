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


def raw(said: str) -> bool:
    """Whether a refusal shows the zip's own error, a traceback or a line wrapped in another 'could not be read'."""
    low = said.lower()
    return any(w in low for w in ("badzip", "not a zip", "zipfile", "traceback", "could not be read:", "crc-32", "encrypted"))


def tear_late(book: Path) -> None:
    """A workbook damaged outside Idiograph: one byte of its largest sheet's data changed near the end of the stream, so
    the file opens and its header reads and a full read fails its checksum. No copy of its old bytes is made."""
    import io
    import zipfile
    old = book.read_bytes()
    with zipfile.ZipFile(io.BytesIO(old)) as z:
        info = max((i for i in z.infolist() if "worksheets/sheet" in i.filename), key=lambda i: i.compress_size)
    raw_bytes = bytearray(old)
    raw_bytes[info.header_offset + 30 + len(info.filename) + len(info.extra) + info.compress_size - 12] ^= 0xFF
    book.write_bytes(bytes(raw_bytes))


def tear_flag(book: Path) -> None:
    """A workbook with one bit of a sheet's header damaged outside Idiograph: the encrypted flag of the general-purpose
    flags set in its central directory entry, so `testzip` raises RuntimeError ("password required") rather than
    answering (review 2 of tornfollow). No copy of its old bytes is made."""
    import io
    import zipfile
    old = book.read_bytes()
    with zipfile.ZipFile(io.BytesIO(old)) as z:
        name = next(i.filename for i in z.infolist() if "worksheets/sheet" in i.filename).encode()
    raw_bytes = bytearray(old)
    # every central directory entry, by its signature, until the one that names the sheet
    at = raw_bytes.find(b"PK\x01\x02")
    while at != -1:
        size = int.from_bytes(raw_bytes[at + 28:at + 30], "little")
        if bytes(raw_bytes[at + 46:at + 46 + size]) == name:
            raw_bytes[at + 8] |= 0x01
            break
        at = raw_bytes.find(b"PK\x01\x02", at + 4)
    book.write_bytes(bytes(raw_bytes))


def every_reader(what: str, base: Path, root: Path, config_file: Path, book: Path, line: str) -> None:
    """Every reader that opens a participant's workbook, on the screen, the command line and the MCP, driven at Rowan's
    damaged workbook: each gives `line` itself (the line `workbook.recovery_error` gives), never a zip error, a
    traceback or the line wrapped in another, and none writes or repairs anything (train 426's set, idg-ciic, and the
    same set for a workbook damaged with no copy of its old bytes beside it, tornfollow3)."""
    import gets as gets_mod
    import cli
    import idiograph_find
    import idiograph_routes as routes
    import mcp_server
    import server as server_mod
    import workbook as wb_mod
    from errors import WorkbookError

    def run(*args):
        code, out, err = cli.run(["--config", str(config_file), "--root", str(root), "--json", *args])
        return code, (support.plain(json.loads(out)) if out.strip() else {}), err

    def refused(fn) -> str:
        try:
            fn()
        except WorkbookError as exc:
            return str(exc)
        except Exception as exc:  # noqa: BLE001
            return f"{type(exc).__name__}: {exc}"
        return ""

    before = snapshot(root)
    rel = server_mod.rel_path(book)
    said = refused(lambda: server_mod.api_search({"scope": "case", "path": rel, "q": "dog"}))
    check(f"499 ({what}): the page's search of the case is refused with the line itself, never a zip error or half the hits",
          said == line and not raw(said), said)
    try:
        got = server_mod.api_search({"scope": "project", "path": rel, "q": "dog"})
        others = got.get("counts", {}).get("passage")
    except Exception as exc:  # noqa: BLE001
        others = f"refused: {exc}"
    check(f"499 ({what}): a project's search still answers from the participants that read", isinstance(others, int) and others > 0,
          str(others))

    code, out, err = run("search", "--case", "Rowan", "dog")
    said = out.get("error", "") or err
    check(f"499 ({what}): the command line's search --case is refused with the line itself, no hits, no zip error",
          code != 0 and said == line and not raw(said) and not out.get("results"), f"{code} {said} {json.dumps(out)[:200]}")
    code, out, err = run("search", "--case", "Rowan", "--kinds", "pet", "dog")
    check(f"499 ({what}): even for kinds the boards hold, a case that will not read is not half answered",
          code != 0 and (out.get("error", "") or err) == line, f"{code} {json.dumps(out)[:200]}")
    code, out, err = run("turn", "show", "Rowan", support.DEMO_SHEET, "3")
    said = out.get("error", "") or err
    check(f"499 ({what}): turn show gives the line alone, not wrapped in another 'could not be read'",
          code != 0 and said == line and not raw(said), f"{code} {said}")

    # the MCP's tools run the same code
    mcp = mcp_server.Server(root=str(root), config=str(config_file))
    for tool, given in (("search", {"words": "dog", "case": "Rowan"}),
                        ("turn_show", {"case": "Rowan", "sheet": support.DEMO_SHEET, "row": 3}),
                        ("statements", {"case": "Rowan"}), ("board_show", {"case": "Rowan"}),
                        ("transcript_export", {"case": "Rowan", "out": str(base / f"mcp-{what[:4]}.pdf")}),
                        ("participant_export", {"case": "Rowan", "dry_run": True})):
        try:
            got = mcp.call(mcp.by_name[tool], dict(given))
        except Exception as exc:  # noqa: BLE001
            got = {"isError": True, "structuredContent": {"error": f"{type(exc).__name__}: {exc}"}}
        said = (got.get("structuredContent") or {}).get("error", "") or json.dumps(got.get("content") or "")[:300]
        check(f"499 ({what}): the MCP's {tool} is refused with the line itself", got.get("isError") and said == line and not raw(said),
              str(got)[:300])

    # the reader itself, for any caller that meets it
    said = refused(lambda: idiograph_find.workbook_items(book))
    check(f"499 ({what}): the search's own reader of the workbook refuses with the line, not the zip's error", said == line, said)

    # the GETs audit trail and the reader of the LPET table's passages read a participant's transcript: the line,
    # never a trail with that transcript missing ("could not be read here") or a table with its passages dropped
    for label, fn in (("the GETs trail card", lambda: routes.api_gets_trail({"workbook": str(book), "get": "G1"})),
                      ("the reader of the LPET table's passages (the helper)", lambda: gets_mod.book_turns(book)("T1"))):
        said = refused(fn)
        check(f"499 ({what}): {label} is refused with the line", said == line, said)
    outdir = base / f"trail-out-{what[:4]}"
    outdir.mkdir()
    code, out, err = run("gets", "export", "--what", "trail", "--out", str(outdir))
    said = out.get("error", "") or err
    check(f"499 ({what}): gets export --what trail is refused with the line, a non-zero exit and no PDF written",
          code != 0 and said == line and not list(outdir.glob("*")), f"{code} {said[:200]}")

    # the commands and the page a person meets
    for label, args in (("statements", ("statements", "Rowan")), ("board show", ("board", "show", "Rowan")),
                        ("transcript export", ("transcript", "export", "Rowan")),
                        ("participant export", ("participant", "export", "Rowan", "--dry-run")),
                        ("clear-formatting", ("clear-formatting", "--dry-run"))):
        try:
            code, out, err = run(*args)
        except Exception as exc:  # noqa: BLE001
            code, out, err = 99, {}, f"Traceback: {type(exc).__name__}: {exc}"
        said = out.get("error", "") or err
        check(f"499 ({what}): {label} gives the line", code != 0 and line in said and not raw(said), f"{code} {said[:200]}")
    code, out, err = run("validate")
    check(f"499 ({what}): validate names the workbook with the line as a problem, never every file reading as its schema says",
          out.get("valid") is False and line in (out.get("problems") or []), f"{code} {json.dumps(out)[:300]}")
    for label, fn, body in (("open", routes.api_open, {"path": rel}), ("themes", routes.api_themes, {"path": rel}),
                            ("export", routes.api_export, {"path": rel})):
        said = refused(lambda: fn(dict(body)))
        check(f"499 ({what}): the page's {label} gives the line", said == line, said)
    row = next((r for r in routes.list_cases(root) if r["path"] == rel), None)
    check(f"499 ({what}): Home's list keeps the participant with the line, and the others", row is not None
          and row.get("recovery") == line and len(routes.list_cases(root)) > 1, str(row)[:200])

    check(f"499 ({what}): no read wrote or repaired anything: every file of the project is as it was",
          snapshot(root) == before and not wb_mod.is_whole(book.read_bytes()),
          str([k for k in set(before) | set(snapshot(root)) if before.get(k) != snapshot(root).get(k)][:4]))


def test_torn_reads(scratch: Path):
    print("\n499. Every read of a torn workbook gives the one recovery line, never a raw zip error (tornread, 18 December 2026)")
    import cli
    import idiograph_routes as routes
    import server as server_mod
    import workbook as wb_mod

    base = scratch / "torn-reads-499"
    shutil.rmtree(base, ignore_errors=True)
    root, config_file = make_project(base, server_mod)
    book = next((root / "Rowan").glob("*.xlsx"))
    was = (server_mod.ROOT_OVERRIDE, server_mod.CONFIG_PATH)
    server_mod.ROOT_OVERRIDE, server_mod.CONFIG_PATH = str(root), config_file

    def run(*args):
        code, out, err = cli.run(["--config", str(config_file), "--root", str(root), "--json", *args])
        return code, (support.plain(json.loads(out)) if out.strip() else {}), err

    try:
        # the whole workbook first: the checks below fail for the torn one and not for a lack of anything to find
        code, out, err = run("search", "--case", "Rowan", "dog")
        kinds = out.get("counts") or {}
        check("499: a search of a whole workbook's case finds its passages and statements (the baseline)",
              code == 0 and kinds.get("passage") and kinds.get("statement"), err + json.dumps(out)[:300])
        code, out, err = run("turn", "show", "Rowan", support.DEMO_SHEET, "3")
        check("499: and turn show reads its passage", code == 0 and out.get("turns"), err + json.dumps(out)[:200])
        n_cases = len(routes.list_cases(root))

        # ── Rowan's workbook torn by a save cut off after the copy of the old bytes was kept
        old = book.read_bytes()
        wb_mod.protect(book, old)
        book.write_bytes(old[:len(old) // 3])
        copy = wb_mod.recovery_copy(book)
        line = str(wb_mod.recovery_error(book))
        check("499: the workbook is torn and a whole copy of the old bytes stands beside it",
              copy is not None and not wb_mod.is_whole(book.read_bytes()) and copy.read_bytes() == old and copy.name in line, line)
        every_reader("torn, its copy beside it", base, root, config_file, book, line)
        check("499: and the copy is still there", wb_mod.recovery_copy(book) == copy, "")
        book.write_bytes(old)
        wb_mod.clear_recovery(book)

        # ── the same workbook damaged outside Idiograph with no copy of its old bytes beside it (idg-1smm): a byte of a
        # sheet changed (its checksum fails), the file cut short (no zip at all), and one flag bit set (testzip raises)
        for what, damage in (("a byte changed, no copy", tear_late),
                             ("cut short, no copy", lambda b: b.write_bytes(old[:len(old) // 3])),
                             ("a flag bit set, no copy", tear_flag)):
            damage(book)
            line = str(wb_mod.recovery_error(book))
            check(f"499 ({what}): the workbook is damaged, no copy of its old bytes beside it, and the line is the plain one",
                  not wb_mod.is_whole(book.read_bytes()) and not wb_mod.recovery_files(book) and "idiograph-recovery" not in line
                  and "could not be read" in line, line)
            every_reader(what, base, root, config_file, book, line)
            book.write_bytes(old)

        # ── the workbook whole again: the case's search finds its passages once more, Home as it was
        code, out, err = run("search", "--case", "Rowan", "dog")
        check("499: once the workbook is whole again the case's search finds its passages",
              code == 0 and (out.get("counts") or {}).get("passage"), err + json.dumps(out)[:200])
        check("499: and Home lists every participant with no line", len(routes.list_cases(root)) == n_cases
              and not any(r.get("recovery") for r in routes.list_cases(root)), "")
    finally:
        server_mod.ROOT_OVERRIDE, server_mod.CONFIG_PATH = was
    torn_trajectories(scratch, "torn")
    torn_trajectories(scratch, "late")
    torn_follow(scratch)
    intact_elsewhere(scratch)
    replaced_whole(scratch)


def torn_trajectories(scratch: Path, damage: str):
    """Trajectories and the LPETs screen on a copy of the longitudinal demo's Arlo, a passage of their transcript ticked
    as a key quote, then their workbook torn (`damage` "torn", a save cut off with its copy beside it) or damaged outside
    Idiograph with no copy ("late", a byte of a sheet changed, tornfollow3): the board, its turns, a change, Undo, the command line's show and export
    and the LPETs screen are refused with the line, never a board with the passage shown as not chosen, nothing
    written (tornread3, review 2 of idg-ciic)."""
    import cli
    import idiograph_routes as routes
    import server as server_mod
    import workbook as wb_mod
    from errors import WorkbookError

    base = scratch / f"torn-traj-499-{damage}"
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
        check(f"499 ({damage}): on a whole workbook Trajectories shows the passage ticked as Arlo's key quote, and the LPETs screen's "
              "table has it (the baseline)", whole["chosen"] is True and (whole.get("quote") or {}).get("source") == "transcript"
              and (lp.get("lpet_passages") or {}).get("G1", {}).get("T1"), f"{whole} {str(lp.get('lpet_passages'))[:200]}")

        old = arlo.read_bytes()
        if damage == "torn":
            wb_mod.protect(arlo, old)
            arlo.write_bytes(old[:len(old) // 3])
        else:
            tear_late(arlo)
        line = str(wb_mod.recovery_error(arlo))
        check(f"499 ({damage}): Arlo's workbook is damaged, its copy beside it only when torn by a save",
              not wb_mod.is_whole(arlo.read_bytes()) and bool(wb_mod.recovery_files(arlo)) == (damage == "torn"), line)
        before = snapshot(root)

        said = refused(lambda: routes.api_trajectories(dict(body)))
        check(f"499 ({damage}): Trajectories is refused with the recovery line, never the board with the ticked passage shown as not chosen",
              said == line, said)
        said = refused(lambda: routes.api_trajectories_turns(dict(body, participant="Arlo", timepoint="T1")))
        check(f"499 ({damage}): its transcript turns are refused with the line", said == line, said)
        for label, ops in (("a dry run", True), ("a change", False)):
            said = refused(lambda: routes.api_trajectories_ops(dict(body, dry_run=ops, ops=[
                {"op": "note", "participant": "Arlo", "note": "Kept going"}])))
            check(f"499 ({damage}): {label} on Trajectories is refused with the line before anything is written", said == line, said)
        said = refused(lambda: routes.api_trajectories_undo(dict(body)))
        check(f"499 ({damage}): Undo on Trajectories is refused with the line, the step left", said == line, said)
        said = refused(lpets)
        check(f"499 ({damage}): the LPETs screen is refused with the line, never its table with the ticked passage dropped",
              said == line, said)
        code, out, err = run("trajectories", "show")
        check(f"499 ({damage}): the command line's trajectories show is refused with the line", code != 0
              and (out.get("error", "") or err) == line, f"{code} {json.dumps(out)[:200]} {err[:200]}")
        code, out, err = run("trajectories", "export")
        check(f"499 ({damage}): trajectories export is refused with the line, no document written",
              code != 0 and line in (out.get("error", "") or err) and not list(root.glob("*.pdf")),
              f"{code} {json.dumps(out)[:200]} {err[:200]}")
        check(f"499 ({damage}): nothing on Trajectories wrote or repaired anything",
              snapshot(root) == before and not wb_mod.is_whole(arlo.read_bytes()),
              str([k for k in set(before) | set(snapshot(root)) if before.get(k) != snapshot(root).get(k)][:4]))

        arlo.write_bytes(old)
        wb_mod.clear_recovery(arlo)
        again = cell(routes.api_trajectories(dict(body)))
        check(f"499 ({damage}): once the workbook is whole again Trajectories shows the passage ticked once more",
              again["chosen"] is True and again.get("quote") == whole.get("quote"), str(again)[:300])
    finally:
        server_mod.ROOT_OVERRIDE, server_mod.CONFIG_PATH, server_mod.STATE_MEMORY = was


def torn_follow(scratch: Path):
    """The two readers train 426 left (tornfollow, 18 December 2026): sending a project (idg-jmb1) and a case search of a
    workbook damaged outside Idiograph, with no copy of its old bytes beside it (idg-1smm)."""
    import threading
    import zipfile

    import app_search
    import cli
    import idiograph_find
    import idiograph_routes as routes
    import mcp_server
    import server as server_mod
    import workbook as wb_mod
    from errors import WorkbookError

    base = scratch / "torn-follow-499"
    shutil.rmtree(base, ignore_errors=True)
    root, config_file = make_project(base, server_mod)
    book = next((root / "Rowan").glob("*.xlsx"))
    was = (server_mod.ROOT_OVERRIDE, server_mod.CONFIG_PATH)
    server_mod.ROOT_OVERRIDE, server_mod.CONFIG_PATH = str(root), config_file
    out_dir = base / "out"
    out_dir.mkdir()

    def run(*args):
        code, out, err = cli.run(["--config", str(config_file), "--root", str(root), "--json", *args])
        return code, (support.plain(json.loads(out)) if out.strip() else {}), err

    def refused(fn) -> str:
        try:
            fn()
        except WorkbookError as exc:
            return str(exc)
        return ""

    def packed(file: Path) -> dict:
        with zipfile.ZipFile(file) as z:
            return {n: z.read(n) for n in z.namelist()}

    try:
        # ── idg-jmb1: sending a project
        whole = out_dir / "whole.idiograph"
        got = routes.api_send_project({"root": str(root), "to": str(whole)})
        healthy = packed(whole)
        check("499: a healthy project sends, its workbooks inside as they are (the baseline)",
              got.get("sent") is True and any(n.endswith(".xlsx") and "Rowan" in n for n in healthy), str(got)[:200])
        dry_whole = routes.api_send_project({"root": str(root), "to": str(out_dir / "dry.idiograph"), "dry_run": True})

        old = book.read_bytes()
        wb_mod.protect(book, old)
        book.write_bytes(old[:len(old) // 3])
        line = str(wb_mod.recovery_error(book))
        check("499: Rowan's workbook is torn with its copy beside it, for a send", wb_mod.recovery_copy(book) is not None
              and not wb_mod.is_whole(book.read_bytes()) and "idiograph-recovery" in line, line)
        # the baseline send wrote the project's id; it is taken out again, so a refusal that came after the write would show
        proj = json.loads((root / server_mod.PROJECT_FILE).read_text(encoding="utf-8"))
        had_uid = bool(proj.pop("uid", None))
        (root / server_mod.PROJECT_FILE).write_text(json.dumps(proj, indent=2) + "\n", encoding="utf-8")
        project_file_before = (root / server_mod.PROJECT_FILE).read_bytes()
        check("499: the project's id is taken out before the torn sends, so a send that wrote it before refusing is seen",
              had_uid and "uid" not in json.loads(project_file_before), "")
        before = snapshot(root)
        for label, call in (
                ("the screen's Send", lambda: routes.api_send_project({"root": str(root), "to": str(out_dir / "torn.idiograph")})),
                ("the screen's dry run", lambda: routes.api_send_project(
                    {"root": str(root), "to": str(out_dir / "torn.idiograph"), "dry_run": True})),
                ("a send of Rowan alone", lambda: routes.api_send_project(
                    {"root": str(root), "to": str(out_dir / "torn.idiograph"), "participants": ["Rowan"]})),
                ("a send of the current board alone", lambda: routes.api_send_project(
                    {"root": str(root), "to": str(out_dir / "torn.idiograph"), "boards": "current"}))):
            said = refused(call)
            check(f"499: {label} is refused with the recovery line, before anything is written", said == line, said)
        code, out, err = run("project", "send", "--to", str(out_dir / "torn.idiograph"))
        said = out.get("error", "") or err
        check("499: the command line's project send is refused with the line, a non-zero exit and no file",
              code != 0 and said == line and not (out_dir / "torn.idiograph").exists(), f"{code} {said[:200]}")
        code, out, err = run("project", "send", "--dry-run", "--to", str(out_dir / "torn.idiograph"))
        check("499: and so is its dry run", code != 0 and (out.get("error", "") or err) == line, f"{code} {json.dumps(out)[:200]}")
        mcp = mcp_server.Server(root=str(root), config=str(config_file))
        got = mcp.call(mcp.by_name["project_send"], {"to": str(out_dir / "torn.idiograph")})
        said = (got.get("structuredContent") or {}).get("error", "")
        check("499: the MCP's project_send is refused with the line", got.get("isError") and said == line, str(got)[:300])
        check("499: no send wrote a pack, or the project's id, or anything else: every file is as it was",
              sorted(p.name for p in out_dir.iterdir()) == ["whole.idiograph"]
              and "uid" not in json.loads((root / server_mod.PROJECT_FILE).read_text(encoding="utf-8"))
              and snapshot(root) == before, str([k for k in set(before) | set(snapshot(root)) if before.get(k) != snapshot(root).get(k)][:4]))
        # a participant a chosen send leaves out is not looked at: Juno alone sends
        got = routes.api_send_project({"root": str(root), "to": str(out_dir / "juno.idiograph"), "participants": ["Juno"]})
        sent = packed(out_dir / "juno.idiograph")
        check("499: a chosen send that leaves the torn participant out still sends, with none of Rowan's files",
              got.get("sent") is True and not any("Rowan" in n for n in sent), str(got)[:200])
        (root / server_mod.PROJECT_FILE).write_bytes(project_file_before)

        book.write_bytes(old)
        wb_mod.clear_recovery(book)
        again = out_dir / "again.idiograph"
        routes.api_send_project({"root": str(root), "to": str(again)})
        later = packed(again)
        differ = sorted(k for k in set(later) | set(healthy) if later.get(k) != healthy.get(k))
        check("499: once the workbook is whole again the project sends exactly as before, file for file",
              not [k for k in differ if not k.endswith("idiograph-sent.json") and "idiograph-project" not in k], str(differ))
        check("499: and its dry run says what it said before",
              routes.api_send_project({"root": str(root), "to": str(out_dir / "dry2.idiograph"), "dry_run": True}) == dry_whole,
              "")

        # ── idg-1smm: a case search of a workbook damaged outside Idiograph, no copy beside it
        check("499: a search of the whole workbook's case finds its passages (the baseline)",
              server_mod.api_search({"scope": "case", "path": server_mod.rel_path(book), "q": "dog"}).get("counts", {}).get("passage"), "")
        tear_late(book)
        rel = server_mod.rel_path(book)
        check("499: the workbook is damaged with no copy of its old bytes beside it",
              not wb_mod.is_whole(book.read_bytes()) and not wb_mod.recovery_files(book), "")
        said_line = str(wb_mod.recovery_error(book))
        before = snapshot(root)
        said = refused(lambda: server_mod.api_search({"scope": "case", "path": rel, "q": "dog"}))
        check("499: the page's search of the case is refused with the workbook's own line, never the hits of its boards alone",
              said == said_line and "could not be read" in said, said)
        found = ""
        try:
            idiograph_find.distil_found(app_search.query("dog", False, False)[1], "case",
                                        [{"case": "Rowan", "workbook": book, "path": rel}], None, None)
        except WorkbookError as exc:
            found = str(exc)
        check("499: so is the search an agent's command builds from the same case (distil_found)", found == said_line, found)
        code, out, err = run("search", "--case", "Rowan", "dog")
        check("499: an agent's search of a case that cannot be read gives the workbook's own line, a non-zero exit and no hits, "
              "never 'No participant called Rowan'",
              code != 0 and (out.get("error", "") or err) == said_line and not out.get("results"), f"{code} {json.dumps(out)[:200]}")
        mcp = mcp_server.Server(root=str(root), config=str(config_file))
        got = mcp.call(mcp.by_name["search"], {"words": "dog", "case": "Rowan"})
        said = (got.get("structuredContent") or {}).get("error", "")
        check("499: and so is the MCP's search", got.get("isError") and said == said_line, str(got)[:300])
        row = next((r for r in routes.list_cases(root) if r["path"] == rel), None)
        check("499: Home's list keeps the participant, with the line, as it keeps a torn one with a copy",
              row is not None and row.get("recovery") == said_line, str(row)[:200])
        code, out, err = run("cases")
        check("499: the command line's participant list keeps Rowan, its line said", code == 0 and said_line in json.dumps(out),
              f"{code} {json.dumps(out)[:200]}")
        for label, call in (("the screen's Send", lambda: routes.api_send_project({"root": str(root), "to": str(out_dir / "dmg.idiograph")})),
                            ("a dry run of it", lambda: routes.api_send_project(
                                {"root": str(root), "to": str(out_dir / "dmg.idiograph"), "dry_run": True}))):
            said = refused(call)
            check(f"499: {label} of a project with such a workbook is refused with its line, nothing packed as it is",
                  said == said_line and not (out_dir / "dmg.idiograph").exists(), said)
        stray = base / "Dogs" / "Stray.xlsx"
        shutil.copy2(book, stray)
        check("499: an Excel file that is no case's own workbook (no progress or themes file of its stem) is not taken for one",
              wb_mod.damaged_line(stray) is None and not any(r["path"].endswith("Stray.xlsx") and r.get("recovery") for r in routes.list_cases(root)),
              "")
        stray.unlink()
        check("499: the project's search still answers from the participants that read (idg-vaaa left as it is)",
              isinstance(server_mod.api_search({"scope": "project", "path": rel, "q": "dog"}).get("counts", {}).get("passage"), int), "")
        check("499: a search wrote or repaired nothing", snapshot(root) == before, "")

        # a save in flight is no damage: the same bytes while another writer holds the case's lock are refused as busy
        import locks
        up, let_go = threading.Event(), threading.Event()

        def writer():
            with locks.held(wb_mod.case_lock(book)):
                up.set()
                let_go.wait(10)

        thread = threading.Thread(target=writer)
        thread.start()
        try:
            up.wait(10)
            try:
                wb_mod.refuse_unreadable(book)
                busy = ""
            except WorkbookError as exc:
                busy = f"{getattr(exc, 'code', '')}: {exc}"
            # and through the page's search and the reader every screen opens with, the wait cut short for the check
            wait_was, locks.WAIT = locks.WAIT, 0.3
            try:
                routed = []
                for fn in (lambda: server_mod.api_search({"scope": "case", "path": rel, "q": "dog"}),
                           lambda: wb_mod.checked(book)):
                    try:
                        fn()
                        routed.append("")
                    except WorkbookError as exc:
                        routed.append(f"{getattr(exc, 'code', '')}: {exc}")
            finally:
                locks.WAIT = wait_was
        finally:
            let_go.set()
            thread.join()
        check("499: while another writer holds the case's lock the damaged bytes are refused as busy, never as damage",
              busy.startswith("busy:"), busy)
        check("499: and so are the page's search of the case and the reader every screen opens with (`checked`)",
              all(r.startswith("busy:") for r in routed), str(routed))
    finally:
        server_mod.ROOT_OVERRIDE, server_mod.CONFIG_PATH = was


def tear_member(book: Path, name: str) -> None:
    """One byte of the member `name`'s stored data changed, outside Idiograph, with no copy of the old bytes kept: its
    CRC fails when it is read, and every other member is as it was."""
    import io
    import zipfile
    old = book.read_bytes()
    with zipfile.ZipFile(io.BytesIO(old)) as z:
        info = z.getinfo(name)
    raw_bytes = bytearray(old)
    start = info.header_offset + 30 + len(info.filename) + len(info.extra)
    raw_bytes[start + max(0, info.compress_size // 2)] ^= 0xFF
    book.write_bytes(bytes(raw_bytes))


def intact_elsewhere(scratch: Path):
    """A bad CRC in a member no reader opens (docProps/app.xml) refuses nothing: the participant is on Home with no
    line and every screen, command and tool reads the workbook as before; the same damage in a sheet member still
    refuses with the line (review 3 of tornfollow). And the memory of a verdict cleared by another thread between its
    store and its return is no KeyError (review 3)."""
    import io
    import zipfile

    import cli
    import idiograph_routes as routes
    import mcp_server
    import server as server_mod
    import workbook as wb_mod

    base = scratch / "torn-elsewhere-499"
    shutil.rmtree(base, ignore_errors=True)
    root, config_file = make_project(base, server_mod)
    book = next((root / "Rowan").glob("*.xlsx"))
    was = (server_mod.ROOT_OVERRIDE, server_mod.CONFIG_PATH)
    server_mod.ROOT_OVERRIDE, server_mod.CONFIG_PATH = str(root), config_file

    def run(*args):
        code, out, err = cli.run(["--config", str(config_file), "--root", str(root), "--json", *args])
        return code, (support.plain(json.loads(out)) if out.strip() else {}), err

    try:
        old = book.read_bytes()
        tear_member(book, "docProps/app.xml")
        with zipfile.ZipFile(io.BytesIO(book.read_bytes())) as z:
            bad = z.testzip()
        check("499 (elsewhere): docProps/app.xml fails its CRC, no copy beside it, every other member whole",
              bad == "docProps/app.xml" and not wb_mod.recovery_files(book), str(bad))
        rel = server_mod.rel_path(book)
        row = next((r for r in routes.list_cases(root) if r["path"] == rel), None)
        check("499 (elsewhere): Home lists the participant with no line", row is not None and not row.get("recovery"), str(row)[:200])
        try:
            opened, said = routes.api_open({"path": rel}), ""
        except Exception as exc:  # noqa: BLE001
            opened, said = None, f"{type(exc).__name__}: {exc}"
        check("499 (elsewhere): the page opens the workbook", opened is not None and not said, said)
        try:
            hits, said = server_mod.api_search({"scope": "case", "path": rel, "q": "dog"}).get("counts", {}).get("passage"), ""
        except Exception as exc:  # noqa: BLE001
            hits, said = None, f"{type(exc).__name__}: {exc}"
        check("499 (elsewhere): the page's search of the case finds its passages", bool(hits), said)
        for label, args in (("statements", ("statements", "Rowan")), ("search --case", ("search", "--case", "Rowan", "dog")),
                            ("turn show", ("turn", "show", "Rowan", support.DEMO_SHEET, "3")),
                            ("participant export --dry-run", ("participant", "export", "Rowan", "--dry-run")),
                            ("cases", ("cases",))):
            code, out, err = run(*args)
            check(f"499 (elsewhere): the command line's {label} reads it", code == 0 and "could not be read" not in json.dumps(out),
                  f"{code} {(out.get('error', '') or err)[:200]}")
        code, out, err = run("validate")
        check("499 (elsewhere): validate names no problem of the workbook",
              not any("could not be read" in p for p in (out.get("problems") or [])), json.dumps(out)[:300])
        mcp = mcp_server.Server(root=str(root), config=str(config_file))
        got = mcp.call(mcp.by_name["statements"], {"case": "Rowan"})
        check("499 (elsewhere): the MCP's statements reads it", not got.get("isError"), str(got)[:300])
        said = ""
        try:
            routes.api_send_project({"root": str(root), "to": str(base / "elsewhere.idiograph"), "dry_run": True})
        except Exception as exc:  # noqa: BLE001
            said = f"{type(exc).__name__}: {exc}"
        check("499 (elsewhere): a dry run of Send is not refused", not said, said)

        # the same damage in a sheet member still refuses, in the line
        book.write_bytes(old)
        sheet = next(n for n in zipfile.ZipFile(io.BytesIO(old)).namelist() if n.startswith("xl/worksheets/sheet"))
        tear_member(book, sheet)
        line = str(wb_mod.recovery_error(book))
        code, out, err = run("statements", "Rowan")
        check("499 (elsewhere): a bad CRC in a sheet member still refuses with the line", code != 0
              and (out.get("error", "") or err) == line and not raw(out.get("error", "") or err), f"{code} {(out.get('error', '') or err)[:200]}")
        try:
            routes.api_open({"path": rel})
            said = ""
        except Exception as exc:  # noqa: BLE001
            said = str(exc)
        check("499 (elsewhere): and so does the page's open", said == line, said)
        book.write_bytes(old)

        # the memory of verdicts cleared by another thread between the store and the return
        class Cleared(dict):
            def __setitem__(self, key, value):
                super().__setitem__(key, value)
                self.clear()

        held = wb_mod.BYTES_SEEN
        wb_mod.BYTES_SEEN = Cleared()
        try:
            try:
                verdict, said = wb_mod.whole_bytes(old), ""
            except Exception as exc:  # noqa: BLE001
                verdict, said = None, f"{type(exc).__name__}: {exc}"
        finally:
            wb_mod.BYTES_SEEN = held
        check("499: a verdict cleared by another thread between its store and its return is still given, never a KeyError",
              verdict is True and not said, said)
    finally:
        server_mod.ROOT_OVERRIDE, server_mod.CONFIG_PATH = was



def replaced_whole(scratch: Path):
    """The calls that put other bytes in a workbook's place whole, Reset demo (one case and every case) and a demo shipped
    again (the IPA demo, one written case, the thematic analysis, longitudinal and reflexive demos), are not refused
    by a workbook that is damaged with no copy or torn with its copy: putting good bytes over it is what mends it
    (train 429's area 427). A workbook open in Excel still refuses each, and the readers still refuse the damaged one
    (tornfollow3, round 5)."""
    import make_demo
    import make_demo_lipa
    import make_demo_rta
    import workbook as wb_mod
    from errors import WorkbookError

    demo = scratch / "replaced-499" / "demo"
    shutil.rmtree(demo.parent, ignore_errors=True)
    shutil.copytree(support.source("demo"), demo)
    pristine = demo / "pristine"
    juno = demo / "Juno" / f"Juno{make_demo.EN_ES}"
    rowan = demo / "Rowan" / f"Rowan{make_demo.EN_ES}"

    def refused(fn) -> str:
        try:
            fn()
        except WorkbookError as exc:
            return str(exc)
        except Exception as exc:  # noqa: BLE001
            return f"{type(exc).__name__}: {exc}"
        return ""

    def worked_in(book: Path) -> None:
        # a demo worked in has the case's own progress file, which makes the workbook the case's own (`own_workbook`)
        side = book.parent / "Working" / f"{book.stem}.progress.json"
        if not side.exists():
            side.parent.mkdir(exist_ok=True)
            side.write_text("{}", encoding="utf-8")

    for one in (juno, rowan, demo / "ta" / "Juno" / f"Juno{make_demo.EN_ES}"):
        worked_in(one)
    # Juno damaged outside Idiograph, no copy; Rowan torn by a save, its copy beside it
    tear_late(juno)
    old = rowan.read_bytes()
    wb_mod.protect(rowan, old)
    rowan.write_bytes(old[:len(old) // 3])
    check("499 (replaced): a reader refuses both damaged demo workbooks (the baseline)",
          refused(lambda: wb_mod.checked(juno)) == str(wb_mod.recovery_error(juno))
          and refused(lambda: wb_mod.checked(rowan)) == str(wb_mod.recovery_error(rowan)), "")
    said = refused(lambda: make_demo.reset(pristine, rowan))
    check("499 (replaced): Reset of one case puts the shipped workbook over a torn one, never refused, and its stale copy goes",
          not said and rowan.read_bytes() == (pristine / rowan.name).read_bytes() and not wb_mod.recovery_files(rowan), said)
    wb_mod.protect(rowan, old)
    rowan.write_bytes(old[:len(old) // 3])
    said = refused(lambda: make_demo.reset_all(pristine, demo))
    check("499 (replaced): Reset demo puts every shipped workbook back over a damaged and a torn one, never refused",
          not said and juno.read_bytes() == (pristine / juno.name).read_bytes()
          and rowan.read_bytes() == (pristine / rowan.name).read_bytes(), said)

    # Excel's lock still refuses a reset, with nothing written
    tear_late(juno)
    lock = wb_mod.lock_file(juno)
    lock.write_bytes(b"")
    damaged = juno.read_bytes()
    said = refused(lambda: make_demo.reset_all(pristine, demo))
    check("499 (replaced): a workbook open in Excel still refuses Reset demo, nothing put back",
          said == i18n_line(juno) and juno.read_bytes() == damaged, said)
    lock.unlink()

    # shipping a demo again: the build is stood in for, so the check asks only whether the guard lets it through
    class Built(Exception):
        pass

    def built(*_a, **_k):
        raise Built()

    ta_juno = demo / "ta" / "Juno" / f"Juno{make_demo.EN_ES}"
    # the live participants' workbooks, never the pristine copies the ships read from (review 5)
    lipa_one = demo / "lipa" / "Arlo" / f"Arlo{make_demo.EN_ES}"
    rta_one = demo / "rta" / "Dev" / f"Dev{make_demo.EN_ES}"
    for one in (rowan, ta_juno, lipa_one, rta_one):
        worked_in(one)
        tear_late(one)
    swapped = [(make_demo, "build_all"), (make_demo, "build_written"), (make_demo, "build_ta_all"),
               (make_demo_lipa, "build_all"), (make_demo_rta, "build_all")]
    kept = [getattr(m, n) for m, n in swapped]
    try:
        for m, n in swapped:
            setattr(m, n, built)
        for label, book, fn in (("the IPA demo", juno, lambda: make_demo.ship_all(force=True, demo=demo, verbose=False)),
                                ("one written case", rowan, lambda: make_demo.ship_written("Rowan", force=True, demo=demo,
                                                                                          verbose=False)),
                                ("the thematic analysis demo", ta_juno, lambda: make_demo.ship_ta(force=True, demo=demo,
                                                                                                 verbose=False)),
                                ("the longitudinal demo", lipa_one, lambda: make_demo_lipa.ship_lipa(force=True, demo=demo,
                                                                                                    verbose=False)),
                                ("the reflexive demo", rta_one, lambda: make_demo_rta.ship_rta(force=True, demo=demo,
                                                                                              verbose=False))):
            guarded = refused(lambda: wb_mod.guard_lock(book))
            said = refused(fn)
            check(f"499 (replaced): shipping {label} again over a damaged workbook is not refused by it",
                  guarded and said.startswith("Built"), f"{guarded} / {said}")
    finally:
        for (m, n), f in zip(swapped, kept):
            setattr(m, n, f)


def i18n_line(book: Path) -> str:
    """The line a workbook open in Excel is refused with."""
    import i18n
    return i18n.t("server.open_excel_close_excel_first_2", name=book.name)
