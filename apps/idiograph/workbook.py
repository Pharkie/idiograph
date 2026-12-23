#!/usr/bin/env python3
"""Reading and writing the annotation workbooks, with Excel fidelity as the hard constraint.

Every write goes through the same path: refuse if Excel holds the file open, load with
`rich_text=True`, touch only the annotation cells, pack the workbook whole in memory with the inline
strings Excel dislikes made into a shared-strings part, then write it into the same file in place
(`locks.write_over`, since wbguard, 13 November 2026, in place of a temp file put over the original by
`os.replace`, which iCloud Drive could keep apart as a copy named `<name> 2`). Column widths, fonts,
alignment, freeze panes, zoom and every untouched cell survive unchanged, which
`tests/test_idiograph.py` checks cell by cell against an untouched copy.

A case's workbook is the one its own files name by its stem, and when it is gone from its folder and
other workbooks stand there, every read and write refuses, never taking one for it (`displaced`).

The orange crux colour is theme 9, tint 0, the same value `gravity_build_annotated_xlsx.py` uses.
Do not approximate it with an RGB.
"""
from __future__ import annotations

import contextlib
import contextvars
import copy
import datetime as dt
import glob
import hashlib
import io
import json
import math
import os
import re
import shutil
import struct
import time
import zipfile
import zlib
from collections import Counter
from pathlib import Path
from xml.etree import ElementTree

import openpyxl
from openpyxl.cell.rich_text import CellRichText, TextBlock
from openpyxl.cell.text import InlineFont
from openpyxl.packaging.relationship import get_rels_path
from openpyxl.styles import Alignment, Font
from openpyxl.styles.cell_style import StyleArray
from openpyxl.styles.colors import Color
from openpyxl.utils import get_column_letter
from openpyxl.xml.constants import ARC_CONTENT_TYPES, CONTYPES_NS, XLSM, XLSX, XLTM, XLTX

import board_history  # the private recovery folder and its copy are shared with the boards (idg-ect)
import shared_strings  # keeps a line feed a line feed on Windows, before any save, and makes every save
# the family's one error, by the name every module here has always caught it by (family/errors.py)
import i18n
import locks
import spaces
from errors import WorkbookError  # noqa: F401

HEADER = ["Name", "Timestamp", "Experiential statements", "Transcript", "Exploratory notes", "Quote"]
# The quotes column was headed Key quotes until 22 October 2026, and Quote since (Adam's ruling). A
# workbook with either heading reads and writes the same, found by ROLE_TESTS, and the app never
# renames the heading of a workbook already there by itself. Since 23 October one op renames it on his
# word, `quote_heading`, through the API (the command line's quote-heading, MCP's quote_heading).
WIDTHS = {"A": 11.0, "B": 12.0, "C": 42.0, "D": 60.0, "E": 52.0, "F": 32.5}
# The analyst's notes on his own interventions. Never part of a new workbook: the column is added to
# a sheet the first time a note is written on it, in the first empty header cell after the last
# used one, which is G in the six columns above, and found by its header on every read after that.
NOTE_HEADER = "Interviewer notes"
NOTE_WIDTH = 42.0
# A raw source made from a Word table of transcript and notes carries them in columns of these
# headings, which no annotation role's test takes, so the source stays raw, and `create_from_source`
# puts each in its place (convert.RAW_NOTES and RAW_STATEMENTS, 19 October).
# Since 9 November 2026 (ayabuild12) a source's quotes come in a column of their own too, a line a quote, each
# paired with the statement on the same line by order (convert.RAW_QUOTES).
RAW_EXTRAS = {"notes": "en", "statements": "es", "quote lines": "kq"}
# Another speaker's turn, someone heard beside the interviewer and the participant (20 October),
# carries these words in a column of this heading, in the raw source and the annotated workbook alike
# (convert.CONTEXT). The app skips it when moving from passage to passage, and it can still be coded.
CONTEXT_HEADER = "Other speaker"
FONT = Font(name="Calibri", size=11)
HFONT = Font(name="Calibri", size=11, bold=True)
ALIGN = Alignment(wrap_text=True, vertical="top")
CRUX_THEME = 9
ORANGE = InlineFont(rFont="Calibri", sz=11, color=Color(theme=CRUX_THEME, tint=0.0))
PLAIN = InlineFont(rFont="Calibri", sz=11, color=Color(theme=1, tint=0.0))

ENTRY_SPLIT = re.compile(r"\n\s*\n")
ENTRY_JOIN = "\n\n"




# ---------------------------------------------------------------- lock guard

def lock_file(path: Path) -> Path:
    path = Path(path)
    return path.with_name("~$" + path.name)


def guard_excel(path: Path) -> None:
    """Refused while Excel holds the workbook open (its `~$` lock file), and nothing else: for a call that puts other
    bytes in the workbook's place whole (Reset demo, a demo shipped again), which must not refuse a workbook that is
    damaged or torn, since putting good bytes over it is what mends it (tornfollow3, train 429's area 427)."""
    lock = lock_file(path)
    if lock.exists():
        raise WorkbookError(i18n.t("server.open_excel_close_excel_first_2", name=Path(path).name))


def guard_lock(path: Path) -> None:
    """`guard_excel`, and a workbook that will not read refused in its line (`refuse_torn`): for a reader and a
    writer that changes the workbook in place, never for one that replaces it whole."""
    guard_excel(path)
    # a workbook a save left torn, its old bytes kept beside it, is refused here too (idg-ect), and a case's own
    # workbook damaged with no copy (idg-1smm)
    refuse_torn(path)


# ---------------------------------------------------------- the case's own workbook

# The files beside a workbook in its case's `Working/` folder that name it by its stem and have always moved with
# it, its progress file and its PETs boards at T1 (wbguard, 13 November 2026). A stem one of them names is a
# workbook of the case's own.
OWN_TAILS = (".progress.json", ".themes.json")


def numbered(stem: str, of: str) -> bool:
    """Whether `stem` is `of` with a number after a space, the name iCloud Drive gives a second file put at a
    name it still holds, `P1 Ada - EN & ES 2` of `P1 Ada - EN & ES`."""
    return bool(re.fullmatch(re.escape(of) + r" \d+", stem))


def displaced(path: Path) -> dict | None:
    """Whether `path`, a workbook of a case or a raw source in its `Source/`, stands where the case's own workbook is
    missing (wbguard, 13 November 2026). On 13 November a participant's workbook went from its folder during a run of
    writes and iCloud Drive left two copies, `<stem> 2.xlsx` and `<stem> 3.xlsx`, in its place, and the app took the
    newest for the case and wrote into it, under a progress file of its own and with none of its boards. So a case's
    workbook is known by its stem, the one its own files in `Working/` name (OWN_TAILS), and when that workbook is not
    in the folder while a copy named `<stem> N.xlsx` stands there, or no workbook of the case's own does and another
    workbook stands there, every read and write of the folder's workbooks refuses (`guard_place`) and nothing picks
    one. None when the case's workbook is there, or the case has no files of its own yet. Else `folder`, the case's
    folder, `missing`, the workbook's name, `found`, the names of the workbooks standing in its place, and
    `copies`, whether they are copies a sync app named. Only reads the two folders' names."""
    path = Path(path)
    folder = case_folder(path)
    try:
        held = [p.name for p in (folder / "Working").iterdir()]
    except OSError:
        return None
    known = {name[:-len(tail)] for name in held for tail in OWN_TAILS
             if name.endswith(tail) and len(name) > len(tail) and not name.startswith(".")}
    if not known:
        return None
    try:
        books = sorted(p.stem for p in folder.iterdir() if p.suffix.lower() == ".xlsx"
                       and not p.name.startswith(("~$", ".")) and p.is_file())
    except OSError:
        return None
    missing = sorted(known - set(books))
    if not missing:
        return None
    copies = [b for b in books if any(numbered(b, m) for m in missing)]
    own = (known & set(books)) - set(copies)
    if path.parent == folder and path.stem in own:
        return None
    if not copies and (own or not books):
        return None
    lost = next((m for m in missing if any(numbered(b, m) for b in copies)), missing[0])
    return {"folder": folder, "missing": f"{lost}.xlsx", "found": [f"{b}.xlsx" for b in (copies or books)],
            "copies": bool(copies)}


def displaced_said(found: dict) -> str:
    """The refusal `displaced` gives, in one plain line naming the folder by the case's label alone, the workbook
    that is missing and the files standing in its place."""
    import formats
    import server as srv
    said = {"folder": srv.display_case(found["folder"].name), "name": found["missing"],
            "found": formats.list_words(found["found"])}
    if found["copies"]:
        return i18n.t("server.workbook_missing_copies", **said)
    return i18n.t("server.workbook_missing_other", **said)


def guard_place(path: Path) -> None:
    """Refused in one line when `path` stands where its case's own workbook is missing (see `displaced`)."""
    found = displaced(path)
    if found is not None:
        raise WorkbookError(displaced_said(found))


def whole(path: Path) -> io.BytesIO:
    """A workbook's bytes read into memory whole, for a reader to open in place of the file (wbguard, 13 November
    2026). A save writes into the same file in place (`locks.write_over`), so a reader in another process could meet
    it half written: while another writer holds the case's lock, bytes that are not a whole workbook by their CRCs are
    read again after a short pause, up to `locks.WAIT`, and with the lock free they are taken as they are."""
    path = Path(path)
    lock = case_lock(path)
    limit = time.monotonic() + locks.WAIT
    waited = False

    def named(data: bytes) -> io.BytesIO:
        # the bytes carry the file's path as their `name`, as an open file does, for what reads or reports it
        out = io.BytesIO(data)
        out.name = str(path)
        return out

    while True:
        held_before = another_writer(lock)
        data = path.read_bytes()
        # the test `refuse_torn` will make: every member with a copy of the old bytes beside the file (a save under
        # way makes the copy first), else the members the readers open, so a bad byte in one of the rest is no reason
        # to wait (tornfollow review 5, idg-xs6e)
        copies = recovery_files(path)
        if not another_writer(lock):
            if (waited or held_before) and not whole_for_path(path, data, copies) and time.monotonic() < limit:
                # the writer that held the lock when these bytes were read has let go since: one more read of the
                # finished file (filesafe, idg-gmxt)
                waited = False
                continue
            refuse_torn(path, data)
            return named(data)
        waited = True
        if whole_for_path(path, data, copies):
            return named(data)
        if time.monotonic() >= limit:
            # the writer may let go between the read and this look: the file is read once more, and refused as busy
            # only when the lock is still held (filesafe, idg-gmxt)
            data = path.read_bytes()
            refuse_torn(path, data, wait=False)
            return named(data)
        time.sleep(locks.READ_PAUSE)


# ------------------------------------------------------------ cell contents

def split_entries(value) -> list[str]:
    """A cell holds one or more statements, notes or quotes, separated by a blank line.

    Same convention as `ipa_annotation_audit.py`. Extra blank lines are tolerated.
    """
    if value is None:
        return []
    return [p.strip() for p in ENTRY_SPLIT.split(str(value)) if p.strip()]


def join_entries(entries) -> str | None:
    kept = [spaces.entry(e).strip() for e in entries if e and e.strip()]
    return ENTRY_JOIN.join(kept) if kept else None


def field_to_lines(value) -> str:
    """Cell text for a textarea: one entry per line."""
    return "\n".join(split_entries(value))


def lines_to_field(text: str) -> str | None:
    """Textarea text back to a cell: one entry per line, blank lines ignored."""
    return join_entries((text or "").splitlines())


# A statement and its key quote are a pair, by place: the first quote in the key quotes cell is the
# first statement's, the second the second's. Once a turn has a quote, its cell holds one entry
# per statement, this mark for a statement with none, which every reader takes as empty, keeping
# its place. A turn with no quote at all keeps its cell empty.
NO_QUOTE = "(no quote)"


def no_quote(text) -> bool:
    """An entry that stands for no quote, spacing and case aside, as Excel may hold it too."""
    return " ".join(str(text or "").split()).lower() == NO_QUOTE


def quote_entries(value) -> list[str]:
    """The key quotes cell by place: every entry, "(no quote)" read as an empty one."""
    return ["" if no_quote(e) else e for e in split_entries(value)]


def one_entry(text) -> str:
    """A statement or a quote as one entry of its cell: stripped, with no blank line inside."""
    return ENTRY_SPLIT.sub("\n", spaces.entry(text).strip())


def _closed(entries) -> list[str]:
    """Entries with each run of spaces one space, for comparing a cell as it is held with what a save would write."""
    return [spaces.entry(e) for e in entries]


def pair_entries(statements, quotes) -> list[dict]:
    """The pairs of a turn, by order: the first quote with the first statement. A statement past
    the last quote has an empty one, and a quote past the last statement is a pair of its own with
    an empty statement. A place past the statements with no quote in it is no pair."""
    statements, quotes = list(statements or []), list(quotes or [])
    out = [{"es": s, "kq": quotes[i] if i < len(quotes) else ""} for i, s in enumerate(statements)]
    out += [{"es": "", "kq": q} for q in quotes[len(statements):] if q]
    return out


def pairs_of(es_value, kq_value) -> list[dict]:
    """A turn's pairs from its two cells."""
    return pair_entries(split_entries(es_value), quote_entries(kq_value))


def unpaired(es_value, kq_value) -> bool:
    """A turn whose quotes are not one a statement: at least one quote, and a count of entries in
    its key quotes cell that differs from its statements'. Such a turn pairs by order on screen
    and is listed as Quotes to pair until it is saved paired."""
    places = quote_entries(kq_value)
    return any(places) and len(places) != len(split_entries(es_value))


def passage_version(es_value, en_value, kq_value) -> str:
    """What a passage's three cells hold, as a short hash a save carries back, so a save over a
    passage changed since the page or an agent read it can be refused (18 October). The entries are
    hashed, never the spacing, so a cell Excel spelled otherwise reads the same."""
    held = [split_entries(es_value), split_entries(en_value), quote_entries(kq_value)]
    return hashlib.sha1(json.dumps(held, ensure_ascii=False).encode("utf-8")).hexdigest()[:12]


# ------------------------------------------------- a quote across her passages

# One quote may run on from its statement's passage into the same speaker's passages next to it (quotespan,
# Adam, 30 October 2026: "Adjacent passages may combine into one block quote with a timecode range"). It is
# still one quote, kept in its statement's own row as the words alone, the pieces in transcript order joined
# with an ellipsis as pieces of one passage always were, so an older Idiograph shows the same words. Nothing
# else is stored: which passages a quote takes in is found from its words each time it is read, as where a
# quote stands in its one passage always was (`quote_reach`), so a passage corrected, trimmed or replaced
# under a piece is followed as a quote of one passage is. Two passages are adjacent when they are the same
# speaker's, on the same sheet, with nothing but the interviewer's turns between, so no participant passage,
# hers or another speaker's, is ever skipped. The page holds the same rule in family/static/quote.js.
QUOTE_CUT = re.compile(r"\s*(?:…|\.\.\.|\[[^\]]*\])\s*")
DOUBLE_MARKS = "\"“”"
SINGLE_MARKS = "'‘’"
# the two timecodes of a quote that takes in more than one passage, "25:51–26:50", as the thesis writes them
RANGE_DASH = "–"


def quote_pieces(quote) -> list[str]:
    """A quote's pieces as the page finds them (`quoteSpans` in quote.js): the inverted commas round the whole
    set aside, cut at an ellipsis, three dots or a clarifying insert in square brackets, a piece with no letter
    or digit dropped."""
    body = str(quote or "").strip()
    if not body or no_quote(body):
        return []
    if body[0] in DOUBLE_MARKS or body[-1] in DOUBLE_MARKS:
        body = body.lstrip(DOUBLE_MARKS).rstrip(DOUBLE_MARKS)
    elif len(body) > 1 and body[0] in SINGLE_MARKS and body[-1] in SINGLE_MARKS:
        body = body[1:-1]
    return [p.strip() for p in QUOTE_CUT.split(body) if any(ch.isalnum() for ch in p)]


def _fold(ch: str) -> str:
    if ch in "‘’":
        return "'"
    if ch in "“”":
        return '"'
    low = ch.lower()
    return low if len(low) == 1 else ch


def _flat(text) -> tuple[str, list[int]]:
    """A passage with each run of spaces one space and every character folded, and where each character of
    that stands in the passage itself."""
    flat, at = [], []
    for i, ch in enumerate(str(text or "")):
        if ch.isspace():
            if flat and flat[-1] == " ":
                continue
            flat.append(" ")
        else:
            flat.append(_fold(ch))
        at.append(i)
    return "".join(flat), at


def quote_reach(quote, texts, home: int = 0) -> list[tuple[int, int, int]]:
    """Where a quote stands among a speaker's adjacent passages, `texts` in transcript order and `home` the
    place of its statement's own passage among them: one (passage, start, end) a piece, or [] when its words
    are not there. Each piece is found after the one before, in the same passage or the next, so the passages
    a quote takes in run unbroken, each holding at least one piece, and its own passage always among them. Its
    own passage is tried alone first, as a quote of one passage was always found, then running on into the
    passages after it, then starting in those before. The spaces, the case and the curly marks are set aside as
    the page sets them aside."""
    pieces = quote_pieces(quote)
    texts = list(texts or [])
    if not pieces or not 0 <= home < len(texts):
        return []
    wants = ["".join(_fold(c) for c in " ".join(p.split())) for p in pieces]
    flats: dict[int, tuple[str, list[int]]] = {}
    failed: set = set()

    def flat(t: int) -> tuple[str, list[int]]:
        if t not in flats:
            flats[t] = _flat(texts[t])
        return flats[t]

    def find(i: int, t: int, start: int):
        if i == len(wants):
            return [] if t >= home else None
        if (i, t, start) in failed:
            return None
        for turn, frm in ((t, start), (t + 1, 0)):
            # a new passage only once this one holds a piece, and never past the texts
            if (turn != t and i == 0) or turn >= len(texts):
                continue
            words, at = flat(turn)
            # A speech mark moved across a cut belongs to the omission, never the highlight.
            want = wants[i]
            k = words.find(want, frm)
            if k < 0 and i and want.startswith('"'):
                mark = words.find('"', frm)
                if mark < 0:
                    continue
                want = want[1:].lstrip()
                k = words.find(want, mark + 1)
                if k > 0 and words[k - 1].isalnum():
                    continue
            if k < 0:
                continue
            rest = find(i + 1, turn, k + len(want))
            if rest is not None:
                return [(turn, at[k], at[k + len(want) - 1] + 1)] + rest
        failed.add((i, t, start))
        return None

    # each passage before her own holds a piece at least, so a quote of n pieces starts no further back than n - 1
    for first in range(home, max(-1, home - len(pieces)), -1):
        found = find(0, first, 0)
        if found:
            return found
    return []


def interviewer_name(where=None) -> str:
    """The interviewer's name, the speaker whose turns are context, or empty with no settings to read: the
    project's own since viewbuild (17 November 2026), `interviewer` in the project file of the project `where`
    (a workbook or a folder) belongs to, and for a project whose file has none, or with no `where`, the app's
    settings' as every project read it until then."""
    try:
        import server as srv
        if where is not None:
            root = srv.project_of(Path(where))
            if root is not None:
                try:
                    data = json.loads((Path(root) / srv.PROJECT_FILE).read_text(encoding="utf-8"))
                except (OSError, ValueError):
                    data = {}
                held = " ".join(str(data.get("interviewer") or "").split()) if isinstance(data, dict) else ""
                if held:
                    return held
        return str(srv.config().get("interviewer") or "").strip()
    except Exception:  # noqa: BLE001  a read with no server set up has no interviewer
        return ""


def speakers_run(rows: list[dict], i: int, interviewer: str, most: int) -> tuple[list[int], int]:
    """The passages a quote of `rows[i]` may take in, as indexes into `rows`, a sheet's rows in order each with
    its `name` and, for another speaker's turn the workbook marks, `context`, and the place of `i` among them:
    the same speaker's passages either side, up to `most` each way, adjacent with nothing but the interviewer's
    turns, or rows with no speaker, between."""
    who = _norm(interviewer)
    me = _norm(rows[i].get("name"))
    if not me or me == who or rows[i].get("context"):
        return [i], 0
    before, after = [], []
    for step, into in ((-1, before), (1, after)):
        k = i + step
        while 0 <= k < len(rows) and len(into) < most:
            name = _norm(rows[k].get("name"))
            if name and name != who:
                if name != me or rows[k].get("context"):
                    break
                into.append(k)
            k += step
    return before[::-1] + [i] + after, len(before)


def quote_turns(rows: list[dict], i: int, quote, interviewer: str | None = None) -> list[tuple[int, int, int]]:
    """Where the quote of the statement on `rows[i]` stands: one (row index, start, end) a piece, in its own
    passage and the same speaker's adjacent ones (see `quote_reach`), [] when its words are not there.
    `interviewer` is read from Settings when not given, and only when the quote is not in its own passage."""
    pieces = quote_pieces(quote)
    if not pieces:
        return []
    own = quote_reach(quote, [rows[i].get("text") or ""], 0)
    if own or len(pieces) < 2:
        return [(i, s, e) for _, s, e in own]
    run, home = speakers_run(rows, i, interviewer_name() if interviewer is None else interviewer, len(pieces) - 1)
    return [(run[t], s, e) for t, s, e in quote_reach(quote, [rows[k].get("text") or "" for k in run], home)]


def time_span(first: int | None, last: int | None, form: str | None = None) -> str:
    """The timecode of a quote that takes in more than one passage, from the first passage's to the last's,
    "25:51–26:50", one time where the two read the same or one is missing."""
    times = [t for t in (timecode(first, form), timecode(last, form)) if t]
    if len(times) == 2 and times[0] == times[1]:
        times = times[:1]
    return RANGE_DASH.join(times)




class StaleTurn(WorkbookError):
    """A save over a passage that has changed since it was read. It carries the passage as it now
    reads, for the page to show beside what was typed."""

    def __init__(self, now: dict):
        super().__init__(i18n.t("server.passage_changed_since_page_loaded"))
        self.now = now


def pairs_to_cells(pairs) -> tuple[str | None, str | None]:
    """Pairs back to the two cells. The statements go in order. Once any quote is there the key
    quotes cell holds one entry a statement, "(no quote)" for one with none, and a quote whose
    statement is empty is kept after them, so nothing written is lost and no other pair moves. With
    no quote at all the key quotes cell is empty."""
    kept, loose = [], []
    for pair in pairs or []:
        if isinstance(pair, dict):
            statement, quote = pair.get("es"), pair.get("kq")
        else:
            statement, quote = pair
        statement, quote = one_entry(statement), one_entry(quote)
        if no_quote(quote):
            quote = ""
        if statement:
            kept.append((statement, quote))
        elif quote:
            loose.append(quote)
    es = join_entries([s for s, _ in kept])
    if not loose and not any(q for _, q in kept):
        return es, None
    return es, ENTRY_JOIN.join([q or NO_QUOTE for _, q in kept] + loose)


# ------------------------------------------------------------------- columns

ROLE_TESTS = {
    "name": lambda h: h in ("name", "speaker"),
    "ts": lambda h: h in ("timestamp", "time", "timecode"),
    "es": lambda h: "experien" in h and "state" in h,
    "transcript": lambda h: h in ("transcript", "text") or h.startswith("transcript"),
    "en": lambda h: "explor" in h,
    "kq": lambda h: "key quote" in h or h in ("quote", "quotes"),
    "note": lambda h: "interviewer note" in h,
    "ctx": lambda h: h == "other speaker",
}


