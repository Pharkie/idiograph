#!/usr/bin/env python3
"""One writer at a time, across processes: the server and the command line take the same file lock
around every write, so two writers never interleave.

A case's files, its themes file, its progress file and its workbook, go under the lock in its
`Working/.idiograph.lock` (the case's lock, whose place is Idiograph's, `workbook.case_lock`, since the family
codebase's fourth build, 22 October 2026), and the project's own files at the case root, the GETs file and
the project file, under `.idiograph.lock` at the root. The lock is `fcntl.flock` on that file, which
the system lets go when the process ends, however it ends, so a crash never leaves one held. On
Windows it is `msvcrt.locking` on the file's first byte. The lock file holds nothing and is never
read.

A write that cannot have the lock within WAIT seconds says so and writes nothing. The server's own
threads already take turns through its own lock, and this one is what keeps the command line and
the server apart.
"""
from __future__ import annotations

import contextlib
import contextvars
import json
import os
import secrets
import stat
import time
from pathlib import Path

import i18n
from errors import WorkbookError

try:
    import fcntl
except ImportError:          # Windows
    fcntl = None
    import msvcrt

NAME = ".idiograph.lock"
WAIT = 10.0                  # seconds a write waits for the lock before it gives up
STEP = 0.05
# Windows refuses to put a file over a read-only one however long it is tried (see `replace`)
NEEDS_WRITABLE_TARGET = os.name == "nt"
# a state file that is there but will not read whole is read again this many times, this many seconds apart
READ_TRIES = 5
READ_PAUSE = 0.1


def root_lock(root: Path) -> Path:
    """The lock of a project's own files at its case root, the GETs file and the project file."""
    return Path(root) / NAME


def _try(fh) -> bool:
    try:
        if fcntl is not None:
            fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        else:
            fh.seek(0)
            msvcrt.locking(fh.fileno(), msvcrt.LK_NBLCK, 1)
        return True
    except OSError:
        return False


def _release(fh) -> None:
    try:
        if fcntl is not None:
            fcntl.flock(fh.fileno(), fcntl.LOCK_UN)
        else:
            fh.seek(0)
            msvcrt.locking(fh.fileno(), msvcrt.LK_UNLCK, 1)
    except OSError:
        pass


# A dry run writes nothing, the lock's own file among them (getsfirst, 16 November 2026: a dry run of `gets fresh` on
# a project with no lock file yet left `.idiograph.lock` at its root, and any dry run under a lock did the same in a
# case's `Working/`). Inside `dry_run()` a lock whose file is not there is not made: the block runs without it, as a
# read does, since a dry run changes nothing another writer could meet half done. One whose file is there is taken
# as ever, which opens the file and changes none of its bytes.
DRY: contextvars.ContextVar = contextvars.ContextVar("idiograph_locks_dry", default=False)
# how many locks this thread holds now, so a read that could wait on the network (an evicted History chunk) never
# waits while a writer holds one (`holding`, historyfix2, 16 November 2026)
HOLDING: contextvars.ContextVar = contextvars.ContextVar("idiograph_locks_holding", default=0)
# the locks this thread holds now, by path, so a check for another writer is not fooled by this thread's own hold:
# `is_held` opens the lock afresh, and flock refuses that while this thread holds it (wbprev2, 16 December 2026)
HELD: contextvars.ContextVar = contextvars.ContextVar("idiograph_locks_held", default=())


def holding() -> bool:
    """Whether this thread holds a lock now."""
    return HOLDING.get() > 0


def holds(path: Path) -> bool:
    """Whether this thread holds the lock at `path` now."""
    return os.path.abspath(path) in HELD.get()


@contextlib.contextmanager
def dry_run(on: bool = True):
    """What runs inside is a dry run: no lock file is made for it (see DRY)."""
    token = DRY.set(bool(on))
    try:
        yield
    finally:
        DRY.reset(token)


@contextlib.contextmanager
def held(path: Path, wait: float | None = None):
    """The lock at `path` held for the block, its folder made when it is not there yet. Waits up to
    `wait` seconds, WAIT by default, and then refuses with BUSY, its code `busy`, having written nothing.
    Inside `dry_run()` a lock whose file is not there is neither made nor taken (see DRY)."""
    path = Path(path)
    if DRY.get() and not path.exists():
        yield path
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    fh = open(path, "a+b")
    limit = time.monotonic() + (WAIT if wait is None else wait)
    try:
        while not _try(fh):
            if time.monotonic() >= limit:
                raise WorkbookError(i18n.t("errors.another_write_these_files_under"), code="busy")
            time.sleep(STEP)
        token = HOLDING.set(HOLDING.get() + 1)
        mine = HELD.set(HELD.get() + (os.path.abspath(path),))
        try:
            yield path
        finally:
            try:
                HELD.reset(mine)
            finally:
                try:
                    HOLDING.reset(token)
                finally:
                    _release(fh)
    finally:
        fh.close()


