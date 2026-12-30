from pathlib import Path

from journal.app import App
from journal.config import Config
from journal.features.workers.support.worker_runner import WorkerRunner
from journal.features.workers.support.worktree_save import WorktreeSave
from journal.features.workers.workers_options import WorkersOptions
from journal.models.worker import Worker
from journal.repositories.setting_rows import SettingRows
from journal.support.actor import Actor
from journal.support.worktree_refs import SAVED_REF, TIPS_REF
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



def test_a_journal_base_detached_so_the_project_could_take_its_branch_back_gives_way_to_the_project(tmp_path, scope):
    workspace = Workspace(tmp_path)
    app = App(Config(workspace.checkout, port=0))
    branch = app.container.get(WorkerRunner).branch
    git(workspace.checkout, "checkout", "-qb", "feature/away")
    with scope.environment(1):
        base = branch.base_checkout(workspace.checkout, "mytimeflow", "main")
    assert base is not None and base != workspace.checkout, "the project is off main, so main gets a base of its own"
    git(base, "checkout", "-q", "--detach")
    git(workspace.checkout, "checkout", "-q", "main")

    with scope.environment(1):
        again = branch.base_checkout(workspace.checkout, "mytimeflow", "main")

    assert again is not None and again.resolve() == workspace.checkout.resolve(), "the detached base is passed over for the checkout that holds main"

def removed_worker(tmp_path, monkeypatch, scope, keep_refs: bool):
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
    (folder / "draft.txt").write_text("not committed\n")
    (folder / "work.txt").write_text("edited after the commit\n")
    if keep_refs:
        app.container.get(WorktreeSave).saved(worker)
        git(workspace.checkout, "update-ref", f"{TIPS_REF}/{folder.name}", tip)
    git(workspace.checkout, "worktree", "remove", "--force", str(folder))
    git(workspace.checkout, "branch", "-D", branch.name(worker))
    return runner, worker, folder, tip


def test_a_resent_worker_whose_folder_and_branch_were_removed_gets_its_kept_commit_and_saved_files_back(tmp_path, monkeypatch, scope):
    runner, worker, folder, tip = removed_worker(tmp_path, monkeypatch, scope, keep_refs=True)

    with scope.environment(1):
        note, _ = runner.restored(worker)

    assert git(folder, "rev-parse", "HEAD") == tip, "the worktree is cut from the kept commit, not from the project's tip"
    assert (folder / "draft.txt").read_text() == "not committed\n" and (folder / "work.txt").read_text() == "edited after the commit\n", "its saved uncommitted files are back"
    assert git(folder, "diff", "--cached", "--name-only") == "", "they come back as plain uncommitted edits"
    assert "kept commit" in note and "nothing" not in note


def test_a_resent_worker_with_nothing_kept_is_told_that_nothing_came_back(tmp_path, monkeypatch, scope):
    runner, worker, folder, tip = removed_worker(tmp_path, monkeypatch, scope, keep_refs=False)

    with scope.environment(1):
        note, _ = runner.restored(worker)

    assert git(folder, "rev-parse", "HEAD") != tip and not (folder / "draft.txt").exists()
    assert "none of your earlier work came back" in note


def test_removing_a_worktree_cut_from_the_project_tip_never_replaces_the_commit_kept_for_its_worker(tmp_path, monkeypatch, scope):
    runner, worker, folder, tip = removed_worker(tmp_path, monkeypatch, scope, keep_refs=True)
    with scope.environment(1):
        runner.restored(worker)
        git(folder, "reset", "-q", "--hard", "main")
        runner.branch.let_go(worker)

    assert git(runner.branch.checkout(worker), "rev-parse", f"{TIPS_REF}/{folder.name}") == tip, "the kept commit stays reachable"


