# Starts real processes, so it is a file of its own that the default run leaves out.
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from journal.support.timed_git import TimedGit

REAL_GIT = "/usr/bin/git"
FAKE_GIT = f"""#!/bin/sh
case "$*" in
  *rev-parse*) exec {REAL_GIT} "$@" ;;
esac
trap '' TERM
touch "$({REAL_GIT} rev-parse --absolute-git-dir)/index.lock"
sleep 30
"""


class TimedGitTest(unittest.TestCase):
    """A git call that runs past its time limit is stopped and leaves no index.lock behind."""

    def test_killed_git_leaves_no_index_lock(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            repo, bin_dir = Path(folder) / "repo", Path(folder) / "bin"
            repo.mkdir()
            bin_dir.mkdir()
            subprocess.run([REAL_GIT, "init", "-q", str(repo)], check=True)
            fake = bin_dir / "git"
            fake.write_text(FAKE_GIT)
            fake.chmod(0o755)
            with mock.patch.dict(os.environ, {"PATH": f"{bin_dir}:{os.environ['PATH']}"}), mock.patch("journal.support.timed_git.TERMINATE_SECONDS", 1):
                with self.assertRaises(subprocess.TimeoutExpired):
                    TimedGit().run(["git", "add", "-A"], repo, 1)

            self.assertFalse((repo / ".git" / "index.lock").exists())

    def test_fast_git_returns_its_output(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            done = TimedGit().run(["git", "--version"], Path(folder), 10)

            self.assertEqual(0, done.returncode)
            self.assertIn("git version", done.stdout)
