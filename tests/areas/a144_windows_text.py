from __future__ import annotations

import ast
import contextlib
import inspect
import io
import json
import os
import sys
from pathlib import Path

from . import support
from .support import TOOL, check, slashed, suite_files

# each file scanned once for both scans, its finds kept with whether a newline alone is their reason (sped up
# 18 October, testreview3, and 2 November, testspeed: once a file, not once a scan)
_SCANNED: dict[str, list[tuple[int, str, bool]]] = {}


def leaning(path: Path, newline: bool = False) -> list[tuple[int, str]]:
    """Each call in a Python file that leans on the system's code page, by line: a file opened, read
    or written as text with no encoding named, a binary mode aside, or a program's output read as
    text with none. With `newline`, each file written as text with no newline named as well, since
    Windows then turns every line end into two characters. A call handing on `**kw` is its caller's
    to decide (14 October)."""
    key = str(Path(path).resolve())
    if key not in _SCANNED:
        _SCANNED[key] = _scan(Path(path))
    return [(n, why) for n, why, newline_only in _SCANNED[key] if newline or not newline_only]


def _scan(path: Path) -> list[tuple[int, str, bool]]:
    """Every find of `leaning` in one file, each with whether it is a write with no newline alone."""
    programs = ("run", "Popen", "check_output", "call", "check_call")
    value = lambda node: node.value if isinstance(node, ast.Constant) else None
    out = []
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if not isinstance(node, ast.Call):
            continue
        f = node.func
        name = f.id if isinstance(f, ast.Name) else (f.attr if isinstance(f, ast.Attribute) else "")
        owner = f.value.id if isinstance(f, ast.Attribute) and isinstance(f.value, ast.Name) else ""
        given = {k.arg: k.value for k in node.keywords}
        if None in given:
            continue
        named = "encoding" in given
        mode, why = None, None
        if name == "open" and owner not in ("os", "webbrowser", "zipfile", "tarfile"):
            at = 1 if isinstance(f, ast.Name) else 0
            held = node.args[at] if len(node.args) > at else given.get("mode")
            mode = "r" if held is None else value(held)
            if isinstance(mode, str) and "b" not in mode and not named and len(node.args) < at + 3:
                why = "opened as text"
        elif name == "fdopen" and owner == "os":
            held = node.args[1] if len(node.args) > 1 else given.get("mode")
            mode = "r" if held is None else value(held)
            if isinstance(mode, str) and "b" not in mode and not named:
                why = "opened as text"
        elif name == "read_text" and isinstance(f, ast.Attribute) and not node.args and not named:
            why = "read as text"
        elif name == "write_text" and isinstance(f, ast.Attribute):
            mode = "w"
            if len(node.args) < 2 and not named:
                why = "written as text"
        elif name in programs and value(given.get("text", given.get("universal_newlines"))) is True and not named:
            why = "a program's output read as text"
        if why:
            out.append((node.lineno, why, False))
        elif isinstance(mode, str) and "b" not in mode and any(c in mode for c in "wax+") and "newline" not in given:
            out.append((node.lineno, "written with no newline", True))
    return out


