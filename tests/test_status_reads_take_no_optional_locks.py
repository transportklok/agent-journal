import os
import stat
import subprocess
import tempfile
from pathlib import Path
from types import SimpleNamespace

import pytest

from journal.features.edits.support.file_modification_tracker import FileModificationTracker
from journal.features.git.support.git_data_reader import GitDataReader

SRC = Path(__file__).resolve().parents[1] / "src" / "journal"


@pytest.fixture
def recorded(monkeypatch):
    """Put a fake git first on PATH and return the file listing every argv it was run with."""
    folder = Path(tempfile.mkdtemp())
    log = folder / "argv.txt"
    script = folder / "git"
    script.write_text(f'#!/bin/sh\necho "$@" >> {log}\n')
    script.chmod(script.stat().st_mode | stat.S_IEXEC)
    monkeypatch.setenv("PATH", f"{folder}{os.pathsep}{os.environ['PATH']}")
    return log


def test_tracker_status_takes_no_optional_locks(recorded, tmp_path):
    FileModificationTracker(SimpleNamespace(root=tmp_path)).changed_paths()
    assert recorded.read_text().startswith("--no-optional-locks status")


def test_git_data_reader_status_takes_no_optional_locks(recorded, tmp_path):
    GitDataReader(SimpleNamespace(root=tmp_path)).status_files()
    assert recorded.read_text().startswith("--no-optional-locks status")


@pytest.mark.parametrize("path", ["support/worktree.py", "support/workspace_worktree.py", "features/workers/support/worker_branch.py"])
def test_other_status_reads_take_no_optional_locks(path):
    calls = [line for line in (SRC / path).read_text().splitlines() if '"status"' in line]
    assert calls and all('"--no-optional-locks", "status"' in line for line in calls)
