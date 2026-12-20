"""Exercise the shared landing command with temporary local remotes only."""
import contextlib
import io
import json
import os
from pathlib import Path
import shlex
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock
from importlib.machinery import SourceFileLoader
from importlib.util import module_from_spec, spec_from_loader

SOURCE = Path(__file__).resolve().parents[1]
GATE = """#!/bin/sh
case "$1" in
  --commit)
    if [ "$MODE" = slowcommit ]; then : > .verify/commit-started; sleep 4; fi
    if [ "$MODE" = mismatch ]; then export IDIOGRAPH_LAND_TREE=bad; fi
    exec ./real-verify "$@" ;;
esac
if [ "$MODE" = slow ]; then
  : > .verify/gate-started
  sleep "${SLOW:-3}" & trap 'kill $!; exit 143' TERM; wait $!
fi
export GIT_INDEX_FILE="$PWD/.verify/check"
git read-tree HEAD
git add -A
echo "VERIFY: GREEN merge=yes mode=full sha=$(git rev-parse --short HEAD) tree=dirty snap=$(git write-tree)" | tee .verify/history.log
case "$MODE" in
  red) echo 'VERIFY: RED' ;;
  changed) echo intervening > 'one file' ;;
  other) echo unrelated > other; echo 'VERIFY: RED' ;;
  lost) git remote set-url --push origin ../missing.git ;;
  race) unset GIT_INDEX_FILE; ./land ../change.patch -m second > .verify/second || : ;;
esac
"""


def clean_environment():
    """The environment of a check: none of git's, Idiograph's, the queue's (HEAVY_RUN, HEAVY_DETACHED) or a
    run's (RUN_SIZE), which a gate's own suite inherits and which change what land and verify do."""
    return {k: v for k, v in os.environ.items() if not k.startswith(("GIT_", "IDIOGRAPH_", "HEAVY_", "RUN_"))}