def saves_held(base: Path, server_mod) -> None:
    """The review of idg-1wlu, and idg-djkg: a file a save is built on that is held, refused or not UTF-8 is never
    taken as empty and written over; a move nothing needs is not waited on under a lock; a refused save leaves no
    temporary file; and the settings are read, changed and written under one lock."""
    import subprocess
    import threading
    import time
    import board_history
    import idiograph_routes as routes
    import names
    import presence
    import project_pack
    import sift
    import sift_ai
    import sift_search
    import team
    import team_board
    import team_sync
    import transport
    import folder_transport
    import mcp_server

    base.mkdir(parents=True, exist_ok=True)
    real_replace, real_bytes, real_text = os.replace, Path.read_bytes, Path.read_text

    @contextlib.contextmanager
    def held(name: str, seconds: float):
        """What Windows does while another program holds a file shut: reads of it and moves over it refused."""
        until = time.monotonic() + seconds

        def busy(path):
            return Path(path).name == name and time.monotonic() < until

        def read_bytes(self):
            if busy(self):
                raise PermissionError(13, "Access is denied")
            return real_bytes(self)

        def read_text(self, *a, **k):
            if busy(self):
                raise PermissionError(13, "Access is denied")
            return real_text(self, *a, **k)

        def replace(src, dst):
            if busy(dst):
                raise PermissionError(13, "Access is denied")
            return real_replace(src, dst)

        os.replace, Path.read_bytes, Path.read_text = replace, read_bytes, read_text
        try:
            yield
        finally:
            os.replace, Path.read_bytes, Path.read_text = real_replace, real_bytes, real_text

    def refused(save) -> bool:
        try:
            save()
        except Exception:
            return True
        return False

    kept = (server_mod.CONFIG_PATH, server_mod.STATE_PATH, server_mod.STATE_MEMORY, server_mod.ROOT_OVERRIDE)
    try:
        config = base / "config.json"
        server_mod.CONFIG_PATH, server_mod.STATE_PATH = config, base / "state.json"
        server_mod.STATE_MEMORY = server_mod.ROOT_OVERRIDE = None
        root = base / "project"
        root.mkdir()
        start = {"projects": [{"root": str(root)}], "interviewer": "Sam", "appearance": "dark"}

        def settings():
            return json.loads(real_text(config, encoding="utf-8"))

        def fresh():
            config.write_text(json.dumps(start, indent=2) + "\n", encoding="utf-8", newline="\n")

        lost = []
        for label, save in (("keys", lambda: server_mod.write_config_keys({"appearance": "light"})),
                            ("appearance", lambda: server_mod.api_settings({"appearance": "light"})),
                            ("formats", lambda: server_mod.api_settings({"formats": {"date": ""}})),
                            ("whole", lambda: server_mod.api_settings({"interviewer": "Sam", "quit_when_closed": True})),
                            ("name", lambda: server_mod.note_project_name(root, "Juno"))):
            fresh()
            with held("config.json", 0.4):
                refused(save)
            if (settings().get("projects") or [{}])[0].get("root") != str(root) or settings().get("interviewer") != "Sam":
                lost.append((label, settings()))
        check("144: settings held shut as a save starts are never taken as empty: every other setting is kept",
              not lost, str(lost))
        wrong = []
        for label, raw, hold in (("held for good", None, 60), ("not UTF-8", b'{"interviewer": "Sam \xff"}', 0)):
            fresh()
            if raw:
                config.write_bytes(raw)
            before = real_bytes(config)
            for save in (lambda: server_mod.write_config_keys({"appearance": "light"}),
                         lambda: server_mod.api_settings({"quit_when_closed": True})):
                with held("config.json", hold):
                    said = refused(save)
                if not said or real_bytes(config) != before:
                    wrong.append((label, said, real_bytes(config)))
        check("144: a save over settings that stay refused, or are not UTF-8, is refused, the file as it was",
              not wrong, str(wrong))

        # the other files a save is built on
        state = server_mod.STATE_PATH
        state.write_text('{"recent": [{"path": "kept"}]}\n', encoding="utf-8", newline="\n")
        with held("state.json", 0.4):
            refused(lambda: routes.keep_written({"a": 1}))
        project = root / server_mod.PROJECT_FILE
        project.write_text('{"name": "Kept", "research_question": "Why?"}\n', encoding="utf-8", newline="\n")
        with held(project.name, 0.4):
            refused(lambda: routes.write_archived(root, True))
        entry = names.clean_entry({"real": ["Hollis"], "to": "Ivy"})
        names.save_at(root, [entry])
        with held(names.FILE, 0.4):
            refused(lambda: names.save_at(root, names.load_at(root) + [names.clean_entry({"real": ["Bea"], "to": "Elk"})]))
        screening = base / "screening"
        screening.mkdir()
        (screening / "screening.csv").write_text("rec_id,title,abstract\nE1,A title,An abstract\n",
                                                 encoding="utf-8", newline="\n")
        (screening / sift.SETTINGS_NAME).write_text('{"prompt": "Mine"}\n', encoding="utf-8", newline="\n")
        with held(sift.SETTINGS_NAME, 0.4):
            refused(lambda: sift_ai.save_settings(screening, ai_proposals=True))
        numbers = sift_search.runs_path(base / "review")
        (numbers / "2026-01-01").mkdir(parents=True)
        (numbers / sift_search.NUMBERS_NAME).write_text('{"gone": 7}\n', encoding="utf-8", newline="\n")
        with held(sift_search.NUMBERS_NAME, 0.4):
            refused(lambda: sift_search.keep_numbers(base / "review"))
        presence.id_path().write_text('{"id": "0123456789abcdef"}\n', encoding="utf-8", newline="\n")
        presence._ID[0] = None
        with held(presence.id_path().name, 0.4):
            presence.install_id()
        got = {"state": real_text(state, encoding="utf-8").count("kept"),
               "project": json.loads(real_text(project, encoding="utf-8")).get("research_question"),
               "names": len(names.load_at(root)),
               "sift": json.loads(real_text(screening / sift.SETTINGS_NAME, encoding="utf-8")).get("prompt"),
               "numbers": json.loads(real_text(numbers / sift_search.NUMBERS_NAME, encoding="utf-8")).get("gone"),
               "id": json.loads(real_text(presence.id_path(), encoding="utf-8")).get("id")}
        on = list(routes.nudges_mod.CHECKS[:2])
        server_mod.CONFIG_PATH.write_text(json.dumps({"nudges": {c: True for c in on}}) + "\n", encoding="utf-8",
                                          newline="\n")
        project.write_text('{"name": "Kept"}\n', encoding="utf-8", newline="\n")
        with held(server_mod.CONFIG_PATH.name, 0.4):
            refused(lambda: routes.write_nudges(root, {routes.nudges_mod.CHECKS[2]: False}))
        kept_on = json.loads(real_text(project, encoding="utf-8")).get("nudges")
        check("144: a project's nudges changed one at a time, the settings they come from held shut a moment, keep "
              "the others that were on", kept_on == on, str(kept_on))
        check("144: the recent list, the project file, the names list, a screening's settings, the run numbers and the "
              "install's id, held shut as a save starts, keep what they held",
              got == {"state": 1, "project": "Why?", "names": 2, "sift": "Mine", "numbers": 7, "id": "0123456789abcdef"},
              str(got))

        # moves nothing needs are given a short wait, or none, in all
        def timed(do) -> float:
            at = time.monotonic()
            refused(do)
            return round(time.monotonic() - at, 2)

        def no(src, dst):
            raise PermissionError(13, "Access is denied")

        history = base / "x.history"
        history.mkdir()
        (history / "superseded").mkdir()
        chunks = [f"c{i}.json" for i in range(4)]
        for name in chunks:
            (history / name).write_text("{}", encoding="utf-8", newline="\n")
        steps = []
        for i in range(4):
            (base / f"moved{i}").write_text("x", encoding="utf-8", newline="\n")
            steps.append(("move", base / f"was{i}", base / f"moved{i}"))
        import agent_changes
        fresh()
        spent = {}
        os.replace = no
        try:
            spent["supersede"] = timed(lambda: board_history.supersede(history, chunks))
            spent["name"] = timed(lambda: server_mod.note_project_name(root, "Juno"))
            spent["unrename"] = timed(lambda: routes.unrename(steps, []))
            spent["move_forward"] = timed(lambda: agent_changes.move_forward([(s[2], s[1]) for s in steps]))
            for name in chunks:
                (history / name).unlink(missing_ok=True)
                (history / "superseded" / name).write_text("{}", encoding="utf-8", newline="\n")
            spent["restore"] = timed(lambda: board_history.restore_all(history, chunks))
        finally:
            os.replace = real_replace
        check("144: History chunks put aside and a project's name are never waited on, and a put-back of many files "
              "waits 2 seconds or so in all, never 2 for each",
              spent["supersede"] < 0.5 and spent["name"] < 0.5
              and all(spent.get(k, 99) < 3.5 for k in ("unrename", "move_forward", "restore")), str(spent))

        # a refused save leaves no temporary file, the writers each tried
        def broken(src, dst):
            raise OSError(5, "refused")

        desk = base / "writers"
        desk.mkdir()
        (desk / "claude.json").write_text("{}", encoding="utf-8", newline="\n")
        (desk / team_sync.team_mod.LOG_DIR).mkdir()
        kept_device = team.DEVICE_PATH
        team.DEVICE_PATH = str(desk / "device.json")
        server_mod.CONFIG_PATH = desk / "config.json"
        loop = transport.Loopback("dev", desk / "loop")
        made = []

        def keeping(src, dst):
            made.append((Path(dst).name, os.stat(src).st_mode & 0o777))
            raise OSError(5, "refused")

        os.replace = keeping
        try:
            for save in (lambda: names.save_at(desk, [entry]), lambda: team.save_device_file({"device": {}}),
                         lambda: team.write_team(desk, {}), lambda: team_board.write_ledger(desk, {}),
                         lambda: team_sync.save_state(desk, {}), lambda: team_sync.write_out(desk, []),
                         lambda: team_sync.write_kept(desk / "kept", b"x"), lambda: presence.install_id(),
                         lambda: presence.write(desk, ident="abc"),
                         lambda: folder_transport.write_new(desk / "new", b"x"),
                         lambda: loop.put_blob("p", "b" * 16, b"x"),
                         lambda: mcp_server.add_to_desktop({"command": "x"}, desk / "claude.json"),
                         lambda: server_mod.save_json(desk / "p.json", {})):
                presence._ID[0] = None
                refused(save)
        finally:
            os.replace = real_replace
            team.DEVICE_PATH = kept_device
            server_mod.CONFIG_PATH = config
        stray = sorted(str(p.relative_to(desk)) for p in desk.rglob("*") if p.is_file() and "tmp" in p.name)
        check("144: every writer refused its move leaves no temporary file, and the device keys' one is its owner's alone",
              not stray and len(made) >= 13 and dict(made).get("device.json") == (0o600 if os.name != "nt" else 0o666),
              str((stray, made)))
        leftovers = [".idiograph-names.tmp", ".idiograph-names.json.0a1b2c3d.tmp", ".team.json.0a1b2c3d.tmp", ".idiograph-names.json.0a1b2c3d.restore",
                     ".idiograph-project.json.names", "idiograph-project.tmp"]
        for name in leftovers:
            (desk / name).write_text("real names", encoding="utf-8", newline="\n")
        packed = [rel for _p, rel in project_pack.project_files(desk) if rel in leftovers]
        check("144: Send a project never packs a temporary file a save left behind", not packed, str(packed))

        # idg-djkg: two saves at once keep both changes, two threads and two processes
        server_mod.CONFIG_PATH = config

        def slow(src, dst):
            time.sleep(0.3)
            return real_replace(src, dst)

        both = []
        for other in (lambda: server_mod.write_config_keys({"language": "es"}),
                      lambda: server_mod.api_settings({"quit_when_closed": True})):
            fresh()
            os.replace = slow
            try:
                one = threading.Thread(target=lambda: server_mod.write_config_keys({"interviewer": "Ada"}))
                two = threading.Thread(target=other)
                one.start()
                time.sleep(0.05)
                two.start()
                one.join(20)
                two.join(20)
            finally:
                os.replace = real_replace
            got = settings()
            both.append((got.get("interviewer"), got.get("language") == "es" or got.get("quit_when_closed") is True))
        check("144: two saves of the settings at once keep both changes", both == [("Ada", True)] * 2, str(both))
        fresh()
        code = ("import sys, time; sys.path.insert(0, sys.argv[1]); import boot, server; "
                "server.CONFIG_PATH = __import__('pathlib').Path(sys.argv[2])\n"
                "with server.settings_held():\n"
                "    print('held', flush=True); time.sleep(1.0); server.write_config_keys({'language': 'es'})\n")
        child = subprocess.Popen([sys.executable, "-c", code, str(support.TOOL), str(config)], stdout=subprocess.PIPE,
                                 stderr=subprocess.STDOUT, text=True, encoding="utf-8")
        try:
            said = child.stdout.readline().strip()
            server_mod.write_config_keys({"interviewer": "Ada"})
        finally:
            out = child.communicate(timeout=60)[0]
        got = settings()
        check("144: a save waits for another process's save of the settings and keeps its change",
              said == "held" and (got.get("interviewer"), got.get("language")) == ("Ada", "es"),
              str((said, out, got)))
    finally:
        server_mod.CONFIG_PATH, server_mod.STATE_PATH, server_mod.STATE_MEMORY, server_mod.ROOT_OVERRIDE = kept


