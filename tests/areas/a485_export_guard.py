"""Area 485. An agent's export never destroys a file it replaces (exportguard, 16 December 2026, idg-ab5): with replace, the
file already there, outside the project or in it, goes to the Trash first and only then is the new file put in its place;
a Trash that refuses leaves the old file untouched and the export refused; the replace is a line in the project's record
of agents' changes naming the path and where the old file went; a dry run names the file it would replace and writes,
moves and records nothing; a new file anywhere is written with no move to the Trash. The same holds for the statements CSV
and the PET draft, which write over their own earlier files by name, from the agents' commands and the screen's routes
(filesafe, idg-64p3). On a copy of the demo, a scratch
Trash and a scratch home, through the command line and MCP, and through the PDF and canvas writers directly."""
from __future__ import annotations

import hashlib
import json
import os
import shutil
from datetime import datetime
from pathlib import Path

from . import support
from .a465_archive import make_project
from .support import check


def snapshot(*folders: Path) -> dict:
    """Every file under the folders by its contents, so a run that changes nothing is seen to."""
    out = {}
    for base in folders:
        for p in sorted(Path(base).rglob("*")):
            if p.is_file():
                out[str(p)] = hashlib.sha256(p.read_bytes()).hexdigest()
    return out


def test_export_guard(scratch: Path):
    print("\n485. An agent's export over a file already there: the old file to the Trash first, refused when the Trash "
          "refuses, a line in the record of agents' changes, a dry run that moves nothing (exportguard, idg-ab5)")
    import agent_changes
    import agent_log
    import canvas_out
    import cli
    import mcp_server
    import print_pdf
    import server as server_mod
    import trash

    base = (scratch / "export-guard-485")
    shutil.rmtree(base, ignore_errors=True)
    root, cfg = make_project(base, server_mod)
    outside = base / "Thesis"
    outside.mkdir()
    bin_dir = base / ".Trash"
    bin_dir.mkdir()
    store = base / "agent-log.json"

    def stand_in(path):
        """the system's Trash stood in for: the file renamed into the suite's own bin, its place noted as the Finder's
        resultingItemURL notes it"""
        target = bin_dir / Path(path).name
        n = 1
        while target.exists():
            n += 1
            target = bin_dir / f"{Path(path).name}.{n}"
        os.rename(path, target)
        trash.LAST_PATH = str(target)
        return trash.where()

    def refuses(path):
        raise OSError("the system said no")

    kept = (agent_changes.ALL_OPS, os.environ.get(agent_log.PLACE), trash.TRASH)
    agent_changes.ALL_OPS = None
    os.environ[agent_log.PLACE] = str(store)
    trash.TRASH = stand_in

    def run(*args):
        code, out, err = cli.run(["--config", str(cfg), "--root", str(root), "--json", *args])
        return code, (support.plain(json.loads(out)) if out.strip() else {}), err + (out if code else "")

    def export(target, *more):
        return run("transcript", "export", "Rowan", "--word", "--out", str(target), *more)

    def record() -> list:
        return agent_changes.read(root)

    def binned() -> list:
        return sorted(p.name for p in bin_dir.iterdir())

    try:
        # a new file anywhere: written, nothing to the Trash, no line (it changed nothing the project holds)
        new = outside / "Chapter3.docx"
        code, out, err = export(new)
        check("485: an export to a new file in a folder outside the project is written as ever, with no move to the Trash",
              code == 0 and new.read_bytes()[:2] == b"PK" and binned() == [] and not out.get("replaced")
              and "trashed" not in out, err + json.dumps(out)[:300])
        new_in = root / "Chapter3 inside.docx"
        code, out, err = export(new_in, "--replace")
        check("485: --replace over a name nothing holds is a new file too, in the project or outside it, no move to the Trash",
              code == 0 and new_in.read_bytes()[:2] == b"PK" and binned() == [] and not out.get("replaced"), err)
        check("485: a new file leaves no line in the record", record() == [], str(record())[:300])
        new_in.unlink()

        # replace over a file outside the project
        old = outside / "Chapter4.docx"
        old.write_bytes(b"THE RESEARCHER'S OWN CHAPTER FOUR")
        code, out, err = export(old, "--replace")
        moved = [bin_dir / n for n in binned()]
        check("485: --replace over a file outside the project puts the old file in the Trash with its contents whole and "
              "writes the new one in its place",
              code == 0 and len(moved) == 1 and moved[0].read_bytes() == b"THE RESEARCHER'S OWN CHAPTER FOUR"
              and old.read_bytes()[:2] == b"PK" and out.get("replaced") is True, err + json.dumps(out)[:300])
        check("485: the answer says where the old file went, and its line says the old file went to the Trash",
              out.get("trashed", {}).get("where") == trash.where() and out["trashed"]["at"] == str(moved[0])
              and "went to the" in out.get("said", ""), json.dumps(out)[:400])
        lines = record()
        line = lines[-1] if lines else {}
        check("485: the replace is a line in the record of agents' changes naming the path and where the old file went",
              len(lines) == 1 and line.get("op") == "transcript export" and line.get("replaced")
              and line["replaced"][0]["path"] == str(old.resolve()) and line["replaced"][0]["kept_at"] == str(moved[0])
              and str(old.resolve()) in line.get("what_changed", "") and line.get("files") == 0, json.dumps(lines)[:500])
        listed = agent_changes.listing(root)["changes"]
        check("485: By an agent's list, the record read as the app and agents read it, carries that line",
              any(e.get("replaced") for e in listed), "")

        # the line's own undo is not a success with nothing put back: a Trash case, said so
        check("485: the line of a replace with no file of the project is marked a Trash case, with no command that does nothing",
              line["undo_with"].get("trash") is True and not line["undo_with"].get("command"), json.dumps(line)[:300])
        code, out, err = run("agents", "undo-run", "r1")
        said = err + json.dumps(out)
        check("485: agents undo-run on it is refused, saying the old file is in the Bin and to take it out, and marks nothing undone",
              code != 0 and "Take it out of the" in said and trash.where() in said
              and not agent_changes.load_run(root, "r1").get("undone"), said[:400])
        code, out, err = run("agents", "undo-change", "c1")
        said = err + json.dumps(out)
        check("485: agents undo-change on it is refused the same way, never 'undone already' afterwards",
              code != 0 and "Take it out of the" in said
              and "undone already" not in run("agents", "undo-change", "c1")[2] + json.dumps(run("agents", "undo-change", "c1")[1]),
              said[:400])

        # replace over a file inside the project
        mine = root / "Rowan" / "Chapter 4 draft.docx"
        mine.write_bytes(b"INSIDE THE PROJECT")
        code, out, err = export(mine, "--replace")
        inside = [bin_dir / n for n in binned() if (bin_dir / n).read_bytes() == b"INSIDE THE PROJECT"]
        check("485: the same inside the project: the old file to the Trash, the new one in its place, a second line",
              code == 0 and len(inside) == 1 and mine.read_bytes()[:2] == b"PK" and len(record()) == 2
              and record()[-1]["replaced"][0]["path"] == "Rowan/Chapter 4 draft.docx", err + json.dumps(out)[:300])

        # a Trash that refuses
        old.write_bytes(b"STILL MINE")
        before_record = record()
        before_bin = binned()
        before = snapshot(outside, root)
        trash.TRASH = refuses
        code, out, err = export(old, "--replace")
        check("485: a Trash that refuses leaves the old file untouched, no new file in its place and no half file beside it",
              code != 0 and old.read_bytes() == b"STILL MINE" and snapshot(outside) == {k: v for k, v in before.items()
              if k.startswith(str(outside))} and not list(outside.glob(".*.part")), (err + json.dumps(out))[:400])
        check("485: and the export is refused in one plain line naming the Trash, with nothing moved and no line in the record",
              "could not be moved to the" in (err + json.dumps(out)) and binned() == before_bin
              and record() == before_record and snapshot(root) == {k: v for k, v in before.items() if k.startswith(str(root))},
              (err + json.dumps(out))[:400])
        trash.TRASH = stand_in

        # a dry run names the file and does nothing
        before = snapshot(base)
        runs_before = len(agent_changes.all_runs(root))
        code, out, err = export(old, "--replace", "--dry-run")
        check("485: a dry run says it would replace the file, the old one going to the Trash, and names it",
              code == 0 and out.get("dry_run") and out.get("replaced") is True and out.get("path") == str(old.resolve())
              and "would take the place" in out.get("said", "") and trash.where() in out["said"], json.dumps(out)[:400])
        check("485: a dry run writes nothing, moves nothing, and leaves no line, no restore point and no run behind",
              snapshot(base) == before and old.read_bytes() == b"STILL MINE" and binned() == before_bin
              and record() == before_record and len(agent_changes.all_runs(root)) == runs_before, "")

        # without replace, a taken name gets the date and time and the old file stays
        code, out, err = export(old)
        check("485: without --replace a taken name is never taken: the date and time go in the new name and the old file stays",
              code == 0 and old.read_bytes() == b"STILL MINE" and out.get("dated") is True and out.get("replaced") is False
              and binned() == before_bin, err + json.dumps(out)[:300])
        for p in outside.glob("Chapter4 *"):
            p.unlink()

        # MCP: the same code
        mcp = mcp_server.Server(root=str(root), config=str(cfg))
        check("485: the MCP server has the export tools", all(t in mcp.by_name for t in
              ("transcript_export", "board_export", "gets_export", "trajectories_export", "codes_export")), "")
        got = mcp.call(mcp.by_name["transcript_export"], {"case": "Rowan", "format": "word", "out": str(old.resolve()), "replace": True})
        said = support.plain(got.get("structuredContent") or {}) if not got.get("isError") else {}
        again = [bin_dir / n for n in binned() if (bin_dir / n).read_bytes() == b"STILL MINE"]
        check("485: MCP's transcript_export with replace moves the old file to the Trash and records it, as the command line does",
              not got.get("isError") and len(again) == 1 and old.read_bytes()[:2] == b"PK" and said.get("replaced") is True
              and len(record()) == 3 and record()[-1]["replaced"][0]["path"] == str(old.resolve()), str(got)[:400])
        old.write_bytes(b"MCP REFUSED")
        trash.TRASH = refuses
        got = mcp.call(mcp.by_name["transcript_export"], {"case": "Rowan", "format": "word", "out": str(old.resolve()), "replace": True})
        check("485: MCP's export is refused the same way when the Trash refuses, the old file untouched",
              got.get("isError") and old.read_bytes() == b"MCP REFUSED" and len(record()) == 3, str(got)[:300])
        trash.TRASH = stand_in

        # the PDF and canvas writers the other exports go through
        now = datetime.now().astimezone()
        pdf = outside / "Board.pdf"
        pdf.write_bytes(b"%PDF-OLD")
        made = print_pdf.place(outside, "Board", True, now, True, lambda: b"%PDF-NEW")
        check("485: the PDF writer's dry run says it would replace and leaves the file", made.get("replaced") is True
              and made.get("dry_run") and pdf.read_bytes() == b"%PDF-OLD", str(made))
        with trash.collect() as got_list:
            made = print_pdf.place(outside, "Board", True, now, False, lambda: b"%PDF-NEW")
        check("485: the PDF writer with replace moves the old PDF to the Trash first and collects it for the record",
              pdf.read_bytes() == b"%PDF-NEW" and made.get("trashed") and len(got_list) == 1
              and got_list[0]["path"] == str(pdf)
              and any((bin_dir / n).read_bytes() == b"%PDF-OLD" for n in binned()), str(made))
        trash.TRASH = refuses
        try:
            print_pdf.place(outside, "Board", True, now, False, lambda: b"%PDF-NEWER")
            refused = False
        except Exception as exc:                       # noqa: BLE001 (WorkbookError, said in one line)
            refused = "could not be moved to the" in str(exc)
        check("485: the PDF writer is refused when the Trash refuses, the file as it was and no half file beside it",
              refused and pdf.read_bytes() == b"%PDF-NEW" and not list(outside.glob(".*.part")), "")
        trash.TRASH = stand_in
        png = outside / "Board canvas.png"
        png.write_bytes(b"\x89PNG-OLD")
        placed = canvas_out.place(outside, "Board canvas", "png", replace=True)
        wrote = canvas_out.write(placed, b"\x89PNG-NEW")
        check("485: the canvas writer with replace moves the old picture to the Trash first",
              placed["replaced"] is True and png.read_bytes() == b"\x89PNG-NEW" and wrote.get("trashed")
              and any((bin_dir / n).read_bytes() == b"\x89PNG-OLD" for n in binned()), str(wrote))
        # the real Bin is never reached while the suite runs
        os.environ[trash.SUITE_FLAG] = "1"
        trash.TRASH = trash.move
        guarded = outside / "Guarded.docx"
        guarded.write_bytes(b"NEVER IN THE REAL BIN")
        try:
            trash.file_away(guarded)
            reached = True
        except Exception:                               # noqa: BLE001 (the refusal is the point)
            reached = False
        check("485: with the suite's flag set the real Trash move is refused and counted, the file left where it was",
              not reached and guarded.read_bytes() == b"NEVER IN THE REAL BIN" and trash.BLOCKED == [str(guarded)],
              str(trash.BLOCKED))
        trash.BLOCKED.clear()
        check("485: and the runner has put its own scratch Trash in place of the real one for the areas",
              kept[2] is not trash.move, "")
        trash.TRASH = stand_in

        # a failure after the old file went: it is put back, or the line says where it went
        target = outside / "Late.docx"
        target.write_bytes(b"BACK AGAIN")
        before_bin = binned()
        try:
            trash.replace_with(outside / ".nothing.part", target)
            said = ""
        except Exception as exc:                        # noqa: BLE001
            said = str(exc)
        check("485: when the new file cannot be put in place the old one is moved back and one plain line says so",
              target.read_bytes() == b"BACK AGAIN" and "put back" in said and "Errno" not in said
              and binned() == before_bin, said)
        def no_place(path):
            trash.LAST_PATH = ""
            return trash.where()
        target2 = outside / "Late2.docx"
        target2.write_bytes(b"NOT BACK")
        trash.TRASH = lambda p: (os.rename(p, bin_dir / "Late2.docx"), no_place(p))[1]
        try:
            trash.replace_with(outside / ".nothing.part", target2)
            said = ""
        except Exception as exc:                        # noqa: BLE001
            said = str(exc)
        check("485: and where it cannot be moved back the line says it is in the Bin, never a raw error",
              "is in the" in said and "Errno" not in said and not target2.exists(), said)
        trash.TRASH = stand_in
        (outside / "ADir.docx").mkdir()
        try:
            trash.replace_with(outside / ".x.part", outside / "ADir.docx")
            said = ""
        except Exception as exc:                        # noqa: BLE001
            said = str(exc)
        check("485: a folder at the target's name is refused in a plain line", "A folder called" in said, said)

        # the record names a path as every other field does
        names = {"Rowan - Marlowe": "Rowan"}
        got = agent_changes.noting_replaced(
            {"what_changed": "", "files": 0, "run": "r9"},
            [{"path": str(root / "Rowan - Marlowe" / "Rowan - PETs.docx"), "where": "Bin", "kept_at": str(bin_dir / "x")},
             {"path": str(outside / "Marlowe thesis.docx"), "where": "Bin", "kept_at": ""}], root, names, ["Marlowe"])
        flat = json.dumps(got)
        check("485: the record's line names a case folder by its pseudonym, from the project's folder, and takes a real name "
              "out of a path outside the project", "Marlowe" not in flat and got["replaced"][0]["path"] == "Rowan/Rowan - PETs.docx",
              flat[:400])
        check("485: the Trash's own file move, outside any export, refuses a file nothing can move with a plain line",
              _plain_refusal(trash, outside / "nothing-here.docx"), "")

        # a path outside the project through a case folder with a second name, an older copy of a project: the line, the
        # answer and the Trash's place all name it by its pseudonym alone (exportguard2). The second name is made up and
        # put together here, so no case folder's name is written in the suite
        second = "Zebrafinch"
        label = "P2 - Sofia"
        folder = f"{label}-{second}"
        nested = agent_changes.noting_replaced(
            {"what_changed": "", "files": 0, "run": "r9"},
            [{"path": str(root / "Study copy" / folder / "export.docx"), "where": "Bin"}], root)
        check("485: a case inside a study copy nested in the project also loses its second name",
              second not in json.dumps(nested)
              and nested["replaced"][0]["path"] == f"Study copy/{label}/export.docx", json.dumps(nested)[:400])
        copy = outside / "Study copy" / folder
        copy.mkdir(parents=True)
        far = copy / f"{label} - transcript.docx"
        far.write_bytes(b"AN OLDER COPY")
        code, out, err = export(far, "--replace")
        line = record()[-1] if record() else {}
        shown_suffix = f"{os.sep}{label}{os.sep}{far.name}"
        check("485: --replace through a case folder outside the project: the record's line names it by its pseudonym, "
              "never its second name",
              code == 0 and far.read_bytes()[:2] == b"PK" and line.get("replaced")
              and second not in json.dumps(line) and line["replaced"][0]["path"].endswith(shown_suffix)
              and shown_suffix in line.get("what_changed", ""), (err + json.dumps(line))[:500])
        check("485: and the answer's place in the Trash keeps no second name either",
              second not in json.dumps(out.get("trashed") or {}) and out.get("trashed", {}).get("where") == trash.where(),
              json.dumps(out)[:400])
        got = agent_changes.noting_replaced(
            {"what_changed": "", "files": 0, "run": "r9"},
            [{"path": str(far), "where": "Bin", "kept_at": str(bin_dir / folder / far.name)}], root, {}, [])
        check("485: a Trash place inside a case folder with a second name is named by its pseudonym on the line",
              second not in json.dumps(got) and got["replaced"][0]["kept_at"].endswith(shown_suffix),
              json.dumps(got)[:400])
        check("485: the plain line when the new file cannot be put back names a case folder by its pseudonym",
              second not in trash.shown(str(copy / "x.docx")) and trash.shown(folder) == label, trash.shown(folder))

        # A Windows export can report the long form of an ancestor while the Trash still uses its short form.
        long_parent, short_parent = r"C:\Users\Example User\Study copy", r"C:\Users\EXAMPL~1\.Trash"
        got = agent_changes.noting_replaced(
            {"what_changed": "", "files": 0, "run": "r9"},
            [{"path": f"{long_parent}/{folder}\\{far.name}", "where": "Bin",
              "kept_at": f"{short_parent}\\{folder}/{far.name}"}])
        check("485: Windows export and Trash paths keep their separators and conceal the second name on the record",
              got["replaced"] == [{"path": f"{long_parent}/{label}\\{far.name}", "where": "Bin",
                                   "kept_at": f"{short_parent}\\{label}/{far.name}"}]
              and second not in got["what_changed"], json.dumps(got)[:400])

        # a path naming the project's folder in other letter case is inside it, as a Mac's disk takes it
        other_case = root.parent / root.name.swapcase()
        if other_case.exists():
            got = agent_changes.shown_path(root, str(other_case / "Rowan" / "Chapter 4 draft.docx"), {"Rowan": "Rowan"}, [])
            check("485: a path that differs from the project's folder only in letter case is named from the project's folder",
                  got == "Rowan/Chapter 4 draft.docx", got)
        else:
            check("485: (a case-sensitive disk: a path in other letter case is another folder, named as outside)",
                  agent_changes.under(other_case / "Rowan", root) is None, "")

        # undo-run of a run that changed project files and replaced a file: the files go back and the answer says the old
        # file is still in the Trash (exportguard2)
        # the command line's writes in one session within minutes are one run, as an agent's turn is
        code, _x, err = run("names", "add", "--real", "Quillon", "--to", "[quill]", "--note", "Add a name")
        named = record()[-1] if record() else {}
        mixed_target = outside / "Mixed.docx"
        mixed_target.write_bytes(b"MIXED OLD")
        code2, _y, err2 = export(mixed_target, "--replace")
        exported = record()[-1] if record() else {}
        mix = agent_changes.load_run(root, exported.get("run")) if exported.get("run") == named.get("run") else None
        check("485: a run that changed a project file and replaced a file by an export is one run of two lines",
              code == 0 and code2 == 0 and named.get("files") and exported.get("replaced") and mix is not None,
              (err + err2 + json.dumps([named, exported]))[:600])
        if mix is not None:
            code, out, err = run("agents", "undo-run", mix["id"])
            said = err + json.dumps(out)
            check("485: its undo-run puts the project's file back and says the old file is in the Bin, to take it out",
                  code == 0 and out.get("put_back", 0) + out.get("taken_away", 0) >= 1 and "Take it out of the" in said
                  and any("Mixed.docx" in t for t in out.get("in_trash") or []) and agent_changes.load_run(root, mix["id"]).get("undone"), said[:500])

        # the statements CSV and the PET draft write over their own earlier files by name, so the invariant holds for them
        # too, from the agents' commands and from the screen's routes (filesafe, idg-64p3)
        import idiograph_routes as routes
        work = root / "Rowan" / "Working"
        book = root / "Rowan" / "Rowan - EN & ES.xlsx"
        csv_file = work / "Rowan - All Experiential Statements.csv"
        csv_file.write_bytes(b"MY EARLIER CSV")
        before_bin, before_lines = binned(), len(record())
        code, out, err = run("participant", "export", "Rowan")
        old_csv = [bin_dir / n for n in binned() if (bin_dir / n).read_bytes() == b"MY EARLIER CSV"]
        check("485: participant export over its CSV of the same name puts the earlier file in the Trash first, whole, and "
              "writes the new one in its place", code == 0 and len(old_csv) == 1 and csv_file.read_bytes() != b"MY EARLIER CSV"
              and csv_file.read_bytes().startswith(b"\xef\xbb\xbf") and not list(work.glob(".*.part")), err + json.dumps(out)[:300])
        check("485: its answer says where the earlier CSV went and its line says the old file went to the Trash",
              out.get("trashed", {}).get("where") == trash.where() and out["trashed"]["at"] == str(old_csv[0]),
              json.dumps(out)[:400])
        lines = record()
        check("485: and the export is a line in the record of agents' changes naming the CSV and where it went",
              len(lines) == before_lines + 1 and lines[-1].get("replaced")
              and lines[-1]["replaced"][0]["path"].endswith("Rowan/Working/Rowan - All Experiential Statements.csv")
              and lines[-1]["replaced"][0]["kept_at"] == str(old_csv[0]), json.dumps(lines[-1:])[:500])
        before_bin = binned()
        csv_file.unlink()
        code, out, err = run("participant", "export", "Rowan")
        check("485: participant export where no CSV is there yet is written as ever, with no move to the Trash",
              code == 0 and csv_file.is_file() and binned() == before_bin and "trashed" not in out, err + json.dumps(out)[:300])
        csv_file.write_bytes(b"REFUSED CSV")
        archive = root / "Rowan" / "_Archive"
        before_bin = binned()
        trash.TRASH = refuses
        code, out, err = run("participant", "export", "Rowan")
        kept_csv = [p for p in archive.glob("Rowan - All Experiential Statements (replaced *).csv")]
        check("485: where the Trash refuses, the export goes on and the earlier CSV is kept whole in the participant's _Archive, "
              "never written over and never lost (filesafe round 2)",
              code == 0 and len(kept_csv) == 1 and kept_csv[0].read_bytes() == b"REFUSED CSV"
              and csv_file.read_bytes() != b"REFUSED CSV" and binned() == before_bin and not list(work.glob(".*.part")),
              (err + json.dumps(out))[:400])
        check("485: and the answer says it went to the _Archive folder, and the record names it",
              out.get("trashed", {}).get("where") == "_Archive folder" and Path(out["trashed"]["at"]).resolve() == kept_csv[0].resolve()
              and record()[-1]["replaced"][0]["kept_at"].endswith(kept_csv[0].name)
              and record()[-1]["replaced"][0]["where"] == "_Archive folder", json.dumps([out.get("trashed"), str(kept_csv[0]), record()[-1]["replaced"]])[:800])
        trash.TRASH = stand_in
        csv_file.write_bytes(b"DRY CSV")
        before = snapshot(work)
        code, out, err = run("participant", "export", "Rowan", "--dry-run")
        check("485: its dry run writes nothing and moves nothing", code == 0 and csv_file.read_bytes() == b"DRY CSV"
              and snapshot(work) == before, err + json.dumps(out)[:300])
        code, said_lines, err = cli.run(["--config", str(cfg), "--root", str(root), "participant", "export", "Rowan", "--dry-run"])[0:3]
        check("485: and says the old CSV would go to the Bin (one sentence, not 'in place of')",
              "would take the place" in said_lines and "in place of the CSV" not in said_lines, said_lines[:300])
        for p in archive.glob("Rowan - All Experiential Statements (replaced *).csv"):
            p.unlink()

        # the PET draft and its CSV, through board export --draft
        code, listed, err = run("board", "list", "Rowan")
        board_name = next((b.get("name") for b in listed.get("boards", [])), None) if code == 0 else None
        drafts = sorted(work.glob("Rowan - PET draft (*).md"))
        for f in drafts:
            f.unlink()
        csv_file.unlink()
        code, out, err = run("board", "export", "Rowan", *([board_name] if board_name else []), "--draft")
        made = sorted(work.glob("Rowan - PET draft (*).md"))
        check("485: board export --draft over nothing writes both files as ever, with no move to the Trash",
              code == 0 and len(made) == 1 and csv_file.is_file() and "trashed" not in out and binned() == before_bin,
              err + json.dumps(out)[:400])
        if made:
            made[0].write_bytes(b"MY EARLIER DRAFT")
            csv_file.write_bytes(b"AN EARLIER DRAFT CSV")
            before_lines = len(record())
            code, out, err = run("board", "export", "Rowan", *([board_name] if board_name else []), "--draft")
            both = {(bin_dir / n).read_bytes(): bin_dir / n for n in binned()}
            check("485: board export --draft over its two earlier files puts both in the Trash first, whole, and writes the new ones",
                  code == 0 and b"MY EARLIER DRAFT" in both and b"AN EARLIER DRAFT CSV" in both
                  and made[0].read_bytes() != b"MY EARLIER DRAFT" and csv_file.read_bytes() != b"AN EARLIER DRAFT CSV"
                  and not list(work.glob(".*.tmp")) and not list(work.glob(".*.part")), err + json.dumps(out)[:400])
            check("485: its answer names each file moved and where it went, and the record has one line for the export",
                  sorted(t.get("file") for t in out.get("trashed") or []) == sorted([out.get("markdown"), out.get("csv")])
                  and all(t.get("where") == trash.where() for t in out.get("trashed") or [])
                  and "went to the" in out.get("said", "") and len(record()) == before_lines + 1
                  and len(record()[-1].get("replaced") or []) == 2, json.dumps([out, record()[-1:]])[:700])
            made[0].write_bytes(b"DRAFT KEPT")
            csv_file.write_bytes(b"CSV KEPT")
            trash.TRASH = refuses
            code, out, err = run("board", "export", "Rowan", *([board_name] if board_name else []), "--draft")
            in_archive = {p.read_bytes() for p in archive.glob("*(replaced *)*")}
            check("485: board export --draft where the Trash refuses keeps both earlier files whole in _Archive and goes on, "
                  "its line saying so", code == 0 and {b"DRAFT KEPT", b"CSV KEPT"} <= in_archive
                  and made[0].read_bytes() != b"DRAFT KEPT" and "_Archive folder" in out.get("said", "")
                  and {t["where"] for t in out.get("trashed") or []} == {"_Archive folder"}
                  and not list(work.glob(".*.part")) and not list(work.glob(".*.tmp")), (err + json.dumps(out))[:400])
            made[0].write_bytes(b"DRAFT KEPT")
            csv_file.write_bytes(b"CSV KEPT")
            # the draft's earlier file goes to the Bin, and then the CSV's cannot be kept anywhere: the refusal says the draft moved
            real_archive = trash.archive_aside
            trash.TRASH = lambda p: refuses(p) if str(p).endswith(".csv") else stand_in(p)
            trash.archive_aside = lambda p, f: (_ for _ in ()).throw(OSError("no room"))
            try:
                code, out, err = run("board", "export", "Rowan", *([board_name] if board_name else []), "--draft")
            finally:
                trash.archive_aside = real_archive
            check("485: when the CSV cannot be kept either, after the draft's earlier file went to the Bin, the refusal says "
                  "the earlier draft is already in the Bin and the CSV is as it was",
                  code != 0 and "earlier draft was already moved to the" in (err + json.dumps(out))
                  and csv_file.read_bytes() == b"CSV KEPT", (err + json.dumps(out))[:500])
            trash.TRASH = stand_in
            made[0].write_bytes(b"DRAFT KEPT")
            code, out, err = run("board", "export", "Rowan", *([board_name] if board_name else []), "--draft", "--dry-run")
            check("485: its dry run says the old files would go to the Trash by its own name on this system and writes nothing",
                  code == 0 and made[0].read_bytes() == b"DRAFT KEPT" and csv_file.read_bytes() == b"CSV KEPT"
                  and f"would go to the {trash.where()} first" in out.get("said", "") and "write over" not in out.get("said", ""),
                  err + json.dumps(out)[:400])
        # the screen's own routes share the same writers
        held_srv = (server_mod.CONFIG_PATH, server_mod.ROOT_OVERRIDE, server_mod.STATE_MEMORY)
        server_mod.CONFIG_PATH, server_mod.ROOT_OVERRIDE, server_mod.STATE_MEMORY = cfg, str(root), {"recent": []}
        try:
            csv_file.write_bytes(b"SCREEN CSV")
            before_bin = binned()
            shown = routes.api_export({"path": str(book)})
            check("485: the screen's Export of the statements puts the earlier CSV in the Trash first as well",
                  csv_file.read_bytes() != b"SCREEN CSV" and len(binned()) == len(before_bin) + 1
                  and any((bin_dir / n).read_bytes() == b"SCREEN CSV" for n in binned()) and shown.get("trashed"), str(shown)[:300])
            # the screen's own exports where the Trash refuses: kept in _Archive, the export goes on
            csv_file.write_bytes(b"SCREEN REFUSED CSV")
            trash.TRASH = refuses
            try:
                kept_screen = routes.api_export({"path": str(book)})
            finally:
                trash.TRASH = stand_in
            check("485: the screen's Export where the Trash refuses keeps the earlier CSV in _Archive and says where in its answer",
                  (kept_screen.get("trashed") or {}).get("where") == "_Archive folder"
                  and any(p.read_bytes() == b"SCREEN REFUSED CSV" for p in archive.glob("*(replaced *)*")), str(kept_screen)[:300])
            # the PETs Export with the notes tick: the notes alone from the first call, so one CSV goes to the Bin, not two
            csv_file.write_bytes(b"ONE EXPORT CSV")
            before_bin = binned()
            noted = routes.api_export({"path": str(book), "notes": True, "csv": False})
            check("485: the notes call of the PETs Export (csv false) writes no CSV and moves none to the Trash",
                  csv_file.read_bytes() == b"ONE EXPORT CSV" and binned() == before_bin and not noted.get("trashed"), str(noted)[:300])
            routes.api_themes_export({"workbook": str(book)})
            csvs = lambda: sum(".csv" in n for n in binned())
            csvs_before = csvs()
            routes.api_themes_export({"workbook": str(book)})
            check("485: and the whole PETs Export with notes ticked sends one CSV to the Trash, the person's own",
                  csvs() == csvs_before + 1 and sum((bin_dir / n).read_bytes() == b"ONE EXPORT CSV" for n in binned()) == 1,
                  str(binned()))
            draft_now = next(iter(sorted(work.glob("Rowan - PET draft (*).md"))), None)
            if draft_now is not None:
                draft_now.write_bytes(b"SCREEN DRAFT")
                before_bin = binned()
                got = routes.api_themes_export({"workbook": str(book)})
                check("485: and the PETs screen's Export puts the earlier draft in the Trash first",
                      draft_now.read_bytes() != b"SCREEN DRAFT" and any((bin_dir / n).read_bytes() == b"SCREEN DRAFT" for n in binned())
                      and got.get("trashed"), str(got)[:300])
        finally:
            server_mod.CONFIG_PATH, server_mod.ROOT_OVERRIDE, server_mod.STATE_MEMORY = held_srv
    finally:
        agent_changes.ALL_OPS = kept[0]
        trash.TRASH = kept[2]
        if kept[1] is None:
            os.environ.pop(agent_log.PLACE, None)
        else:
            os.environ[agent_log.PLACE] = kept[1]
        agent_log.flush()


def _plain_refusal(trash, path: Path) -> bool:
    """`file_away` of a file the stand-in cannot move answers a WorkbookError in the Trash's own words."""
    from workbook import WorkbookError
    was = trash.TRASH
    trash.TRASH = lambda p: (_ for _ in ()).throw(OSError("no"))
    try:
        trash.file_away(path)
    except WorkbookError as exc:
        return "could not be moved to the" in str(exc)
    finally:
        trash.TRASH = was
    return False
