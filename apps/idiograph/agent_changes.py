"""Every change an agent makes, recorded, and a restore point for each of its runs (noholds, 13 November 2026).

Adam, 13 November 2026, on the holds that made an agent's deletes, merges and replaces wait for his yes: "approvals
theatre ... if someone's using AI agents, they're doing it because they want to make mass changes quickly ... Let's
assume that AI agents act intelligently, but also provide a safety net if they don't ... review afterwards, across
the board". So an agent's op runs at once, as it ran with Dangerously skip permissions on, and this module is the
net, the same for everyone with no setting:

- The ops undo cannot reach are the app's alone (`APP_ONLY`): an agent asking for one is refused in a plain line
  naming where to do it in the app, nothing waiting. Its dry run still answers.
- Every write an agent makes, through the command line or the MCP server, is one line in the project's change
  record, `idiograph-agent-changes.jsonl` at its root: when, the agent by its tool, the run, the request it gave
  (`--note`), the op and its target (participant, board, sheet and row), what changed in a line, said by which of
  the project's files changed, and how to undo it, the run's restore point and the op's own undo where it has one
  (a board's revision, the workbook copy kept, a replace's or an assignment's undo id). Never a participant's words:
  the target is named by pseudonym, board name, sheet and row, and the line by the files' kinds.
- A run is the agent's session: one MCP connection, the writes of the command line sharing a `--run` id, or those
  from the same tool within IDLE minutes of each other. A connection's writes more than IDLE minutes apart start a
  new run too, so a client left open for days is not one run of days.
- Before a run's first write the project's working files are kept as its restore point: every workbook and every
  JSON file of the project (`tracked`), its archive copies, its History, Working together's files and this module's
  own left out, the list of real names kept since namesop (16 November 2026) so an agent's add is undone, mode 600,
  and since undosource (17 November 2026) every file in a participant's Source folder, the transcripts as given to
  Add transcripts or an import among them. They are kept once by their contents in `.idiograph-restore/objects`, so a
  file unchanged since an earlier restore point costs nothing again and the next point copies only what changed
  since. A recording, or any Source file over BIG bytes, is watched by its time and size alone and never copied
  into a point, so the store stays the size of what agents change. Each write's files are read before and after it
  by their size and time alone, so the run knows which files it changed, which it made, and which changed between
  its writes by someone else, and each run keeps the project's folders as it began.
- `undo_run` puts back every file the run changed as it was before the run's first write, and takes away the files
  it made, keeping them first, as a run of its own that can be undone in its turn: workbooks, boards and every JSON
  file, and in Source the transcripts as given, recordings and their offsets, and memos, so an agent's Add
  transcripts undone leaves the project as it was. A folder the run made that is left empty goes too, the
  participant's own folder when the run made it, and a folder he made inside it after the run left. A recording the
  run moved into the participant's _Archive is put back from there. Every file an undo takes away or writes over is
  kept first, streamed, before anything changes, and one that cannot be kept refuses the undo in one line, nothing
  taken away; an undo failing part way keeps its run, so it is undone in its turn (undosource2). A file changed since the run's last write, or by someone else between its writes, would lose
  that change, so the undo is refused whole, naming each, nothing written. A run that renamed a participant's
  folder has the folder moved back whole, as one rename, before its files are put back (idg-3w0). Nothing outside the project's folder is touched.

Kept: restore points for KEEP_DAYS days after their run's last write, and the last KEEP_RUNS whatever their age,
the copies no point names any more taken away as a new point is made. The change record is kept whole.

Review afterwards (agentreview2, 13 November 2026, Adam by dialog: "C, with A's Home line"). Project history's By an
agent reads the record grouped by run (`review`), each change a plain line with its own Undo and each run with Undo
this run, and Home's project card says how many changes agents made since he last looked (`unseen`), from two small
files in the store, `tally.json`, kept up to date as each line is written, and `seen.json`, written as By an agent is
read, so Home never reads the record itself. Each write now keeps its files as they stood before and after it, by
their contents, in its run's `steps`, so one change is undone alone (`undo_changes`, `agents undo-change`): every
file it changed put back as it stood just before it, refused, nothing written, while anything has changed one of
them since, the researcher's own edit or a later change of an agent's. The op's own undo (`undo_with`) stays in the
record for agents: a board's revision restored takes back every later change on that board too, his among them, so
the page never uses it.
"""
from __future__ import annotations

import contextlib
import hashlib
import json
import os
import re
import secrets
import shutil
import sys
import tempfile
import time
import zlib
from datetime import datetime, timedelta
from pathlib import Path

try:
    import fcntl
except ImportError:  # Windows
    fcntl = None

import agent_log
import i18n
import locks
import server as srv

FILE = "idiograph-agent-changes.jsonl"
STORE = ".idiograph-restore"
# how many changes agents have made and the newest's number, and how many he had seen, for Home's line (agentreview2)
TALLY = "tally.json"
SEEN = "seen.json"
# the runs By an agent reads at a time
REVIEW_RUNS = 20
# the agents' lock's ending (see `held`)
LOCK = locks.NAME
IDLE = 30
KEEP_DAYS = 30
KEEP_RUNS = 10
WORDS_MOST = 2000
# what a restore point keeps: the workbooks and every JSON file, and of those never these, by name, wherever they
# stand: the project's History, Working together's team file, the holds file of before, and a shared copy's own
# record
TRACKED = (".xlsx", ".json")
# and in a boards file's History folder beside it, its chunks (historybuild, 16 November 2026), kept by their contents
# like any file, so a sealed chunk costs nothing again
CHUNKS = ".jsonl"
NEVER = frozenset(("idiograph-history.json", "team.json", "idiograph-holds.json", "idiograph-sent.json"))
# The list of real names (namesop, 16 November 2026, Adam: an agent adds entries on his word). Kept by restore points
# since then, so an agent's add is undone like any write: its copies stand in this store, in the project's own hidden
# `.idiograph-restore` beside the list itself, mode 600, which a shared copy (`project_pack.LEFT_OUT`), Working
# together's sync (hidden folders) and every export leave out, so the names reach nowhere the list does not
NAMES = "idiograph-names.json"
# folders never walked: archive copies, which a run only adds to, and every hidden folder, this store and Working
# together's among them
SKIP_DIRS = frozenset(("_Archive", "idiograph-recovery"))
# the one file of a hidden folder a restore point keeps (draftwithdraw, 14 December 2026): the drafts a reviewer has not
# sent, a comment's or a suggestion's, in Working together's folder (`review.DRAFTS`), so an agent's draft, its edit and
# its removal are changes of the record, undone alone or with their run. It holds nothing a teammate sends, and the
# rest of the folder, what came and what was sent, is in no restore point
DRAFTS = ".idiograph-team/drafts.json"
# A participant's Source folder, every file in it whatever its kind (undosource, 17 November 2026): the transcripts
# as given to Add transcripts or an import, the raw source workbook, memos, recordings and their offsets, so a run
# that adds a participant is undone whole. Its files are kept by their contents like the rest, but for a recording
# (`recording`) and any file over BIG bytes, which a restore point watches by its time and size alone and never
# copies, so the store stays the size of what agents change: no op writes a recording in place, a recording a run
# made is copied in as its undo takes it away, and one a run moved into the participant's _Archive (audio attach's
# --replace) is put back from there, found by its time and size. A recording is any file Idiograph plays
# (`audio.CONTENT_TYPES`, `recording`)
SOURCE = "Source"
BIG = 32 * 1024 * 1024
# a file over STREAM bytes is copied a CHUNK at a time, through a file in the system's own folder for passing files
# while it waits for its run, never held whole in memory (undosource2)
STREAM = 1024 * 1024
CHUNK = 1024 * 1024
# a copy kept in the store is deflated (restoresize, 21 November 2026), its file named `<sha>.z` with the sha of its
# bytes as they were, since the JSON files a point holds shrink to a tenth; a copy made before stands as its sha alone
PACKED = ".z"
LEVEL = 4
# what may stand in a folder a run made, once its undo has taken the run's files away, and still have it taken away:
# a lock file Idiograph writes beside a participant's files, and the Finder's own
DROPPINGS = frozenset((locks.NAME, ".DS_Store"))
# the suite's own: a check of this module names the clock
NOW = None
# and the suite's own again: its checks of Working together and the other ops only the app does drive them through the
# command line as they did before, and areas 321, 351, 357, 368 and 380 check the refusals. No agent's call has a way
# to it
ALL_OPS: bool | None = None

# The four risks an agent brings, as the head of docs/agents.md names them (agentholds, Adam, 2 November 2026, from
# Harbour's): 1, steering, it acts on text it reads, which anyone may have written. 2, speed and volume, it does in a
# minute what he does in a day. 3, no screen, it can act on the wrong thing with nobody looking. 4, standing access,
# a setting that outlives the conversation. The record and a run's undo answer 2 and 3, the ops only the app does 1
# and 4, and each route the page keeps to itself names the one it answers (area 261).
RISKS = {1: "steering", 2: "speed and volume", 3: "no screen", 4: "standing access"}

# The ops undo cannot reach (Adam, 13 November 2026, by dialog: "app only"), refused for agents with the place in
# the app that does each, nothing waiting. Sending to another person, Working together's outward ops, its keys, its
# project on the relay, and who is on the team. Settings, which are the app's and no project's, so no restore point holds
# them (Your name, the AI prompt, the AI's provider, address and model, the AI switch and keys having no op). The
# list of real names is no longer among them: since namesop (16 November 2026, Adam's word) an agent adds entries, which
# restore points reach, and since namesset the same day (Adam: "if you're not able to do it via MCP or the API, you
# should be able to") it changes and takes them off by number, each undone the same way. Removing a project from
# Idiograph stays an agent's, its folder moved to the Trash or left as it is, never deleted.
TEAM_ONLY = ("on", "set", "invite", "admit", "join", "joined", "unjoin", "cancel", "send", "remove", "lead", "board-send",
             "board-answer", "ask", "review-send", "reply", "thread", "review-done", "suggestion-answer", "restart")
SETTINGS_KEYS = ("your_name", "ai_prompt_file", "ai_prompt_default", "ai_provider", "ai_address", "ai_deployment",
                 "ai_model")


def app_only(args) -> str:
    """The line refusing an op only the app does, or "" for any other. A dry run is never refused: it writes
    nothing, and tells the agent what the app would do."""
    command, act = getattr(args, "command", None), getattr(args, "act", None)
    if command == "team" and act in TEAM_ONLY:
        return i18n.t("agentchanges.only.team")
    if (command, act) == ("project", "send"):
        return i18n.t("agentchanges.only.send")
    # marking agents' changes seen is the researcher's own (homecardbuild, 18 November 2026): it hides Home's line
    # of them, and an agent's own changes are never its to hide
    if (command, act) == ("agents", "seen"):
        return i18n.t("agentchanges.only.seen")
    if command == "settings" and act is None and any(getattr(args, k, None) not in (None, False) for k in SETTINGS_KEYS):
        return i18n.t("agentchanges.only.settings")
    return ""


# an export writes a file of its own and changes nothing of the project, so it is no change to record


# ------------------------------------------------------------------ the clock and the places

def now() -> datetime:
    return NOW() if callable(NOW) else datetime.now().astimezone()


def stamp(when: datetime | None = None) -> str:
    return (when or now()).isoformat(timespec="seconds")


def parsed(iso) -> datetime | None:
    try:
        d = datetime.fromisoformat(str(iso))
    except (TypeError, ValueError):
        return None
    return d if d.tzinfo else d.astimezone()


def one_line(text) -> str:
    return " ".join(str(text or "").split())


def record_path(root) -> Path:
    return Path(root) / FILE


def store(root) -> Path:
    return Path(root) / STORE


def held(root):
    """The agents' lock of a project, held for an agent's whole write, so two agents' writes on one project take
    turns and each one's files are read before and after it alone. It stands in the system's own folder for passing
    files, named by the project's folder, never in the project, so a write refused or writing nothing leaves the
    project exactly as it was."""
    key = hashlib.sha1(str(Path(root).resolve()).encode("utf-8")).hexdigest()[:16]
    return locks.held(Path(tempfile.gettempdir()) / f"idiograph-agents-{key}{LOCK}")


def kept_here(root) -> bool:
    """Whether a project keeps a record: every one but the two demos, which ship as they are, as History keeps none."""
    return root is not None and Path(root).is_dir() and not srv.is_demo_root(root)


# ------------------------------------------------------------------ the files

def is_memos(folder: str, name: str) -> bool:
    """Whether a file is a participant's memos file in their Source folder (`<folder>/Source/<x> - memos.txt`), which
    an agent's `names replace` writes (wordfix2, 16 November 2026), so a restore point keeps it like a workbook and
    the replace is undone byte for byte."""
    import names as names_mod
    parts = folder.split("/")
    return len(parts) == 2 and parts[1] == "Source" and bool(names_mod.MEMOS_FILE.match(name))


def in_source(rel: str) -> bool:
    """Whether a file stands in a participant's Source folder, at any depth (`<folder>/Source/...`), the folder a
    participant's own wherever it stands below the root."""
    return SOURCE in rel.split("/")[1:-1]


def watched(rel: str, st) -> bool:
    """Whether a restore point watches a file by its time and size alone, keeping no copy: a recording or a file
    over BIG bytes in a participant's Source folder."""
    return in_source(rel) and (recording(rel) or (bool(st) and int(st[1]) > BIG))


def recording(rel: str) -> bool:
    """Whether a file is a recording Idiograph plays, by its ending."""
    import audio
    return Path(rel).suffix.lower() in audio.CONTENT_TYPES


def inside(root, rel) -> bool:
    """Whether a path a run's file names stands inside the project: relative, with no `..` and no empty part, and
    still inside the project's folder once its links are followed (undosource2), so an undo never takes away,
    writes or clears anything outside it, whatever a run's file says."""
    rel = str(rel or "")
    parts = rel.split("/")
    if (not rel or rel.startswith(("/", "\\")) or "\\" in rel or re.match(r"^[A-Za-z]:", rel)
            or any(x in ("", ".", "..") for x in parts)):
        return False
    try:
        (Path(root) / rel).resolve().relative_to(Path(root).resolve())
    except (ValueError, OSError):
        return False
    return True


# A file system with coarse file times (Windows, a tick of about 15 ms, FAT's two seconds): a file rewritten to the
# same size inside the tick it was last read in keeps the time and size it had, so time and size alone call it
# unchanged. Where that may be (`COARSE`) a file read within TICK_NS of its own time is read for its contents too
# (`Marks.hashes`), and time and size that match are settled by those contents (datalows, Windows coarse file times). The
# suite sets `COARSE` to check it on any system; the Mac and Linux, whose times are fine, keep time and size alone
from file_marks import COARSE, TICK_NS, sha_of  # noqa: E402,F401  (the same pattern as gets.seen_of)


