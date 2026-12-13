"""Exercise the shared landing command with temporary local remotes only."""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

SOURCE = Path(__file__).resolve().parents[1]
GATE = """#!/bin/sh
case "$1" in
  --commit)
    if [ "$MODE" = mismatch ]; then export IDIOGRAPH_LAND_TREE=bad; fi
    exec ./real-verify "$@" ;;
esac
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
        self.env = {k: v for k, v in os.environ.items() if not k.startswith(("GIT_", "IDIOGRAPH_"))}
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

    def test_commit_guard(self):
        self.lock.mkdir(parents=True)
        (self.lock / "owner").write_text("other agent")
        shutil.copy2(SOURCE / "verify", self.repo / "verify")
        self.assertIn("COMMIT: RED reason=landing-locked",
                      self.call("./commit", "-m", "busy", "--", "new", check=False))
        self.assertEqual((self.lock / "owner").read_text(), "other agent")
