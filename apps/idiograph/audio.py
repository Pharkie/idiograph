#!/usr/bin/env python3
"""Finding and serving the recording a sheet was transcribed from.

Source recordings sit at `<case>/Source/<Sheet>/Source/*.m4a`, where `<Sheet>` is the sheet name
(`Initial`, `2d`). A folder can hold the mixed recording and the per-speaker tracks beside it, so
the choice is made in order: the file whose stem is exactly `P<n>-<Sheet>`, then the largest `.m4a`
whose name does not carry `-track-`, then nothing.

Chromium cannot seek a file the server hands over in one piece, so the server answers a Range
request with 206 and a Content-Range. `parse_range` is the whole of that arithmetic and is tested
on its own.
"""
from __future__ import annotations

import contextlib
import hashlib
import json
import os
import re
from pathlib import Path

CONTENT_TYPES = {".m4a": "audio/mp4", ".mp3": "audio/mpeg", ".wav": "audio/wav", ".m4b": "audio/mp4"}
CHUNK = 256 * 1024


def case_tag(workbook: Path) -> str:
    """The `P<n>` a recording is named with, read off the workbook or its case folder."""
    for name in (Path(workbook).stem, Path(workbook).parent.name):
        m = re.match(r"\s*(P\d+)", name)
        if m:
            return m.group(1)
    return ""


def source_folder(workbook: Path, sheet: str) -> Path:
    workbook = Path(workbook)
    case = workbook.parent.parent if workbook.parent.name == "Source" else workbook.parent
    return case / "Source" / str(sheet) / "Source"


def _recordings(folder: Path) -> list[tuple[str, int]]:
    """The recordings in a sheet's folder as (name, size), in name order."""
    found = []
    for p in sorted(Path(folder).iterdir()):
        if p.suffix.lower() in CONTENT_TYPES and not p.name.startswith("."):
            try:
                # a file iCloud takes away between the listing and the look is not one
                if p.is_file():
                    found.append((p.name, p.stat().st_size))
            except OSError:
                continue
    return found


def _pick(files: list[tuple[str, int]], sheet: str, tag: str = "") -> str | None:
    """The name `choose` gives among `files`, (name, size) pairs in name order."""
    if not files:
        return None
    if tag:
        exact = [n for n, _ in files if Path(n).stem == f"{tag}-{sheet}"]
        if exact:
            return exact[0]
    mixed = [(n, size) for n, size in files if "-track-" not in n]
    if not mixed:
        return None
    return max(mixed, key=lambda f: (f[1], f[0]))[0]


def choose(folder: Path, sheet: str, tag: str = "") -> Path | None:
    """The recording for one sheet, by the rule in the module docstring."""
    folder = Path(folder)
    if not folder.is_dir():
        return None
    name = _pick(_recordings(folder), sheet, tag)
    return folder / name if name else None


def would_choose(folder: Path, sheet: str, tag: str, put: str, size: int, take_away: str | None = None) -> str | None:
    """The name `choose` would give once a copy called `put` of `size` bytes is in the folder and the file called
    `take_away` is out of it (an attach's dry run says whether the copy would be the recording the player finds)."""
    folder = Path(folder)
    files = _recordings(folder) if folder.is_dir() else []
    files = [f for f in files if f[0] not in (put, take_away)] + [(put, size)]
    return _pick(sorted(files), sheet, tag)


def for_sheet(workbook: Path, sheet: str) -> Path | None:
    return choose(source_folder(workbook, sheet), sheet, case_tag(workbook))


# The recording may be a slightly different version from the one the times were taken on (Adam,
# 20 October: "a plus or minus offset"), so a sheet's recording can carry an offset in seconds, which
# playback adds to every time code. It is kept beside the recording, `offset.json` in the sheet's
# Source folder, `{"offset": -1.5}`, a plain file any tool can read, so it stays with the case.
OFFSET_FILE = "offset.json"
OFFSET_MOST = 24 * 3600


def offset_value(value) -> float | None:
    """An offset as a call gives it, a number of seconds, plus or minus, with a full stop or a comma,
    rounded to a hundredth, or None for anything else or more than a day either way."""
    if isinstance(value, bool):
        return None
    try:
        seconds = float(str(value).strip().replace(",", ".").replace("+", "", 1)) if not isinstance(value, (int, float)) else float(value)
    except (TypeError, ValueError):
        return None
    if seconds != seconds or abs(seconds) > OFFSET_MOST:
        return None
    return round(seconds, 2) + 0.0