def test_a_worker_whose_folder_is_gone_and_whose_commits_sit_only_in_the_kept_refs_of_two_inner_repositories_gets_both_back(tmp_path, monkeypatch, scope):
    workspace = Workspace(tmp_path)
    app = App(Config(workspace.checkout, port=0))
    runner = app.container.get(WorkerRunner)
    branch = runner.branch
    worker = Worker(id=1, name="Lost", worktree=True, repositories=("platform", "mytimeflow"))
    folder = tmp_path / "worker"
    monkeypatch.setattr(branch, "folder", lambda worker: folder)
    monkeypatch.setattr(branch, "checkout", lambda worker: workspace.checkout)
    tips = {}
    for name in worker.repositories:
        inner = workspace.checkout / name
        inner.mkdir()
        git(inner, "init", "-q", "-b", "main")
        git(inner, "config", "user.name", "Story")
        git(inner, "config", "user.email", "story@example.com")
        (inner / "base.txt").write_text("base\n")
        git(inner, "add", "base.txt")
        git(inner, "commit", "-qm", "base")
        git(inner, "worktree", "add", "-qb", branch.name(worker), str(tmp_path / f"old-{name}"), "main")
        (tmp_path / f"old-{name}" / f"{name}.txt").write_text(f"{name} work\n")
        git(tmp_path / f"old-{name}", "add", f"{name}.txt")
        git(tmp_path / f"old-{name}", "commit", "-qm", f"{name} work")
        tips[name] = git(tmp_path / f"old-{name}", "rev-parse", "HEAD")
        git(inner, "update-ref", f"{TIPS_REF}/{folder.name}", tips[name])
        git(inner, "worktree", "remove", "--force", str(tmp_path / f"old-{name}"))
        git(inner, "branch", "-D", branch.name(worker))

    with scope.environment(1):
        runner.restored(worker)

    for name in worker.repositories:
        assert git(folder / name, "rev-parse", "HEAD") == tips[name], f"{name} stands on its kept commit"
        assert (folder / name / f"{name}.txt").read_text() == f"{name} work\n"


def test_a_retired_worker_whose_folder_has_an_older_name_is_found_and_cleared(tmp_path, monkeypatch, scope):
    workspace = Workspace(tmp_path)
    app = App(Config(workspace.checkout, port=0))
    branch = app.container.get(WorkerRunner).branch
    worker = Worker(id=7, name="Mr. Brunel's third surveyor, old", worktree=True)
    monkeypatch.setattr(branch, "checkout", lambda worker: workspace.checkout)
    older = branch.config.home / "worktrees" / "7-Mr.-Brunel's-third-surveyor,-older-spelling"
    git(workspace.checkout, "worktree", "add", "-qb", branch.name(worker), str(older), "main")

    assert branch.folder(worker) == older, "the folder git lists for the worker's branch is its folder, whatever its name"

    (older / "unsaved.txt").write_text("left behind\n")
    branch.let_go(worker)

    assert not older.exists() and (branch.removed_root / older.name).is_dir(), "the old-named folder is removed"
    assert git(workspace.checkout, "rev-parse", "--verify", f"{TIPS_REF}/{older.name}"), "its last commit is kept as a tip under the folder's own name"


def test_a_workers_ignored_review_folder_reaches_the_checkout_before_its_worktree_is_removed(tmp_path, monkeypatch, scope):
    workspace = Workspace(tmp_path)
    app = App(Config(workspace.checkout, port=0))
    branch = app.container.get(WorkerRunner).branch
    worker = Worker(id=9, name="Reviewer", worktree=True)
    folder = tmp_path / "worker"
    monkeypatch.setattr(branch, "folder", lambda worker: folder)
    monkeypatch.setattr(branch, "checkout", lambda worker: workspace.checkout)
    (workspace.checkout / ".gitignore").write_text(".workspaces/review/\n")
    git(workspace.checkout, "add", ".gitignore")
    git(workspace.checkout, "commit", "-qm", "ignore review pages")
    git(workspace.checkout, "worktree", "add", "-qb", branch.name(worker), str(folder), "main")
    (folder / ".workspaces/review/login-security/shots").mkdir(parents=True)
    (folder / ".workspaces/review/login-security/index.html").write_text("<h1>draft</h1>\n")
    (folder / ".workspaces/review/login-security/shots/1.png").write_bytes(b"png")

    with scope.environment(1):
        app.container.get(SettingRows).set(WorkersOptions.KEPT_PATHS.key, [".workspaces/review/"], Actor.user(1))
        assert branch.remaining(worker) == [], "git sees nothing left in the worktree, so a retirement removes it"
        branch.merge_commit(worker)
        assert (workspace.checkout / ".workspaces/review/login-security/index.html").is_file(), "the merge hands the review page to the checkout"
        (folder / ".workspaces/review/login-security/index.html").write_text("<h1>review</h1>\n")
        branch.let_go(worker)

    review = workspace.checkout / ".workspaces/review/login-security"
    assert not folder.exists(), "the worktree is removed"
    assert (review / "index.html").read_text() == "<h1>review</h1>\n" and (review / "shots/1.png").read_bytes() == b"png", "the review page as it was last, and its shots, are in the checkout once the worktree is gone"