class Marks(dict):
    """What `tracked` answers: each file's time and size by its path, and under `COARSE` the sha of each file whose
    time was within TICK_NS of the reading, and of each a reading before named (`since`), in `hashes`."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.hashes: dict = {}


def tracked(root, since: "Marks | None" = None) -> Marks:
    """Every file a restore point keeps or watches, by its path from the root with forward slashes, with its time
    and size: the workbooks and the JSON files, never NEVER's, and every file in a participant's Source folder
    (`in_source`), memos and the transcripts as given among them, under no hidden folder nor an _Archive. Where file
    times are coarse (`COARSE`) the contents' sha too of a file changed within a tick of the reading and of one
    `since`, an earlier reading, took the sha of, so a rewrite of the same size inside one tick is told from none."""
    root = Path(root)
    out = Marks()
    for here, dirs, files in os.walk(root):
        dirs[:] = sorted(d for d in dirs if not d.startswith(".") and d not in SKIP_DIRS)
        folder = Path(here).relative_to(root).as_posix()
        for name in files:
            if name.startswith((".", "~$")) or name in NEVER:
                continue
            if not (name.lower().endswith(TRACKED) or (name.endswith(CHUNKS) and here.endswith(".history"))
                    or in_source(f"{folder}/{name}")):
                continue
            path = Path(here) / name
            try:
                st = path.stat()
            except OSError:
                continue
            rel = path.relative_to(root).as_posix()
            out[rel] = [st.st_mtime_ns, st.st_size]
            if COARSE and not watched(rel, out[rel]) and (
                    abs(time.time_ns() - st.st_mtime_ns) <= TICK_NS or (since is not None and rel in since.hashes)):
                got = sha_of(path)
                if got is not None:
                    out.hashes[rel] = got
    # the drafts file, in the hidden team folder the walk never enters
    try:
        st = (root / DRAFTS).stat()
    except OSError:
        return out
    out[DRAFTS] = [st.st_mtime_ns, st.st_size]
    if COARSE and (abs(time.time_ns() - st.st_mtime_ns) <= TICK_NS or (since is not None and DRAFTS in since.hashes)):
        got = sha_of(root / DRAFTS)
        if got is not None:
            out.hashes[DRAFTS] = got
    return out


def moved(before: dict, after: dict) -> list:
    """The files that differ between two readings, made, changed or gone, sorted. Where file times are coarse
    (`COARSE`) a file whose time and size match in both readings is told apart by the contents' sha both took, when
    both did (see `tracked`)."""
    out = {f for f in set(before) | set(after) if before.get(f) != after.get(f)}
    then, now = getattr(before, "hashes", None), getattr(after, "hashes", None)
    if COARSE and then and now:
        out |= {f for f in set(then) & set(now) if then[f] != now[f]}
    return sorted(out)


def folders(root) -> list:
    """Every folder of the project as it stands, by its path from the root, the hidden folders and _Archive not
    walked, so a run's undo knows the folders it made (undosource)."""
    root = Path(root)
    out = []
    for here, dirs, _files in os.walk(root):
        dirs[:] = sorted(d for d in dirs if not d.startswith(".") and d not in SKIP_DIRS)
        rel = Path(here).relative_to(root).as_posix()
        if rel != ".":
            out.append(rel)
    return out


def clear_folders(root, gone, then) -> list:
    """The folders an undo left empty taken away where the run made them, those not there as it began (`then`),
    the participant's own folder too when the run made it: only the folders a file the undo took away stood in, and
    those above them up to the first that was there before, each holding nothing but DROPPINGS once the files are
    gone, deepest first (undosource2). So a folder the researcher made inside one of them after the run stays,
    holding a file or not, and with it every folder above it. Nothing outside the project is touched. A run from
    before undosource, with no folders kept, leaves every folder. Answers the folders taken away."""
    if then is None:
        return []
    then = set(then)
    chain = set()
    for f in gone:
        if not inside(root, f):
            continue
        parts = f.split("/")[:-1]
        for i in range(len(parts), 0, -1):
            rel = "/".join(parts[:i])
            if rel in then:
                break
            chain.add(rel)
    out = []
    for rel in sorted(chain, key=lambda r: (-r.count("/"), r)):
        here = Path(root) / rel
        if here.is_symlink() or not here.is_dir() or not inside(root, rel):
            continue
        try:
            names = os.listdir(here)
        except OSError:
            continue
        if not all(n in DROPPINGS and (here / n).is_file() and not (here / n).is_symlink() for n in names):
            continue
        try:
            for n in names:
                (here / n).unlink()
            os.rmdir(here)
        except OSError:
            # a lock another process holds open, on Windows: the folder stays, tried again once the locks are let go
            continue
        out.append(rel)
    return out


def archived(root, rel: str, stat) -> Path | None:
    """A watched file a run took away that its participant's _Archive holds, found there by the time and size it had
    (a move keeps both): a recording audio attach's --replace kept there, so a run's undo puts it back."""
    parts = rel.split("/")
    if not stat or not in_source(rel):
        return None
    case = parts[:parts.index(SOURCE, 1)]
    for here, _dirs, files in os.walk(Path(root).joinpath(*case) / "_Archive"):
        for name in sorted(files):
            path = Path(here) / name
            try:
                st = path.stat()
            except OSError:
                continue
            if [st.st_mtime_ns, st.st_size] == list(stat):
                return path
    return None


def objects(root) -> Path:
    return store(root) / "objects"


def object_path(root, sha) -> Path | None:
    """Where a copy kept by its contents stands in the store, or None when the store lacks it: a copy made before
    restoresize (21 November 2026) stands as its sha, whole, and one made since as `<sha>.z`, deflated (`PACKED`)."""
    if not sha:
        return None
    for name in (sha, sha + PACKED):
        path = objects(root) / name
        if path.is_file():
            return path
    return None


def deflated(path: Path) -> bool:
    """Whether a path is a deflated copy in a store, never an _Archive file that happens to end `.z`."""
    path = Path(path)
    return path.name.endswith(PACKED) and path.parent.name == "objects" and path.parent.parent.name == STORE


def read_object(path: Path) -> bytes:
    """A kept copy's bytes, inflated when it is a `.z` one: OSError when it does not inflate to the sha it is named
    for (cut short, empty or corrupt)."""
    data = Path(path).read_bytes()
    if not deflated(path):
        return data
    try:
        out = zlib.decompress(data)
    except zlib.error as exc:
        raise OSError(str(exc)) from exc
    if hashlib.sha256(out).hexdigest() != Path(path).name[:-len(PACKED)]:
        raise OSError("a kept copy does not hold the bytes it is named for")
    return out


def sound(path) -> bool:
    """Whether a kept copy can be put back: a whole copy, or a `.z` one that inflates to its end and to the sha it is
    named for, read a CHUNK at a time."""
    if path is None:
        return False
    try:
        if not deflated(path):
            return Path(path).is_file()
        copy_object(path, None)
    except (OSError, zlib.error):
        return False
    return True


def copy_object(src: Path, tmp: Path | None) -> None:
    """A kept copy (or an _Archive file) written to `tmp`, a `.z` copy inflated a CHUNK at a time, never whole in
    memory, its inflated bytes hashed as they go: OSError, with the temporary file taken away, when the copy stops
    short of the end of its stream or does not hold the sha it is named for, so a cut copy is never put back as a
    file. With no `tmp` it only checks."""
    if not deflated(src):
        shutil.copyfile(src, tmp)
        return
    inflate = zlib.decompressobj()
    digest = hashlib.sha256()
    try:
        with open(src, "rb") as given, (open(tmp, "wb") if tmp is not None else contextlib.nullcontext()) as out:
            while True:
                piece = given.read(CHUNK)
                if not piece:
                    break
                got = inflate.decompress(piece)
                digest.update(got)
                if out is not None:
                    out.write(got)
            got = inflate.flush()
            digest.update(got)
            if out is not None:
                out.write(got)
        if not inflate.eof or digest.hexdigest() != Path(src).name[:-len(PACKED)]:
            raise OSError("a kept copy is cut short or does not hold the bytes it is named for")
    except (OSError, zlib.error) as exc:
        if tmp is not None:
            with contextlib.suppress(OSError):
                Path(tmp).unlink()
        raise OSError(str(exc)) from exc


def read_in(root, rel: str) -> tuple[bytes, list] | None:
    """A file's bytes and the time and size it had as it was read, read again when it changed under the read. None
    when it cannot be read."""
    path = Path(root) / rel
    for _ in range(3):
        try:
            st = path.stat()
            data = path.read_bytes()
            again = path.stat()
        except OSError:
            return None
        if (st.st_mtime_ns, st.st_size) == (again.st_mtime_ns, again.st_size):
            break
    return data, [again.st_mtime_ns, again.st_size]


def keep(root, sha: str, data) -> None:
    """A copy kept by its contents in the store, once whatever its name (raw or deflated): its bytes, or a copy
    waiting in a folder for passing files (`stream_out`, already deflated), moved in, or let go when the store holds
    that copy already. Written as `<sha>.z`."""
    target = objects(root) / (sha + PACKED)
    held = object_path(root, sha)
    if held is not None and sound(held):
        if isinstance(data, Path):
            data.unlink(missing_ok=True)
        return
    if held is not None:
        # a copy cut short, by a power loss before it reached the disk, is written again
        with contextlib.suppress(OSError):
            held.unlink()
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_name(f".{sha}.{secrets.token_hex(4)}")
    try:
        if isinstance(data, Path):
            shutil.move(str(data), str(tmp))
            os.chmod(tmp, 0o600)
        else:
            # read by its owner alone, as the list of names it may be a copy of is (namesop)
            fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            with os.fdopen(fd, "wb") as fh:
                fh.write(zlib.compress(data, LEVEL))
                fh.flush()
                os.fsync(fh.fileno())
        os.replace(tmp, target)
    finally:
        with contextlib.suppress(OSError):
            tmp.unlink()


def stream_out(path: Path, folder: Path) -> tuple[str, list, Path] | None:
    """A file copied into `folder` a CHUNK at a time as its sha256 is read, never whole in memory (undosource2):
    its sha, the time and size it had, and the copy, mode 600, written to the disk. None, and no copy left, when it
    cannot be read, the disk is full, or it changed while it was read."""
    tmp = Path(folder) / f".idiograph-copy-{secrets.token_hex(8)}"
    try:
        Path(folder).mkdir(parents=True, exist_ok=True)
        st = path.stat()
        digest = hashlib.sha256()
        deflate = zlib.compressobj(LEVEL)
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "wb") as out, open(path, "rb") as src:
            while True:
                piece = src.read(CHUNK)
                if not piece:
                    break
                digest.update(piece)
                out.write(deflate.compress(piece))
            out.write(deflate.flush())
            out.flush()
            os.fsync(out.fileno())
        again = path.stat()
        if (st.st_mtime_ns, st.st_size) != (again.st_mtime_ns, again.st_size):
            raise OSError("changed while it was read")
    except OSError:
        with contextlib.suppress(OSError):
            tmp.unlink()
        return None
    return digest.hexdigest(), [again.st_mtime_ns, again.st_size], tmp


def keep_file(root, rel: str) -> tuple[str, list] | None:
    """A file of the project kept by its contents in the store before an undo takes it away or writes over it,
    streamed (undosource2): its sha and the time and size it had, or None when it could not be kept, unreadable,
    changed while it was read, or the disk full."""
    try:
        got = stream_out(Path(root) / rel, objects(root))
        if got is None:
            return None
        keep(root, got[0], got[2])
    except OSError:
        return None
    return got[0], got[1]


def let_go(run: dict) -> None:
    """A run never kept: the copies it held waiting in the folder for passing files taken away."""
    for data in (run.pop("_pending", None) or {}).values():
        if isinstance(data, Path):
            with contextlib.suppress(OSError):
                data.unlink()


def put_back(tmp: Path, data: bytes, rel: str) -> None:
    """A file an undo puts back written to its temporary name, the list of names made mode 600 from its first byte,
    as the list's own write makes it, so it is never readable by others on the way (namesop)."""
    if rel.split("/")[-1] != NAMES:
        tmp.write_bytes(data)
        return
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "wb") as fh:
        fh.write(data)
    with contextlib.suppress(OSError):
        os.chmod(tmp, 0o600)


def secret_words(root, args=None) -> list[str]:
    """The words no agent's request may keep as the record, History or the agent log write it (namesop): every
    spelling and except phrase of the project's list of names, and those an op was given (`args.secret_words`,
    `names add`'s), longest first."""
    import names as names_mod
    words = set(str(w) for w in (getattr(args, "secret_words", None) or ()) if str(w).strip())
    if root is not None:
        for e in names_mod.entries_at(root):
            words.update(e.get("real") or [])
            words.update(e.get("except") or [])
    return sorted({w.strip() for w in words if w.strip()}, key=len, reverse=True)


def hide_request(root, args) -> None:
    """An agent's request with the project's real names taken out before anything writes it (namesop): `args.note`
    rewritten in place, and `args.secret_words` holding the words, for the agent log's refusals to take out too."""
    words = secret_words(root, args)
    args.secret_words = words
    if getattr(args, "note_raw", None) is None:
        # his words as given, kept in memory alone, so a longer name given later is taken out whole
        args.note_raw = getattr(args, "note", None) or ""
    if words and getattr(args, "note", None):
        args.note = agent_log.hidden_words(args.note_raw, words)


def copy_in(root, rel: str) -> tuple[str, list] | None:
    """A file kept by its contents in the store, and its sha and the time and size it had as it was read."""
    got = read_in(root, rel)
    if got is None:
        return None
    sha = hashlib.sha256(got[0]).hexdigest()
    keep(root, sha, got[0])
    return sha, got[1]


# ------------------------------------------------------------------ the runs

def runs_dir(root) -> Path:
    return store(root) / "runs"


def run_path(root, rid: str) -> Path:
    return runs_dir(root) / f"{rid}.json"


def load_run(root, rid: str) -> dict | None:
    try:
        data = json.loads(run_path(root, rid).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) and data.get("id") == rid else None