def offset_in(folder: Path) -> float:
    """The offset a sheet's recording folder holds, 0 when it holds none or one that cannot be read."""
    try:
        held = json.loads((Path(folder) / OFFSET_FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return 0.0
    seconds = offset_value(held.get("offset")) if isinstance(held, dict) else None
    return seconds or 0.0


def offset_for(workbook: Path, sheet: str) -> float:
    return offset_in(source_folder(workbook, sheet))


# `os.replace` puts a file over a read-only one on Mac and Linux, which asks only the folder, and never on Windows
REPLACE_NEEDS_WRITABLE_TARGET = os.name == "nt"


def offset_replaceable(folder: Path) -> bool:
    """Whether `write_offset` may put the offset over the offset file in `folder` as it stands: False only where the
    platform refuses to replace a read-only file (Windows) and the one there has the read-only attribute. The attach's
    dry run and `write_offset` both ask this. It does not predict all write failures (for example, Windows ACLs)."""
    target = Path(folder) / OFFSET_FILE
    return not (REPLACE_NEEDS_WRITABLE_TARGET and target.exists() and not os.access(target, os.W_OK))


def write_offset(folder: Path, seconds: float) -> Path:
    """The offset written beside a sheet's recording, through a temporary file (`put_offset_bytes`)."""
    return put_offset_bytes(folder, (json.dumps({"offset": seconds}) + "\n").encode("utf-8"))


def put_offset_bytes(folder: Path, data: bytes) -> Path:
    """`data` made the offset file in `folder`: written whole into a temporary file beside it, then put in its place,
    so a write that fails, at any point, leaves the file that was there whole and no temporary file behind. Refused
    where `offset_replaceable` says the platform will not put it over the one there. Every writer of the offset file
    but the offset card's Undo (`locks.write_over`, which keeps the old bytes the same way) goes through this."""
    folder = Path(folder)
    target = folder / OFFSET_FILE
    if not offset_replaceable(folder):
        raise PermissionError(13, "Permission denied", str(target))
    import locks  # the recording helpers also serve the builds, without the app's modules
    tmp = locks.new_tmp(target)
    try:
        tmp.write_bytes(data)
        locks.replace(tmp, target)
    except BaseException:
        # a file that cannot be put over (read-only on Windows), a full disk or a stop part way leaves no temporary file
        with contextlib.suppress(OSError):
            tmp.unlink(missing_ok=True)
        raise
    return target


def offset_said(seconds: float) -> str:
    """An offset as the screens and the agents' answers say it, "+1.5 seconds", "-2 seconds", "none"."""
    if not seconds:
        return "none"
    text = f"{abs(seconds):.2f}".rstrip("0").rstrip(".")
    return f"{'+' if seconds > 0 else '-'}{text} second{'' if abs(seconds) == 1 else 's'}"


def content_type(path: Path) -> str:
    return CONTENT_TYPES.get(Path(path).suffix.lower(), "application/octet-stream")


# The demo's recordings (recvoices, 12 November 2026): Juno's, Mabel's and Rowan's interviews, each committed in
# packaging/recording under the participant's name, the sheet and the first 16 hex of the hash of the transcript
# CSV it was made from, its line endings taken as committed whatever a checkout made them. A recording is taken only
# for the transcript it was made from, since another's timecodes would land on the wrong words. The one rule every
# caller names a committed recording by: make_demo, the server and the three builds. The standard library alone, so
# a build script reads it on any Python.

def transcript_sum(transcript: Path) -> str:
    """The hash of a demo transcript CSV, its line endings as committed."""
    return hashlib.sha256(Path(transcript).read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def demo_recording_name(name: str, sheet: str, transcript: Path) -> str:
    """The committed name of a demo participant's recording, `Juno-Initial-<16 hex>.m4a`."""
    return f"{name}-{sheet}-{transcript_sum(transcript)[:16]}.m4a"


def parse_range(header: str | None, size: int) -> tuple[int, int] | None:
    """`bytes=0-99`, `bytes=100-` and `bytes=-100` as an inclusive [start, end].

    None for a missing, malformed or unsatisfiable header, which the caller answers with the whole
    file, because a player that asked badly still plays from the start.
    """
    if not header or size <= 0:
        return None
    m = re.fullmatch(r"\s*bytes\s*=\s*(\d*)\s*-\s*(\d*)\s*", str(header))
    if not m:
        return None
    first, last = m.group(1), m.group(2)
    if not first and not last:
        return None
    if not first:                                  # the final N bytes
        length = int(last)
        if length <= 0:
            return None
        return max(0, size - length), size - 1
    start = int(first)
    if start >= size:
        return None
    end = int(last) if last else size - 1
    end = min(end, size - 1)
    if end < start:
        return None
    return start, end


def read_span(path: Path, start: int, end: int):
    """Yield the bytes of [start, end] in chunks, so a long recording never lands in memory."""
    remaining = end - start + 1
    with open(path, "rb") as fh:
        fh.seek(start)
        while remaining > 0:
            block = fh.read(min(CHUNK, remaining))
            if not block:
                return
            remaining -= len(block)
            yield block