def root(folder: Path, wait: float | None = None):
    """The lock of a project's own files, held for the block."""
    return held(root_lock(folder), wait)


def is_held(path: Path) -> bool:
    """Whether a writer holds the lock at `path` now. Takes it and lets it go when free. This thread's own hold
    counts too (flock refuses a second open of a held lock): `holds` tells it apart."""
    path = Path(path)
    if not path.exists():
        return False
    with open(path, "a+b") as fh:
        if _try(fh):
            _release(fh)
            return False
        return True


class Unreadable(WorkbookError, OSError):
    """A file a save is built on that is there and cannot be read: refused as `read_json` refuses, so the save
    writes nothing. It is an OSError too, for the callers that pass over a file they cannot have."""


def _unreadable() -> Unreadable:
    return Unreadable(i18n.t("errors.another_write_these_files_under"), code="busy")


def damaged(path: Path) -> Unreadable:
    """The refusal for a file that opens and cannot be made sense of, naming it."""
    return Unreadable(i18n.t("errors.could_read_nothing_written", name=Path(path).name))


def bytes_for_write(path: Path, wait: float = 2.0) -> bytes | None:
    """The bytes of a file a save is built on, None when it is not there, one held shut or refused tried again for
    `wait` seconds and then refused (`Unreadable`)."""
    until = time.monotonic() + wait
    while True:
        try:
            return Path(path).read_bytes()
        except FileNotFoundError:
            return None
        except OSError:
            if time.monotonic() >= until:
                raise _unreadable() from None
            time.sleep(0.1)


def read_for_write(path: Path, wait: float = 2.0) -> str | None:
    """The text of a file a save is built on, None when it is not there. One held shut or refused is tried again
    for `wait` seconds, as `replace` tries its move, and then refused (`Unreadable`), and one that is not UTF-8 is
    refused at once: taken as empty, it would be written over with the change alone (the review of idg-1wlu)."""
    data = bytes_for_write(path, wait)
    try:
        return None if data is None else data.decode("utf-8-sig")      # a byte order mark, Notepad's, is simply read
    except UnicodeDecodeError:
        raise damaged(path) from None


def json_for_write(path: Path, wait: float = 2.0):
    """`read_for_write` read as JSON: None when the file is not there, or reads and is not JSON."""
    text = read_for_write(path, wait)
    try:
        return None if text is None else json.loads(text)
    except ValueError:
        return None


def put(target: Path, data: str | bytes, wait: float = 2.0, *, mode: int | None = None, sync: bool = False) -> None:
    """`data`, text as UTF-8 with its line ends as they are, written whole to a temporary file of its own beside
    `target` (`new_tmp`) and moved into place (`replace`). Refused or failed, the file there is as it was and no
    temporary file is left. With `mode` the temporary file is made with it, so it is never open wider, and with
    `sync` it reaches the disk before the move."""
    target = Path(target)
    tmp = new_tmp(target)
    flags = os.O_WRONLY | os.O_CREAT | os.O_TRUNC | getattr(os, "O_BINARY", 0)
    try:
        with os.fdopen(os.open(tmp, flags, 0o666 if mode is None else mode), "wb") as out:
            if mode is not None:
                os.chmod(tmp, mode)     # the mode asked, whatever the umask took
            out.write(data.encode("utf-8") if isinstance(data, str) else data)
            if sync:
                out.flush()
                with contextlib.suppress(OSError):
                    os.fsync(out.fileno())
        replace(tmp, target, wait)
    finally:
        with contextlib.suppress(OSError):
            tmp.unlink()


def _read_only(path) -> bool:
    """Whether the file at `path` has no write bit, which on Windows is its read-only attribute. One that cannot be
    asked is not taken as read-only."""
    try:
        held = os.stat(path)
    except OSError:
        return False
    return stat.S_ISREG(held.st_mode) and not held.st_mode & stat.S_IWRITE


def replace(source: Path, target: Path, wait: float = 2.0) -> None:
    """`os.replace`, tried again for `wait` seconds when it is refused. On Windows a reader holding the target open
    for a moment refuses it, so a short wait lets the write through. Still refused after that, the error is raised
    as before (winsweep, 4 November 2026), and at once where the target is read-only on Windows, which no wait
    changes (idg-1wlu)."""
    until = time.time() + wait
    while True:
        try:
            os.replace(source, target)
            return
        except PermissionError:
            if NEEDS_WRITABLE_TARGET and _read_only(target) or time.time() >= until:
                raise
            time.sleep(0.1)


def _flush_file(stream, full: bool) -> None:
    """A workbook also asks macOS to flush the drive cache before its recovery copy goes."""
    stream.flush()
    os.fsync(stream.fileno())
    if full:
        with contextlib.suppress(ImportError, AttributeError, OSError):
            import fcntl
            fcntl.fcntl(stream.fileno(), fcntl.F_FULLFSYNC)


