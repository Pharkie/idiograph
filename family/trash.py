"""A project's folder moved to the system's own Trash (removetrash, 10 November 2026, Adam: after removing a
duplicate shared copy, "there should be a possibility ... I would have chosen to delete files and folders").

Remove from Idiograph, from Sift and from Trace asks with a tick, off to start, to move the project's folder to the
Trash as well: the Bin on a Mac, the Recycle Bin on Windows, the freedesktop Trash on Linux. Never a delete: each
system's own way of putting a folder in its Trash, from the standard library alone, so it can be taken out again.

`guard` refuses, with nothing moved, a folder that is not exactly the project's own: not there, a link, a drive's
top folder, the home folder or one holding it, a cloud drive's top folder, a standard folder of the home (Desktop,
Documents, Downloads), one holding the app's own files, its data or settings, one holding another project, a project
being written now (a lock held inside it) and a project open in another window (`server.open_elsewhere`). `move`
puts it in the Trash through the system and answers where it went, and `TRASH` is the name the suite stands in for,
so no check ever reaches the real Trash. `record` keeps a line for each removal in the app's own record beside its
settings, never in a project.
"""
from __future__ import annotations

import contextlib
import contextvars
import ctypes
import ctypes.util
import json
import os
import sys
import threading
import time
import uuid
from datetime import datetime
from pathlib import Path
from urllib.parse import quote

import i18n
import locks
from errors import WorkbookError

PLATFORM = sys.platform
# the standard folders of the home a project never is, each by its name under the home
HOME_FOLDERS = ("Desktop", "Documents", "Downloads")
# the record of removals beside the settings file, `config.removed.jsonl` beside config.json
RECORD_SUFFIX = ".removed.jsonl"
# where the last move put the folder in the Trash, "" where the system does not say (Windows) or a stand-in did not
# set it: `server.trash_move` clears it before a move and `remove_project` reads it after
LAST_PATH = ""
# a removal by an agent shows on Home this many days, then only the record keeps it
RECENT_DAYS = 30
# set by the suite's runner for the whole run, in this process and every child: `move` then refuses the real Trash
SUITE_FLAG = "IDIOGRAPH_SUITE_TRASH"
# what `move` refused while the suite ran, which the runner fails on
BLOCKED: list = []
# held while a move to the Trash and the reading of where it went run, so two removals never swap their places
MOVE_LOCK = threading.Lock()


def where_key(platform: str | None = None) -> str:
    """The catalogue's key of the Trash's own name on this system."""
    platform = platform or PLATFORM
    return ("trash.where.mac" if platform == "darwin" else "trash.where.windows" if platform == "win32"
            else "trash.where.linux")


def where() -> str:
    """The Trash's own name on this system, in the run's language: the Bin, the Recycle Bin, the Rubbish Bin."""
    return i18n.t(where_key())


def refused(said: str) -> WorkbookError:
    """A refusal of the Trash, its line said already in the run's language, nothing moved."""
    return WorkbookError(said)


# ------------------------------------------------------------------ what is never the project's own folder

def cloud_tops(home: Path) -> list[Path]:
    """The top folders of the cloud drives on this computer: iCloud Drive's, OneDrive's, and every folder the Mac's
    File Provider keeps under CloudStorage (OneDrive, Dropbox, Google Drive and the like)."""
    out = [home / "Library" / "Mobile Documents", home / "Library" / "Mobile Documents" / "com~apple~CloudDocs",
           home / "Library" / "CloudStorage", home / "iCloudDrive"]
    store = home / "Library" / "CloudStorage"
    try:
        out += [p for p in store.iterdir() if p.is_dir()]
    except OSError:
        pass
    for name in ("OneDrive", "OneDriveConsumer", "OneDriveCommercial"):
        if os.environ.get(name):
            out.append(Path(os.environ[name]))
    try:
        out += [p for p in home.iterdir() if p.is_dir() and p.name.startswith("OneDrive")]
    except OSError:
        pass
    return out


def resolved(p) -> Path | None:
    try:
        return Path(p).expanduser().resolve()
    except (OSError, RuntimeError):
        return None


def under(p: Path, root: Path) -> bool:
    """Whether `p` is `root` or sits anywhere under it, both resolved."""
    try:
        p.relative_to(root)
    except ValueError:
        return False
    return True