def save_run(root, run: dict) -> None:
    path = run_path(root, run["id"])
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.{secrets.token_hex(4)}")
    tmp.write_text(json.dumps(run, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    locks.replace(tmp, path)


def all_runs(root) -> list[dict]:
    """Every run the store keeps, the newest started last."""
    out = []
    try:
        names = sorted(runs_dir(root).glob("r*.json"))
    except OSError:
        return []
    for f in names:
        run = load_run(root, f.stem)
        if run is not None:
            out.append(run)
    return sorted(out, key=lambda r: (str(r.get("started") or ""), number(r["id"])))


def number(rid: str) -> int:
    m = re.fullmatch(r"r(\d+)", str(rid or ""))
    return int(m.group(1)) if m else 0


def next_id(root) -> str:
    """The next run's id, r1, r2, never one given before, though its run is gone."""
    index = store(root) / "index.json"
    try:
        n = int(json.loads(index.read_text(encoding="utf-8")).get("next") or 1)
    except (OSError, ValueError, TypeError, AttributeError):
        n = 1
    n = max([n] + [number(r["id"]) + 1 for r in all_runs(root)])
    index.parent.mkdir(parents=True, exist_ok=True)
    tmp = index.with_name(f".index.{secrets.token_hex(4)}")
    tmp.write_text(json.dumps({"next": n + 1}) + "\n", encoding="utf-8", newline="\n")
    locks.replace(tmp, index)
    return f"r{n}"


def session_of(args) -> tuple[str, bool]:
    """The session an agent's write belongs to, and whether it is named outright: the MCP connection's, the
    `--run` the command line was given, or the command line's tool, whose writes within IDLE minutes are one run."""
    given = one_line(getattr(args, "run", "") or "")
    if given:
        return f"run:{given}", True
    session = one_line(getattr(args, "session", "") or "")
    if session:
        return session, False
    tool = one_line(getattr(args, "tool", "") or "").lower()
    return f"cli:{tool}", False


def current_run(root, args) -> dict | None:
    """The run this write belongs to, or None for a new one: a `--run` naming a run's id, r4, or its session, or the
    session's latest run while its last write was within IDLE minutes. A run that renamed a participant's folder is
    closed (`rename_run`) and is never one."""
    key, named = session_of(args)
    runs = all_runs(root)
    given = one_line(getattr(args, "run", "") or "")
    by_id = next((r for r in runs if r["id"].lower() == given.lower()), None) if given else None
    if by_id is not None and not by_id.get("undone") and not by_id.get("closed"):
        return by_id
    # a run a participant's folder rename closed takes no further write: the next starts a run of its own
    mine = [r for r in runs if r.get("key") == key and not r.get("undone") and not r.get("undoes")
            and not r.get("undoes_changes") and not r.get("closed")]
    if not mine:
        return None
    last = mine[-1]
    if named:
        return last
    when = parsed(last.get("last"))
    return last if when is not None and now() - when <= timedelta(minutes=IDLE) else None


def point(root) -> tuple[dict, dict]:
    """The project's tracked files as they stand, each by its contents' sha, a file unchanged since an earlier point
    taking that point's copy with no read, and the copies the store lacks, held in memory until the run is kept
    (`keep_run`), so a run whose first op writes nothing leaves nothing behind."""
    known = {}
    for run in all_runs(root):
        for rel, e in (run.get("point") or {}).items():
            if isinstance(e, dict) and e.get("sha"):
                known[(rel, tuple(e.get("stat") or ()))] = e["sha"]
    out, pending = {}, {}
    for rel, st in tracked(root).items():
        if watched(rel, st):
            # a recording or a large file in Source, by its time and size alone (undosource)
            out[rel] = {"sha": None, "stat": st}
            continue
        sha = known.get((rel, tuple(st)))
        if sha and object_path(root, sha) is not None and not (COARSE and sha_of(Path(root) / rel) != sha):
            # where file times are coarse a copy the time and size name is the file's only when its contents say so
            out[rel] = {"sha": sha, "stat": st}
            continue
        if st[1] > STREAM:
            # a large file waits as a copy in the system's folder for passing files, never in memory (undosource2)
            got = stream_out(Path(root) / rel, Path(tempfile.gettempdir()))
            if got is not None:
                out[rel] = {"sha": got[0], "stat": got[1]}
                if got[0] in pending:
                    got[2].unlink(missing_ok=True)
                else:
                    pending[got[0]] = got[2]
            continue
        got = read_in(root, rel)
        if got is not None:
            sha = hashlib.sha256(got[0]).hexdigest()
            out[rel] = {"sha": sha, "stat": got[1]}
            pending[sha] = got[0]
    return out, pending


def new_run(root, args, via: str, agent: str, undoes: str = "") -> dict:
    """A new run with its restore point, the files as they stand before its first write, kept nowhere yet: no id and
    its copies in memory until `keep_run`."""
    key, _named = session_of(args) if not undoes else (f"undo:{undoes}", True)
    at = stamp()
    files, pending = point(root)
    run = {"id": "", "key": key, "via": via, "agent": agent, "started": at, "last": at, "point": files,
           "folders": folders(root), "changed": [], "made": [], "foreign": [], "changes": 0, "_pending": pending}
    run["after"] = {rel: e["stat"] for rel, e in files.items()}
    if undoes:
        run["undoes"] = undoes
    return run


def keep_run(root, run: dict) -> dict:
    """A new run kept once it has written: old points let go first, its copies written and its id given."""
    tidy(root, run)
    for sha, data in (run.pop("_pending", None) or {}).items():
        keep(root, sha, data)
    run["id"] = next_id(root)
    save_run(root, run)
    return run


def sweep(root, kept: list) -> None:
    """Every copy in the store that no kept run names taken away."""
    named = {e.get("sha") for r in kept for e in (r.get("point") or {}).values() if isinstance(e, dict)}
    named |= {sha for r in kept for sha in (r.get("kept_made") or {}).values()}
    # and each change's own copies, before and after it (agentreview2)
    named |= {s.get(k) for r in kept for step in (r.get("steps") or {}).values() if isinstance(step, dict)
              for s in step.values() if isinstance(s, dict) for k in ("before", "after")}
    try:
        for f in objects(root).iterdir():
            held = f.name[:-len(PACKED)] if f.name.endswith(PACKED) else f.name
            if f.is_file() and not f.name.startswith(".") and held not in named:
                f.unlink()
    except OSError:
        pass


SHA_NAME = re.compile(r"[0-9a-f]{64}\Z")
# a temporary file compact left when it was killed: `.<sha>.<8 hex>`
STRAY = re.compile(r"\.[0-9a-f]{64}\.[0-9a-f]{8}\Z")


def durable(fd: int) -> None:
    """The file's bytes on the drive itself: on macOS fsync leaves them in the drive's cache, so F_FULLFSYNC, and
    fsync where that is missing or fails."""
    full = getattr(fcntl, "F_FULLFSYNC", None) if fcntl else None
    if full is not None:
        try:
            fcntl.fcntl(fd, full)
            return
        except OSError:
            pass
    os.fsync(fd)


def deflate_copy(src: Path, sha: str, tmp: Path | None) -> int | None:
    """A whole kept copy `src` deflated a CHUNK at a time into `tmp` (mode 600, fsynced), its bytes hashed as they go:
    the deflated size, or None, nothing left at `tmp`, when the bytes are not the ones `sha` names or cannot be read.
    With no `tmp` it only measures what the deflated copy would take."""
    digest = hashlib.sha256()
    pack = zlib.compressobj(LEVEL)
    size = 0
    out = None
    try:
        if tmp is not None:
            out = os.fdopen(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "wb")
        with open(src, "rb") as given:
            while True:
                piece = given.read(CHUNK)
                if not piece:
                    break
                digest.update(piece)
                got = pack.compress(piece)
                size += len(got)
                if out is not None:
                    out.write(got)
        got = pack.flush()
        size += len(got)
        if out is not None:
            out.write(got)
            out.flush()
            durable(out.fileno())
        if digest.hexdigest() != sha:
            raise OSError("a kept copy does not hold the bytes it is named for")
    except OSError:
        size = None
    finally:
        if out is not None:
            out.close()
    if size is None and tmp is not None:
        with contextlib.suppress(OSError):
            Path(tmp).unlink()
    return size


def inflates_to(path: Path, sha: str) -> bool:
    """Whether a file, deflated, inflates to its end and to the bytes `sha` names, read a CHUNK at a time."""
    inflate = zlib.decompressobj()
    digest = hashlib.sha256()
    try:
        with open(path, "rb") as given:
            while True:
                piece = given.read(CHUNK)
                if not piece:
                    break
                digest.update(inflate.decompress(piece))
        digest.update(inflate.flush())
    except (OSError, zlib.error):
        return False
    return inflate.eof and digest.hexdigest() == sha


def store_bytes(root) -> int:
    """What the copies in a project's store take, in bytes."""
    total = 0
    try:
        for f in objects(root).iterdir():
            if f.is_file() and not f.name.startswith("."):
                total += f.stat().st_size
    except OSError:
        pass
    return total


def compact(root, dry_run: bool = False) -> dict:
    """`restore compact` (compact, 21 November 2026): each copy in the project's store that stands whole, named by its
    sha, turned into the deflated `<sha>.z` that restoresize keeps new copies as. A copy at a time, under the agents'
    lock so no run writes or undoes beside it: the bytes are checked to be those the name is the sha of, deflated to
    a temporary file in the store, fsynced, checked to inflate to exactly that sha, renamed into place (over a `.z`
    that did not check out, if one stands), and only then is the whole copy taken away. A copy that does not check
    out stays as it is and is counted in `left`. A `.z` that checks out beside a whole copy of the same sha takes the
    whole one away. No copy any run names is ever taken away without its deflated twin standing checked, and none
    is ever written but as that twin. With `dry_run` nothing is written, no lock is taken and no temporary file is
    made: what would happen is counted and measured. It answers counts and bytes alone, never a file's name or
    words."""
    folder = objects(root)
    before = store_bytes(root)
    answer = {"packed": 0, "left": 0, "failed": 0, "already": 0, "bytes_before": before, "bytes_after": before,
              "busy": False}
    try:
        names = sorted(f.name for f in folder.iterdir() if f.is_file() and not f.name.startswith("."))
    except OSError:
        return answer
    answer["already"] = sum(1 for n in names if n.endswith(PACKED))
    estimate = before
    if not dry_run:
        # a temporary file a killed compact left behind
        try:
            with held(root):
                for f in folder.iterdir():
                    if STRAY.match(f.name):
                        with contextlib.suppress(OSError):
                            f.unlink()
        except locks.WorkbookError as exc:
            if getattr(exc, "code", "") != "busy":
                raise
            answer["busy"] = True
            return answer
    for name in names:
        if not SHA_NAME.match(name):
            continue
        path = folder / name
        twin = folder / (name + PACKED)
        try:
            size = path.stat().st_size
        except OSError:
            continue
        if dry_run:
            if twin.is_file() and sound(twin):
                new = 0
            else:
                new = deflate_copy(path, name, None)
            if new is None:
                answer["left"] += 1
            else:
                answer["packed"] += 1
                estimate += new - size
            continue
        try:
            with held(root):
                if not path.is_file():
                    continue
                if not (twin.is_file() and sound(twin)):
                    tmp = folder / f".{name}.{secrets.token_hex(4)}"
                    try:
                        if deflate_copy(path, name, tmp) is None or not inflates_to(tmp, name):
                            answer["left"] += 1
                            continue
                        os.replace(tmp, twin)
                    except OSError:
                        answer["failed"] += 1
                        continue
                    finally:
                        with contextlib.suppress(OSError):
                            tmp.unlink()
                    with contextlib.suppress(OSError, AttributeError):
                        fd = os.open(folder, os.O_RDONLY)
                        try:
                            durable(fd)
                        finally:
                            os.close(fd)
                try:
                    path.unlink()
                except OSError:
                    answer["failed"] += 1
                    continue
                answer["packed"] += 1
        except locks.WorkbookError as exc:
            if getattr(exc, "code", "") != "busy":
                raise
            # another write holds the project: stop here with the counts so far, a run again finishes
            answer["busy"] = True
            break
    answer["bytes_after"] = estimate if dry_run else store_bytes(root)
    return answer


def tidy(root, new: dict | None = None) -> None:
    """Restore points older than KEEP_DAYS days after their run's last write let go, the last KEEP_RUNS kept
    whatever their age, and every copy no point names taken away, the `new` run's own among those named."""
    runs = all_runs(root)
    edge = now() - timedelta(days=KEEP_DAYS)
    keep_ids = {r["id"] for r in runs[-KEEP_RUNS:]}
    kept = []
    for r in runs:
        when = parsed(r.get("last"))
        if r["id"] in keep_ids or (when is not None and when > edge):
            kept.append(r)
            continue
        try:
            run_path(root, r["id"]).unlink()
        except OSError:
            pass
    if len(kept) < len(runs):
        sweep(root, kept + ([new] if new else []))


# ------------------------------------------------------------------ what a file is, as a line says it

ROOT_KINDS = {"idiograph-project.json": "project", "idiograph-gets.json": "gets", "idiograph-lgets.json": "lgets",
              NAMES: "names",
              "idiograph-trajectories.json": "trajectories", "idiograph-codes.json": "codes"}
# each kind's words, by its key in full
KIND_SAID = {"project": lambda: i18n.t("agentchanges.kind.project"), "gets": lambda: i18n.t("agentchanges.kind.gets"),
             "lgets": lambda: i18n.t("agentchanges.kind.lgets"),
             "trajectories": lambda: i18n.t("agentchanges.kind.trajectories"),
             "codes": lambda: i18n.t("agentchanges.kind.codes"),
             "names": lambda: i18n.t("agentchanges.kind.names"),
             "drafts": lambda: i18n.t("agentchanges.kind.drafts"),
             "project_files": lambda: i18n.t("agentchanges.kind.project_files")}
PART_SAID = {"transcript": lambda: i18n.t("agentchanges.part.transcript"),
             "boards": lambda: i18n.t("agentchanges.part.boards"),
             "working": lambda: i18n.t("agentchanges.part.working"),
             "memos": lambda: i18n.t("agentchanges.part.memos"),
             "source": lambda: i18n.t("agentchanges.part.source")}


def case_names(p) -> dict:
    """Each participant's folder by its name, their pseudonym as every line names them."""
    import gets as gets_mod
    import workbook as wb_mod
    out = {}
    for b in getattr(p, "books", None) or []:
        try:
            out[wb_mod.case_folder(Path(b["workbook"])).name] = gets_mod.who(str(b["case"]))
        except (KeyError, TypeError, ValueError):
            continue
    return out


def kind_of(rel: str, names: dict) -> tuple[str, str]:
    """A file as a line says it: its kind and whose, ("boards", "Juno"), ("gets", ""), never its folder's second
    name."""
    parts = rel.split("/")
    if rel == DRAFTS:
        return "drafts", ""
    if len(parts) == 1:
        return ROOT_KINDS.get(parts[0], "project_files"), ""
    # a root boards file's History, `idiograph-gets.history/<chunk>`, is that file's kind
    if len(parts) == 2 and parts[0].endswith(".history"):
        return ROOT_KINDS.get(parts[0][:-len(".history")] + ".json", "project_files"), ""
    import gets as gets_mod
    who = names.get(parts[0]) or gets_mod.who(srv.display_case(parts[0]))
    name = parts[-1].lower()
    if name.endswith(".xlsx"):
        return "transcript", who
    if is_memos("/".join(parts[:-1]), parts[-1]):
        return "memos", who
    if in_source(rel):
        # a transcript as given, a recording and its offset, in the participant's Source folder (undosource)
        return "source", who
    if re.search(r"\.(themes(-t\d+)?|lpets|own)[^/]*\.json$", name) or "themes" in name \
            or (len(parts) > 2 and parts[-2].endswith(".history")):
        return "boards", who
    return "working", who


def said_files(rels, names: dict) -> str:
    """The files said in one line, "Juno's boards and transcript and the GETs", each kind once."""
    import formats
    whose: dict = {}
    for rel in rels:
        kind, who = kind_of(rel, names)
        whose.setdefault(who, [])
        if kind not in whose[who]:
            whose[who].append(kind)
    parts = []
    for who, kinds in whose.items():
        if who:
            parts.append(i18n.t("agentchanges.whose", who=who,
                                what=formats.list_words([PART_SAID[k]() for k in kinds])))
        else:
            parts += [KIND_SAID[k]() for k in kinds]
    return formats.list_words(parts)


def changed_line(changed: list, made: list, names: dict) -> str:
    """What a write changed, in a line by its files: "Juno's boards changed.", "Rowan's transcript made." or
    nothing changed in the project's files."""
    # a History chunk a write began is part of the board it changed, not a file made (asidefix, 17 November 2026)
    made = [f for f in made if not any(part.endswith(".history") for part in f.split("/")[:-1])]
    made_set = set(made)
    old = [f for f in changed if f not in made_set]
    lines = []
    if old:
        lines.append(i18n.t("agentchanges.changed", what=said_files(old, names)))
    if made:
        lines.append(i18n.t("agentchanges.made", what=said_files(made, names)))
    return " ".join(lines) or i18n.t("agentchanges.no_files")


# ------------------------------------------------------------------ the record

def target_of(args, answer: dict) -> dict:
    """What an op worked on, by name: the participant, the board, the sheet and the row, the timepoint, never a
    participant's words."""
    import cli
    answer = answer if isinstance(answer, dict) else {}
    out = {}
    who = answer.get("case") if isinstance(answer.get("case"), str) else None
    who = who or getattr(args, "case", None) or getattr(args, "lpets", None)
    if who:
        out["case"] = cli.scrub(one_line(who))
    if args.command in ("board", "gets"):
        board = getattr(args, "board", None) or (answer.get("name") if isinstance(answer.get("name"), str) else None)
        if isinstance(answer.get("board"), str):
            board = board or answer["board"]
        if board:
            out["board"] = one_line(board)
        if args.command == "gets" and not getattr(args, "lpets", None):
            out["gets"] = True
    # `rows` the passages turn skip names, 12,15,20-22 (leaveout, 16 November 2026)
    for k in ("sheet", "row", "rows", "timepoint"):
        v = getattr(args, k, None)
        if v not in (None, ""):
            out[k] = v if isinstance(v, int) else one_line(v)
    return out


def undo_of(args, answer: dict, rid: str) -> dict:
    """How to undo a change: its run's restore point always, and the op's own undo where it answered one, a board's
    revision made, the workbook copy kept, a replace's or an assignment's or a trim's undo id."""
    import cli
    answer = answer if isinstance(answer, dict) else {}
    out = {"run": rid, "command": f"idiograph agents undo-run {rid}" if rid else ""}
    key = (args.command, getattr(args, "act", None))
    case = answer.get("case") if isinstance(answer.get("case"), str) else getattr(args, "case", None)
    if key == ("transcript", "replace") and answer.get("batch"):
        out.update(batch=str(answer["batch"]), own=f"idiograph transcript replace-undo {answer['batch']}")
    elif key in (("turn", "assign"), ("turn", "trim")) and answer.get("id") and case:
        out.update(id=str(answer["id"]), own=f"idiograph turn {key[1]}-undo {cli.quoted_arg(case)} {answer['id']}")
    if isinstance(answer.get("backup"), str) and answer["backup"]:
        out["copy"] = cli.scrub(Path(answer["backup"]).name)
    rev = answer.get("revision")
    if isinstance(rev, dict) and rev.get("id"):
        out["revision"] = str(rev["id"])
        # and its hash, so its restore takes that revision and no other given its id since (historybuild)
        if rev.get("hash"):
            out["hash"] = str(rev["hash"])
    if args.command == "codes" and key[1] not in ("undo", "redo", "list", "show"):
        out["own"] = "idiograph codes undo"
    return out


def append(root, entry: dict) -> dict:
    """One change into the record, its id the next, under the store's lock the caller holds."""
    path = record_path(root)
    held_now = read(root)
    n = max([change_number(e.get("id")) for e in held_now] + [0])
    entry = dict({"id": f"c{n + 1}"}, **entry)
    with open(path, "a", encoding="utf-8", newline="\n") as fh:
        fh.write(json.dumps(entry, ensure_ascii=False) + "\n")
    write_tally(root, held_now + [entry])
    return entry


def change_number(cid) -> int:
    m = re.fullmatch(r"c(\d+)", str(cid or ""))
    return int(m.group(1)) if m else 0


def by_agent(e: dict) -> bool:
    """Whether a line of the record is an agent's change, not an undo pressed in the app (agentreview2)."""
    return str(e.get("via") or "") != "app"


def small(path: Path) -> dict | None:
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def write_small(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.{secrets.token_hex(4)}")
    tmp.write_text(json.dumps(data) + "\n", encoding="utf-8", newline="\n")
    locks.replace(tmp, path)


def tally_of(entries: list) -> dict:
    """How many changes agents made and the newest change's number, from the record's lines."""
    return {"agents": sum(1 for e in entries if by_agent(e)),
            "last": max([change_number(e.get("id")) for e in entries] + [0])}


def write_tally(root, entries: list) -> dict:
    tally = tally_of(entries)
    write_small(store(root) / TALLY, tally)
    return tally


def unseen(root, keep: bool = True) -> int:
    """How many changes agents made since he last looked at By an agent, for Home's line: two small files read,
    never the record, and a project with no record nothing read at all. A record from before the tally is counted
    once and its tally kept, and with `keep` false (a dry run's count) counted and never kept."""
    if root is None or not record_path(root).is_file():
        return 0
    tally = small(store(root) / TALLY)
    if tally is None:
        tally = write_tally(root, read(root)) if keep else tally_of(read(root))
    seen = small(store(root) / SEEN) or {}
    try:
        return max(0, int(tally.get("agents") or 0) - int(seen.get("agents") or 0))
    except (TypeError, ValueError):
        return 0


def mark_seen(root) -> dict:
    """Every change in the record so far seen, as By an agent shows them: Home's line goes, and New with it."""
    tally = small(store(root) / TALLY) or write_tally(root, read(root))
    seen = {"agents": int(tally.get("agents") or 0), "last": int(tally.get("last") or 0), "at": stamp()}
    write_small(store(root) / SEEN, seen)
    return seen


def read(root) -> list[dict]:
    """Every change the record keeps, oldest first, a line that cannot be read passed over."""
    try:
        lines = record_path(root).read_text(encoding="utf-8").splitlines()
    except OSError:
        return []
    out = []
    for line in lines:
        try:
            e = json.loads(line)
        except ValueError:
            continue
        if isinstance(e, dict):
            out.append(e)
    return out


def take_out(root, cid: str) -> None:
    """A change taken back out of the record, for an op that failed after its line was written first."""
    kept = [e for e in read(root) if e.get("id") != cid]
    path = record_path(root)
    tmp = path.with_name(f".{path.name}.{secrets.token_hex(4)}")
    tmp.write_text("".join(json.dumps(e, ensure_ascii=False) + "\n" for e in kept), encoding="utf-8", newline="\n")
    locks.replace(tmp, path)
    if store(root).is_dir():
        write_tally(root, kept)


def names_said(args, answer) -> str:
    """What a names set or names remove changed, for the record's line and By an agent: the entry's number and the
    fields by their names alone, never a word of the list (namesset review), "" for any other op."""
    key = (args.command, getattr(args, "act", None))
    answer = answer if isinstance(answer, dict) else {}
    if key == ("names", "set") and isinstance(answer.get("changed"), dict) and answer.get("entry"):
        changed = answer["changed"]
        fields = []
        if "for" in changed:
            fields.append(i18n.t("names.record_field.for"))
        if "to" in changed:
            fields.append(i18n.t("names.record_field.to"))
        if "real" in changed:
            fields.append(i18n.t("names.record_field.real"))
        if "except" in changed:
            fields.append(i18n.t("names.record_field.except"))
        return i18n.t("names.record_set", entry=int(answer["entry"]), fields=", ".join(fields))
    if key == ("names", "remove") and isinstance(answer.get("gone"), list) and answer["gone"]:
        nums = [str(int(g["entry"])) for g in answer["gone"] if isinstance(g, dict) and g.get("entry")]
        return i18n.t("names.record_remove", entries=", ".join(nums))
    return ""


def entry_for(p, args, run: dict, answer, changed: list, made: list) -> dict:
    request = agent_log.hidden_words(one_line(getattr(args, "note", "")), getattr(args, "secret_words", ()))
    if args.command == "names" and request:
        # a names op's whole request kept as "…", as the agent log keeps it, since it may hold a name typed in it
        # alone (namesfix2)
        request = "…"
    entry = {"at": stamp(), "run": run["id"], "via": run.get("via") or "cli", "agent": run.get("agent") or "",
             "request": request[:WORDS_MOST],
             "op": " ".join(x for x in (args.command, getattr(args, "act", None)) if x),
             "target": target_of(args, answer), "what_changed": changed_line(changed, made, case_names(p)),
             "files": len(changed), "undo_with": undo_of(args, answer, run["id"])}
    said = names_said(args, answer)
    if said:
        entry["what_changed"] = said
    # a progress file moved aside: its copy is in the participant's _Archive, which no undo touches, so the line says so
    # and names it (filesafe, idg-gmxt)
    if key_of(args) == ("participant", "progress-aside") and isinstance(answer, dict) and answer.get("kept"):
        entry["kept_copy"] = agent_log.hidden_words(str(answer["kept"]), getattr(args, "secret_words", ()))
        entry["what_changed"] = f"{entry['what_changed']} " + i18n.t("agentchanges.progress_aside_kept", kept=entry["kept_copy"])
    # turn shift-times's shift in counts alone, the seconds, the rows and how many it moved (timeshift, 16 November 2026)
    if (args.command, getattr(args, "act", None)) == ("turn", "shift-times") and isinstance(answer, dict):
        try:
            entry["shift"] = {"by": int(answer["by"]), "from_row": int(answer["from_row"]),
                              "to_row": int(answer["to_row"]), "rows": int(answer["count"])}
        except (KeyError, TypeError, ValueError):
            pass
    # turn skip's reason for passages left with no statement, which the app keeps nowhere (leaveout, 16 November
    # 2026), kept in this line alone, never in a participant's notes, and no other op's reason with it
    reason = skip_reason(args)
    if reason:
        entry["reason"] = reason
        # the passages named that were decided with no statement already, the reason recorded for them too, by row
        # alone (skipreason, 16 November 2026): a reason once kept in a note moves here
        already = reason_already(answer)
        if already:
            entry["reason_rows"] = {"marked": [int(n) for n in (answer or {}).get("marked") or []], "already": already}
            said = i18n.t("agentchanges.reason_recorded", n=len(already), rows=formats_list(already))
            entry["what_changed"] = f"{entry['what_changed']} {said}" if changed else said
    return entry


def skip_reason(args) -> str:
    """turn skip's reason as the record keeps it, one line, the names to keep out taken out, or nothing for another
    op."""
    if (args.command, getattr(args, "act", None)) != ("turn", "skip"):
        return ""
    return agent_log.hidden_words(one_line(getattr(args, "reason", "") or ""),
                                  getattr(args, "secret_words", ()))[:WORDS_MOST]


def reason_already(answer) -> list[int]:
    """The rows a turn skip named that were decided with no statement already, as its answer gives them."""
    answer = answer if isinstance(answer, dict) else {}
    return sorted(int(n) for n in answer.get("already") or [] if isinstance(n, int) or str(n).isdigit())


def reason_alone(args, answer) -> bool:
    """A turn skip with a reason whose passages were all decided with no statement already: it writes no file, and
    its reason is still one line in the record (skipreason, 16 November 2026), so a reason an agent once kept in a
    note can move to the record. Without a reason such a call is no change and no line, as before."""
    return (bool(skip_reason(args)) and bool(reason_already(answer))
            and not (answer if isinstance(answer, dict) else {}).get("marked"))


# ------------------------------------------------------------------ an agent's write

def agent_name(args) -> str:
    import cli
    return one_line(getattr(args, "tool", "") or "")[:80] or cli.TOOL


def through(p, args, run_op, writes: frozenset):
    """One op as an agent asked it: refused when it is the app's alone, else run at once, and when it writes, kept
    in the project's change record with its run's restore point made before the run's first write. A dry run, a
    read and an op of the demo run as ever."""
    import cli
    key = (args.command, getattr(args, "act", None))
    refusal = app_only(args)
    if refusal and not getattr(args, "dry_run", False):
        if not ALL_OPS:
            raise cli.Refused(refusal, code="app_only")
        # the suite's checks standing in for the app, whose own op is no agent's change
        return run_op(args)
    root = getattr(p, "root", None)
    if getattr(args, "dry_run", False) or key not in writes or not kept_here(root):
        return run_op(args)
    if key == ("project", "remove"):
        return removing(p, args, run_op)
    via = getattr(args, "via", "") or "cli"
    # a review file of before that still holds drafts is moved to the drafts file first, outside any run, so the run's
    # restore point is taken with that file there and its undo never takes the researcher's earlier drafts away
    # (draftwithdraw2, 14 December 2026)
    try:
        import review
        review.migrate(root)
    except Exception:  # noqa: BLE001 (a project with no team, or a review file unreadable, is not this write's to stop)
        pass
    with held(root):
        run = current_run(root, args)
        fresh = run is None
        run = run or new_run(root, args, via, agent_name(args))
        before = tracked(root)
        # the archive copies in a folder the run made as this write begins, which are not this write's (lowsfix)
        standing = archive_files(root, run)
        # a file that differs from the run's last reading changed between its writes, by someone else
        foreign = set(moved(run.get("after") or {}, before)) & (set(run.get("changed") or []) | set(run.get("point") or {}))
        if not fresh:
            # a file there before this write that the run never read, one someone else made since its last write or
            # a Source file of a run begun before undosource (17 November 2026), joins its restore point as it
            # stands, so a write that changes it is undone by putting it back, never by taking it away
            seen = set(run.get("after") or {}) | set(run.get("point") or {}) | set(run.get("made") or [])
            for rel, st in before.items():
                if rel in seen:
                    continue
                if watched(rel, st):
                    run["point"][rel] = {"sha": None, "stat": st}
                    continue
                got = keep_file(root, rel)
                if got is not None and list(got[1]) == list(st):
                    run["point"][rel] = {"sha": got[0], "stat": got[1]}
        # and each file as it stands, by its contents, so this change keeps its files as they were before it: known
        # from the restore point or the run's last change, else read now, which only a file changed since by
        # someone else needs (agentreview2). A watched file is never read (undosource)
        known = known_shas(run)
        for rel, then in before.hashes.items():
            # where file times are coarse a copy the run holds for the time and size is the file's only when the contents
            # just read say so; else the file is read now, as one changed by someone else is
            if known.get((rel, tuple(before[rel]))) not in (None, then):
                del known[(rel, tuple(before[rel]))]
        unread = {}
        for rel, st in before.items():
            if (rel, tuple(st)) not in known and not watched(rel, st):
                got = read_in(root, rel)
                if got is not None and list(got[1]) == list(st):
                    unread[rel] = got[0]
        import trash
        replaced = None
        # a participant's folder renamed: every file of the project by name before it, whatever kind, so what the rename
        # moved is known whole (rename_run)
        renaming = key == ("participant", "rename") and getattr(args, "folder", False)
        listed = file_names(root) if renaming else None
        try:
            # an export that takes the place of a file moves the old one to the Trash first (exportguard), and
            # which files it moved is what the line below names
            with trash.collect() as replaced:
                answer, lines = run_op(args)
        except BaseException:
            try:
                after = tracked(root, since=before)
                if moved(before, after) or replaced:
                    # a write that failed part way: the run kept, so what it wrote can be undone
                    if fresh:
                        keep_run(root, run)
                    settle(root, run, foreign, before, after, standing)
                    if replaced:
                        # the old file already in the Trash is still named, though the export did not finish
                        e = append(root, noting_replaced(entry_for(p, args, run, {}, moved(before, after), []), replaced,
                                                         root, case_names(p), words_of(root, args)))
                        run.setdefault("steps", {})[e["id"]] = {}
                        run["changes"] = int(run.get("changes") or 0) + 1
                        save_run(root, run)
            except Exception as exc:  # noqa: BLE001 (the record failing never takes the write's own error's place)
                # said where it can be read, as the Trash move itself is, so a moved file is never passed over unnamed
                print(f"The record of agents' changes could not be written after a failed write: "
                      f"{type(exc).__name__}: {srv.display_path(str(exc))}", file=sys.stderr, flush=True)
            finally:
                if fresh:
                    let_go(run)
            raise
        after = tracked(root, since=before)
        changed = moved(before, after)
        if not changed and not reason_alone(args, answer) and not replaced:
            # it wrote nothing of the project's: no line, and a new run no restore point, nothing left behind. A turn
            # skip's reason for passages decided already is the one line with no file (skipreason): its step holds
            # no file, so its undo puts nothing back
            if fresh:
                let_go(run)
            return answer, lines
        if fresh:
            # a run of a line with no file keeps its restore point as every run does, so a later write that joins it
            # by its id is undone by putting files back (skipreason's third review)
            keep_run(root, run)
        settle(root, run, foreign, before, after, standing)
        # what this write made is what was not there before it: a file an earlier write of the run made and this one
        # changed is changed, never "made" again (lowsE, 21 November 2026)
        made = [f for f in changed if f not in before]
        step = step_of(root, changed, before, known, unread)
        entry = entry_for(p, args, run, answer, changed, made)
        e = append(root, noting_replaced(entry, replaced, root, case_names(p), words_of(root, args)) if replaced else entry)
        run.setdefault("steps", {})[e["id"]] = step
        run["changes"] = int(run.get("changes") or 0) + 1
        if e.get("reason") and isinstance(answer, dict):
            # turn skip's answer says its reason went into the record (skipreason)
            answer["recorded"] = True
        if key == ("participant", "rename") and getattr(args, "folder", False):
            rename_run(root, run, listed, answer, args)
        save_run(root, run)
    return answer, lines


def file_names(root) -> set:
    """Every file of the project by its path from the root, of any kind, the hidden folders not walked, and the
    folders' own lock files left out: what a participant's folder holds beyond the files a restore point keeps."""
    root = Path(root)
    out = set()
    for here, dirs, files in os.walk(root):
        dirs[:] = sorted(d for d in dirs if not d.startswith("."))
        base = Path(here).relative_to(root).as_posix()
        for name in files:
            if name in DROPPINGS or name.startswith("~$"):
                continue
            if name == ".idiograph-es-reserved.json" and Path(here).name == "Working":
                continue
            out.add(name if base == "." else f"{base}/{name}")
    return out


def rename_run(root, run: dict, listed: set, answer, args) -> None:
    """A run that renamed a participant's folder (idg-3w0, 16 December 2026): closed, so a later write starts a run of its
    own, and given what the rename moved, whatever kind of file it was (`listed` is the project's files before it):
    `moved`, `{old path: new path}` of each file, found by the rename's own naming (`case_files.renamed`, each part of
    the path with the old pseudonym as a whole word taken by the new, else the folder's name alone); `renamed`,
    `{old folder: new folder}`; and `moved_files`, the files the new folders hold when the rename is done, so an undo
    tells a file put there since. Files the rename moved are no copies the run made, so none stays in `archived`. Its undo
    moves the folder back whole as one rename (`undo_run`), and `step_in` reads the changes before it at the new paths."""
    import case_files
    import gets as gets_mod
    said = answer if isinstance(answer, dict) else {}
    old = gets_mod.who(str(said.get("old") or getattr(args, "case", "") or ""))
    new = one_line(getattr(args, "name", "") or "") or gets_mod.who(str(said.get("new") or ""))
    run["closed"] = True
    if not (old and new and listed is not None):
        return
    after = file_names(root)
    added = after - listed
    moved = dict(run.get("moved") or {})
    tops = dict(run.get("renamed") or {})
    still = {f.split("/")[0] for f in after if "/" in f}
    for rel in sorted(listed - after):
        parts = rel.split("/")
        # the folder's own word counts too (a folder renamed outside the app) where the folder itself is gone
        own = gets_mod.who(srv.display_case(parts[0])) if len(parts) > 1 and parts[0] not in still else ""
        olds = [x for x in dict.fromkeys([old, own]) if x]
        top = case_files.renamed(parts[0], olds, new) if len(parts) > 1 and parts[0] not in still else parts[0]
        whole = "/".join([top] + [case_files.renamed(part, [old], new) for part in parts[1:]]) if len(parts) > 1 \
            else case_files.renamed(rel, [old], new)
        topped = "/".join([top] + parts[1:])
        there = next((c for c in (whole, topped) if c != rel and c in added and c not in moved.values()), None)
        if there is None:
            continue
        moved[rel] = there
        if len(parts) > 1 and parts[0] != there.split("/")[0]:
            tops[parts[0]] = there.split("/")[0]
    if not moved:
        return
    run["moved"] = moved
    if tops:
        run["renamed"] = tops
        run["moved_files"] = sorted(f for f in after if f.split("/")[0] in set(tops.values()) and "/" in f)
        run["archived"] = {k: v for k, v in (run.get("archived") or {}).items() if k.split("/")[0] not in set(tops.values())}


def mapped(run: dict, rel: str) -> str:
    """A path as a run that renamed a participant's folder left it: a file it moved at the new path, any other path under
    a folder it renamed under the new folder's name."""
    moved, tops = run.get("moved") or {}, run.get("renamed") or {}
    if rel in moved:
        return moved[rel]
    top, _, rest = rel.partition("/")
    return f"{tops[top]}/{rest}" if rest and top in tops else rel


def step_in(run: dict, step):
    """A change's files as they stand now: each path of a change made before its run's folder rename read at the path
    the rename gave it (`rename_run`, `mapped`). Any other change as it is."""
    if not isinstance(run, dict) or not (run.get("moved") or run.get("renamed")) or not isinstance(step, dict):
        return step
    return {mapped(run, rel): s for rel, s in step.items()}


def folder_gone(root, run, step) -> bool:
    """Whether a change made before its run renamed a participant's folder names a folder that is no longer there under the
    new name, renamed again since: its files cannot be put back where they were."""
    if not isinstance(run, dict) or not run.get("renamed") or not isinstance(step, dict):
        return False
    news = set(run["renamed"].values())
    return any("/" in rel and rel.split("/")[0] in news and not (Path(root) / rel.split("/")[0]).is_dir() for rel in step)


def words_of(root, args) -> list:
    """The real names no line of the record may hold: the ones `hide_request` kept on the op, or read now."""
    got = getattr(args, "secret_words", None)
    return list(got) if got is not None else secret_words(root, args)


def under(path, root) -> Path | None:
    """`path` from `root`'s folder when it lies inside it, else None. A path that names the folder in other letter case,
    as a Mac's disk allows, is inside too: each folder above it is asked whether it is the root itself (exportguard2)."""
    try:
        path, root = Path(path).resolve(), Path(root).resolve()
    except OSError:
        return None
    try:
        return path.relative_to(root)
    except ValueError:
        pass
    for above in path.parents:
        try:
            if os.path.samefile(above, root):
                return path.relative_to(above)
        except OSError:
            continue
    return None


def shown_path(root, path: str, names: dict, words) -> str:
    """A file's path as the record says it: inside the project from the project's folder, its case folder by the
    participant's pseudonym and never its second name, and a path outside it with each case folder in it by its
    pseudonym too (`srv.display_path`) and each real name taken out, as every other field of a line is (namesop)."""
    rel = under(path, root) if root is not None else None
    if rel is None:
        return agent_log.hidden_words(srv.display_path(str(path or "")), words)
    parts = list(rel.parts)
    if len(parts) > 1:
        import gets as gets_mod
        parts[0] = names.get(parts[0]) or gets_mod.who(srv.display_case(parts[0]))
    # A copy of a study can be nested below the project. Treat its case
    # folders just like a copy outside the project, after the root mapping.
    return agent_log.hidden_words(srv.display_path("/".join(parts)), words)


def noting_replaced(entry: dict, replaced: list, root=None, names: dict | None = None, words=()) -> dict:
    """A line of the record said to name the files an export took the place of, each by its path and where in the
    Trash the old one went (exportguard, 16 December 2026): `replaced` on the line, and its `what_changed` saying so
    after whatever else the change did. Paths are shown as the record shows every name (`shown_path`). A line with
    no file of the project is a Trash case, as a project's removal is: its undo is to take the file out of the Trash."""
    names = names or {}
    shown = [{"path": shown_path(root, r["path"], names, words), "where": r["where"],
              "kept_at": agent_log.hidden_words(srv.display_path(r.get("kept_at") or ""), words)} for r in replaced]
    said = " ".join(i18n.t("agentchanges.export_replaced", path=r["path"], where=r["where"]) +
                    (" " + i18n.t("agentchanges.export_replaced_at", at=r["kept_at"]) if r["kept_at"] else "")
                    for r in shown)
    out = dict(entry, replaced=shown,
               what_changed=f"{entry['what_changed']} {said}" if entry.get("files") else said)
    if not entry.get("files"):
        out["undo_with"] = {"run": entry["run"], "trash": True, "command": ""}
    return out


def key_of(args) -> tuple:
    return (args.command, getattr(args, "act", None))


def archive_stay_lines(root, run_id: str | None, ids=None, skip=()) -> list:
    """For an undo, one line for each progress file of the run (the changes `ids` when given) that was moved aside:
    its copy is in the participant's _Archive, which an undo never touches, so it stays (filesafe, idg-gmxt)."""
    out = []
    for e in read(root):
        if (run_id is not None and str(e.get("run") or "") != str(run_id)) or not e.get("kept_copy"):
            continue
        if ids is not None and str(e.get("id") or "").lower() not in ids:
            continue
        if str(e.get("id") or "") in skip:
            continue
        out.append(i18n.t("agentchanges.undo.archive_stays", kept=e["kept_copy"]))
    return out


def export_trash_lines(root, run_id: str, ids=None) -> list:
    """For an undo, one line for each file an export of the run took the place of (the lines `ids` when given): the
    old file is in the Trash, and nothing of the project's puts it back."""
    out = []
    for e in read(root):
        if str(e.get("run") or "") != str(run_id) or not e.get("replaced"):
            continue
        if ids is not None and str(e.get("id") or "").lower() not in ids:
            continue
        for r in e["replaced"]:
            at = " " + i18n.t("trash.at", at=r["kept_at"]) if r.get("kept_at") else ""
            out.append(i18n.t("agentchanges.undo.export_trash", path=r["path"], where=r["where"], at=at))
    return out


def settle(root, run: dict, foreign: set, before: dict, after: dict, standing: dict | None = None) -> list:
    """The run's reading after a write: what it changed, made and found changed by others, its files as they now
    stand, its last write's time. Answers the files this write changed."""
    changed = moved(before, after)
    run["foreign"] = sorted(set(run.get("foreign") or []) | foreign)
    run["changed"] = sorted(set(run.get("changed") or []) | set(changed))
    run["made"] = sorted(set(run.get("made") or []) | {f for f in changed if f not in (run.get("point") or {})})
    run["after"] = after
    archives_made(root, run, standing)
    if changed:
        run["last"] = stamp()
    save_run(root, run)
    return changed


def archive_files(root, run: dict) -> dict:
    """Every file now in an _Archive inside a folder that was not there as the run began (`folders`), by its path,
    with its time and size (undosource2): a folder the run made, or one the researcher made since, each looked in once
    from its top. A folder there before the run, and every _Archive in it, is never looked in."""
    then = run.get("folders")
    if then is None:
        return {}
    then = set(then)
    root = Path(root)
    out = {}

    def archives(base: Path) -> None:
        for here, dirs, files in os.walk(base):
            dirs[:] = sorted(d for d in dirs if not d.startswith("."))
            rel_here = Path(here).relative_to(root).as_posix()
            if "_Archive" not in rel_here.split("/"):
                continue
            for name in files:
                st = read_stat(Path(here) / name)
                if st is not None:
                    out[f"{rel_here}/{name}"] = st

    for here, dirs, _files in os.walk(root):
        rel_here = Path(here).relative_to(root).as_posix()
        keep = []
        for d in sorted(dirs):
            if d.startswith(".") or d in SKIP_DIRS:
                continue
            rel = d if rel_here == "." else f"{rel_here}/{d}"
            if rel in then:
                keep.append(d)
            elif not Path(here, d).is_symlink():
                archives(Path(here) / d)
        dirs[:] = keep
    return out


def archives_made(root, run: dict, standing: dict | None = None) -> None:
    """The archive copies the run's writes made inside a folder the run made, kept in the run's file by their time
    and size (`archived`), so its undo takes them away with the folder (undosource2): a further interview added to
    a participant the same run added keeps the workbook as it stood in that participant's _Archive. `standing` is
    what `archive_files` read before the write: a file already there then is not the write's, a researcher's own
    drop between two writes, so the undo leaves it (lowsfix)."""
    got = archive_files(root, run)
    out = dict(run.get("archived") or {})
    for rel, st in got.items():
        if rel not in out and rel not in (standing or {}):
            out[rel] = st
    if out:
        run["archived"] = out


def known_shas(run: dict) -> dict:
    """Each file's contents the run already holds, by its path and the time and size it had: the restore point's,
    and what each of the run's changes left (agentreview2)."""
    out = {}
    for rel, e in (run.get("point") or {}).items():
        if isinstance(e, dict) and e.get("sha"):
            out[(rel, tuple(e.get("stat") or ()))] = e["sha"]
    for step in (run.get("steps") or {}).values():
        for rel, s in (step or {}).items():
            if isinstance(s, dict) and s.get("after") and s.get("after_stat"):
                out[(rel, tuple(s["after_stat"]))] = s["after"]
    return out


def step_of(root, changed: list, before: dict, known: dict, unread: dict) -> dict:
    """One change's own files, each as it stood before the change and after it, by its contents in the store and
    the time and size it had, so the change is undone alone (`undo_changes`). A file the change made has no before,
    and one it took away no after. A before that could not be read is left out of `before`, its time and size kept,
    so the change is undone only with its run."""
    out = {}
    for rel in changed:
        st = before.get(rel)
        sha = None
        if st is not None:
            sha = known.get((rel, tuple(st)))
            if sha is None and rel in unread:
                sha = hashlib.sha256(unread[rel]).hexdigest()
                keep(root, sha, unread[rel])
        path = Path(root) / rel
        now_st = read_stat(path)
        if now_st is not None and watched(rel, now_st):
            # a recording kept by its time and size alone, copied in only as an undo takes it away (undosource)
            out[rel] = {"before": sha, "before_stat": st, "after": None, "after_stat": now_st}
            continue
        got = keep_file(root, rel) if path.is_file() else None
        out[rel] = {"before": sha, "before_stat": st, "after": got[0] if got else None,
                    "after_stat": got[1] if got else None}
    return out


def read_stat(path: Path) -> list | None:
    """A file's time and size as `tracked` reads them, or None when it is not there."""
    try:
        st = Path(path).stat()
    except OSError:
        return None
    return [st.st_mtime_ns, st.st_size]


def trash_where() -> str:
    import trash
    return trash.where()


def removing(p, args, run_op):
    """Remove from Idiograph by an agent: its line written into the record before the op, since with the Trash the
    record goes with the folder, and taken out again when the op is refused, the record itself when it was the
    first. It takes no restore point: the folder stays as it is, or goes whole to the Trash. The line names the
    agent's run when it has one."""
    root = p.root
    via = getattr(args, "via", "") or "cli"
    with held(root):
        run = current_run(root, args) or {"id": "", "via": via, "agent": agent_name(args)}
        first = not record_path(root).exists()
        had_store = store(root).is_dir()
        e = dict(entry_for(p, args, run, {}, [], []),
                 what_changed=i18n.t("agentchanges.removed_trash", where=trash_where()) if getattr(args, "trash", False)
                 else i18n.t("agentchanges.removed"))
        e["undo_with"] = {"run": run["id"], "trash": bool(getattr(args, "trash", False))}
        written = append(root, e)
    try:
        return run_op(args)
    except BaseException:
        if Path(root).is_dir():
            with held(root):
                take_out(root, written["id"])
                if first and not read(root):
                    record_path(root).unlink(missing_ok=True)
                    # and the tally its line made, with the store, when the store was made for it
                    if not had_store:
                        (store(root) / TALLY).unlink(missing_ok=True)
                        with contextlib.suppress(OSError):
                            store(root).rmdir()
        raise


# ------------------------------------------------------------------ reading the record

def run_view(r: dict) -> dict:
    """A run as an agent and the review screen read it: its id, the agent, when it began and last wrote, how many
    changes and files, whether it was undone, and the command that undoes it."""
    out = {"id": r["id"], "agent": r.get("agent") or "", "via": r.get("via") or "", "started": r.get("started"),
           "last": r.get("last"), "changes": int(r.get("changes") or 0), "files": len(r.get("changed") or []),
           "command": f"idiograph agents undo-run {r['id']}"}
    if r.get("undone"):
        out["undone"] = r["undone"]
    if r.get("undoes"):
        out["undoes"] = r["undoes"]
    if r.get("undoes_changes"):
        out["undoes_changes"] = list(r["undoes_changes"])
    return out


def listing(root, since: str = "", run: str = "", limit: int | None = None) -> dict:
    """The record newest first, from `since`, a day, on, of `run` alone when named, `limit` the newest, with each
    run it names. What `agents changes` and MCP `agent_changes` answer, and the review screen reads."""
    since = one_line(since)
    if since and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", since):
        import cli
        raise cli.Refused(i18n.t("family_cli.agents_log.since_not_a_date", since=since))
    every = list(reversed(read(root)))
    shown = [e for e in every if (not since or str(e.get("at") or "")[:10] >= since)
             and (not run or str(e.get("run") or "").lower() == run.lower())]
    if limit and limit > 0:
        shown = shown[:limit]
    ids = {str(e.get("run") or "") for e in shown}
    runs = [run_view(r) for r in reversed(all_runs(root)) if r["id"] in ids or (run and r["id"].lower() == run.lower())]
    return {"changes": shown, "runs": runs, "total": len(every)}


# ------------------------------------------------------------------ a run undone

def rewritten_since(root, run: dict, rel: str) -> bool:
    """Where file times are coarse (`COARSE`), whether a file whose time and size are those the run's last write left
    holds other contents now: a rewrite of the same size inside one tick of that write, read against the sha its last
    change kept. False where the times are fine, or the run kept no sha for the file."""
    if not COARSE:
        return False
    sha = None
    stood = list((run.get("after") or {}).get(rel) or [])
    for step in (run.get("steps") or {}).values():
        s = (step or {}).get(rel)
        # only a change that left the file as the run's last reading has it: a write that failed part way settles the
        # run's reading with no change of its own, and a change before it says nothing of the file now
        if isinstance(s, dict) and s.get("after") and list(s.get("after_stat") or []) == stood:
            sha = s["after"]
    if not sha:
        return False
    now = sha_of(Path(root) / rel)
    return now is not None and now != sha


def conflicts(root, run: dict, names: dict) -> list[str]:
    """Each file a run's undo would lose a later change of, in a line: changed since the run's last write, or by
    someone else between its writes."""
    now_files = tracked(root)
    after = run.get("after") or {}
    late = [f for f in run.get("changed") or [] if now_files.get(f) != after.get(f) or rewritten_since(root, run, f)]
    between =[f for f in run.get("foreign") or [] if f in set(run.get("changed") or []) and f not in late]
    out = []
    if late:
        out.append(i18n.t("agentchanges.undo.later", what=said_files(late, names)))
    if between:
        out.append(i18n.t("agentchanges.undo.between", what=said_files(between, names)))
    return out


def lock_of(root, rel: str) -> Path:
    """The lock a file is written under: its participant's, in their Working folder, or the project's own."""
    parts = rel.split("/")
    if len(parts) == 2 and parts[0].endswith(".history"):
        return locks.root_lock(Path(root))
    return (Path(root) / parts[0] / "Working" / locks.NAME) if len(parts) > 1 else locks.root_lock(Path(root))


def kept_copy(root, rel: str, entry) -> Path | None:
    """Where a file an undo puts back is read from: its copy in the store, or for a watched file, kept by its time
    and size alone, the participant's _Archive copy of it (`archived`). None when neither is there."""
    entry = entry if isinstance(entry, dict) else {}
    if entry.get("sha"):
        return object_path(root, entry["sha"])
    return archived(root, rel, entry.get("stat")) if watched(rel, entry.get("stat")) else None


def keep_taken(mine: dict, kept_made: dict) -> None:
    """An undo's own restore point given the copies of the watched files it took away, kept as it took them, so the
    undo undone in its turn puts them back (undosource)."""
    for rel, sha in kept_made.items():
        e = (mine.get("point") or {}).get(rel)
        if isinstance(e, dict) and not e.get("sha"):
            e["sha"] = sha


def carry_out(root, draft: dict, gone: list, back: list, clear: list, names: dict, line: dict) -> tuple:
    """An undo's files written, under each file's own lock (undosource2). First every file it takes away or writes
    over is kept in the store, streamed, a recording too: refused in one line naming them, nothing taken away or
    written and the undo's run never kept, when one cannot be kept, unreadable, changed while it was read, or the
    disk full. Then the undo's run is kept, naming those copies, so the tidy never takes them, and only then is each
    file in `gone` taken away and each of `back`, (path, its copy, its time), written from its copy with its time
    set back, and the folders `clear` names, (files, the run's folders), cleared while the locks are held, and again
    once they are let go for a lock Windows would not let go of. Should anything fail part way, the undo's run still
    reads what it changed and its line is written, so what was done is undone in its turn. Answers the undo's run
    and its line."""
    import cli
    import workbook as wb_mod
    every = list(gone) + [b[0] for b in back]
    # Only a case workbook that stands now and will be restored, never a raw
    # Source, archive copy or a newly created participant being removed.
    import idiograph_routes
    candidates = [Path(root) / f for f, _src, _ns in back
                  if len(Path(f).parts) == 2 and Path(f).suffix.lower() == ".xlsx"
                  and not idiograph_routes.BACKUP_STEM.search(Path(f).stem)]
    try:
        for path in candidates:
            wb_mod.es_reservation_path(path)
            if path.is_symlink():
                raise wb_mod.WorkbookError(i18n.t("server.es_reservation"))
    except wb_mod.WorkbookError as exc:
        let_go(draft)
        raise cli.Refused(str(exc)) from None
    with contextlib.ExitStack() as stack:
        for lock in sorted({lock_of(root, f) for f in every}, key=str):
            stack.enter_context(locks.held(lock))
        kept, failed, stood = {}, [], {}
        for f in gone:
            got = keep_file(root, f)
            if got is None:
                failed.append(f)
            else:
                kept[f] = got[0]
                stood[f] = got[1]
        for f, _src, _ns in back:
            e = (draft.get("point") or {}).get(f)
            if (Path(root) / f).is_file() and not (isinstance(e, dict) and e.get("sha")):
                # a recording there now that the undo writes over, an agent's replace of one of the same name
                got = keep_file(root, f)
                if got is None:
                    failed.append(f)
                else:
                    kept[f] = got[0]
                    stood[f] = got[1]
        if failed:
            let_go(draft)
            raise cli.Refused(i18n.t("agentchanges.undo.not_kept", what=said_files(sorted(set(failed)), names)))
        # Protect allocator floors before any workbook is overwritten or undo
        # restore point kept. This is outside the restore snapshots by design.
        try:
            for path in candidates:
                if path.is_file():
                    wb_mod.reserve_es_numbers(path)
        except (OSError, wb_mod.WorkbookError):
            let_go(draft)
            raise cli.Refused(i18n.t("server.es_reservation")) from None
        # its restore point given the copies before it is kept, so the tidy that keeping it runs counts them named
        keep_taken(draft, kept)
        # an _Archive file the undo writes over is kept like one it takes away (lowsfix)
        draft["kept_made"] = {f: kept[f] for f in list(gone) + [b[0] for b in back]
                              if f in kept and (f in gone or "_Archive" in f.split("/"))}
        mine = keep_run(root, draft)
        before = tracked(root)
        try:
            for f in gone:
                (Path(root) / f).unlink(missing_ok=True)
            for f, src, stamp_ns in back:
                target = Path(root) / f
                target.parent.mkdir(parents=True, exist_ok=True)
                tmp = target.with_name(f".{target.name}.{secrets.token_hex(4)}.restore")
                if f.split("/")[-1] == NAMES:
                    put_back(tmp, read_object(src), f)
                else:
                    # streamed, a recording from the store or the participant's _Archive, its copy there left
                    copy_object(src, tmp)
                # its time as it was too, so the file reads exactly as it stood, and an earlier run undone after
                # this one finds its files as its last write left them
                if isinstance(stamp_ns, int):
                    os.utime(tmp, ns=(stamp_ns, stamp_ns))
                if target.suffix == ".json" and target.is_file():
                    # a board file or other small file of the project's is written into the same file, never put over
                    # its name, which iCloud Drive keeps apart (icloudsafe)
                    try:
                        locks.write_over(target, tmp.read_bytes())
                    finally:
                        tmp.unlink(missing_ok=True)
                    if isinstance(stamp_ns, int):
                        os.utime(target, ns=(stamp_ns, stamp_ns))
                elif target.suffix.lower() == ".xlsx" and target.is_file():
                    # a workbook goes back through the workbook's own protected write into the same file, its old bytes
                    # kept until the new are flushed, never put over its name, which iCloud Drive kept apart as
                    # `<name> 2` on 13 November 2026 (idg-cx8); the case's lock is held above
                    try:
                        wb_mod.write_protected(target, tmp.read_bytes())
                    finally:
                        tmp.unlink(missing_ok=True)
                    if isinstance(stamp_ns, int):
                        os.utime(target, ns=(stamp_ns, stamp_ns))
                else:
                    locks.replace(tmp, target)
            for rels, then in clear:
                clear_folders(root, rels, then)
        finally:
            after = tracked(root, since=before)
            changed = moved(before, after)
            # an _Archive copy taken away is no tracked file, so the undo's run is told of it here, its copy in its
            # restore point, and the undo undone in its turn puts it back (lowsfix)
            for f in gone:
                if "_Archive" in f.split("/") and f in kept and not (Path(root) / f).exists():
                    mine["point"][f] = {"sha": kept[f], "stat": stood[f]}
                    changed = sorted(set(changed) | {f})
            # and one it puts back there: kept in the point when it wrote over another, else made by this run, so that
            # undo undone takes it away again
            for f, _src, _ns in back:
                if "_Archive" in f.split("/") and (Path(root) / f).is_file():
                    if f in kept:
                        mine["point"][f] = {"sha": kept[f], "stat": stood[f]}
                    changed = sorted(set(changed) | {f})
            mine.update(changed=changed, made=[f for f in changed if f not in mine["point"]], after=after,
                        last=stamp(), changes=1)
            save_run(root, mine)
            e = append(root, {"at": stamp(), "run": mine["id"], "via": mine.get("via") or "cli",
                              "agent": mine["agent"], "request": line.get("request") or "", "op": line["op"],
                              "target": line["target"], "what_changed": changed_line(changed, [], names),
                              "files": len(changed), "undo_with": {"run": mine["id"],
                                                                   "command": f"idiograph agents undo-run {mine['id']}"}})
    for rels, then in clear:
        clear_folders(root, rels, then)
    return mine, e


def unmapped(run: dict, rel: str) -> str:
    """A path as the run's rename found it: a file it moved at the old path, any other path under a folder it renamed
    under the old folder's name (`mapped` the other way)."""
    inv = {v: k for k, v in (run.get("moved") or {}).items()}
    if rel in inv:
        return inv[rel]
    back = {v: k for k, v in (run.get("renamed") or {}).items()}
    top, _, rest = rel.partition("/")
    return f"{back[top]}/{rest}" if rest and top in back else rel


def folder_refusals(root, run: dict) -> list:
    """Why the folders a run renamed cannot be moved back whole, each a plain line, none when they can: the new folder
    gone, the old name taken, a file in the folder put there since (one the rename did not move and the run did not make,
    which cannot be told from the researcher's), or a file the rename gave a new name outside them (a picture) whose
    old name is taken."""
    tops, moved = run.get("renamed") or {}, run.get("moved") or {}
    root = Path(root)
    out = []
    for old, new in tops.items():
        if not (root / new).is_dir():
            out.append(i18n.t("agentchanges.undo.folder_gone", id=run["id"], name=srv.display_case(new)))
        elif (root / old).exists() or (root / old).is_symlink():
            out.append(i18n.t("agentchanges.undo.folder_taken", id=run["id"], name=srv.display_case(old)))
    for old, new in moved.items():
        if new.split("/")[0] not in tops.values() and (root / new).is_file() and (root / old).exists():
            out.append(i18n.t("agentchanges.undo.folder_taken", id=run["id"], name=srv.display_path(old)))
    if out:
        return out
    known, news = set(run.get("moved_files") or []), set(tops.values())
    strange = sorted(f for f in file_names(root) if "/" in f and f.split("/")[0] in news and f not in known)
    if strange:
        out.append(i18n.t("agentchanges.undo.folder_extra", id=run["id"], name=srv.display_case(strange[0].split("/")[0]),
                          what=", ".join(srv.display_path(f.split("/", 1)[1]) for f in strange[:3])
                          + (", ..." if len(strange) > 3 else "")))
    return out


def move_back(root, run: dict) -> tuple:
    """The folders a run renamed moved back whole, each as one rename, and then each file the rename gave a new name, in
    them or beside them (a picture), given its old name. Answers `{path now: path it had}`, the moves it made, so the
    undo's own run can be undone as the same kind of move. A move that fails puts back the ones made before it."""
    root = Path(root)
    tops, moved = run.get("renamed") or {}, run.get("moved") or {}
    done, applied = [], {}
    try:
        with locks.root(root):
            for old, new in tops.items():
                os.rename(root / new, root / old)
                done.append((root / old, root / new))
            back = {new: old for old, new in tops.items()}
            for old, new in moved.items():
                top, _, rest = new.partition("/")
                at = f"{back[top]}/{rest}" if rest and top in back else new
                if at == old:
                    applied[new] = old
                elif (root / at).is_file() and not (root / old).exists():
                    (root / old).parent.mkdir(parents=True, exist_ok=True)
                    os.replace(root / at, root / old)
                    done.append((root / old, root / at))
                    applied[new] = old
    except BaseException:
        for here, was in reversed(done):
            try:
                os.replace(here, was)
            except OSError:
                pass
        raise
    return applied, done


def move_forward(done: list) -> None:
    """The moves `move_back` made put as they were, the last first."""
    for here, was in reversed(done):
        try:
            os.replace(here, was)
        except OSError:
            pass


def undo_run(p, args) -> tuple:
    """`agents undo-run <id>`: every file the run changed put back as it was before its first write, and each file it
    made taken away, kept first, all under the files' own locks. Refused whole when a file would lose a later
    change. A run that renamed a participant's folder has the folder moved back whole, as one rename, with each file the
    rename gave a new name (a picture too) given its old one, and its files then put back from the restore point as
    any run's; refused, nothing written, when the old name is taken or the folder holds a file put there since
    (idg-3w0). Itself a run of its own, so undone in its turn. With --dry-run what it would put back and take away."""
    import cli
    root = p.root
    rid = one_line(getattr(args, "id", ""))
    names = case_names(p)
    if not kept_here(root):
        raise cli.Refused(i18n.t("agentchanges.undo.demo"))
    with held(root):
        run = load_run(root, rid.lower()) or load_run(root, rid)
        if run is None:
            raise cli.Refused(i18n.t("agentchanges.undo.no_run", id=rid))
        if run.get("undone"):
            if not run["undone"].get("run"):
                # a run of no file, marked undone as it stood (skipreason)
                raise cli.Refused(i18n.t("agentchanges.undo.already_alone", id=run["id"]))
            raise cli.Refused(i18n.t("agentchanges.undo.already", id=run["id"], by=run["undone"].get("run") or ""))
        lost = conflicts(root, run, names)
        if lost:
            raise cli.Refused(*([i18n.t("agentchanges.undo.refused", id=run["id"])] + lost
                                + [i18n.t("cli.said.nothing_was_written")]))
        stuck = folder_refusals(root, run)
        if stuck:
            raise cli.Refused(*(stuck + [i18n.t("cli.said.nothing_was_written")]))
        point_files = run.get("point") or {}
        # the paths the run's rename moved, read as they were before it: the undo moves the folder back first
        back = sorted({unmapped(run, f) for f in run.get("changed") or [] if unmapped(run, f) in point_files})
        gone = sorted({unmapped(run, f) for f in run.get("made") or []
                       if unmapped(run, f) not in point_files and (Path(root) / f).is_file()})
        if not all(inside(root, f) for f in back + gone):
            raise cli.Refused(i18n.t("agentchanges.undo.outside"))
        sources = {f: kept_copy(root, f, point_files[f]) for f in back}
        missing = [f for f in back if sources[f] is None or not sound(sources[f])]
        if missing:
            raise cli.Refused(i18n.t("agentchanges.undo.copies_gone", id=run["id"], what=said_files(missing, names)))
        answer = {"run": run["id"], "put_back": len(back), "taken_away": len(gone), "dry_run": bool(args.dry_run),
                  "back_said": said_files(back, names), "gone_said": said_files(gone, names)}
        n_changes = i18n.t("agentchanges.n.changes", n=int(run.get("changes") or 0))
        head = (i18n.t("agentchanges.undo.would", id=run["id"], changes=n_changes) if args.dry_run
                else i18n.t("agentchanges.undo.done", id=run["id"], changes=n_changes))
        lines = [i18n.t("cli.said.dry_run_nothing_was_written")] if args.dry_run else []
        lines.append(head)
        if back:
            lines.append("  " + i18n.t("agentchanges.undo.back", what=answer["back_said"]))
        if gone:
            lines.append("  " + i18n.t("agentchanges.undo.gone", what=answer["gone_said"]))
        trashed = export_trash_lines(root, run["id"])
        if trashed and not (back or gone):
            raise cli.Refused(i18n.t("agentchanges.undo.export_nothing", id=run["id"]), *trashed)
        # a run that also replaced a file with an export: its project files go back, and the old file stays in the
        # Trash, which the answer says, its lines and `in_trash` both (exportguard2)
        lines.extend("  " + t for t in trashed)
        if trashed:
            answer["in_trash"] = trashed
        # a move already undone alone has had its line (`undo-change`)
        stays = archive_stay_lines(root, run["id"], skip=undone_alone({r["id"]: r for r in all_runs(root)}))
        lines.extend("  " + t for t in stays)
        if stays:
            answer["archive_stays"] = stays
        if args.dry_run:
            return answer, lines
        if not (back or gone):
            # a run that changed no file, a turn skip's reason alone or the undo of one (skipreason): nothing to put
            # back, so it is marked undone as it stands, with no run of its own, and By an agent offers no Undo
            run["undone"] = {"at": stamp(), "run": "", "by": agent_name(args) if (getattr(args, "via", "") or "cli") != "app"
                             else "app"}
            save_run(root, run)
            return answer, lines
        via = getattr(args, "via", "") or "cli"
        draft = new_run(root, args, via, agent_name(args), undoes=run["id"])
        # its archive copies inside a folder it made, a participant's it added (undosource2)
        copies = [rel for rel, st in sorted((run.get("archived") or {}).items())
                  if inside(root, rel) and read_stat(Path(root) / rel) == list(st or [])]
        put = [(f, sources[f], (point_files[f].get("stat") or [None])[0]) for f in back]
        moves, done, rev_before = {}, [], None
        if run.get("renamed"):
            # the folder back whole under its old name first, so each file is put back in it (idg-3w0)
            rev_before = tracked(root)
            moves, done = move_back(root, run)
        try:
            mine, e = carry_out(root, draft, gone + copies, put, [(gone + copies, run.get("folders"))], names,
                                {"request": one_line(getattr(args, "note", ""))[:WORDS_MOST], "op": "agents undo-run",
                                 "target": {"run": run["id"]}})
        except cli.Refused:
            # refused before a file was written: the folders go back as they were
            move_forward(done)
            raise
        if moves:
            # the undo is undone in its turn as the same kind of move: what the folder move changed is its own, and the
            # folders it holds now are the ones to move back
            after_rev = tracked(root)
            mine["changed"] = sorted(set(mine.get("changed") or []) | set(moved(rev_before, after_rev)))
            mine["made"] = sorted(set(mine.get("made") or []) | {f for f in moved(rev_before, after_rev) if f not in (mine.get("point") or {})})
            mine["moved"] = moves
            mine["renamed"] = {v: k for k, v in (run.get("renamed") or {}).items()}
            mine["moved_files"] = sorted(f for f in file_names(root) if f.split("/")[0] in set(mine["renamed"].values()) and "/" in f)
            save_run(root, mine)
        run["undone"] = {"at": stamp(), "run": mine["id"], "by": agent_name(args) if via != "app" else "app"}
        save_run(root, run)
        answer.update(undo_run=mine["id"], change=e["id"])
        lines.append(i18n.t("agentchanges.undo.again", id=mine["id"]))
        return answer, lines


# ------------------------------------------------------------------ one change undone alone (agentreview2)

class Files:
    """The project's files as they stand, read once, each one's contents read only when its time and size do not
    settle whether it stands as a change left it, and a file as an undo of later changes would leave it."""

    def __init__(self, root, real: dict | None = None, shas: dict | None = None):
        self.root = root
        self.real = tracked(root) if real is None else real
        self.shas: dict = {} if shas is None else shas
        self.then: dict = {}

    def fresh(self) -> "Files":
        """The files as they stand again, no undo imagined, what was read kept."""
        return Files(self.root, self.real, self.shas)

    def sha(self, rel: str):
        if rel not in self.shas:
            got = read_in(self.root, rel)
            self.shas[rel] = hashlib.sha256(got[0]).hexdigest() if got else None
        return self.shas[rel]

    def state(self, rel: str):
        """A file as it stands, or as the undo of later changes would leave it: its time and size and its
        contents' sha when known, None when it is not there."""
        if rel in self.then:
            return self.then[rel]
        st = self.real.get(rel)
        return None if st is None else {"stat": st, "sha": None, "real": True}

    def stands(self, rel: str, s: dict) -> bool:
        """Whether a file stands as a change left it."""
        state = self.state(rel)
        if s.get("after_stat") is None:
            return state is None
        if state is None:
            return False
        if list(state["stat"]) == list(s["after_stat"]):
            if not (COARSE and state.get("real") and s.get("after")):
                return True
            # where file times are coarse, a file that stands by its time and size must hold the change's contents too
            return self.sha(rel) == s["after"]
        sha = state["sha"] if state.get("sha") or not state.get("real") else self.sha(rel)
        return bool(sha) and sha == s.get("after")

    def undo(self, step: dict) -> None:
        """Each file of a change as its undo leaves it: as it stood just before the change."""
        for rel, s in step.items():
            self.then[rel] = (None if s.get("before_stat") is None
                              else {"stat": s["before_stat"], "sha": s.get("before"), "real": False})

    def when(self, rel: str):
        """When a file last changed, as it stands or as an undo would leave it."""
        state = self.state(rel)
        if state is None:
            return None
        return datetime.fromtimestamp(state["stat"][0] / 1e9).astimezone().isoformat(timespec="seconds")


def undoable(step) -> bool:
    """Whether a change keeps its files as they stood before it, so it is undone alone. A change of no file, a turn
    skip's reason for passages decided already (skipreason), keeps an empty step: undone alone, nothing put back."""
    return isinstance(step, dict) and all(isinstance(s, dict) and (s.get("before_stat") is None or s.get("before"))
                              for s in step.values())


def undone_alone(runs: dict) -> dict:
    """Each change undone alone, by the undo's run, while that run is not undone in its turn."""
    out = {}
    for r in runs.values():
        if r.get("undoes_changes") and not r.get("undone"):
            for cid in r["undoes_changes"]:
                out[str(cid)] = {"run": r["id"], "at": r.get("last") or r.get("started"), "via": r.get("via") or ""}
    return out


def undo_changes(p, args) -> tuple:
    """`agents undo-change <id> [<id> ...]`: each change named undone alone, every file it changed put back as it
    stood just before it from the copies its run kept, a file it made taken away, kept first, newest change first, so
    a later change named with it is undone before it. Refused whole, nothing written, when anything changed one of
    its files since, the researcher's edit or a later change not named, when it is undone already or its run is,
    and when it keeps no copies (a change from before 13 November's agentreview2, or the rename of a participant's folder
    itself), which is then undone with its run. A change made before its run renamed a participant's folder is read at
    the paths the rename gave its files (`step_in`), so a file the rename only moved is put back where it is now, and a
    file it also rewrote, a workbook's or a board's own words, is refused as changed since, by its new path. Itself a run of its own, which `agents undo-run` undoes in its turn. With
    --dry-run what it would put back and take away."""
    import cli
    root = p.root
    ids = [one_line(x).lower() for x in (getattr(args, "ids", None) or []) if one_line(x)]
    names = case_names(p)
    if not kept_here(root):
        raise cli.Refused(i18n.t("agentchanges.undo.demo"))
    if not ids:
        raise cli.Refused(i18n.t("agentchanges.undo_change.none_named"))
    with held(root):
        entries = {str(e.get("id") or "").lower(): e for e in read(root)}
        runs = {r["id"]: r for r in all_runs(root)}
        alone = undone_alone(runs)
        todo = []
        for cid in sorted(set(ids), key=change_number, reverse=True):
            e = entries.get(cid)
            if e is None:
                raise cli.Refused(i18n.t("agentchanges.undo_change.no_change", id=cid))
            run = runs.get(str(e.get("run") or ""))
            step = step_in(run, ((run or {}).get("steps") or {}).get(e["id"]))
            if e["id"] in alone:
                raise cli.Refused(i18n.t("agentchanges.undo_change.already", id=e["id"], by=alone[e["id"]]["run"]))
            if run is not None and run.get("undone"):
                raise cli.Refused(i18n.t("agentchanges.undo_change.run_undone", id=e["id"], run=run["id"]))
            if e.get("replaced") and not e.get("files"):
                raise cli.Refused(i18n.t("agentchanges.undo.export_nothing", id=e["id"]),
                                  *export_trash_lines(root, e.get("run"), {str(e["id"]).lower()}))
            if not undoable(step) or e.get("op") == "participant rename":
                raise cli.Refused(i18n.t("agentchanges.undo_change.no_copies", id=e["id"], run=e.get("run") or ""))
            if folder_gone(root, run, step):
                # its folder renamed again since: no path to put its files back at is sure
                raise cli.Refused(i18n.t("agentchanges.undo_change.folder_gone", id=e["id"]))
            todo.append((e, run, step))
        files = Files(root)
        lost = []
        for e, _run, step in todo:
            late = [rel for rel in sorted(step) if not files.stands(rel, step[rel])]
            if late:
                lost.append(i18n.t("agentchanges.undo_change.later", id=e["id"], what=said_files(late, names)))
            files.undo(step)
        if lost:
            raise cli.Refused(*([i18n.t("agentchanges.undo_change.refused")] + lost
                                + [i18n.t("cli.said.nothing_was_written")]))
        missing = sorted({rel for _e, _r, step in todo for rel, s in step.items()
                          if s.get("before") and not sound(object_path(root, s["before"]))})
        if missing:
            raise cli.Refused(i18n.t("agentchanges.undo_change.copies_gone", what=said_files(missing, names)))
        if not all(inside(root, rel) for _e, _r, step in todo for rel in step):
            raise cli.Refused(i18n.t("agentchanges.undo.outside"))
        named = formats_list([e["id"] for e, _r, _s in reversed(todo)])
        back = sorted({rel for _e, _r, step in todo for rel, s in step.items() if s.get("before_stat") is not None})
        gone = sorted({rel for _e, _r, step in todo for rel, s in step.items()
                       if s.get("before_stat") is None and (Path(root) / rel).is_file()})
        answer = {"changes": [e["id"] for e, _r, _s in reversed(todo)], "put_back": len(back),
                  "taken_away": len(gone), "dry_run": bool(args.dry_run), "back_said": said_files(back, names),
                  "gone_said": said_files(gone, names)}
        lines = [i18n.t("cli.said.dry_run_nothing_was_written")] if args.dry_run else []
        lines.append(i18n.t("agentchanges.undo_change.would", ids=named) if args.dry_run
                     else i18n.t("agentchanges.undo_change.done", ids=named))
        if back:
            lines.append("  " + i18n.t("agentchanges.undo.back", what=answer["back_said"]))
        if gone:
            lines.append("  " + i18n.t("agentchanges.undo.gone", what=answer["gone_said"]))
        stays = archive_stay_lines(root, None, {str(c).lower() for c in answer["changes"]})
        lines.extend("  " + t for t in stays)
        if stays:
            answer["archive_stays"] = stays
        if args.dry_run:
            return answer, lines
        via = getattr(args, "via", "") or "cli"
        draft = new_run(root, args, via, agent_name(args))
        draft.update(key=f"undo-changes:{','.join(answer['changes'])}", undoes_changes=answer["changes"])
        # each file as the oldest change named leaves it, the changes taken newest first, its time as it was too, so
        # the change before it finds the file as it left it
        final: dict = {}
        for _e, _r, step in todo:
            for rel, s in step.items():
                final[rel] = (None if s.get("before_stat") is None
                              else (object_path(root, s["before"]) or objects(root) / s["before"], s["before_stat"][0]))
        taken = [rel for rel, v in sorted(final.items()) if v is None and (Path(root) / rel).is_file()]
        put = [(rel, v[0], v[1]) for rel, v in sorted(final.items()) if v is not None]
        # the folders each change's run made that are left empty (undosource)
        clear = [([rel for rel, s in step.items() if s.get("before_stat") is None], (run or {}).get("folders"))
                 for _e, run, step in todo]
        mine, e = carry_out(root, draft, taken, put, clear, names,
                            {"request": one_line(getattr(args, "note", ""))[:WORDS_MOST], "op": "agents undo-change",
                             "target": {"changes": answer["changes"]}})
        answer.update(undo_run=mine["id"], change=e["id"])
        lines.append(i18n.t("agentchanges.undo.again", id=mine["id"]))
        return answer, lines


def formats_list(items) -> str:
    import formats
    return formats.list_words([str(x) for x in items])


# ------------------------------------------------------------------ review afterwards (agentreview2)

# each op's line in the app's own past tense, by its command and act, the record's line of what changed for the rest
OPS_SAID = {
    ("board", "apply"): (lambda: i18n.t("agentchanges.op.board_apply")), ("board", "new"): (lambda: i18n.t("agentchanges.op.board_new")),
    ("board", "fresh"): (lambda: i18n.t("agentchanges.op.board_new")), ("board", "import"): (lambda: i18n.t("agentchanges.op.board_new")),
    ("board", "duplicate"): (lambda: i18n.t("agentchanges.op.board_duplicate")), ("board", "rename"): (lambda: i18n.t("agentchanges.op.board_rename")),
    ("board", "delete"): (lambda: i18n.t("agentchanges.op.board_delete")), ("board", "note"): (lambda: i18n.t("agentchanges.op.board_note")),
    ("board", "restore"): (lambda: i18n.t("agentchanges.op.board_restore")), ("board", "revision"): (lambda: i18n.t("agentchanges.op.board_revision")),
    ("board", "current"): (lambda: i18n.t("agentchanges.op.board_current")), ("board", "complete"): (lambda: i18n.t("agentchanges.op.board_complete")),
    ("board", "copy"): (lambda: i18n.t("agentchanges.op.board_copy")), ("board", "canvas"): (lambda: i18n.t("agentchanges.op.board_canvas")),
    ("board", "archive"): (lambda: i18n.t("agentchanges.op.board_archive")), ("board", "unarchive"): (lambda: i18n.t("agentchanges.op.board_unarchive")),
    ("gets", "apply"): (lambda: i18n.t("agentchanges.op.gets_apply")), ("gets", "take"): (lambda: i18n.t("agentchanges.op.gets_take")),
    ("turn", "write"): (lambda: i18n.t("agentchanges.op.turn_write")), ("turn", "edit"): (lambda: i18n.t("agentchanges.op.turn_edit")),
    ("turn", "interviewer-note"): (lambda: i18n.t("agentchanges.op.turn_note")), ("transcript", "replace"): (lambda: i18n.t("agentchanges.op.replace")),
    ("turn", "skip"): (lambda: i18n.t("agentchanges.op.turn_skip")),
    ("turn", "shift-times"): (lambda: i18n.t("agentchanges.op.turn_shift_times")),
    ("clear-formatting", None): (lambda: i18n.t("agentchanges.op.clear_formatting")),
    ("clear-made-notes", None): (lambda: i18n.t("agentchanges.op.clear_made_notes")),
    ("participant", "set"): (lambda: i18n.t("agentchanges.op.participant_set")),
    ("participant", "rename"): (lambda: i18n.t("agentchanges.op.participant_rename")),
    ("participant", "complete"): (lambda: i18n.t("agentchanges.op.participant_complete")), ("participant", "progress-aside"): (lambda: i18n.t("agentchanges.op.participant_progress_aside")), ("length", None): (lambda: i18n.t("agentchanges.op.length")),
    ("project", "set"): (lambda: i18n.t("agentchanges.op.project_set")), ("timepoints", None): (lambda: i18n.t("agentchanges.op.timepoints")),
    ("codes", "new"): (lambda: i18n.t("agentchanges.op.codes_new")), ("codes", "rename"): (lambda: i18n.t("agentchanges.op.codes_rename")),
    ("codes", "describe"): (lambda: i18n.t("agentchanges.op.codes_describe")), ("codes", "merge"): (lambda: i18n.t("agentchanges.op.codes_merge")),
    ("codes", "delete"): (lambda: i18n.t("agentchanges.op.codes_delete")), ("codes", "add"): (lambda: i18n.t("agentchanges.op.codes_add")),
    ("trajectories", "apply"): (lambda: i18n.t("agentchanges.op.trajectories")), ("demographics", "apply"): (lambda: i18n.t("agentchanges.op.demographics")),
    ("agents", "undo-run"): (lambda: i18n.t("agentchanges.op.undo_run")), ("agents", "undo-change"): (lambda: i18n.t("agentchanges.op.undo_change")),
}
# the screen a change is on, by its command
WHERE_SAID = {"board": (lambda: i18n.t("agentchanges.where.pets")), "turn": (lambda: i18n.t("agentchanges.where.statements")),
              "transcript": (lambda: i18n.t("agentchanges.where.statements")), "statements": (lambda: i18n.t("agentchanges.where.statements")),
              "codes": (lambda: i18n.t("agentchanges.where.codes")), "trajectories": (lambda: i18n.t("agentchanges.where.trajectories"))}


def line_of(e: dict) -> str:
    """A change in one line, what it did, in the app's own past tense: its op's, else the record's line of what
    changed. Never a participant's words, which the record never holds."""
    op = str(e.get("op") or "").split(" ", 1)
    if e.get("op") == "turn skip" and e.get("reason_rows") and not e.get("files"):
        # a reason recorded for passages decided already, no passage marked (skipreason, 16 November 2026)
        return i18n.t("agentchanges.op.turn_skip_reason")
    key = OPS_SAID.get((op[0], op[1] if len(op) > 1 else None))
    return key() if key else str(e.get("what_changed") or "").rstrip(".")


def where_of(e: dict) -> str:
    """Where a change was: the participant and the screen, "Mabel, PETs", the GETs, or nothing for the whole
    project."""
    import gets as gets_mod
    target = e.get("target") if isinstance(e.get("target"), dict) else {}
    command = str(e.get("op") or "").split(" ", 1)[0]
    parts = [gets_mod.who(str(target["case"]))] if target.get("case") else []
    if command == "gets":
        parts.append(i18n.t("agentchanges.where.lpets") if target.get("case") else i18n.t("agentchanges.where.gets"))
    elif command in WHERE_SAID and (target.get("case") or command in ("codes", "trajectories")):
        parts.append(WHERE_SAID[command]())
    return ", ".join(parts)


def review(p, offset: int = 0, limit: int = REVIEW_RUNS, mark: bool = False) -> dict:
    """By an agent, as Project history shows it: the agents' changes grouped by run, newest run first, `limit` runs
    from `offset`, each run with its agent, when it began and last changed, its count, the request it gave, New
    while it holds a change he has not seen, and how it is undone, and each change with its line, where it was and
    whether Undo can take it back now. With `mark`, every change so far is seen once the answer is made, so New and
    Home's line go. The app's own undos are no agent's and are not listed, their changes marked undone."""
    root = p.root
    names = case_names(p)
    entries = read(root)
    runs = {r["id"]: r for r in all_runs(root)}
    seen = small(store(root) / SEEN) or {}
    seen_last = int(seen.get("last") or 0) if str(seen.get("last") or "0").isdigit() else 0
    alone = undone_alone(runs)
    groups: dict = {}
    for e in entries:
        if not by_agent(e):
            continue
        key = str(e.get("run") or "") or f"-{e.get('id')}"
        groups.setdefault(key, []).append(e)
    order = sorted(groups, key=lambda k: max(change_number(x.get("id")) for x in groups[k]), reverse=True)
    total = sum(len(v) for v in groups.values())
    new = sum(1 for v in groups.values() for x in v if change_number(x.get("id")) > seen_last)
    files = Files(root)
    # each change whose files can still be put back, by file, to find what stands in another's way
    live_by_file: dict = {}
    for e in entries:
        run = runs.get(str(e.get("run") or ""))
        step = step_in(run, ((run or {}).get("steps") or {}).get(e.get("id")))
        if not by_agent(e) or not step or e.get("id") in alone or (run or {}).get("undone"):
            continue
        for rel, s in step.items():
            live_by_file.setdefault(rel, []).append((change_number(e["id"]), e, s))
    shown = []
    for key in order[offset:offset + limit if limit else None]:
        mine = groups[key]
        run = runs.get(key) or {}
        out_changes = []
        for e in sorted(mine, key=lambda x: change_number(x.get("id")), reverse=True):
            out_changes.append(dict(change_view(e, run, alone, files, live_by_file, names), new=change_number(e.get("id")) > seen_last))
        out = {"id": key, "agent": agent_said(mine[0].get("agent")), "via": str(mine[0].get("via") or ""),
               "started": mine[0].get("at"), "last": mine[-1].get("at"), "count": len(mine),
               "request": next((agent_request(x) for x in mine if x.get("request")), ""),
               "new": any(c["new"] for c in out_changes), "changes": out_changes}
        if run.get("undone"):
            out["undone"] = {"at": run["undone"].get("at"), "by": run["undone"].get("by") or ""}
        out.update(run_action(run, mine, alone, files.fresh()))
        shown.append(out)
    answer = {"runs": shown, "total": total, "runs_total": len(order), "new": new,
              "new_runs": sum(1 for k in order if any(change_number(x.get("id")) > seen_last for x in groups[k]))}
    if mark and new:
        mark_seen(root)
    return answer


def agent_said(name) -> str:
    """An agent's name as the page shows it, cleaned as the agent log cleans it."""
    from agent_log import NAME_MOST, agent_words
    return agent_words(name, NAME_MOST)


def agent_request(e: dict) -> str:
    from agent_log import agent_words
    return agent_words(e.get("request"))


def change_view(e: dict, run: dict, alone: dict, files: Files, live_by_file: dict, names: dict) -> dict:
    """One change as By an agent lists it: its line and where, and its state. `ok`, Undo takes it back now.
    `undone`, undone alone, with when. `yours`, a file of it changed since by him, with which and when. `later`, a
    later change of another run's stands in its way, with its agent and when. `same`, a later change of its own run
    does, which Undo this run takes back first. `none`, it keeps no copies or its run is undone."""
    import cli
    out = {"id": e.get("id"), "at": e.get("at"), "line": line_of(e), "where": cli.scrub(where_of(e))}
    # turn skip's reason, the agent's words, cleaned as its request is (leaveout, 16 November 2026)
    if e.get("reason"):
        from agent_log import agent_words
        out["reason"] = agent_words(e.get("reason"))
    step = step_in(run, (run.get("steps") or {}).get(e.get("id")))
    if e.get("id") in alone:
        return dict(out, state="undone", undone_at=alone[e["id"]]["at"])
    if run.get("undone") or not undoable(step) or e.get("op") == "participant rename" or folder_gone(files.root, run, step):
        return dict(out, state="none")
    late = [rel for rel in sorted(step) if not files.stands(rel, step[rel])]
    if not late:
        return dict(out, state="ok")
    n = change_number(e.get("id"))
    for rel in late:
        later = [(m, x) for m, x, s in live_by_file.get(rel, []) if m > n and files.stands(rel, s)]
        if later:
            m, x = max(later, key=lambda t: t[0])
            if str(x.get("run") or "") == str(e.get("run") or ""):
                return dict(out, state="same")
            return dict(out, state="later", by=agent_said(x.get("agent")), by_at=x.get("at"))
    # a file that is there now says when, before one taken away since (a History chunk a later write replaced)
    rel = next((r for r in late if files.when(r)), late[0])
    return dict(out, state="yours", what=said_files([rel], names), changed_at=files.when(rel))


def run_action(run: dict, mine: list, alone: dict, files: Files) -> dict:
    """How a run is undone from By an agent: `undo` "changes" with the ids Undo puts back, newest first as each
    leaves the files for the next, every one of them for Undo this run or the others when a change cannot be, or
    "run", the whole run from its restore point, for a run whose changes keep no copies of their own (from before
    agentreview2) or an agent's undo, which `agents undo-run` refuses in place when a later change stands in its way.
    None when nothing can be undone."""
    if not run or run.get("undone"):
        return {"undo": None}
    steps = run.get("steps") or {}
    if any(not undoable(steps.get(e.get("id"))) for e in mine) and not any(e.get("id") in steps for e in mine):
        return {"undo": "run", "undo_n": len(mine), "whole": True}
    ids = []
    for e in sorted(mine, key=lambda x: change_number(x.get("id")), reverse=True):
        step = step_in(run, steps.get(e.get("id")))
        if e.get("id") in alone or not undoable(step) or e.get("op") == "participant rename" or folder_gone(files.root, run, step):
            continue
        if all(files.stands(rel, s) for rel, s in step.items()):
            ids.append(e["id"])
            files.undo(step)
    if not ids:
        return {"undo": None}
    return {"undo": "changes", "undo_ids": ids, "undo_n": len(ids), "whole": len(ids) == len(mine)}


# ------------------------------------------------------------------ the holds of before

HOLDS_FILE = "idiograph-holds.json"
HOLDS_LOCK = ".idiograph-holds.lock"


def clear_holds(root) -> int:
    """A project's actions that waited for his yes before approvals were removed (13 November 2026), dropped the
    first time the project is opened, never applied, and their count said once in the agent log. The holds file
    goes, with its lock. Answers how many waited."""
    path = Path(root) / HOLDS_FILE
    if not path.is_file():
        return 0
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        holds = data.get("holds") if isinstance(data, dict) else []
        n = sum(1 for h in holds or [] if isinstance(h, dict) and h.get("status") == "waiting")
    except (OSError, ValueError):
        n = 0
    try:
        path.unlink()
        (Path(root) / HOLDS_LOCK).unlink(missing_ok=True)
    except OSError:
        return 0
    if n:
        try:
            import agent_log
            name = srv.load_json(Path(root) / srv.PROJECT_FILE, {}).get("name") or Path(root).name
            agent_log.add(agent_log.entry(via="app", agent="", call="", code="cleared",
                                          line=i18n.t("agentchanges.holds_cleared", n=n), request="",
                                          project=str(name), op="holds cleared"))
        except Exception:        # the log never fails an open
            pass
    return n
