"""Area 501: the gate's privacy scans read every file a patch adds, zips included, and the real-name scan
gates on its hits, not a count (gatescan, 18 December 2026, idg-a8uu and idg-91js). The red-team of the
offload plan found that `./land` applies a patch to the working tree only, so the snapshot's list of files
(`view.tracked`, the index at HEAD) left out a new file and the pseudonym, case-folder, conflict-marker and
participants'-words scans never read it, and that `./commit` laid out only text files and tests/, so a new
workbook, Word file or zip outside tests/ was read by no scan anywhere. The real-name scan passed any run with
four hits or fewer, so a patch that took away one known non-leak and added a real name still passed.

Everything here is made up: a scratch repository with a copy of the gate, a stand-in local gate file, an
invented study as area 372 has it, the made-up name Zorblax Quimby and a made-up case folder with a second name, and a stand-in real-name script. No real data, name or register is read."""
from __future__ import annotations

import io
import json
import os
import re
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

from .support import check, skip
from .a271_loose_ends import load_gate, APP
from .a372_participant_words import ROWAN, book, make_sources

NAME = "Zorblax Quimby"
FOLDER = "P1" + " - " + "Quill" + "-" + "Bramble"  # made up in two parts, so no scan finds it written here
MARKERS = "<<<<<<< ours\none\n=======\ntwo\n>>>>>>> theirs\n"


def clean_env(**more) -> dict[str, str]:
    env = {k: v for k, v in os.environ.items() if not k.startswith(("GIT_", "IDIOGRAPH_", "HEAVY_", "RUN_"))}
    env.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull, **more)
    return env


def zipped(path: Path, members: dict[str, bytes]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path, "w") as archive:
        for name, data in members.items():
            archive.writestr(name, data)


def last(out: str, mark: str) -> str:
    lines = [line for line in out.splitlines() if line.startswith(mark)]
    return lines[-1] if lines else f"(no {mark} line) {out[-300:]}"


