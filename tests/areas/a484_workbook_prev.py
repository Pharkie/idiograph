"""Area 484: a workbook save keeps the old bytes until the new ones are whole (wbprev, 16 December 2026, idg-ect).

A workbook was written in place (`locks.write_over`): read the old bytes, seek, write, truncate, flush, and on an error
write the old bytes back with the errors suppressed. A kill between the seek and the truncate, or a full disk (APFS needs
new blocks to overwrite, so the write-back fails too), left a torn workbook and no copy of the old one anywhere. As for a
board (area 471, idg-2gp) a whole, flushed, hash-named copy of the old bytes now stands in `Working/idiograph-recovery/`
before the first byte changes, and goes once the new bytes are flushed.

What is checked, on an invented project (never real data): a save that stops after the copy is made and part of the
new bytes written, and one that meets a full disk part way, leave a copy that opens as the old workbook; a write the
disk turns back whole leaves the old workbook and no copy; a successful save leaves no copy and no folder; a torn
workbook with a copy beside it is refused on every read and write in one line naming the copy, nothing written; low
free space refuses a save with the file untouched; a torn old file is never copied; an agent's undo and Working
together's place still work with the folder there; and the folder stays out of a project's pack, an agent's restore
points, a version for Working together and the participant list."""
from __future__ import annotations

import errno
import hashlib
import json
import os
import shutil
import subprocess
import zipfile
from pathlib import Path
from unittest.mock import patch

from . import support
from .support import check


def ck(name: str, condition, detail="") -> None:
    check(name, bool(condition), "" if condition else str(detail)[:600])


def private_copy(folder: Path, copy: Path) -> tuple[bool, str]:
    if os.name != "nt":
        return (folder.stat().st_mode & 0o077) == 0 and (copy.stat().st_mode & 0o077) == 0, ""

    # Windows stat synthesizes mode bits. Inspect the folder's protected ACL and the copy's inherited ACL.
    acl_check = r"""
        $ErrorActionPreference = 'Stop'
        [Console]::OutputEncoding = [System.Text.Encoding]::UTF8
        $sidType = [System.Security.Principal.SecurityIdentifier]
        $folder = [System.IO.Directory]::GetAccessControl($env:IDIOGRAPH_RECOVERY_FOLDER)
        $copy = [System.IO.File]::GetAccessControl($env:IDIOGRAPH_RECOVERY_COPY)
        if (!$folder.AreAccessRulesProtected) { throw 'Recovery folder inherits its parent ACL' }
        foreach ($acl in @($folder, $copy)) {
            $privateSids = @('S-1-5-18', 'S-1-5-32-544', 'S-1-3-4', $acl.GetOwner($sidType).Value)
            $allowed = $false
            foreach ($rule in $acl.GetAccessRules($true, $true, $sidType)) {
                if ($rule.AccessControlType -ne 'Allow') { continue }
                $allowed = $true
                if ($rule.IdentityReference.Value -notin $privateSids) { throw 'Recovery ACL grants other access' }
            }
            if (!$allowed) { throw 'Recovery ACL has no allow rules' }
        }
    """
    result = subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", acl_check],
                            env={**os.environ, "IDIOGRAPH_RECOVERY_FOLDER": str(folder),
                                 "IDIOGRAPH_RECOVERY_COPY": str(copy)}, capture_output=True, encoding="utf-8", errors="replace", timeout=15)
    return result.returncode == 0, result.stderr