def header_row(ws) -> list:
    """The first row's values. Works on a read-only worksheet as well as a normal one."""
    try:
        return list(next(ws.iter_rows(min_row=1, max_row=1, values_only=True)))
    except StopIteration:
        return []


def detect_columns(ws) -> dict[str, int]:
    """Map role to 1-based column by reading the header row, so other layouts can be added later."""
    found: dict[str, int] = {}
    for c, raw in enumerate(header_row(ws)[:12], start=1):
        if raw is None:
            continue
        h = str(raw).strip().lower()
        for role, test in ROLE_TESTS.items():
            if role not in found and test(h):
                found[role] = c
                break
    return found


def is_raw_source(cols: dict[str, int]) -> bool:
    """A raw transcript workbook: speaker, timestamp and transcript, with no annotation columns."""
    return {"name", "ts", "transcript"} <= set(cols) and not ({"es", "en", "kq"} & set(cols))


# --------------------------------------------------------------- timestamps

def ts_seconds(value) -> int | None:
    if isinstance(value, dt.time):
        return value.hour * 3600 + value.minute * 60 + value.second
    if isinstance(value, dt.datetime):
        return value.hour * 3600 + value.minute * 60 + value.second
    if isinstance(value, (int, float)):           # Excel serial fraction of a day
        return int(round(float(value) * 86400))
    if isinstance(value, str):
        parts = value.strip().split(":")
        try:
            nums = [int(p) for p in parts]
        except ValueError:
            return None
        if len(nums) == 3:
            return nums[0] * 3600 + nums[1] * 60 + nums[2]
        if len(nums) == 2:
            return nums[0] * 60 + nums[1]
    return None


# How a project writes its timecodes (Adam, 28 October), each named by itself at an hour and a quarter:
# 75:12, the hours folded into the minutes, 1:15:12, the hours once past the hour, and 01:15:12, the hours
# always. Kept as `timecodes` in the project file, a project with none reading 1:15:12. Every timecode the
# app shows follows it: the transcript, the player, the boards, print, Word and the command line's turn
# lines. The statements CSV, the notes export, the workbook's own cell, QDPX and --json keep their own.
TIMECODES = ("75:12", "1:15:12", "01:15:12")
TIMECODES_DEFAULT = "1:15:12"


def timecodes_of(value) -> str:
    """A project file's `timecodes` as one of the three, 1:15:12 for anything else or none."""
    return value if value in TIMECODES else TIMECODES_DEFAULT


def timecode(seconds: int | None, form: str | None = TIMECODES_DEFAULT) -> str:
    """`seconds` written the way `form` says, one of TIMECODES, an empty string for no time. The minutes
    and the seconds always take two digits, 00:05 at five seconds, and past ten hours the hours take as
    many as they need."""
    if seconds is None:
        return ""
    t = max(0, int(seconds))
    form = timecodes_of(form)
    if form == "75:12":
        return f"{t // 60:02d}:{t % 60:02d}"
    rest = f"{(t % 3600) // 60:02d}:{t % 60:02d}"
    if form == "01:15:12":
        return f"{t // 3600:02d}:{rest}"
    return f"{t // 3600}:{rest}" if t >= 3600 else rest


def timecodes_at(root) -> str:
    """The timecodes of the project at `root`, its project file's `timecodes`, 1:15:12 with no file."""
    try:
        import server as srv
        data = json.loads((Path(root) / srv.PROJECT_FILE).read_text(encoding="utf-8"))
    except (ImportError, OSError, ValueError, TypeError):
        return TIMECODES_DEFAULT
    return timecodes_of(data.get("timecodes") if isinstance(data, dict) else None)


def timecodes_for(path) -> str:
    """The timecodes of the project a workbook belongs to (see `server.project_of`), 1:15:12 for a path
    under no project."""
    try:
        import server as srv
        root = srv.project_of(Path(path))
    except Exception:  # noqa: BLE001  a read with no server set up reads the default
        return TIMECODES_DEFAULT
    return timecodes_at(root) if root is not None else TIMECODES_DEFAULT


def hhmmss(seconds: int | None) -> str:
    """The export convention, matching the reference CSV."""
    if seconds is None:
        return ""
    return f"{seconds // 3600:02d}:{(seconds % 3600) // 60:02d}:{seconds % 60:02d}"


TIMECODE = re.compile(r"(\d{1,4}):(\d{2})(?::(\d{2}))?")


def parse_timecode(value) -> int | None:
    """A timecode typed into the turn editor, `MM:SS` or `H:MM:SS`, as seconds.

    `MM:SS` may carry the hours flattened into the minutes, which is how a project kept at 75:12 prefills
    the box past the hour, so `75:10` reads as an hour and a quarter. Anything else is None.
    """
    if value is None:
        return None
    m = TIMECODE.fullmatch(str(value).strip())
    if not m:
        return None
    if m.group(3) is None:
        minutes, seconds = int(m.group(1)), int(m.group(2))
        return None if seconds >= 60 else minutes * 60 + seconds
    hours, minutes, seconds = int(m.group(1)), int(m.group(2)), int(m.group(3))
    if minutes >= 60 or seconds >= 60:
        return None
    return hours * 3600 + minutes * 60 + seconds


def timecode_like(template, seconds: int):
    """`seconds` in the representation `template` holds, so a new timecode sits among its
    neighbours the way they were written: a `datetime.time`, a datetime, a fraction of a day, or a
    string of the same shape. `ts_seconds` reads every one of them back."""
    seconds = max(0, int(seconds))
    hours, minutes, secs = seconds // 3600, (seconds % 3600) // 60, seconds % 60
    if isinstance(template, dt.datetime):
        return template.replace(hour=min(hours, 23), minute=minutes, second=secs, microsecond=0)
    if isinstance(template, (int, float)) and not isinstance(template, bool):
        return seconds / 86400
    if isinstance(template, str):
        parts = template.strip().split(":")
        if len(parts) == 2:
            return f"{seconds // 60:02d}:{secs:02d}"
        if len(parts) == 3:
            return f"{hours:0{max(1, len(parts[0]))}d}:{minutes:02d}:{secs:02d}"
    return dt.time(min(hours, 23), minutes, secs)


def _write_timecode(ws, cols: dict[str, int], row: int, seconds: int, template=None) -> None:
    """Write a timecode into one row, in the form that row, or failing that its neighbours, uses."""
    cell = ws.cell(row, cols["ts"])
    if template is None:
        for r in (row, row - 1, row + 1):
            if 2 <= r <= ws.max_row and ws.cell(r, cols["ts"]).value is not None:
                template = ws.cell(r, cols["ts"]).value
                break
    cell.value = timecode_like(template, seconds)


# --------------------------------------------------------------- rich text

def font_key(font: InlineFont | None):
    if font is None:
        return None
    c = font.color
    return (
        getattr(c, "theme", None) if c is not None else None,
        getattr(c, "tint", None) if c is not None else None,
        getattr(c, "rgb", None) if c is not None and c.type == "rgb" else None,
        font.rFont, font.sz, font.b, font.i, font.u, font.strike,
    )


def is_crux_font(font: InlineFont | None) -> bool:
    if font is None or font.color is None:
        return False
    return getattr(font.color, "theme", None) == CRUX_THEME


def cell_runs(value) -> list[dict]:
    """A transcript cell as a list of {text, crux} runs, in order."""
    if value is None:
        return []
    if not isinstance(value, CellRichText):
        return [{"text": str(value), "crux": False}]
    runs = []
    for block in value:
        if isinstance(block, TextBlock):
            runs.append({"text": block.text, "crux": is_crux_font(block.font)})
        else:
            runs.append({"text": str(block), "crux": False})
    return _coalesce_display(runs)


def _coalesce_display(runs: list[dict]) -> list[dict]:
    out: list[dict] = []
    for r in runs:
        if not r["text"]:
            continue
        if out and out[-1]["crux"] == r["crux"]:
            out[-1]["text"] += r["text"]
        else:
            out.append(dict(r))
    return out


def plain_text(value) -> str:
    if value is None:
        return ""
    if isinstance(value, CellRichText):
        return "".join(b.text if isinstance(b, TextBlock) else str(b) for b in value)
    return str(value)


def _char_fonts(value) -> tuple[str, list[InlineFont | None]]:
    """Explode a cell into its characters and the font carried by each, so a span can be re-fonted
    without disturbing any other run."""
    text = plain_text(value)
    fonts: list[InlineFont | None] = []
    if isinstance(value, CellRichText):
        for block in value:
            if isinstance(block, TextBlock):
                fonts.extend([block.font] * len(block.text))
            else:
                fonts.extend([None] * len(str(block)))
    else:
        fonts = [None] * len(text)
    return text, fonts


def _is_unremarkable(font: InlineFont | None) -> bool:
    """A run carrying no formatting worth keeping: the default body text of the cell."""
    if font is None:
        return True
    if font.b or font.i or font.u or font.strike:
        return False
    c = font.color
    return c is None or getattr(c, "theme", None) == 1


def _rebuild(text: str, fonts: list[InlineFont | None]):
    """Characters and fonts back into a cell value. A cell left with nothing but body text goes
    back to a plain string, which is what an untouched transcript cell looks like."""
    if all(_is_unremarkable(f) for f in fonts):
        return text
    blocks: list = []
    start = 0
    for i in range(1, len(text) + 1):
        if i == len(text) or font_key(fonts[i]) != font_key(fonts[start]):
            chunk, font = text[start:i], fonts[start]
            blocks.append(TextBlock(font, chunk) if font is not None else chunk)
            start = i
    return CellRichText(*blocks)


def apply_crux(value, start: int, end: int, remove: bool):
    """Mark or unmark [start, end) of a transcript cell. Returns the new cell value."""
    text, fonts = _char_fonts(value)
    if not 0 <= start < end <= len(text):
        raise WorkbookError(i18n.t("server.selection_inside_passage_select_phrase"))
    if remove:
        # Take the font of whatever sits next to the mark, so clearing it folds the span back into
        # the run it was carved out of rather than leaving a separate block behind.
        before = fonts[start - 1] if start > 0 and not is_crux_font(fonts[start - 1]) else None
        after = fonts[end] if end < len(fonts) and not is_crux_font(fonts[end]) else None
        if before is not None:
            replacement = before
        elif after is not None:
            replacement = after
        elif (start > 0 and not is_crux_font(fonts[start - 1])) or (end < len(fonts) and not is_crux_font(fonts[end])):
            replacement = None                      # the neighbour is plain text with no run of its own
        else:
            replacement = PLAIN
        for i in range(start, end):
            fonts[i] = replacement
    else:
        for i in range(start, end):
            fonts[i] = ORANGE
    return _rebuild(text, fonts)


def crux_marks(value) -> list[tuple[str, InlineFont | None]]:
    """Every orange stretch of a cell, with the font it carries. Adjacent orange runs read as one,
    the way `cell_runs` reports them."""
    text, fonts = _char_fonts(value)
    marks: list[tuple[str, InlineFont | None]] = []
    i = 0
    while i < len(text):
        if not is_crux_font(fonts[i]):
            i += 1
            continue
        j = i
        while j < len(text) and is_crux_font(fonts[j]):
            j += 1
        marks.append((text[i:j], fonts[i]))
        i = j
    return marks


def rekey_crux(old_value, new_text: str) -> tuple[object, list[str]]:
    """Carry a cell's orange runs onto rewritten text, by phrase.

    A mark whose phrase still occurs keeps its highlight at the first occurrence in the new text,
    in the font it already carried, so a run written by the build script and one written by `h`
    both come through as they were. A mark whose phrase has gone is dropped and named, so the
    interface can say which. Everything between the marks is the cell's body text: the text has
    been rewritten, so there is no character-by-character run to keep it on.

    Nothing about the cell itself is decided here. The caller keeps the cell, its style and its
    fill, and takes back only the value.
    """
    fonts: list[InlineFont | None] = [None] * len(new_text)
    dropped: list[str] = []
    for phrase, font in crux_marks(old_value):
        at = new_text.find(phrase)
        if at < 0:
            dropped.append(phrase)
            continue
        for i in range(at, at + len(phrase)):
            fonts[i] = font or ORANGE
    return _rebuild(new_text, fonts), dropped


def crux_span_at(value, start: int, end: int) -> tuple[int, int] | None:
    """The full orange run covering the selection, or None when the selection is not all orange."""
    text, fonts = _char_fonts(value)
    if not 0 <= start < end <= len(text):
        return None
    if not all(is_crux_font(f) for f in fonts[start:end]):
        return None
    a, b = start, end
    while a > 0 and is_crux_font(fonts[a - 1]):
        a -= 1
    while b < len(fonts) and is_crux_font(fonts[b]):
        b += 1
    return a, b


# ------------------------------------------------------------------ reading

def read_case(path: Path, form: str | None = None) -> dict:
    """The whole workbook as the interface needs it: sheets, rows, runs, existing annotations, each
    row's timecode written as `form` says, by default as its project's timecodes say (see `timecode`)."""
    path = Path(path)
    guard_place(path)
    form = form or timecodes_for(path)
    guard_lock(path)
    wb = openpyxl.load_workbook(whole(path), rich_text=True)
    sheets = []
    for ws, cols in _passage_sheets(wb):
        rows = []
        for r, name, tval, dval in _passages(ws, cols):
            es_value = ws.cell(r, cols["es"]).value if "es" in cols else None
            kq_value = ws.cell(r, cols["kq"]).value if "kq" in cols else None
            rows.append({
                "sheet": ws.title,
                "row": r,
                "name": (str(name).strip() if name is not None else ""),
                "seconds": ts_seconds(tval),
                "time": timecode(ts_seconds(tval), form),
                "runs": cell_runs(dval),
                "text": plain_text(dval),
                "es": field_to_lines(es_value),
                "en": field_to_lines(ws.cell(r, cols["en"]).value) if "en" in cols else "",
                # the quotes themselves, "(no quote)" left out, and the pairs by place beside them
                "kq": "\n".join(q for q in quote_entries(kq_value) if q),
                "pairs": pairs_of(es_value, kq_value),
                "unpaired": unpaired(es_value, kq_value),
                # what the three cells hold now, which a save carries back (see `passage_version`)
                "v": passage_version(es_value, ws.cell(r, cols["en"]).value if "en" in cols else None, kq_value),
                # a sheet with no Interviewer notes column reads every note as empty
                "note": field_to_lines(ws.cell(r, cols["note"]).value) if "note" in cols else "",
                # another speaker's turn, skipped when moving from passage to passage (20 October)
                "context": bool("ctx" in cols and str(ws.cell(r, cols["ctx"]).value or "").strip()),
            })
        sheets.append({"name": ws.title, "columns": cols, "rows": rows})
    wb.close()
    return {"path": str(path), "name": path.stem, "sheets": sheets}


def _passage_sheets(wb):
    """Each sheet `read_case` reads, one with a name, a timestamp and a transcript column, with its columns."""
    for ws in wb.worksheets:
        cols = detect_columns(ws)
        if {"name", "ts", "transcript"} <= set(cols):
            yield ws, cols


def _passages(ws, cols):
    """Each row of a sheet `read_case` reads as a passage, its number with its name, timestamp and transcript
    values, a row with all three empty left out."""
    for r in range(2, ws.max_row + 1):
        name = ws.cell(r, cols["name"]).value
        tval = ws.cell(r, cols["ts"]).value
        dval = ws.cell(r, cols["transcript"]).value
        if name is None and tval is None and dval is None:
            continue
        yield r, name, tval, dval


def outline_of(wb) -> list[dict]:
    """The sheets of a workbook already open as the counts read them (`rounds.build_rounds` and
    `rounds.summary`): each passage's sheet, row, speaker, seconds, statements and whether it is another
    speaker's, read exactly as `read_case` reads them, and nothing else. A save hands it back from the workbook
    it has just written, so the page's counts come without reading the file a second time (savespeed, 11
    November 2026)."""
    sheets = []
    for ws, cols in _passage_sheets(wb):
        rows = [{"sheet": ws.title, "row": r, "name": (str(name).strip() if name is not None else ""),
                 "seconds": ts_seconds(tval),
                 "es": field_to_lines(ws.cell(r, cols["es"]).value if "es" in cols else None),
                 "context": bool("ctx" in cols and str(ws.cell(r, cols["ctx"]).value or "").strip())}
                for r, name, tval, _dval in _passages(ws, cols)]
        sheets.append({"name": ws.title, "rows": rows})
    return sheets


# ------------------------------------------------------------------ writing

# The files this process last wrote, each by its path with its modification time after the write (20
# October): the server asks it to tell a change from another of its own windows, which an open board takes
# by itself, from a change made outside the app, by an AI agent's command line or by hand on the file,
# which a board says with Changes made elsewhere. The command line runs in a process of its own, so what it
# writes is never noted here. The server keeps the list in the app's own state across a restart, through
# WRITTEN_HOOK, called after each note, and `still_written` when it starts.
WRITTEN: dict[str, list | int] = {}
WRITTEN_HOOK = None
# the most files the list keeps, the oldest noted dropped first
WRITTEN_MOST = 500


def note_written(path) -> None:
    try:
        key = str(Path(path).resolve())
        st = Path(path).stat()
    except OSError:
        return
    WRITTEN.pop(key, None)
    # time and size, so a rewrite inside one tick of a coarse clock to another size is not taken for the app's own
    # (seenmark); an entry kept as a bare time, by an earlier run, is compared by the time alone
    WRITTEN[key] = [st.st_mtime_ns, st.st_size]
    while len(WRITTEN) > WRITTEN_MOST:
        WRITTEN.pop(next(iter(WRITTEN)))
    if WRITTEN_HOOK is not None:
        try:
            WRITTEN_HOOK(dict(WRITTEN))
        except Exception:
            pass


def _stands_as(was, st) -> bool:
    """Whether a file's stat is the mark `WRITTEN` holds: `[time, size]`, or a bare time kept before the size was
    (compared by the time alone, never read as changed for its form)."""
    if isinstance(was, bool):
        return False
    if isinstance(was, int):
        return st.st_mtime_ns == was
    if isinstance(was, (list, tuple)) and len(was) == 2 and all(isinstance(v, int) and not isinstance(v, bool) for v in was):
        return st.st_mtime_ns == was[0] and st.st_size == was[1]
    return False


def still_written(saved) -> dict:
    """Of a list kept from an earlier run, the files that still stand as that run last wrote them. A file
    changed since, or gone, is left out, so a change made while the app was closed is still one from outside."""
    out: dict = {}
    if not isinstance(saved, dict):
        return out
    for key, when in saved.items():
        if not isinstance(key, str):
            continue
        try:
            if _stands_as(when, Path(key).stat()):
                out[key] = when
        except OSError:
            continue
    return out


def written_here(path) -> bool:
    """True when the file stands as this process last wrote it, in time and size, False when it has changed since or
    this process never wrote it."""
    try:
        was = WRITTEN.get(str(Path(path).resolve()))
        return was is not None and _stands_as(was, Path(path).stat())
    except OSError:
        return False


# ------------------------------------------------- a workbook kept whole through a save (idg-ect, 16 December 2026)
# A workbook is written in place (`locks.write_over`), so a save killed part way, or one that meets a full disk, left a
# torn file and no copy of the old one. As for a board (`board_history`, idg-2gp), the old bytes are kept whole in a
# private folder, `Working/idiograph-recovery/`, named by the workbook's stem and the SHA-256 of the bytes, before the
# first byte of the file changes, and taken away once the new bytes are flushed.
RECOVERY = "idiograph-recovery"


def is_whole(data: bytes) -> bool:
    """Whether `data` is a zip containing the workbook part whose every member passes its CRC. Any failure of the test is
    not whole, never an error out of the caller: a damaged flag bit makes `testzip` raise RuntimeError (encrypted)
    and an unknown compression method NotImplementedError, and a listing that asks this of every workbook would
    otherwise fail for the whole project (tornfollow review 2)."""
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            return book_member(z) is not None and z.testzip() is None
    except ZIP_FAILS:
        return False


# what a damaged zip raises when it is opened or a member read: a damaged flag bit (encrypted) RuntimeError, an unknown
# compression method NotImplementedError, the rest the zip's own and the decompressor's
ZIP_FAILS = (zipfile.BadZipFile, OSError, EOFError, ValueError, zlib.error, RuntimeError, NotImplementedError, KeyError,
             IndexError, struct.error)

# the members of a workbook its readers open (openpyxl, and the search's own read): a bad CRC in any other, docProps/app.xml,
# a thumbnail or the printer settings, leaves every word readable, and the next save writes the zip whole again
# (tornfollow review 3). Under `xl/` the readers open no calculation chain (`xl/calcChain.xml`, which Excel writes for
# a workbook with formulas) and no picture (`xl/media/`: openpyxl skips images with no Pillow, which is not shipped),
# and a zip with no workbook part is no workbook at all, which openpyxl meets with a raw KeyError (idg-rvqn, idg-xs6e)
READ_MEMBERS = ("[Content_Types].xml", "_rels/", "xl/", "docProps/core.xml", "docProps/custom.xml")
NOT_READ = ("xl/printerSettings/", "xl/calcChain.xml", "xl/media/")
BOOK_MEMBER = "xl/workbook.xml"
# Only the noncanonical fallback parses the content-type manifest. Four MiB leaves room for tens of thousands of
# declarations while bounding the expanded XML the fallback allocates.
MANIFEST_LIMIT = 4 << 20


class _ContentTypesTree(ElementTree.TreeBuilder):
    def doctype(self, name, pubid, system):
        # An OOXML content-type manifest needs no DTD or entity declarations.
        raise ElementTree.ParseError("DOCTYPE in content types")


def book_member(z: zipfile.ZipFile) -> str | None:
    """The workbook part: try the usual Excel name first, otherwise its content type as openpyxl does (idg-9el4)."""
    if BOOK_MEMBER in z.namelist():
        return BOOK_MEMBER
    try:
        info = z.getinfo(ARC_CONTENT_TYPES)
        # OOXML uses stored or deflated ZIP members. Other methods can decompress without a bound on older Python.
        if info.file_size > MANIFEST_LIMIT or info.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED):
            return None
        with z.open(info) as member:
            raw = member.read(MANIFEST_LIMIT + 1)
        if len(raw) > MANIFEST_LIMIT:
            return None
        parser = ElementTree.XMLParser(target=_ContentTypesTree())
        root = ElementTree.fromstring(raw, parser=parser)
    except (ElementTree.ParseError, LookupError, ValueError):
        return None
    if root.tag != f"{{{CONTYPES_NS}}}Types":
        return None
    overrides = root.findall(f"{{{CONTYPES_NS}}}Override")
    for content_type in (XLTM, XLTX, XLSM, XLSX):
        for part in overrides:
            if part.get("ContentType") != content_type:
                continue
            name = part.get("PartName", "")
            if not name.startswith("/"):
                return None
            name = name[1:]
            if not name or z.getinfo(name).is_dir():
                return None
            return name
    return None


def reads_whole(data: bytes) -> bool:
    """Whether `data` is a zip whose members the readers open all pass their CRC (`READ_MEMBERS`), the test for a
    case's own workbook with no copy of its old bytes beside it: damage only in a member no reader opens refuses
    nothing. A zip that holds no workbook part is not whole. Never raises."""
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            book = book_member(z)
            if book is None:
                return False
            rels = get_rels_path(book)
            for info in z.infolist():
                name = info.filename
                if not info.is_dir() and (name in (book, rels) or
                                          (name.startswith(READ_MEMBERS) and not name.startswith(NOT_READ))):
                    with z.open(info) as member:
                        while member.read(1 << 20):
                            pass
        return True
    except ZIP_FAILS:
        return False


