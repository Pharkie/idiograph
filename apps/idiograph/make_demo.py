#!/usr/bin/env python3
"""Build the bundled demo: a finished IPA project of three invented cases on sharing a home with a dog.

Nobody real is in it, so the whole interface can be screen-recorded without a participant's words
ever reaching the screen. It is a worked example as a project looks once it is done (Adam, 24
October): every participant's turns decided, with experiential statements, exploratory notes, key
quotes and highlights, their rounds closed and Statements complete, a PETs board with PETs,
sub-PETs, descriptions, notes and picked quotes marked complete, and a GETs board across the three
with descriptions and the GET table's quotes ticked, marked complete. The PET tables and the GET
table are the app's own, made from those boards. Each of the three has a recording (recvoices, 12 November
2026), Rowan's and Mabel's interviews shorter than Juno's. It lives beside the app rather than under the case root:

    demo/source/Juno - interview.csv          Juno's transcript, committed, Rowan's and Mabel's beside it
    demo/source/Juno - annotations.json       her statements, notes, quotes and her PET board, theirs beside it
    demo/source/GETs.json                     the GETs board across the three
    demo/Juno/Juno - EN & ES.xlsx             the annotated workbook, built from those two
    demo/Juno/Working/...progress.json        the sidecar, and the case's board beside it
    demo/Juno/Source/Initial/Source/          the recording, copied in from packaging/recording and gitignored
    demo/idiograph-gets.json                  the GETs file, gitignored, put back from pristine
    demo/pristine/                            the copy Reset demo restores from, the GETs file with it
    demo/recordings.json                      the recordings' manifest, their sizes and sha256s, for the download
    packaging/recording/                      the three recordings, committed, and their licence

    .venv/bin/python apps/idiograph/make_demo.py
    .venv/bin/python apps/idiograph/make_demo.py --written --force

The thematic analysis demo (demos, 3 November 2026, Adam that evening) is the same three participants coded
in a thematic analysis project, `demo/ta/`, from the same interview CSVs: each passage's extracts with their codes
and notes in `demo/ta/source/<name> - coding.json`, the code list and the Themes board in `demo/ta/source/Themes.json`,
built through the same functions (`ship_ta`) into `demo/ta/pristine/` and the live cases beside it, the code list
and the Themes board's file at `demo/ta/`. `--written` builds both demos, `--ta` the thematic analysis one alone.
The longitudinal demo (lipabuild, 13 November 2026), `demo/lipa/`, is built by `make_demo_lipa.py`, which says how,
`--lipa` alone and after the other two in a plain run, and the reflexive thematic analysis demo (rtabuild, 17 November
2026), `demo/rta/`, by `make_demo_rta.py`, `--rta` alone and last in a plain run.

`--audio-only` puts each participant's committed recording in place in the demo and builds nothing, which is
what the server does for a participant opened with none. `--manifest` writes `demo/recordings.json` again from the
committed recordings. A plain run, `--written` or `--workbook-only`, builds the three cases and the GETs, then the
thematic analysis demo. `--force` replaces workbooks that are already there.

The recordings are Google Gemini's voices, one clip per turn, made by `packaging/recording/voice_demo.py` into a
folder of clips outside the repo, which then calls `build_recording` here: the clips measured, the timecodes in
the CSV written from the cumulative lengths plus half a second of gap, so clicking a timecode in the app lands on
the words of that turn, the clips joined into the recording committed for the CSV as then written, at about 24 kbps
in HE-AAC (recdemand, 13 November 2026), and the manifest written again. Nothing here speaks. The installers carry
no recording: the app downloads a demo's the first time one is played, from the release the manifest names
(`demo_recordings`).

Everything goes through the functions the app itself calls, with the clock held at the times the
annotations files give, every part of each workbook's zip dated the same and the files the GETs read
dated alike while it reads them, so the same sources build the same files byte for byte.
"""
from __future__ import annotations

import argparse
import contextlib
import functools
import csv
import datetime as dt
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import wave
import zipfile
from pathlib import Path

# the family's folders on the path first (boot.py), under `python -I` too, the root two folders up
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import boot  # noqa: E402

boot.setup()
HERE = boot.ROOT

import openpyxl

import audio as audio_mod
import demo_recordings as demo_rec
import rounds as rounds_mod
import themes as themes_mod
import workbook as wb_mod

DEMO = boot.resource("demo")
SOURCE_CSV = DEMO / "source" / "Juno - interview.csv"
CASE = DEMO / "Juno"
WORKBOOK = CASE / "Juno - EN & ES.xlsx"
PRISTINE = DEMO / "pristine"
SHEET = "Initial"
PARTICIPANT = "Juno"

# The two cases after Juno's, and the three the demo holds, Juno first. Each case is a folder of its name holding
# `<name> - EN & ES.xlsx`, the name the app gives any annotated workbook, and each has its recording since 12
# November 2026 (recvoices).
WRITTEN = ("Rowan", "Mabel")
CASES = (PARTICIPANT,) + WRITTEN
EN_ES = " - EN & ES.xlsx"
# the rounds the cases' progress files record, the app's default length
ROUND_MINUTES = 10
# what GETs writes at the demo's root, its file and the folder its exports land in, and the GETs
# board's source beside the cases' own
GETS_FILE = "idiograph-gets.json"
GETS_WORKING = "Working"
GETS_SOURCE = "GETs.json"
# the thematic analysis demo's folder inside the demo's, its code list's file at its root, its sources' board
# and its project file
TA_FOLDER = "ta"
CODES_FILE = "idiograph-codes.json"
TA_THEMES = "Themes.json"
PROJECT_FILE = "idiograph-project.json"

# The three recordings, committed in packaging/recording, each named by `audio.demo_recording_name`, with their
# own licence beside them, which the download puts beside each recording so it travels with it, the manifest the
# app downloads them by (recdemand, 13 November 2026), and the half second of silence between one turn's clip and
# the next's
RECORDINGS = HERE / "packaging" / "recording"
AUDIO_LICENCE = demo_rec.LICENCE
MANIFEST = DEMO / demo_rec.MANIFEST
GAP_SECONDS = 0.5
# The encoding (recdemand, 13 November 2026, Adam: about half the 48 kbps of 12 November): HE-AAC, AAC with
# spectral band replication, mono at 24 kbps, which keeps the voices' top octave, 6 to 12 kHz, that plain AAC at
# that rate cuts, in the .m4a every player of the app's already plays. Apple's encoder by afconvert, else ffmpeg's
# AudioToolbox one on a Mac, else ffmpeg's own plain AAC at the same rate, its top octave cut, where neither is
BITRATE = 24000

BRACKET = re.compile(r"\[[^\]]*\]")

class DemoError(Exception):
    """Something the person running this needs to read."""


# ------------------------------------------------------------------ the CSV

def interviewer(project: Path | None = None) -> str:
    """The interviewer's name a demo's project file holds, the IPA demo's when none is named (viewfix, 17 November
    2026, where it was config.json's, "Adam" for none): which speaker is the interviewer is the project's own."""
    path = Path(project) if project is not None else DEMO / PROJECT_FILE
    try:
        name = str(json.loads(path.read_text(encoding="utf-8")).get("interviewer") or "").strip()
    except (ValueError, OSError):
        name = ""
    if not name:
        raise DemoError(f"{path.name} names no interviewer.")
    return name


def check_interviewer(project: Path, csvs: dict[str, Path]) -> str:
    """The interviewer a demo's project file names, once every one of its transcripts, by participant, holds that
    speaker and its participant alone, so the file says what the interviews say; refused in one line otherwise."""
    name = interviewer(project)
    for who, csv_path in csvs.items():
        speakers = {str(r.get("Name") or "").strip() for r in read_turns(csv_path)}
        if speakers != {name, who}:
            raise DemoError(f"{Path(csv_path).name} has the speakers {', '.join(sorted(speakers))}, where "
                            f"{Path(project).name} names {name} as the interviewer.")
    return name


def read_turns(path: Path = SOURCE_CSV) -> list[dict]:
    with Path(path).open(encoding="utf-8-sig", newline="") as fh:
        rows = list(csv.DictReader(fh))
    if not rows:
        raise DemoError(f"{Path(path).name} has no turns in it.")
    missing = {"Name", "Timestamp", "Transcript"} - set(rows[0])
    if missing:
        raise DemoError(f"{Path(path).name} is missing the column {sorted(missing)[0]}.")
    return rows


def write_turns(rows: list[dict], path: Path = SOURCE_CSV) -> None:
    with Path(path).open("w", encoding="utf-8", newline="") as fh:
        out = csv.writer(fh)
        out.writerow(["Name", "Timestamp", "Transcript"])
        for row in rows:
            out.writerow([row["Name"], row["Timestamp"], row["Transcript"]])


def hhmmss(seconds: float) -> str:
    s = int(round(seconds))
    return f"{s // 3600:02d}:{(s % 3600) // 60:02d}:{s % 60:02d}"


def as_time(value: str) -> dt.time:
    parts = [int(p) for p in str(value).strip().split(":")]
    while len(parts) < 3:
        parts.insert(0, 0)
    return dt.time(parts[0], parts[1], parts[2])