def test_workbook_prev(scratch: Path):
    print("\n484. A workbook save keeps the old bytes until the new ones are whole (wbprev, 16 December 2026)")
    import agent_changes
    import cli
    import locks
    import project_pack
    import server as server_mod
    import team_sync
    import workbook as wb_mod
    from errors import WorkbookError
    from .a351_team_board import make_workbook

    base = scratch / "workbook-prev-484"
    shutil.rmtree(base, ignore_errors=True)
    root = base / "Bees in the city"
    root.mkdir(parents=True)
    (root / server_mod.PROJECT_FILE).write_text(json.dumps({
        "name": "Bees in the city", "research_question": "How do people keep bees on a city roof?",
        "agents": {"allowed": True, "at": "2026-12-16T09:00:00+00:00"}}), encoding="utf-8")
    book = make_workbook(root, "P1 - Ada", "Ada")
    other = make_workbook(root, "P2 - Bryn", "Bryn")
    case = book.parent
    folder = case / "Working" / wb_mod.RECOVERY
    config_file = base / "config.json"
    config_file.write_text(json.dumps({"projects": [{"root": str(root)}], "interviewer": "Interviewer",
                                       "corpus": "", "gravity_reference": "", "corpus_exclude": []}), encoding="utf-8")

    def refused(fn, *args, **kw):
        try:
            fn(*args, **kw)
        except WorkbookError as exc:
            return str(exc)
        return None

    def opens(data: bytes) -> bool:
        import io
        import openpyxl
        try:
            return openpyxl.load_workbook(io.BytesIO(data)).worksheets[0].title == "Initial"
        except Exception:  # noqa: BLE001
            return False

    def whole_zip(path: Path) -> bool:
        return wb_mod.is_whole(path.read_bytes())

    def new_bytes(text: str) -> bytes:
        """The workbook as a save would write it, with one statement changed."""
        import openpyxl
        wb = openpyxl.load_workbook(book, rich_text=True)
        ws = wb.worksheets[0]
        ws.cell(3, wb_mod.detect_columns(ws)["es"]).value = text
        import shared_strings
        data, _ = shared_strings.packed(wb)
        wb.close()
        return data

    old = book.read_bytes()
    ck("484: the invented workbook starts whole", wb_mod.is_whole(old) and opens(old))

    # ── a successful save leaves no copy and no folder, and the file is the new bytes
    data = new_bytes("A first change")
    wb_mod.write_protected(book, data)
    ck("484: a successful save writes the new bytes and leaves no recovery file and no folder",
       book.read_bytes() == data and not folder.exists() and not wb_mod.recovery_files(book))
    # and the app's own save path goes through it
    wb_mod.save_turn(book, "Initial", 3, "A second change", "", "")
    ck("484: the app's own save leaves no recovery folder", not folder.exists() and whole_zip(book))
    old = book.read_bytes()

    # ── a save that stops after part of the new bytes are written, the write-back never done (a kill)
    data = new_bytes("A change that never lands")
    spare = new_bytes("Another try")
    seen_before = {}

    def cut_seen(path, data, wait=2.0, guard=None, *, before_write=None, full=False):
        before_write(Path(path).read_bytes())
        seen_before["full"] = full
        seen_before["copy"] = [p.read_bytes() for p in wb_mod.recovery_files(book)]
        Path(path).write_bytes(data[:len(data) // 3])
        raise KeyboardInterrupt()

    with patch.object(locks, "write_over", cut_seen):
        try:
            wb_mod.write_protected(book, data)
        except KeyboardInterrupt:
            pass
    copy = wb_mod.recovery_copy(book)
    ck("484: the final workbook write requests a device flush", seen_before.get("full") is True)
    ck("484: the copy was whole and complete before the first byte of the file changed",
       seen_before.get("copy") == [old])
    ck("484: a save cut off part way leaves a torn file and a copy that opens as the old workbook",
       not whole_zip(book) and copy is not None and copy.read_bytes() == old and opens(copy.read_bytes())
       and copy.name == f"{book.stem}.previous-{hashlib.sha256(old).hexdigest()}.bak")
    private, detail = private_copy(folder, copy)
    ck("484: the recovery folder and copy are private to the user", private, detail)
    torn = book.read_bytes()

    usage_now = shutil.disk_usage(case)

    # ── a torn workbook with a copy beside it is refused with one line naming the copy, on every way in
    said = refused(wb_mod.whole, book)
    ck("484: a torn workbook with a copy is refused on read in one line naming the copy and the file",
       said and copy.name in said and book.name in said and "\n" not in said, said)
    said = refused(wb_mod.read_case, book)
    ck("484: and by the case reader", said and copy.name in said, said)
    said = refused(wb_mod.save_turn, book, "Initial", 3, "Another try", "", "")
    ck("484: a save over it is refused naming the copy, nothing written", said and copy.name in said
       and book.read_bytes() == torn and copy.read_bytes() == old, said)
    said = refused(wb_mod.write_protected, book, spare)
    ck("484: even a direct write over it is refused, the torn file never taken for a copy",
       said and copy.name in said and book.read_bytes() == torn and len(wb_mod.recovery_files(book)) == 1, said)
    import themes as themes_mod
    said = refused(themes_mod.read_cards, book)
    ck("484: the PETs screen's read of the cards refuses it with the line too", said and copy.name in said, said)

    # a reader meeting a save of another process is told it is busy, never that the workbook is damaged
    with patch.object(locks, "is_held", return_value=True), patch.object(locks, "WAIT", 0.3):
        said = refused(wb_mod.checked, book)
        said_whole = refused(wb_mod.whole, book)
    ck("484: a read while another writer holds the case's lock is refused as busy, never as damaged",
       said and said_whole and copy.name not in said + said_whole, said + said_whole)

    # a save from inside this thread's own hold of the case's lock, as every write route makes it, is no other
    # writer's save half done: it is refused naming the copy at once, never after a wait as busy (review 2)
    import time
    began = time.monotonic()
    with wb_mod.case_held(book):
        said = refused(wb_mod.save_turn, book, "Initial", 3, "Another try", "", "")
        said_whole = refused(wb_mod.whole, book)
    took = time.monotonic() - began
    ck("484: a save inside the case's own lock to a torn workbook names the copy at once, nothing written",
       said and copy.name in said and said_whole and copy.name in said_whole and took < locks.WAIT / 2
       and book.read_bytes() == torn, f"{said} | {said_whole} | {took:.1f}s")
    # while another writer holds the lock, Home's line waits: the bytes may be a long save still under way
    with patch.object(locks, "is_held", return_value=True):
        line = wb_mod.torn_line(book)
    ck("484: Home shows no recovery line while another writer holds the case's lock", line is None, line)
    ck("484: and shows it once the lock is free", copy.name in (wb_mod.torn_line(book) or ""))

    # Home and the command line's participant list keep the participant, with the line naming the copy (idg-6sr8)
    import idiograph_routes as routes
    rows = [r for r in routes.list_cases(root) if r["path"].endswith(book.name)]
    card = routes.card_of("P1 - Ada", rows, {}, {}, []) if rows else {}
    ck("484: Home's case list keeps a torn workbook's participant with the recovery line, nothing to open",
       rows and rows[0].get("recovery") and copy.name in card.get("missing", "") and card.get("path") is None,
       json.dumps(rows)[:300] + json.dumps(card)[:300])
    code, out, err = cli.run(["--config", str(config_file), "--root", str(root), "--json", "cases"])
    ck("484: the command line's participant list shows the participant with the line naming the copy",
       code == 0 and "P1 - Ada" in out and copy.name in out, out + err)

    # a put-back after a failure is never refused: not for the copy beside a torn file, nor for room, nor a copy
    # that cannot be made
    with patch.object(wb_mod.shutil, "disk_usage", return_value=type(usage_now)(1, 1, 0)), \
            patch.object(wb_mod.board_history, "keep_bytes", side_effect=OSError(errno.ENOSPC, "full")):
        wb_mod.write_protected(book, old, put_back=True)
    ck("484: a put-back writes over a torn file with a copy beside it, with no room and no copy made",
       book.read_bytes() == old and not folder.exists())
    spare_torn = old[:50]
    book.write_bytes(spare_torn)
    from codes import put_file
    kept_copy = base / "kept.xlsx"
    kept_copy.write_bytes(old)
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"{book.stem}.previous-{hashlib.sha256(old).hexdigest()}.bak").write_bytes(old)
    put_file(kept_copy, book, put_back=True)
    ck("484: the codebook's rollback puts a workbook back through the helper, over a torn file, never refused",
       book.read_bytes() == old and not folder.exists())
    put_file(kept_copy, book)
    ck("484: and its undo and redo write a workbook through it, leaving no copy", book.read_bytes() == old
       and not folder.exists())
    folder.mkdir(parents=True, exist_ok=True)
    stray = folder / f".{book.stem}.previous-abc.bak.1234.tmp"
    stray.write_bytes(b"x")
    wb_mod.clear_recovery(book)
    ck("484: a temporary file a killed copy left is swept with the folder", not folder.exists())
    # put the torn state back for the steps after
    book.write_bytes(torn)
    folder.mkdir(parents=True, exist_ok=True)
    (folder / copy.name).write_bytes(old)

    # putting the copy back is how it is recovered, and the folder then goes with the next save
    shutil.copyfile(copy, book)
    wb_mod.write_protected(book, new_bytes("Recovered then changed"))
    ck("484: with the copy put back the workbook reads again, and the next save clears the folder",
       whole_zip(book) and not folder.exists() and wb_mod.read_case(book))
    old = book.read_bytes()

    # ── a full disk part way, the write-back failing the same way
    if os.name == "nt":
        # An existing recovery folder from a Python version that ignored mkdir's mode.
        folder.mkdir()

    def full(path, data, wait=2.0, guard=None, *, before_write=None, full=False):
        before_write(Path(path).read_bytes())
        Path(path).write_bytes(data[:len(data) // 2])
        raise OSError(errno.ENOSPC, "No space left on device")

    with patch.object(locks, "write_over", full):
        try:
            wb_mod.write_protected(book, new_bytes("Disk full"))
            ended = None
        except OSError as exc:
            ended = exc.errno
    copy = wb_mod.recovery_copy(book)
    ck("484: a full disk part way, its write-back failing too, leaves a copy that opens as the old workbook",
       ended == errno.ENOSPC and not whole_zip(book) and copy is not None and copy.read_bytes() == old
       and opens(copy.read_bytes()))
    if os.name == "nt":
        private, detail = private_copy(folder, copy)
        ck("484: an existing Windows recovery folder receives a private ACL", private, detail)
    shutil.copyfile(copy, book)
    wb_mod.clear_recovery(book)

    # ── the real write_over, the flush failing once: the old bytes go back whole and the copy is not left
    real_fsync, calls = locks.os.fsync, []

    def flaky(fd):
        # the copy's own flush goes through, the write's flush meets a full disk
        calls.append(fd)
        if len(calls) > 1:
            raise OSError(errno.ENOSPC, "No space left on device")
        real_fsync(fd)

    with patch.object(locks.os, "fsync", flaky):
        try:
            wb_mod.write_protected(book, new_bytes("Flush fails"))
        except OSError:
            pass
    ck("484: a write the disk turns back leaves the old workbook whole and no copy",
       book.read_bytes() == old and not folder.exists())

    # ── low free space refuses before anything is touched
    usage = shutil.disk_usage(case)
    data = new_bytes("No room")
    low = type(usage)(usage.total, usage.total - 1, 2 * len(data) - 1)
    with patch.object(wb_mod.shutil, "disk_usage", return_value=low):
        said = refused(wb_mod.write_protected, book, data)
    ck("484: less than twice the new size free refuses the save in a plain line, the file untouched, nothing made",
       said and book.name in said and book.read_bytes() == old and not folder.exists(), said)
    enough = type(usage)(usage.total, 1, 2 * len(data))
    with patch.object(wb_mod.shutil, "disk_usage", return_value=enough):
        wb_mod.write_protected(book, data)
    ck("484: exactly twice the size free saves", book.read_bytes() == data)
    old = book.read_bytes()

    # ── Clear formatting whose words read differently from the file written puts the workbook back (review 2: the
    # put-back raised NameError and the workbook kept its changed words)
    import clear_format
    import openpyxl
    from openpyxl.styles import Font
    wb = openpyxl.load_workbook(book, rich_text=True)
    ws = wb.worksheets[0]
    ws.cell(3, wb_mod.detect_columns(ws)["es"]).font = Font(bold=True)
    wb.save(book)
    wb.close()
    old = book.read_bytes()
    real_words, calls = clear_format.words_of, []

    def drifting(wb):
        # the third read, from the file written, differs, as a save that dropped a word would
        calls.append(1)
        got = real_words(wb)
        return {**got, "drift": len(calls)} if len(calls) >= 3 else got

    with patch.object(clear_format, "words_of", drifting), wb_mod.case_held(book):
        try:
            clear_format.clear_workbook(book)
            ended = None
        except Exception as exc:  # noqa: BLE001
            ended = exc
    ck("484: Clear formatting whose words differ in the file written puts the workbook back byte for byte",
       isinstance(ended, clear_format.Differs) and book.read_bytes() == old and not folder.exists(), repr(ended))

    # ── a torn old file is never copied
    bad = other.read_bytes()[:200]
    other.write_bytes(bad)
    ck("484: a torn workbook with no copy beside it is never copied", wb_mod.protect(other, bad) is None
       and not (other.parent / "Working" / wb_mod.RECOVERY).exists())
    flipped = bytearray(book.read_bytes())
    with zipfile.ZipFile(book) as z:
        info = z.infolist()[-1]
    flipped[info.header_offset + 30 + len(info.filename.encode()) + 3] ^= 0xFF
    ck("484: a workbook failing its CRCs is not whole", not wb_mod.is_whole(bytes(flipped)))
    ck("484: and is never copied either", wb_mod.protect(book, bytes(flipped)) is None and not folder.exists())

    # ── an agent's undo and Working together's place still work with the folder standing
    # an agent's turn edit on the first participant, then its run undone, with a stale copy standing beside the file
    folder.mkdir(parents=True, exist_ok=True)
    stale = folder / f"{book.stem}.previous-{hashlib.sha256(old).hexdigest()}.bak"
    stale.write_bytes(old)
    kept = (agent_changes.ALL_OPS,)
    agent_changes.ALL_OPS = None

    def run(*args):
        code, out, err = cli.run(["--config", str(config_file), "--root", str(root), "--json", *args,
                                  "--tool", "Claude Code"])
        return code, (support.plain(json.loads(out)) if out.strip() else {}), err + (out if code else "")

    try:
        code, got, err = run("turn", "edit", "P1 - Ada", "Initial", "3", "--text", "An agent's words", "--note", "Tidy")
        after = book.read_bytes()
        ck("484: an agent's edit saves over the workbook with the folder standing", code == 0 and after != old
           and whole_zip(book) and not folder.exists(), err + json.dumps(got)[:300])
        code, undone, err = run("agents", "undo-run", "r1", "--note", "Undo")
        ck("484: the agent's run undone puts the workbook back byte for byte",
           code == 0 and book.read_bytes() == old and whole_zip(book), err + json.dumps(undone)[:300])
    finally:
        (agent_changes.ALL_OPS,) = kept

    # Working together's place of a workbook received, over one with the folder standing
    folder.mkdir(parents=True, exist_ok=True)
    stale.write_bytes(old)
    sent = new_bytes("From a teammate")
    rel = book.relative_to(root).as_posix()
    team_sync.place({rel: sent}, root)
    ck("484: Working together's place writes a received workbook with the folder standing",
       book.read_bytes() == sent and whole_zip(book))
    wb_mod.clear_recovery(book)
    ck("484: clear_recovery leaves no folder", not folder.exists())

    # ── the folder stays private: out of a pack, restore points, a version, and the participant list
    folder.mkdir(parents=True, exist_ok=True)
    stale.write_bytes(book.read_bytes())
    rel_folder = stale.relative_to(root)
    ck("484: a project's pack leaves the folder out", project_pack.never_sent(project_pack.PurePosixPath(rel_folder.as_posix()))
       and not any("idiograph-recovery" in rel for _p, rel in project_pack.project_files(root)))
    ck("484: an agent's restore points never track it",
       not any("idiograph-recovery" in rel for rel in agent_changes.tracked(root)))
    ck("484: a version for Working together never carries it",
       not any("idiograph-recovery" in rel for _p, rel in team_sync.participant_files(case, book, recordings=False)))
    code, out, err = cli.run(["--config", str(config_file), "--root", str(root), "--json", "cases"])
    listed = json.dumps(json.loads(out)) if out.strip() else ""
    ck("484: the participant list is the same with it standing", code == 0 and "idiograph-recovery" not in listed
       and "P1 - Ada" in listed, out + err)
    ck("484: and an incoming version may not name it",
       not team_sync.allowed_in_case(f"Working/{wb_mod.RECOVERY}/{stale.name}"))
    wb_mod.clear_recovery(book)

    # (the second participant's workbook was left torn above, so the project's books hold the first alone)
    # ── the command line's codes undo and redo hold every participant's case lock, as the app's route does: the
    # workbooks they put back go through `write_protected`, whose copies are cleared under the case's lock alone, so
    # an app save under way keeps its copy (review 3, 16 December 2026: the command line held the project's lock alone)
    import codes as codes_mod
    project_file = root / server_mod.PROJECT_FILE
    info_was = project_file.read_text(encoding="utf-8")
    project_file.write_text(json.dumps(dict(json.loads(info_was), method="ta")), encoding="utf-8")
    seen_locks = {}

    def recording(root_given, books, *_a, **_k):
        seen_locks.update({Path(b["workbook"]).name: locks.holds(wb_mod.case_lock(Path(b["workbook"])))
                           for b in books})
        seen_locks["project"] = locks.holds(locks.root_lock(root_given))
        raise WorkbookError("recorded")

    try:
        with patch.object(codes_mod, "undo", recording):
            for act in ("undo", "redo"):
                seen_locks.clear()
                cli.run(["--config", str(config_file), "--root", str(root), "--json", "codes", act, "--tool", "Claude Code"])
                ck(f"484: the command line's codes {act} holds the project's lock and every participant's case lock",
                   seen_locks.get("project") and book.name in seen_locks and all(seen_locks.values()),
                   seen_locks)
    finally:
        project_file.write_text(info_was, encoding="utf-8")