def test_gate_scans(scratch: Path):
    print("\n501. The gate's scans read every file a patch adds, zips included, and the real-name scan compares "
          "its hits with the known non-leaks, not a count")
    base = scratch / "a501"
    shutil.rmtree(base, ignore_errors=True)
    base.mkdir(parents=True)
    # the gate is loaded with a local gate file of its own, never the maintainer's
    was = os.environ.get("IDIOGRAPH_GATE_LOCAL")
    os.environ["IDIOGRAPH_GATE_LOCAL"] = str(base / "none.json")
    try:
        gate = load_gate()
    finally:
        if was is None:
            os.environ.pop("IDIOGRAPH_GATE_LOCAL", None)
        else:
            os.environ["IDIOGRAPH_GATE_LOCAL"] = was
    academy = base / "Academy"
    make_sources(academy)
    repo = base / "repo"
    repo.mkdir()
    env = clean_env()

    def git(*args):
        subprocess.run(["git", *args], cwd=repo, env=env, check=True, capture_output=True)

    git("init", "-q", "-b", "main")
    git("config", "user.name", "Test")
    git("config", "user.email", "test@example.invalid")
    shutil.copy2(APP / "verify", repo / "verify")
    (repo / ".gitignore").write_text(".verify/\n", encoding="utf-8")
    (repo / "docs").mkdir()
    (repo / "docs" / "base.md").write_text("Nothing in here.\n", encoding="utf-8")
    git("add", ".")
    git("commit", "-qm", "base")

    gate_file = base / "gate.json"
    local = {"academy": str(academy), "main_data": "Pottery/Main Data", "words_sources": ["Glaze study"],
             "interviewer": "Hazel", "forbidden_names": [NAME]}
    gate_file.write_text(json.dumps(local), encoding="utf-8")
    kept = (gate.ACADEMY, gate.MAIN_DATA, gate.LOCAL, gate.WORDS_CACHE_DIR)
    try:
        gate.ACADEMY, gate.MAIN_DATA, gate.LOCAL = academy, academy / "Pottery" / "Main Data", dict(local)
        gate.WORDS_CACHE_DIR = repo / ".verify"
        gate.words_known(True)  # the cache the fast gate and ./commit read, made once
    finally:
        gate.ACADEMY, gate.MAIN_DATA, gate.LOCAL, gate.WORDS_CACHE_DIR = kept

    def run(*args, **more) -> str:
        proc = subprocess.run([sys.executable, str(repo / "verify"), *args], cwd=repo, timeout=600,
                              env=clean_env(IDIOGRAPH_GATE_LOCAL=str(gate_file), IDIOGRAPH_VERIFY_TMP=str(base / "tmp"),
                                            **more),
                              capture_output=True, text=True, encoding="utf-8")
        return proc.stdout + proc.stderr

    def sheet(rel: str, text: str) -> None:
        book(repo / rel, [["Someone", "00:00:01", text, "Invented words alone.", None, None]])

    def project(rel: str, text: str) -> None:
        # a project's `.idiograph` is the folder zipped, the workbook one zip inside the other
        book(base / "inner.xlsx", [["Someone", "00:00:01", text, "Invented words alone.", None, None]])
        zipped(repo / rel, {"Project/Notes.txt": b"nothing", "Project/Sheet.xlsx": (base / "inner.xlsx").read_bytes()})

    # each: a new path outside tests/ that no scan read, the gate's reason when one now does
    cases = {
        "a new text file with a forbidden name": ({"docs/new-note.md": f"About {NAME}.\n"}, "pseudonym"),
        "a new text file with a case folder's second name": ({"notes/case.md": f"See {FOLDER}.\n"}, "case-folder-name"),
        "a new text file with a 3-way apply's markers": ({"notes/merged.txt": MARKERS}, "conflict-markers"),
        "a new workbook with a participant's words": ({"demo/new.xlsx": ("sheet", ROWAN)}, "participant-words"),
        "a new zip with a forbidden name": ({"pack/copy.zip": ("zip", f"told by {NAME}".encode())}, "pseudonym"),
        "a new zip with a case folder's second name": ({"pack/folder.zip": ("zip", f"in {FOLDER}".encode())},
                                                       "case-folder-name"),
        "a new .idiograph holding a workbook with a participant's words":
            ({"pack/study.idiograph": ("project", ROWAN)}, "participant-words"),
        "a new .idiograph holding a workbook with a forbidden name":
            ({"pack/other.idiograph": ("project", f"{NAME} said it")}, "pseudonym"),
        "a new Word file with a forbidden name": ({"pack/report.docx": ("docx", NAME)}, "pseudonym"),
        # round 2 (the review): every readable suffix, a name Word splits, a part that will not read
        "a new script, a stylesheet and a drawing with a forbidden name":
            ({"static/x.js": f"const n = '{NAME}';\n", "static/y.css": f"/* {NAME} */\n",
              "static/z.svg": f"<text>{NAME}</text>\n"}, "pseudonym"),
        "a new .mjs, .typ and suffixless file with a forbidden name":
            ({"static/a.mjs": f"// {NAME}\n", "static/b.typ": f"= {NAME}\n", "static/tool": f"# {NAME}\n"}, "pseudonym"),
        "a new script with a case folder's second name": ({"static/c.js": f"// {FOLDER}\n"}, "case-folder-name"),
        "a new Word file with the forbidden name split across runs":
            ({"pack/split.docx": ("docxraw", "<w:p><w:r><w:t>Zorb</w:t></w:r><w:r><w:t>lax Quimby</w:t></w:r></w:p>")},
             "pseudonym"),
        "a new workbook with a part that will not read": ({"pack/broken.xlsx": ("corrupt", b"")}, "zip-unread"),
        # round 3 (the second review): a zip's member names, every readable member, a zip by its content,
        # tags out before entities, a UTF-16 text
        "a new .idiograph with a case folder's name as a member's path":
            ({"pack/named.idiograph": ("members", {f"Project/{FOLDER}/x.txt": b"nothing"})}, "case-folder-name"),
        "a new zip with a member named after the forbidden name":
            ({"pack/named.zip": ("members", {f"{NAME}.txt": b"nothing"})}, "pseudonym"),
        "a new zip holding an .html with the forbidden name":
            ({"pack/page.zip": ("members", {"notes.html": f"<p>{NAME}</p>".encode()})}, "pseudonym"),
        "a new zip holding a .py with the forbidden name":
            ({"pack/tool.zip": ("members", {"tool.py": f"# {NAME}\n".encode()})}, "pseudonym"),
        "a new zip holding a suffixless file with the forbidden name":
            ({"pack/readme.zip": ("members", {"README": f"{NAME}\n".encode()})}, "pseudonym"),
        "a new zip with a picture suffix and the forbidden name":
            ({"pack/disguised.png": ("members", {"word/document.xml": f"<w:t>{NAME}</w:t>".encode()})},
             "pseudonym"),
        "a new .xlsm with the forbidden name":
            ({"pack/macro.xlsm": ("members", {"xl/sharedStrings.xml": f"<si><t>{NAME}</t></si>".encode()})},
             "pseudonym"),
        "a new .odt with the forbidden name":
            ({"pack/letter.odt": ("members", {"content.xml": f"<text:p>{NAME}</text:p>".encode()})}, "pseudonym"),
        "a new Word file with the forbidden name between &lt; and &gt;":
            ({"pack/lt.docx": ("docxraw", f"<w:t>if a &lt; b then {NAME} said &gt; c</w:t>")}, "pseudonym"),
        "a new zip with a text holding the forbidden name between < and >":
            ({"pack/lt.zip": ("members", {"part.txt": f"x < y and {NAME} > z".encode()})}, "pseudonym"),
        # round 4 (the third review): a markup part's attribute values, which Word shows on hover and on a comment
        "a new Word file linking to a case folder, `%20` and all":
            ({"pack/link.docx": ("members", {"word/_rels/document.xml.rels":
                f'<Relationship Target="file:///Users/x/{FOLDER.replace(" ", "%20")}/notes.docx"/>'.encode()})},
             "case-folder-name"),
        "a new Word file with the forbidden name as a comment's author":
            ({"pack/comment.docx": ("members", {"word/comments.xml":
                f'<w:comment w:author="{NAME}"><w:p><w:t>fine</w:t></w:p></w:comment>'.encode()})}, "pseudonym"),
        "a new UTF-16 text file with the forbidden name":
            ({"notes/unicode.txt": ("bytes", ("\ufeff" + f"About {NAME}.\n").encode("utf-16-le"))}, "pseudonym"),
    }

    def lay(files: dict) -> list[str]:
        paths = []
        for rel, content in files.items():
            (repo / rel).parent.mkdir(parents=True, exist_ok=True)
            if isinstance(content, str):
                (repo / rel).write_text(content, encoding="utf-8")
            elif content[0] == "sheet":
                sheet(rel, content[1])
            elif content[0] == "zip":
                zipped(repo / rel, {"part.txt": content[1]})
            elif content[0] == "members":
                zipped(repo / rel, content[1])
            elif content[0] == "bytes":
                (repo / rel).write_bytes(content[1])
            elif content[0] == "docxraw":
                zipped(repo / rel, {"word/document.xml": content[1].encode()})
            elif content[0] == "corrupt":
                # a part's bytes changed after its checksum was made, beside a part that reads
                zipped(repo / rel, {"a.txt": b"nothing at all", "b.txt": b"bbbbbbbbbbbbbbbb"})
                data = (repo / rel).read_bytes().replace(b"bbbbbbbbbbbbbbbb", b"cccccccccccccccc")
                (repo / rel).write_bytes(data)
            elif content[0] == "docx":
                zipped(repo / rel, {"word/document.xml": f"<w:t>{content[1]}</w:t>".encode()})
            else:
                project(rel, content[1])
            paths.append(rel)
        return paths

    def clear(paths: list[str]) -> None:
        for rel in paths:
            (repo / rel).unlink(missing_ok=True)
        for sub in ("notes", "pack", "demo", "static"):
            shutil.rmtree(repo / sub, ignore_errors=True)

    for name, (files, reason) in cases.items():
        paths = lay(files)
        gated = last(run("--fast"), "VERIFY:")
        check(f"501: the gate refuses {name}, outside tests/ and untracked as a patch leaves it, reason={reason}",
              "VERIFY: RED" in gated and f"reason={reason}" in gated, gated)
        committed = last(run("--commit", "-m", "a new file", "--", *paths), "COMMIT:")
        check(f"501: ./commit refuses {name}, reason={reason}",
              committed == f"COMMIT: RED reason={reason}", committed)
        clear(paths)

    # The frozen index can hold a different zip from the file on disk, or the only copy.
    for rel, remove_disk in (("pack/staged.xlsx", False), ("pack/staged.png", False),
                             ("pack/staged.zip", True)):
        paths = lay({rel: ("zip", f"About {NAME}".encode())})
        git("add", "--", rel)
        if remove_disk:
            (repo / rel).unlink()
        else:
            lay({rel: ("zip", b"nothing")})
        out = run("--fast")
        gated = last(out, "VERIFY:")
        check("501: the staged zip is scanned even when its disk content differs or is absent",
              "VERIFY: RED" in gated and "reason=pseudonym" in gated and f"{rel} (staged)" in out,
              gated)
        git("reset", "-q", "HEAD", "--", rel)
        clear(paths)

    rel = "pack/staged-broken.zip"
    paths = lay({rel: ("corrupt", b"")})
    git("add", "--", rel)
    lay({rel: ("zip", b"nothing")})
    out = run("--fast")
    gated = last(out, "VERIFY:")
    check("501: an unreadable staged zip remains a problem when the disk copy is good",
          "reason=zip-unread" in gated and f"{rel} (staged)" in out, gated)
    git("reset", "-q", "HEAD", "--", rel)
    clear(paths)

    # round 4: the gate runs where there is no SIGHUP, as on Windows, where this area runs in CI too
    nohup = base / "nohup"
    nohup.mkdir(exist_ok=True)
    (nohup / "sitecustomize.py").write_text("import signal\nif hasattr(signal, 'SIGHUP'):\n    del signal.SIGHUP\n", encoding="utf-8")
    paths = lay({"docs/new-note.md": f"About {NAME}.\n"})
    gated = last(run("--fast", PYTHONPATH=str(nohup)), "VERIFY:")
    check("501: with no SIGHUP, as on Windows, the gate still runs and refuses a forbidden name",
          "VERIFY: RED" in gated and "reason=pseudonym" in gated, gated)
    committed = last(run("--commit", "-m", "a new file", "--", *paths, PYTHONPATH=str(nohup)), "COMMIT:")
    check("501: and ./commit too", committed == "COMMIT: RED reason=pseudonym", committed)
    clear(paths)

    # the same files with nothing forbidden in them are let through by both
    paths = lay({"docs/fine.md": "Nothing to see.\n", "demo/fine.xlsx": ("sheet", "Nothing of anyone here, only made up words"),
                 "pack/fine.zip": ("zip", b"nothing"), "pack/fine.idiograph": ("project", "Invented words alone.")})
    gated = last(run("--fast"), "VERIFY:")
    check("501: new files with nothing forbidden in them leave the gate GREEN", "VERIFY: GREEN" in gated, gated)
    committed = last(run("--commit", "-m", "fine", "--", *paths), "COMMIT:")
    check("501: and ./commit's own checks pass them, stopping only at the need for a GREEN full gate for code",
          committed == "COMMIT: RED reason=code-not-gated", committed)
    clear(paths)

    # a path the tree deleted is no longer read, and a modified tracked file still is
    (repo / "docs" / "base.md").write_text(f"{NAME}\n", encoding="utf-8")
    gated = last(run("--fast"), "VERIFY:")
    check("501: a tracked file changed to hold a forbidden name is still refused", "reason=pseudonym" in gated, gated)
    (repo / "docs" / "base.md").unlink()
    gated = last(run("--fast"), "VERIFY:")
    check("501: a tracked file the tree deleted is not read, and the gate is GREEN", "VERIFY: GREEN" in gated, gated)
    git("checkout", "--", "docs/base.md")

    # the zip reader and what ./commit lays out
    zipped(base / "deep.zip", {"a.txt": b"alpha"})
    levels = (base / "deep.zip").read_bytes()
    for depth in range(5):
        wrapper = base / f"wrap{depth}.zip"
        zipped(wrapper, {"inner.zip": levels, "note.txt": f"level {depth}".encode()})
        levels = wrapper.read_bytes()
    text = gate.zip_text(base / "wrap4.zip")
    check("501: a zip inside a zip is opened, as far as WORDS_ZIP_DEPTH",
          "level 4" in text and "level 3" in text and "level 1" in text
          and "level 0" not in text and "alpha" not in text, text.replace("\n", " "))
    zipped(base / "mixed.zip", {"a.txt": b"alpha here", "b.txt": b"bbbbbbbbbbbbbbbb"})
    (base / "mixed.zip").write_bytes((base / "mixed.zip").read_bytes().replace(b"bbbbbbbbbbbbbbbb", b"cccccccccccccccc"))
    read = getattr(gate, "zip_read", lambda src: ("", [], ""))
    got, problems, _ = read(base / "mixed.zip")
    check("501: a part that will not read is named as a problem and the others are still read",
          "alpha here" in got and problems, str(problems))
    check("501: a file that is no zip reads as a problem, never as clean",
          read(io.BytesIO(b"not a zip"))[1] and read(base / "inner.xlsx.missing")[1])
    reads = getattr(gate, "scan_reads", lambda rel: False)
    check("501: the snapshot reads known zip and text kinds without inspecting their first bytes",
          all(reads(p) for p in ("pack/a.zip", "demo/b.xlsx", "x/c.docx", "d.pptx", "e/f.idiograph",
                                          "docs/g.md", "static/h.js", "tests/i.bin"))
          and not any(reads(p) for p in ("static/a.png", "static/b.woff2", "docs/c.pdf")))

    # round 3: no more than WORDS_ZIP_TOTAL_MAX is read from one zip, zips inside it counted with it,
    # and the rest is a problem, never clean
    zipped(base / "small.zip", {"c.txt": b"c" * 3000})
    zipped(base / "big.zip", {"a.txt": b"a" * 3000, "inner.zip": (base / "small.zip").read_bytes()})
    cap = getattr(gate, "WORDS_ZIP_TOTAL_MAX", None)
    try:
        gate.WORDS_ZIP_TOTAL_MAX = 5000
        got, problems, _ = read(base / "big.zip")
    finally:
        gate.WORDS_ZIP_TOTAL_MAX = cap
    check("501: a zip with more in it than WORDS_ZIP_TOTAL_MAX, a zip inside it counted, is a problem, never clean",
          cap is not None and "a" * 3000 in got and "c" * 3000 not in got and problems, str(problems))

    # round 3: a link out of the tree, an untracked one into a study folder say, is not followed
    tree = base / "linktree"
    shutil.rmtree(tree, ignore_errors=True)
    tree.mkdir()
    (base / "outside.md").write_text(f"{NAME}\n", encoding="utf-8")
    (tree / "inside.md").write_text("fine\n", encoding="utf-8")
    try:
        (tree / "out.md").symlink_to(base / "outside.md")
        (tree / "in.md").symlink_to(tree / "inside.md")
    except OSError:  # Windows makes a link only with developer mode or as an administrator
        skip("501: the scans follow a link inside the tree and not one out of it",
             "links cannot be made on this machine")
    else:
        view = gate.View(root=tree, tracked=["inside.md", "out.md", "in.md"], staged={}, changed=[])
        labels = [label for label, _ in gate.scan_texts(view, view.tracked)]
        check("501: the scans follow a link inside the tree and not one out of it",
              labels == ["inside.md", "in.md"], str(labels))

    name_scan(gate, base, academy)