def spoken(text: str) -> str:
    """What the voice says: the turn without any transcriber's marks in square brackets."""
    return BRACKET.sub(" ", str(text)).replace("[[", " ").strip()


# ------------------------------------------------------------- the recordings

def have(tool: str) -> bool:
    return shutil.which(tool) is not None


def recording(name: str = PARTICIPANT, demo: Path | None = None) -> Path:
    """Where a participant's recording sits in the demo, `<name>/Source/Initial/Source/<name>-Initial.m4a`,
    where the player finds it."""
    return (Path(demo) if demo is not None else DEMO) / name / "Source" / SHEET / "Source" / f"{name}-{SHEET}.m4a"


def committed(name: str = PARTICIPANT, demo: Path | None = None, folder: Path | None = None) -> Path:
    """The participant's recording as committed for their transcript as it stands, in `folder`, packaging/recording
    unless a caller gives another, whether or not it is there."""
    return Path(folder or RECORDINGS) / audio_mod.demo_recording_name(name, SHEET, written_sources(name, demo)[0])


def place_recording(name: str = PARTICIPANT, demo: Path | None = None, folder: Path | None = None,
                    licence: bool = False) -> Path | None:
    """A participant's committed recording copied into its place in `demo`, through a file of its own so a player
    never reads half of one, and the recordings' licence beside it when `licence` asks, as a build stages them.
    Answers the recording in place, or None with nothing copied when none was made from the transcript as it
    stands, an edited turn's timecodes no longer matching the voices."""
    source = committed(name, demo, folder)
    if not source.is_file():
        return None
    target = recording(name, demo)
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_name(f".{target.stem}.copying{target.suffix}")
    shutil.copyfile(source, tmp)
    os.replace(tmp, target)
    if licence:
        shutil.copyfile(source.parent / AUDIO_LICENCE, target.parent / AUDIO_LICENCE)
    return target


def clip_seconds(path: Path) -> float:
    """The length of a clip. `afinfo` when it is there, the WAV header itself when it is not."""
    if have("afinfo"):
        out = subprocess.run(["afinfo", str(path)], capture_output=True, text=True, encoding="utf-8",
                             errors="replace").stdout
        m = re.search(r"estimated duration:\s*([\d.]+)", out)
        if m:
            return float(m.group(1))
    if have("ffprobe"):
        out = subprocess.run(["ffprobe", "-v", "quiet", "-show_entries", "format=duration",
                              "-of", "csv=p=0", str(path)], capture_output=True, text=True, encoding="utf-8",
                             errors="replace").stdout
        try:
            return float(out.strip())
        except ValueError:
            pass
    with wave.open(str(path), "rb") as fh:
        return fh.getnframes() / float(fh.getframerate())


def join_clips(clips: list[Path], gap: float, out: Path) -> None:
    """Every clip in order with a half-second of silence between them, into one WAV."""
    with wave.open(str(clips[0]), "rb") as first:
        params = first.getparams()
    silence = b"\x00" * int(params.sampwidth * params.nchannels * params.framerate * gap)
    with wave.open(str(out), "wb") as dest:
        dest.setparams(params)
        for i, clip in enumerate(clips):
            if i:
                dest.writeframes(silence)
            with wave.open(str(clip), "rb") as src:
                dest.writeframes(src.readframes(src.getnframes()))


def to_m4a(source: Path, out: Path) -> None:
    """A WAV encoded as the demo's recordings are, BITRATE in HE-AAC (see BITRATE), into `out`."""
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_name(f".{out.stem}.building{out.suffix}")
    tmp.unlink(missing_ok=True)
    rate = f"{BITRATE // 1000}k"
    tries = []
    if have("afconvert"):
        tries.append(["afconvert", "-f", "m4af", "-d", "aach", "-b", str(BITRATE), str(source), str(tmp)])
    if have("ffmpeg"):
        tries.append(["ffmpeg", "-v", "quiet", "-y", "-i", str(source), "-c:a", "aac_at", "-profile:a", "aac_he",
                      "-b:a", rate, "-f", "ipod", str(tmp)])
        tries.append(["ffmpeg", "-v", "quiet", "-y", "-i", str(source), "-c:a", "aac", "-b:a", rate, "-f", "ipod",
                      str(tmp)])
    if not tries:
        raise DemoError("Neither afconvert nor ffmpeg is on this machine, so the clips cannot be "
                        "joined into one recording.")
    for cmd in tries:
        if subprocess.run(cmd, capture_output=True).returncode == 0 and tmp.is_file() and tmp.stat().st_size:
            break
    else:
        tmp.unlink(missing_ok=True)
        raise DemoError("The clips could not be encoded into one recording.")
    tmp.replace(out)


