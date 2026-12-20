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
from .support import check, skip


def slug(phrase: str) -> str:
    """A phrase as a file or folder name that is the same on every system: words and digits joined by hyphens, never a
    trailing space or dot, which Windows drops from a name (idg-o2pn)."""
    import re
    return re.sub(r"[^A-Za-z0-9]+", "-", phrase).strip("-") or "x"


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
                        ("transcript_export", {"case": "Rowan", "out": str(base / f"mcp-{slug(what)}.pdf")}),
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
    outdir = base / f"trail-out-{slug(what)}"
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
    torn_nits(scratch)
    torn_nits_trajectories(scratch)
    reopened_on_trajectories(scratch)
    # every folder and file this area made has a name that is the same on Windows, which drops a trailing space or dot
    # (idg-o2pn)
    odd = [str(p.relative_to(scratch)) for d in scratch.glob("*499*") for p in [d, *d.rglob("*")]
           if p.name != p.name.rstrip(" .")]
    check("499: no folder or file the area made has a name ending in a space or a dot", not odd, str(odd[:4]))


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

        from errors import refusal
        answer = {}
        try:
            routes.api_trajectories(dict(body))
        except WorkbookError as exc:
            answer = refusal(exc)
        check(f"499 ({damage}): Trajectories is refused with the recovery line and damage code, never the board with the ticked passage shown as not chosen",
              answer == {"error": line, "code": "workbook_damaged"}, str(answer))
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
    import time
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
        project_search = {"scope": "project", "path": rel, "q": "dog"}
        partial = server_mod.api_search(project_search)
        warnings = partial.get("warnings", [])
        check("499: a project search retains other participants' hits and marks the unreadable workbook",
              partial.get("counts", {}).get("passage", 0) > 0
              and len(warnings) == 1 and warnings[0]["case"] == "Rowan"
              and warnings[0]["code"] == "workbook_unreadable" and "Search incomplete" in warnings[0]["message"], str(warnings))
        filtered = server_mod.api_search(dict(project_search, kinds=["pet"]))
        check("499: a search narrowed to PETs does not warn about workbook hits", not filtered.get("warnings"), "")
        nothing = server_mod.api_search(dict(project_search, q="unmatched-search-fixture-499"))
        check("499: no matching hits does not conceal an unreadable workbook",
              nothing["total"] == 0 and len(nothing.get("warnings", [])) == 1, str(nothing.get("warnings")))
        affected = routes.search_distil(root)
        other = dict(affected, id="other-fixture", name="Other fixture", cases=[], gets_file=None, project={})
        key = f"distil:{affected['id']}"
        everything = app_search.search_all("dog", distil=[affected, other])
        check("499: Everything names the affected project in its warning",
              everything["total"] > 0 and [w.get("project_key") for w in everything.get("warnings", [])] == [key],
              str(everything.get("warnings")))
        only_other = app_search.search_all("dog", projects=["distil:other-fixture"], distil=[affected, other])
        check("499: Everything filtered to another project has no warning from the unreadable workbook",
              not only_other.get("warnings"), str(only_other.get("warnings")))
        code, partial, err = run("search", "dog")
        check("499: the CLI exposes the incomplete result while succeeding",
              code == 0 and partial.get("warnings", [{}])[0].get("case") == "Rowan", str(partial.get("warnings")))
        got = mcp.call(mcp.by_name["search"], {"words": "dog"})
        check("499: MCP retains the structured incomplete-search warning",
              not got.get("isError") and (got.get("structuredContent") or {}).get("warnings", [{}])[0].get("case") == "Rowan",
              str(got.get("structuredContent", {}).get("warnings")))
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
            # and through the page's search and the reader every screen opens with, the wait cut short for the check
            wait_was, locks.WAIT = locks.WAIT, 0.3
            try:
                tick = time.monotonic()
                try:
                    wb_mod.refuse_unreadable(book)
                    busy = ""
                except WorkbookError as exc:
                    busy = f"{getattr(exc, 'code', '')}: {exc}"
                check("499: an unreadable workbook waits for an in-flight save before refusing",
                      time.monotonic() - tick >= locks.WAIT, busy)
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

        # idg-b8s4: preserve the exact readable-only bytes before a destructive save.
        from unittest.mock import patch

        readable = book.read_bytes()
        seen = []

        def cut(path, data, wait=2.0, guard=None, *, before_write=None, full=False):
            before_write(Path(path).read_bytes())
            seen.extend(wb_mod.recovery_files(path))
            Path(path).write_bytes(data[:len(data) // 3])
            raise KeyboardInterrupt()

        with patch.object(wb_mod.locks, "write_over", cut), wb_mod.case_held(book):
            try:
                wb_mod.write_protected(book, old)
            except KeyboardInterrupt:
                pass
        copy = wb_mod.recovery_copy(book)
        check("499 (fallback): exact readable-only old bytes are preserved before the write",
              copy is not None and seen == [copy] and copy.read_bytes() == readable
              and hashlib.sha256(readable).hexdigest() in copy.name, str(copy))
        line = str(wb_mod.recovery_error(book))
        check("499 (fallback): interrupted save offers the readable-only copy with its limitation",
              copy is not None and copy.name in line and "has damage" in line and wb_mod.damaged_line(book) == line, line)
        code, out, err = run("statements", "Rowan")
        check("499 (fallback): the torn workbook still refuses readers", code != 0 and (out.get("error", "") or err) == line, line)

        book.write_bytes(readable)
        check("499 (fallback): the identically restored workbook is readable without removing the copy",
              wb_mod.damaged_line(book) is None and wb_mod.whole(book).getvalue() == readable, "")
        wb_mod.refuse_unreadable(book)
        code, out, err = run("statements", "Rowan")
        check("499 (fallback): the normal reader opens the restored workbook", code == 0, err)

        whole_copy = copy.with_name(f"{book.stem}.previous-{hashlib.sha256(old).hexdigest()}.bak")
        whole_copy.write_bytes(old)
        check("499 (fallback): a whole copy takes priority and prevents the readable-only exception",
              wb_mod.recovery_copy(book) == whole_copy and wb_mod.damaged_line(book) is not None, "")
        whole_copy.unlink()

        # Change a byte elsewhere without damaging the contents normally read.
        # Extend the ZIP's trailing bytes, which are outside the members readers open.
        different = readable + b"other"
        book.write_bytes(different)
        check("499 (fallback): a mismatching readable-only workbook is still refused",
              wb_mod.reads_whole(different) and wb_mod.damaged_line(book) is not None, "")
        copy.write_bytes(different)
        book.write_bytes(readable)
        check("499 (fallback): an altered fallback is neither offered nor accepted",
              wb_mod.recovery_copy(book) is None and wb_mod.damaged_line(book) is not None, "")
        copy.write_bytes(readable)
        with wb_mod.case_held(book):
            wb_mod.write_protected(book, old)
        check("499 (fallback): retry of the exact previous bytes finishes and removes the copy",
              book.read_bytes() == old and not wb_mod.recovery_files(book), "")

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


def add_member(book: Path, name: str, data: bytes) -> None:
    """A stored member `name` added to the workbook, as Excel writes a calculation chain or a picture, every other member
    as it was."""
    import io
    import zipfile
    old = book.read_bytes()
    out = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(old)) as src, zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as dst:
        for info in src.infolist():
            dst.writestr(info, src.read(info.filename))
        dst.writestr(zipfile.ZipInfo(name), data, compress_type=zipfile.ZIP_STORED)
    book.write_bytes(out.getvalue())


def torn_nits(scratch: Path):
    """The nits of tornfollow's reviews 4 and 5 (tornnits, 19 December 2026, idg-rvqn, idg-xs6e): a bad CRC in a member no
    reader opens (the calculation chain, a picture) refuses nothing, a zip with no workbook in it is refused in the line and
    never openpyxl's KeyError, Home never gives the line for a save that began after the look at the lock, a send leaves a
    raw source in `Source/` alone, a reader waits for no save over a member nobody reads, and a busy workbook is the busy
    line on the readers of a participant's transcript, never a table with its passages gone."""
    import io
    import time
    import zipfile

    import cli
    import gets as gets_mod
    import gets_print
    import idiograph_routes as routes
    import openpyxl
    import server as server_mod
    import themes as themes_mod
    import workbook as wb_mod
    from errors import WorkbookError

    base = scratch / "torn-nits-499"
    shutil.rmtree(base, ignore_errors=True)
    root, config_file = make_project(base, server_mod)
    book = next((root / "Rowan").glob("*.xlsx"))
    rel = server_mod.rel_path(book)
    was = (server_mod.ROOT_OVERRIDE, server_mod.CONFIG_PATH)
    server_mod.ROOT_OVERRIDE, server_mod.CONFIG_PATH = str(root), config_file

    def run(*args):
        code, out, err = cli.run(["--config", str(config_file), "--root", str(root), "--json", *args])
        return code, (support.plain(json.loads(out)) if out.strip() else {}), err

    def row() -> dict:
        return next((r for r in routes.list_cases(root) if r["path"] == rel), {})

    def opened() -> str:
        try:
            routes.api_open({"path": rel})
            return ""
        except Exception as exc:  # noqa: BLE001
            return f"{type(exc).__name__}: {exc}" if not isinstance(exc, WorkbookError) else str(exc)

    try:
        old = book.read_bytes()
        # ── idg-rvqn: a calculation chain and a picture, each with a bad CRC, in a workbook openpyxl loads
        for name in ("xl/calcChain.xml", "xl/media/image1.png"):
            book.write_bytes(old)
            add_member(book, name, b"<calcChain>" + b"x" * 40 + b"</calcChain>")
            tear_member(book, name)
            with zipfile.ZipFile(io.BytesIO(book.read_bytes())) as z:
                bad = z.testzip()
            try:
                openpyxl.load_workbook(io.BytesIO(book.read_bytes())).close()
                loads = True
            except Exception:  # noqa: BLE001
                loads = False
            check(f"499 (nits): {name} fails its CRC, no copy beside it, and openpyxl still loads the workbook",
                  bad == name and loads and not wb_mod.recovery_files(book), str(bad))
            check(f"499 (nits): {name} is no member the readers open, so the workbook reads whole on Home",
                  wb_mod.reads_whole(book.read_bytes()) and wb_mod.damaged_line(book) is None and not row().get("recovery"),
                  str(row())[:200])
            for label, args in (("statements", ("statements", "Rowan")), ("search --case", ("search", "--case", "Rowan", "dog")),
                                ("turn show", ("turn", "show", "Rowan", support.DEMO_SHEET, "3"))):
                code, out, err = run(*args)
                check(f"499 (nits): with {name} damaged the command line's {label} reads the workbook",
                      code == 0 and "could not be read" not in json.dumps(out), f"{code} {(out.get('error', '') or err)[:200]}")
            said = opened()
            check(f"499 (nits): and the page opens it with {name} damaged", not said, said)
        book.write_bytes(old)

        # ── idg-xs6e nit 4: a zip with no workbook in it is not whole, the line and no KeyError
        stray = io.BytesIO()
        with zipfile.ZipFile(stray, "w") as z:
            z.writestr("notes.txt", "not a workbook")
        book.write_bytes(stray.getvalue())
        line = str(wb_mod.recovery_error(book))
        check("499 (nits): a zip with no xl/workbook.xml does not read whole", not wb_mod.reads_whole(book.read_bytes()), "")
        code, out, err = run("statements", "Rowan")
        said = out.get("error", "") or err
        check("499 (nits): and a case's own workbook that is one is refused in the line, never openpyxl's KeyError",
              code != 0 and said == line and not raw(said) and "keyerror" not in said.lower(), f"{code} {said[:200]}")
        said = opened()
        check("499 (nits): and so is the page's open", said == line, said)
        book.write_bytes(old)

        # ── idg-9el4: the every-member check must also require the workbook part when a recovery copy exists
        copy = wb_mod.protect(book, old)
        check("499 (nits): a healthy workbook with a stale copy still opens", copy is not None and not opened(), "")
        missing = io.BytesIO()
        with zipfile.ZipFile(io.BytesIO(old)) as src, zipfile.ZipFile(missing, "w") as dst:
            for info in src.infolist():
                if info.filename != "xl/workbook.xml":
                    dst.writestr(info, src.read(info.filename))
        book.write_bytes(missing.getvalue())
        before = snapshot(root)
        line = str(wb_mod.recovery_error(book))
        check("499 (nits): a zip with no workbook part is not whole even with a recovery copy beside it",
              not wb_mod.whole_bytes(book.read_bytes()) and wb_mod.recovery_copy(book) == copy, line)
        check("499 (nits): Home identifies the damaged workbook by its recovery line",
              copy is not None and copy.name in line and row().get("recovery") == line, str(row())[:200])
        said = opened()
        check("499 (nits): the page refuses the workbook without its part, naming the valid copy", said == line, said)
        code, out, err = run("statements", "Rowan")
        said = out.get("error", "") or err
        check("499 (nits): the command line gives the same recovery line", code != 0 and said == line, said)
        check("499 (nits): neither reader changes the damaged workbook or the recovery copy", snapshot(root) == before, "")
        book.write_bytes(old)
        wb_mod.clear_recovery(book)

        # ── idg-9el4: a workbook part named in [Content_Types].xml can stand outside xl/
        alternate = "books/main.xml"
        alternate_rels = "books/_rels/main.xml.rels"
        small = openpyxl.Workbook()
        small.active["A1"] = "Noncanonical workbook"
        canonical = io.BytesIO()
        small.save(canonical)
        small.close()
        with zipfile.ZipFile(canonical) as src:
            entries = {name: src.read(name) for name in src.namelist()}
        entries[alternate] = entries.pop("xl/workbook.xml")
        entries[alternate_rels] = (entries.pop("xl/_rels/workbook.xml.rels")
                                  .replace(b'Target="styles.xml"', b'Target="/xl/styles.xml"')
                                  .replace(b'Target="theme/', b'Target="/xl/theme/'))
        entries["_rels/.rels"] = entries["_rels/.rels"].replace(b"xl/workbook.xml", alternate.encode())
        manifest = "[Content_Types].xml"
        entries[manifest] = entries[manifest].replace(b"/xl/workbook.xml", ("/" + alternate).encode())

        def pack(entries):
            out = io.BytesIO()
            with zipfile.ZipFile(out, "w", zipfile.ZIP_STORED) as z:
                for name, data in entries.items():
                    z.writestr(name, data)
            return out.getvalue()

        moved = pack(entries)
        with io.BytesIO(moved) as stream:
            loaded = openpyxl.load_workbook(stream)
            check("499 (parts): openpyxl reads a workbook from the declared noncanonical location",
                  loaded.active["A1"].value == "Noncanonical workbook", "")
            loaded.close()
        check("499 (parts): the declared workbook part reads whole and is whole",
              wb_mod.reads_whole(moved) and wb_mod.is_whole(moved), "")
        alternate_book = base / "noncanonical.xlsx"
        for member in (alternate, alternate_rels, manifest):
            alternate_book.write_bytes(moved)
            tear_member(alternate_book, member)
            bad = alternate_book.read_bytes()
            check(f"499 (parts): a bad CRC in {member} fails both checks",
                  not wb_mod.reads_whole(bad) and not wb_mod.is_whole(bad), "")
        limit = wb_mod.MANIFEST_LIMIT
        try:
            wb_mod.MANIFEST_LIMIT = len(entries[manifest])
            check("499 (parts): a manifest of exactly the limit is accepted by both checks",
                  wb_mod.reads_whole(moved) and wb_mod.is_whole(moved), "")
            wb_mod.MANIFEST_LIMIT -= 1
            check("499 (parts): an oversized alternate manifest fails both checks",
                  not wb_mod.reads_whole(moved) and not wb_mod.is_whole(moved), "")
            check("499 (parts): the manifest limit leaves the canonical path unchanged",
                  wb_mod.reads_whole(canonical.getvalue()) and wb_mod.is_whole(canonical.getvalue()), "")
        finally:
            wb_mod.MANIFEST_LIMIT = limit
        for label, declaration in (("missing", None), ("malformed XML", b"<Types"),
                                   ("DOCTYPE", b'<!DOCTYPE Types [<!ENTITY unused "example">]>' + entries[manifest]),
                                   ("external DTD", b'<!DOCTYPE Types SYSTEM "external.dtd">' + entries[manifest]),
                                   ("unknown encoding", b'<?xml version="1.0" encoding="unknown"?>' + entries[manifest]),
                                   ("unsupported encoding", b'<?xml version="1.0" encoding="UTF-32"?>' + entries[manifest]),
                                   ("missing part name", entries[manifest].replace(
                                       b' PartName="/books/main.xml"', b'')),
                                   ("absent member", entries[manifest].replace(
                                       b"/books/main.xml", b"/absent.xml")),
                                   ("wrong type", entries[manifest].replace(
                                       b"spreadsheetml.sheet.main+xml", b"spreadsheetml.sheet.invalid+xml"))):
            broken = dict(entries)
            if declaration is None:
                del broken[manifest]
            else:
                broken[manifest] = declaration
            bad = pack(broken)
            check(f"499 (parts): {label} workbook declaration fails both checks",
                  not wb_mod.reads_whole(bad) and not wb_mod.is_whole(bad), "")

        # ── idg-rvqn nit 2: a save that begins between the look at the lock and the read is no damage for Home's row
        tear_late(book)
        check("499 (nits): a workbook damaged with no copy gives Home's row the line (the baseline)",
              wb_mod.damaged_line(book) == str(wb_mod.recovery_error(book)) and row().get("recovery"), str(row())[:200])
        looks = []
        held = wb_mod.another_writer
        wb_mod.another_writer = lambda lock: (looks.append(1), len(looks) > 1)[1]
        try:
            gave = wb_mod.damaged_line(book)
        finally:
            wb_mod.another_writer = held
        check("499 (nits): but a writer that took the lock after the first look gives no line", gave is None and len(looks) >= 2,
              f"{gave} {len(looks)}")
        book.write_bytes(old)

        # ── idg-xs6e nit 4: a reader waits for no save over a member nobody reads
        tear_member(book, "docProps/app.xml")
        wait = wb_mod.locks.WAIT
        wb_mod.locks.WAIT = 2.0
        wb_mod.another_writer = lambda lock: True
        began = time.monotonic()
        try:
            got = wb_mod.whole(book)
        except WorkbookError as exc:
            got = str(exc)
        finally:
            wb_mod.another_writer = held
            wb_mod.locks.WAIT = wait
        took = time.monotonic() - began
        check("499 (nits): a workbook another writer holds, whose only bad member no reader opens, is read at once, with no wait",
              isinstance(got, io.BytesIO) and took < 1.0, f"{took:.1f}s {got if isinstance(got, str) else ''}")
        book.write_bytes(old)

        # ── idg-xs6e nit 4: a busy workbook is the busy line on the readers that swallowed it
        def busy(*_a, **_k):
            raise WorkbookError("busy line", code="busy")

        def code_of(fn) -> str:
            try:
                fn()
            except WorkbookError as exc:
                return exc.code
            return ""

        kept = (themes_mod.transcript_turns, gets_mod.load, gets_print.turns, gets_print.wanted)
        themes_mod.transcript_turns = busy
        gets_print.turns = busy
        gets_print.wanted = lambda g, recs: {"Rowan": {"k"}}
        try:
            seen = {"book_turns": code_of(lambda: gets_mod.book_turns(book)("T1")),
                    "read_turns": code_of(lambda: gets_print.read_turns([{"id": "g"}], {}, {"Rowan": book}))}
            gets_mod.load = busy
            seen["lpet_passages"] = code_of(lambda: routes.lpet_passages(book, {}))
        finally:
            themes_mod.transcript_turns, gets_mod.load, gets_print.turns, gets_print.wanted = kept
        check("499 (nits): a busy workbook is the busy line on the LPETs table's turns and passages and the GETs trail's turns, "
              "never silently none", all(v == "busy" for v in seen.values()), str(seen))

        # ── idg-rvqn nit 5: a send leaves a raw source in Source/ alone, a stale copy by its stem beside the workbook or not
        source = book.parent / "Source"
        source.mkdir(exist_ok=True)
        raw_file = source / book.name
        raw_file.write_bytes(b"a raw source, not a zip")
        wb_mod.protect(book, old)
        check("499 (nits): a raw source by the workbook's stem in Source/ with a stale copy of the workbook beside it is a "
              "damaged workbook to `damaged_line`", bool(wb_mod.recovery_files(raw_file)) and wb_mod.damaged_line(raw_file) is not None,
              str(wb_mod.damaged_line(raw_file)))
        said = ""
        try:
            routes.refuse_torn_send(root, None)
        except WorkbookError as exc:
            said = str(exc)
        check("499 (nits): and a send of the project is not refused for it", not said, said)
        wb_mod.clear_recovery(book)
        shutil.rmtree(source, ignore_errors=True)
    finally:
        server_mod.ROOT_OVERRIDE, server_mod.CONFIG_PATH = was


def torn_nits_trajectories(scratch: Path):
    """Trajectories and the LPETs screen on a copy of the longitudinal demo's Arlo and Nell (tornnits, 19 December 2026,
    idg-y1tv): the reply of a change or an Undo never asks for a damaged workbook again, so a save of another process cut off
    after the write refuses nothing and the Undo step is kept, and the command line never says nothing was written; a domain
    of a healthy participant's LPETs is refused only when the participant it names is damaged, whichever way Nell's workbook
    is damaged; every other change still is, as the board is."""
    import zipfile
    from unittest.mock import patch
    import cli
    import gets as gets_mod
    import idiograph_routes as routes
    import server as server_mod
    import trajectories as traj_mod
    import workbook as wb_mod
    from errors import WorkbookError

    base = scratch / "torn-nits-traj-499"
    shutil.rmtree(base, ignore_errors=True)
    root = base / "Allotment"
    lipa = support.source("demo/lipa")
    held = json.loads((lipa / server_mod.PROJECT_FILE).read_text(encoding="utf-8"))
    held["agents"] = {"allowed": True, "at": "2026-12-19T09:00:00+00:00"}
    root.mkdir(parents=True)
    (root / server_mod.PROJECT_FILE).write_text(json.dumps(held), encoding="utf-8")
    books = {}
    for who in ("Arlo", "Nell"):
        (root / who / "Working").mkdir(parents=True)
        books[who] = root / who / f"{who} - EN & ES.xlsx"
        shutil.copy2(lipa / "pristine" / f"{who} - EN & ES.xlsx", books[who])
        for one in sorted((lipa / "pristine" / "Working").glob(f"{who} - EN & ES.*")):
            shutil.copy2(one, root / who / "Working" / one.name)
    shutil.copy2(lipa / "pristine" / "idiograph-lgets.json", root / "idiograph-lgets.json")
    config_file = base / "config.json"
    config_file.write_text(json.dumps({"projects": [{"root": str(root)}], "interviewer": "Adam", "corpus": "",
                                       "gravity_reference": "", "corpus_exclude": []}), encoding="utf-8")
    was = (server_mod.ROOT_OVERRIDE, server_mod.CONFIG_PATH, server_mod.STATE_MEMORY)
    server_mod.ROOT_OVERRIDE, server_mod.CONFIG_PATH, server_mod.STATE_MEMORY = str(root), config_file, {"recent": []}
    arlo, nell = books["Arlo"], books["Nell"]
    body = {"workbook": str(arlo)}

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

    def domain(who: str, text: str) -> dict:
        return {"op": "domain", "participant": who, "lpet": "G1", "domain": text}

    def lpets_file(who: str) -> bytes:
        with routes.lpets_scope(books[who]):
            return gets_mod.gets_path(books[who]).read_bytes()

    def note_of(who: str) -> str:
        return ((traj_mod.load(root) or {}).get("placed", {}).get(who) or {}).get("note") or ""

    try:
        # ── idg-y1tv 1: the reply asks no more, so a save cut off after the write refuses nothing
        state = {"after": False}
        asked, changed, stepped = wb_mod.damaged_line, traj_mod.change, traj_mod.step_back

        def damaged(path):
            return "Nell could not be read, so nothing was written." if state["after"] and Path(path).resolve() == nell.resolve() else asked(path)

        def after(fn):
            def wrapped(*a, **k):
                made = fn(*a, **k)
                state["after"] = True
                return made
            return wrapped

        wb_mod.damaged_line, traj_mod.change, traj_mod.step_back = damaged, after(changed), after(stepped)
        try:
            got, said = None, ""
            try:
                got = routes.api_trajectories_ops(dict(body, step=True, ops=[{"op": "note", "participant": "Arlo", "note": "Kept going"}]))
            except Exception as exc:  # noqa: BLE001
                said = f"{type(exc).__name__}: {exc}"
            check("499 (nits): a change whose reply meets a damaged workbook only after the write is answered, never refused after it",
                  got is not None and not said and got.get("changes"), said or str(got)[:200])
            check("499 (nits): and the change is written with its Undo step kept",
                  note_of("Arlo") == "Kept going" and ((got or {}).get("steps") or {}).get("undo"), str((got or {}).get("steps")))
            state["after"] = False
            got, said = None, ""
            try:
                got = routes.api_trajectories_undo(dict(body))
            except Exception as exc:  # noqa: BLE001
                said = f"{type(exc).__name__}: {exc}"
            check("499 (nits): an Undo whose reply meets it after the step is put back is answered, the step undone",
                  got is not None and not said and note_of("Arlo") != "Kept going", said or str(got)[:200])
            state["after"] = False
            opsfile = base / "note.json"
            opsfile.write_text(json.dumps([{"op": "note", "participant": "Arlo", "note": "Second"}]), encoding="utf-8")
            code, out, err = run("trajectories", "apply", "--ops", str(opsfile), "--note", "A note")
            check("499 (nits): the command line's trajectories apply says it saved, never that nothing was written, when it did",
                  code == 0 and note_of("Arlo") == "Second" and "nothing was written" not in (json.dumps(out) + err).lower(),
                  f"{code} {json.dumps(out)[:200]} {err[:200]}")
        finally:
            wb_mod.damaged_line, traj_mod.change, traj_mod.step_back = asked, changed, stepped

        # idg-9el4 nit 2: save a transcript passage before another participant's workbook becomes unreadable.
        turns = routes.api_trajectories_turns(dict(body, participant="Nell", timepoint="T1"))["turns"]
        passage = {"op": "quote", "participant": "Nell", "lpet": "G1", "timepoint": "T1",
                   "passage": {"interview": "T1", "turn": turns[0]["turn"]}}
        saved = routes.api_trajectories_ops(dict(body, ops=[passage]))
        def card(answer, who="Nell"):
            return next(c for c in answer["participants"] if c["case"] == who)
        def quote(answer):
            return next(r for r in card(answer)["rows"] if r["id"] == "G1")["cells"]["T1"]["quote"]
        kept = quote(saved)
        check("499 (nits): Nell's saved quote really comes from the transcript",
              kept["source"] == "transcript" and bool(kept["text"]), str(kept))

        # A busy transcript refuses a normal read and a named edit of Nell, while a reply to Arlo's change
        # or Undo remains successful and describes Nell's rows as temporarily unavailable.
        reader = routes.themes_mod.transcript_turns
        def busy_nell(path, *a, **k):
            if Path(path).resolve() == nell.resolve():
                raise WorkbookError("busy line", code="busy")
            return reader(path, *a, **k)
        before_nell = lpets_file("Nell")
        routes.themes_mod.transcript_turns = busy_nell
        try:
            said = refused(lambda: routes.api_trajectories(body))
            check("499 (nits): normal Trajectories read reports the busy transcript", said == "busy line", said)
            said = refused(lambda: routes.api_trajectories_ops(dict(body, ops=[domain("Nell", "No busy")])))
            check("499 (nits): a named edit on the busy transcript does not save", said == "busy line"
                  and lpets_file("Nell") == before_nell, said)
            got = routes.api_trajectories_ops(dict(body, step=True, ops=[domain("Arlo", "While busy")]))
            check("499 (nits): a busy participant is unavailable after another's edit and Undo is kept",
                  "temporarily unavailable" in card(got).get("unavailable", "") and not card(got)["rows"]
                  and got["steps"]["undo"] and lpets_file("Nell") == before_nell, str(card(got))[:200])
            got = routes.api_trajectories_undo(dict(body))
            check("499 (nits): Undo also replies while the other participant is busy",
                  "temporarily unavailable" in card(got).get("unavailable", "") and got["steps"]["redo"],
                  str(card(got))[:200])
        finally:
            routes.themes_mod.transcript_turns = reader
        check("499 (nits): Nell's saved passage returns when the busy transcript can be read again",
              quote(routes.api_trajectories(body)) == kept, "")

        # The lazy worksheet reader can also fail after opening a workbook (for example a partly written ZIP).
        def cut_off(path, *a, **k):
            if Path(path).resolve() == nell.resolve():
                raise zipfile.BadZipFile("cut off while reading")
            return reader(path, *a, **k)
        routes.themes_mod.transcript_turns = cut_off
        try:
            got = routes.api_trajectories_ops(dict(body, step=True, ops=[domain("Arlo", "While cut off")]))
            check("499 (nits): a late transcript parsing error cannot refuse another participant's saved edit or lose Undo",
                  bool(card(got).get("unavailable")) and not card(got)["rows"] and got["steps"]["undo"],
                  str(card(got))[:200])
        finally:
            routes.themes_mod.transcript_turns = reader

        # A workbook disappearing or becoming inaccessible between discovery and the transcript read has no stat.
        # Simulate that race at stat itself, keeping the earlier participant discovery and damage check real.
        stat = Path.stat
        for error in (FileNotFoundError, PermissionError):
            def unavailable_stat(path, *a, **k):
                if path == nell:
                    raise error("transcript unavailable")
                return stat(path, *a, **k)

            def unavailable_nell(path, *a, **k):
                with patch.object(Path, "stat", unavailable_stat):
                    return reader(path, *a, **k)

            routes.themes_mod.transcript_turns = unavailable_nell
            try:
                check(f"499 ({error.__name__}): legacy transcript callers still get no turns", routes.themes_mod.transcript_turns(nell) == [], "")
                said = refused(lambda: routes.traj_turns(nell)("T1"))
                check(f"499 ({error.__name__}): strict transcript reading refuses an unavailable file",
                      said == routes.i18n.t("server.idiograph_could_read", name=nell.name), said)
                got = routes.api_trajectories_ops(dict(body, step=True, ops=[domain("Arlo", error.__name__)]))
                check(f"499 ({error.__name__}): an unrelated change marks the transcript unavailable and keeps Undo",
                      bool(card(got).get("unavailable")) and not card(got)["rows"] and got["steps"]["undo"]
                      and lpets_file("Nell") == before_nell, str(card(got))[:200])
            finally:
                routes.themes_mod.transcript_turns = reader
            check(f"499 ({error.__name__}): the saved quote returns unchanged when the stat succeeds again",
                  quote(routes.api_trajectories(body)) == kept, "")

        # ── idg-y1tv 2: Nell's workbook damaged, Arlo's own edits go through and Nell's are refused, with the line
        old = nell.read_bytes()
        for damage in ("late", "torn"):
            nell.write_bytes(old)
            wb_mod.clear_recovery(nell)
            if damage == "torn":
                wb_mod.protect(nell, old)
                nell.write_bytes(old[:len(old) // 3])
            else:
                tear_late(nell)
            line = str(wb_mod.recovery_error(nell))
            check(f"499 (nits, {damage}): Nell's workbook is damaged", not wb_mod.is_whole(nell.read_bytes()) and bool(line), line)
            before = lpets_file("Nell")
            for label, dry in (("a dry run", True), ("a change", False)):
                said = refused(lambda: routes.api_trajectories_ops(dict(body, dry_run=dry, ops=[domain("Arlo", f"Practical {damage}")])))
                check(f"499 (nits, {damage}): {label} of Arlo's LPET domain is not refused for Nell's workbook", not said, said)
            check(f"499 (nits, {damage}): and the domain is written on Arlo's LPETs alone",
                  f"Practical {damage}".encode() in lpets_file("Arlo") and lpets_file("Nell") == before, "")
            said = refused(lambda: routes.api_trajectories_ops(dict(body, ops=[domain("Nell", "No")])))
            check(f"499 (nits, {damage}): Nell's own domain is refused with their line, nothing written",
                  said == line and lpets_file("Nell") == before, said)
            said = refused(lambda: routes.api_trajectories_ops(dict(body, ops=[domain("Arlo", "Mixed"), domain("Nell", "Mixed")])))
            check(f"499 (nits, {damage}): a change naming Nell with Arlo is refused whole, with nothing of Arlo's written",
                  said == line and b"Mixed" not in lpets_file("Arlo"), said)
            for label, ops in (("a note on a participant", [{"op": "note", "participant": "Arlo", "note": "Again"}]),
                               ("a change that names no participant", [{"op": "note_board", "note": "Whole"}]),
                               ("states from notes for every participant", [{"op": "states_from_notes"}])):
                said = refused(lambda: routes.api_trajectories_ops(dict(body, ops=ops)))
                check(f"499 (nits, {damage}): {label} is still refused with the line, as the board is", said == line, said)
            for who, text in (("Arlo", "ByAgentA"), ("Nell", "ByAgentN")):
                opsfile = base / f"domain-{who}-{damage}.json"
                opsfile.write_text(json.dumps([domain(who, text)]), encoding="utf-8")
                code, out, err = run("trajectories", "apply", "--ops", str(opsfile), "--note", "A domain")
                said = out.get("error", "") or err
                if who == "Nell":
                    check(f"499 (nits, {damage}): the command line's trajectories apply of Nell's domain is refused with the line, "
                          "nothing written", code != 0 and line in said and "nothing was written" in said.lower()
                          and text.encode() not in lpets_file(who), f"{code} {said[:200]}")
                else:
                    check(f"499 (nits, {damage}): the command line's trajectories apply of Arlo's domain goes through, as the screen's does",
                          code == 0 and text.encode() in lpets_file(who), f"{code} {said[:200]}")
                    check(f"499 (nits, {damage}): the command line marks Nell unavailable, without reporting her passage lost",
                          code == 0 and bool(card(out).get("unavailable")) and not card(out)["rows"]
                          and "nothing was written" not in json.dumps(out).lower() and lpets_file("Nell") == before,
                          str(card(out))[:200])
        nell.write_bytes(old)
        wb_mod.clear_recovery(nell)

        check("499 (nits): Nell's saved quote reappears unchanged after the workbook is restored",
              quote(routes.api_trajectories(body)) == kept, "")

        # idg-9el4: Undo and Redo ask only for the participants named in an LPET-only change.
        before_arlo = lpets_file("Arlo")
        before_nell = lpets_file("Nell")
        routes.api_trajectories_ops(dict(body, step=True, ops=[domain("Arlo", "Undo Arlo")]))
        after_arlo = lpets_file("Arlo")
        wb_mod.protect(nell, old)
        nell.write_bytes(old[:len(old) // 3])
        line = str(wb_mod.recovery_error(nell))
        said = refused(lambda: routes.api_trajectories_undo(dict(body)))
        check("499 (undo files): unrelated damaged Nell does not refuse Undo of Arlo's LPETs",
              not said and lpets_file("Arlo") == before_arlo and lpets_file("Nell") == before_nell
              and traj_mod.steps_state(root) == {"undo": False, "redo": True}, said)
        # Even on the uncorrected server, exercise Redo on a real step, independently of the Undo refusal.
        if not traj_mod.steps_state(root)["redo"]:
            nell.write_bytes(old)
            wb_mod.clear_recovery(nell)
            routes.api_trajectories_undo(dict(body))
            wb_mod.protect(nell, old)
            nell.write_bytes(old[:len(old) // 3])
        said = refused(lambda: routes.api_trajectories_undo(dict(body, redo=True)))
        check("499 (undo files): unrelated damaged Nell does not refuse Redo of Arlo's LPETs",
              not said and lpets_file("Arlo") == after_arlo and lpets_file("Nell") == before_nell
              and traj_mod.steps_state(root) == {"undo": True, "redo": False}, said)
        nell.write_bytes(old)
        wb_mod.clear_recovery(nell)
        routes.api_trajectories_ops(dict(body, step=True, ops=[domain("Nell", "Undo Nell")]))
        after_nell = lpets_file("Nell")
        wb_mod.protect(nell, old)
        nell.write_bytes(old[:len(old) // 3])
        said = refused(lambda: routes.api_trajectories_undo(dict(body)))
        check("499 (undo files): damaged affected Nell refuses Undo, keeps step and file",
              said == line and lpets_file("Nell") == after_nell and traj_mod.steps_state(root)["undo"], said)
        nell.write_bytes(old)
        wb_mod.clear_recovery(nell)
        routes.api_trajectories_undo(dict(body))
        wb_mod.protect(nell, old)
        nell.write_bytes(old[:len(old) // 3])
        said = refused(lambda: routes.api_trajectories_undo(dict(body, redo=True)))
        check("499 (undo files): damaged affected Nell refuses Redo, keeps step and file",
              said == line and lpets_file("Nell") == before_nell and traj_mod.steps_state(root)["redo"], said)
        nell.write_bytes(old)
        wb_mod.clear_recovery(nell)
        routes.api_trajectories_ops(dict(body, step=True, ops=[domain("Arlo", "Mixed step"),
            {"op": "note", "participant": "Arlo", "note": "Mixed step"}]))
        mixed = lpets_file("Arlo")
        wb_mod.protect(nell, old)
        nell.write_bytes(old[:len(old) // 3])
        said = refused(lambda: routes.api_trajectories_undo(dict(body)))
        check("499 (undo files): mixed board and LPETs step still refuses on unrelated damaged workbook",
              said == line and lpets_file("Arlo") == mixed and note_of("Arlo") == "Mixed step"
              and traj_mod.steps_state(root)["undo"], said)
        nell.write_bytes(old)
        wb_mod.clear_recovery(nell)
    finally:
        server_mod.ROOT_OVERRIDE, server_mod.CONFIG_PATH, server_mod.STATE_MEMORY = was


def reopened_on_trajectories(scratch: Path):
    """The app reopened on Trajectories while a participant's workbook is damaged goes Home and says the line the server
    refused with, the line Home's row gives, where it went Home and said nothing (tornnits, idg-y1tv). The page's own
    `trajOpen`, run in node with the shell's pieces stood in for."""
    import shutil as sh
    import subprocess

    node = sh.which("node")
    if not node:
        skip("499 (nits): reopening on Trajectories with a damaged workbook says the line", "no node on this machine")
        return
    js = support.text("apps/idiograph/static/trajectories.js")
    at = js.index("async function trajOpen(")
    fn = js[at:js.index("\n}\n", at) + 3]
    script = scratch / "traj-reopen-499.js"
    script.write_text(r"""
const els = { traj: { hidden: true } };
const $ = (id) => els[id];
const TJ = { ask: 0, left: null };
const RESTART_LINE = 'Restart Idiograph.';
let said = [], calls = [], failure = null;
function say(message) { said.push(['say', message]); }
function refusedAs(err, code) { return !!err && err.code === code; }
function needsRestart(err) { return refusedAs(err, 'no_endpoint'); }
async function api() { if (failure) throw failure; return { columns: [] }; }
function trajSideStored() { return false; }
function trajGuideStored() { return false; }
function trajLoad() { calls.push('loaded'); }
""" + fn + r"""
(async () => {
  const out = {};
  const home = () => said.push(['home']);
  for (const [kind, words, code] of [
    ['damaged', 'Nell could not be read, so nothing was written.', 'workbook_damaged'],
    ['moved', 'Project folder no longer found.', ''],
    ['single', 'Trajectories come with two or more timepoints.', ''],
    ['restart', 'No such endpoint.', 'no_endpoint'],
  ]) {
    failure = Object.assign(new Error(words), { code });
    said = [];
    const restored = await trajOpen('Allotment/Arlo/Arlo.xlsx', { back: home, to: 'cases', gone: home });
    const restoreSaid = said.slice();
    said = [];
    const plain = await trajOpen('Allotment/Arlo/Arlo.xlsx', { back: home, to: 'cases' });
    out[kind] = { restored, restoreSaid, plain, plainSaid: said.slice() };
  }
  console.log(JSON.stringify(out));
})();
""", encoding="utf-8")
    ran = subprocess.run([node, str(script)], capture_output=True, text=True, encoding="utf-8", timeout=60)
    out = support.plain(json.loads(ran.stdout)) if ran.returncode == 0 and ran.stdout.strip() else {}
    line = "Nell could not be read, so nothing was written."
    for kind, words, notice in (
        ("damaged", line, True), ("moved", "Project folder no longer found.", False),
        ("single", "Trajectories come with two or more timepoints.", False),
        ("restart", "Restart Idiograph.", True),
    ):
        got = out.get(kind, {})
        expected = [["home"], ["say", words]] if notice else [["home"]]
        check(f"499 (nits): restoring Trajectories ({kind}) goes Home with the appropriate notice",
              got.get("restored") is False and got.get("restoreSaid") == expected, (ran.stderr or str(got))[:400])
        check(f"499 (nits): explicit Trajectories open ({kind}) shows the line and goes nowhere",
              got.get("plain") is False and got.get("plainSaid") == [["say", words]], (ran.stderr or str(got))[:400])