@unittest.skipUnless(os.name == "posix" and shutil.which("git"), "the landing scripts use sh and git")
class Landing(unittest.TestCase):
    def call(self, *args, mode="", check=True):
        return subprocess.run(args, cwd=self.repo, env=dict(self.env, MODE=mode), check=check,
                              text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT).stdout

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.repo = Path(temp.name) / "local"
        self.repo.mkdir()
        self.env = clean_environment()
        self.env.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull, GIT_ALLOW_PROTOCOL="file")
        self.env.update(IDIOGRAPH_VERIFY_TMP=temp.name, IDIOGRAPH_GATE_LOCAL=str(self.repo / "absent.json"))
        self.call("git", "init", "-q", "-b", "main")
        self.call("git", "config", "user.name", "Test")
        self.call("git", "config", "user.email", "test@example.invalid")
        self.call("git", "init", "-q", "--bare", "../upstream.git")
        self.call("git", "remote", "add", "origin", "../upstream.git")
        for name in ("commit", "land"):
            shutil.copy2(SOURCE / name, self.repo / name)
        shutil.copy2(SOURCE / "verify", self.repo / "real-verify")
        (self.repo / "verify").write_text(GATE)
        (self.repo / "verify").chmod(0o755)
        (self.repo / ".gitignore").write_text(".verify/\n")
        self.file = self.repo / "one file"
        self.file.write_text("before\n")
        self.call("git", "add", ".")
        self.call("git", "commit", "-qm", "base")
        self.call("git", "push", "-q", "origin", "main")
        self.file.write_text("after\n")
        (self.repo / "new").write_text("added\n")
        self.call("git", "add", ".")
        (self.repo.parent / "change.patch").write_text(self.call("git", "diff", "--cached"))
        self.call("git", "restore", "--staged", "--worktree", ".")
        self.lock = self.repo / ".verify" / "landing.lock"

    def land(self, mode):
        return self.call("./land", "../change.patch", "-m", "first", mode=mode, check=False)

    def test_race_and_push(self):
        self.assertIn("LAND: GREEN", self.land("race"))
        self.assertIn("landing busy", (self.repo / ".verify/second").read_text())
        self.assertEqual(self.call("git", "rev-parse", "HEAD"), self.call("git", "rev-parse", "origin/main"))
        self.assertFalse(self.lock.exists())

    def test_red_even_with_zero_exit(self):
        self.assertIn("LAND: RED", self.land("red"))
        self.assertFalse(self.call("git", "status", "--porcelain"))
        self.assertFalse(self.lock.exists())

    def test_unrelated_edit_survives(self):
        self.assertIn("LAND: RED", self.land("other"))
        self.assertEqual(self.file.read_text(), "before\n")
        self.assertEqual((self.repo / "other").read_text(), "unrelated\n")

    def test_overlapping_edit_survives(self):
        self.assertIn("LAND: RED", self.land("changed"))
        self.assertEqual(self.file.read_text(), "intervening\n")

    def test_dirty_checkout(self):
        self.file.write_text("dirty")
        self.assertIn("start on clean main", self.land(""))
        self.assertEqual(self.file.read_text(), "dirty")

    def test_failed_push_keeps_local_commit(self):
        log = self.land("lost")
        self.assertIn("LAND: RED", log)
        self.assertIn("Local commit", log)
        self.assertEqual(self.call("git", "show", "HEAD:one file"), "after\n")
        self.assertEqual(self.call("git", "show", "origin/main:one file"), "before\n")
        self.assertFalse(self.lock.exists())

    def test_mismatch_cannot_move_head(self):
        log = self.land("mismatch")
        self.assertIn("COMMIT: RED reason=landing-changed", log)
        self.assertEqual(self.call("git", "rev-parse", "HEAD"), self.call("git", "rev-parse", "origin/main"))
        self.assertFalse(self.call("git", "status", "--porcelain"))

    def test_a_detached_or_queued_gate_leaves_these_checks_alone(self):
        with mock.patch.dict(os.environ, {"HEAVY_DETACHED": "1", "HEAVY_RUN": "x", "RUN_SIZE": "heavy"}):
            env = clean_environment()
        self.assertFalse([k for k in env if k.startswith(("HEAVY_", "RUN_"))])
        self.assertFalse([k for k in self.env if k.startswith(("HEAVY_", "RUN_"))])

    def start_land(self, shell, mode="slow", **more):
        """./land run by a shell: detached when the shell ends at once, or kept when it waits."""
        out = self.repo.parent / "land.out"
        env = dict(self.env, MODE=mode, IDIOGRAPH_LAND_POLL="0.2", **more)
        command = f'./land ../change.patch -m first > "{out}" 2>&1'
        return out, subprocess.Popen(["sh", "-c", shell.format(command)], cwd=self.repo, env=env)

    def wait_for(self, path, seconds=20):
        for _ in range(int(seconds * 10)):
            if path.exists():
                return True
            time.sleep(0.1)
        return False

    def wait_for_text(self, path, text, seconds=30):
        for _ in range(int(seconds * 10)):
            if path.exists() and text in path.read_text():
                return True
            time.sleep(0.1)
        return False

    def stop_land(self):
        """Stop the land a check left running, by the pid its lock names: never a pattern kill."""
        try:
            os.kill(int((self.lock / "owner").read_text().split("pid=")[1].split()[0]), signal.SIGTERM)
        except (OSError, ValueError, IndexError):
            pass

    def assert_nothing_landed(self):
        self.assertEqual(self.call("git", "rev-parse", "HEAD"), self.call("git", "rev-parse", "origin/main"))
        self.assertFalse(self.call("git", "status", "--porcelain"))
        self.assertFalse(self.lock.exists())

    def test_a_land_whose_caller_has_gone_commits_and_pushes_nothing(self):
        out, shell = self.start_land("{} & while [ ! -e .verify/gate-started ]; do sleep 0.1; done")  # the shell ends once land runs: land is left without its caller
        shell.wait(timeout=10)
        self.addCleanup(self.stop_land)
        self.assertTrue(self.wait_for_text(out, "LAND: "), out.read_text() if out.exists() else "")
        self.assertIn("the caller has gone", out.read_text())
        self.assert_nothing_landed()

    def test_a_land_whose_caller_stays_alive_in_the_background_lands(self):
        out, shell = self.start_land("{} & wait")  # the orchestrator's background shell
        self.assertEqual(shell.wait(timeout=60), 0)
        self.assertIn("LAND: GREEN", out.read_text())
        self.assertEqual(self.call("git", "rev-parse", "HEAD"), self.call("git", "rev-parse", "origin/main"))

    def test_the_watch_stops_a_long_gate_at_once_when_the_caller_goes(self):
        out, shell = self.start_land("{} & while [ ! -e .verify/gate-started ]; do sleep 0.1; done", SLOW="30")
        shell.wait(timeout=10)
        self.addCleanup(self.stop_land)
        # without the watch the land would wait out the 30 seconds before it noticed
        self.assertTrue(self.wait_for_text(out, "LAND: RED", seconds=12), out.read_text() if out.exists() else "")
        self.assert_nothing_landed()

    def test_once_the_commit_is_green_a_gone_caller_does_not_stop_the_push(self):
        out, shell = self.start_land(  # the shell goes as the commit starts
            "{} & while [ ! -e .verify/commit-started ]; do sleep 0.1; done", mode="slowcommit")
        shell.wait(timeout=10)
        self.assertTrue(self.wait_for_text(out, "LAND: ", seconds=40), out.read_text() if out.exists() else "")
        self.assertIn("LAND: GREEN", out.read_text())
        self.assertEqual(self.call("git", "rev-parse", "HEAD"), self.call("git", "rev-parse", "origin/main"))
        self.assertEqual(self.call("git", "show", "origin/main:one file"), "after\n")

    def test_a_term_during_the_commit_waits_for_it_and_the_push(self):
        env = dict(self.env, MODE="slowcommit")
        proc = subprocess.Popen(["./land", "../change.patch", "-m", "first"], cwd=self.repo, env=env,
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        self.addCleanup(proc.kill)
        self.assertTrue(self.wait_for(self.repo / ".verify" / "commit-started"))
        proc.send_signal(signal.SIGTERM)
        out, _ = proc.communicate(timeout=60)
        self.assertIn("LAND: GREEN", out)
        self.assertEqual(self.call("git", "show", "origin/main:one file"), "after\n")
        self.assertFalse(self.lock.exists())

    def test_a_term_to_land_reverses_the_patch_and_lets_go_of_the_lock(self):
        env = dict(self.env, MODE="slow")
        proc = subprocess.Popen(["./land", "../change.patch", "-m", "first"], cwd=self.repo, env=env,
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        self.addCleanup(proc.kill)
        self.assertTrue(self.wait_for(self.repo / ".verify" / "gate-started"))
        self.assertEqual(self.file.read_text(), "after\n")  # applied, not committed
        proc.send_signal(signal.SIGTERM)
        out, _ = proc.communicate(timeout=30)
        self.assertIn("LAND: RED", out)
        self.assertEqual(self.file.read_text(), "before\n")
        self.assert_nothing_landed()

    def land_in_its_own_session(self, mode):
        """land as a terminal or a tool that kills a whole group would meet it: a group of its own."""
        proc = subprocess.Popen(["./land", "../change.patch", "-m", "first"], cwd=self.repo,
                                env=dict(self.env, MODE=mode), stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT, text=True, start_new_session=True)
        self.addCleanup(self.kill_land_group, proc)
        self.addCleanup(self.stop_land)
        return proc

    @staticmethod
    def kill_land_group(proc):
        """Everything land started that shares its group (the gate), by the group's id, never a pattern: land leads
        a group of its own there, so its pid is the group's."""
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass

    def test_a_checks_cleanup_takes_the_gate_land_started_with_it(self):
        # the fake gate shares land's group; killing land alone left it running in the scratch folder
        proc = self.land_in_its_own_session("slow")
        self.assertTrue(self.wait_for(self.repo / ".verify" / "gate-started"))
        self.kill_land_group(proc)
        proc.wait(timeout=10)
        for _ in range(15):  # the group is gone well inside the gate's three seconds
            try:
                os.killpg(proc.pid, 0)
            except ProcessLookupError:
                break
            except PermissionError:
                # macOS can briefly return EPERM while a killed group is being reaped.
                # Only ESRCH establishes that the group is gone.
                pass
            time.sleep(0.1)
        else:
            self.fail("the gate land started is still running or its disappearance could not be confirmed")

    def slow_push(self):
        """The upstream takes its time over the push, so a check can send its signal in the middle of it."""
        started = self.repo / ".verify" / "push-started"
        hook = self.repo.parent / "upstream.git" / "hooks" / "pre-receive"
        hook.write_text(f'#!/bin/sh\n: > "{started}"\nsleep 3\n')
        hook.chmod(0o755)
        return started

    def assert_landed(self, out):
        self.assertIn("LAND: GREEN", out)
        self.assertEqual(self.call("git", "show", "origin/main:one file"), "after\n")
        self.assertEqual(self.call("git", "rev-parse", "HEAD"), self.call("git", "rev-parse", "origin/main"))
        self.assertFalse(self.lock.exists())

    def test_a_term_to_the_whole_group_during_the_commit_does_not_stop_it(self):
        # idg-3vxe: ./commit shares land's group and died with it, leaving the work half done
        proc = self.land_in_its_own_session("slowcommit")
        self.assertTrue(self.wait_for(self.repo / ".verify" / "commit-started"))
        os.killpg(proc.pid, signal.SIGTERM)
        out, _ = proc.communicate(timeout=60)
        self.assert_landed(out)

    def test_a_term_to_the_whole_group_during_the_push_does_not_stop_it(self):
        started = self.slow_push()
        proc = self.land_in_its_own_session("")
        self.assertTrue(self.wait_for(started, 60))
        os.killpg(proc.pid, signal.SIGTERM)
        out, _ = proc.communicate(timeout=60)
        self.assert_landed(out)

    def test_an_int_during_the_push_waits_for_it(self):
        # idg-3vxe: only TERM and HUP were deferred, so a Ctrl-C left main ahead of origin
        started = self.slow_push()
        proc = self.land_in_its_own_session("")
        self.assertTrue(self.wait_for(started, 60))
        proc.send_signal(signal.SIGINT)
        out, _ = proc.communicate(timeout=60)
        self.assert_landed(out)

    def test_a_stop_during_the_apply_is_met_with_the_patch_reversed(self):
        # idg-3vxe: the apply ran before the try that reverses it, so a TERM then left the patch applied and
        # the next land refusing a dirty checkout. The signal is sent from inside the apply, not timed.
        for number in (signal.SIGTERM, signal.SIGHUP, signal.SIGINT):
            self.addCleanup(signal.signal, number, signal.getsignal(number))
        cwd = os.getcwd()
        self.addCleanup(os.chdir, cwd)
        os.chdir(self.repo)
        loader = SourceFileLoader("land_under_test", str(self.repo / "land"))
        land = module_from_spec(spec_from_loader(loader.name, loader))
        loader.exec_module(land)
        real_git = land.git

        def git(*args, **more):
            result = real_git(*args, **more)
            if args[:2] == ("apply", "-"):
                os.kill(os.getpid(), signal.SIGTERM)  # arrives while the patch is being applied
            return result
        land.git = git
        with mock.patch.dict(os.environ, self.env, clear=True), \
                mock.patch.object(sys, "argv", ["land", "../change.patch", "-m", "first"]), \
                contextlib.redirect_stdout(io.StringIO()) as out:
            code = land.main()
        self.assertEqual(code, 1, out.getvalue())
        self.assertIn("LAND: RED", out.getvalue())
        # landnits3: the RED named this stop as one during the commit and push, which never ran
        self.assertIn(f"Signal {signal.SIGTERM} came during the apply", out.getvalue())
        self.assertNotIn("commit and push", out.getvalue())
        self.assertEqual(self.file.read_text(), "before\n")
        self.assert_nothing_landed()

    def test_a_stop_after_a_red_is_met_with_the_patch_reversed(self):
        # idg-ki0n: the failure path cleared CRITICAL before it ignored signals, so a TERM between the two lines raised
        # past the reversal and left the patch applied. The signal is sent from inside `CRITICAL.clear()`, not timed.
        land = self.land_module("land_under_test_red")

        class Critical(list):
            armed = False

            def clear(self):
                super().clear()
                if self.armed:
                    os.kill(os.getpid(), signal.SIGTERM)  # arrives just as the failure path has cleared CRITICAL
        land.CRITICAL = critical = Critical()

        def red(*args, **more):
            critical.armed = True
            raise ValueError("forced RED")
        land.gate = red
        code, out = self.run_land_in_process(land)
        self.assertEqual(code, 1, out)
        self.assertIn("LAND: RED", out)
        self.assertEqual(self.file.read_text(), "before\n")
        self.assert_nothing_landed()

    def land_module(self, name):
        for number in (signal.SIGTERM, signal.SIGHUP, signal.SIGINT):
            self.addCleanup(signal.signal, number, signal.getsignal(number))
        cwd = os.getcwd()
        self.addCleanup(os.chdir, cwd)
        os.chdir(self.repo)
        loader = SourceFileLoader(name, str(self.repo / "land"))
        land = module_from_spec(spec_from_loader(loader.name, loader))
        loader.exec_module(land)
        return land

    def run_land_in_process(self, land, message="first"):
        with mock.patch.dict(os.environ, self.env, clear=True), \
                mock.patch.object(sys, "argv", ["land", "../change.patch", "-m", message]), \
                contextlib.redirect_stdout(io.StringIO()) as out:
            return land.main(), out.getvalue()

    def test_a_stop_before_the_failure_path_ignores_signals_still_reverses_the_patch(self):
        # idg-ki0n: on a RED with CRITICAL empty, a TERM before ignore_signals ran raised out of the except block
        land = self.land_module("land_under_test_early")
        real = land.ignore_signals
        armed = []

        def ignoring():
            if armed:
                armed.clear()
                os.kill(os.getpid(), signal.SIGTERM)  # arrives as the failure path starts
            real()
        land.ignore_signals = ignoring

        def red(*args, **more):
            armed.append(1)
            raise ValueError("forced RED")
        land.gate = red
        code, out = self.run_land_in_process(land)
        self.assertEqual(code, 1, out)
        self.assertEqual(self.file.read_text(), "before\n")
        self.assert_nothing_landed()

    def test_a_stop_while_main_lets_go_of_the_lock_still_lets_go_of_it(self):
        # idg-ki0n: main's finally cleared CRITICAL before it ignored signals, so a TERM then kept landing.lock
        land = self.land_module("land_under_test_lock")

        class Critical(list):
            armed = False

            def clear(self):
                super().clear()
                if self.armed:
                    os.kill(os.getpid(), signal.SIGTERM)
        land.CRITICAL = critical = Critical()

        def fails(*args, **more):
            critical.armed = True
            raise ValueError("origin/main differs")
        land.run = fails
        code, out = self.run_land_in_process(land)
        self.assertEqual(code, 1, out)
        self.assertFalse(self.lock.exists())

    def test_a_stop_as_main_starts_to_let_go_of_the_lock_still_lets_go_of_it(self):
        # idg-yryv: a TERM that lands as the bare ignore_signals() of main's finally starts runs `stopped`, which
        # raised out of the finally before the lock was let go. The signal is sent from inside that call, not timed.
        land = self.land_module("land_under_test_lock_early")
        real = land.ignore_signals
        armed = []

        def ignoring():
            if armed:
                armed.clear()
                os.kill(os.getpid(), signal.SIGTERM)  # arrives as the finally starts, signals still live
            real()
        land.ignore_signals = ignoring

        def fails(*args, **more):
            armed.append(1)
            raise ValueError("origin/main differs")  # run() fails before any failure path of its own ignores signals
        land.run = fails
        code, out = self.run_land_in_process(land)
        self.assertEqual(code, 1, out)
        self.assertFalse(self.lock.exists())

    def test_a_stop_while_the_owner_stamp_is_built_leaves_no_lock(self):
        # idg-yryv: the stamp was built after LOCK.mkdir(), so a stop in its calls kept landing.lock with no owner file.
        land = self.land_module("land_under_test_stamp")
        real = land.time

        class Clock:
            def __getattr__(self, name):
                return getattr(real, name)

            def ctime(self, *args):
                os.kill(os.getpid(), signal.SIGTERM)  # arrives while the stamp is built, signals live
                return real.ctime(*args)
        land.time = Clock()
        code, out = self.run_land_in_process(land)
        self.assertEqual(code, 1, out)
        self.assertFalse(self.lock.exists())

    def test_a_half_written_owner_file_still_lets_go_of_the_lock(self):
        # idg-yryv: the lock was let go only when the owner file read back as the stamp, so a write that failed partway kept it
        land = self.land_module("land_under_test_owner")
        real_write = Path.write_bytes

        def write_bytes(path, data):
            if path.name == "owner":
                real_write(path, data[:9])  # what a full disk leaves, and then the error
                raise OSError("No space left on device")
            return real_write(path, data)
        with mock.patch.object(Path, "write_bytes", write_bytes):
            code, out = self.run_land_in_process(land)
        self.assertEqual(code, 1, out)
        self.assertIn("No space left", out)
        self.assertFalse(self.lock.exists())

    def test_a_stop_put_off_is_named_in_a_red_too(self):
        # idg-yryv: only the GREEN path said a stop had come during the commit and push; landnits3: and a RED must not
        # say they finished. The TERM is sent from inside ./commit's call, which then fails, so nothing is pushed.
        land = self.land_module("land_under_test_deferred")
        real_gate = land.gate

        def gate(*cmd, **more):
            if cmd[0] == "./commit":
                os.kill(os.getpid(), signal.SIGTERM)  # put off: the commit is under way
                raise ValueError("forced RED")
            return real_gate(*cmd, **more)
        land.gate = gate
        code, out = self.run_land_in_process(land)
        self.assertEqual(code, 1, out)
        self.assertIn(f"Signal {signal.SIGTERM} came during the commit and push and was put off", out)
        self.assertIn("no push finished", out)
        self.assertNotIn("finished first", out)
        self.assertEqual(self.file.read_text(), "before\n")
        self.assert_nothing_landed()

    def test_a_stop_as_the_lock_is_made_leaves_no_lock(self):
        # landnits3: a TERM met as Path.mkdir returned left landing.lock made and empty, before the finally that lets it go
        land = self.land_module("land_under_test_mkdir")
        real_mkdir = Path.mkdir

        def mkdir(path, *args, **more):
            real_mkdir(path, *args, **more)
            if path == land.LOCK:
                os.kill(os.getpid(), signal.SIGTERM)  # arrives once the folder exists, signals live
        with mock.patch.object(Path, "mkdir", mkdir):
            code, out = self.run_land_in_process(land)
        self.assertEqual(code, 1, out)
        self.assertIn("while land took the lock", out)
        self.assertFalse(self.lock.exists())
        self.assert_nothing_landed()

    def test_a_lock_removed_by_hand_after_the_push_leaves_the_land_green(self):
        # landnits3: letting go of a lock already gone raised FileNotFoundError, a RED though origin/main had moved
        land = self.land_module("land_under_test_gone")
        real_git = land.git

        def git(*args, **more):
            result = real_git(*args, **more)
            if args[0] == "push":
                shutil.rmtree(self.lock)  # someone removes it by hand while the land runs
            return result
        land.git = git
        code, out = self.run_land_in_process(land)
        self.assertEqual(code, 0, out)
        self.assertIn("LAND: GREEN", out)
        self.assertEqual(self.call("git", "show", "origin/main:one file"), "after\n")

    def test_a_stop_met_on_a_busy_lock_is_not_said_to_have_come_as_land_took_it(self):
        # idg-ozaz: CRITICAL held "lock" when mkdir raised FileExistsError, so the RED said a stop came while land
        # took a lock it never took; the other land's lock is left alone
        land = self.land_module("land_under_test_busy")
        self.lock.mkdir(parents=True)
        (self.lock / "owner").write_text("land pid=1 other\n", encoding="utf-8")
        real_mkdir = Path.mkdir

        def mkdir(path, *args, **more):
            if path == land.LOCK:
                os.kill(os.getpid(), signal.SIGTERM)  # put off: the lock is being taken
            return real_mkdir(path, *args, **more)
        with mock.patch.object(Path, "mkdir", mkdir):
            code, out = self.run_land_in_process(land)
        self.assertEqual(code, 1, out)
        self.assertIn("LAND: RED landing busy: land pid=1 other", out)
        self.assertNotIn("Signal", out)
        self.assertEqual((self.lock / "owner").read_text(encoding="utf-8"), "land pid=1 other\n")

    def test_a_land_whose_lock_was_removed_by_hand_leaves_another_lands_lock(self):
        # idg-ozaz: after a hand removal another land made the folder; the first, finishing, removed that one too
        land = self.land_module("land_under_test_taken")
        real_git = land.git

        def git(*args, **more):
            result = real_git(*args, **more)
            if args[0] == "push":
                shutil.rmtree(self.lock)  # taken for stale and removed by hand
                self.lock.mkdir()  # and another land takes it
                (self.lock / "owner").write_text("land pid=99999 other\n", encoding="utf-8")
            return result
        land.git = git
        code, out = self.run_land_in_process(land)
        self.assertEqual(code, 0, out)
        self.assertIn("LAND: GREEN", out)
        self.assertEqual((self.lock / "owner").read_text(encoding="utf-8"), "land pid=99999 other\n")

    def test_a_stop_as_the_scratch_folder_is_removed_leaves_no_tmp_folder(self):
        # idg-3f9z: after a RED that came before the apply, signals were live while the TemporaryDirectory removed
        # its folder (its finalizer is detached first), so a TERM there left .verify/tmp*
        land = self.land_module("land_under_test_scratch")
        real_rmtree = shutil.rmtree

        def rmtree(*args, **more):
            os.kill(os.getpid(), signal.SIGTERM)  # arrives as the scratch folder is removed, signals live
            return real_rmtree(*args, **more)

        def red(*args, **more):
            raise ValueError("forced RED")
        land.run = red
        with mock.patch.object(shutil, "rmtree", rmtree):
            code, out = self.run_land_in_process(land)
        self.assertEqual(code, 1, out)
        self.assertEqual(list(self.lock.parent.glob("tmp*")), [])
        self.assertFalse(self.lock.exists())

    def test_a_release_of_our_own_lock_that_fails_is_a_red_with_its_reason(self):
        # nitsdec18 review nit 4: the guard on another land's lock must not make a failed release silent
        land = self.land_module("land_under_test_release")
        real_git = land.git

        def git(*args, **more):
            result = real_git(*args, **more)
            if args[0] == "push":
                (self.lock / ".DS_Store").write_text("stray", encoding="utf-8")  # the folder can no longer be removed
            return result
        land.git = git
        code, out = self.run_land_in_process(land)
        self.assertEqual(code, 1, out)
        self.assertIn("LAND: RED", out)
        self.assertIn("landing.lock", out)

    def test_a_message_with_an_escaped_byte_lands_and_keeps_no_lock(self):
        # nitsdec18 review nit 2: the stamp is encoded once, before the lock is taken
        land = self.land_module("land_under_test_surrogate")
        code, out = self.run_land_in_process(land, "first \udcff")  # surrogateescape can encode this one
        # ./commit reads the stamp as bytes (gatenits round 2): a 0xff byte in it was a UnicodeDecodeError there
        self.assertEqual(code, 0, out)
        self.assertIn("LAND: GREEN", out)
        self.assertNotIn("UnicodeDecodeError", out)
        self.assertFalse(self.lock.exists(), out)

    def test_a_message_no_encoding_can_hold_is_a_red_before_the_lock(self):
        # gatenits (idg-ngli nit 8): a lone surrogate that surrogateescape cannot encode stops land before the lock
        land = self.land_module("land_under_test_lone_surrogate")
        code, out = self.run_land_in_process(land, "first \ud800")
        self.assertEqual(code, 1, out)
        self.assertIn("LAND: RED", out)
        self.assertFalse(self.lock.exists(), out)
        self.assertEqual(self.call("git", "status", "--porcelain"), "")

    def after_the_push(self, land, make):
        """Runs `make` once the push is done, as another land's doings would come."""
        real_git = land.git

        def git(*args, **more):
            result = real_git(*args, **more)
            if args[0] == "push":
                make()
            return result
        land.git = git

    def test_an_empty_owner_file_after_ours_was_written_is_not_ours(self):
        # gatenits (idg-ngli nit 1): a land that makes the folder after a hand removal truncates its owner file as it opens it,
        # and an empty file was counted as ours, so the first land, finishing, removed that land's lock
        land = self.land_module("land_under_test_empty")

        def another_land_opens_its_owner_file():
            shutil.rmtree(self.lock)
            self.lock.mkdir()
            (self.lock / "owner").write_bytes(b"")
        self.after_the_push(land, another_land_opens_its_owner_file)
        code, out = self.run_land_in_process(land)
        self.assertEqual(code, 0, out)
        self.assertIn("LAND: GREEN", out)
        self.assertTrue((self.lock / "owner").exists(), "the other land's lock was removed")

    def test_an_owner_file_deleted_alone_does_not_keep_the_lock(self):
        # gatenits round 2, nit 1: with the owner file gone and the folder left, round 1 took the folder for another land's
        # and left landing.lock held after land ended; our own file in it says it is ours
        land = self.land_module("land_under_test_owner_gone")
        self.after_the_push(land, lambda: (self.lock / "owner").unlink())
        code, out = self.run_land_in_process(land)
        self.assertEqual(code, 0, out)
        self.assertIn("LAND: GREEN", out)
        self.assertFalse(self.lock.exists(), "landing.lock stayed held")

    def test_an_empty_owner_file_from_a_failed_write_is_not_proof_of_ours(self):
        # gatenits round 2, nit 3: a stamp write that failed leaving an empty file made round 1 take any empty owner file for
        # ours, so after a hand removal and another land's folder it removed that land's lock
        land = self.land_module("land_under_test_failed_write")
        real_write = Path.write_bytes

        def write_bytes(path, data):
            if path.name == "owner":
                real_write(path, b"")  # the file made and empty, and then the error
                shutil.rmtree(self.lock)  # taken for stale and removed by hand
                self.lock.mkdir()  # another land makes the folder and opens its owner file
                real_write(self.lock / "owner", b"")
                raise OSError("No space left on device")
            return real_write(path, data)
        with mock.patch.object(Path, "write_bytes", write_bytes):
            code, out = self.run_land_in_process(land)
        self.assertEqual(code, 1, out)
        self.assertIn("No space left", out)
        self.assertTrue((self.lock / "owner").exists(), "the other land's lock was removed")

    def test_a_folder_with_no_owner_file_yet_after_ours_was_written_is_not_ours(self):
        # gatenits (idg-ngli nit 1): the same window a moment earlier, the other land's folder made and its owner file not yet
        land = self.land_module("land_under_test_no_owner")

        def another_land_has_made_its_folder():
            shutil.rmtree(self.lock)
            self.lock.mkdir()
        self.after_the_push(land, another_land_has_made_its_folder)
        code, out = self.run_land_in_process(land)
        self.assertEqual(code, 0, out)
        self.assertTrue(self.lock.is_dir(), "the other land's lock was removed")

    def test_the_start_of_every_stamp_is_not_proof_of_ours(self):
        # gatenits (idg-ngli nit 1): "land pid=" starts every land's stamp, so a start that short proves nothing
        land = self.land_module("land_under_test_short")

        def another_land_half_writes_its_stamp():
            shutil.rmtree(self.lock)
            self.lock.mkdir()
            (self.lock / "owner").write_bytes(b"land pid=")
        self.after_the_push(land, another_land_half_writes_its_stamp)
        code, out = self.run_land_in_process(land)
        self.assertEqual(code, 0, out)
        self.assertTrue((self.lock / "owner").exists(), "the other land's lock was removed")

    def test_the_stamp_names_the_pid_and_a_nonce_of_the_run(self):
        # gatenits (idg-ngli nit 1): the commit guard reads "land pid=<parent> ", so the nonce follows the pid
        land = self.land_module("land_under_test_nonce")
        seen = []
        real_run = land.run

        def run(*args, **more):
            seen.append((self.lock / "owner").read_text(encoding="utf-8"))
            return real_run(*args, **more)
        land.run = run
        code, out = self.run_land_in_process(land)
        self.assertEqual(code, 0, out)
        self.assertRegex(seen[0], rf"^land pid={os.getpid()} nonce=[0-9a-f]{{16}} ")

    def test_an_owner_file_that_goes_between_a_look_and_a_read_is_no_error(self):
        # gatenits (idg-ngli nit 2): `owner.exists()` and then `read_bytes()` raised when a hand removal came between them,
        # so a pushed land printed RED. The look is made to say yes whatever is there, as a look made just before would.
        land = self.land_module("land_under_test_race")
        self.after_the_push(land, lambda: shutil.rmtree(self.lock))
        real_exists = Path.exists
        # gatenits3: the release looks for `held-<nonce>`, not the owner file, so the look made to say yes is that one
        with mock.patch.object(Path, "exists",
                               lambda path: True if path.name.startswith("held-") else real_exists(path)):
            code, out = self.run_land_in_process(land)
        self.assertEqual(code, 0, out)
        self.assertIn("LAND: GREEN", out)

    def test_a_busy_lock_whose_owner_file_goes_as_it_is_read_is_still_busy(self):
        # gatenits (idg-ngli nit 2): the same race in the busy line, which then said the OS's error and not that landing was busy
        land = self.land_module("land_under_test_busy_race")
        self.lock.mkdir(parents=True)
        (self.lock / "owner").write_bytes(b"land pid=1 nonce=0 another")  # there for a look, gone for the read
        real_open = Path.open

        def opening(path, mode="r", *args, **more):
            # gatenits3: the read itself finds the file gone, whichever read is used (read_bytes and read_text both open)
            if path.name == "owner" and "r" in mode:
                raise FileNotFoundError(2, "No such file or directory", str(path))
            return real_open(path, mode, *args, **more)
        with mock.patch.object(Path, "open", opening):
            code, out = self.run_land_in_process(land)
        self.assertEqual(code, 1, out)
        self.assertIn("LAND: RED landing busy", out)
        self.assertTrue(self.lock.is_dir())

    def test_a_lock_that_could_not_be_made_is_not_a_stop_while_land_took_it(self):
        # gatenits (idg-ngli nit 4): any mkdir error but FileExistsError kept CRITICAL, so a stop put off then was said
        # to have come "while land took the lock" that was never taken
        land = self.land_module("land_under_test_mkdir")
        real_mkdir = Path.mkdir

        def mkdir(path, *args, **more):
            if path == land.LOCK:
                os.kill(os.getpid(), signal.SIGTERM)  # put off: the lock is being taken
                raise PermissionError(13, "Permission denied")
            return real_mkdir(path, *args, **more)
        with mock.patch.object(Path, "mkdir", mkdir):
            code, out = self.run_land_in_process(land)
        self.assertEqual(code, 1, out)
        self.assertIn("LAND: RED", out)
        self.assertIn("Permission denied", out)
        self.assertNotIn("Signal", out)

    def test_a_stop_just_after_our_file_is_made_still_lets_go_of_the_lock(self):
        # gatenits round 2's review: `held-<nonce>` was made with the stop no longer put off, so a TERM between its
        # making and the record of it kept landing.lock (then holding `held-*`) for good, with a RED that gave no reason.
        # The TERM is sent from inside the write, once the file is there.
        land = self.land_module("land_under_test_held_stop")
        real_write = Path.write_bytes

        def write_bytes(path, data):
            result = real_write(path, data)
            if path.name.startswith("held-"):
                os.kill(os.getpid(), signal.SIGTERM)
            return result
        with mock.patch.object(Path, "write_bytes", write_bytes):
            code, out = self.run_land_in_process(land)
        self.assertEqual(code, 1, out)
        self.assertIn("LAND: RED", out)
        self.assertIn(f"Signal {int(signal.SIGTERM)} came while land took the lock", out)
        self.assertFalse(self.lock.exists(), "landing.lock stayed held")
        self.assertEqual(self.call("git", "status", "--porcelain"), "")

    def test_a_write_of_our_file_that_made_it_and_failed_keeps_no_lock(self):
        # gatenits round 2's review: a write of `held-<nonce>` that made the file and then failed was not counted as ours,
        # and the bare rmdir could not remove a folder holding it
        land = self.land_module("land_under_test_held_fails")
        real_write = Path.write_bytes

        def write_bytes(path, data):
            if path.name.startswith("held-"):
                real_write(path, data)
                raise OSError("No space left on device")
            return real_write(path, data)
        with mock.patch.object(Path, "write_bytes", write_bytes):
            code, out = self.run_land_in_process(land)
        self.assertEqual(code, 1, out)
        self.assertIn("No space left", out)
        self.assertFalse(self.lock.exists(), "landing.lock stayed held")

    def test_a_write_of_our_file_that_never_made_it_lets_the_empty_folder_go(self):
        # the one case where the folder is taken for ours by being empty: `held-<nonce>` could not be made at all
        land = self.land_module("land_under_test_held_never")
        real_write = Path.write_bytes

        def write_bytes(path, data):
            if path.name.startswith("held-"):
                raise PermissionError(13, "Permission denied")
            return real_write(path, data)
        with mock.patch.object(Path, "write_bytes", write_bytes):
            code, out = self.run_land_in_process(land)
        self.assertEqual(code, 1, out)
        self.assertIn("Permission denied", out)
        self.assertFalse(self.lock.exists(), "landing.lock stayed held")

    def test_a_standalone_commit_lets_go_of_the_lock_where_text_is_written_with_crlf(self):
        # Guards the mixed text-write/byte-read regression from gatenits round 2: on Windows such
        # a stamp reads back with CRLF, so it did not compare equal. Simulate Windows text mode.
        loader = SourceFileLoader("verify_under_test_crlf", str(self.repo / "real-verify"))
        verify = module_from_spec(spec_from_loader(loader.name, loader))
        loader.exec_module(verify)
        real_write_text = Path.write_text

        def write_text(path, data, encoding=None, errors=None, newline=None):
            return real_write_text(path, data, encoding=encoding, errors=errors, newline="\r\n")
        commit_wait = verify.commit_wait

        def check_stamp(argv):
            self.assertRegex((self.lock / "owner").read_bytes(),
                             rb"^commit pid=[0-9]+ nonce=[0-9a-f]{16} [^\r\n]+\n$")
            return commit_wait(argv)

        verify.commit_wait = check_stamp
        env = self.env
        with mock.patch.dict(os.environ, env, clear=True), mock.patch.object(Path, "write_text", write_text), \
                contextlib.redirect_stdout(io.StringIO()) as out:
            verify.commit_main(["-m", "alone", "--", "new"])
        self.assertIn("COMMIT: RED", out.getvalue())  # no GREEN full gate holds it: what matters is the lock
        self.assertFalse(self.lock.exists(), "landing.lock stayed held")

    def standalone_verify(self):
        loader = SourceFileLoader("verify_under_test_standalone", str(self.repo / "real-verify"))
        verify = module_from_spec(spec_from_loader(loader.name, loader))
        environment = mock.patch.dict(os.environ, self.env, clear=True)
        environment.start()
        self.addCleanup(environment.stop)
        loader.exec_module(verify)
        verify.commit_wait = mock.Mock(return_value=0)
        return verify

    def test_standalone_stop_as_lock_is_made(self):
        verify = self.standalone_verify()
        real_mkdir = Path.mkdir

        def mkdir(path, *args, **kwargs):
            real_mkdir(path, *args, **kwargs)
            if path == self.lock.resolve():
                os.kill(os.getpid(), signal.SIGTERM)

        with mock.patch.object(Path, "mkdir", mkdir), self.assertRaises(SystemExit) as stopped:
            verify.commit_main([])
        self.assertEqual(stopped.exception.code, 128 + signal.SIGTERM)
        verify.commit_wait.assert_not_called()
        self.assertFalse(self.lock.exists())

    def test_standalone_stop_after_marker_is_made(self):
        verify = self.standalone_verify()
        real_write = Path.write_bytes

        def write_bytes(path, data):
            result = real_write(path, data)
            if path.name.startswith("held-"):
                os.kill(os.getpid(), signal.SIGINT)
            return result

        with mock.patch.object(Path, "write_bytes", write_bytes), self.assertRaises(KeyboardInterrupt):
            verify.commit_main([])
        verify.commit_wait.assert_not_called()
        self.assertFalse(self.lock.exists())

    def test_standalone_partial_owner_write(self):
        verify = self.standalone_verify()
        real_write = Path.write_bytes

        def write_bytes(path, data):
            if path.name == "owner":
                real_write(path, data[:9])
                raise OSError("No space left on device")
            return real_write(path, data)

        with mock.patch.object(Path, "write_bytes", write_bytes), self.assertRaisesRegex(OSError, "No space"):
            verify.commit_main([])
        verify.commit_wait.assert_not_called()
        self.assertFalse(self.lock.exists())

    def test_standalone_marker_write_fails(self):
        for made in (False, True):
            with self.subTest(made=made):
                verify = self.standalone_verify()
                real_write = Path.write_bytes

                def write_bytes(path, data):
                    if path.name.startswith("held-"):
                        if made:
                            real_write(path, data)
                        raise OSError("No space left on device")
                    return real_write(path, data)

                with mock.patch.object(Path, "write_bytes", write_bytes), self.assertRaisesRegex(OSError, "No space"):
                    verify.commit_main([])
                verify.commit_wait.assert_not_called()
                self.assertFalse(self.lock.exists())

    def test_standalone_second_stop_during_release(self):
        verify = self.standalone_verify()
        verify.commit_wait.side_effect = lambda argv: os.kill(os.getpid(), signal.SIGTERM)
        real_unlink = Path.unlink

        def unlink(path, *args, **kwargs):
            real_unlink(path, *args, **kwargs)
            if path == self.lock.resolve() / "owner":
                os.kill(os.getpid(), signal.SIGHUP)

        with mock.patch.object(Path, "unlink", unlink), self.assertRaises(SystemExit) as stopped:
            verify.commit_main([])
        self.assertEqual(stopped.exception.code, 128 + signal.SIGTERM)
        self.assertFalse(self.lock.exists())

    def test_standalone_replaced_lock_is_not_removed(self):
        verify = self.standalone_verify()
        real_write = Path.write_bytes

        def write_bytes(path, data):
            if path.name == "owner":
                real_write(path, b"")
                shutil.rmtree(self.lock)
                self.lock.mkdir()
                real_write(self.lock / "owner", b"")
                real_write(self.lock / "held-other", b"")
                raise OSError("No space left on device")
            return real_write(path, data)

        with mock.patch.object(Path, "write_bytes", write_bytes), self.assertRaisesRegex(OSError, "No space"):
            verify.commit_main([])
        self.assertEqual(sorted(path.name for path in self.lock.iterdir()), ["held-other", "owner"])

    def test_a_red_after_the_push_says_the_push_finished(self):
        # landnits3: a RED that came after the push said nothing of it, so a reader could land the patch again
        land = self.land_module("land_under_test_pushed")
        real_remote = land.remote
        land.remote = lambda: "0" * 40 if land.PUSHED else real_remote()
        code, out = self.run_land_in_process(land)
        self.assertEqual(code, 1, out)
        self.assertIn("LAND: RED could not confirm the pushed commit", out)
        self.assertIn(f"The push of {land.PUSHED[0]} had finished", out)
        self.assertEqual(self.call("git", "show", "origin/main:one file"), "after\n")

    def test_the_push_never_waits_for_a_terminal(self):
        # idg-ki0n: a push that needs a credential fails at once with git's own reason
        fake = self.repo.parent / "bin"
        fake.mkdir()
        seen = self.repo.parent / "prompt-seen"
        seen_remote = self.repo.parent / "prompt-seen-remote"
        (fake / "git").write_text(f'#!/bin/sh\ncase "$1" in push) echo "[$GIT_TERMINAL_PROMPT]" > "{seen}" ;; ls-remote) echo "[$GIT_TERMINAL_PROMPT]" > "{seen_remote}" ;; esac\n'
                                  f'exec {shlex.quote(shutil.which("git"))} "$@"\n')
        (fake / "git").chmod(0o755)
        proc = subprocess.run(["./land", "../change.patch", "-m", "first"], cwd=self.repo, text=True,
                              env=dict(self.env, PATH=f"{fake}:{self.env['PATH']}"),
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        self.assertIn("LAND: GREEN", proc.stdout)
        self.assertEqual(seen.read_text().strip(), "[0]")
        self.assertEqual(seen_remote.read_text().strip(), "[0]")

    def test_commit_guard(self):
        self.lock.mkdir(parents=True)
        (self.lock / "owner").write_text("other agent")
        shutil.copy2(SOURCE / "verify", self.repo / "verify")
        self.assertIn("COMMIT: RED reason=landing-locked",
                      self.call("./commit", "-m", "busy", "--", "new", check=False))
        self.assertEqual((self.lock / "owner").read_text(), "other agent")


FAKE_QUEUE = """#!/bin/sh
# Stands in for ~/.claude/bin/queue: records what the gate asked for and then, by FAKE_QUEUE_MODE,
#   leave   leaves without running anything, as the queue does when its caller has gone (exit 75)
#   ran     starts the run (writes a byte to the pipe the gate named, as the run inside would) and exits 5
#   waiting never admits the run: it waits (at most a minute) to be stopped, as a queue does
#   stopped starts a run that only waits to be told to stop, as the queue's sh and the gate do:
#           the sh's trap runs after its foreground command ends, the command's on the signal itself
echo $$ > "$QUEUE_PID"   # the group's leader: the checks stop the whole group, whatever happens
{ echo "ARGC=$#"; for a in "$@"; do echo "ARG=$a"; done; echo "RUN_SIZE=$RUN_SIZE"; echo "PWD=$PWD"; echo "ALIVE=$IDIOGRAPH_VERIFY_ALIVE"; } > "$QUEUE_LOG"
case "$FAKE_QUEUE_MODE" in
  ran) eval "echo ran >&$IDIOGRAPH_VERIFY_RAN"; echo "VERIFY: from the run inside"; exit 5 ;;
  waiting) i=0; while [ $i -lt 600 ]; do sleep 0.1; i=$((i+1)); done; exit 0 ;;
  stopped)
    trap 'exit 143' TERM
    sh -c 'trap "echo released > \"$QUEUE_CLEAN\"; exit 143" TERM; echo ran >&$IDIOGRAPH_VERIFY_RAN; : > "$QUEUE_READY"; i=0; while [ $i -lt 600 ]; do sleep 0.1; i=$((i+1)); done'
    exit $? ;;
  *) echo "queue: the caller has gone; leaving the queue without running" >&2; exit "${FAKE_QUEUE_EXIT:-75}" ;;
esac
"""


@unittest.skipUnless(os.name == "posix", "the queue command is sh")
class QueuedGate(unittest.TestCase):
    """A full ./verify goes through the machine queue's own points, not its own count (idg-uls7)."""

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.dir = Path(temp.name)
        self.gate = self.dir / "verify"
        shutil.copy2(SOURCE / "verify", self.gate)
        self.queue = self.dir / "queue"
        self.queue.write_text(FAKE_QUEUE)
        self.queue.chmod(0o755)
        self.log = self.dir / "queue.log"
        self.pidfile = self.dir / "queue.pid"
        self.addCleanup(self.stop_queue_group)
        # What the gate's own suite sets (HEAVY_RUN above all) must not reach these checks: they
        # are run inside a queued full gate, which sets it for everything it starts.
        patch = mock.patch.dict(os.environ)
        patch.start()
        self.addCleanup(patch.stop)
        for name in [k for k in os.environ if k.startswith(("GIT_", "IDIOGRAPH_", "HEAVY_", "RUN_"))]:
            del os.environ[name]
        patch = mock.patch.object(sys, "argv", ["verify"])
        patch.start()
        self.addCleanup(patch.stop)
        self.env = dict(os.environ, IDIOGRAPH_VERIFY_TMP=str(self.dir),
                        IDIOGRAPH_QUEUE_COMMAND=str(self.queue), QUEUE_LOG=str(self.log),
                        QUEUE_PID=str(self.pidfile), IDIOGRAPH_VERIFY_POLL="0.2",
                        HOME=str(self.dir))

    def stop_queue_group(self):
        """Whatever a check started, failed or not: the fake queue's group, which the gate made."""
        try:
            os.killpg(int(self.pidfile.read_text().split()[0]), signal.SIGKILL)
        except (OSError, ValueError, IndexError):
            pass

    def run_gate(self, *args, env=None, **more):
        return subprocess.run([sys.executable, str(self.gate), *args], cwd=self.dir,
                              env={**(env or self.env), **more}, text=True, timeout=60,
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT)

    def module(self):
        for number in (signal.SIGTERM, signal.SIGHUP):
            self.addCleanup(signal.signal, number, signal.getsignal(number))
        loader = SourceFileLoader("verify_under_test", str(self.gate))
        module = module_from_spec(spec_from_loader(loader.name, loader))
        loader.exec_module(module)
        return module

    def stubs(self, main):
        calls = []
        main.requeue = lambda *a: calls.append("requeue")
        main.gate = lambda mode, queued=False: calls.append((mode, queued)) or 0
        return calls

    def test_full_run_asks_the_queue_for_heavy(self):
        done = self.run_gate(FAKE_QUEUE_MODE="leave", FAKE_QUEUE_EXIT="7")
        self.assertEqual(done.returncode, 7, done.stdout)
        lines = self.log.read_text().splitlines()
        args = [line[4:] for line in lines if line.startswith("ARG=")]
        self.assertEqual(args[:2], ["idiograph", "verify-full"])
        self.assertEqual(Path(args[3]).resolve(), self.gate.resolve())
        self.assertEqual(args[4:], [])
        self.assertIn("RUN_SIZE=heavy", lines)

    def test_a_queue_that_leaves_without_running_ends_in_a_red_verdict(self):
        done = self.run_gate(FAKE_QUEUE_MODE="leave")
        self.assertEqual(done.returncode, 75, done.stdout)
        last = done.stdout.splitlines()[-1]
        self.assertTrue(last.startswith("VERIFY: RED merge=no mode=full "), done.stdout)
        self.assertIn("reason=queue-left-75", last)

    def test_a_run_the_queue_started_keeps_its_own_last_line_and_code(self):
        done = self.run_gate(FAKE_QUEUE_MODE="ran")
        self.assertEqual(done.returncode, 5, done.stdout)
        self.assertEqual(done.stdout.splitlines()[-1], "VERIFY: from the run inside")
        self.assertNotIn("queue-left", done.stdout)

    def test_a_stop_reaches_the_run_inside_and_it_lets_go(self):
        ready, clean = self.dir / "ready", self.dir / "clean"
        proc = subprocess.Popen([sys.executable, str(self.gate)], cwd=self.dir, text=True,
                                env={**self.env, "FAKE_QUEUE_MODE": "stopped", "QUEUE_READY": str(ready),
                                     "QUEUE_CLEAN": str(clean)},
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        self.addCleanup(proc.kill)
        for _ in range(300):
            if ready.exists():
                break
            time.sleep(0.1)
        self.assertTrue(ready.exists(), "the run inside never started")
        proc.send_signal(signal.SIGTERM)
        out, _ = proc.communicate(timeout=20)
        self.assertEqual(proc.returncode, 143, out)
        proc.stdout.close()
        self.assertEqual(clean.read_text().strip(), "released", out)

    def test_arguments_and_a_wrong_size_are_kept_right(self):
        done = self.run_gate("--no-such", FAKE_QUEUE_MODE="leave", RUN_SIZE="light")
        self.assertEqual(done.returncode, 75)
        lines = self.log.read_text().splitlines()
        self.assertEqual([line for line in lines if line.startswith("ARG=")][-1], "ARG=--no-such")
        self.assertIn("RUN_SIZE=heavy", lines)

    def test_fast_and_docs_stay_out_of_the_queue(self):
        main = self.module()
        calls = self.stubs(main)
        for flag in ("--fast", "--docs"):
            sys.argv = ["verify", flag]
            self.assertEqual(main.main(), 0)
        self.assertEqual(calls, [("fast", False), ("docs", False)])

    def test_inside_a_queue_run_it_neither_requeues_nor_counts(self):
        main = self.module()
        calls = self.stubs(main)
        os.environ["HEAVY_RUN"] = "idiograph-1"
        os.environ["IDIOGRAPH_QUEUE_COMMAND"] = str(self.queue)
        self.assertEqual(main.main(), 0)
        self.assertEqual(calls, [("full", True)])

    def test_no_queue_command_keeps_its_own_wait(self):
        main = self.module()
        calls = self.stubs(main)
        os.environ["IDIOGRAPH_QUEUE_COMMAND"] = str(self.dir / "absent")
        self.assertEqual(main.main(), 0)
        self.assertEqual(calls, [("full", False)])

    def test_a_queue_that_cannot_start_falls_back_to_its_own_wait(self):
        main = self.module()
        calls = []
        main.gate = lambda mode, queued=False: calls.append((mode, queued)) or 0
        broken = self.dir / "broken"
        broken.write_text("not a program\n")
        broken.chmod(0o755)
        os.environ["IDIOGRAPH_QUEUE_COMMAND"] = str(broken)
        self.assertEqual(main.main(), 0)
        self.assertEqual(calls, [("full", False)])

    def test_a_test_run_does_not_queue(self):
        main = self.module()
        for name in ("IDIOGRAPH_VERIFY_TMP", "IDIOGRAPH_MACHINE_LOAD",
                     "IDIOGRAPH_MACHINE_QUEUES"):
            with mock.patch.dict(os.environ, {name: str(self.dir)}):
                os.environ.pop("IDIOGRAPH_QUEUE_COMMAND", None)
                self.assertIsNone(main.queue_command(), name)

    def test_the_queue_in_the_home_folder_is_the_default_and_a_test_environment_keeps_it_out(self):
        # In this process, never a real gate: a run the queue was not asked for would take the
        # machine's locks in /tmp.
        home = self.dir / ".claude" / "bin"
        home.mkdir(parents=True)
        shutil.copy2(self.queue, home / "queue")
        os.environ["HOME"] = str(self.dir)
        main = self.module()
        self.assertEqual(main.queue_command(), home / "queue")
        for name in ("IDIOGRAPH_VERIFY_TMP", "IDIOGRAPH_MACHINE_LOAD"):
            with mock.patch.dict(os.environ, {name: str(self.dir)}):
                self.assertIsNone(main.queue_command(), name)

    def test_the_own_wait_has_no_cap_and_starts_nothing_early(self):
        # idg-8pfz: the wait used to give up after MACHINE_CAP (an hour) and run anyway. Here the
        # clock jumps four hours at each look and the place stays held for five looks: the wait
        # must go on until it is free, say once that it is overdue, and never "run anyway".
        main = self.module()
        self.assertFalse(hasattr(main, "MACHINE_CAP"))
        folder = self.dir / "load"
        (folder / "waiting").mkdir(parents=True)
        with mock.patch.dict(os.environ, {"IDIOGRAPH_MACHINE_LOAD": str(folder)}):
            place = main.MachinePlace()
        self.assertFalse(hasattr(place, "cap"))
        looks, now = [], [1_000_000.0]
        place.busy = lambda: looks.append(1) or ("the 2 heavy places held" if len(looks) < 6 else None)
        place.started_inside = lambda: None

        def clock():
            return now[0]

        def sleep(seconds):
            now[0] += 4 * 3600

        out = io.StringIO()
        with mock.patch.object(main.time, "time", clock), mock.patch.object(main.time, "monotonic", clock), \
                mock.patch.object(main.time, "sleep", sleep), \
                mock.patch.dict(os.environ, {"HEAVY_NO_WAIT": ""}), contextlib.redirect_stdout(out):
            place.wait()
        text = out.getvalue()
        self.assertEqual(len(looks), 6, text)
        self.assertEqual(text.count("overdue"), 1, text)
        self.assertNotIn("anyway", text)
        self.assertTrue(place.how.startswith("waited "), place.how)
        self.assertFalse(place.how.startswith("waited the cap"), place.how)

    def test_the_cap_variable_is_no_longer_read(self):
        main = self.module()
        self.assertNotIn("IDIOGRAPH_MACHINE_CAP", main.TEST_ENV)
        with mock.patch.dict(os.environ, {"IDIOGRAPH_MACHINE_CAP": "5"}):
            os.environ.pop("IDIOGRAPH_QUEUE_COMMAND", None)
            self.assertIsNone(main.test_env_set())

    def test_a_test_environment_that_keeps_the_queue_out_says_so(self):
        home = self.dir / ".claude" / "bin"
        home.mkdir(parents=True)
        shutil.copy2(self.queue, home / "queue")
        os.environ["HOME"] = str(self.dir)
        main = self.module()
        self.stubs(main)
        os.environ["IDIOGRAPH_MACHINE_QUEUES"] = str(self.dir)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(main.main(), 0)
        self.assertIn("not queuing: IDIOGRAPH_MACHINE_QUEUES is set", out.getvalue())

    def look_for(self, out, text="VERIFY:", seconds=10):
        for _ in range(int(seconds * 10)):
            if out.exists() and text in out.read_text():
                break
            time.sleep(0.1)
        return out.read_text() if out.exists() else ""

    def test_a_gate_whose_caller_has_gone_leaves_the_queue_but_a_detached_one_stays(self):
        for detached, wanted in (("", True), ("1", False)):
            out = self.dir / f"out{detached}"
            env = {**self.env, "FAKE_QUEUE_MODE": "waiting", "HEAVY_DETACHED": detached}
            # the shell stays until the queue has started, so the gate has a caller to lose, and then ends
            pids = self.dir / f"gate{detached}.pid"
            subprocess.run(["sh", "-c", f'"{sys.executable}" "{self.gate}" > "{out}" 2>&1 & echo $! > "{pids}"; '
                            f'while [ ! -s "{self.pidfile}" ]; do sleep 0.1; done'],
                           cwd=self.dir, env=env, timeout=30)
            self.addCleanup(self.stop_gate, pids)
            text = self.look_for(out, seconds=10 if wanted else 3)
            self.assertEqual("reason=queue-left-caller-gone" in text, wanted, text)
            self.stop_queue_group()
            self.pidfile.unlink(missing_ok=True)

    def test_a_gate_started_under_init_has_no_caller_to_lose(self):
        # idg-3vxe: a gate whose parent was init from the start (`( ./verify & )`, a launchd job) counted its
        # caller gone at the first look and left the queue after two seconds
        out = self.dir / "out-init"
        env = {**self.env, "FAKE_QUEUE_MODE": "waiting"}
        # the shell has ended when the gate starts (it execs once the file the check makes after the shell has gone is
        # there), so init is its parent from the start, however long the shell took to end
        go = self.dir / "go-init"
        subprocess.run(["sh", "-c", f'( while [ ! -e "{go}" ]; do sleep 0.1; done; exec "{sys.executable}" "{self.gate}" > "{out}" 2>&1 ) &'],
                       cwd=self.dir, env=env, timeout=30)
        self.addCleanup(go.touch)  # a subshell left waiting by a failure ends
        go.touch()
        self.addCleanup(self.stop_queue_group)
        for _ in range(100):  # the queue has started, so the gate is up and has looked at its parent
            if self.pidfile.exists() and self.pidfile.read_text().strip():
                break
            time.sleep(0.1)
        self.assertTrue(self.pidfile.exists(), "the gate never reached the queue")
        text = self.look_for(out, seconds=3)  # fifteen looks at 0.2 s
        self.assertNotIn("VERIFY:", text)
        self.assertEqual(subprocess.run(["kill", "-0", str(self.queue_pid())]).returncode, 0, text)

    def queue_pid(self):
        return int(self.pidfile.read_text().split()[0])

    def held_place(self):
        """A machine-load folder whose two places are held by a live process, so a gate's own wait waits."""
        folder = self.dir / "load"
        (folder / "waiting").mkdir(parents=True)
        holder = subprocess.Popen(["sleep", "300"])
        self.addCleanup(lambda: (holder.kill(), holder.wait()))
        (folder / "held.json").write_text(json.dumps(
            {"project": "other", "pid": holder.pid, "kind": "build", "places": 2,
             "startedAt": int(time.time() * 1000)}) + "\n")
        return folder

    def waiting_gate(self, folder, out, pids, after="", **more):
        """A gate on its own wait (no queue command) whose shell stays until the gate says it waits, then ends
        (`after` is run by the shell first)."""
        env = {**self.env, "IDIOGRAPH_MACHINE_LOAD": str(folder), **more}
        env.pop("IDIOGRAPH_QUEUE_COMMAND", None)
        subprocess.run(["sh", "-c", f'"{sys.executable}" "{self.gate}" > "{out}" 2>&1 & echo $! > "{pids}"; '
                        f'while ! grep -q "waiting:" "{out}" 2>/dev/null; do sleep 0.1; done; {after}'],
                       cwd=self.dir, env=env, timeout=30)
        self.addCleanup(self.stop_gate, pids)

    @staticmethod
    def stop_gate(pids):
        try:
            os.kill(int(pids.read_text().split()[0]), signal.SIGKILL)
        except (OSError, ValueError, IndexError):
            pass

    def test_the_own_waits_verdict_is_the_last_line_even_when_its_waiter_file_will_not_go(self):
        # idg-ki0n: release() ran after the verdict, so a failed removal printed its line below it
        folder, out, pids = self.held_place(), self.dir / "out-last", self.dir / "last.pid"
        waiting = folder / "waiting"
        self.addCleanup(waiting.chmod, 0o755)
        self.waiting_gate(folder, out, pids, after=f'chmod 555 "{waiting}"')  # the file cannot be unlinked from now on
        text = self.look_for(out)
        self.assertIn("reason=queue-left-caller-gone", text)
        time.sleep(0.5)  # a line that follows the verdict has been printed by now
        text = out.read_text()
        self.assertEqual(text.splitlines()[-1].split()[0:2], ["VERIFY:", "RED"], text)

    def test_the_own_wait_leaves_when_its_caller_has_gone(self):
        # idg-1z6l: with no queue command the wait went on for ever once its caller had gone
        folder, out, pids = self.held_place(), self.dir / "out-wait", self.dir / "wait.pid"
        self.waiting_gate(folder, out, pids)
        text = self.look_for(out)
        self.assertIn("reason=queue-left-caller-gone", text)
        self.assertEqual(text.splitlines()[-1].split()[0:2], ["VERIFY:", "RED"], text)
        for _ in range(50):
            if not list((folder / "waiting").glob("*.json")):
                break
            time.sleep(0.1)
        self.assertFalse(list((folder / "waiting").glob("*.json")), "its waiter file stayed")

    def test_the_own_wait_of_a_detached_gate_goes_on(self):
        folder, out, pids = self.held_place(), self.dir / "out-wait-detached", self.dir / "wait-detached.pid"
        self.waiting_gate(folder, out, pids, HEAVY_DETACHED="1")
        text = self.look_for(out, seconds=3)
        self.assertNotIn("VERIFY:", text)
        self.assertEqual(subprocess.run(["kill", "-0", pids.read_text().split()[0]]).returncode, 0, text)

    def test_the_run_inside_stops_its_group_when_the_outer_gate_goes_even_unreaped(self):
        # The outer holds the pipe's write end and is killed but not reaped: a zombie, as under a
        # ./land that reads the gate's pipe. Only the pipe tells.
        read, write = os.pipe()
        outer = subprocess.Popen(["sleep", "60"], pass_fds=(write,))
        self.addCleanup(outer.kill)
        os.close(write)
        code = ("import os, signal, subprocess, sys, time\n"
                "from importlib.machinery import SourceFileLoader\n"
                "from importlib.util import module_from_spec, spec_from_loader\n"
                "l = SourceFileLoader('v', sys.argv[1]); m = module_from_spec(spec_from_loader('v', l)); l.exec_module(m)\n"
                "signal.signal(signal.SIGTERM, m.on_signal)\n"
                "kid = subprocess.Popen(['sleep', '60'])\n"
                "m.watch_alive(int(sys.argv[2]))\n"
                "print(kid.pid, flush=True)\n"
                "time.sleep(30)\n")
        proc = subprocess.Popen([sys.executable, "-c", code, str(self.gate), str(read)], text=True,
                                stdout=subprocess.PIPE, env=self.env, pass_fds=(read,),
                                start_new_session=True)  # as the queue's group is
        os.close(read)
        self.addCleanup(lambda: os.killpg(proc.pid, signal.SIGKILL) if proc.poll() is None else None)
        kid = int(proc.stdout.readline())
        outer.kill()  # no wait(): it stays a zombie
        self.assertEqual(proc.wait(timeout=10), 143)
        proc.stdout.close()
        for _ in range(50):  # the child of the run stops with the group, not at its next write
            try:
                os.kill(kid, 0)
            except ProcessLookupError:
                break
            time.sleep(0.1)
        else:
            self.fail("the run's child went on")

    def test_the_run_inside_is_told_it_started_and_watches_the_outer_gate(self):
        main = self.module()
        calls = self.stubs(main)
        watched = []
        main.watch_alive = watched.append
        ran_r, ran_w = os.pipe()
        alive_r, alive_w = os.pipe()
        for fd in (ran_r, alive_r, alive_w):
            self.addCleanup(os.close, fd)
        os.environ["HEAVY_RUN"] = "idiograph-1"
        os.environ[main.RAN_MARK] = str(ran_w)
        os.environ[main.ALIVE] = str(alive_r)
        self.assertEqual(main.main(), 0)
        self.assertEqual(calls, [("full", True)])
        self.assertEqual(os.read(ran_r, 10), b"x")
        self.assertEqual(watched, [alive_r])
        self.assertNotIn(main.RAN_MARK, os.environ)

    def test_a_stale_variable_in_a_shell_writes_to_no_file(self):
        main = self.module()
        calls = self.stubs(main)
        regular = self.dir / "regular"
        regular.write_text("keep me")
        fd = os.open(regular, os.O_RDWR)
        self.addCleanup(os.close, fd)
        os.environ[main.RAN_MARK] = os.environ[main.ALIVE] = str(fd)
        os.environ["HEAVY_RUN"] = "idiograph-1"
        self.assertEqual(main.main(), 0)
        self.assertEqual(regular.read_text(), "keep me")
        self.assertEqual(len(calls), 1)

    def test_the_queue_is_told_both_pipes(self):
        self.run_gate(FAKE_QUEUE_MODE="leave")
        self.assertRegex(self.log.read_text(), r"ALIVE=\d+")

    def test_a_stop_before_the_child_exists_is_not_lost(self):
        main = self.module()
        real = subprocess.Popen

        def popen(args, *a, **k):
            if str(args[0]) != str(self.queue):
                return real(args, *a, **k)  # git, for the verdict
            os.kill(os.getpid(), signal.SIGTERM)  # arrives between the handlers and the child
            raise OSError("no queue")
        for number in (signal.SIGINT,):
            self.addCleanup(signal.signal, number, signal.getsignal(number))
        out = io.StringIO()
        with mock.patch.object(main.subprocess, "Popen", popen), contextlib.redirect_stdout(out):
            with self.assertRaises(SystemExit) as caught:
                main.requeue(self.queue, [])
        self.assertEqual(caught.exception.code, 128 + signal.SIGTERM)
        self.assertIn("VERIFY: RED", out.getvalue().splitlines()[-1])


class PidAlive(unittest.TestCase):
    """idg-vr5r: on Windows os.kill(pid, 0) ends the process, so the gate never signals a pid there."""

    def module(self):
        loader = SourceFileLoader("verify_under_test_pid", str(SOURCE / "verify"))
        module = module_from_spec(spec_from_loader(loader.name, loader))
        loader.exec_module(module)
        return module

    def test_a_pid_is_never_signalled_on_windows(self):
        verify = self.module()
        asked = []
        with mock.patch.object(sys, "platform", "win32"), \
                mock.patch.object(verify, "windows_pid_alive", lambda pid: asked.append(pid) or True), \
                mock.patch.object(os, "kill", side_effect=AssertionError("os.kill on Windows ends the process")):
            self.assertTrue(verify.pid_alive(4242))
        self.assertEqual(asked, [4242])

    def test_the_windows_answer_follows_what_the_system_says(self):
        verify = self.module()
        ACCESS_DENIED, STILL_ACTIVE = 5, 259

        class Kernel:
            def __init__(self, handle, exit_code, error=0, got=1):
                self.handle, self.exit_code, self.error, self.got, self.closed = handle, exit_code, error, got, []

            def __getattr__(self, name):
                return lambda *args: getattr(self, "_" + name)(*args)

            def _OpenProcess(self, *args):
                return self.handle

            def _GetExitCodeProcess(self, handle, ref):
                ref._obj.value = self.exit_code
                return self.got

            def _CloseHandle(self, handle):
                self.closed.append(handle)

        def alive(kernel):
            with mock.patch.object(sys, "platform", "win32"), \
                    mock.patch.object(verify.ctypes, "WinDLL", lambda *a, **k: kernel, create=True), \
                    mock.patch.object(verify.ctypes, "get_last_error", lambda: kernel.error, create=True):
                return verify.pid_alive(7)
        running = Kernel(11, STILL_ACTIVE)
        self.assertTrue(alive(running))
        self.assertEqual([h.value for h in running.closed], [11])  # the handle is let go
        self.assertFalse(alive(Kernel(11, 0)))  # exited
        self.assertFalse(alive(Kernel(0, 0, error=87)))  # no such process
        self.assertTrue(alive(Kernel(0, 0, error=ACCESS_DENIED)))  # another user's
        self.assertTrue(alive(Kernel(0, 0, error=6)))  # any other error is a doubt: alive
        self.assertTrue(alive(Kernel(11, 0, got=0)))  # cannot be told: counts as alive

    @unittest.skipUnless(os.name == "posix", "signal 0 is how it is asked here")
    def test_a_pid_is_still_asked_by_signal_zero_elsewhere(self):
        verify = self.module()
        self.assertTrue(verify.pid_alive(os.getpid()))
        proc = subprocess.Popen([sys.executable, "-c", "pass"])
        proc.wait()
        self.assertFalse(verify.pid_alive(proc.pid))


class SuiteTotals(unittest.TestCase):
    """The gate's count of the suite reads one `N passed, 0 failed, N skipped` line of its own; the dots of
    the other test files (stderr, on the same pipe) must never end up in front of it."""

    def test_the_totals_line_stands_alone_behind_progress_dots(self):
        code = ("import sys\n"
                "sys.path.insert(0, sys.argv[1])\n"
                "import test_idiograph\n"
                "sys.stderr.write('.................'); sys.stderr.flush()\n"
                "test_idiograph.print_totals(['a'] * 9843, [], ['b'] * 3)\n"
                "sys.stderr.write('.................'); sys.stderr.flush()\n")
        done = subprocess.run([sys.executable, "-c", code, str(SOURCE / "tests")], text=True, timeout=120,
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT, cwd=SOURCE)
        loader = SourceFileLoader("verify_for_totals", str(SOURCE / "verify"))
        gate = module_from_spec(spec_from_loader(loader.name, loader))
        loader.exec_module(gate)
        self.assertEqual(gate.SUITE_COUNT_RX.findall(done.stdout), ["9843 passed, 0 failed, 3 skipped"],
                         done.stdout)


if __name__ == "__main__":
    unittest.main()