def write_manifest() -> dict:
    """`demo/recordings.json` written again from the recordings committed for the transcripts as they stand, their
    sizes and sha256s and the licence's, which the app downloads them by (recdemand, 13 November 2026). A recording
    re-encoded keeps its earlier size in the manifest, so a copy that holds that one is not asked to download it
    again. Answers the manifest.

    The longitudinal demo's nine (lipabuild, 13 November 2026) are in the same manifest, assets of the same release.
    They are not committed, so a copy of the repo without them keeps the manifest's entries for the interviews as
    they stand, and only a recording made again for an edited interview replaces its entry. The reflexive thematic
    analysis demo's six (rtabuild, 17 November 2026) are kept the same way."""
    import make_demo_lipa as lipa
    import make_demo_rta as rta

    names = [committed(name).name for name in CASES if committed(name).is_file()]
    lipa_names = lipa.recording_names() + rta.recording_names()
    old = demo_rec.read_manifest(MANIFEST)
    kept = [e for e in old.get("recordings") or [] if e.get("file") in lipa_names and not (RECORDINGS / e["file"]).is_file()]
    names += [n for n in lipa_names if (RECORDINGS / n).is_file()]
    data = demo_rec.write_manifest(MANIFEST, RECORDINGS, names)
    if kept:
        data["recordings"] = sorted(data["recordings"] + kept, key=lambda e: e["file"])
        tmp = MANIFEST.with_name(f".{MANIFEST.name}.writing")
        tmp.write_text(json.dumps(data, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
        os.replace(tmp, MANIFEST)
    return data


def build_recording(name: str, clips: list[Path], write_csv: bool = True, verbose: bool = True,
                    folder: Path | None = None, demo: Path | None = None) -> dict:
    """One participant's turn clips, a WAV for each turn in the transcript's order, all of one rate, measured and
    joined with half a second between them into the recording committed for the transcript, in `folder`,
    packaging/recording unless a caller gives another.

    With `write_csv` each turn's Timestamp in the CSV is written from the measured clips first, so a timecode click
    in the app lands on the words of that turn, and the recording is named by the CSV as then written. Without it
    the CSV must already hold those timecodes, and is refused otherwise. A recording of the participant's made from
    another transcript is taken away, since its timecodes would land on the wrong words. Answers the turns, the
    recording's length, size and path, and how many timecodes moved."""
    csv_path = written_sources(name, demo)[0]
    rows = read_turns(csv_path)
    clips = [Path(c) for c in clips]
    if len(clips) != len(rows):
        raise DemoError(f"{name}'s transcript has {len(rows)} turns and there are {len(clips)} clips.")
    shape = None
    for clip in clips:
        with wave.open(str(clip), "rb") as fh:
            got = (fh.getnchannels(), fh.getsampwidth(), fh.getframerate())
        if shape is not None and got != shape:
            raise DemoError(f"{clip.name} of {name}'s clips is not of the same rate and shape as the first.")
        shape = got
    starts, at = [], 0.0
    for clip in clips:
        starts.append(at)
        at += clip_seconds(clip) + GAP_SECONDS
    moved = [i for i, row in enumerate(rows) if row["Timestamp"] != hhmmss(starts[i])]
    if moved and not write_csv:
        raise DemoError(f"{len(moved)} of {name}'s timecodes no longer match the clips, so the CSV is written first.")
    if moved:
        for row, start in zip(rows, starts):
            row["Timestamp"] = hhmmss(start)
        write_turns(rows, csv_path)
    target = committed(name, demo, folder)
    with tempfile.TemporaryDirectory(prefix="demo-audio-") as tmp:
        joined = Path(tmp) / "joined.wav"
        join_clips(clips, GAP_SECONDS, joined)
        length = clip_seconds(joined)
        to_m4a(joined, target)
    for old in target.parent.glob(f"{name}-{SHEET}-*.m4a"):
        if old != target:
            old.unlink()
    # the manifest the app downloads the recordings by follows the committed ones, never a folder a check gives
    if folder is None and demo is None:
        write_manifest()
    result = {"turns": len(rows), "seconds": length, "bytes": target.stat().st_size, "path": target,
              "moved": len(moved)}
    if verbose:
        print(f"  {name}: {hhmmss(length)}, {result['bytes'] / 1e6:.1f} MB, {target.name}, "
              f"{len(moved)} of {len(rows)} timecodes moved")
    return result


# --------------------------------------------------------------- the pristine copy

def reset(pristine: Path | None = None, workbook: Path | None = None) -> dict:
    """Put one demo case back the way it ships, Juno's unless `workbook` names another.

    The themes file goes too, and the board the case ships with comes back in its place, each case's
    marked board, or none for a case the pristine copy holds no board for.
    `pristine` and `workbook` default to the demo beside this file. The Mac app passes the
    pristine copy inside its bundle and the workbook it works on in Application Support.
    """
    pristine = Path(pristine) if pristine is not None else PRISTINE
    workbook = Path(workbook) if workbook is not None else WORKBOOK
    source = pristine / workbook.name
    if not source.exists():
        raise DemoError("The pristine copy of the demo is missing, so it cannot be reset.")
    wb_mod.guard_excel(workbook)
    workbook.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(source, workbook)
    # a copy of the old bytes a torn save left is stale once the shipped workbook stands whole in its place
    wb_mod.clear_recovery(workbook)
    sidecar = rounds_mod.progress_path(workbook)
    seed_file = pristine / "Working" / sidecar.name
    sidecar.parent.mkdir(parents=True, exist_ok=True)
    if seed_file.exists():
        shutil.copy2(seed_file, sidecar)
    elif sidecar.exists():
        sidecar.unlink()
    for held in sidecar.parent.glob("*.themes.json"):
        held.unlink()
    # and in the longitudinal demo the later timepoints' boards and the LPETs too (lipabuild, 13 November 2026)
    for held in [*sidecar.parent.glob(f"{workbook.stem}.themes-t*.json"), sidecar.parent / f"{workbook.stem}.lpets.json"]:
        held.unlink(missing_ok=True)
    for board in boards_of(pristine, workbook):
        shutil.copy2(board, sidecar.parent / board.name)
    return {"reset": True, "path": str(workbook)}


def boards_of(pristine: Path, workbook: Path) -> list[Path]:
    """A case's boards the pristine copy holds: its PETs file, and in the longitudinal demo a PETs file for each later
    timepoint and the LPETs file."""
    stem = Path(workbook).stem
    folder = Path(pristine) / "Working"
    found = [folder / themes_mod.themes_path(workbook, 1).name, folder / f"{stem}.lpets.json"]
    found += sorted(folder.glob(f"{stem}.themes-t*.json"))
    return [f for f in found if f.is_file()]


def cases_of(pristine: Path) -> list[str]:
    """The cases a pristine copy holds a workbook for, the IPA demo's in their order, or the longitudinal demo's or
    the reflexive thematic analysis demo's in the order their own modules give."""
    import make_demo_lipa as lipa
    import make_demo_rta as rta

    held = {f.name[:-len(EN_ES)] for f in Path(pristine).glob(f"*{EN_ES}")}
    return [name for name in CASES + lipa.CASES + rta.CASES if name in held]


# the files at a demo's root its pristine copy may hold: the GETs file, the thematic analysis demo's code list (the
# reflexive thematic analysis demo's too), and the longitudinal demo's LGETs and Trajectories files
ROOT_FILES = (GETS_FILE, CODES_FILE, "idiograph-lgets.json", "idiograph-trajectories.json")


def reset_all(pristine: Path | None = None, demo: Path | None = None) -> dict:
    """Reset demo: every demo case put back the way it ships, Juno, Rowan and Mabel, the GETs file
    put back as it ships from the pristine copy, or taken away when that holds none, and the
    `Working/` the GETs exports land in taken away.

    A case is reset when the pristine copy holds its workbook. A workbook open in Excel refuses the
    whole reset before anything is written, so the three never end up half put back. `pristine`
    and `demo` default to the demo beside this file, and the Mac app passes the bundle's pristine
    copy and the demo it works on in Application Support.
    """
    pristine = Path(pristine) if pristine is not None else PRISTINE
    demo = Path(demo) if demo is not None else DEMO
    books = [demo / name / f"{name}{EN_ES}" for name in cases_of(pristine)]
    if not books:
        raise DemoError("The pristine copy of the demo is missing, so it cannot be reset.")
    for book in books:
        wb_mod.guard_excel(book)
    for book in books:
        reset(pristine, book)
    # the GETs file and, in the thematic analysis demo, the code list, and the longitudinal demo's two
    for name in ROOT_FILES:
        shipped = pristine / name
        if shipped.is_file():
            # a new copy, dated now, so nothing that read the file before the reset keeps that read
            shutil.copyfile(shipped, demo / name)
        else:
            (demo / name).unlink(missing_ok=True)
    # and the project file as it ships beside the pristine copy, its Reflexivity with it (settingsfix, 17 November
    # 2026), where the demo worked on is not the shipped one (the Mac app's, in Application Support); from the repo
    # the two are one folder and it is left as it is
    shipped_project = pristine.parent / PROJECT_FILE
    if shipped_project.is_file() and shipped_project.resolve() != (demo / PROJECT_FILE).resolve():
        shutil.copyfile(shipped_project, demo / PROJECT_FILE)
    exports = demo / GETS_WORKING
    if exports.is_dir() and not exports.is_symlink():
        shutil.rmtree(exports)
    return {"reset": True, "cases": [book.parent.name for book in books]}


# the file in a demo's folder that holds the stamp of the shipped demo it was last put right from (demostamp, 18 November
# 2026)
STAMP_FILE = ".demo-stamp"


def noise(path: Path) -> bool:
    """A file the stamp and the baseline pass over: what a Finder, Explorer or an editor leaves beside the demo's own."""
    name = path.name
    return (name in (".DS_Store", "Thumbs.db", "desktop.ini") or name.startswith("._") or name.endswith(("~", ".swp", ".tmp", ".bak"))
            or name.startswith((".#", "~$")))


def file_hash(path: Path) -> str:
    """A file's hash, a JSON file's with its line endings made one, so a checkout that turned them into Windows's reads
    as the same file."""
    import hashlib
    data = Path(path).read_bytes()
    if Path(path).suffix == ".json":
        data = data.replace(b"\r\n", b"\n")
    return hashlib.sha256(data).hexdigest()


def stamp(pristine: Path | None = None) -> str:
    """The version of a shipped demo, a hash of what Reset demo puts back: every file under its `pristine/` by its
    path and its bytes, and the project file beside it. It is worked out from the files, so it changes whenever a
    shipped demo's files do and no one has a number to remember to raise. Answers "" where there is no pristine
    copy."""
    import hashlib
    pristine = Path(pristine) if pristine is not None else PRISTINE
    if not pristine.is_dir():
        return ""
    digest = hashlib.sha256()
    files = sorted(p for p in pristine.rglob("*") if p.is_file() and not noise(p))
    files.append(pristine.parent / PROJECT_FILE)
    for path in files:
        if not path.is_file():
            continue
        digest.update(path.relative_to(pristine.parent).as_posix().encode("utf-8") + b"\0")
        digest.update(file_hash(path).encode("ascii"))
    return digest.hexdigest()


def live_files(pristine: Path, demo: Path) -> list[Path]:
    """The files of an installed demo that Reset demo writes or takes away: each case's workbook, progress file and
    boards, the files at the demo's root and the project file. The GETs exports' folder is `exports_there`."""
    pristine, demo = Path(pristine), Path(demo)
    found = []
    for name in cases_of(pristine):
        book = demo / name / f"{name}{EN_ES}"
        side = rounds_mod.progress_path(book)
        found += [book, side, *side.parent.glob("*.themes.json"), *side.parent.glob(f"{book.stem}.themes-t*.json"),
                  side.parent / f"{book.stem}.lpets.json"]
    found += [demo / name for name in ROOT_FILES] + [demo / PROJECT_FILE]
    return sorted({f for f in found if f.is_file() and not noise(f)})


def exports_there(demo: Path) -> bool:
    return (Path(demo) / GETS_WORKING).exists()


def baseline(pristine: Path, demo: Path) -> dict:
    """What an installed demo holds of what Reset demo puts back, each file's hash by its path under the demo's folder,
    and whether the GETs exports' folder is there."""
    demo = Path(demo)
    return {"files": {f.relative_to(demo).as_posix(): file_hash(f) for f in live_files(pristine, demo)},
            "exports": exports_there(demo)}


def installed_stamp(demo: Path) -> str:
    """The stamp an installed demo was last put right from, "" when it holds none (every install before demostamp)."""
    try:
        return (Path(demo) / STAMP_FILE).read_text(encoding="utf-8").splitlines()[0].strip()
    except (OSError, IndexError):
        return ""


def installed_baseline(demo: Path) -> dict | None:
    """What the installed demo held when it was last put right, the stamp file's second line, or None where there is
    none (every install before demostamp, and a stamp file that cannot be read)."""
    try:
        held = json.loads((Path(demo) / STAMP_FILE).read_text(encoding="utf-8").splitlines()[1])
    except (OSError, IndexError, ValueError):
        return None
    return held if isinstance(held, dict) and isinstance(held.get("files"), dict) else None


def mark(pristine: Path, demo: Path) -> None:
    """Write the shipped demo's stamp into an installed demo, as Reset demo ends, and after it a line of what the demo
    holds then, the baseline `worked_on` compares with. Where the demo worked on is the shipped folder (the repo's), or
    there is no pristine copy, nothing is written."""
    pristine, demo = Path(pristine), Path(demo)
    shipped = stamp(pristine)
    if shipped and pristine.parent.resolve() != demo.resolve():
        (demo / STAMP_FILE).write_text(shipped + "\n" + json.dumps(baseline(pristine, demo), sort_keys=True) + "\n",
                                       encoding="utf-8", newline="\n")


def worked_on(pristine: Path, demo: Path) -> bool:
    """Whether anything in an installed demo was changed since it was put right: a file Reset demo puts back that
    differs from what the stamp file recorded then, one added or gone, or the GETs exports' folder made or taken away.
    An installed demo with no baseline (every install before demostamp) counts as worked in, so the researcher is
    asked. It is the installed demo against its own baseline, never against the shipped one, so a newer shipped demo
    over an untouched installed one is not worked in."""
    held = installed_baseline(demo)
    return held is None or baseline(pristine, demo) != held


def differs_from_shipped(pristine: Path, demo: Path) -> bool:
    """Whether an installed demo differs from the shipped one in anything Reset demo puts back, byte for byte. It is how
    a first run's copy, which has no stamp yet, is told from an old install: one as it ships is stamped. True where a
    file or the demo is not there, or a board is there that the shipped demo holds none of."""
    pristine, demo = Path(pristine), Path(demo)

    def same(shipped: Path, live: Path) -> bool:
        if shipped.is_file():
            return live.is_file() and file_hash(live) == file_hash(shipped)
        return not live.exists()

    for name in cases_of(pristine):
        book = demo / name / f"{name}{EN_ES}"
        side = rounds_mod.progress_path(book)
        boards = boards_of(pristine, book)
        pairs = [(pristine / book.name, book), (pristine / "Working" / side.name, side)]
        pairs += [(board, side.parent / board.name) for board in boards]
        if not all(same(a, b) for a, b in pairs):
            return True
        held = {side.parent / board.name for board in boards}
        found = [*side.parent.glob("*.themes.json"), *side.parent.glob(f"{book.stem}.themes-t*.json"),
                 side.parent / f"{book.stem}.lpets.json"]
        if any(f.exists() and f not in held for f in found):
            return True
    if not all(same(pristine / name, demo / name) for name in ROOT_FILES):
        return True
    shipped_project = pristine.parent / PROJECT_FILE
    if shipped_project.is_file() and shipped_project.resolve() != (demo / PROJECT_FILE).resolve() \
            and not same(shipped_project, demo / PROJECT_FILE):
        return True
    return exports_there(demo)


def update_state(pristine: Path, demo: Path) -> dict | None:
    """What Home shows of a demo whose shipped copy is newer than the installed one: `{"stamp", "changed"}`, the
    shipped stamp (the bar's hiding is kept against it, so a newer version shows it again) and whether anything in the
    installed demo was worked on since it was put right (`worked_on`), which decides whether Get the update asks first.
    None where the installed demo holds the shipped stamp, where it is the shipped folder, or where there is no shipped
    copy. An installed demo with no stamp that is exactly as it ships, a first run's copy, has none to show and is
    stamped. Reads and compares only, but for that stamp."""
    pristine, demo = Path(pristine), Path(demo)
    shipped = stamp(pristine)
    if not shipped or pristine.parent.resolve() == demo.resolve() or not demo.is_dir():
        return None
    held = installed_stamp(demo)
    if held == shipped:
        return None
    if not held and not differs_from_shipped(pristine, demo):
        mark(pristine, demo)
        return None
    return {"stamp": shipped, "changed": worked_on(pristine, demo)}


def fill(pristine: Path | None = None, demo: Path | None = None) -> list[Path]:
    """Copy into each demo case whatever of it the pristine copy holds and the case is missing: its
    workbook, its progress file and its board, and the GETs file at the demo's root. A file already
    there is never replaced.

    The sidecars and the GETs file are gitignored, so a clone of the repo carries the cases'
    workbooks and none of their progress, boards or GETs. The server runs this as it starts, which gives a fresh clone the demo
    as it ships, and on a demo worked on it finds nothing missing and copies nothing. Answers the
    files copied.
    """
    pristine = Path(pristine) if pristine is not None else PRISTINE
    demo = Path(demo) if demo is not None else DEMO
    copied = []
    for name in cases_of(pristine):
        book = demo / name / f"{name}{EN_ES}"
        side = rounds_mod.progress_path(book)
        pairs = [(pristine / book.name, book), (pristine / "Working" / side.name, side)]
        pairs += [(board, side.parent / board.name) for board in boards_of(pristine, book)]
        for source, target in pairs:
            if source.is_file() and not target.exists():
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(source, target)
                copied.append(target)
    # the GETs file and, in the thematic analysis demo, the code list, and the longitudinal demo's two
    for name in ROOT_FILES:
        target = demo / name
        if (pristine / name).is_file() and not target.exists():
            shutil.copy2(pristine / name, target)
            copied.append(target)
    return copied


# ------------------------------------------------------------ the written cases

def written_sources(name: str, demo: Path | None = None) -> tuple[Path, Path]:
    """A written case's two sources: its interview CSV and its annotations file."""
    folder = (Path(demo) if demo is not None else DEMO) / "source"
    return folder / f"{name} - interview.csv", folder / f"{name} - annotations.json"


def read_annotations(path: Path) -> dict:
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise DemoError(f"{Path(path).name} could not be read: {exc}")
    if not isinstance(data, dict) or not isinstance(data.get("turns"), list):
        raise DemoError(f"{Path(path).name} has no turns in it.")
    return data


def written_source(rows: list[dict], out: Path) -> Path:
    """The CSV as a three-column raw source workbook, which is what create_from_source reads, with
    each speaker named as the CSV names them, so the same CSV builds the same workbook whatever
    config.json says. The timestamps go in as times with the format a transcribed source carries, so
    the workbook the app builds from this is the same shape as one built from a real transcript."""
    book = openpyxl.Workbook()
    ws = book.active
    ws.title = SHEET
    ws.append(["Name", "Timestamp", "Transcript"])
    for r, row in enumerate(rows, start=2):
        ws.cell(r, 1, row["Name"].strip())
        cell = ws.cell(r, 2, as_time(row["Timestamp"]))
        cell.number_format = "h:mm:ss"
        ws.cell(r, 3, row["Transcript"])
    book.save(out)
    book.close()
    return out


@contextlib.contextmanager
def clock(at: str):
    """The themes module's clock held at `at`, so a board made here carries the times the
    annotations give and not the time it was built."""
    held = themes_mod.now_iso
    themes_mod.now_iso = lambda: at
    try:
        yield
    finally:
        themes_mod.now_iso = held


def quote_of(rows: list[dict], i: int, words: str, name: str, interviewer: str) -> str:
    """The key quote `words` of a statement on `rows[i]`, a sheet's rows in order, as the turn screen puts one
    together (`assembleQuote` in quote.js): each piece between the ellipses found in order in the turn, or running
    on into the same speaker's turns next to it (quotespan), taken as the transcript has it, the pieces joined with
    an ellipsis and the whole in inverted commas. A piece not there in order, or words that differ from the
    transcript's but for spacing, case or curly marks, is an error, so the quote is always as said."""
    found = wb_mod.quote_turns(rows, i, words, interviewer)
    if not found:
        raise DemoError(f"The key quote {words!r} is not in {name}'s turn at row {rows[i]['row']}, its pieces in order.")
    pieces = [" ".join(rows[t]["text"][start:end].split()) for t, start, end in found]
    quote = " … ".join(pieces)
    if quote != " … ".join(" ".join(p.split()) for p in wb_mod.quote_pieces(words)):
        raise DemoError(f"The key quote {words!r} of {name}'s is not word for word as said at row {rows[i]['row']}.")
    return f'"{quote}"'


def annotate(workbook: Path, name: str, notes: dict) -> dict:
    """Every participant turn decided, through the turn screen's own saves: its statements, each with its own key
    quote (the annotations' quote i is statement i's, and the workbook holds them paired, as the turn screen's pairs
    save them), its exploratory note and its highlight, or the turn marked reviewed and empty. Each quote is found
    piece by piece in the turn and put together as the turn screen puts one (see `quote_of`). Answers the progress
    file as it then stands, not yet written."""
    case = wb_mod.read_case(workbook)
    every = [row for sheet in case["sheets"] for row in sheet["rows"]]
    others = sorted({row["name"] for row in every} - {name})
    interviewer = others[0] if others else ""
    turns = [i for i, row in enumerate(every) if row["name"] == name]
    given = notes["turns"]
    if len(turns) != len(given):
        raise DemoError(f"{name} has {len(turns)} turns and the annotations give {len(given)}.")
    progress = rounds_mod.load_progress(workbook)
    for place, item in zip(turns, given):
        row = every[place]
        if not row["text"].startswith(str(item.get("at") or "\0")):
            raise DemoError(f"{name}'s turn at row {row['row']} does not start with {item.get('at')!r}.")
        key = rounds_mod.row_key(SHEET, row["row"])
        if item.get("empty"):
            progress["rows"][key] = rounds_mod.REVIEWED_EMPTY
            continue
        statements, quotes = list(item.get("es") or []), list(item.get("kq") or [])
        if len(quotes) > len(statements):
            raise DemoError(f"{name}'s turn at row {row['row']} has a key quote with no statement of its own.")
        pairs = [{"es": s, "kq": quote_of(every, place, quotes[k], name, interviewer) if k < len(quotes) and quotes[k] else ""}
                 for k, s in enumerate(statements)]
        wb_mod.save_turn(workbook, SHEET, row["row"], None, item.get("en", ""), None, pairs=pairs, seed=True)
        progress["rows"][key] = rounds_mod.HAS_CONTENT
        phrase = item.get("crux")
        if phrase:
            at = row["text"].find(phrase)
            if at < 0:
                raise DemoError(f"The phrase {phrase!r} is not in {name}'s turn at row {row['row']}.")
            wb_mod.save_crux(workbook, SHEET, row["row"], at, at + len(phrase), phrase, op="add")
    progress["last"] = {"sheet": SHEET, "row": every[turns[-1]]["row"]}
    return progress


def record_work(workbook: Path, name: str, notes: dict, progress: dict) -> dict:
    """The rounds closed, each with its minutes and when it closed, the days they closed on, and
    Statements complete, at the times the annotations give, written as the app writes the file."""
    case = wb_mod.read_case(workbook)
    speakers = {row["name"] for sheet in case["sheets"] for row in sheet["rows"]} - {name}
    who = sorted(speakers)[0] if speakers else ""
    made = rounds_mod.build_rounds(case["sheets"], ROUND_MINUTES, who)
    work = notes["work"]
    if len(made) != len(work["rounds"]):
        raise DemoError(f"{name}'s interview makes {len(made)} rounds and the annotations close {len(work['rounds'])}.")
    for rnd, closed in zip(made, work["rounds"]):
        progress["rounds"][str(rnd["number"])] = {"seconds": int(closed["seconds"]), "completed": closed["completed"]}
        day = progress["days"].setdefault(closed["completed"][:10], {"rounds": 0})
        day["rounds"] += 1
    states = rounds_mod.row_states(case["sheets"], progress, who)
    if not all(rounds_mod.round_done(rnd, states) for rnd in made):
        raise DemoError(f"Not every turn of {name}'s is decided, so the rounds cannot close.")
    progress["complete"] = {"at": work["complete"]}
    rounds_mod.save_progress(workbook, progress)
    return progress


def make_board(workbook: Path, name: str, notes: dict) -> dict:
    """The case's PETs on Board 1, laid out the way an agent's board make lays one out, each theme's
    description, note and picked key quote added, then saved, marked the Current board and marked complete,
    through the themes module's own save and board ops with its clock at the annotations' times.

    Every statement of the case is named once: under a PET or one of its sub-themes, left unplaced
    or discarded. A statement named twice, or one left out, is an error here."""
    import themes_ai

    plan = notes["board"]
    read = themes_mod.read_cards(workbook)
    keys: dict[str, str] = {}
    for card in read["cards"]:
        if card["text"] in keys:
            raise DemoError(f"Two of {name}'s statements read {card['text']!r}.")
        keys[card["text"]] = card["key"]

    named: list[str] = []

    def key(text: str) -> str:
        if text not in keys:
            raise DemoError(f"No statement of {name}'s reads {text!r}.")
        named.append(keys[text])
        return keys[text]

    groups = []
    for pet in plan["pets"]:
        own = [key(t) for t in pet.get("statements") or []]
        subs = [{"label": s["title"], "description": s.get("description") or "",
                 "members": [key(t) for t in s["statements"]]} for s in pet.get("subs") or []]
        groups.append({"label": pet["title"], "description": pet.get("description") or "", "members": own,
                       "groups": subs})
    unplaced = [key(t) for t in plan.get("unplaced") or []]
    discarded = [key(t) for t in plan.get("discarded") or []]
    if len(named) != len(set(named)) or set(named) != set(keys.values()):
        raise DemoError(f"Every statement of {name}'s is named once on the board, and some are not.")

    pile = themes_mod.blank_version(read["cards"], plan["made"])["cards"]
    cards = [dict(c, x=pile[c["key"]]["x"], y=pile[c["key"]]["y"]) for c in read["cards"]]
    laid = themes_ai.lay_out(groups, cards, discarded)
    by_label = {g["label"]: g for g in laid["groups"]}
    if len(by_label) != len(laid["groups"]):
        raise DemoError(f"Two of {name}'s themes share a title.")
    by_id = {g["id"]: g for g in laid["groups"]}
    picks = {}
    for pet in plan["pets"]:
        themes = [pet] + list(pet.get("subs") or [])
        for theme in themes:
            if theme.get("note"):
                by_label[theme["title"]]["note"] = theme["note"]
            # the layout made room for the description under its title, and the board keeps it
            if theme.get("description"):
                by_label[theme["title"]][themes_mod.DESCRIPTION] = theme["description"]
        gid = by_label[pet["title"]]["id"]
        rows = {themes_mod.row_key(*themes_mod.split_card_key(k)[:2]) for k in themes_mod.cards_under(by_id, gid)}
        chosen = []
        for words in pet.get("picks") or []:
            found = [q["key"] for r in sorted(rows) for q in (read["quotes"].get(r) or {}).get("quotes", [])
                     if q["text"].strip('"') == words]
            if len(found) != 1:
                raise DemoError(f"The pick {words!r} is not one key quote under {pet['title']!r}.")
            chosen.append(found[0])
        if chosen:
            picks[gid] = chosen
    board = dict(laid, id=themes_mod.FIRST_VERSION, name=themes_mod.FIRST_NAME, note="",
                 created=plan["made"], updated=plan["made"], picks=picks)
    with clock(plan["made"]):
        themes_mod.save(workbook, board, name)
    with clock(plan["chosen"]):
        themes_mod.version_op(workbook, "choose", {"id": themes_mod.FIRST_VERSION}, name)
    with clock(plan["complete"]):
        themes_mod.version_op(workbook, "complete", {}, name)
    return {"statements": len(keys), "pets": len(plan["pets"]),
            "subs": sum(len(p.get("subs") or []) for p in plan["pets"]), "unplaced": len(unplaced),
            "discarded": len(discarded)}


# every part of the workbook's zip dated alike, and the document's own two times with it
CORE_TIMES = re.compile(r"(<dcterms:(?:created|modified)\b[^>]*>)([^<]*)(</dcterms:(?:created|modified)>)")


def pin(path: Path, at: str) -> Path:
    """The workbook with every part of its zip dated `at` and its created and modified times set to
    it, which is all that differs between two builds from the same sources."""
    stamp = dt.datetime.fromisoformat(at)
    when = (stamp.year, stamp.month, stamp.day, stamp.hour, stamp.minute, stamp.second)
    iso = stamp.strftime("%Y-%m-%dT%H:%M:%SZ")
    path = Path(path)
    with zipfile.ZipFile(path) as z:
        parts = [(info.filename, z.read(info.filename)) for info in z.infolist()]
    tmp = path.with_name(f".{path.stem}.pinned.xlsx")
    with zipfile.ZipFile(tmp, "w") as out:
        for name, data in parts:
            if name == "docProps/core.xml":
                data = CORE_TIMES.sub(lambda m: m.group(1) + iso + m.group(3), data.decode("utf-8")).encode("utf-8")
            info = zipfile.ZipInfo(name, date_time=when)
            info.compress_type = zipfile.ZIP_DEFLATED
            # every part said to be made on Unix, which is what zipfile says on a Mac and not on
            # Windows, so the zip comes out byte for byte the same whichever system builds it
            info.create_system = 3
            info.external_attr = 0o644 << 16
            out.writestr(info, data)
    os.replace(tmp, path)
    return path


def build_written(name: str, into: Path, demo: Path | None = None) -> dict:
    """One written case built from its two sources into `<into>/<name>/`, a folder that must not be
    there yet: the workbook through create_from_source, every turn decided, the rounds closed and
    Statements complete in its progress file, and its board in its themes file. Answers the paths
    of the three files and the board's counts."""
    csv_path, notes_path = written_sources(name, demo)
    rows = read_turns(csv_path)
    notes = read_annotations(notes_path)
    folder = Path(into) / name
    if folder.exists():
        raise DemoError(f"{folder} is there already, so nothing was built into it.")
    folder.mkdir(parents=True)
    workbook = folder / f"{name}{EN_ES}"
    with tempfile.TemporaryDirectory(prefix="demo-source-") as tmp:
        source = written_source(rows, Path(tmp) / f"{name} - interview.xlsx")
        wb_mod.create_from_source(source, workbook)
    progress = annotate(workbook, name, notes)
    record_work(workbook, name, notes, progress)
    counts = make_board(workbook, name, notes)
    pin(workbook, notes["built"])
    return dict(counts, workbook=workbook, progress=rounds_mod.progress_path(workbook),
                themes=themes_mod.themes_path(workbook))


def put(built: dict, live: Path, pristine: Path) -> None:
    """A built case's workbook into `pristine/` and its two sidecars into `pristine/Working/`, and the
    same three into the live case folder beside `live`, its workbook."""
    (pristine / "Working").mkdir(parents=True, exist_ok=True)
    rounds_mod.progress_path(live).parent.mkdir(parents=True, exist_ok=True)
    for part in ("workbook", "progress", "themes"):
        source = built[part]
        shutil.copyfile(source, (pristine if part == "workbook" else pristine / "Working") / source.name)
        shutil.copyfile(source, (live.parent if part == "workbook" else live.parent / "Working") / source.name)


def said(name: str, built: dict) -> str:
    return (f"  {name}: {built['statements']} statements, {built['pets']} PETs, {built['subs']} sub-PETs, "
            f"{built['unplaced']} unplaced, {built['discarded']} discarded")


def ship_written(name: str, force: bool = False, demo: Path | None = None, verbose: bool = True) -> dict:
    """Build one case and put it where it ships: the workbook in `pristine/` and its two
    sidecars in `pristine/Working/`, and the same three in the live case folder, `demo/<name>/`.
    A live workbook already there is replaced only with `force`. The GETs are left as they are,
    and `ship_all` builds them with the three cases."""
    demo = Path(demo) if demo is not None else DEMO
    live = demo / name / f"{name}{EN_ES}"
    if live.exists() and not force:
        raise DemoError(f"{live.name} is already there. Pass --force to build it again.")
    wb_mod.guard_excel(live)
    with tempfile.TemporaryDirectory(prefix="demo-written-") as tmp:
        built = build_written(name, Path(tmp), demo)
        put(built, live, demo / "pristine")
    if verbose:
        print(said(name, built))
    return {"workbook": live, "statements": built["statements"]}


# ------------------------------------------------------------------ the GETs

def gets_source(demo: Path | None = None) -> Path:
    return (Path(demo) if demo is not None else DEMO) / "source" / GETS_SOURCE


def read_gets(path: Path) -> dict:
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise DemoError(f"{Path(path).name} could not be read: {exc}")
    if not isinstance(data, dict) or not isinstance(data.get("gets"), list):
        raise DemoError(f"{Path(path).name} has no GETs in it.")
    return data


def gets_books(root: Path) -> list[dict]:
    """The study as the GETs screen finds it in a folder holding the three cases, each by the name
    its themes file gives it."""
    return [{"case": name, "workbook": Path(root) / name / f"{name}{EN_ES}", "pets_complete": True}
            for name in CASES]


def build_gets(root: Path, demo: Path | None = None) -> dict:
    """The GETs board across the three cases built into `root`, a folder holding them as
    `build_written` leaves them: every case taken in, each GET with its PETs and sub-PETs, its title,
    description and note, laid out as the server lays out a board made whole, the PET and sub-PET cards it
    leaves out set aside, the quote of each row of the GET table ticked, then saved through the GETs
    screen's own save, made the Current board and marked complete, with the clock at the times the
    source gives. Every PET and sub-PET of the three is named once, and a name that is not one of
    them, or a quote that is not under its GET, is an error. Answers the file and its counts."""
    import gets as gets_mod
    import themes_ai

    plan = read_gets(gets_source(demo))
    root = Path(root)
    books = gets_books(root)
    # each case's two files dated alike, so the file the GETs write holds the same times on every build
    at = int(dt.datetime.fromisoformat(plan["made"]).timestamp()) * 1_000_000_000
    for book in books:
        for path in (book["workbook"], themes_mod.themes_path(book["workbook"])):
            os.utime(path, ns=(at, at))
    with clock(plan["made"]):
        data, _cases, _disk, _taken = gets_mod.assemble(root, books, themes_mod.now_iso())
    ids: dict[tuple[str, str], str] = {}
    for case, rec in data["cases"].items():
        if rec.get("state") != "in" or not rec.get("complete"):
            raise DemoError(f"{case}'s PETs are not in from a board marked complete, so the GETs cannot be built.")
        deep = gets_mod.depths(rec)
        for pet in rec["pets"]:
            if deep.get(pet["id"], 0) <= 1:
                ids[(case, pet["title"])] = gets_mod.card_of(case, "group", pet["id"])
    named: list[str] = []

    def key(item: dict) -> str:
        found = ids.get((str(item.get("case")), str(item.get("pet"))))
        if not found:
            raise DemoError(f"{item.get('case')} has no PET or sub-PET called {item.get('pet')!r}.")
        named.append(found)
        return found

    groups = [{"label": g["title"], "description": g.get("description") or "",
               "members": [key(m) for m in g["members"]], "groups": []} for g in plan["gets"]]
    aside = [key(m) for m in plan.get("set_aside") or []]
    if len(named) != len(set(named)) or set(named) != set(ids.values()):
        raise DemoError("Every PET and sub-PET is named once on the GETs board, and some are not.")
    pile = data["boards"][0]["cards"]
    # each card measured as the page draws it, its title and under it its PET's description, as
    # `gets apply` measures one (idiograph_cli.cmd_gets_apply)
    said = {gets_mod.card_of(case, "group", pet["id"]): gets_mod.layout_text(pet["title"], themes_mod.description_of(pet))
            for case, rec in data["cases"].items() for pet in rec["pets"]}
    cards = [{"key": k, "text": said[k], "x": pile[k]["x"], "y": pile[k]["y"]} for k in pile]
    laid = themes_ai.gets_ids(themes_ai.lay_out(groups, cards, aside, size=gets_mod.card_height))
    by_label = {g["label"]: g for g in laid["groups"]}
    if len(by_label) != len(laid["groups"]):
        raise DemoError("Two GETs share a title.")
    for g in plan["gets"]:
        if g.get("note"):
            by_label[g["title"]]["note"] = g["note"]
        if g.get("description"):
            by_label[g["title"]][themes_mod.DESCRIPTION] = g["description"]
    version = dict(laid, id=gets_mod.FIRST_BOARD, name=gets_mod.FIRST_NAME, note="", picks={}, rows={})
    inside = [book["case"] for book in books]
    targets = {t["id"]: t for t in gets_mod.row_targets(data, version, inside)}
    for g in plan["gets"]:
        gid = by_label[g["title"]]["id"]
        for case, words in (g.get("quotes") or {}).items():
            found = [q["key"] for q in (targets.get(f"{gid}/{case}") or {}).get("quotes", [])
                     if q["text"].strip('"') == words]
            if len(found) != 1:
                raise DemoError(f"The quote {words!r} is not one of {case}'s under {g['title']!r}.")
            version["rows"].setdefault(gid, {})[case] = {"quote": found[0], "note": ""}
    with clock(plan["made"]):
        gets_mod.save(root, books, version)
    with clock(plan["chosen"]):
        gets_mod.version_op(root, books, "choose", {"id": gets_mod.FIRST_BOARD})
    with clock(plan["complete"]):
        gets_mod.version_op(root, books, "complete", {})
    return {"file": gets_mod.gets_path(root), "gets": len(plan["gets"]), "cards": len(named),
            "set_aside": len(aside), "rows": sum(len(r) for r in version["rows"].values())}


def seen_by_time(fn):
    """A demo's builder, run with the GETs' `seen` kept as the bare time (`gets.seen_by_time`)."""
    @functools.wraps(fn)
    def run(*args, **kwargs):
        import gets as gets_mod
        with gets_mod.seen_by_time():
            return fn(*args, **kwargs)
    return run


@seen_by_time
def build_all(into: Path, demo: Path | None = None) -> dict:
    """The whole finished demo built into `into`, a folder that must not be there yet: the three
    cases as `build_written` makes each, then the GETs across them at its root. Answers each case's
    files and counts, by name, and the GETs' under `gets`."""
    into = Path(into)
    if into.exists():
        raise DemoError(f"{into} is there already, so nothing was built into it.")
    into.mkdir(parents=True)
    check_interviewer((demo or DEMO) / PROJECT_FILE,
                      {name: (demo or DEMO) / "source" / f"{name} - interview.csv" for name in CASES})
    built = {name: build_written(name, into, demo) for name in CASES}
    built["gets"] = build_gets(into, demo)
    return built


def ship_all(force: bool = False, demo: Path | None = None, verbose: bool = True) -> dict:
    """The finished demo built and put where it ships: each case's workbook in `pristine/` and its
    two sidecars in `pristine/Working/`, the GETs file in `pristine/`, and the same in the live
    demo, each case in its folder and the GETs file at the demo's root. Live workbooks already
    there are replaced only with `force`, and one open in Excel refuses the whole build."""
    demo = Path(demo) if demo is not None else DEMO
    lives = {name: demo / name / f"{name}{EN_ES}" for name in CASES}
    there = [live.name for live in lives.values() if live.exists()]
    if there and not force:
        raise DemoError(f"{there[0]} is already there. Pass --force to build it again.")
    for live in lives.values():
        wb_mod.guard_excel(live)
    pristine = demo / "pristine"
    with tempfile.TemporaryDirectory(prefix="demo-built-") as tmp:
        built = build_all(Path(tmp) / "demo", demo)
        for name, live in lives.items():
            put(built[name], live, pristine)
        shutil.copyfile(built["gets"]["file"], pristine / GETS_FILE)
        shutil.copyfile(built["gets"]["file"], demo / GETS_FILE)
    if verbose:
        for name in CASES:
            print(said(name, built[name]))
        g = built["gets"]
        print(f"  GETs: {g['gets']} GETs from {g['cards']} PETs and sub-PETs, {g['set_aside']} set aside, "
              f"{g['rows']} quotes ticked")
    return built


# ---------------------------------------------------------- the thematic analysis demo

def ta_dir(demo: Path | None = None) -> Path:
    """The thematic analysis demo's folder, inside the demo's."""
    return (Path(demo) if demo is not None else DEMO) / TA_FOLDER


def ta_sources(name: str, demo: Path | None = None) -> tuple[Path, Path]:
    """A participant's two sources in the thematic analysis demo: the interview CSV the IPA demo's case is built
    from, the same words, and the coding file among the thematic analysis demo's own sources."""
    demo = Path(demo) if demo is not None else DEMO
    return demo / "source" / f"{name} - interview.csv", ta_dir(demo) / "source" / f"{name} - coding.json"


def read_plan(path: Path) -> dict:
    """The thematic analysis demo's code list and Themes board as its source gives them."""
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise DemoError(f"{Path(path).name} could not be read: {exc}")
    if not isinstance(data, dict) or not isinstance(data.get("codes"), list) or not isinstance(data.get("themes"), list):
        raise DemoError(f"{Path(path).name} has no codes or themes in it.")
    return data


def code_turns(workbook: Path, name: str, coding: dict) -> dict:
    """Every participant turn decided, through the turn screen's own save: each extract the coding gives, checked
    against the turn and put in inverted commas, with each of its codes one of the passage's pairs, so two codes on
    one extract are two pairs with the same quote, as the Coding screen writes them (codes.py), and the passage's
    note, or the turn marked reviewed and empty. Answers the progress file, not yet written."""
    case = wb_mod.read_case(workbook)
    turns = [row for sheet in case["sheets"] for row in sheet["rows"] if row["name"] == name]
    given = coding["turns"]
    if len(turns) != len(given):
        raise DemoError(f"{name} has {len(turns)} turns and the coding gives {len(given)}.")
    progress = rounds_mod.load_progress(workbook)
    for row, item in zip(turns, given):
        if not row["text"].startswith(str(item.get("at") or "\0")):
            raise DemoError(f"{name}'s turn at row {row['row']} does not start with {item.get('at')!r}.")
        key = rounds_mod.row_key(SHEET, row["row"])
        if item.get("empty"):
            progress["rows"][key] = rounds_mod.REVIEWED_EMPTY
            continue
        pairs = []
        for extract in item.get("extracts") or []:
            words = extract["text"]
            if words not in row["text"]:
                raise DemoError(f"The extract {words!r} is not in {name}'s turn at row {row['row']}.")
            if not extract.get("codes"):
                raise DemoError(f"The extract {words!r} of {name}'s has no code.")
            pairs += [{"es": code, "kq": f'"{words}"'} for code in extract["codes"]]
        wb_mod.save_turn(workbook, SHEET, row["row"], None, item.get("note", ""), None, pairs=pairs, seed=True)
        progress["rows"][key] = rounds_mod.HAS_CONTENT
    progress["last"] = {"sheet": SHEET, "row": turns[-1]["row"]}
    return progress


def build_ta_case(name: str, into: Path, demo: Path | None = None) -> dict:
    """One participant of the thematic analysis demo built into `<into>/<name>/`, a folder that must not be there
    yet: the workbook from the same CSV as the IPA demo's, every turn decided with its extracts, codes and notes,
    and the rounds closed and coding complete in its progress file. No themes file: a thematic analysis project
    has no board for each participant. Answers the two files' paths and the counts."""
    csv_path, coding_path = ta_sources(name, demo)
    rows = read_turns(csv_path)
    coding = read_annotations(coding_path)
    folder = Path(into) / name
    if folder.exists():
        raise DemoError(f"{folder} is there already, so nothing was built into it.")
    folder.mkdir(parents=True)
    workbook = folder / f"{name}{EN_ES}"
    with tempfile.TemporaryDirectory(prefix="demo-ta-source-") as tmp:
        source = written_source(rows, Path(tmp) / f"{name} - interview.xlsx")
        wb_mod.create_from_source(source, workbook)
    progress = code_turns(workbook, name, coding)
    record_work(workbook, name, coding, progress)
    pin(workbook, coding["built"])
    extracts = [x for t in coding["turns"] for x in t.get("extracts") or []]
    return {"workbook": workbook, "progress": rounds_mod.progress_path(workbook), "extracts": len(extracts),
            "codings": sum(len(x["codes"]) for x in extracts)}


def ta_books(root: Path, cases: tuple = CASES) -> list[dict]:
    """The study as the Themes board finds it in a folder holding the three participants, or the `cases` given (the
    reflexive thematic analysis demo's six, rtabuild)."""
    return [{"case": name, "workbook": Path(root) / name / f"{name}{EN_ES}", "pets_complete": None} for name in cases]


def build_ta_codes(root: Path, plan: dict, cases: tuple = CASES) -> dict:
    """The code list at `root`, each code of the plan with its description, in the plan's order, written as the
    Code list screen writes it, at the plan's time. Every code the participants' passages hold is in the plan, and
    every code in the plan is on some extract. Answers the list."""
    import codes as codes_mod

    data = codes_mod.fresh(plan["made"])
    for c in plan["codes"]:
        data["codes"].append({"id": codes_mod.next_id(data), "name": c["name"], "description": c["description"]})
    listed = {codes_mod.norm(c["name"]) for c in data["codes"]}
    if len(listed) != len(data["codes"]):
        raise DemoError("Two codes in the thematic analysis demo's list share a name.")
    held = {x["code"] for x in codes_mod.extracts_of(codes_mod.study_rows(ta_books(root, cases)))}
    if held - listed:
        raise DemoError(f"A code on an extract is not in the list: {sorted(held - listed)[0]!r}.")
    if listed - held:
        raise DemoError(f"A code in the list is on no extract: {sorted(listed - held)[0]!r}.")
    codes_mod.write(root, data)
    return data


# The thematic analysis demo's Themes board laid out by hand, as a careful researcher would lay it (the coordinator,
# 3 November 2026: no card off-line): the themes side by side in one row, each its codes in two aligned columns under
# its label, a subtheme under its theme's codes in the same two columns, every gap the same, so the board ships tidy
TA_COLS = 2
TA_GAP = 2 * themes_mod.MARGIN
# the room the page keeps under a code card that stands for several extracts, which gets.card_height leaves out, so
# the page never pushes a row down to make it
TA_ROOM = 28
TA_THEME_GAP = 72


def ta_layout(themes: list[dict], groups: list[dict], texts: dict[str, str], room: int = TA_ROOM) -> dict:
    """A board of `groups` (each theme's label, definition and lead cards, its subthemes inside) with every card
    placed on a grid: each top theme a column of its own, left to right in the plan's order, its codes two to a
    row under its label, then each subtheme's label and codes below them. The groups' ids are G1 on, the top themes
    first, then the subthemes, as a GETs board's are. Answers the board's cards, groups and set aside."""
    import gets as gets_mod

    body = TA_COLS * themes_mod.CARD_W + (TA_COLS - 1) * TA_GAP
    cards: dict[str, dict] = {}
    out: list[dict] = []
    ids = iter(f"G{n}" for n in range(1, 1000))
    tops = [(g, next(ids)) for g in groups]
    subs_of = {gid: [(s, next(ids)) for s in g["groups"]] for g, gid in tops}

    def grid(keys: list[str], x: float, y: float) -> float:
        for row in range(0, len(keys), TA_COLS):
            line = keys[row:row + TA_COLS]
            tall = 0
            for col, key in enumerate(line):
                cards[key] = {"x": round(x + col * (themes_mod.CARD_W + TA_GAP)), "y": round(y), "text": texts[key]}
                tall = max(tall, gets_mod.card_height(key, texts[key]) + room)
            y += tall + TA_GAP
        return y

    def label_h(g: dict, upper: bool, theme: dict) -> int:
        return themes_mod.label_size(g["label"], upper, int(bool(theme.get("note"))), g.get("description") or "", body)[1]

    x = 0.0
    for (g, gid), theme in zip(tops, themes):
        inner = subs_of[gid]
        y = label_h(g, bool(inner), theme) + themes_mod.LABEL_GAP
        y = grid(list(g["members"]), x + themes_mod.FRAME_X, y)
        held = []
        for (sub, sid), sub_theme in zip(inner, theme.get("subs") or []):
            y += themes_mod.FRAME_Y + label_h(sub, False, sub_theme) + themes_mod.LABEL_GAP
            y = grid(list(sub["members"]), x + themes_mod.FRAME_X, y) + themes_mod.FRAME_Y
            held.append({"id": sid, "label": sub["label"], "x": 0, "y": 0, "members": list(sub["members"])})
        out.append({"id": gid, "label": g["label"], "x": 0, "y": 0, "members": list(g["members"]) + [h["id"] for h in held]})
        out += held
        x += body + 2 * themes_mod.FRAME_X + TA_THEME_GAP
    return {"cards": cards, "groups": out, "discarded": []}


def build_ta_themes(root: Path, plan: dict, cases: tuple = CASES, note: str = "", room: int = TA_ROOM) -> dict:
    """The Themes board across the three participants built into `root`: each theme and subtheme with its
    title, definition and note, each code's card under the theme the plan names, placed on a grid by `ta_layout`
    then saved through the Themes board's own save, which lays every extract of a code where its card
    stands (codes.unfold), and made the Current board, the clock at the plan's times. A code named under two
    themes, or one not in the list, is an error. `cases` are the participants, the three unless a caller gives
    others, and `note` the board's note, none unless a caller gives one (the reflexive thematic analysis demo's
    reflexivity statement, rtabuild), and `room` what each row keeps under a code's card for its participants' marks,
    more where six participants' marks take two lines (rtabuild). Answers the file and its counts."""
    import codes as codes_mod
    import gets as gets_mod
    import i18n

    root = Path(root)
    books = ta_books(root, cases)
    at = int(dt.datetime.fromisoformat(plan["made"]).timestamp()) * 1_000_000_000
    for book in books:
        os.utime(book["workbook"], ns=(at, at))
    with i18n.in_method("ta"):
        extracts = codes_mod.extracts_of(codes_mod.study_rows(books))
        by_code: dict[str, list[str]] = {}
        for x in extracts:
            by_code.setdefault(x["code"], []).append(gets_mod.card_of(x["case"], "es", x["key"]))
        names = {codes_mod.norm(c["name"]): c["name"] for c in plan["codes"]}
        leads: dict[str, str] = {}

        def lead(code_name: str) -> str:
            code = codes_mod.norm(code_name)
            if code not in names or code not in by_code:
                raise DemoError(f"The theme's code {code_name!r} is not in the list or on no extract.")
            if code in leads.values():
                raise DemoError(f"The code {code_name!r} is named under two themes.")
            key = min(by_code[code], key=codes_mod.key_order)
            leads[key] = code
            return key

        def group(theme: dict) -> dict:
            return {"label": theme["title"], "description": theme.get("definition") or "",
                    "members": [lead(c) for c in theme.get("codes") or []],
                    "groups": [group(sub) for sub in theme.get("subs") or []]}

        groups = [group(theme) for theme in plan["themes"]]
        with clock(plan["made"]):
            gets_mod.assemble(root, books, themes_mod.now_iso())
        laid = ta_layout(plan["themes"], groups, {k: names[code] for k, code in leads.items()}, room)
        by_label = {g["label"]: g for g in laid["groups"]}
        if len(by_label) != len(laid["groups"]):
            raise DemoError("Two themes share a title.")

        def described(theme: dict) -> None:
            if theme.get("note"):
                by_label[theme["title"]]["note"] = theme["note"]
            if theme.get("definition"):
                by_label[theme["title"]][themes_mod.DESCRIPTION] = theme["definition"]
            for sub in theme.get("subs") or []:
                described(sub)

        for theme in plan["themes"]:
            described(theme)
        version = dict(laid, id=gets_mod.FIRST_BOARD, name=gets_mod.FIRST_NAME, note="", picks={}, rows={})
        with clock(plan["made"]):
            gets_mod.save(root, books, version)
            # the board's note through Note in the board's menu, which the save leaves as the file has it
            if note:
                gets_mod.version_op(root, books, "note", {"id": gets_mod.FIRST_BOARD, "note": note})
        with clock(plan["chosen"]):
            gets_mod.version_op(root, books, "choose", {"id": gets_mod.FIRST_BOARD})
    return {"file": gets_mod.gets_path(root), "themes": len(plan["themes"]),
            "subthemes": sum(len(t.get("subs") or []) for t in plan["themes"]), "placed": len(leads),
            "not_placed": len(plan["codes"]) - len(leads)}


@seen_by_time
def build_ta_all(into: Path, demo: Path | None = None) -> dict:
    """The whole thematic analysis demo built into `into`, a folder that must not be there yet: its project file,
    the three participants, and the code list and the Themes board at its root. Answers each participant's files
    and counts, by name, the list under `codes` and the board's counts under `themes`."""
    into = Path(into)
    if into.exists():
        raise DemoError(f"{into} is there already, so nothing was built into it.")
    into.mkdir(parents=True)
    plan = read_plan(ta_dir(demo) / "source" / TA_THEMES)
    check_interviewer(ta_dir(demo) / PROJECT_FILE,
                      {name: (demo or DEMO) / "source" / f"{name} - interview.csv" for name in CASES})
    shutil.copyfile(ta_dir(demo) / PROJECT_FILE, into / PROJECT_FILE)
    built = {name: build_ta_case(name, into, demo) for name in CASES}
    built["codes"] = build_ta_codes(into, plan)
    built["themes"] = build_ta_themes(into, plan)
    return built


def ship_ta(force: bool = False, demo: Path | None = None, verbose: bool = True) -> dict:
    """The thematic analysis demo built and put where it ships: each participant's workbook in `demo/ta/pristine/`
    and its progress file in `pristine/Working/`, the code list and the Themes board's file in `pristine/`, and the
    same in the live demo, each participant in its folder and the two files at its root. Live workbooks already
    there are replaced only with `force`, and one open in Excel refuses the whole build."""
    ta = ta_dir(demo)
    lives = {name: ta / name / f"{name}{EN_ES}" for name in CASES}
    there = [live.name for live in lives.values() if live.exists()]
    if there and not force:
        raise DemoError(f"The thematic analysis demo's {there[0]} is already there. Pass --force to build it again.")
    for live in lives.values():
        wb_mod.guard_excel(live)
    pristine = ta / "pristine"
    with tempfile.TemporaryDirectory(prefix="demo-ta-built-") as tmp:
        built = build_ta_all(Path(tmp) / "ta", demo)
        (pristine / "Working").mkdir(parents=True, exist_ok=True)
        for name, live in lives.items():
            (live.parent / "Working").mkdir(parents=True, exist_ok=True)
            for source, folder in ((built[name]["workbook"], ""), (built[name]["progress"], "Working")):
                shutil.copyfile(source, pristine / folder / source.name)
                shutil.copyfile(source, live.parent / folder / source.name)
        for name in (GETS_FILE, CODES_FILE):
            shutil.copyfile(Path(tmp) / "ta" / name, pristine / name)
            shutil.copyfile(Path(tmp) / "ta" / name, ta / name)
    if verbose:
        for name in CASES:
            b = built[name]
            print(f"  {name}, thematic analysis: {b['extracts']} extracts, {b['codings']} codes on them")
        t = built["themes"]
        print(f"  Themes: {len(built['codes']['codes'])} codes, {t['placed']} in {t['themes']} themes and "
              f"{t['subthemes']} subthemes, {t['not_placed']} unplaced")
    return built


# --------------------------------------------------------------------- main

def main() -> int:
    ap = argparse.ArgumentParser(description="Build the bundled demo, a finished IPA project, for the app.")
    ap.add_argument("--audio-only", action="store_true",
                    help="put each participant's committed recording in place in the demo, and build nothing")
    ap.add_argument("--workbook-only", action="store_true", help="the same as a plain run, as --written is")
    ap.add_argument("--force", action="store_true", help="replace workbooks that are already there")
    ap.add_argument("--written", action="store_true",
                    help="build the three cases and the GETs, then the thematic analysis demo, as a plain run does")
    ap.add_argument("--ta", action="store_true", help="build the thematic analysis demo alone")
    ap.add_argument("--lipa", action="store_true", help="build the longitudinal demo alone (make_demo_lipa.py)")
    ap.add_argument("--rta", action="store_true",
                    help="build the reflexive thematic analysis demo alone (make_demo_rta.py)")
    ap.add_argument("--manifest", action="store_true",
                    help="write demo/recordings.json again from the committed recordings, and build nothing")
    args = ap.parse_args()
    if args.manifest:
        data = write_manifest()
        for row in data["recordings"]:
            print(f"  {row['file']}: {row['size'] / 1e6:.1f} MB")
        return 0
    if args.audio_only:
        for name in CASES:
            placed = place_recording(name)
            print(f"  {name}: {placed.name} in place" if placed else
                  f"  {name}: no recording made from the transcript as it stands, so none is in place")
        return 0
    if args.lipa:
        import make_demo_lipa
        try:
            print("Building the longitudinal demo.")
            make_demo_lipa.ship_lipa(force=args.force)
        except (DemoError, wb_mod.WorkbookError) as exc:
            print(str(exc), file=sys.stderr)
            return 1
        print("Done.")
        return 0
    if args.rta:
        import make_demo_rta
        try:
            print("Building the reflexive thematic analysis demo.")
            make_demo_rta.ship_rta(force=args.force)
        except (DemoError, wb_mod.WorkbookError) as exc:
            print(str(exc), file=sys.stderr)
            return 1
        print("Done.")
        return 0
    if args.ta:
        try:
            print("Building the thematic analysis demo.")
            ship_ta(force=args.force)
        except (DemoError, wb_mod.WorkbookError) as exc:
            print(str(exc), file=sys.stderr)
            return 1
        print("Done.")
        return 0

    try:
        print("Building the demo.")
        ship_all(force=args.force)
        print("Building the thematic analysis demo.")
        ship_ta(force=args.force)
        import make_demo_lipa
        print("Building the longitudinal demo.")
        make_demo_lipa.ship_lipa(force=args.force)
        import make_demo_rta
        print("Building the reflexive thematic analysis demo.")
        make_demo_rta.ship_rta(force=args.force)
    except (DemoError, wb_mod.WorkbookError) as exc:
        print(str(exc), file=sys.stderr)
        return 1
    print("Done.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