STAND_IN = '''import pathlib
import sys

root = pathlib.Path(sys.argv[sys.argv.index("--root") + 1])
lines = []
for path in sorted(root.rglob("*")):
    if path.is_file():
        for number, line in enumerate(path.read_text(errors="replace").splitlines(), 1):
            if "Zorblax" in line:
                lines.append(f"  {path.relative_to(root)}:{number}: {line.strip()}")
print("[filenames] 0 hit(s)")
print(f"[contents] {len(lines)} hit(s)")
print("\\n".join(lines))
sys.exit(1 if lines else 0)
'''
UNLISTED = '''import sys
print("[filenames] 0 hit(s)")
print("[contents] 2 hit(s)")
sys.exit(1)
'''


def name_scan(gate, base: Path, academy: Path) -> None:
    scan = base / "scan.py"
    scan.write_text(STAND_IN, encoding="utf-8")
    main = academy / "Pottery" / "Main Data"
    (main / "register.txt").write_text("a made-up register\n", encoding="utf-8")
    tree = base / "scantree"
    shutil.rmtree(tree, ignore_errors=True)
    tree.mkdir()
    for rel, text in {"a.md": "one Zorblax here\n", "b.md": "another Zorblax there\n", "c.md": "fine\n"}.items():
        (tree / rel).write_text(text, encoding="utf-8")
    view = gate.View(root=tree, tracked=[], staged={}, changed=[])
    kept = (gate.NAME_SCAN, gate.MAIN_DATA, gate.REGISTER_NAME, gate.LOCAL)
    gate.NAME_SCAN, gate.MAIN_DATA, gate.REGISTER_NAME = scan, main, "register.txt"

    def raw() -> str:
        return subprocess.run([sys.executable, str(scan), "--root", str(tree)], capture_output=True, text=True, encoding="utf-8").stdout

    def verdict(local: dict):
        gate.LOCAL = local
        return gate.check_name_scan(view)

    try:
        finder = getattr(gate, "name_scan_hits", None)
        prints, readable = finder(raw()) if finder else ([], False)
        check("501: the name scan tells its hits apart by a fingerprint, one for each, holding neither the file nor the text",
              len(prints) == 2 and len(set(prints)) == 2 and readable
              and not any(w in fp for fp in prints for w in ("Zorblax", "a.md", "b.md")), str(prints))

        ok, said, reason = verdict({"name_scan_known": prints})
        check("501: the hits all known, the run is GREEN and says how many are known", ok and "2 known, 0 new" in said, said)

        # a patch takes away one known non-leak and adds a real name: still two hits, as the count would have it
        (tree / "b.md").write_text("fine again\n", encoding="utf-8")
        (tree / "d.md").write_text("a new Zorblax\n", encoding="utf-8")
        ok, said, reason = verdict({"name_scan_known": prints})
        check("501: one known hit swapped for a new one is RED though the count is the same, reason real-name-leak",
              not ok and reason == "real-name-leak" and "1 new" in said and "1 known no longer found" in said, said)
        ok, said, reason = verdict({})
        check("501: and the old count alone would have passed it, as it did, saying that the list is not set up",
              ok and "counted only" in said and "name_scan_known" in said, said)

        # a known hit moves down the file, its line number changed: still the known one
        (tree / "d.md").unlink()
        (tree / "b.md").write_text("another Zorblax there\n", encoding="utf-8")
        (tree / "a.md").write_text("added above\none Zorblax here\n", encoding="utf-8")
        ok, said, reason = verdict({"name_scan_known": prints})
        check("501: a known hit at another line is still known", ok and "0 new" in said, said)

        # a hit more, a known list, the count under the baseline: new all the same
        (tree / "e.md").write_text("Zorblax again\n", encoding="utf-8")
        ok, said, reason = verdict({"name_scan_known": prints})
        check("501: a third hit is RED with the list, though the baseline would let it by",
              not ok and reason == "real-name-leak" and "1 new" in said, said)
        (tree / "e.md").unlink()

        # no list: the count, loudly, and over the baseline RED, and the run says the fingerprints to keep
        ok, said, reason = verdict({})
        check("501: with no list the gate counts as it did and prints the fingerprints to keep, never a name",
              ok and all(fp in said for fp in prints), said)
        for n in range(5):
            (tree / f"over{n}.md").write_text("Zorblax\n", encoding="utf-8")
        ok, said, reason = verdict({})
        check("501: and a count over the baseline is RED as it was", not ok and reason == "real-name-leak", said)
        for n in range(5):
            (tree / f"over{n}.md").unlink()

        # a scan whose hits cannot be told apart is no pass where a list is kept
        scan.write_text(UNLISTED, encoding="utf-8")
        ok, said, reason = verdict({"name_scan_known": prints})
        check("501: a scan that counts hits it does not list is RED with a list, reason name-scan-unread",
              not ok and reason == "name-scan-unread", said)
        ok, said, reason = verdict({})
        check("501: and with no list it is RED too, never counted as two, reason name-scan-unread",
              not ok and reason == "name-scan-unread", said)
        scan.write_text(STAND_IN, encoding="utf-8")
        ok, said, reason = verdict({"name_scan_known": []})
        check("501: an empty list is a list: every hit is new", not ok and reason == "real-name-leak" and "2 new" in said,
              said)

        # round 2: with a list kept, a scan that crashes or prints another format is RED, never GREEN
        for what, text in (("crashes", "raise RuntimeError('boom')\n"),
                           ("prints other headings", "import sys\nprint('Filenames: 0 hits')\n"
                            "print('Contents: 2 hits')\nprint('  a.md:1: one')\nprint('  b.md:1: two')\nsys.exit(1)\n"),
                           ("prints nothing and exits 1", "import sys\nsys.exit(1)\n"),
                           ("exits 1 with no hit", "import sys\nprint('[filenames] 0 hit(s)')\n"
                            "print('[contents] 0 hit(s)')\nsys.exit(1)\n")):
            scan.write_text(text, encoding="utf-8")
            ok, said, reason = verdict({"name_scan_known": prints})
            check(f"501: a name scan that {what} is RED when a list is kept, reason name-scan-unread",
                  not ok and reason == "name-scan-unread", said[:200])
            # round 3: with no list, as every gate runs until the list is made, RED all the same
            ok, said, reason = verdict({})
            check(f"501: a name scan that {what} is RED with no list kept too, reason name-scan-unread",
                  not ok and reason == "name-scan-unread", said[:200])
        scan.write_text("import os, signal\nprint('[filenames] 0 hit(s)')\nos.kill(os.getpid(), getattr(signal, 'SIGKILL', signal.SIGTERM))\n", encoding="utf-8")
        ok, said, reason = verdict({})
        check("501: a name scan that is killed is RED with no list kept, reason name-scan-unread",
              not ok and reason == "name-scan-unread", said[:200])

        # the hits' fingerprints are the same from one snapshot to the next, whatever folder it is in
        scan.write_text(STAND_IN.replace("{path.relative_to(root)}", "{path}"), encoding="utf-8")
        trees = []
        for name in ("snap-one", "snap-two"):
            other = base / name / "tree"
            shutil.rmtree(other.parent, ignore_errors=True)
            other.mkdir(parents=True)
            (other / "a.md").write_text("one Zorblax here\n", encoding="utf-8")
            (other / "b.md").write_text("another Zorblax there\n", encoding="utf-8")
            trees.append(gate.View(root=other, tracked=[], staged={}, changed=[]))
        gate.LOCAL = {}
        ok1, said1, _ = gate.check_name_scan(trees[0])
        listed = [fp for fp in re.findall(r"[0-9a-f]{24}", said1)]
        gate.LOCAL = {"name_scan_known": listed}
        ok2, said2, reason2 = gate.check_name_scan(trees[1])
        check("501: the fingerprints do not hold the snapshot's folder, so a second run in another folder matches the first",
              len(listed) == 2 and ok2 and "0 new" in said2, said2[:200])
    finally:
        gate.NAME_SCAN, gate.MAIN_DATA, gate.REGISTER_NAME, gate.LOCAL = kept