def guard(folder, *, name: str, keep=(), others=(), home: Path | None = None) -> Path:
    """The project's folder, resolved, once nothing refuses it: the folder the list names, `folder`, there and not a
    link, never a drive's top folder, the home folder or one holding it, a cloud drive's top folder or a standard
    folder of the home, never one holding any of `keep`, the app's own files, its data and its settings, and never
    one holding any of `others`, every other project the app lists. Each refusal is a plain line, nothing moved."""
    given = Path(folder).expanduser()
    if not given.exists():
        raise refused(i18n.t("trash.gone", where=where()))
    if given.is_symlink():
        raise refused(i18n.t("trash.link", where=where()))
    chosen = resolved(given)
    if chosen is None or not chosen.is_dir():
        raise refused(i18n.t("trash.gone", where=where()))
    if chosen.parent == chosen or Path(chosen.anchor) == chosen:
        raise refused(i18n.t("trash.drive", where=where()))
    home = resolved(home or Path.home())
    if home is not None and under(home, chosen):
        raise refused(i18n.t("trash.home", where=where()))
    if home is not None and any(chosen == resolved(home / f) for f in HOME_FOLDERS):
        raise refused(i18n.t("trash.home", where=where()))
    if home is not None and any(chosen == resolved(c) for c in cloud_tops(home)):
        raise refused(i18n.t("trash.cloud", where=where()))
    for k in keep:
        r = resolved(k)
        if r is not None and under(r, chosen):
            raise refused(i18n.t("trash.holds_app", where=where()))
    for other_name, other in others:
        r = resolved(other)
        if r is not None and under(r, chosen) and r != chosen:
            raise refused(i18n.t("trash.holds_project", where=where(), other=other_name))
    if busy(chosen):
        raise refused(i18n.t("trash.busy", where=where(), name=name))
    return chosen


def busy(folder: Path) -> bool:
    """Whether a writer holds a lock inside the project's folder now, the app's own or an agent's."""
    for here, dirs, files in os.walk(folder):
        dirs[:] = [d for d in dirs if not d.startswith(".") or d == ".idiograph"]
        for f in files:
            if f.endswith(".lock") and locks.is_held(Path(here) / f):
                return True
    return False


# ------------------------------------------------------------------ the move, through each system's own way

def move(folder: Path) -> str:
    """The folder put in the system's Trash, never deleted. Answers where it went, the Trash's own name. A move
    the system refuses raises its reason, and the folder stays where it was. While the suite runs (`SUITE_FLAG`, which
    its runner sets) this is never reached for real: the system finds the Bin by the user's account, not by HOME, so
    a check that got here would move a scratch file into the person's own Bin. It is refused and counted in `BLOCKED`,
    and the runner fails on any."""
    if os.environ.get(SUITE_FLAG):
        BLOCKED.append(str(folder))
        raise OSError("the suite never moves anything to the real Trash")
    if PLATFORM == "darwin":
        _mac(folder)
    elif PLATFORM == "win32":
        _windows(folder)
    else:
        _freedesktop(folder)
    return where()


TRASH = move           # a name here, so the suite stands in for the real Trash with a folder of its own