def launch_and_kept(base: Path, server_mod) -> None:
    """The second review of idg-1wlu: nothing about the settings stops an app opening; the recent list is a nicety,
    skipped and left as it is when it cannot be read or written; and settings that are not JSON are kept beside
    before a save writes over them."""
    import threading
    import time
    import idiograph_routes as routes
    import sift_routes
    import trace_routes

    base.mkdir(parents=True, exist_ok=True)
    kept = (server_mod.CONFIG_PATH, server_mod.STATE_PATH, server_mod.STATE_MEMORY, server_mod.ROOT_OVERRIDE)
    try:
        config, state = base / "config.json", base / "state.json"
        server_mod.CONFIG_PATH, server_mod.STATE_PATH = config, state
        server_mod.STATE_MEMORY = server_mod.ROOT_OVERRIDE = None
        theirs = base / "theirs.json"
        theirs.write_text('{"appearance": "light"}\n', encoding="utf-8", newline="\n")
        sources = {"config": theirs, "state": base / "theirs-state.json", "env": None, "base": base}

        @contextlib.contextmanager
        def shut(name: str, reads: bool = True):
            """A file another program holds shut: moves over it refused, and with `reads` reads of it too."""
            real = os.replace, Path.read_bytes, Path.read_text

            def refuse(path):
                if Path(path).name == name:
                    raise PermissionError(13, "Access is denied")

            os.replace = lambda a, b: refuse(b) or real[0](a, b)
            if reads:
                Path.read_bytes = lambda self: refuse(self) or real[1](self)
                Path.read_text = lambda self, *a, **k: refuse(self) or real[2](self, *a, **k)
            try:
                yield
            finally:
                os.replace, Path.read_bytes, Path.read_text = real

        def start() -> str:
            began = time.monotonic()
            try:
                server_mod.first_start_copy("sift", config, sources, own_env=base / ".env", own_base=base)
            except Exception as exc:
                return type(exc).__name__
            return "" if time.monotonic() - began < 8 else "slow"

        lock = base / ".config.json.lock"
        got = {}
        lock.mkdir()
        got["a lock that cannot be opened"] = start()
        lock.rmdir()
        taken, free = threading.Event(), threading.Event()

        def hold():
            with server_mod.settings_held(config):
                taken.set()
                free.wait(30)

        other = threading.Thread(target=hold)
        other.start()
        taken.wait(5)
        got["a lock another run holds"] = start()
        free.set()
        other.join()
        config.write_bytes(b"\xff\xfe")
        got["settings that are not UTF-8"] = start()
        config.unlink()
        state.write_bytes(b'{"recent": []}')
        with shut(state.name):
            got["a recent list held shut"] = start()
        copied = config.exists() and json.loads(config.read_text(encoding="utf-8")).get("appearance")
        check("144: a first start over a lock that cannot be had, or a file that cannot be read, raises nothing and "
              "does not hang, and a recent list held shut is left while the settings are still copied",
              not any(got.values()) and copied == "light" and state.read_bytes() == b'{"recent": []}',
              str((got, copied)))

        folder = base / "work" / "P1 - Ann"
        folder.mkdir(parents=True)
        opens = (("open", lambda: routes.remember(folder / "a.xlsx"), lambda: True),
                 ("review", lambda: sift_routes.remember_review(folder, ""),
                  lambda: sift_routes.kept_review(folder) is not None),
                 ("trace", lambda: trace_routes.remember_trace(folder, ""),
                  lambda: trace_routes.kept_trace(folder) is not None))

        def copies() -> list[bytes]:
            return [p.read_bytes() for p in base.glob("state.damaged-*.json")]

        got = {}
        for what, do, listed in opens:
            state.write_bytes(b'{"recent": []}')
            try:
                with shut(state.name):
                    do()
                got[what] = state.read_bytes() == b'{"recent": []}' and listed() and not copies()
            except Exception as exc:
                got[what] = type(exc).__name__
        check("144: an open goes on when the recent list is held shut, the list left as it was, and Sift and Trace "
              "hold what was opened for this run", all(v is True for v in got.values()), str(got))

        moved = []
        real_guard, real_move = server_mod.trash_guard, server_mod.trash_move
        server_mod.trash_guard = lambda at, *a, **k: Path(at)
        server_mod.trash_move = lambda at, *a, **k: moved.append(at) or ""
        got = {}
        try:
            for app, api in (("sift", sift_routes.api_sift_review), ("trace", trace_routes.api_trace_project)):
                try:
                    with shut(state.name):
                        api({"op": "forget", "folder": str(folder), "trash": True})
                    got[app] = "not refused"
                except Exception:
                    got[app] = list(moved)
            
        finally:
            server_mod.trash_guard, server_mod.trash_move = real_guard, real_move
        check("144: Remove with Trash ticked, the list held shut, is refused with no folder moved",
              got == {"sift": [], "trace": []}, str(got))
        sift_routes.UNLISTED.clear()
        trace_routes.UNLISTED.clear()

        got = {}
        for label, broken in (("not UTF-8", b"\xff\xfe"), ("not JSON", b'{"recent": ['), ("zeroed", b"\0" * 64)):
            for what, do, listed in opens:
                for old in base.glob("state.damaged-*.json"):
                    old.unlink()
                state.write_bytes(broken)
                try:
                    do()
                    written = isinstance(json.loads(state.read_text(encoding="utf-8")), dict)
                    got[f"{what}, {label}"] = written and listed() and copies() == [broken]
                except Exception as exc:
                    got[f"{what}, {label}"] = type(exc).__name__
                sift_routes.UNLISTED.clear()
                trace_routes.UNLISTED.clear()
        check("144: a damaged recent list is kept beside and written afresh, the opened one in it",
              all(v is True for v in got.values()), str(got))

        import boot
        import i18n
        import locks
        real_roots, got = i18n.ROOTS, {}
        try:
            for app in ("idiograph", "sift", "trace"):
                i18n.ROOTS = lambda app=app: boot.roots([app])
                got[app] = str(locks.damaged(state))
        finally:
            i18n.ROOTS = real_roots
        check("144: the refusal that names a damaged file is words in all three apps, never a key",
              all(v.startswith("state.json ") for v in got.values()), str(got))

        root = base / "project"
        (root / "P1 - Ann").mkdir(parents=True)
        (root / server_mod.PROJECT_FILE).write_text('{"name": "Kept"}\n', encoding="utf-8", newline="\n")
        state.write_bytes(b'{"recent": []}')
        try:
            with shut(state.name):
                done = routes.rename_case(root, root / "P1 - Ann", "Bea", False, server_mod.config())
            said = done.get("case")
        except Exception as exc:
            said = f"{type(exc).__name__}: {exc}"
        check("144: a rename that finishes with a recent list held shut says it renamed",
              "Bea" in str(said) and "Error" not in str(said) and state.read_bytes() == b'{"recent": []}', str(said))

        def aside() -> list[bytes]:
            return sorted(p.read_bytes() for p in base.glob("config.damaged-*.json"))

        damaged = [b'{"interviewer": "Ada",', b'{"interviewer": "Bea",', b'["Cy"]']
        config.write_bytes(damaged[0])
        server_mod.write_config_keys({"appearance": "light"})
        config.write_bytes(damaged[1])
        server_mod.write_config_keys({"appearance": "light"})
        config.write_bytes(damaged[2])
        try:
            server_mod.api_settings({"interviewer": "Sam", "work_in_rounds": True})
        except Exception:
            pass
        check("144: settings that are not JSON are each kept beside, none over another, before a save writes over "
              "them", aside() == sorted(damaged), str(aside()))

        def no_room(path, mode="r", *a, **k):
            if "damaged-" in str(path):
                raise OSError(28, "No space left on device")
            return open(path, mode, *a, **k)

        config.write_bytes(damaged[0] + b" ")
        server_mod.open = no_room
        try:
            server_mod.write_config_keys({"appearance": "light"})
            refused = False
        except Exception:
            refused = True
        finally:
            del server_mod.open
        check("144: settings that are not JSON and cannot be kept beside are not written over",
              refused and config.read_bytes() == damaged[0] + b" ", str((refused, config.read_bytes())))

        config.write_bytes(b'\xef\xbb\xbf{"interviewer": "Ada"}\n')
        before = len(aside())
        read = server_mod.saved_config().get("interviewer")
        server_mod.write_config_keys({"appearance": "light"})
        after = server_mod.saved_config()
        check("144: settings with a byte order mark are simply read, and a save keeps them",
              (read, after.get("interviewer"), after.get("appearance"), len(aside())) == ("Ada", "Ada", "light", before),
              str((read, after)))

        for old in base.glob("config.damaged-*.json"):
            old.unlink()
        for _ in range(3):
            config.write_bytes(damaged[0])
            with shut(config.name, reads=False):
                try:
                    server_mod.write_config_keys({"appearance": "light"}, wait=0.2)
                except OSError:
                    pass
        check("144: damaged settings whose save keeps being refused are copied beside once, not at every try",
              aside() == [damaged[0]], str(aside()))
        for old in base.glob("config.damaged-*.json"):
            old.unlink()
        config.write_bytes(damaged[1])
        os.chmod(config, 0o600)
        server_mod.write_config_keys({"appearance": "light"})
        modes = [p.stat().st_mode & 0o777 for p in base.glob("config.damaged-*.json")]
        check("144: the copy of damaged settings takes the file's own mode",
              modes == [0o600] or os.name == "nt", str([oct(m) for m in modes]))
    finally:
        server_mod.CONFIG_PATH, server_mod.STATE_PATH, server_mod.STATE_MEMORY, server_mod.ROOT_OVERRIDE = kept
        sift_routes.UNLISTED.clear()            # what this run could not list, never another area's
        trace_routes.UNLISTED.clear()