def recovery_dir(path: Path) -> Path:
    return case_folder(Path(path)) / "Working" / RECOVERY


def recovery_files(path: Path) -> list[Path]:
    """The copies kept of this workbook's old bytes, newest first, none through a symbolic link."""
    path = Path(path)
    folder = recovery_dir(path)
    if folder.is_symlink() or folder.parent.is_symlink():
        return []
    pattern = re.compile(re.escape(path.stem) + r"[.]previous-([0-9a-f]{64})[.]bak")
    try:
        return sorted((p for p in folder.iterdir() if pattern.fullmatch(p.name) and not p.is_symlink() and p.is_file()),
                      key=lambda f: f.stat().st_mtime_ns, reverse=True)
    except OSError:
        return []


def named_recovery_bytes(candidate: Path) -> bytes | None:
    """Read a recovery file only when its bytes agree with its name's hash."""
    try:
        raw = candidate.read_bytes()
    except OSError:
        return None
    return raw if candidate.name.rsplit("previous-", 1)[1][:-len(".bak")] == hashlib.sha256(raw).hexdigest() else None


def recovery_candidate(path: Path) -> tuple[Path | None, bool]:
    """Prefer the newest whole workbook, else the newest copy readable by Idiograph."""
    fallback = None
    for candidate in recovery_files(path):
        raw = named_recovery_bytes(candidate)
        if raw is None:
            continue
        if is_whole(raw):
            return candidate, True
        if fallback is None and reads_whole(raw):
            fallback = candidate
    return fallback, False


def recovery_copy(path: Path) -> Path | None:
    """The best available recovery copy, whose bytes agree with its name's hash."""
    return recovery_candidate(path)[0]


def recovery_error(path: Path) -> WorkbookError:
    """The one line a workbook that will not open is refused with when a copy of its old bytes stands beside it."""
    path = Path(path)
    copy, whole_copy = recovery_candidate(path)
    if copy is None:
        return WorkbookError(i18n.t("server.could_read_nothing_written", name=path.name))
    relative = copy.relative_to(case_folder(path)).as_posix()
    if whole_copy:
        return WorkbookError(i18n.t("server.workbook_recovery", name=path.name, copy=relative))
    return WorkbookError(i18n.t("server.workbook_recovery_readable", name=path.name, copy=relative))


def another_writer(lock: Path) -> bool:
    """Whether a writer other than this thread holds the case's lock at `lock`: a save inside this thread's own
    `case_held` is no other save half done, so its torn workbook is refused naming the copy at once (review 2,
    16 December 2026: it waited `locks.WAIT` and was told busy)."""
    return locks.is_held(lock) and not locks.holds(lock)


def refuse_torn(path: Path, data: bytes | None = None, wait: bool = True) -> None:
    """A workbook that is not a whole zip, with a recovery copy beside it, is refused in one line naming the copy, and
    a case's own workbook that is not whole with no copy beside it (damaged outside Idiograph, or its copy cleared) in
    the line `recovery_error` gives for it, so every reader that opens a participant's workbook gives that line, never
    the zip's own error (idg-1smm, tornfollow review 2). While another
    writer holds the case's lock the bytes may be a save half done, so they are read again until whole, up to
    `locks.WAIT`, and then refused as busy, never as damaged (review, 16 December 2026): a reader told to copy the old
    file over one still being saved would throw that save away. `wait` False takes `data` as already waited for."""
    path = Path(path)
    copies = recovery_files(path)
    if not copies:
        # with no copy, only a case's own workbook is looked at, by its bytes' CRCs, remembered while the file and
        # the bytes stay the same (`seen_whole`), so a reader pays one look in the folder and one stat (idg-1smm)
        if not own_workbook(path):
            return
        if data is None and seen_whole(path) is not False:
            return
    check_readable_bytes(path, data, copies, wait)


def check_readable_bytes(path: Path, data: bytes | None, copies: list[Path], wait: bool) -> None:
    """Give a concurrent save the same bounded wait for every reader, including search."""
    lock = case_lock(path)
    limit = time.monotonic() + locks.WAIT
    while True:
        if data is None:
            try:
                data = path.read_bytes()
            except OSError:
                return
        if whole_for_path(path, data, copies):
            return
        if not another_writer(lock):
            raise recovery_error(path)
        if not wait or time.monotonic() >= limit:
            raise WorkbookError(i18n.t("errors.another_write_these_files_under"), code="busy")
        time.sleep(locks.READ_PAUSE)
        data = None
        copies = recovery_files(path)


def torn_line(path: Path) -> str | None:
    """The refusal line for a workbook that is not whole with a recovery copy beside it, for Home's row and the
    command line's participant list, which show the participant with it; None for any other workbook, and None while
    another writer holds the case's lock, whose save may still be under way and is no torn file yet."""
    path = Path(path)
    copies = recovery_files(path)
    if not copies or another_writer(case_lock(path)):
        return None
    try:
        data = path.read_bytes()
    except OSError:
        return None
    return None if whole_for_path(path, data, copies) else str(recovery_error(path))


def own_workbook(path: Path) -> bool:
    """Whether `path` is a case's own workbook: one its `Working/` folder holds a progress or themes file for by its
    stem (`OWN_TAILS`), and not a raw source in its `Source/` folder, so an Excel file that is none of a case's is
    never taken for one."""
    path = Path(path)
    if path.parent.name == "Source":
        return False
    folder = case_folder(path) / "Working"
    return any((folder / f"{path.stem}{tail}").exists() for tail in OWN_TAILS)


# whether a workbook was whole when last looked at, by the file's inode, change time, time and size, so a listing or
# a reader that asks for the same workbook again does not read and test the same bytes again (`seen_whole`); and by
# the bytes' own length and CRC for a reader that has read them already (`whole_bytes`)
WHOLE_SEEN: dict = {}
BYTES_SEEN: dict = {}
SEEN_MOST = 256
# the two tests: every member's CRC (`is_whole`, a workbook with a copy beside it), or the members the readers open
# (`reads_whole`, a case's own workbook with no copy)
EVERY, READ = "every", "read"


def whole_bytes(data: bytes, test: str = EVERY) -> bool:
    """`is_whole(data)`, or `reads_whole` for `READ`, remembered by the bytes' length and CRC-32. The verdict is
    returned from a local, so another thread's clearing of the memory between the store and the return is no
    KeyError (tornfollow review 3)."""
    key = (test, len(data), zlib.crc32(data))
    verdict = BYTES_SEEN.get(key)
    if verdict is None:
        verdict = reads_whole(data) if test == READ else is_whole(data)
        if len(BYTES_SEEN) > SEEN_MOST:
            BYTES_SEEN.clear()
        BYTES_SEEN[key] = verdict
    return verdict


def matches_readable_copy(path: Path, data: bytes, copies: list[Path]) -> bool:
    """A readable-only workbook is safe to retry only when its sole copy is byte-for-byte the same."""
    return (len(copies) == 1 and own_workbook(path) and
            named_recovery_bytes(copies[0]) == data and reads_whole(data))


def whole_for_path(path: Path, data: bytes, copies: list[Path]) -> bool:
    """Require every member with a copy beside the file, except an exact readable-only recovery."""
    if not copies:
        return whole_bytes(data, READ)
    return whole_bytes(data, EVERY) or matches_readable_copy(path, data, copies)


def seen_whole(path: Path) -> bool | None:
    """Whether the members of the workbook at `path` its readers open are whole (`reads_whole`), remembered while its inode, change time, time and size stay the same
    (a copy put over it with its time kept still changes the change time); None when it cannot be read."""
    path = Path(path)
    try:
        seen = path.stat()
        mark = (seen.st_ino, seen.st_ctime_ns, seen.st_mtime_ns, seen.st_size)
        held = WHOLE_SEEN.get(str(path))
        if held is not None and held[0] == mark:
            return held[1]
        data = path.read_bytes()
        verdict = whole_bytes(data, READ)
        after = path.stat()
    except OSError:
        return None
    if (after.st_ino, after.st_ctime_ns, after.st_mtime_ns, after.st_size) == mark:
        if len(WHOLE_SEEN) > SEEN_MOST:
            WHOLE_SEEN.clear()
        WHOLE_SEEN[str(path)] = (mark, verdict)
    return verdict


def damaged_line(path: Path) -> str | None:
    """`torn_line`, and also the line for a case's own workbook (`own_workbook`) that is not whole with no copy of its
    old bytes beside it, damaged outside Idiograph or its copy cleared (idg-1smm): `recovery_error`'s line, so the
    participant stays listed on Home and for agents and every read and send refuses it in those words (`refuse_torn`
    gives the same line). None for a whole workbook, one not there or unreadable, and while another writer holds the
    case's lock. Never raises."""
    path = Path(path)
    line = torn_line(path)
    if line or recovery_files(path):
        return line
    if not own_workbook(path) or another_writer(case_lock(path)):
        return None
    if seen_whole(path) is not False:
        return None
    # a save that began between the look at the lock and the read may have left these bytes half written: asked
    # again, so Home's row never gives the line for a save under way (tornfollow review 4)
    return None if another_writer(case_lock(path)) else str(recovery_error(path))


def checked(path: Path) -> Path:
    """`path`, after `refuse_torn`: for the readers that open a workbook by its path."""
    refuse_torn(path)
    return path


def refuse_unreadable(path: Path) -> None:
    """A workbook that is not a whole zip refused in the line `recovery_error` gives, whether or not a copy of its old
    bytes stands beside it (idg-1smm): for a reader whose own read of it came back holding nothing and said nothing,
    so a workbook damaged outside Idiograph, or whose copy was cleared, is not taken for one with nothing in it.
    Nothing when the file is whole or not there. While another writer holds the case's lock the bytes may be a save
    half done, and the refusal is the busy line, never damage (`refuse_torn`)."""
    path = Path(path)
    check_readable_bytes(path, None, recovery_files(path), True)


def free_room(path: Path, size: int) -> None:
    """A save refused, nothing written, when the volume holds less than twice the new bytes' size free: the file is
    written over where it stands, and the copy of the old bytes needs room too."""
    try:
        free = shutil.disk_usage(Path(path).parent).free
    except OSError:
        return
    if free < 2 * size:
        raise WorkbookError(i18n.t("server.workbook_no_room", name=Path(path).name))


def protect(path: Path, old: bytes) -> Path | None:
    """Leave a flushed copy of the workbook's old bytes before the first byte of it changes. Preserve a case's own
    readable-only workbook too, unless its earlier copy differs or there are several copies."""
    if not is_whole(old):
        copies = recovery_files(path)
        if copies:
            if not matches_readable_copy(path, old, copies):
                raise recovery_error(path)
        elif not own_workbook(path) or not reads_whole(old):
            return None
    made = not recovery_dir(path).exists()
    folder = board_history.private_dir(recovery_dir(path))
    if made:
        # the new folder's own entry flushed in `Working/`, so the copy inside it is found after a power cut
        board_history.sync_folder(folder.parent)
    return board_history.keep_bytes(folder / f"{Path(path).stem}.previous-{hashlib.sha256(old).hexdigest()}.bak", old,
                                    full=True)


def write_protected(path: Path, data: bytes, guard=None, put_back: bool = False, *, expected=None) -> None:
    """A workbook's bytes written into the file in place (`locks.write_over`) with the old bytes kept until the new
    are flushed and closed: room checked first, the old copy made before the first destructive write, and every copy
    of this workbook taken away once the write is whole. A write that fails leaves the copy, unless the file reads as
    the old bytes again, where the copy is no use. Never a rename (write_over's docstring says why). The caller holds
    the case's lock, so every copy of the stem is its own to clear (review, 16 December 2026).

    `put_back` is a put-back after a failure, the caller holding the known-good bytes in memory: never refused for
    room, no copy made, nothing in its way, so it is the write `locks.write_over` always was; the file is then
    checked against the bytes, and the copies taken away only when it reads as them."""
    path = Path(path)
    if put_back:
        locks.write_over(path, data, guard=guard, full=True)
        with contextlib.suppress(OSError):
            if path.read_bytes() == data:
                clear_recovery(path)
        return
    free_room(path, len(data))
    kept: dict = {}

    def keep(old: bytes) -> None:
        if expected is not None and old != expected:
            raise WorkbookError(i18n.t("server.es_open_changed"))
        kept["old"] = old
        kept["copy"] = protect(path, old)

    try:
        locks.write_over(path, data, guard=guard, before_write=keep, full=True)
    except BaseException:
        copy = kept.get("copy")
        with contextlib.suppress(OSError):
            if copy is None:
                # nothing was kept: a folder made for it and left empty goes
                if not recovery_left(path):
                    recovery_dir(path).rmdir()
            elif path.read_bytes() == kept["old"]:
                clear_recovery(path)
        raise
    clear_recovery(path)


def recovery_left(path: Path) -> bool:
    return any(True for _ in recovery_dir(path).iterdir())


def clear_recovery(path: Path) -> None:
    """Every copy kept of this workbook taken away, and the folder when it is empty."""
    for kept in recovery_files(path):
        with contextlib.suppress(OSError):
            kept.unlink()
    folder = recovery_dir(path)
    # and a temporary file a copy killed part way left (`board_history.keep_bytes`)
    with contextlib.suppress(OSError):
        for stale in folder.glob(f".{glob.escape(path.stem)}.previous-*.tmp"):
            stale.unlink()
    with contextlib.suppress(OSError):
        if not folder.is_symlink():
            folder.rmdir()


def _atomic_save(wb, path: Path) -> None:
    """A workbook saved: refused where its case's own workbook is missing (`guard_place`), then packed whole in
    memory, openpyxl's write and the shared strings in one pass (savespeed, 11 November 2026), and written into the
    same file in place, so a folder a sync app keeps sees the file it knows changed, never one taken away and another
    put at its name, which iCloud Drive kept apart as `<name> 2` (wbguard, 13 November 2026, `locks.write_over`)."""
    boards_pass_check(path)
    path = Path(path)
    guard_place(path)
    data, _converted = shared_strings.packed(wb)
    write_protected(path, data)
    note_written(path)


# Workbook-local references travel with a copy or restore. No transcript or quote
# text is stored in the index. Excel limits a custom string property to 255 chars.
_REF_PREFIX = "Idiograph.ES.1."


def _unique_reference_keys(pairs):
    fields = dict(pairs)
    if len(fields) != len(pairs):
        raise ValueError
    return fields


ES_RESERVED = ".idiograph-es-reserved.json"


def es_reservation_path(path):
    """The case's local allocator floor survives exact workbook restores."""
    folder = case_folder(path)
    target = folder / "Working" / ES_RESERVED
    if folder.is_symlink() or target.parent.is_symlink() or target.is_symlink():
        raise WorkbookError(i18n.t("server.es_reservation"))
    return target


def es_reserved(path):
    return read_es_reservation(es_reservation_path(path), required=False)


def read_es_reservation(target, *, required=True):
    """A selected copy must carry a listed reservation or fail if it disappeared."""
    if target.is_symlink() or target.parent.is_symlink() or target.parent.parent.is_symlink():
        raise WorkbookError(i18n.t("server.es_reservation"))
    try:
        flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)
        with os.fdopen(os.open(target, flags), encoding="utf-8") as stream:
            floors = json.load(stream, object_pairs_hook=_unique_reference_keys)
        if not isinstance(floors, dict) or any(
                not re.fullmatch(r"[1-9][0-9]*", key) or type(n) is not int or n < 0
                for key, n in floors.items()):
            raise ValueError
        return floors
    except FileNotFoundError:
        if required:
            raise WorkbookError(i18n.t("server.es_reservation")) from None
        return {}
    except (OSError, ValueError, TypeError):
        raise WorkbookError(i18n.t("server.es_reservation")) from None


def reserve_es_numbers(path):
    """Keep the outgoing book's allocator floors before restoring it byte for byte.
    Called with the case lock held. Only the numbers, never identities, are kept."""
    es_reservation_path(path)
    if Path(path).is_symlink():
        raise WorkbookError(i18n.t("server.es_reservation"))
    try:
        flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_BINARY", 0)
        with os.fdopen(os.open(path, flags), "rb") as stream:
            book = openpyxl.load_workbook(stream, read_only=True)
            try:
                state = es_index(book)
                if not state or not any(not is_raw_source(cols) for _ws, cols in _passage_sheets(book)):
                    return
            finally:
                book.close()
    except (OSError, ValueError, KeyError, zipfile.BadZipFile) as exc:
        raise WorkbookError(i18n.t("server.es_reservation")) from exc
    floors = es_reserved(path)
    merged = dict(floors)
    for point, scope in state.items():
        merged[point] = max(merged.get(point, 0), scope["last"])
    if merged == floors:
        return
    target = es_reservation_path(path)
    # Atomic replacement ensures that readers cannot see a partial allocator floor.
    tmp = locks.new_tmp(target)
    try:
        with tmp.open("x", encoding="utf-8", newline="\n") as stream:
            json.dump(merged, stream)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        es_reservation_path(path)
        locks.replace(tmp, target)
    finally:
        tmp.unlink(missing_ok=True)


def apply_es_floors(state, floors):
    for point, scope in state.items():
        scope["last"] = max(scope["last"], floors.get(point, 0))


def es_index(book):
    props = [p for p in book.custom_doc_props if p.name.startswith(_REF_PREFIX)]
    if not props:
        return {}
    try:
        parts = []
        for i, prop in enumerate(sorted(props, key=lambda p: p.name)):
            if prop.name != f"{_REF_PREFIX}{240 * i:09}":
                raise ValueError
            parts.append(prop.value)
        state = json.loads("".join(parts), object_pairs_hook=_unique_reference_keys)
        seen = set()
        for point, scope in state.items():
            if not re.fullmatch(r"[1-9][0-9]*", point) or type(scope["last"]) is not int or scope["last"] < 0:
                raise ValueError
            numbers = set()
            for table in ("live", "retired"):
                for key, record in scope[table].items():
                    if not isinstance(record, list) or len(record) != 3:
                        raise ValueError
                    uid, n, digest = record
                    if not re.fullmatch("[0-9a-f]{32}", uid) or not re.fullmatch("[0-9a-f]{24}", digest):
                        raise ValueError
                    if type(n) is not int or uid in seen or n in numbers or not 0 < n <= scope["last"]:
                        raise ValueError
                    if table == "retired" and key != f"ES{n}":
                        raise ValueError
                    if table == "live" and not re.fullmatch(r"[^:]+:[1-9][0-9]*:[0-9]+", key):
                        raise ValueError
                    seen.add(uid)
                    numbers.add(n)
        return state
    except (AttributeError, ValueError, TypeError, KeyError):
        raise WorkbookError("The workbook's ES references need recovery. No numbers were reassigned.") from None


def write_es_index(book, state):
    from openpyxl.packaging.custom import StringProperty
    props = book.custom_doc_props
    for name in list(props.names):
        if name.startswith(_REF_PREFIX):
            del props[name]
    text = json.dumps(state, separators=(",", ":"))
    for i in range(0, len(text), 240):
        props.append(StringProperty(name=f"{_REF_PREFIX}{i:09}", value=text[i:i + 240]))


def es_digest(text):
    return hashlib.sha256(str(text).strip().encode()).hexdigest()[:24]


def reference_id():
    import uuid
    return uuid.uuid4().hex


def new_reference(scope, digest):
    scope["last"] += 1
    return [reference_id(), scope["last"], digest]


def reconcile_es(scope, current):
    """An external edit has no identity token. Never give a replacement a
    deleted reference merely because it occupies the same cell or sounds alike."""
    live = scope["live"]
    # Equal statements in another passage do not make this passage ambiguous.
    def occurrence(key, digest):
        return key.rsplit(":", 1)[0], digest

    before = Counter(occurrence(k, rec[2]) for k, rec in live.items())
    after = Counter(occurrence(k, digest) for k, digest in current.items())
    for key, rec in list(live.items()):
        group = occurrence(key, rec[2])
        if current.get(key) != rec[2] or before[group] != after[group]:
            scope["retired"][f"ES{rec[1]}"] = live.pop(key)
    for key, digest in current.items():
        if key not in live:
            live[key] = new_reference(scope, digest)


def es_timepoints(path, state, sheets, *, placement=None):
    """A lost progress file must not silently turn a later interview into T1.
    Check surviving sheets only. Never infer assignments from retired numbers."""
    import themes
    if placement is None:
        placement = themes.placed_sheets(path)
    present = set(sheets)
    for point, scope in state.items():
        for key in scope["live"]:
            sheet = key.rsplit(":", 2)[0]
            if sheet in present and placement.get(sheet, 1) != int(point):
                raise WorkbookError(i18n.t("server.es_timepoints_changed"))
    return placement


def guard_es_progress_reset(path):
    """Refuse a fresh progress file if it would relabel surviving indexed interviews."""
    if not _uses_references(path):
        return
    try:
        book = openpyxl.load_workbook(whole(path), read_only=True)
    except WorkbookError:
        raise
    except Exception:
        # A damaged workbook cannot establish that resetting progress is safe.
        raise WorkbookError(i18n.t("server.es_timepoints_changed")) from None
    try:
        es_timepoints(path, es_index(book), book.sheetnames, placement={})
    finally:
        book.close()


def indexed_statements(book, path, *, floors=None):
    """Adopt the existing order before the first change, never when opening a file."""
    import themes
    state = es_index(book)
    placement = es_timepoints(path, state, book.sheetnames)
    current = {}
    for ws, cols in _passage_sheets(book):
        if "es" not in cols:
            continue
        n = str(placement.get(ws.title, 1))
        records = current.setdefault(n, {})
        for r in range(2, ws.max_row + 1):
            for i, text in enumerate(split_entries(ws.cell(r, cols["es"]).value)):
                records[themes.card_key(ws.title, r, i)] = es_digest(text)
    indexed = bool(state)
    if floors is None:
        floors = es_reserved(path)
    for n in set(current) | set(state):
        scope = state.setdefault(n, {"last": 0, "live": {}, "retired": {}})
        if indexed:
            scope["last"] = max(scope["last"], floors.get(n, 0))
        reconcile_es(scope, current.get(n, {}))
    # A legacy sheet's visible order already had numbers before adoption.
    if not indexed:
        apply_es_floors(state, floors)
    return state