def _mac(folder: Path) -> None:
    """NSFileManager's trashItemAtURL, through the Objective-C runtime: the Finder's own Move to Bin, with Put Back."""
    objc = ctypes.cdll.LoadLibrary(ctypes.util.find_library("objc"))
    ctypes.cdll.LoadLibrary("/System/Library/Frameworks/Foundation.framework/Foundation")
    objc.objc_getClass.restype = ctypes.c_void_p
    objc.objc_getClass.argtypes = [ctypes.c_char_p]
    objc.sel_registerName.restype = ctypes.c_void_p
    objc.sel_registerName.argtypes = [ctypes.c_char_p]
    objc.objc_autoreleasePoolPush.restype = ctypes.c_void_p
    objc.objc_autoreleasePoolPop.argtypes = [ctypes.c_void_p]
    send = ctypes.cast(objc.objc_msgSend, ctypes.c_void_p).value
    cls, sel = objc.objc_getClass, objc.sel_registerName
    vp = ctypes.c_void_p

    def call(restype, *argtypes):
        return ctypes.CFUNCTYPE(restype, vp, vp, *argtypes)(send)

    pool = objc.objc_autoreleasePoolPush()
    try:
        text = call(vp, ctypes.c_char_p)(cls(b"NSString"), sel(b"stringWithUTF8String:"), str(folder).encode("utf-8"))
        url = call(vp, vp)(cls(b"NSURL"), sel(b"fileURLWithPath:"), text)
        manager = call(vp)(cls(b"NSFileManager"), sel(b"defaultManager"))
        error, result = vp(None), vp(None)
        ok = call(ctypes.c_bool, vp, ctypes.POINTER(vp), ctypes.POINTER(vp))(
            manager, sel(b"trashItemAtURL:resultingItemURL:error:"), url, ctypes.byref(result), ctypes.byref(error))
        if ok and result.value:
            # where the Finder put it, so Put back can bring it out again
            path = call(vp)(result.value, sel(b"path"))
            raw = call(ctypes.c_char_p)(path, sel(b"UTF8String")) if path else None
            global LAST_PATH
            LAST_PATH = raw.decode("utf-8", "replace") if raw else ""
        if not ok:
            why = ""
            if error.value:
                said = call(vp)(error.value, sel(b"localizedDescription"))
                raw = call(ctypes.c_char_p)(said, sel(b"UTF8String")) if said else None
                why = raw.decode("utf-8", "replace") if raw else ""
            raise OSError(why or "the Finder did not move it")
    finally:
        objc.objc_autoreleasePoolPop(pool)


def _windows(folder: Path) -> None:
    """SHFileOperationW with FOF_ALLOWUNDO: Explorer's own Delete, to the Recycle Bin. A folder on a drive that has
    no Recycle Bin, a network or a removable one, is refused first, since Windows would delete it outright there."""
    from ctypes import wintypes
    kernel = ctypes.windll.kernel32
    drive = Path(folder).anchor
    if kernel.GetDriveTypeW(ctypes.c_wchar_p(drive)) != 3:          # DRIVE_FIXED
        raise refused(i18n.t("trash.no_bin", where=where()))

    class SHFILEOPSTRUCTW(ctypes.Structure):
        _fields_ = [("hwnd", wintypes.HWND), ("wFunc", wintypes.UINT), ("pFrom", wintypes.LPCWSTR),
                    ("pTo", wintypes.LPCWSTR), ("fFlags", ctypes.c_uint16), ("fAnyOperationsAborted", wintypes.BOOL),
                    ("hNameMappings", ctypes.c_void_p), ("lpszProgressTitle", wintypes.LPCWSTR)]

    FO_DELETE = 3
    # FOF_SILENT | FOF_NOCONFIRMATION | FOF_ALLOWUNDO | FOF_NOERRORUI | FOF_WANTNUKEWARNING
    flags = 0x0004 | 0x0010 | 0x0040 | 0x0400 | 0x4000
    op = SHFILEOPSTRUCTW(None, FO_DELETE, str(folder) + "\0", None, flags, False, None, None)
    code = ctypes.windll.shell32.SHFileOperationW(ctypes.byref(op))
    if code or op.fAnyOperationsAborted or Path(folder).exists():
        raise OSError(f"Windows did not move it (code {code})")