def test_windows_text(scratch):
    print("\n144. Windows, 14 October: nothing read or written in the system's code page, every file the app writes "
          "the same on any system, a path on the screen with either system's separators, Restart starting the "
          "server anew where a program cannot run again in one process, and the suite's own readings")
    import ntpath
    import posixpath
    import subprocess
    import app_folders
    import cli
    import make_demo
    import mcp_server
    import server as server_mod

    app_files = support.code_files("*.py") + sorted(support.source("packaging").glob("*.py"))

    # ── A. the scan, tried first on a made-up file holding each kind of call
    sample = scratch / "leaning-sample.py"
    sample.write_text(
        "import subprocess\nfrom pathlib import Path\n"
        "a = open('notes.txt')\n"
        "b = open('notes.bin', 'rb')\n"
        "c = Path('notes.txt').read_text()\n"
        "Path('notes.txt').write_text('kept', encoding='utf-8')\n"
        "subprocess.run(['node', 'check.js'], capture_output=True, text=True)\n"
        "subprocess.run(['node', 'check.js'], capture_output=True)\n"
        "open('notes.txt', 'w', encoding='utf-8', newline='\\n')\n"
        "subprocess.run(['node', 'check.js'], capture_output=True, text=True, encoding='utf-8')\n",
        encoding="utf-8")
    found, found_nl = leaning(sample), leaning(sample, newline=True)
    check("144: the scan finds a text open, a read and a program's output read with no encoding, a write with no newline, "
          "and passes a binary open, a named encoding and bytes",
          [n for n, _ in found] == [3, 5, 7] and sorted(n for n, _ in found_nl) == [3, 5, 6, 7], f"{found} {found_nl}")

    # ── B. the app's source, and the suite's
    offenders = [f"{p.name}:{n} {why}" for p in app_files for n, why in leaning(p)]
    check("144: every file the app's Python opens, reads or writes as text names its encoding, a binary mode aside, and "
          "so does every program's output it reads",
          not offenders and len(app_files) > 30, str(offenders[:6]))
    unsaid = [f"{p.name}:{n} {why}" for p in support.code_files("*.py") for n, why in leaning(p, newline=True)]
    check("144: every file the app writes names its newline too, so a case's files come out byte for byte the same "
          "on Windows as on a Mac",
          not unsaid, str(unsaid[:6]))
    suite_said = [f"{p.name}:{n} {why}" for p in suite_files() for n, why in leaning(p)]
    check("144: the suite reads node's output, every other program's and every file as UTF-8, never in the system's "
          "code page",
          not suite_said, str(suite_said[:6]))

    # ── C. a run under a code page that is not UTF-8: Windows's own there, a Latin one here where the system has it
    words = "Hold \u2325 \u2192 Mornings \u00b7 first \u2026 Revue \u00c9mue \u2013 done"
    # every word of the child's program in ASCII escapes, so nothing of it rides on how the code page reads
    # its arguments
    snippet = ("import json, locale, sys\n"
               f"sys.path.insert(0, {ascii(str(TOOL))})\n"
               "import boot\nboot.setup()\nimport app_folders, server\n"
               "from pathlib import Path\n"
               f"words, at = {ascii(words)}, Path({ascii(str(scratch / 'locale-144.json'))})\n"
               "server.save_json(at, {'w': words})\n"
               "back = server.load_json(at, {}).get('w') == words\n"
               "app_folders.utf8_streams()\n"
               "print(json.dumps({'code page': locale.getencoding(), 'back': back, 'lf': b'\\r' not in at.read_bytes()}))\n"
               "print(words)\n")
    env = {k: v for k, v in os.environ.items() if k not in ("PYTHONIOENCODING", "PYTHONUTF8", "LC_ALL", "LC_CTYPE", "LANG")}
    if os.name != "nt":
        env.update(LC_ALL="en_US.ISO8859-1", LANG="en_US.ISO8859-1")
    ran = subprocess.run([sys.executable, "-c", snippet], capture_output=True, env=env, timeout=60)
    lines = ran.stdout.decode("utf-8", errors="replace").splitlines()
    facts = json.loads(lines[0]) if lines and lines[0].startswith("{") else {}
    check("144: under a code page that is not UTF-8 the app's JSON reads back what it wrote, its lines ending in LF, "
          "and its output to a pipe is UTF-8",
          ran.returncode == 0 and facts.get("back") is True and facts.get("lf") is True and lines[1:] == [words],
          f"{facts} {ran.stderr.decode('utf-8', errors='replace')[-200:]}")

    class Stream:
        def __init__(self, tty):
            self.tty, self.asked = tty, None

        def isatty(self):
            return self.tty

        def reconfigure(self, **how):
            self.asked = how

    pipe, console = Stream(False), Stream(True)
    held = sys.stdout, sys.stderr
    sys.stdout, sys.stderr = pipe, console
    try:
        app_folders.utf8_streams()
    finally:
        sys.stdout, sys.stderr = held
    import cli
    cli_main = inspect.getsource(cli.script)
    check("144: a pipe or a file gets UTF-8 and a console keeps its own, in the command line, the MCP server and the server",
          pipe.asked == {"encoding": "utf-8", "errors": "replace"} and console.asked is None
          and "app_folders.utf8_streams()" in cli_main and "app_folders.utf8_streams()" in inspect.getsource(mcp_server.main)
          and "app_folders.utf8_streams()" in inspect.getsource(server_mod.main))

    # ── D. a path on the screen, in either system's separators
    folder = "P3 - Wren" + "-" + "Example"
    win = ntpath.join("C:\\Users\\Kim Example", "Studies", folder, "Working", "Wren - All Experiential Statements.csv")
    mac = posixpath.join("/Users/kim", "Studies", folder, "Working", "Wren - All Experiential Statements.csv")
    check("144: a path on the screen shows the case folder by its pseudonym at Windows's backslashes as at a Mac's "
          "slashes, each separator as the system wrote it",
          server_mod.display_path(win) == "C:\\Users\\Kim Example\\Studies\\P3 - Wren\\Working\\Wren - All Experiential Statements.csv"
          and server_mod.display_path(mac) == "/Users/kim/Studies/P3 - Wren/Working/Wren - All Experiential Statements.csv"
          and slashed(server_mod.display_path(win)).endswith("/P3 - Wren/Working/Wren - All Experiential Statements.csv"))

    # ── E. Restart where a program cannot run again in one process
    kept = (server_mod.POPEN, server_mod.SPAWN, server_mod.EXEC, server_mod.RELAUNCH, server_mod.FROZEN, server_mod.ARGV,
            dict(server_mod.PATHS), os.fstat)
    popens, execs = [], []
    real_fstat = os.fstat

    def no_stdin(fd):
        if fd == 0:
            raise OSError(9, "Bad file descriptor")
        return real_fstat(fd)

    try:
        server_mod.POPEN = lambda command, **how: popens.append((list(command), how))
        server_mod.EXEC = lambda path, argv, env: execs.append(argv)
        server_mod.SPAWN = server_mod.spawn_again
        server_mod.RELAUNCH, server_mod.FROZEN = None, False
        server_mod.ARGV = [str(support.source("server.py")), "--port", "8796", "--no-browser"]
        logs = scratch / "windows-text-logs"
        logs.mkdir(exist_ok=True)
        server_mod.PATHS["logs"] = logs
        pid_file = logs / "idiograph-8796.pid"
        pid_file.write_text(f"{os.getpid()}\n", encoding="utf-8")
        said = io.StringIO()
        with contextlib.redirect_stdout(said):
            server_mod.finish("restart", 8796)
        blocked = server_mod.restart_blocked("win32")
        os.fstat = no_stdin
        try:
            server_mod.spawn_again(["idiograph", "--serve"], {"X": "1"})
        finally:
            os.fstat = real_fstat
    finally:
        (server_mod.POPEN, server_mod.SPAWN, server_mod.EXEC, server_mod.RELAUNCH, server_mod.FROZEN,
         server_mod.ARGV) = kept[:6]
        server_mod.PATHS.clear()
        server_mod.PATHS.update(kept[6])
        os.fstat = kept[7]
    first = popens[0] if popens else ([], {})
    check("144: on Windows a restart starts the same program anew as a process of its own, on this one's window and "
          "output, and this one then ends with no exec, so Restart no longer refuses there",
          first[0] == [sys.executable, str(support.source("server.py")), "--port", "8796", "--no-browser"]
          and first[1].get("env", {}).get(server_mod.RESTARTED) == "1" and first[1].get("close_fds") is True
          and all(first[1].get(n) in (fd, subprocess.DEVNULL) for n, fd in (("stdin", 0), ("stdout", 1), ("stderr", 2)))
          and not execs and "Restarting." in said.getvalue() and "Idiograph is closed." not in said.getvalue()
          and blocked is None,
          # the command's last words and the streams alone, never the environment, which may hold a key
          str([first[0][2:], {n: first[1].get(n) for n in ("stdin", "stdout", "stderr", "close_fds")}]))
    check("144: a stream the server lacks, as a program with no window lacks one, is none for the new one too",
          len(popens) == 2 and popens[1][1].get("stdin") == subprocess.DEVNULL and popens[1][1].get("stdout") == 1)
    check("144: Windows is given its own way by default and a Mac and Linux keep exec, the Windows app's launcher still "
          "setting its own",
          (kept[1] is server_mod.spawn_again) == (sys.platform == "win32")
          and "server.SPAWN = respawn" in support.source("packaging/windows_launcher.py").read_text(encoding="utf-8"))

    # ── F. the rest that a Mac can pin: the demo's zip, notes.sh and the workflow
    notes_sh = support.source("feedback-worker/notes.sh").read_text(encoding="utf-8")
    workflow = support.source(".github/workflows/windows-installer.yml").read_text(encoding="utf-8")
    check("144: the demo's rebuilt zip says every part was made on Unix, so its bytes are the same whichever system builds it",
          "info.create_system = 3" in inspect.getsource(make_demo.pin))
    check("144: notes.sh takes a path that starts at a drive letter or a backslash as whole, as Git's sh on Windows gives one",
          "/*|[A-Za-z]:*|\\\\*) ;;" in notes_sh)
    # ── a board file moved into place through the project's own replace, which waits out a reader holding the
    # target on Windows, where os.replace refuses it (smallfix, 22 November 2026)
    import gets as gets_board
    import locks
    import themes as themes_board
    refused = {"n": 0}
    real_replace = os.replace

    def refusing(src, dst):
        if refused["n"] < 2:
            refused["n"] += 1
            raise PermissionError("held open")
        return real_replace(src, dst)

    wrote = {}
    for name, put in (("themes", themes_board.write_path), ("gets", gets_board.write_at)):
        refused["n"] = 0
        target = scratch / f"board-{name}.json"
        locks.os.replace = refusing
        try:
            put(target, {"version": 1, "boards": []})
            wrote[name] = (refused["n"], target.exists(), not target.with_name(target.name + ".tmp").exists())
        except PermissionError:
            wrote[name] = None
        finally:
            locks.os.replace = real_replace
    check("144: a themes file and a GETs file are moved into place through locks.replace, so a reader holding the "
          "file open a moment on Windows is waited out and the write goes through",
          wrote == {"themes": (2, True, True), "gets": (2, True, True)}, str(wrote))
    # ── the settings save the same way (idg-1wlu): refused twice then let through, both ways of writing it; refused
    # for good, raised with the old file whole and no temporary file left; two saves never sharing one temporary name
    settings = scratch / "settings-save"
    settings.mkdir(exist_ok=True)
    config = settings / "config.json"
    names = []

    def settled(save, times):
        refused["n"] = 0

        def held(src, dst):
            names.append(Path(src).name)
            if refused["n"] < times:
                refused["n"] += 1
                raise PermissionError(13, "Access is denied")
            return real_replace(src, dst)

        locks.os.replace = held
        try:
            save()
            return True
        except PermissionError:
            return False
        finally:
            locks.os.replace = real_replace

    # the settings' own lock stays beside them
    kept_files = ["config.json"]

    def left():
        return sorted(p.name for p in settings.iterdir() if p.name != ".config.json.lock")

    through = []
    for save in (lambda: server_mod.save_json(config, {"a": 1}),
                 lambda: server_mod.write_config_keys({"a": 2}, config)):
        for _ in range(2):
            config.unlink(missing_ok=True)
            config.write_text('{"a": 0}\n', encoding="utf-8", newline="\n")
            through.append((settled(save, 2), json.loads(config.read_text(encoding="utf-8"))["a"], left()))
    check("144: the settings are saved, whole or only the keys changed, though a reader on Windows holds the file open "
          "a moment, and no temporary file is left",
          through == [(True, 1, kept_files)] * 2 + [(True, 2, kept_files)] * 2, str(through))
    check("144: each save of the settings has a temporary file of its own, so two saves at once never take each "
          "other's", len(set(names)) == 4, str(names))
    kept_whole = []
    for save in (lambda: server_mod.save_json(config, {"a": 3}),
                 lambda: server_mod.write_config_keys({"a": 4}, config)):
        config.write_text('{"a": 0}\n', encoding="utf-8", newline="\n")
        kept_whole.append((settled(save, 10 ** 6), config.read_bytes(), left()))
    check("144: a settings save refused for good is raised, the file as it was and no temporary file left",
          kept_whole == [(False, b'{"a": 0}\n', kept_files)] * 2, str(kept_whole))
    needs = getattr(locks, "NEEDS_WRITABLE_TARGET", None)
    locks.NEEDS_WRITABLE_TARGET = True
    config.chmod(0o444)
    try:
        spare = settings / "spare"
        spare.write_text("new", encoding="utf-8", newline="\n")
        refused_at_once = (settled(lambda: locks.replace(spare, config), 10 ** 6), refused["n"])
        spare.unlink()
    finally:
        config.chmod(0o644)
        locks.NEEDS_WRITABLE_TARGET = needs
    check("144: a read-only file, which Windows never lets a save go over, is refused at once, never waited on",
          refused_at_once == (False, 1), str(refused_at_once))

    # every module of the app's own: a file is moved over another through locks.replace, never os.replace or
    # Path.replace; the functions named here put a fresh name in place, which nothing reads yet, or are a build's alone
    fresh = {"locks.py": {"replace"}, "convert.py": {"write_sheets"}, "sift.py": {"gather_pdfs"},
             "transport.py": {"send"}, "qdpx_out.py": {"write"},
             "project_pack.py": {"unpack"}, "demo_recordings.py": {"write_manifest"},
             "make_demo.py": {"place_recording", "to_m4a", "write_manifest", "pin"},
             "make_demo_lipa.py": {"place_recording"}, "make_demo_rta.py": {"place_recording", "take_audio"}}

    def moves(node) -> bool:
        # os.replace, or a Path's replace, the one `replace` that takes a single argument and no keyword
        if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "replace"):
            return False
        of = node.func.value
        return (isinstance(of, ast.Name) and of.id == "os") or (len(node.args) == 1 and not node.keywords)

    bare = []
    for path in support.code_files("*.py"):
        for top in ast.parse(path.read_text(encoding="utf-8")).body:
            # a method of a class goes by its own name
            for func in (top.body if isinstance(top, ast.ClassDef) else [top]):
                name = getattr(func, "name", "the module")
                if any(moves(n) for n in ast.walk(func)) and name not in fresh.get(path.name, ()):
                    bare.append(f"{path.name}: {name}")
    check("144: no module of the app moves a file over another with os.replace or Path.replace, but the fresh names "
          "and builds listed", not bare, str(bare))
    saves_held(scratch / "saves-held", server_mod)
    launch_and_kept(scratch / "launch", server_mod)
    check("144: the workflow leaves Windows's code page as a tester's machine has it, no PYTHONUTF8 to hide a reading in it",
          "PYTHONUTF8" not in workflow)
