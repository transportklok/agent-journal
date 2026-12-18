from pathlib import Path

from journal.app import App
from journal.config import Config
from journal.features.workers.support.worker_runner import WorkerRunner
from journal.models.worker import Worker
from tests.test_carry_branch import Workspace, git


def test_a_worker_whose_worktree_folder_was_deleted_after_its_clock_out_gets_it_back_from_its_branch(tmp_path, monkeypatch, scope):
    workspace = Workspace(tmp_path)
    app = App(Config(workspace.checkout, port=0))
    runner = app.container.get(WorkerRunner)
    branch = runner.branch
    worker = Worker(id=1, name="Lost", worktree=True)
    folder = tmp_path / "worker"
    monkeypatch.setattr(branch, "folder", lambda worker: folder)
    monkeypatch.setattr(branch, "checkout", lambda worker: workspace.checkout)
    git(workspace.checkout, "worktree", "add", "-qb", branch.name(worker), str(folder), "main")
    (folder / "work.txt").write_text("committed\n")
    git(folder, "add", "work.txt")
    git(folder, "commit", "-qm", "the worker's commit")
    tip = git(folder, "rev-parse", "HEAD")
    for child in sorted(folder.rglob("*"), reverse=True):
        child.unlink() if child.is_file() or child.is_symlink() else child.rmdir()
    folder.rmdir()

    with scope.environment(1):
        note, repositories = runner.restored(worker)

    assert str(folder) in note and branch.name(worker) in note, "the worker is told its worktree was put back"
    assert git(folder, "rev-parse", "HEAD") == tip and (folder / "work.txt").read_text() == "committed\n", "its own commits are in the folder again"
    assert runner.restored(worker) == ("", repositories), "a folder that is there is left alone"


def test_a_branch_checked_out_in_another_workers_removed_folder_is_never_the_base_of_a_merge(tmp_path, scope):
    workspace = Workspace(tmp_path)
    app = App(Config(workspace.checkout, port=0))
    branch = app.container.get(WorkerRunner).branch
    removed = tmp_path / "removed-worker" / "website"
    git(workspace.checkout, "worktree", "add", "-qb", "feature/line", str(removed), "main")
    for child in sorted(removed.rglob("*"), reverse=True):
        child.unlink() if child.is_file() or child.is_symlink() else child.rmdir()
    removed.rmdir()

    with scope.environment(1):
        base = branch.base_checkout(workspace.checkout, "website", "feature/line")

    assert base is not None and base.is_dir() and base != removed, "the stale worktree entry is pruned and the base is a folder that exists"