def _freedesktop(folder: Path, home: Path | None = None) -> None:
    """The freedesktop.org Trash, as GNOME's Files and KDE's Dolphin keep it: the home Trash for a folder on the
    home's own drive, else `.Trash-<uid>` at the top of the folder's own drive, its info file written first and the
    folder renamed into `files`, never copied, so a move across drives is refused rather than half done."""
    home = home or Path.home()
    data = Path(os.environ.get("XDG_DATA_HOME") or home / ".local" / "share")
    folder = Path(folder)
    dev = folder.lstat().st_dev
    can = data / "Trash"
    try:
        can.mkdir(parents=True, exist_ok=True)
        same = can.stat().st_dev == dev
    except OSError:
        same = False
    if not same:
        top = folder
        while top.parent != top and top.parent.stat().st_dev == dev:
            top = top.parent
        can = top / f".Trash-{os.getuid()}"
    files, info = can / "files", can / "info"
    for p in (files, info):
        p.mkdir(parents=True, exist_ok=True, mode=0o700)
    base, n = folder.name, 1
    while True:
        name = base if n == 1 else f"{base}.{n}"
        try:
            fd = os.open(info / f"{name}.trashinfo", os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        except FileExistsError:
            n += 1
            continue
        if (files / name).exists():
            os.close(fd)
            os.unlink(info / f"{name}.trashinfo")
            n += 1
            continue
        break
    with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("[Trash Info]\nPath={}\nDeletionDate={}\n".format(
            quote(os.path.abspath(folder), safe="/"), time.strftime("%Y-%m-%dT%H:%M:%S")))
    try:
        os.rename(folder, files / name)
    except OSError:
        os.unlink(info / f"{name}.trashinfo")
        raise
    global LAST_PATH
    LAST_PATH = str(files / name)


# ------------------------------------------------------------------ a file an agent's export took the place of

# the files an agent's export put in the Trash while one runs, collected by `collect` so the record of agents'
# changes can name them (exportguard, 16 December 2026)
REPLACED: contextvars.ContextVar = contextvars.ContextVar("trash_replaced", default=None)


@contextlib.contextmanager
def collect():
    """A list that fills with each file `replace_with` moves to the Trash inside the block: {"path", "kept_at", "where"}."""
    got: list = []
    token = REPLACED.set(got)
    try:
        yield got
    finally:
        REPLACED.reset(token)


def shown(path) -> str:
    """A path as a line, an answer or the log says it: each case folder in it by its pseudonym alone, never its second
    name (`server.display_path`), whether the path is inside a project or not (exportguard2)."""
    import server
    return server.display_path(str(path or ""))


def trashed(old: dict) -> dict:
    """An export's answer of where the old file it took the place of went: {"where", "at"}, `at` as `shown` says it."""
    return {"where": old["where"], "at": shown(old["kept_at"])}


def file_away(path) -> str:
    """One file moved to the system's Trash, never deleted, answering where in it the file went ("" where the system
    does not say). A move the system refuses is a plain line of its own and the file stays where it was; the
    system's own words go to the log alone."""
    path = Path(path)
    with MOVE_LOCK:
        global LAST_PATH
        LAST_PATH = ""
        try:
            TRASH(path)
        except WorkbookError:
            raise
        except Exception as exc:          # the system's own refusal, whatever it is
            why = str(exc).strip() or type(exc).__name__
            print(f"The move of {shown(path)} to the Trash was refused: {shown(why)}", file=sys.stderr, flush=True)
            raise refused(i18n.t("trash.file_failed", where=where(), name=shown(path.name))) from None
        return LAST_PATH


def archive_aside(path, folder) -> dict:
    """A file kept in `folder` (the participant's `_Archive`) as `<stem> (replaced <date-time>)<ext>` where the Trash
    would not take it, never overwriting a file there. Answers {"path", "kept_at", "where"} as `replace_with` does, `where`
    the folder's own name in words. Raises OSError when the file cannot be moved there either."""
    path, folder = Path(path), Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M")
    kept, n = folder / f"{path.stem} (replaced {stamp}){path.suffix}", 2
    while kept.exists():
        kept, n = folder / f"{path.stem} (replaced {stamp}-{n}){path.suffix}", n + 1
    os.rename(path, kept)
    return {"path": str(path), "kept_at": str(kept), "where": i18n.t("trash.archive_where")}


def replace_with(part, path, keep_in=None) -> dict | None:
    """The new file `part`, written already beside `path`, put in `path`'s place. A file already at `path` goes to
    the Trash first, and when that is refused `part` is taken away and the refusal raised, so the old file is never
    overwritten, only moved. When the new file then cannot be put in its place the old one is moved back, and where
    that cannot be done the plain line says where it is. Answers {"path", "kept_at", "where"} for the file moved,
    None when there was none. With `keep_in`, a folder, an old file the Trash refuses is kept there instead
    (`archive_aside`) and the export goes on: never written over, never failed for want of a Trash (filesafe round 2)."""
    part, path = Path(part), Path(path)
    old = None
    try:
        if path.is_dir() and not path.is_symlink():
            raise refused(i18n.t("trash.is_folder", name=shown(path.name)))
        if path.is_file() or path.is_symlink():
            try:
                kept = file_away(path)
                old = {"path": str(path), "kept_at": kept, "where": where()}
            except WorkbookError:
                if keep_in is None:
                    raise
                try:
                    old = archive_aside(path, keep_in)
                except OSError:
                    raise refused(i18n.t("trash.file_failed", where=where(), name=shown(path.name))) from None
                kept = old["kept_at"]
            print(f"The old {shown(path)} went to the {old['where']}{' at ' + shown(kept) if kept else ''}.", file=sys.stderr,
                  flush=True)
            sink = REPLACED.get()
            if sink is not None:
                sink.append(old)
    except BaseException:
        with contextlib.suppress(OSError):
            part.unlink()
        raise
    try:
        locks.replace(part, path)
    except Exception as exc:
        with contextlib.suppress(OSError):
            part.unlink()
        if old is None:
            raise
        print(f"The new {shown(path)} could not be put in place: {shown(exc)}", file=sys.stderr, flush=True)
        kept = old["kept_at"]
        try:
            if not kept or path.exists():
                raise OSError("not there to move back")
            os.rename(kept, path)
        except OSError:
            raise refused(i18n.t("trash.replace_failed_kept", name=shown(path.name), where=old["where"],
                                 at=(" " + i18n.t("trash.at", at=shown(kept))) if kept else "")) from None
        sink = REPLACED.get()
        if sink is not None and old in sink:
            sink.remove(old)
        raise refused(i18n.t("trash.replace_failed", name=shown(path.name))) from None
    return old


# ------------------------------------------------------------------ the app's own record

def record_path(config: Path) -> Path:
    """The record of removals beside the settings file: `config.removed.jsonl` beside config.json."""
    config = Path(config)
    return config.with_name(config.stem + RECORD_SUFFIX)


def record(config: Path, app: str, name: str, folder: Path, trashed: bool, by: str = "", kept_at: str = "",
           ident: dict | None = None) -> str:
    """A line in the app's own record of removals: when, the app, the project's name and folder, whether the
    folder went to the Trash and where in it (`kept_at`, "" where the system does not say), and who asked, the app or
    an agent by its tool (`agent`). Never in a project's folder, and a record that cannot be written fails nothing.
    Answers the line's id, which Put back and the cross name it by."""
    line = {"id": uuid.uuid4().hex[:12], "at": datetime.now().astimezone().isoformat(timespec="seconds"), "app": app,
            "name": name, "folder": str(folder), "trash": bool(trashed), "by": by or "app", "agent": bool(by),
            "kept_at": str(kept_at or ""), "ident": ident or {}}
    try:
        with open(record_path(config), "a", encoding="utf-8", newline="\n") as fh:
            fh.write(json.dumps(line, ensure_ascii=False) + "\n")
    except OSError:
        return ""
    return line["id"]


def records(config: Path) -> list[dict]:
    """The record of removals, oldest first, each line that reads."""
    out = []
    try:
        text = record_path(config).read_text(encoding="utf-8")
    except OSError:
        return out
    for raw in text.splitlines():
        try:
            got = json.loads(raw)
        except ValueError:
            continue
        if isinstance(got, dict):
            out.append(got)
    return out


def identity(folder: Path, marker: str = "") -> dict:
    """What says a folder is the one removed: its device and inode, which an in-volume move to the Trash keeps, and
    the project file's name when it holds one. {} where it cannot be read."""
    try:
        st = Path(folder).stat()
    except OSError:
        return {}
    out = {"dev": st.st_dev, "ino": st.st_ino}
    if marker and (Path(folder) / marker).is_file():
        out["marker"] = marker
    return out


def in_a_trash(path: Path) -> bool:
    """Whether a path sits inside a Trash: the Mac's ~/.Trash or a volume's .Trashes, or the freedesktop Trash's files
    folder or .Trash-<uid>'s. Resolved, so a link out of one is not."""
    here = resolved(path)
    if here is None:
        return False
    parts = here.parts
    for i, part in enumerate(parts[:-1]):
        if part in (".Trash", ".Trashes", "$Recycle.Bin") or part.startswith(".Trash-"):
            return True
        if part == "Trash" and i + 1 < len(parts) - 1 and parts[i + 1] == "files":
            return True
    return False


def close(config: Path, rid: str, how: str, by: str = "") -> None:
    """A removal's line closed, `how` "put back" or "dismissed", as a line of its own after it: the record is only
    ever added to."""
    line = {"closed": rid, "how": how, "by": by or "app", "at": datetime.now().astimezone().isoformat(timespec="seconds")}
    try:
        with open(record_path(config), "a", encoding="utf-8", newline="\n") as fh:
            fh.write(json.dumps(line) + "\n")
    except OSError:
        pass


def agent_removals(config: Path, app: str = "", now: datetime | None = None) -> list[dict]:
    """The removals by an agent in the last RECENT_DAYS days that have been neither put back nor dismissed, newest
    first, for `app` when it is given. What Home shows, and what an agent lists."""
    held = records(config)
    closed = {r["closed"] for r in held if r.get("closed")}
    now = now or datetime.now().astimezone()
    out = []
    for r in held:
        if not r.get("agent") or not r.get("id") or r["id"] in closed or (app and r.get("app") != app):
            continue
        try:
            when = datetime.fromisoformat(r["at"])
        except (KeyError, ValueError, TypeError):
            continue
        if when.tzinfo is None or (now - when).days > RECENT_DAYS:
            continue
        out.append(r)
    return out[::-1]


def removal(config: Path, rid: str, app: str = "") -> dict:
    """One open removal by an agent, by its id, or a plain refusal."""
    for r in agent_removals(config, app):
        if r["id"] == rid:
            return r
    raise refused(i18n.t("trash.removal_unknown"))


def bring_back(r: dict, dry_run: bool = False) -> tuple[Path, bool]:
    """The folder of a removal in its place again, once nothing refuses it, answering the folder and whether this
    call moved it. A folder in the Trash goes back to the path it came from, refused plainly when the Trash no
    longer holds it, what is there is not the project (a link, outside a Trash, another device or inode, or without
    the project file recorded), or something stands at that path now; one left in place must still be there. A
    folder already back where it was, put there by hand, is taken as it stands. `dry_run` checks and moves nothing."""
    folder = Path(r["folder"])
    held = Path(r["kept_at"]) if r.get("kept_at") else None
    if r.get("trash") and not folder.exists():
        if held is None:
            raise refused(i18n.t("trash.put_back_by_hand", where=where(), name=r["name"]))
        if not held.exists() and not held.is_symlink():
            raise refused(i18n.t("trash.put_back_gone", where=where(), name=r["name"]))
        ident = r.get("ident") or {}
        mark = ident.get("marker")
        try:
            st = held.stat()
            same = bool(ident.get("ino")) and st.st_ino == ident["ino"] and st.st_dev == ident.get("dev", st.st_dev)
        except OSError:
            same = False
        if (held.is_symlink() or not held.is_dir() or not in_a_trash(held) or not same
                or (mark and not (held / mark).is_file())):
            raise refused(i18n.t("trash.put_back_not_it", where=where(), name=r["name"]))
        if not folder.parent.is_dir():
            raise refused(i18n.t("trash.put_back_parent", name=r["name"], folder=folder))
        if not dry_run:
            try:
                os.rename(held, folder)
            except OSError:
                raise refused(i18n.t("trash.put_back_failed", where=where(), name=r["name"])) from None
            return folder, True
        return folder, False
    if r.get("trash") and held is not None and held.exists():
        raise refused(i18n.t("trash.put_back_taken", where=where(), name=r["name"], folder=folder))
    if not folder.is_dir():
        raise refused(i18n.t("trash.put_back_missing", name=r["name"], folder=folder))
    return folder, False


def release(r: dict) -> None:
    """The freedesktop Trash's info file of a folder put back, taken away once the project is added again, so a
    refused add leaves the folder restorable from the file manager."""
    held = Path(r["kept_at"]) if r.get("kept_at") else None
    if held is None or PLATFORM in ("darwin", "win32"):
        return
    try:
        (held.parent.parent / "info" / (held.name + ".trashinfo")).unlink()
    except OSError:
        pass


def undo_move(r: dict) -> None:
    """A folder `bring_back` moved out of the Trash taken back to where it was, when what came after it refused.
    Says so plainly when it cannot be taken back."""
    folder, held = Path(r["folder"]), Path(r["kept_at"]) if r.get("kept_at") else None
    if held is not None and folder.exists() and not held.exists():
        try:
            os.rename(folder, held)
        except OSError:
            raise refused(i18n.t("trash.put_back_stuck", name=r["name"], folder=folder)) from None