def _uses_references(path):
    # Thematic analysis has repeated codes rather than numbered ESs.
    try:
        project = json.loads((case_folder(path).parent / "idiograph-project.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        project = {}
    return not (isinstance(project, dict) and project.get("method") == "ta")


def _reindexed_bytes(source, state):
    """Replace only ES properties. An automatic open must not round-trip Excel's
    sheets, drawings or unsupported custom properties through openpyxl."""
    from xml.dom import minidom

    out = io.BytesIO()
    part = "docProps/custom.xml"
    with zipfile.ZipFile(io.BytesIO(source)) as src, zipfile.ZipFile(out, "w") as dest:
        doc = minidom.parseString(src.read(part))
        root = doc.documentElement
        props = [node for node in root.childNodes if node.nodeType == node.ELEMENT_NODE]
        ours = [node for node in props if node.getAttribute("name").startswith(_REF_PREFIX)]
        template = ours[0]
        pid = max([1] + [int(node.getAttribute("pid")) for node in props])
        for node in ours:
            root.removeChild(node)
        raw = json.dumps(state, separators=(",", ":"))
        for i in range(0, len(raw), 240):
            node = template.cloneNode(True)
            node.setAttribute("name", f"{_REF_PREFIX}{i:09}")
            pid += 1
            node.setAttribute("pid", str(pid))
            value = next(child for child in node.childNodes if child.nodeType == child.ELEMENT_NODE)
            for child in list(value.childNodes):
                value.removeChild(child)
            value.appendChild(doc.createTextNode(raw[i:i + 240]))
            root.appendChild(node)
        dest.comment = src.comment
        for info in src.infolist():
            dest.writestr(info, doc.toxml(encoding="utf-8") if info.filename == part else src.read(info))
    return out.getvalue()


def reconcile_open(path: Path) -> Path | None:
    """Only a deliberate open of an already numbered IPA workbook can commit
    changes seen outside the app. Never adopt a legacy workbook on a read."""
    if not _uses_references(path):
        return None
    source = whole(path).getvalue()
    with zipfile.ZipFile(io.BytesIO(source)) as src:
        if "docProps/custom.xml" not in src.namelist():
            return None
    book = openpyxl.load_workbook(io.BytesIO(source), rich_text=True)
    try:
        prior = es_index(book)
        if not prior:
            return None
        sheets = book.sheetnames
        floors = es_reserved(path)
        state = indexed_statements(book, path, floors=floors)
        # An agent undo may leave a higher floor beside the restored book.
        # Opening an untouched book must preserve its exact bytes and timestamp.
        apply_es_floors(prior, floors)
        if state == prior:
            return None
    finally:
        book.close()

    def changed():
        raise WorkbookError(i18n.t("server.es_open_changed"))

    with case_held(path):
        boards_pass_check(path)
        guard_lock(path)
        if path.read_bytes() != source:
            changed()
        # The floor can advance while an undo and its redo restore the exact
        # same workbook bytes. A new allocation must see that advance too.
        if es_reserved(path) != floors:
            changed()
        data = _reindexed_bytes(source, state)
        check = openpyxl.load_workbook(io.BytesIO(data), read_only=True)
        try:
            if es_index(check) != state:
                changed()
        finally:
            check.close()
        backup = archive_copy(path, "pre-ES-reconciliation")
        if backup.read_bytes() != source:
            changed()
        guard_lock(path)
        # A sync can replace progress independently of the workbook while we archive.
        es_timepoints(path, state, sheets)
        # Keep the edit marked as external so boards still ask before taking it.
        write_protected(path, data, guard=changed, expected=source)
        return backup


def _adopt_before_rows(book, path, backup):
    """Reconcile the interview before rows move. The unchanged pre-edit
    archive and original slot reproduce newly allocated identities on undo.
    Existing identities stand, and the archive is never written into."""
    if not _uses_references(path):
        return
    previous = es_index(book)
    state = indexed_statements(book, path)
    if not previous and not any(scope["live"] for scope in state.values()):
        return
    seed = hashlib.sha256(Path(backup).read_bytes()).digest()
    for n, scope in state.items():
        last = previous.get(n, {}).get("last", 0)
        for key, record in scope["live"].items():
            if record[1] > last:
                record[0] = hashlib.sha256(seed + key.encode()).hexdigest()[:32]
    write_es_index(book, state)


def update_references(book, path, sheet, row, before, after, refs=None, lines=None, *, state=None):
    import themes
    if not _uses_references(path):
        return lines
    initial = not any(prop.name.startswith(_REF_PREFIX) for prop in book.custom_doc_props)
    if state is None:
        state = indexed_statements(book, path)
    scope = state[str(es_timepoints(path, state, book.sheetnames).get(sheet, 1))]
    key = lambda i: themes.card_key(sheet, row, i)
    old = [scope["live"].pop(key(i)) for i in range(len(before))]
    if refs is not None:
        if not isinstance(refs, list) or len(refs) != len(after) or not all(isinstance(x, str) for x in refs):
            raise WorkbookError("Invalid ES references.")
        by_number = {f"ES{rec[1]}": i for i, rec in enumerate(old)}
        chosen = [ref for ref in refs if ref]
        if len(set(chosen)) != len(chosen):
            raise WorkbookError("Duplicate ES reference.")
        lines = {i: None for i in range(len(old))}
        for j, ref in enumerate(refs):
            if ref in by_number:
                lines[by_number[ref]] = j
            elif ref:
                retired = scope["retired"].pop(ref, None)
                if not retired or retired[2] != es_digest(after[j]):
                    raise WorkbookError("This ES reference is no longer available.")
                scope["live"][key(j)] = retired
    elif lines is None:
        if len(before) != len(after) and len(set(before)) != len(before) and after and after[:len(before)] != before:
            raise WorkbookError("Identify the repeated statement by its ES reference.")
        lines = themes.passage_lines(before, after)
    for i, rec in enumerate(old):
        j = lines.get(i)
        if j is None:
            scope["retired"][f"ES{rec[1]}"] = rec
        else:
            rec[2] = es_digest(after[j])
            scope["live"][key(j)] = rec
    for j, text in enumerate(after):
        if key(j) not in scope["live"]:
            scope["live"][key(j)] = new_reference(scope, es_digest(text))
    if initial and (before or sum(s["last"] for s in state.values()) > len(after)):
        archive_copy(path, "pre-ES-references")
    write_es_index(book, state)
    return lines


def number_added(book, path, rows):
    """A numbered participant's new statements, at the cells an import has just written, `rows` keyed by
    `(sheet, row)`, take the next unused ES numbers, in transcript order. Every number there already stands, and a
    participant not yet numbered is left to be numbered as ever."""
    import themes
    if not _uses_references(path):
        return
    state = es_index(book)
    if not state:
        return
    placed = es_timepoints(path, state, book.sheetnames)
    floors = es_reserved(path)
    order = {name: i for i, name in enumerate(book.sheetnames)}
    for sheet, row in sorted(rows, key=lambda r: (order[r[0]], r[1])):
        ws = book[sheet]
        col = detect_columns(ws).get("es")
        if not col:
            continue
        n = str(placed.get(sheet, 1))
        scope = state.setdefault(n, {"last": 0, "live": {}, "retired": {}})
        scope["last"] = max(scope["last"], floors.get(n, 0))
        for i, text in enumerate(split_entries(ws.cell(row, col).value)):
            key = themes.card_key(sheet, row, i)
            # a number left at this place by other words (a sheet deleted in Excel, say) is retired, never passed on
            if key in scope["live"] and scope["live"][key][2] != es_digest(text):
                left = scope["live"].pop(key)
                scope["retired"][f"ES{left[1]}"] = left
            if key not in scope["live"]:
                scope["live"][key] = new_reference(scope, es_digest(text))
    write_es_index(book, state)


def reword_references(book, path, rows):
    """Bulk replacement knows which cells changed. Keep each edited line's reference."""
    import themes
    state = es_index(book)
    if not state:
        return
    placed = es_timepoints(path, state, book.sheetnames)
    for row in rows:
        change = row.get("cells", {}).get("es")
        if not change:
            continue
        before, after = (split_entries(change[k]) for k in ("old", "new"))
        live = state.get(str(placed.get(row["sheet"], 1)), {}).get("live", {})
        if len(before) == len(after):
            for i, text in enumerate(after):
                rec = live.get(themes.card_key(row["sheet"], row["row"], i))
                if rec and rec[2] == es_digest(before[i]):
                    rec[2] = es_digest(text)
    write_es_index(book, state)


def shift_references(book, path, sheet, first, before, after, backup=None):
    """A trim, split, merge or restore moves a contiguous block of rows.
    Its surviving statements remain in order within the block."""
    import themes
    state = es_index(book)
    if not state:
        return
    n = str(es_timepoints(path, state, book.sheetnames).get(sheet, 1))
    if n not in state:
        return
    apply_es_floors(state, es_reserved(path))
    scope = state[n]
    live = scope["live"]
    moved, block = {}, []
    for key in sorted(list(live), key=themes._order):
        tab, row, line = themes.split_card_key(key)
        if tab != sheet or row < first:
            continue
        rec = live.pop(key)
        if row >= first + before:
            moved[themes.card_key(sheet, row + after - before, line)] = rec
        else:
            block.append(rec)
    live.update(moved)
    ws = book[sheet]
    col = detect_columns(ws).get("es")
    if not col:
        return
    prior = es_index(backup).get(n, {}).get("live", {}) if backup else {}
    for row in range(first, first + after):
        for i, text in enumerate(split_entries(ws.cell(row, col).value)):
            key = themes.card_key(sheet, row, i)
            old = prior.get(key)
            digest = es_digest(text)
            if old and old[2] == digest:
                # Independent copies can issue the same number, even for identical
                # text. Only the original identity can be restored from a backup.
                rec = next((r for r in block if r == old), None)
                if rec is not None:
                    block.remove(rec)
                elif scope["retired"].get(f"ES{old[1]}") == old:
                    rec = scope["retired"].pop(f"ES{old[1]}")
                else:
                    raise WorkbookError("The backup's ES references conflict with this workbook. Nothing was restored.")
            else:
                rec = next((r for r in block if r[2] == digest), None)
                if rec is not None:
                    block.remove(rec)
            live[key] = rec or new_reference(scope, digest)
    for rec in block:
        scope["retired"][f"ES{rec[1]}"] = rec
    write_es_index(book, state)


def unique_quote_span(spoken, home, quote, who):
    """Only a unique match can change ownership. Include the neighbouring
    passages when a trim has removed every word of the original passage."""
    run, _ = speakers_run(spoken, home, who, 8)
    found = set()
    for i in run:
        pieces = quote_turns(spoken, i, quote, who)
        if not pieces:
            continue
        for turn, start, end in pieces:
            text = spoken[turn]["text"]
            words = _flat(text)[0]
            fragment = _flat(text[start:end])[0]
            if not fragment or words.find(fragment) != words.rfind(fragment):
                return None
        found.add(tuple(pieces))
    if len(found) != 1:
        return None
    return next(iter(found))


def quote_owner(spoken, home, quote, who):
    pieces = unique_quote_span(spoken, home, quote, who)
    return spoken[pieces[-1][0]]["row"] if pieces else None


def quote_insertion(spoken, home, quote, who, dest, other):
    """Insert by first quoted word, leaving ties, ambiguous quotes and existing order alone."""
    span = unique_quote_span(spoken, home, quote, who)
    if span:
        for j, held in enumerate(other):
            prior = unique_quote_span(spoken, dest - 2, held["kq"], who)
            if prior and prior[0][:2] > span[0][:2]:
                return j
    return len(other)


def transfer_quote(book, path, ws, cols, row, pairs, versions, restore=None, *,
                   refs=None, current_refs=None, identity_change=False, state=None,
                   lines=None, identified=False, dry=False):
    """Prepare both rows and their references in one workbook, before any writes. `lines` is each old statement's
    new place among the new ones, or None, from a caller that has no ES references (an agent's `turn write`), and
    `identified` that it says which statement is which, so a reword may go with the move. Such a caller sends every
    quote back in inverted commas, so its quotes are compared by their words. A quote waiting to be paired stays in
    its row, and is no statement's. With `dry` no archive copy is made, for a preview.

    The answer's `map` moves the statements' keys, and `qmap` the quotes' keys, which also moves a waiting quote
    that takes a new place in its row."""
    import themes
    sheet = ws.title
    def read(r):
        return turn_now(*(ws.cell(r, cols[k]).value if k in cols else None for k in ("es", "en", "kq")))
    source = read(row)
    old = [p for p in source["pairs"] if p["es"]]
    new = [p for p in pairs if p["es"]]
    said = themes.quote_words if lines is not None else (lambda q: q)
    lone_same = ([said(p["kq"]) for p in source["pairs"] if not p["es"]] == [said(p["kq"]) for p in pairs if not p["es"]])
    places = lambda r: quote_entries(ws.cell(r, cols["kq"]).value) if "kq" in cols else []
    spoken = themes.sheet_cells(ws, cols, saved=True)[0]
    who = interviewer_name(path)
    # Transfers require an unchanged order of ES identities. Still identify a cross-row quote
    # in an unsupported combination, so the whole save can be refused before any write.
    old_by_ref = dict(zip(current_refs or [], old))
    same_order = not identity_change and len(old) == len(new)
    by_new = {}
    if lines is not None:
        by_new = {j: i for i, j in lines.items() if j is not None}
        same_order = len(old) == len(new) and all(lines.get(i) == i for i in range(len(old)))
    changed = []
    for i, pair in enumerate(new):
        if lines is not None:
            prior = old[by_new[i]] if i in by_new else None
        elif same_order:
            prior = old[i]
        elif refs is not None and i < len(refs):
            prior = old_by_ref.get(refs[i])
        else:
            matches = [p for p in old if p["es"] and p["es"] == pair["es"]]
            prior = matches[0] if len(matches) == 1 else None
        if prior is not None and said(prior["kq"]) != said(pair["kq"]):
            changed.append(i)
    destinations = {i: dest for i in changed
                    if (dest := quote_owner(spoken, row - 2, new[i]["kq"], who)) not in (None, row)}
    if not destinations and not restore:
        return None
    if not same_order or len(changed) != 1 or not lone_same:
        raise WorkbookError(i18n.t("server.es_move_separate"))
    i = changed[0]
    if any(a["es"] != b["es"] or said(a["kq"]) != said(b["kq"]) for j, (a, b) in enumerate(zip(old, new)) if j != i):
        raise WorkbookError(i18n.t("server.es_move_separate"))
    if old[i]["es"] != new[i]["es"] and refs is None and not restore and not identified:
        raise WorkbookError(i18n.t("server.es_move_reference"))
    dest = destinations.get(i)
    if restore:
        run, _ = speakers_run(spoken, row - 2, who, 8)
        dest = int(restore["row"])
        if dest not in [spoken[k]["row"] for k in run]:
            raise WorkbookError("The original passage has changed.")
    if dest is None or dest == row:
        return None
    target = read(dest)
    # Older pages sent just the text version. A replacement with identical
    # words can leave that version unchanged while retiring an ES number.
    seen = versions.get(str(dest))
    if (seen.get("v") if isinstance(seen, dict) else seen) != target["v"]:
        raise WorkbookError("The destination passage has changed. Reload before moving the statement.")
    other = [p for p in target["pairs"] if p["es"]]
    waiting = [p for p in target["pairs"] if not p["es"]]
    # a move's Undo or Redo puts the statement back in a passage whose waiting quotes it left there
    if waiting and not restore:
        raise WorkbookError(i18n.t("server.es_move_pair"))
    # where each waiting quote stands among its row's quotes, before any cell is written
    held_waiting = {r: [n for n, q in enumerate(places(r)) if n >= count and q]
                    for r, count in ((row, len(old)), (dest, len(other)))}
    j = (int(restore["line"]) if restore else
         quote_insertion(spoken, row - 2, new[i]["kq"], who, dest, other))
    if not 0 <= j <= len(other):
        raise WorkbookError("The destination statement order has changed.")
    initial = not any(prop.name.startswith(_REF_PREFIX) for prop in book.custom_doc_props)
    if state is None:
        state = indexed_statements(book, path)
    scope = state[str(es_timepoints(path, state, book.sheetnames).get(sheet, 1))]
    key = lambda r, n: themes.card_key(sheet, r, n)
    origin = [key(row, n) for n in range(len(old))]
    receiving = [key(dest, n) for n in range(len(other))]
    if isinstance(seen, dict) or (restore and "expectedRefs" in restore):
        receiving_refs = [f"ES{scope['live'][k][1]}" for k in receiving]
        if isinstance(seen, dict) and seen.get("expectedRefs") != receiving_refs:
            raise WorkbookError(i18n.t("server.es_move_refs"))
        if restore and "expectedRefs" in restore and restore["expectedRefs"] != receiving_refs:
            raise WorkbookError(i18n.t("server.es_move_refs"))
    moved = origin.pop(i)
    receiving.insert(j, moved)
    ref = f"ES{scope['live'][moved][1]}"
    if (restore and restore["ref"] != ref) or (refs is not None and refs[i] != ref):
        raise WorkbookError("The statement reference has changed.")
    scope["live"][moved][2] = es_digest(new[i]["es"])
    mapping = {k: key(r, n) for r, keys in [(row, origin), (dest, receiving)]
               for n, k in enumerate(keys) if k != key(r, n)}
    remapped = {to: scope["live"].pop(k) for k, to in mapping.items()}
    scope["live"].update(remapped)
    if initial and not dry:
        archive_copy(path, "pre-ES-references")
    write_es_index(book, state)
    left = list(new)
    other.insert(j, left.pop(i))
    left += [p for p in pairs if not p["es"]]
    other += waiting
    qmap = dict(mapping)
    for r, count in ((row, len(new) - 1), (dest, len(other) - len(waiting))):
        qmap.update({key(r, n): key(r, count + k) for k, n in enumerate(held_waiting[r]) if n != count + k})
    for r, ps in ((row, left), (dest, other)):
        es, kq = pairs_to_cells(ps)
        for role, value in (("es", es), ("kq", kq)):
            if len(value or "") > 32767:
                raise WorkbookError("Moving the statement would exceed Excel's cell limit.")
            ws.cell(r, cols[role]).value = value
    return {"map": mapping, "qmap": qmap, "row": dest, "line": j, "from": i, "ref": ref,
            "before": old[i]["kq"], "after": new[i]["kq"],
            "beforeEs": old[i]["es"], "afterEs": new[i]["es"], "target": read(dest)}


def save_turn(path: Path, sheet: str, row: int, es: str, en: str, kq: str, pairs=None,
              was: str | None = None, outline: bool = False, refs=None, lines=None, neighbours=None, restore=None, transfer=None, seed=False, expected_refs=None, remap=None, identified=False, dry=False) -> dict:
    """Write the three annotation cells of one row. Nothing else in the workbook is touched.

    With `pairs`, each a statement and its key quote, the statements and the quotes are written
    from them as `pairs_to_cells` sets them out, and `es` and `kq` are not read. The answer then
    carries the turn's pairs as they now read and whether its quotes are still to pair, and the
    passage's version after the save, `v`.

    `was` is the version the writer last read (see `passage_version`). When the cells hold another
    now and the save would change any of them, it raises `StaleTurn` with nothing written, so a
    second window or an agent never writes over words it has not seen. A save that changes nothing
    is answered as ever.

    With `outline` the answer carries the workbook's sheets as the counts read them, `outline`, taken
    from the workbook as saved (see `outline_of`), for the page's counts without a second read.

    With `neighbours`, the versions of the passages near by, a quote that now ends in one of them takes its
    statement there (see `transfer_quote`). With `dry` nothing is written and the answer is that move alone,
    `{"move": ...}` or `{"move": None}`, refused as the save itself would be."""
    path = Path(path)
    if not dry:
        guard_lock(path)
    wb = openpyxl.load_workbook(checked(path), rich_text=True)
    if sheet not in wb.sheetnames:
        wb.close()
        raise WorkbookError(i18n.t("server.sheet_called", sheet=sheet, name=path.name))
    ws = wb[sheet]
    cols = detect_columns(ws)
    cells = {"en": lines_to_field(en) if en is not None else None}
    if pairs is not None:
        cells["es"], cells["kq"] = pairs_to_cells(pairs)
        given = ("es", "en", "kq") if en is not None else ("es", "kq")
    else:
        cells["es"] = lines_to_field(es) if es is not None else None
        cells["kq"] = lines_to_field(kq) if kq is not None else None
        given = [role for role, text in (("es", es), ("en", en), ("kq", kq)) if text is not None]
    held = lambda role: ws.cell(row, cols[role]).value if role in cols else None
    written, todo = {}, {}
    for role in ("es", "en", "kq"):
        if role not in cols or role not in given:
            continue
        cell = ws.cell(row, cols[role])
        value = cells[role]
        written[role] = value or ""
        # A cell whose entries are the same is left exactly as it is, spacing and all, so
        # revisiting a turn and moving on writes nothing at all. "(no quote)" reads the same
        # however Excel spelled it.
        # (an entry Excel or an older Idiograph left with a double space reads the same as its one-space form, so a
        # revisit never rewrites it: nothing in a project is cleaned until that cell is written for another reason)
        same = (_closed(quote_entries(cell.value)) == quote_entries(value) if role == "kq"
                else _closed(split_entries(cell.value)) == split_entries(value))
        if not same:
            todo[role] = value
    # Two identical statements can trade places without changing a cell.
    # Compare the original identities too, including for a stale second window.
    identity_change = False
    ref_state = None
    current_refs = None
    if (refs is not None or expected_refs is not None) and "es" in given and not seed and _uses_references(path):
        import themes
        if refs is not None and (not isinstance(refs, list) or not all(isinstance(ref, str) for ref in refs)):
            wb.close()
            raise WorkbookError("Invalid ES references.")
        ref_state = indexed_statements(wb, path)
        scope = ref_state[str(es_timepoints(path, ref_state, wb.sheetnames).get(sheet, 1))]
        current_refs = [f"ES{scope['live'][themes.card_key(sheet, row, i)][1]}"
                        for i in range(len(split_entries(held("es"))))]
        if expected_refs is not None and expected_refs != current_refs:
            now = turn_now(held("es"), held("en"), held("kq"))
            wb.close()
            raise StaleTurn(dict(now, sheet=sheet, row=row))
        identity_change = refs is not None and refs != current_refs
    if (todo or identity_change) and was is not None and passage_version(held("es"), held("en"), held("kq")) != str(was):
        now = turn_now(held("es"), held("en"), held("kq"))
        wb.close()
        raise StaleTurn(dict(now, sheet=sheet, row=row))
    # the statements as they read before, when the save changes them, for the boards' History (histreplace)
    es_was = split_entries(held("es")) if "es" in todo or identity_change else None
    kq_was = quote_entries(held("kq")) if "kq" in todo else None
    move = None
    # A retained ES can acquire a different quote even when the quote cell
    # stays the same, if its identity moves to another place in the row.
    if neighbours and was and pairs and ("kq" in todo or (identity_change and held("kq"))) and (transfer or dry):
        move = transfer_quote(wb, path, ws, cols, row, pairs_of(cells["es"], cells["kq"]), neighbours, restore,
                              refs=refs, current_refs=current_refs, identity_change=identity_change, state=ref_state,
                              lines=lines if refs is None else None, identified=identified, dry=dry)
    if dry:
        wb.close()
        return {"move": move}
    if not move and es_was is not None and not seed:
        lines = update_references(wb, path, sheet, row, es_was, split_entries(cells["es"]), refs, lines, state=ref_state)
    if restore and not move:
        raise WorkbookError("The statement could not be moved back. Reload the workbook.")
    for role, value in todo.items():
        if not move or role == "en":
            ws.cell(row, cols[role]).value = value
    changed = bool(todo) or identity_change
    if move:
        transfer(move, lambda: _atomic_save(wb, path))
    elif identity_change and remap and any(i != j for i, j in lines.items()):
        remap(es_was, split_entries(cells["es"]), lines, lambda: _atomic_save(wb, path))
    elif changed:
        _atomic_save(wb, path)
    es_now, en_now, kq_now = held("es"), held("en"), held("kq")
    sheets = outline_of(wb) if outline else None
    wb.close()
    out = {"row": row, "sheet": sheet, "written": written, "changed": changed,
           "pairs": pairs_of(es_now, kq_now), "unpaired": unpaired(es_now, kq_now),
           "v": passage_version(es_now, en_now, kq_now)}
    if move:
        out["move"] = move
        written.update(es=es_now or "", kq=kq_now or "")
    if es_was is not None and not move:
        out["statements"] = {"before": es_was, "after": split_entries(es_now)}
        if refs is not None:
            out["statements"]["lines"] = lines
        if kq_was is not None:
            # and the row's quotes, for the copies of the participant to follow a merge with (mergekeep)
            out["statements"]["quotes"] = (kq_was, quote_entries(kq_now))
    if sheets is not None:
        out["outline"] = sheets
    return out


def turn_now(es_value, en_value, kq_value) -> dict:
    """A passage's three cells as the turn screen reads them, with its version."""
    return {"es": field_to_lines(es_value), "en": field_to_lines(en_value),
            "kq": "\n".join(q for q in quote_entries(kq_value) if q),
            "pairs": pairs_of(es_value, kq_value), "unpaired": unpaired(es_value, kq_value),
            "v": passage_version(es_value, en_value, kq_value)}


def save_crux(path: Path, sheet: str, row: int, start: int, end: int, selection: str,
              op: str | None = None) -> dict:
    """Mark the selection orange, clear the mark, or toggle between the two.

    Three calls, one path. `op="add"` marks exactly the selection, so a selection that overlaps an
    orange run or spans it ends as one longer run. `op="remove"` clears exactly the selection, so a
    selection inside a run shortens it at either end and splits it into two runs when it sits in
    the middle. With no `op` the call toggles the way it always did: a selection that is orange all
    through clears the whole run it belongs to, anything else is marked.

    The storage is the same in all three: the orange is a font run on the characters, theme 9, and
    what is cleared takes the font of whatever it sat next to. No cell ever gains a fill.
    """
    if op not in (None, "add", "remove"):
        raise WorkbookError(i18n.t("server.highlight_added_removed_nothing_else"))
    path = Path(path)
    guard_lock(path)
    wb = openpyxl.load_workbook(checked(path), rich_text=True)
    if sheet not in wb.sheetnames:
        wb.close()
        raise WorkbookError(i18n.t("server.sheet_called", sheet=sheet, name=path.name))
    ws = wb[sheet]
    cols = detect_columns(ws)
    cell = ws.cell(row, cols["transcript"])
    text = plain_text(cell.value)
    if selection is not None and text[start:end] != selection:
        found = text.find(selection) if selection else -1
        if found < 0:
            wb.close()
            raise WorkbookError(i18n.t("server.selection_does_match_passage_s"))
        start, end = found, found + len(selection)
    if op is None:
        span = crux_span_at(cell.value, start, end)
        removing = span is not None
        if removing:
            start, end = span
    else:
        removing = op == "remove"
    cell.value = apply_crux(cell.value, start, end, remove=removing)
    _atomic_save(wb, path)
    result = {"row": row, "sheet": sheet, "removed": removing,
              "op": "remove" if removing else "add", "runs": cell_runs(cell.value)}
    wb.close()
    return result


def rewrite_transcript(cell, new: str) -> list[str]:
    """Write new text into one transcript cell, the one cell write a correction and a replace share.

    The highlights are found again by phrase (`rekey_crux`), and only the value changes, so the cell
    keeps its font, its alignment and its number format and never gains a fill. Answers with the
    phrases of the highlights dropped, the ones whose words have gone.
    """
    value, dropped = rekey_crux(cell.value, new)
    cell.value = value
    return dropped


def _correct_excerpt(old, new, start, end, edits):
    """Map an unambiguous excerpt through edits inside it. Insertions at its edges belong outside."""
    phrase = old[start:end]
    flat = _flat(old)[0]
    key = _flat(phrase)[0]
    if not key or flat.find(key) != flat.rfind(key):
        return phrase
    # Require at least half the excerpt to survive. A replacement passage needs human review.
    kept = sum(max(0, min(b, end) - max(a, start)) for op, a, b, _, _ in edits if op == "equal")
    if kept * 2 < len(phrase):
        return phrase
    left, right = start, end
    for op, a, b, c, d in edits:
        if op == "equal":
            continue
        delta = d - c - (b - a)
        if b <= start:
            left += delta
            right += delta
        elif a >= end:
            break
        elif a < start or b > end or (a == start and b == end):
            return phrase
        else:
            right += delta
    changed = new[left:right]
    if kept * 2 < len(changed) or not changed.strip() or changed != changed.strip() or ENTRY_SPLIT.search(changed):
        return phrase
    # Do not move a highlight to another occurrence, or silently turn a deletion into a new quote.
    target = _flat(changed)[0]
    now = _flat(new)[0]
    if now.find(target) != now.rfind(target) or not any(ch.isalnum() for ch in changed):
        return phrase
    return changed


def _correct_quotes(ws, cols, row, old, new, path):
    """Update only quotes that the reader could place before the edit and can still place afterwards."""
    if not old or "kq" not in cols:
        return {}
    from difflib import SequenceMatcher

    def value(r, role):
        return ws.cell(r, cols[role]).value if role in cols else None

    turns = [{"name": str(value(r, "name") or ""), "text": plain_text(value(r, "transcript")),
              "context": bool(str(value(r, "ctx") or "").strip())} for r in range(2, ws.max_row + 1)]
    target = row - 2
    after = list(turns)
    after[target] = dict(turns[target], text=new)
    who = interviewer_name(path)
    changes = {}
    edits = None
    for i, turn in enumerate(turns):
        if i != target and _norm(turn["name"]) != _norm(turns[target]["name"]):
            continue
        r = i + 2
        raw = value(r, "kq")
        if not raw or ws.cell(r, cols["kq"]).data_type == "f":
            continue
        before = quote_entries(raw)
        corrected = list(before)
        for n, quote in enumerate(before):
            if not quote or (i != target and not QUOTE_CUT.search(quote)):
                continue
            spans = quote_turns(turns, i, quote, who)
            if not any(k == target for k, _, _ in spans):
                continue
            if edits is None:
                edits = SequenceMatcher(None, old, new, autojunk=max(len(old), len(new)) > 4096).get_opcodes()
            # Keep the researcher's quotation marks, omissions and bracketed clarifications verbatim.
            updated = quote
            # A bracketed clarification may repeat the preceding words. Never edit inside it.
            searchable = QUOTE_CUT.sub(lambda m: " " * len(m.group()), quote)
            cursor = len(quote)
            for piece, (k, start, end) in reversed(list(zip(quote_pieces(quote), spans))):
                pos = searchable.rfind(piece, 0, cursor)
                cursor = pos
                if k != target or pos < 0:
                    continue
                replacement = _correct_excerpt(old, new, start, end, edits)
                if replacement != old[start:end]:
                    # Keep an editorial opening mark outside the corrected source words.
                    if piece[0] in DOUBLE_MARKS and old[start] not in DOUBLE_MARKS:
                        replacement = piece[:len(piece) - len(piece[1:].lstrip())] + replacement
                    updated = updated[:pos] + replacement + updated[pos + len(piece):]
            if updated != quote and [k for k, _, _ in quote_turns(after, i, updated, who)] == [k for k, _, _ in spans]:
                corrected[n] = updated
        if corrected != before:
            ws.cell(r, cols["kq"]).value = join_entries(q or NO_QUOTE for q in corrected)
            changes[r] = (before, corrected)
    return changes


def edit_turn(path: Path, sheet: str, row: int, text: str, typed: str | None = None, dry: bool = False,
              form: str | None = None, follow=None, saved=None) -> dict:
    """Rewrite one row's transcript text, keeping the cell and re-keying its highlights.

    The transcript is a transcript and carries slips. This writes the corrected text into the same
    cell, which keeps its font, its alignment and its number format, and never gains a fill. The
    orange runs are found again by phrase, so a highlight whose words survive the correction comes
    back at its new position and one whose words have gone is dropped and named in the answer.

    `typed` is a timecode, optional, `MM:SS` or `H:MM:SS`, and one that differs from the cell's is
    written into the timestamp cell in the representation that cell already holds. One that cannot
    be read is refused before anything is written. Linked quotes follow corrections inside their excerpts. Statements,
    notes and speaker stay as they were. A text and a timecode
    that have not changed write nothing. With `dry` everything is read and checked as for a write, and
    nothing is saved, so an agent's dry run answers what the write would (26 October). The answer's
    times are written as `form` says, by default as the project's timecodes say.

    `follow`, when the timecode changes, is called before anything is saved with the row's seconds before and after
    by its row and every timed row of the sheet by its seconds before, as `shift_times` gives them, for the copies
    of the participant's statements to work out their new times (spanfollow, 16 November 2026); what it answers is
    the answer's `followed`, and anything it raises leaves the workbook as it was.

    `saved`, when the workbook was written, is called with the sheet as it now stands in memory and its columns, for a
    reader of that sheet to be handed the cells without reading the file again (perfgets, 22 November 2026).
    """
    path = Path(path)
    form = form or timecodes_for(path)
    guard_lock(path)
    new = "" if text is None else str(text)
    if not new.strip():
        raise WorkbookError(i18n.t("server.passage_cannot_left_text_cancel"))
    wanted = None
    if typed is not None and str(typed).strip():
        wanted = parse_timecode(typed)
        if wanted is None:
            raise WorkbookError(i18n.t("server.not_a_timecode", timecode=str(typed).strip()))
    wb = openpyxl.load_workbook(checked(path), rich_text=True)
    try:
        if sheet not in wb.sheetnames:
            raise WorkbookError(i18n.t("server.sheet_called", sheet=sheet, name=path.name))
        ws = wb[sheet]
        cols = detect_columns(ws)
        if "transcript" not in cols:
            raise WorkbookError(i18n.t("server.transcript_column", sheet=sheet))
        row = int(row)
        if row < 2:
            raise WorkbookError(i18n.t("server.header_row_never_edited"))
        cell = ws.cell(row, cols["transcript"])
        old = plain_text(cell.value)
        dropped: list[str] = []
        text_changed = new != old
        corrections = {}
        annotations = {}
        if text_changed:
            corrections = _correct_quotes(ws, cols, row, old, new, path)
            for r in corrections:
                annotations[r] = turn_now(*(ws.cell(r, cols[k]).value if k in cols else None
                                            for k in ("es", "en", "kq")))
            dropped = rewrite_transcript(cell, new)
        old_seconds = ts_seconds(ws.cell(row, cols["ts"]).value) if "ts" in cols else None
        time_changed = wanted is not None and "ts" in cols and wanted != old_seconds
        followed = None
        if time_changed:
            if follow is not None:
                # every timed row of the sheet by its seconds before, for the copies' spans (spanfollow), worked out
                # before anything is saved, so a copy that cannot follow refuses the whole edit
                times = {}
                for r in range(2, ws.max_row + 1):
                    value = ws.cell(r, cols["ts"]).value
                    seconds = ts_seconds(value) if value is not None and not isinstance(value, bool) else None
                    if seconds is not None:
                        times[r] = seconds
                followed = follow({row: (old_seconds, wanted)}, times)
            _write_timecode(ws, cols, row, wanted)
        changed = text_changed or time_changed
        if changed and not dry:
            _atomic_save(wb, path)
            if saved is not None:
                saved(ws, cols)
        seconds = ts_seconds(ws.cell(row, cols["ts"]).value) if "ts" in cols else None
        return {"sheet": sheet, "row": row, "old": old, "changed": changed,
                "text": plain_text(cell.value), "runs": cell_runs(cell.value), "dropped": dropped,
                "text_changed": text_changed, "time_changed": time_changed,
                "old_time": timecode(old_seconds, form), "seconds": seconds, "time": timecode(seconds, form),
                "followed": followed, "corrections": corrections, "annotations": annotations}
    finally:
        wb.close()


# ------------------------------------------------------------ a sheet's timecodes shifted (timeshift)

# (16 November 2026, Adam's ruling via the GRAVITY session: a sheet running ahead of its recording through the whole
# sheet has its timecodes shifted, rather than an offset set, so the transcript says the recording's own times.)

SHIFT_STRING = re.compile(r"(\s*)(\d+):(\d{2})(?::(\d{2}))?(\s*)")


def shift_style(values) -> dict:
    """How a sheet writes its timecodes as text on each side of the hour, from its cells as they stand (timefix, 16
    November 2026): by side, False below the hour and True at or past it, how many cells have two parts and how many
    three, and by side and parts the width the first part is padded to, where a cell's first part starts with 0 and
    has more than one digit (05:12, 01:15:12), else none. A sheet's cells kept as times, datetimes or fractions of a
    day say nothing here."""
    sides, pads = {}, {}
    single = set()
    for value in values:
        m = SHIFT_STRING.fullmatch(value) if isinstance(value, str) else None
        seconds = ts_seconds(value) if m else None
        if seconds is None:
            continue
        first, n = m.group(2), (2 if m.group(4) is None else 3)
        side = seconds >= 3600
        count = sides.setdefault(side, {2: 0, 3: 0})
        count[n] += 1
        if len(first) > 1 and first.startswith("0"):
            pads[(side, n)] = max(pads.get((side, n), 0), len(first))
        if len(first) == 1:
            single.add((side, n))
    # minutes below the hour in a sheet with none of one digit (every cell at 10:00 or later) are given the width two
    # the app writes them in, so a shift that took every padded cell past 10:00 and its opposite give them back as they
    # were, 09:58 coming back 09:58 and not 9:58 (datalows, Shift-times low B)
    explicit = 2 if (False, 2) in pads else (1 if (False, 2) in single else None)
    implied = bool(sides.get(False, {}).get(2)) and explicit is None
    if implied:
        pads[(False, 2)] = 2
    return {"sides": sides, "pads": pads, "implied": implied, "explicit": explicit}


def shift_hint(path: Path, sheet: str, write: int | None = None) -> int | None:
    """What a sheet's minutes below the hour were written as when a shift last had evidence of it, 2 for padded (09:58)
    or 1 for not (9:58), kept as `shift_pads` in the participant's progress file, so a shift that took every such cell
    past ten minutes is given back as it was by its opposite, padded or not (datalows). With `write` it is kept, in a
    progress file that is there. None when nothing is kept."""
    file = Path(path).parent / "Working" / f"{Path(path).stem}.progress.json"
    try:
        data = json.loads(file.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            return None
    except (OSError, ValueError):
        return None
    held = data.get("shift_pads") if isinstance(data.get("shift_pads"), dict) else {}
    if write is None:
        got = held.get(sheet)
        return got if got in (1, 2) else None
    if held.get(sheet) == write:
        return write
    data["shift_pads"] = dict(held, **{sheet: write})
    tmp = file.with_name(f".{file.name}.shift.tmp")
    try:
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
        os.replace(tmp, file)
    except OSError:
        tmp.unlink(missing_ok=True)
    return write


def shifted_like(value, seconds: int, style: dict | None = None):
    """`seconds` in the form `value` holds, so a shift and its opposite give each cell back as it was: a string
    keeping its parts and any spaces round it (5:12, 05:12, 75:12, 1:15:12, 01:15:12), a `datetime.time`, a datetime
    keeping its date, or a fraction of a day (see `timecode_like`). A string's first part keeps its width only where
    that width is zero padding, its first digit 0 (05:12), so 10:02 shifted 121 earlier is 8:01, unless the sheet's
    other cells below the hour are padded (`style`, see `shift_style`), 08:01 then. A string that crosses the hour
    takes the form the sheet's cells use on its new side, an hours part or not and their padding, and where the
    sheet has none there the hours folded into the minutes, MM:SS, 59:30 shifted 121 later being 61:31 (timefix,
    16 November 2026, Adam's rule for timecodes)."""
    seconds = int(seconds)
    if isinstance(value, str):
        m = SHIFT_STRING.fullmatch(value)
        before = ts_seconds(value) if m else None
        if m and before is not None:
            head, first, _mid, last, tail = m.groups()
            side = seconds >= 3600
            sides = (style or {}).get("sides") or {}
            pads = (style or {}).get("pads") or {}
            n = 2 if last is None else 3
            if (before >= 3600) != side:
                there = sides.get(side) or {}
                if any(there.values()):
                    n = 3 if there.get(3, 0) > there.get(2, 0) else 2
                    width = pads.get((side, n)) or 1
                else:
                    n, width = 2, 2
            elif len(first) > 1 and first.startswith("0"):
                width = len(first)
            else:
                width = pads.get((side, n)) or 1
            if n == 2:
                body = f"{seconds // 60:0{width}d}:{seconds % 60:02d}"
            else:
                body = f"{seconds // 3600:0{width}d}:{(seconds % 3600) // 60:02d}:{seconds % 60:02d}"
            return f"{head}{body}{tail}"
    if isinstance(value, (dt.time, dt.datetime)) and value.microsecond:
        # a time kept to the millisecond keeps its fraction of a second, a shift moving the whole seconds alone and its
        # opposite giving the cell back as it was (datalows, Shift-times low on fractions of a day)
        return timecode_like(value, seconds).replace(microsecond=value.microsecond)
    if isinstance(value, float) and not isinstance(value, bool):
        # a fraction of a day: one a whole number of seconds is written again as seconds/86400, so a shift and its
        # opposite give it back exactly, and one with a fraction of a second keeps that fraction
        exact = value * 86400
        part = exact - round(exact)
        if abs(part) > 1e-6:
            return (seconds + part) / 86400
    return timecode_like(value, seconds)


def shift_times(path: Path, sheet: str, by: int, first: int | None = None, last: int | None = None,
                dry: bool = False, form: str | None = None) -> dict:
    """Every timecode of `sheet` from row `first` to row `last` (the whole sheet by default) moved by `by` seconds,
    later or earlier, each written in the form its own cell holds (see `shifted_like`), in one save (timeshift, 16
    November 2026). A row with no timecode, or one that does not read as one, is left as it is and counted. A shift
    that would take any timecode below 0:00 is refused whole, naming the rows, nothing written; so is one past the
    hours a time of day can hold, for a cell kept as a time. Nothing else is touched: the words, the statements, the
    quotes, the notes and every style stay as they were. With `dry` everything is read and checked and nothing
    saved. The caller keeps the archive copy and holds the lock. Answers rows and times, never a word: `rows` each
    shifted row with its seconds `before` and `after`, `untimed` the rows left, and the first and last shifted, their
    times as `form` says, by default as the project's timecodes say. `times` holds every timed row of the sheet,
    shifted or not, by its seconds before, for those that follow a quote's span, and `crossed` how many shifted rows
    cross the hour, each taking the form the sheet uses on its new side (see `shifted_like`)."""
    path = Path(path)
    form = form or timecodes_for(path)
    by = int(by)
    guard_lock(path)
    wb = openpyxl.load_workbook(checked(path), rich_text=True)
    try:
        if sheet not in wb.sheetnames:
            raise WorkbookError(i18n.t("server.sheet_called", sheet=sheet, name=path.name))
        ws = wb[sheet]
        cols = detect_columns(ws)
        if "ts" not in cols:
            raise WorkbookError(i18n.t("server.shift_no_timecodes", sheet=sheet))
        top = ws.max_row
        lo = 2 if first is None else max(2, int(first))
        hi = top if last is None else min(top, int(last))
        if lo > hi:
            raise WorkbookError(i18n.t("server.shift_no_rows", sheet=sheet, first=lo, last=hi))
        rows, untimed, below, past, times = [], [], [], [], {}
        # how the sheet writes its timecodes on each side of the hour, read before any cell changes (timefix)
        style = shift_style(ws.cell(r, cols["ts"]).value for r in range(2, top + 1))
        kept_pad = shift_hint(path, sheet)
        if style["implied"] and kept_pad is not None:
            # no cell says how the sheet pads its minutes now: what the last shift saw says (datalows)
            style["pads"][(False, 2)] = kept_pad
        crossed = 0
        for r in range(2, top + 1):
            cell = ws.cell(r, cols["ts"])
            value = cell.value
            seconds = ts_seconds(value) if value is not None and not isinstance(value, bool) else None
            if seconds is not None:
                times[r] = seconds
            if not lo <= r <= hi:
                continue
            if seconds is None:
                # a row with no passage at all is no row to count
                if value is not None or any(ws.cell(r, c).value not in (None, "") for c in cols.values()):
                    untimed.append(r)
                continue
            after = seconds + by
            if after < 0:
                below.append(r)
                continue
            if isinstance(value, (dt.time, dt.datetime)) and after >= 24 * 3600:
                past.append(r)
                continue
            rows.append({"row": r, "before": seconds, "after": after})
            if (seconds >= 3600) != (after >= 3600):
                crossed += 1
            if by:
                cell.value = shifted_like(value, after, style)
        import formats
        listed = lambda ns: formats.list_words([str(n) for n in ns])
        if below:
            raise WorkbookError(i18n.t("server.shift_refused.below", n=len(below), sheet=sheet, rows=listed(below)))
        if past:
            raise WorkbookError(i18n.t("server.shift_refused.past", n=len(past), sheet=sheet, rows=listed(past)))
        changed = bool(by) and bool(rows)
        if changed and not dry:
            _atomic_save(wb, path)
            if style["explicit"] is not None:
                shift_hint(path, sheet, style["explicit"])
        ends = lambda one: {"row": one["row"], "before": timecode(one["before"], form),
                            "after": timecode(one["after"], form)} if one else None
        return {"sheet": sheet, "by": by, "from_row": lo, "to_row": hi, "rows": rows, "count": len(rows),
                "untimed": untimed, "first": ends(rows[0] if rows else None), "last": ends(rows[-1] if rows else None),
                "changed": changed, "times": times, "crossed": crossed}
    finally:
        wb.close()


# ------------------------------------------------------------ find and replace



def _wordy(ch: str) -> bool:
    """A letter or a digit, which a whole word may not run into."""
    return ch.isalnum()


def find_spans(text, find, word: bool = True, case: bool = False) -> list[tuple[int, int]]:
    """Every occurrence of `find` in `text`, as (start, end), left to right and never overlapping.

    The match is literal, never a pattern. With `case` off a capital and a small letter match each
    other. With `word` on an occurrence may not run into a letter or a digit at an end that is a
    letter or a digit itself, so "so" never matches inside "also" or "sofa" and does match "so,"
    and "So", and "so " still matches before the next word. `findSpans` in static/app.js keeps the
    same rules, so the count on the page and the replace here never disagree.
    """
    text = "" if text is None else str(text)
    find = "" if find is None else str(find)
    if not find or not text:
        return []
    pattern = re.compile(re.escape(find), 0 if case else re.IGNORECASE)
    spans: list[tuple[int, int]] = []
    pos = 0
    while pos <= len(text):
        m = pattern.search(text, pos)
        if not m:
            break
        start, end = m.span()
        if word and ((start > 0 and _wordy(text[start]) and _wordy(text[start - 1]))
                     or (end < len(text) and _wordy(text[end - 1]) and _wordy(text[end]))):
            pos = start + 1
            continue
        spans.append((start, end))
        pos = end
    return spans


def keep_case(found: str, replace: str) -> str:
    """Replace with in the case of what it replaces, for a find with Match case off: a word found
    in capitals is replaced in capitals, one found with a capital first letter gets a capital first
    letter, and one found in small letters is written as typed (item 139)."""
    letters = [c for c in found if c.isalpha()]
    if not letters or not replace:
        return replace
    if len(letters) > 1 and all(c.isupper() for c in letters):
        return replace.upper()
    if letters[0].isupper():
        return replace[0].upper() + replace[1:]
    return replace


def _splice(text: str, spans, replace: str, keep: bool = False) -> str:
    """The text with every span in it replaced, the spans in order and never overlapping. With
    `keep` each replacement takes the case of what it replaces (see `keep_case`)."""
    out, at = [], 0
    for start, end in spans:
        out.append(text[at:start])
        out.append(keep_case(text[start:end], replace) if keep else replace)
        at = end
    out.append(text[at:])
    return "".join(out)


FONT_FIELDS = ("rFont", "charset", "family", "b", "i", "strike", "outline", "shadow", "condense",
               "extend", "sz", "u", "vertAlign", "scheme")


def font_wire(font: InlineFont | None) -> dict | None:
    """A run's font as plain values, for a JSON record to carry and `font_from` to rebuild."""
    if font is None:
        return None
    out = {k: getattr(font, k) for k in FONT_FIELDS if getattr(font, k, None) is not None}
    c = font.color
    if c is not None:
        if c.type == "rgb":
            out["rgb"] = c.rgb
        elif getattr(c, "theme", None) is not None:
            out["theme"] = c.theme
        if getattr(c, "tint", None) is not None:
            out["tint"] = c.tint
    return out


def font_from(wire: dict | None) -> InlineFont:
    """The font `font_wire` wrote down, or the crux orange when there is none."""
    if not wire:
        return ORANGE
    kw = {k: wire[k] for k in FONT_FIELDS if k in wire}
    if "rgb" in wire:
        color = Color(rgb=wire["rgb"], tint=wire.get("tint", 0.0))
    elif "theme" in wire:
        color = Color(theme=wire["theme"], tint=wire.get("tint", 0.0))
    else:
        color = None
    return InlineFont(color=color, **kw)


def _crux_spans(value) -> list[tuple[int, int, InlineFont | None]]:
    """Where a cell's orange runs sit, as (start, end, font) in its plain text."""
    text, fonts = _char_fonts(value)
    spans, i = [], 0
    while i < len(text):
        if not is_crux_font(fonts[i]):
            i += 1
            continue
        j = i
        while j < len(text) and is_crux_font(fonts[j]):
            j += 1
        spans.append((i, j, fonts[i]))
        i = j
    return spans


def _transcript_sheets(wb):
    """The sheets the turn screen reads, the ones `read_case` keeps, with their columns."""
    for ws in wb.worksheets:
        cols = detect_columns(ws)
        if {"name", "ts", "transcript"} <= set(cols):
            yield ws, cols


# The cells a find and replace reaches on each row (Adam, 24 October 2026, "Everything follows"): the
# transcript, then the experiential statements, the quotes, the exploratory notes and the interviewer's
# notes, each by its role in `detect_columns`, so the words found change wherever the row holds them.
REPLACE_ROLES = ("transcript", "es", "kq", "en", "note")
# what the dry run and the command line call each column, by its role
ROLE_NAMES = {"transcript": "transcript", "es": "statements", "kq": "quotes", "en": "exploratory notes",
              "note": "interviewer notes"}


def replace_pairs(find=None, replace=None, pairs=None) -> list[tuple[str, str]]:
    """The finds and their replacements a replace runs, in order: `pairs` when given, else the one
    `find` and `replace`. An empty find is refused, a line break in either is refused, and a pair whose
    replacement reads as its find is left out, since it changes nothing."""
    given = [(find, replace)] if pairs is None else list(pairs)
    out = []
    for item in given:
        f, r = (item[0], item[1]) if isinstance(item, (list, tuple)) and len(item) == 2 else (None, None)
        f = "" if f is None else str(f)
        r = "" if r is None else str(r)
        if not f:
            raise WorkbookError(i18n.t("server.type_words_find_first"))
        if any(ch in f + r for ch in "\r\n"):
            raise WorkbookError(i18n.t("server.find_replace_one_line_each"))
        if f != r:
            out.append((f, r))
    return out


def _replaced(text: str, pairs, word: bool, case: bool) -> tuple[str, int]:
    """One piece of text with every pair run over it in order, each on what the one before left, and
    how many occurrences changed. An occurrence that already reads as its replacement is left and not
    counted."""
    count = 0
    for find, replace in pairs:
        spans = [(s, e) for s, e in find_spans(text, find, word, case)
                 if text[s:e] != (replace if case else keep_case(text[s:e], replace))]
        if spans:
            text = _splice(text, spans, replace, keep=not case)
            count += len(spans)
    return text, count


def _replaced_entries(value, role: str, pairs, word: bool, case: bool) -> tuple[str | None, int]:
    """An annotation cell with the pairs run over each of its entries, a statement, a quote or a note
    at a time, never across the blank line between two. A quotes cell's "(no quote)" keeps its place
    untouched, and an entry the replace would leave empty is left as it was, so every entry keeps its
    place and a statement keeps its card. Answers the cell's new text, or None when nothing changed, and
    the count."""
    entries = split_entries(plain_text(value) if value is not None else None)
    out, count = [], 0
    for entry in entries:
        if role == "kq" and no_quote(entry):
            out.append(entry)
            continue
        new, n = _replaced(entry, pairs, word, case)
        if n and new.strip():
            out.append(new)
            count += n
        else:
            out.append(entry)
    if not count:
        return None, 0
    return ENTRY_JOIN.join(out), count


def replace_words(path: Path, find: str | None = None, replace: str | None = None, word: bool = True,
                  case: bool = False, only: dict | None = None, pairs=None, dry: bool = False,
                  form: str | None = None) -> dict:
    """Replace `find` with `replace`, or each of `pairs` in turn, wherever a row holds the words: its
    transcript, its experiential statements, its quotes, its exploratory notes and the interviewer's
    notes (Adam, 24 October 2026, "Everything follows"), every row of every sheet, or in the transcript
    the one occurrence `only` names. `find_spans` matches in every cell alike.

    `only` is {"sheet", "row", "ordinal", "text"}: the occurrence's 0-based place among that row's
    transcript matches, counted again here by the same rules, and the row's text as the page holds it.
    A place that is no longer there, or a row that reads differently, is refused with nothing written.
    Only the transcript changes then, since the occurrence is the transcript's.

    A transcript cell is written through `rewrite_transcript`, its highlights kept by phrase. An
    annotation cell is written a statement, a quote or a note at a time (see `_replaced_entries`), as
    plain text, no cell ever gaining a fill. The header row is never touched. An empty find is refused,
    and a replace equal to the find does nothing. The workbook is loaded once and saved once, and with
    `dry` it is never saved. Each row changed comes back with its old and its new transcript, its runs,
    the highlights dropped and where each sat, the occurrences replaced in it, `columns`, the count in
    each column by role, `cells`, each annotation cell changed with its old and its new text, and its
    timecode, `time`, written as `form` says, by default as the project's timecodes say.
    """
    path = Path(path)
    guard_lock(path)
    form = form or timecodes_for(path)
    pairs = replace_pairs(find, replace, pairs)
    if not pairs:
        return {"rows": [], "counts": {}, "replaced": 0, "changed": False}
    if only is not None and len(pairs) != 1:
        raise WorkbookError(i18n.t("server.one_occurrence_replaced_one_find"))
    if only is not None and int(only["row"]) < 2:
        raise WorkbookError(i18n.t("server.header_row_never_edited"))
    wb = openpyxl.load_workbook(checked(path), rich_text=True)
    try:
        sheets = list(_transcript_sheets(wb))
        if only is not None and only["sheet"] not in [ws.title for ws, _ in sheets]:
            raise WorkbookError(i18n.t("server.sheet_called", sheet=only['sheet'], name=path.name))
        rows: list[dict] = []
        counts: dict[str, int] = {}
        for ws, cols in sheets:
            if only is not None and ws.title != only["sheet"]:
                continue
            numbers = [int(only["row"])] if only is not None else range(2, ws.max_row + 1)
            for r in numbers:
                cell = ws.cell(r, cols["transcript"])
                old = plain_text(cell.value)
                columns: dict[str, int] = {}
                text, dropped, marks = old, [], []
                if only is not None:
                    f, rep = pairs[0]
                    spans = find_spans(old, f, word, case)
                    place = int(only.get("ordinal") or 0)
                    expect = only.get("text")
                    if (expect is not None and str(expect) != old) or not 0 <= place < len(spans):
                        raise WorkbookError(i18n.t("server.occurrence_longer_where_nothing_written"))
                    s, e = spans[place]
                    if old[s:e] != (rep if case else keep_case(old[s:e], rep)):
                        text, columns["transcript"] = _splice(old, [(s, e)], rep, keep=not case), 1
                else:
                    text, n = _replaced(old, pairs, word, case)
                    if n:
                        columns["transcript"] = n
                cells: dict[str, dict] = {}
                if only is None:
                    for role in REPLACE_ROLES[1:]:
                        if role not in cols:
                            continue
                        held = ws.cell(r, cols[role]).value
                        new, n = _replaced_entries(held, role, pairs, word, case)
                        if n:
                            cells[role] = {"old": plain_text(held), "new": new}
                            columns[role] = n
                if not columns:
                    continue
                if "transcript" in columns:
                    marks = _crux_spans(cell.value)
                    if dry:
                        _value, dropped = rekey_crux(cell.value, text)
                    else:
                        dropped = rewrite_transcript(cell, text)
                if not dry:
                    for role, change in cells.items():
                        ws.cell(r, cols[role]).value = change["new"]
                seconds = ts_seconds(ws.cell(r, cols["ts"]).value)
                n = sum(columns.values())
                changed = {"sheet": ws.title, "row": r, "old": old, "text": text if dry else plain_text(cell.value),
                           "runs": cell_runs(cell.value), "dropped": dropped, "count": n,
                           "columns": columns, "cells": cells, "time": timecode(seconds, form)}
                if dropped:
                    # where each dropped highlight sat in the old text, and its font, for an undo
                    changed["crux"] = [[s, e, font_wire(f)] for s, e, f in marks if old[s:e] in dropped]
                rows.append(changed)
                counts[ws.title] = counts.get(ws.title, 0) + n
        if rows and not dry:
            reword_references(wb, path, rows)
            _atomic_save(wb, path)
        return {"rows": rows, "counts": counts, "replaced": sum(counts.values()), "changed": bool(rows) and not dry}
    finally:
        wb.close()


def names_in_book(path: Path, fix, dry: bool = False, times: dict | None = None) -> dict:
    """The project's list of names run over a workbook already in (namesui, 8 November 2026): every row of every
    sheet the turn screen reads, its speaker's name, its transcript, then each statement, quote, exploratory note
    and interviewer's note one entry at a time, in that order, so a check and a replace meet each find in the same
    place. `fix(text, role, sheet, row)` answers the text as it is to be, the finds left as written by the caller's
    skips. A transcript is written through `rewrite_transcript`, its highlights kept by phrase, an annotation cell
    entry by entry, an entry the change would leave empty left as it was. With `dry` nothing is saved and an open
    workbook is not refused. Answers each row changed as `replace_words` answers one, with `cells`, the old and the
    new text of each annotation cell, which the boards and the GETs follow (`idiograph_routes.follow_replace`).
    `times`, when given, gathers each row's timecode in seconds by sheet and row, None for a row with none, for the
    app's review of the names to say where each find is (namesbuild)."""
    path = Path(path)
    if not dry:
        guard_lock(path)
    wb = openpyxl.load_workbook(checked(path), rich_text=True)
    try:
        rows: list[dict] = []
        for ws, cols in _transcript_sheets(wb):
            for r in range(2, ws.max_row + 1):
                columns: dict[str, int] = {}
                cells: dict[str, dict] = {}
                if times is not None:
                    times[(ws.title, r)] = ts_seconds(ws.cell(r, cols["ts"]).value)
                name_cell = ws.cell(r, cols["name"])
                name_was = name_cell.value if isinstance(name_cell.value, str) else None
                name_new = fix(name_was, "speaker", ws.title, r) if name_was and name_was.strip() else name_was
                if name_new != name_was:
                    columns["name"] = 1
                cell = ws.cell(r, cols["transcript"])
                old = plain_text(cell.value)
                text = fix(old, "transcript", ws.title, r) if old else old
                if text != old:
                    columns["transcript"] = 1
                for role in REPLACE_ROLES[1:]:
                    if role not in cols:
                        continue
                    held = ws.cell(r, cols[role]).value
                    entries = split_entries(plain_text(held) if held is not None else None)
                    out, changed = [], False
                    for entry in entries:
                        new = entry if role == "kq" and no_quote(entry) else fix(entry, role, ws.title, r)
                        if new != entry and new.strip():
                            out.append(new)
                            changed = True
                        else:
                            out.append(entry)
                    if changed:
                        cells[role] = {"old": plain_text(held), "new": ENTRY_JOIN.join(out)}
                        columns[role] = 1
                if not columns:
                    continue
                if not dry:
                    if "name" in columns:
                        name_cell.value = name_new
                    if "transcript" in columns:
                        rewrite_transcript(cell, text)
                    for role, change in cells.items():
                        ws.cell(r, cols[role]).value = change["new"]
                rows.append({"sheet": ws.title, "row": r, "old": old, "text": text, "columns": columns, "cells": cells,
                             "dropped": [], "count": len(columns)})
        if rows and not dry:
            reword_references(wb, path, rows)
            _atomic_save(wb, path)
        return {"rows": rows, "changed": bool(rows) and not dry}
    finally:
        wb.close()


def put_back(path: Path, records: list[dict], to: str) -> list[dict]:
    """Write each edit record's text back into its row: `old` for an undo, `new` for a redo, the
    transcript and every annotation cell the record names under `cells` alike.

    Every row is read first, and nothing is written unless each cell still holds the other text of its
    record, so a passage changed since is refused whole. A transcript goes through `rewrite_transcript`,
    which finds the highlights again by phrase, and an undo then puts a highlight the replace dropped
    back on the characters it covered, from the record's `crux`. One load, one save. Each row comes
    back as `replace_words` answers it, with the annotation cells it wrote, by role.
    """
    if to not in ("old", "new"):
        raise WorkbookError(i18n.t("server.replace_undone_redone_nothing_else"))
    other = "new" if to == "old" else "old"
    path = Path(path)
    guard_lock(path)
    wb = openpyxl.load_workbook(checked(path), rich_text=True)
    try:
        plan = []
        for record in records:
            sheet, row = record["sheet"], int(record["row"])
            if sheet not in wb.sheetnames:
                raise WorkbookError(i18n.t("server.sheet_called", sheet=sheet, name=path.name))
            ws = wb[sheet]
            cols = detect_columns(ws)
            if "transcript" not in cols or row < 2:
                raise WorkbookError(i18n.t("server.passage_replace_changed_reads_differently"))
            cell = ws.cell(row, cols["transcript"])
            if plain_text(cell.value) != record[other]:
                raise WorkbookError(i18n.t("server.passage_replace_changed_reads_differently"))
            for role, change in (record.get("cells") or {}).items():
                if (role not in cols
                        or split_entries(plain_text(ws.cell(row, cols[role]).value)) != split_entries(change[other])):
                    raise WorkbookError(i18n.t("server.passage_replace_changed_reads_differently"))
            plan.append((record, ws, cols, cell))
        rows = []
        for record, ws, cols, cell in plan:
            target = record[to]
            dropped = rewrite_transcript(cell, target) if target != plain_text(cell.value) else []
            if to == "old" and record.get("crux"):
                text, fonts = _char_fonts(cell.value)
                for start, end, *font in record["crux"]:
                    start, end = int(start), int(end)
                    if 0 <= start < end <= len(text) and not all(is_crux_font(f) for f in fonts[start:end]):
                        fonts[start:end] = [font_from(font[0] if font else None)] * (end - start)
                cell.value = _rebuild(text, fonts)
            cells = {}
            for role, change in (record.get("cells") or {}).items():
                ws.cell(int(record["row"]), cols[role]).value = change[to] or None
                cells[role] = {"old": change[other], "new": change[to]}
            rows.append({"sheet": ws.title, "row": int(record["row"]), "text": plain_text(cell.value),
                         "runs": cell_runs(cell.value), "dropped": dropped, "cells": cells})
        if rows:
            reword_references(wb, path, rows)
            _atomic_save(wb, path)
        return rows
    finally:
        wb.close()


def passage_cells(path: Path, places) -> dict[tuple[str, int], dict]:
    """What the turn screen holds of each row `places` names, (sheet, row), as `read_case` gives it:
    the statements, the notes, the quotes, the pairs, whether its quotes are still to pair, its version
    and the interviewer's note, for the page to take in after a replace or its undo. Read-only."""
    wanted = {(str(s), int(r)) for s, r in places}
    out: dict[tuple[str, int], dict] = {}
    if not wanted:
        return out
    wb = openpyxl.load_workbook(checked(path), rich_text=True)
    try:
        for ws in wb.worksheets:
            if ws.title not in {s for s, _ in wanted}:
                continue
            cols = detect_columns(ws)
            for sheet, r in sorted(wanted):
                if sheet != ws.title:
                    continue
                held = lambda role: ws.cell(r, cols[role]).value if role in cols else None
                out[(sheet, r)] = dict(turn_now(held("es"), held("en"), held("kq")),
                                       note=field_to_lines(held("note")) if "note" in cols else "")
    finally:
        wb.close()
    return out




def row_cells(path: Path, sheet: str, row: int) -> tuple:
    """One row's cells of a transcript sheet, read-only as `themes.read_cards` reads them, with the sheet's columns
    and their width, plus matching persisted ES references by key, or no columns for a sheet with no statements
    (copiesadd, 16 November 2026: a statement a save
    adds joins the copies from its row alone)."""
    path = Path(path)
    guard_place(path)
    try:
        book = openpyxl.load_workbook(whole(path), read_only=True, data_only=True)
    except WorkbookError:
        raise
    except Exception as exc:
        raise WorkbookError(i18n.t("server.could_read", name=path.name, exc=getattr(exc, "strerror", None) or type(exc).__name__))
    try:
        if sheet not in book.sheetnames:
            return (), None, 0, {}
        ws = book[sheet]
        cols = detect_columns(ws)
        if not {"name", "ts", "transcript", "es"} <= set(cols):
            return (), None, 0, {}
        width = max(cols.values())
        values = next(ws.iter_rows(min_row=int(row), max_row=int(row), max_col=width, values_only=True), ())
        values = tuple(values) + (None,) * (width - len(values))
        refs = {}
        state = es_index(book)
        if state:
            import themes
            point = str(es_timepoints(path, state, book.sheetnames).get(sheet, 1))
            scope = state.get(point, {"last": 0, "live": {}, "retired": {}})
            prefix = f"{sheet}:{int(row)}:"
            live = {k: v for k, v in scope["live"].items() if k.startswith(prefix)}
            current = {themes.card_key(sheet, int(row), i): es_digest(text)
                       for i, text in enumerate(split_entries(values[cols["es"] - 1]))}
            # Reconciliation is passage-local. A matching repeated slot is not
            # certain if another occurrence was added or removed from the row.
            previous_counts = Counter(rec[2] for rec in live.values())
            current_counts = Counter(current.values())
            refs = {k: f"ES{rec[1]}" for k, rec in live.items() if current.get(k) == rec[2]
                    and previous_counts[rec[2]] == current_counts[rec[2]]}
    finally:
        book.close()
    return values, cols, width, refs


def _note_column(ws) -> int:
    """Add the Interviewer notes heading to a sheet that has none, and say where it went.

    The heading goes in the first empty header cell after the last used one, in the header font,
    and the column takes its width. Nothing else on the sheet changes and no cell gains a fill.
    """
    used = [c for c, v in enumerate(header_row(ws), start=1) if v is not None and str(v).strip()]
    col = (max(used) if used else 0) + 1
    if col > 12:
        raise WorkbookError(i18n.t("server.room_column_first_twelve_columns", note_header=NOTE_HEADER, title=ws.title))
    head = ws.cell(1, col)
    head.value, head.font, head.alignment = NOTE_HEADER, HFONT, ALIGN
    ws.column_dimensions[get_column_letter(col)].width = NOTE_WIDTH
    return col


def save_interviewer_note(path: Path, sheet: str, row: int, text: str, interviewer: str, dry: bool = False) -> dict:
    """Write the analyst's note on one of his own turns into the Interviewer notes column.

    The row's speaker must be the interviewer. The column is added the first time a note is
    written on the sheet and found by its header after that. A cell whose text is the same is left
    exactly as it is, an empty text clears the cell, and the cell written takes the body font and
    alignment the three fields' cells carry. Nothing else in the workbook is touched, and nothing in
    the progress file, so an interviewer's turn stays context and never a stop. The answer carries the
    note it held, `old`, and with `dry` nothing is saved (26 October, an agent's dry run).
    """
    path = Path(path)
    guard_lock(path)
    wb = openpyxl.load_workbook(checked(path), rich_text=True)
    try:
        if sheet not in wb.sheetnames:
            raise WorkbookError(i18n.t("server.sheet_called", sheet=sheet, name=path.name))
        ws = wb[sheet]
        cols = detect_columns(ws)
        if "name" not in cols:
            raise WorkbookError(i18n.t("server.speaker_column", sheet=sheet))
        row = int(row)
        if row < 2:
            raise WorkbookError(i18n.t("server.header_row_never_edited"))
        speaker = _norm(ws.cell(row, cols["name"]).value) if row <= ws.max_row else ""
        if not speaker or speaker != _norm(interviewer):
            raise WorkbookError(i18n.t("server.interviewer_notes_belong_interviewer_s"))
        value = lines_to_field(text)
        changed = False
        old = field_to_lines(ws.cell(row, cols["note"]).value) if "note" in cols else ""
        if "note" in cols:
            cell = ws.cell(row, cols["note"])
            if split_entries(cell.value) != split_entries(value):
                cell.value = value
                cell.font, cell.alignment = FONT, ALIGN
                changed = True
        elif value is not None:
            # an empty note on a sheet with no column has nothing to clear, and adds no column
            cell = ws.cell(row, _note_column(ws))
            cell.value = value
            cell.font, cell.alignment = FONT, ALIGN
            changed = True
        if changed and not dry:
            _atomic_save(wb, path)
        return {"row": row, "sheet": sheet, "text": field_to_lines(value), "changed": changed, "old": old}
    finally:
        wb.close()


QUOTE_HEADER = HEADER[-1]


def quote_heading(path: Path, dry_run: bool = False) -> list[dict]:
    """The quotes column's heading renamed from Key quotes to Quote on every annotation sheet, the one
    op that renames it (Adam's ruling of 23 October 2026, for a workbook made before 22 October).

    An annotation sheet is one the turn screen reads, with a quotes column. A heading reading Key
    quotes, or Key quote, takes the word Quote and keeps its font, fill, border and alignment. No other
    cell is touched. A sheet headed Quote already, one whose quotes column is headed some other way, and
    one with no quotes column are left as they are and said so. Answers each sheet with `sheet`,
    `column`, `was`, `now` and `change`, one of rename, already, other or none. With `dry_run`, or with
    nothing to rename, nothing is written. The caller holds the case's lock."""
    path = Path(path)
    guard_lock(path)
    wb = openpyxl.load_workbook(checked(path), rich_text=True)
    try:
        out = []
        for ws, cols in _transcript_sheets(wb):
            if "kq" not in cols:
                out.append({"sheet": ws.title, "column": None, "was": None, "now": None, "change": "none"})
                continue
            cell = ws.cell(1, cols["kq"])
            was = plain_text(cell.value)
            said = " ".join(was.split())
            if said == QUOTE_HEADER:
                change = "already"
            elif "key quote" in said.lower():
                change = "rename"
            else:
                change = "other"
            if change == "rename":
                cell.value = QUOTE_HEADER
            out.append({"sheet": ws.title, "column": get_column_letter(cols["kq"]), "was": was,
                        "now": QUOTE_HEADER if change == "rename" else was, "change": change})
        if not dry_run and any(s["change"] == "rename" for s in out):
            _atomic_save(wb, path)
        return out
    finally:
        wb.close()




def edit_statement(path: Path, sheet: str, row: int, line: int, text: str, old: str | None = None) -> dict:
    """Replace one line of one row's experiential statements cell, the PETs screen's one write.

    The cell is split into its lines and joined again the way the turn screen's save does, so every
    other line stays as it was, and the cell keeps its font, its alignment and its number format and
    never gains a fill. The text is kept to one line, and an empty one is refused. With `old`, a
    line that no longer reads so is refused, so an undo never writes over a line changed since.
    Behind the same lock guard as `save_turn`, so a workbook Excel has open is refused, and nothing
    else in the workbook is touched. A text that is the same writes nothing.
    """
    path = Path(path)
    guard_lock(path)
    new = " ".join(str(text or "").split())
    if not new:
        raise WorkbookError(i18n.t("server.statement_cannot_left_empty_esc"))
    wb = openpyxl.load_workbook(checked(path), rich_text=True)
    try:
        if sheet not in wb.sheetnames:
            raise WorkbookError(i18n.t("server.sheet_called", sheet=sheet, name=path.name))
        ws = wb[sheet]
        cols = detect_columns(ws)
        if "es" not in cols:
            raise WorkbookError(i18n.t("server.experiential_statements_column", sheet=sheet))
        row, line = int(row), int(line)
        if row < 2:
            raise WorkbookError(i18n.t("server.header_row_never_edited"))
        cell = ws.cell(row, cols["es"])
        entries = split_entries(plain_text(cell.value) if isinstance(cell.value, CellRichText) else cell.value)
        if not 0 <= line < len(entries):
            raise WorkbookError(i18n.t("server.statement_longer_workbook_nothing_written"))
        was = entries[line]
        if old is not None and " ".join(was.split()) != " ".join(str(old).split()):
            raise WorkbookError(i18n.t("server.statement_reads_differently_workbook_now"))
        changed = was != new
        if changed:
            after = list(entries)
            after[line] = new
            update_references(wb, path, sheet, row, entries, after, lines={i: i for i in range(len(entries))})
            entries[line] = new
            cell.value = join_entries(entries)
            _atomic_save(wb, path)
        return {"sheet": sheet, "row": row, "line": line, "old": was, "text": new, "changed": changed}
    finally:
        wb.close()


# ------------------------------------------------- create from a raw source

def source_pairs(es_text, kq_text) -> tuple[str | None, str | None]:
    """A raw source's statements and quotes, a line each, as the two cells the workbook keeps: paired by order,
    the first quote the first statement's (ayabuild12, 9 November 2026), "(no quote)" for a statement past the
    last quote once any quote is there, and a quote past the last statement kept after them, so the turn is
    listed under Quotes to pair. Nothing is lost."""
    lines = lambda text: [ln.strip() for ln in str(text or "").splitlines() if ln.strip()]
    return pairs_to_cells(pair_entries(lines(es_text), lines(kq_text)))


def quote_census(passages) -> dict:
    """What an import's quotes come to, counts only (ayabuild12): `passages`, each `(words, statements, quotes)`
    with the statements and the quotes a list of lines in the file's order. `paired` statements with a quote,
    `unpaired` quotes past the last statement, which wait under Quotes to pair, `no_quote` statements past the
    last quote, and `unmarked` quotes not word for word in their passage, kept as the statement's quote but not
    marked in the words."""
    out = {"paired": 0, "unpaired": 0, "no_quote": 0, "unmarked": 0}
    for words, statements, quotes in passages:
        statements, quotes = [s for s in statements if s.strip()], [q for q in quotes if q.strip()]
        out["paired"] += min(len(statements), len(quotes))
        out["unpaired"] += max(0, len(quotes) - len(statements))
        if quotes:
            out["no_quote"] += max(0, len(statements) - len(quotes))
        out["unmarked"] += sum(1 for q in quotes if not quote_reach(q, [words or ""], 0))
    return out


def create_from_source(source: Path, out: Path, made: str = "") -> Path:
    """Build an annotated workbook from a raw `Name | Timestamp | Transcript` source.

    The annotation columns are inserted in Adam's order, with the reference workbook's headers, widths and
    formatting. The source is opened read-only and never written to. `made`, for a workbook an
    agent made, says who made it for which request, in the file's own description.
    """
    source, out = Path(source), Path(out)
    if "Source" in out.parts:
        raise WorkbookError(i18n.t("server.refusing_write_into_source_folder"))
    if out.exists():
        raise WorkbookError(i18n.t("server.already_exists_open_instead_rename", name=out.name))
    guard_lock(out)
    src = openpyxl.load_workbook(source, rich_text=True)
    wb = openpyxl.Workbook()
    blank = wb.active                      # the empty sheet a new workbook starts with
    if blank is not None:
        wb.remove(blank)
    for ws_src in src.worksheets:
        cols = detect_columns(ws_src)
        if not {"name", "ts", "transcript"} <= set(cols):
            continue
        _annotated_sheet(wb, ws_src, cols)
    src.close()
    if not wb.sheetnames:
        raise WorkbookError(i18n.t("server.transcript_sheets_found", name=source.name))
    if made:
        wb.properties.description = made
    _atomic_save(wb, out)
    wb.close()
    return out


def _annotated_sheet(wb, ws_src, cols: dict[str, int]):
    """One sheet of an annotated workbook made from a raw source's sheet of the same name, at the end
    of `wb`: the six headers, the speaker, the time and the words, the reference workbook's widths,
    fonts and wrapping, the panes frozen at C2 and the zoom at 160."""
    ws = wb.create_sheet(ws_src.title)
    for col, h in zip("ABCDEF", HEADER):
        c = ws[f"{col}1"]
        c.value, c.font, c.alignment = h, HFONT, ALIGN
    # a Word table's notes, which a raw source made from one carries beside the words (19 October),
    # each written as the statements screen writes it, a line an entry
    extras = {role: c for c, raw in enumerate(header_row(ws_src)[:12], start=1) if raw is not None
              for head, role in RAW_EXTRAS.items() if str(raw).strip().lower() == head}
    if "note" in cols:
        extras["note"] = cols["note"]
    places = {"es": 3, "en": 5, "note": 7, "kq": 6}
    marked = []
    for r in range(2, ws_src.max_row + 1):
        ws.cell(r, 1, ws_src.cell(r, cols["name"]).value)
        tsc = ws.cell(r, 2, ws_src.cell(r, cols["ts"]).value)
        tsc.number_format = ws_src.cell(r, cols["ts"]).number_format
        ws.cell(r, 4, ws_src.cell(r, cols["transcript"]).value)
        held = {role: ws_src.cell(r, c).value for role, c in extras.items()}
        held = {role: (plain_text(v) if isinstance(v, CellRichText) else str(v)) if v is not None else None
                for role, v in held.items()}
        if "kq" in held:
            # each quote line with the statement on the same line, as the statements screen pairs them: a quote
            # past the last statement waits under Quotes to pair, a statement past the last quote has none
            held["es"], held["kq"] = source_pairs(held.get("es"), held["kq"])
        for role in extras:
            value = held[role]
            value = (value if role in ("es", "kq") and "kq" in held else lines_to_field(value)) if value is not None else None
            if value is not None:
                if role == "note" and ws.cell(1, 7).value is None:
                    head = ws.cell(1, 7)
                    head.value, head.font, head.alignment = NOTE_HEADER, HFONT, ALIGN
                    ws.column_dimensions["G"].width = NOTE_WIDTH
                cell = ws.cell(r, places[role], value)
                cell.font, cell.alignment = FONT, ALIGN
        if "ctx" in cols and str(ws_src.cell(r, cols["ctx"]).value or "").strip():
            marked.append(r)
        for col in range(1, 7):
            cell = ws.cell(r, col)
            cell.font, cell.alignment = FONT, ALIGN
    if marked:
        # the context marks after every other column, Interviewer notes included, once those are placed
        at = 8 if ws.cell(1, 7).value is not None else 7
        head = ws.cell(1, at)
        head.value, head.font, head.alignment = CONTEXT_HEADER, HFONT, ALIGN
        ws.column_dimensions[get_column_letter(at)].width = 12.0
        for r in marked:
            cell = ws.cell(r, at, CONTEXT_HEADER)
            cell.font, cell.alignment = FONT, ALIGN
    for col, w in WIDTHS.items():
        ws.column_dimensions[col].width = w
    ws.freeze_panes = "C2"
    ws.sheet_view.zoomScale = 160
    return ws


def add_from_source(source: Path, sheets, out: Path) -> Path:
    """Sheets of a raw source added to an annotated workbook that stands, a further interview each,
    at the end and made as `create_from_source` makes one, with nothing already there changed: every
    sheet, cell, style, width and pane stays as it was. Refused when Excel has the workbook open,
    when a sheet of that name is there already, and when the source has no such transcript sheet.
    The source is opened read-only and never written to."""
    source, out = Path(source), Path(out)
    guard_lock(out)
    src = openpyxl.load_workbook(source, rich_text=True)
    try:
        wb = openpyxl.load_workbook(out, rich_text=True)
        try:
            taken = {name.lower() for name in wb.sheetnames}
            for title in sheets:
                title = str(title)
                if title.lower() in taken:
                    raise WorkbookError(i18n.t("server.sheet_named_already", name=out.name, title=title))
                ws_src = src[title] if title in src.sheetnames else None
                cols = detect_columns(ws_src) if ws_src is not None else {}
                if not {"name", "ts", "transcript"} <= set(cols):
                    raise WorkbookError(i18n.t("server.transcript_sheet_named", name=source.name, title=title))
                _annotated_sheet(wb, ws_src, cols)
                taken.add(title.lower())
            _atomic_save(wb, out)
        finally:
            wb.close()
    finally:
        src.close()
    return out


# ------------------------------------------------------ trimming the ends

def _shift_row_heights(ws, first: int, count: int, inserted: bool = False) -> None:
    """Move custom row heights with their rows after a delete, or after an insert.

    `delete_rows` and `insert_rows` carry the cells and their styles, and leave `row_dimensions`
    where they were, so a row height would end up on a different row than the one it was set for.
    After a delete the heights below the gap move up by `count` and the deleted rows' heights go.
    After an insert every height from `first` down moves down by `count`, and the new rows start
    with none, for the caller to set.
    """
    dims = ws.row_dimensions
    kept = {}
    for index in sorted(dims):
        if inserted:
            kept[index + count if index >= first else index] = dims[index]
        elif index < first:
            kept[index] = dims[index]
        elif index >= first + count:
            kept[index - count] = dims[index]
    for index in list(dims):
        del dims[index]
    for index, dim in kept.items():
        dim.index = index
        dims[index] = dim


def archive_copy(path: Path, label: str) -> Path:
    """Copy the workbook to `_Archive/<stem> (<label> <date-time>).xlsx` before any row moves.

    Two operations inside the same minute each keep a copy of their own, because an undo restores
    from the one it was given and must never find another operation's copy in its place.
    """
    path = Path(path)
    archive = case_folder(path) / "_Archive"
    archive.mkdir(parents=True, exist_ok=True)
    stamp = dt.datetime.now().strftime("%Y%m%d-%H%M")
    backup = archive / f"{path.stem} ({label} {stamp}).xlsx"
    n = 2
    while backup.exists():
        backup = archive / f"{path.stem} ({label} {stamp}-{n}).xlsx"
        n += 1
    shutil.copy2(path, backup)
    return backup


def trim_preview(path: Path, sheet: str, row: int, direction: str, form: str | None = None) -> dict:
    """The rows a trim would take, without touching anything, its times as `form` says, by default as
    the project's timecodes say."""
    path = Path(path)
    form = form or timecodes_for(path)
    wb = openpyxl.load_workbook(checked(path), rich_text=True)
    try:
        if sheet not in wb.sheetnames:
            raise WorkbookError(i18n.t("server.sheet_called", sheet=sheet, name=path.name))
        ws = wb[sheet]
        cols = detect_columns(ws)
        row = int(row)
        if row < 2:
            raise WorkbookError(i18n.t("server.header_row_never_cut"))
        first, last = (2, row) if direction == "before" else (row, ws.max_row)
        if first > last:
            raise WorkbookError(i18n.t("server.nothing_cut_side_passage"))
        times, marked = [], 0
        for r in range(first, last + 1):
            seconds = ts_seconds(ws.cell(r, cols["ts"]).value) if "ts" in cols else None
            if seconds is not None:
                times.append(seconds)
            annotated = any(split_entries(ws.cell(r, cols[role]).value) for role in ("es", "en", "kq") if role in cols)
            crux = any(x["crux"] for x in cell_runs(ws.cell(r, cols["transcript"]).value))
            if annotated or crux:
                marked += 1
        boundary = ws.cell(row, cols["ts"]).value if "ts" in cols else None
        head = plain_text(ws.cell(row, cols["transcript"]).value)[:60]
        return {"sheet": sheet, "direction": direction, "row": row, "first": first, "last": last,
                "count": last - first + 1, "marked": marked,
                "from": timecode(min(times), form) if times else "", "to": timecode(max(times), form) if times else "",
                "timecode": timecode(ts_seconds(boundary), form), "head": head,
                "left": ws.max_row - (last - first + 1) - 1}
    finally:
        wb.close()


def trim_rows(path: Path, sheet: str, row: int, direction: str, dry: bool = False) -> dict:
    """Cut the consent talk off the front, or the goodbyes off the back.

    The workbook is copied into `_Archive` before a single row goes, because the rows themselves
    are the only record of what was there. The header row is never cut, and the transcript column
    keeps its rich text and its orange runs on every surviving row. That copy is also what
    `restore_trim` puts the rows back from. With `dry` it answers the plan, the rows it would cut, and
    writes nothing, no backup either (26 October, an agent's dry run).
    """
    path = Path(path)
    if direction not in ("before", "after"):
        raise WorkbookError(i18n.t("server.trim_runs_before_passage_after"))
    guard_lock(path)
    plan = trim_preview(path, sheet, row, direction)
    if dry:
        return dict(plan, removed=0, backup=None)

    backup = archive_copy(path, "pre-trim")

    wb = openpyxl.load_workbook(checked(path), rich_text=True)
    ws = wb[sheet]
    count = plan["last"] - plan["first"] + 1
    _adopt_before_rows(wb, path, backup)
    ws.delete_rows(plan["first"], count)
    _shift_row_heights(ws, plan["first"], count)
    shift_references(wb, path, sheet, plan["first"], count, 0)
    _atomic_save(wb, path)
    wb.close()
    return dict(plan, removed=count, backup=backup)


def _text_at(ws, cols: dict[str, int], r: int) -> str:
    """The plain text of one row's transcript cell, and nothing for the header or past the last
    row, which is read without making a cell there, so a check never grows the sheet it reads."""
    if r < 2 or r > ws.max_row:
        return ""
    return plain_text(ws.cell(r, cols["transcript"]).value)


def restore_trim(path: Path, sheet: str, first: int, count: int, backup: Path) -> dict:
    """Undo a trim: the rows it cut come back from its backup, at the place they were cut from.

    `first` and `count` are the rows the trim took. Rows open at `first` and take rows `first` to
    `first + count - 1` of the backup cell for cell, value, rich text and style, with their heights,
    the way `restore_rows` puts an assignment back. The rows that survived the cut move down and
    are not otherwise touched, so a statement, a key quote or a note written on them since stays
    where it was written. The header row is never touched and no cell gains a fill.

    The rows either side of the gap must read as the rows either side of the cut read in the
    backup. A sheet that reads differently there has been changed some other way, and it is
    refused rather than written over.
    """
    path, backup = Path(path), Path(backup)
    guard_lock(path)
    first, count = int(first), int(count)
    if first < 2:
        raise WorkbookError(i18n.t("server.header_row_never_restored_over"))
    if count < 1:
        raise WorkbookError(i18n.t("server.trim_cut_rows_nothing_put"))
    if not backup.exists():
        raise WorkbookError(i18n.t("server.backup_undo_needs_gone_from", name=backup.name))
    if backup.resolve().parent != (case_folder(path) / "_Archive").resolve():
        raise WorkbookError(i18n.t("server.backup_does_belong_participant"))
    wb = openpyxl.load_workbook(checked(path), rich_text=True)
    bk = openpyxl.load_workbook(backup, rich_text=True)
    try:
        ws, cols = _transcript_sheet(wb, sheet, path)
        if sheet not in bk.sheetnames:
            raise WorkbookError(i18n.t("server.backup_sheet_called", sheet=sheet))
        bws = bk[sheet]
        if first + count - 1 > bws.max_row:
            raise WorkbookError(i18n.t("server.backup_does_hold_rows_trim"))
        # the row above the gap is the row above the cut, and the row below it the row below
        for now, was in ((first - 1, first - 1), (first, first + count)):
            if _text_at(ws, cols, now) != _text_at(bws, cols, was):
                raise WorkbookError(i18n.t("server.rows_beside_cut_have_changed"))
        if es_index(wb):
            write_es_index(wb, indexed_statements(wb, path))
            _adopt_before_rows(bk, path, backup)
        ws.insert_rows(first, count)
        _shift_row_heights(ws, first, count, inserted=True)
        width = max(ws.max_column, bws.max_column)
        for r in range(first, first + count):
            for c in range(1, width + 1):
                _copy_cell(bws.cell(r, c), ws.cell(r, c))
            height = bws.row_dimensions[r].height if r in bws.row_dimensions else None
            if height is not None:
                ws.row_dimensions[r].height = height
        shift_references(wb, path, sheet, first, 0, count, bk)
        _atomic_save(wb, path)
    finally:
        wb.close()
        bk.close()
    return {"sheet": sheet, "first": first, "last": first + count - 1, "count": count, "restored": count}


# ------------------------------------------------ assigning words to a speaker
#
# A participant turn sometimes carries words the interviewer said, and the other way about. The
# operation takes words out of one turn and makes them a turn of the speaker they belong to, or
# gives a whole turn to another speaker. Where the speaker it lands on already holds the turn
# before or after, the two become one, so the sheet never reads the same name twice running.
#
# Every assignment is one of three shapes on the sheet: rows inserted beside the turn, rows merged
# into a neighbour and deleted, or nothing moving at all but a name or the text of two rows. The
# workbook is archived first, the way the trim archives it, and that copy is what an undo restores
# the touched rows from.

SECONDS_PER_WORD = 0.4          # the estimate for a cut in the last turn of a sheet
ROLES = ("es", "en", "kq")


def _norm(name) -> str:
    return str(name or "").strip().lower()


def sheet_speakers(ws, cols: dict[str, int]) -> list[str]:
    """The distinct Name values of a sheet, in the order they first appear. No limit on how many."""
    seen, out = set(), []
    for r in range(2, ws.max_row + 1):
        name = str(ws.cell(r, cols["name"]).value or "").strip()
        if name and name.lower() not in seen:
            seen.add(name.lower())
            out.append(name)
    return out


def _speaker_sheets(wb):
    """The sheets of a workbook that hold a transcript, a Name, a Timestamp and a Transcript column,
    each with its columns."""
    for ws in wb.worksheets:
        cols = detect_columns(ws)
        if {"name", "ts", "transcript"} <= set(cols):
            yield ws, cols


def speaker_rows(path: Path, name: str, interviewer: str = "") -> dict[str, int]:
    """How many rows of each transcript sheet carry `name` in the Name column, case and spacing set
    aside, a sheet with none left out, and never a row of the interviewer's. Only reads, so Rename
    can say what it will change before it changes anything (16 October)."""
    who, asked = _norm(interviewer), _norm(name)
    if not asked or asked == who:
        return {}
    wb = openpyxl.load_workbook(checked(path), read_only=True)
    out = {}
    try:
        for ws, cols in _speaker_sheets(wb):
            n = sum(1 for values in ws.iter_rows(min_row=2, min_col=cols["name"], max_col=cols["name"], values_only=True)
                    if values and _norm(values[0]) == asked)
            if n:
                out[ws.title] = n
    finally:
        wb.close()
    return out


def rename_speaker(path: Path, old: str, new: str, interviewer: str = "") -> dict[str, int]:
    """Rename's write (16 October): every Name cell that reads `old`, case and spacing set aside, on
    every transcript sheet, set to `new`, the interviewer's rows never touched and every other cell,
    style and font kept, never a fill. Written through the one path every write takes, and nothing
    written when no row carries the name. The answer is the rows changed on each sheet."""
    path = Path(path)
    guard_lock(path)
    who, asked = _norm(interviewer), _norm(old)
    if not asked or asked == who:
        return {}
    wb = openpyxl.load_workbook(checked(path), rich_text=True)
    out = {}
    try:
        for ws, cols in _speaker_sheets(wb):
            n = 0
            for r in range(2, ws.max_row + 1):
                cell = ws.cell(r, cols["name"])
                if cell.value is not None and _norm(cell.value) == asked:
                    cell.value = new
                    n += 1
            if n:
                out[ws.title] = n
        if out:
            _atomic_save(wb, path)
    finally:
        wb.close()
    return out


def snap_words(text: str, start: int, end: int) -> tuple[int, int]:
    """A selection widened to whole words, never half of one, with the spaces at its edges left
    outside it. Words are what whitespace separates, so punctuation travels with its word."""
    if not 0 <= start < end <= len(text):
        raise WorkbookError(i18n.t("server.selection_inside_passage_select_words"))
    while start < end and text[start].isspace():
        start += 1
    while end > start and text[end - 1].isspace():
        end -= 1
    if start >= end:
        raise WorkbookError(i18n.t("server.words_selection_assign"))
    while start > 0 and not text[start - 1].isspace():
        start -= 1
    while end < len(text) and not text[end].isspace():
        end += 1
    return start, end


def _transcript_sheet(wb, sheet: str, path: Path):
    if sheet not in wb.sheetnames:
        raise WorkbookError(i18n.t("server.sheet_called", sheet=sheet, name=Path(path).name))
    ws = wb[sheet]
    cols = detect_columns(ws)
    if not {"name", "transcript"} <= set(cols):
        raise WorkbookError(i18n.t("server.name_transcript_columns", sheet=sheet))
    return ws, cols


def _blank(ws, cols: dict[str, int], r: int) -> bool:
    return all(ws.cell(r, cols[k]).value is None for k in ("name", "ts", "transcript") if k in cols)


def _facts(ws, cols: dict[str, int], r: int) -> dict:
    """One row as the plan needs it: the speaker, the time, every character and its font, the
    annotation entries and the custom height if it has one."""
    text, fonts = _char_fonts(ws.cell(r, cols["transcript"]).value)
    raw = ws.cell(r, cols["name"]).value
    ts_raw = ws.cell(r, cols["ts"]).value if "ts" in cols else None
    dim = ws.row_dimensions[r] if r in ws.row_dimensions else None
    return {"row": r, "raw_name": raw, "name": str(raw).strip() if raw is not None else "",
            "ts_raw": ts_raw, "seconds": ts_seconds(ts_raw), "text": text, "fonts": fonts,
            "entries": {role: split_entries(ws.cell(r, cols[role]).value) for role in ROLES if role in cols},
            "height": dim.height if dim is not None else None}


def _join_runs(parts) -> tuple[str, list]:
    """Texts joined with a single space in sheet order, every character keeping its font.

    The joining space takes the font of the text before it, or after it, whichever is not orange,
    so a merge never stretches a highlight across the join. Spaces at the join are trimmed first,
    so the two texts meet at exactly one.
    """
    text, fonts = "", []
    for piece, pfonts in parts:
        if not piece.strip():
            continue
        if text:
            keep = len(text.rstrip())
            text, fonts = text[:keep], fonts[:keep]
            lead = len(piece) - len(piece.lstrip())
            piece, pfonts = piece[lead:], pfonts[lead:]
            before, after = fonts[-1], pfonts[0]
            joint = before if not is_crux_font(before) else (after if not is_crux_font(after) else None)
            text += " "
            fonts.append(joint)
        text += piece
        fonts = fonts + list(pfonts)
    return text, fonts


def merged_quotes(parts) -> list[str]:
    """The key quotes of rows merged into one, each row's quote kept with its own statement: a
    row's quotes up to its statements' count take their places, "(no quote)" where it has none, and
    a quote past its row's statements goes after them all. With no quote anywhere, none."""
    placed, loose = [], []
    for p in parts:
        statements = p["entries"].get("es", [])
        places = ["" if no_quote(q) else q for q in p["entries"].get("kq", [])]
        placed += places[:len(statements)] + [""] * max(0, len(statements) - len(places))
        loose += [q for q in places[len(statements):] if q]
    if not loose and not any(placed):
        return []
    return [q or NO_QUOTE for q in placed] + loose


def _line_unit(ws) -> float:
    """The height of one line on a sheet whose rows carry custom heights: the smallest one set."""
    heights = [d.height for d in ws.row_dimensions.values() if d.height]
    return max(12.0, min(heights)) if heights else 15.0


def _share_height(src: dict, length: int, unit: float) -> float | None:
    """A new row's height, the source row's lines shared out by the characters it takes. None on a
    sheet that sets no heights, so a sheet Excel sizes for itself stays that way."""
    if src["height"] is None:
        return None
    lines = max(1, round(src["height"] / unit))
    return float(max(1, math.ceil(lines * length / max(1, len(src["text"])))) * unit)


def _sum_heights(*heights) -> float | None:
    """A merged row's height: the rows' heights added, and only when every one of them had one."""
    if any(h is None for h in heights):
        return None
    return float(sum(heights))


def _estimator(ws, cols: dict[str, int], src: dict):
    """The timecode of a cut inside a turn, from where the cut falls in it.

    The seconds from this turn's timecode to the next turn's, whoever speaks it, are shared out by
    character offset and rounded to the second, never before this turn and never past the next.
    The last turn of a sheet has no next one, so it is taken to run 0.4 seconds a word.
    """
    t0 = src["seconds"]
    if t0 is None:
        return lambda offset: None
    t1 = None
    if src["row"] + 1 <= ws.max_row and "ts" in cols:
        t1 = ts_seconds(ws.cell(src["row"] + 1, cols["ts"]).value)
    if t1 is None or t1 < t0:
        t1 = t0 + math.ceil(SECONDS_PER_WORD * len(src["text"].split()))
    size = max(1, len(src["text"]))
    return lambda offset: min(t1, max(t0, t0 + round((t1 - t0) * offset / size)))


def _plan_assign(ws, cols: dict[str, int], row: int, to: str, start=None, end=None) -> dict:
    """What an assignment does to the sheet, worked out before anything is written.

    The answer names the block of rows it touches (`first`, how many rows it held before and how
    many after), the one insert or delete that moves the rows below it (`shift`), and every row
    of the block as it will be written. Nothing here writes.
    """
    row = int(row)
    if row < 2:
        raise WorkbookError(i18n.t("server.header_row_never_assigned"))
    if row > ws.max_row or _blank(ws, cols, row):
        raise WorkbookError(i18n.t("server.passage_row"))
    wanted = str(to or "").strip()
    if not wanted:
        raise WorkbookError(i18n.t("server.say_who_words_go"))
    # a name already on the sheet is taken as it is spelled there, whatever the case typed
    to = next((s for s in sheet_speakers(ws, cols) if s.lower() == wanted.lower()), wanted)
    src = _facts(ws, cols, row)
    if _norm(src["name"]) == _norm(to):
        raise WorkbookError(i18n.t("server.passage_already_s", name=src['name']))
    text, fonts = src["text"], src["fonts"]
    if not text.strip():
        raise WorkbookError(i18n.t("server.passage_words_assign"))
    whole = start is None and end is None
    if not whole:
        if start is None or end is None:
            raise WorkbookError(i18n.t("server.selection_needs_start_end"))
        start, end = snap_words(text, int(start), int(end))
        # a selection over every word of the turn is the whole turn
        whole = not text[:start].strip() and not text[end:].strip()
    prev = _facts(ws, cols, row - 1) if row - 1 >= 2 and not _blank(ws, cols, row - 1) else None
    nxt = _facts(ws, cols, row + 1) if row + 1 <= ws.max_row and not _blank(ws, cols, row + 1) else None
    joins_prev = prev is not None and _norm(prev["name"]) == _norm(to)
    joins_next = nxt is not None and _norm(nxt["name"]) == _norm(to)
    est = _estimator(ws, cols, src)
    unit = _line_unit(ws)
    plan = {"sheet": ws.title, "row": row, "from": src["name"], "to": to, "whole": whole,
            "start": None if whole else start, "end": None if whole else end,
            "template": src["ts_raw"] if src["ts_raw"] is not None else (nxt["ts_raw"] if nxt else None),
            "src": src, "prev": prev, "next": nxt}

    if whole:
        parts = ([prev] if joins_prev else []) + [src] + ([nxt] if joins_next else [])
        spec: dict = {"row": parts[0]["row"]}
        if not joins_prev:
            spec["name"] = to
        if len(parts) > 1:
            spec["value"] = _join_runs([(p["text"], p["fonts"]) for p in parts])
            spec["entries"] = {role: [e for p in parts for e in p["entries"].get(role, [])]
                               for role in ROLES if role in cols}
            if "kq" in spec["entries"]:
                spec["entries"]["kq"] = merged_quotes(parts)
            spec["height"] = _sum_heights(*(p["height"] for p in parts))
        if joins_prev:
            shift = {"at": row, "count": 2 if joins_next else 1, "inserted": False, "into": row - 1}
        elif joins_next:
            shift = {"at": row + 1, "count": 1, "inserted": False, "into": row}
        else:
            shift = None
        plan.update(kind="merge" if len(parts) > 1 else "assign", rows=[spec], shift=shift,
                    block={"first": parts[0]["row"], "before": len(parts), "after": 1},
                    merges=[p for p in parts if p is not src], holder=parts[0]["row"])
        return plan

    # the cut falls at the snapped edges, and the spaces there are trimmed, never invented
    pre_end = start
    while pre_end > 0 and text[pre_end - 1].isspace():
        pre_end -= 1
    post_start = end
    while post_start < len(text) and text[post_start].isspace():
        post_start += 1
    pre = (text[:pre_end], fonts[:pre_end])
    mid = (text[start:end], fonts[start:end])
    post = (text[post_start:], fonts[post_start:])
    has_pre, has_post = bool(pre[0].strip()), bool(post[0].strip())

    if has_pre and has_post:
        # three rows: the original speaker either side, the words between them
        rows = [{"row": row, "value": pre},
                {"row": row + 1, "style_from": row, "name": to, "ts": est(start), "value": mid,
                 "height": _share_height(src, len(mid[0]), unit)},
                {"row": row + 2, "style_from": row, "name": src["raw_name"], "ts": est(post_start),
                 "value": post, "height": _share_height(src, len(post[0]), unit)}]
        plan.update(kind="assign", rows=rows, merges=[], holder=row,
                    shift={"at": row + 1, "count": 2, "inserted": True, "into": None},
                    block={"first": row, "before": 1, "after": 3})
    elif has_pre:
        # the words end the turn: they stand after it, or open the next turn when that is theirs
        if joins_next:
            rows = [{"row": row, "value": pre},
                    {"row": row + 1, "ts": est(start), "value": _join_runs([mid, (nxt["text"], nxt["fonts"])]),
                     "height": _sum_heights(nxt["height"], _share_height(src, len(mid[0]), unit))}]
            plan.update(kind="merge", rows=rows, merges=[nxt], holder=row, shift=None,
                        block={"first": row, "before": 2, "after": 2})
        else:
            rows = [{"row": row, "value": pre},
                    {"row": row + 1, "style_from": row, "name": to, "ts": est(start), "value": mid,
                     "height": _share_height(src, len(mid[0]), unit)}]
            plan.update(kind="assign", rows=rows, merges=[], holder=row,
                        shift={"at": row + 1, "count": 1, "inserted": True, "into": None},
                        block={"first": row, "before": 1, "after": 2})
    else:
        # the words start the turn: they stand before it, keeping its timecode, or close the turn
        # before when that is theirs. The rest keeps the speaker, the annotations and the flag.
        if joins_prev:
            rows = [{"row": row - 1, "value": _join_runs([(prev["text"], prev["fonts"]), mid]),
                     "height": _sum_heights(prev["height"], _share_height(src, len(mid[0]), unit))},
                    {"row": row, "ts": est(post_start), "value": post}]
            plan.update(kind="merge", rows=rows, merges=[prev], holder=row, shift=None,
                        block={"first": row - 1, "before": 2, "after": 2})
        else:
            rows = [{"row": row, "style_from": row + 1, "name": to, "ts": src["seconds"], "value": mid,
                     "height": _share_height(src, len(mid[0]), unit)},
                    {"row": row + 1, "ts": est(post_start), "value": post}]
            plan.update(kind="assign", rows=rows, merges=[], holder=row + 1,
                        shift={"at": row, "count": 1, "inserted": True, "into": None},
                        block={"first": row, "before": 1, "after": 2})
    return plan


def _copy_row_style(ws, src_row: int, dst_row: int) -> None:
    """Every cell of a new row takes the style of the cell above or below it that it was cut from,
    the way create_from_source styles the rows it writes. The fill is the one thing never copied."""
    for c in range(1, ws.max_column + 1):
        s, d = ws.cell(src_row, c), ws.cell(dst_row, c)
        if not s.has_style:
            continue
        d.font = copy.copy(s.font)
        d.alignment = copy.copy(s.alignment)
        d.border = copy.copy(s.border)
        d.protection = copy.copy(s.protection)
        d.number_format = s.number_format


def _apply_plan(ws, cols: dict[str, int], plan: dict) -> None:
    shift = plan["shift"]
    if shift:
        if shift["inserted"]:
            ws.insert_rows(shift["at"], shift["count"])
        else:
            ws.delete_rows(shift["at"], shift["count"])
        _shift_row_heights(ws, shift["at"], shift["count"], inserted=shift["inserted"])
    for spec in plan["rows"]:
        r = spec["row"]
        if spec.get("style_from"):
            _copy_row_style(ws, spec["style_from"], r)
        if spec.get("name") is not None:
            ws.cell(r, cols["name"]).value = spec["name"]
        if spec.get("ts") is not None and "ts" in cols:
            _write_timecode(ws, cols, r, spec["ts"], plan["template"])
        if spec.get("value") is not None:
            ws.cell(r, cols["transcript"]).value = _rebuild(*spec["value"])
        for role, entries in (spec.get("entries") or {}).items():
            cell = ws.cell(r, cols[role])
            # a cell whose entries come out the same is left exactly as it was, spacing and all
            if split_entries(cell.value) != entries:
                cell.value = join_entries(entries)
        if spec.get("height") is not None:
            ws.row_dimensions[r].height = spec["height"]


def _block_texts(ws, cols: dict[str, int], first: int, count: int) -> list[str]:
    return [plain_text(ws.cell(r, cols["transcript"]).value) for r in range(first, first + count)]


def assign_preview(path: Path, sheet: str, row: int, to: str, start=None, end=None, form: str | None = None) -> dict:
    """What an assignment would merge and carry, without touching anything. The confirm card for a
    whole turn is drawn from this, its times as `form` says, by default as the project's timecodes say."""
    path = Path(path)
    form = form or timecodes_for(path)
    wb = openpyxl.load_workbook(checked(path), rich_text=True)
    try:
        ws, cols = _transcript_sheet(wb, sheet, path)
        plan = _plan_assign(ws, cols, row, to, start, end)
    finally:
        wb.close()
    first, before = plan["block"]["first"], plan["block"]["before"]
    parts = [p for p in (plan["prev"], plan["src"], plan["next"]) if p and first <= p["row"] < first + before]
    counts = {role: sum(len([e for e in p["entries"].get(role, []) if not (role == "kq" and no_quote(e))])
                        for p in parts) for role in ROLES}
    return {"sheet": sheet, "row": plan["row"], "kind": plan["kind"], "whole": plan["whole"],
            "from": plan["from"], "to": plan["to"], "time": timecode(plan["src"]["seconds"], form),
            "merges": [{"row": p["row"], "name": p["name"], "time": timecode(p["seconds"], form)} for p in plan["merges"]],
            "rows": [p["row"] for p in parts], "counts": counts, "block": plan["block"]}


def assign_rows(path: Path, sheet: str, row: int, to: str, start=None, end=None) -> dict:
    """Assign the words `[start, end)` of one turn, or the whole turn, to the speaker `to`.

    The selection is widened to whole words. A cut inside a turn makes a row of the new speaker,
    with the original speaker's rows either side where there are words either side, and the new
    row takes a timecode estimated from where the cut falls. The statements, key quotes, notes and
    flag stay with the first row that keeps the original speaker. A row landing beside a turn of the
    same speaker merges with it: the texts join with one space in sheet order, every run and every
    annotation is kept, and the first row's timecode stands.

    Rows are inserted or deleted in place. The header row is never touched, widths, freeze panes
    and zoom are kept, custom row heights move with their rows, and no cell gains a fill. The
    workbook is copied into `_Archive` before a row moves, and that copy is what `restore_rows`
    puts the block back from.
    """
    path = Path(path)
    guard_lock(path)
    wb = openpyxl.load_workbook(checked(path), rich_text=True)
    try:
        ws, cols = _transcript_sheet(wb, sheet, path)
        plan = _plan_assign(ws, cols, row, to, start, end)
        block = plan["block"]
        before_texts = _block_texts(ws, cols, block["first"], block["before"])
        backup = archive_copy(path, "pre-assign")
        _adopt_before_rows(wb, path, backup)
        _apply_plan(ws, cols, plan)
        after_texts = _block_texts(ws, cols, block["first"], block["after"])
        shift_references(wb, path, sheet, block["first"], block["before"], block["after"])
        _atomic_save(wb, path)
    finally:
        wb.close()
    return {"sheet": sheet, "row": plan["row"], "kind": plan["kind"], "whole": plan["whole"],
            "start": plan["start"], "end": plan["end"], "from": plan["from"], "to": plan["to"],
            "block": dict(block, sheet=sheet), "shift": plan["shift"], "holder": plan["holder"],
            "merged": len(plan["merges"]), "before": before_texts, "after": after_texts,
            "backup": backup}


def _copy_cell(src, dst) -> None:
    """A cell put back from another workbook: its value, its rich text run for run, its style."""
    value = src.value
    dst.value = copy.deepcopy(value) if isinstance(value, CellRichText) else value
    if not src.has_style:
        dst._style = StyleArray()
        return
    dst.font = copy.copy(src.font)
    dst.fill = copy.copy(src.fill)
    dst.border = copy.copy(src.border)
    dst.alignment = copy.copy(src.alignment)
    dst.protection = copy.copy(src.protection)
    dst.number_format = src.number_format


def restore_rows(path: Path, sheet: str, first: int, before: int, after: int, backup: Path,
                 target: int, expect: list[str] | None = None) -> dict:
    """Undo an assignment: the rows it made go, and the rows it replaced come back from its backup.

    `first`, `before` and `after` are the block the assignment answered with. The rows
    `[first, first + after)` are replaced by rows `[first, first + before)` of the backup, cell for
    cell, value, rich text and style, and their heights with them. Anything written into the
    block since the assignment, a statement, a key quote or a note that the backup does not hold,
    is appended to row `target`, the turn the assignment was made on, so nothing is dropped.

    `expect` is the text of the block as the assignment left it. A block that reads differently
    now has been changed some other way, and it is refused rather than overwritten.
    """
    path, backup = Path(path), Path(backup)
    guard_lock(path)
    first, before, after, target = int(first), int(before), int(after), int(target)
    if first < 2:
        raise WorkbookError(i18n.t("server.header_row_never_restored_over"))
    if not backup.exists():
        raise WorkbookError(i18n.t("server.backup_undo_needs_gone_from", name=backup.name))
    if backup.resolve().parent != (case_folder(path) / "_Archive").resolve():
        raise WorkbookError(i18n.t("server.backup_does_belong_participant"))
    wb = openpyxl.load_workbook(checked(path), rich_text=True)
    bk = openpyxl.load_workbook(backup, rich_text=True)
    try:
        ws, cols = _transcript_sheet(wb, sheet, path)
        if sheet not in bk.sheetnames:
            raise WorkbookError(i18n.t("server.backup_sheet_called", sheet=sheet))
        bws = bk[sheet]
        if expect is not None and _block_texts(ws, cols, first, after) != list(expect):
            raise WorkbookError(i18n.t("server.those_rows_have_changed_since"))
        # what the block holds now that the backup does not: written since, and kept
        was = {role: [e for r in range(first, first + before) for e in split_entries(bws.cell(r, cols[role]).value)]
               for role in ROLES if role in cols}
        extras: dict[str, list[str]] = {role: [] for role in was}
        for r in range(first, first + after):
            for role in was:
                for entry in split_entries(ws.cell(r, cols[role]).value):
                    if entry in was[role]:
                        was[role].remove(entry)
                    elif not (role == "kq" and no_quote(entry)):
                        # "(no quote)" holds a place the merge gave it, and is never a quote written since
                        extras[role].append(entry)
        if es_index(wb):
            write_es_index(wb, indexed_statements(wb, path))
            _adopt_before_rows(bk, path, backup)
        if after > before:
            ws.delete_rows(first + before, after - before)
            _shift_row_heights(ws, first + before, after - before)
        elif before > after:
            ws.insert_rows(first + after, before - after)
            _shift_row_heights(ws, first + after, before - after, inserted=True)
        width = max(ws.max_column, bws.max_column)
        for r in range(first, first + before):
            for c in range(1, width + 1):
                _copy_cell(bws.cell(r, c), ws.cell(r, c))
            height = bws.row_dimensions[r].height if r in bws.row_dimensions else None
            if height is not None:
                ws.row_dimensions[r].height = height
            elif r in ws.row_dimensions:
                ws.row_dimensions[r].height = None
        appended = 0
        for role, lines in extras.items():
            if lines:
                cell = ws.cell(target, cols[role])
                cell.value = join_entries(split_entries(cell.value) + lines)
                appended += len(lines)
        shift_references(wb, path, sheet, first, after, before, bk)
        _atomic_save(wb, path)
        texts = _block_texts(ws, cols, first, before)
    finally:
        wb.close()
        bk.close()
    return {"sheet": sheet, "first": first, "before": before, "after": after, "restored": before,
            "appended": appended, "texts": texts, "target": target}


def case_folder(path: Path) -> Path:
    """The case folder a workbook belongs to: its own folder, or the parent of a Source folder."""
    path = Path(path)
    return path.parent.parent if path.parent.name == "Source" else path.parent


def case_lock(workbook: Path) -> Path:
    """The lock of a case's files, in its `Working/` folder beside the progress file, for its
    workbook and for a raw source in its `Source/` alike (the family codebase's fourth build, 22 October
    2026, from locks.py, whose lock it is, the case's folder being Idiograph's)."""
    return case_folder(Path(workbook)) / "Working" / locks.NAME


# Working together's one writer (wtowners, 8 November 2026): set by team_sync when the routes load, a call that
# refuses a write to a participant this install does not own, before the case's lock is taken
WRITE_GUARD = None
# a block that writes a participant's boards and nothing else (ownboards, 9 November 2026): a reviewer's own boards of
# a participant someone else works on are kept apart in his copy (themes.OWN_FILE), so the block passes the case's
# lock, and a save of the workbook or the progress file inside it is still refused (`boards_pass_check`)
BOARDS_ONLY: contextvars.ContextVar = contextvars.ContextVar("idiograph_boards_only", default=False)


def boards_pass_check(path: Path) -> None:
    """Inside a boards-only block, the one writer's refusal for a write of anything but the boards."""
    if WRITE_GUARD is not None and BOARDS_ONLY.get():
        WRITE_GUARD(Path(path))


@contextlib.contextmanager
def _boards_block(held):
    token = BOARDS_ONLY.set(True)
    try:
        with held:
            yield
    finally:
        BOARDS_ONLY.reset(token)


def case_held(workbook: Path, wait: float | None = None, export: bool = False, boards: bool = False):
    """The lock of a case's files, held for the block (`locks.held`): the one place every write to a participant's
    files passes, the app's and the command line's, so `WRITE_GUARD` refuses here a write to a participant another
    member of the team works on. An export, which reads the participant and writes a file of its own beside, passes
    `export` and is not refused. A board op passes `boards`: the boards' own writer (`themes.write`) then keeps a
    reviewer's own boards apart and refuses a change to the owner's, and the block is `BOARDS_ONLY`."""
    if WRITE_GUARD is not None and not export and not boards and not BOARDS_ONLY.get():
        WRITE_GUARD(Path(workbook))
    # never a write where the case's own workbook is missing and another stands in its place (wbguard)
    guard_place(Path(workbook))
    held = locks.held(case_lock(workbook), wait)
    return _boards_block(held) if boards else held


def suggested_output(source: Path) -> Path:
    """`P<n> <Pseudonym> - EN & ES.xlsx` in the case folder, read off the folder name."""
    folder = case_folder(source)
    m = re.match(r"(P\d+)\s*-\s*([^-]+)", folder.name)
    if m:
        stem = f"{m.group(1)} {m.group(2).strip().split('-')[0].strip()}"
    else:
        stem = re.sub(r"\s*v\d+\s*$", "", Path(source).stem).replace(" - ", " ")
    return folder / f"{stem} - EN & ES.xlsx"


def __getattr__(name: str) -> str:
    """The refusals other modules and the checks name as this module's, each read in the run's language when
    asked for (the text layer, 28 October 2026)."""
    said = {
        "STALE_LINE": lambda: i18n.t("server.passage_changed_since_page_loaded"),
        "EMPTY_FIND": lambda: i18n.t("server.type_words_find_first"),
        "FIND_MOVED": lambda: i18n.t("server.occurrence_longer_where_nothing_written"),
        "REPLACE_MOVED": lambda: i18n.t("server.passage_replace_changed_reads_differently"),
        "NOT_INTERVIEWER": lambda: i18n.t("server.interviewer_notes_belong_interviewer_s"),
        "EMPTY_STATEMENT": lambda: i18n.t("server.statement_cannot_left_empty_esc"),
        "NO_STATEMENT": lambda: i18n.t("server.statement_longer_workbook_nothing_written"),
        "STATEMENT_MOVED": lambda: i18n.t("server.statement_reads_differently_workbook_now"),
    }
    if name in said:
        return said[name]()
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