def write_over(target: Path, data: bytes, wait: float = 2.0, guard=None, *, before_write=None, full: bool = False) -> None:
    """`data` written into `target` in place, the same file kept, its bytes made whole before a byte of the file
    changes, then flushed to the disk, so a folder a sync app keeps sees the file it knows changed and never one
    taken away and another put at its name. A file put at a name while the sync app still holds the old one is
    what iCloud Drive keeps apart as `<name> 2`, `<name> 3`, and the old name then left empty (wbguard, 13 November
    2026, after a run of writes on a participant's workbook at a load of 255). It keeps the file's permissions,
    Finder tags and other attributes too, which a replace dropped. A write that fails part way puts the old bytes
    back and raises. A target that is not there yet is made whole beside it and put in place (`new_tmp`,
    `replace`). Opening it is tried again for `wait` seconds when it is refused, as `replace` is, for a reader on
    Windows holding it a moment. `guard`, when given, is called when the name turns out to be empty, before a fresh
    file is put there, so a refusal made while the file stood still holds if it went in between (icloudsafe)."""
    target = Path(target)
    until = time.time() + wait
    while True:
        try:
            fh = open(target, "r+b")
            break
        except FileNotFoundError:
            fh = None
            break
        except PermissionError:
            if time.time() > until:
                raise
            time.sleep(0.1)
    if fh is None:
        if guard is not None:
            guard()
        tmp = new_tmp(target)
        try:
            with open(tmp, "wb") as out:
                out.write(data)
                _flush_file(out, full)
            replace(tmp, target, wait)
        finally:
            with contextlib.suppress(OSError):
                tmp.unlink()
        return
    with fh:
        old = fh.read()
        # Give the board writer these exact bytes before the first destructive operation.
        # A failure here must leave the original untouched, even on a full disk.
        if before_write is not None:
            before_write(old)
        try:
            fh.seek(0)
            fh.write(data)
            fh.truncate()
            _flush_file(fh, full)
        except BaseException:
            with contextlib.suppress(OSError):
                fh.seek(0)
                fh.write(old)
                fh.truncate()
                _flush_file(fh, full)
            raise


def read_json(path: Path):
    """A file of the app's own state read as JSON: None when it is not there. One that is there but will not read
    or parse is read again a few times, a short pause between (a virus scanner or a sync app holding it a moment),
    and then refused as busy, never taken as not there: a reader that went on with nothing would write its counts,
    keys or waiting messages afresh over the ones kept (teamflake, 9 November 2026)."""
    path = Path(path)
    for attempt in range(READ_TRIES):
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return None
        except (OSError, ValueError):
            if attempt + 1 < READ_TRIES:
                time.sleep(READ_PAUSE)
    raise WorkbookError(i18n.t("errors.another_write_these_files_under"), code="busy")


def read_whole(path: Path, lock: Path | None = None):
    """A board file's JSON read where a writer may be writing it in place (`write_over`): bytes that do not parse
    are read again after a short pause, so a reader never takes a file half written for a file it cannot read, and the
    error is raised only when they still do not parse. While another writer holds the file's lock (`lock`, by default
    `.idiograph.lock` in the file's own folder, the participant's `Working/` or the project's root) it waits as
    `workbook.whole` does, up to `WAIT`; with the lock free the bytes are read `READ_TRIES` times, as before. A file
    that is not there, or cannot be opened, raises as `open` does (icloudsafe, 14 December 2026; idg-3ym)."""
    path = Path(path)
    lock = Path(lock) if lock is not None else path.parent / NAME
    limit = time.monotonic() + WAIT
    attempt = 0
    waited = False
    while True:
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except ValueError:
            attempt += 1
            if is_held(lock) and not holds(lock):
                waited = True
                if time.monotonic() >= limit:
                    raise
            elif waited:
                # a writer that held the lock when the bytes were read has let go since, so the bytes may be stale: one
                # more read of the finished file, however long the wait was (filesafe, idg-gmxt)
                waited = False
                continue
            elif attempt >= READ_TRIES:
                raise
            time.sleep(READ_PAUSE)


def new_tmp(target: Path) -> Path:
    """A temporary name beside `target` that no other writer shares, so two threads or two processes writing one
    file never write into one temporary file and rename it into place half written."""
    target = Path(target)
    return target.with_name(f".{target.name}.{secrets.token_hex(4)}.tmp")


def __getattr__(name: str) -> str:
    """The refusals other modules and the checks name as this module's, each read in the run's language when
    asked for (the text layer, 28 October 2026)."""
    said = {
        "BUSY": lambda: i18n.t("errors.another_write_these_files_under"),
    }
    if name in said:
        return said[name]()
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
