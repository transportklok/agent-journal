import subprocess
from pathlib import Path

import pytest

from journal.app import App
from journal.config import Config
from journal.features.workers.support.carry_branch import CarryBranch
from journal.features.workers.support.worker_branch import WorkerBranch
from journal.features.workers.support.worker_repository import WorkerRepository
from journal.models.worker import Worker
from journal.repositories.setting_rows import SettingRows
from journal.support.actor import Actor
from journal.support.time_source import TimeSource
from journal.support.worktree_refs import BASES_REF

IDENTITY = ("-c", "user.name=Story", "-c", "user.email=story@example.com")


def git(folder: Path, *argv: str) -> str:
    return subprocess.run(["git", *IDENTITY, *argv], cwd=folder, capture_output=True, text=True, timeout=30, check=True).stdout.strip()


def is_ancestor(folder: Path, ancestor: str, descendant: str) -> bool:
    return subprocess.run(["git", "merge-base", "--is-ancestor", ancestor, descendant], cwd=folder, timeout=30).returncode == 0


class Workspace:
    """A bare origin, the project's checkout of it, and a host clone that merges the delivered pull requests as GitHub does, by merge commit."""

    def __init__(self, root: Path) -> None:
        self.origin, self.checkout, self.host = root / "origin.git", root / "checkout", root / "host"
        git(root, "init", "-q", "--bare", "-b", "main", str(self.origin))
        git(root, "clone", "-q", str(self.origin), str(self.checkout))
        git(self.checkout, "config", "user.name", "Story")
        git(self.checkout, "config", "user.email", "story@example.com")
        (self.checkout / "README.md").write_text("start\n")
        git(self.checkout, "add", "README.md")
        git(self.checkout, "commit", "-qm", "start")
        git(self.checkout, "push", "-q", "origin", "main")
        git(root, "clone", "-q", str(self.origin), str(self.host))
        self.waiting: list[tuple[str, str]] = []

    def worker_merged(self, carry: CarryBranch, name: str) -> None:
        """A worker's commit cut from the carry ref, rebased and taken in as the journal does, and its commits delivered as a pull request from origin's main."""
        carry.refreshed(self.checkout)
        ref = carry.ref(self.checkout)
        before = git(self.checkout, "rev-parse", ref)
        git(self.checkout, "branch", "-q", "-f", f"worker/{name}", before)
        git(self.checkout, "checkout", "-q", f"worker/{name}")
        (self.checkout / f"{name}.txt").write_text(f"{name}\n")
        git(self.checkout, "add", f"{name}.txt")
        git(self.checkout, "commit", "-qm", name)
        tip = git(self.checkout, "rev-parse", "HEAD")
        git(self.checkout, "checkout", "-q", "main")
        assert carry.taken_in(self.checkout, tip) == "", "the worker's rebased tip moves the carry ref forward"
        self.waiting.append((name, git(self.checkout, "diff", "--binary", before, tip) + "\n"))

    def carried(self, carry: CarryBranch, text: str) -> str:
        """A worker's commit that sets README.md to text, taken into the carry ref; its sha."""
        git(self.checkout, "checkout", "-q", "-B", "worker/readme", carry.ref(self.checkout))
        (self.checkout / "README.md").write_text(text)
        git(self.checkout, "commit", "-qam", f"README says {text.strip()}")
        tip = git(self.checkout, "rev-parse", "HEAD")
        git(self.checkout, "checkout", "-q", "main")
        assert carry.taken_in(self.checkout, tip) == ""
        return tip

    def origin_committed(self, text: str) -> str:
        """A commit on origin's main that sets README.md to text; its sha."""
        git(self.host, "fetch", "-q", "origin")
        git(self.host, "checkout", "-q", "-B", "main", "origin/main")
        (self.host / "README.md").write_text(text)
        git(self.host, "commit", "-qam", f"Task: README says {text.strip()}")
        git(self.host, "push", "-q", "origin", "main")
        return git(self.host, "rev-parse", "HEAD")

    def pull_request_merged(self) -> None:
        """The oldest waiting pull request, its patch on a branch from origin's main, merged into main by merge commit."""
        name, patch = self.waiting.pop(0)
        git(self.host, "fetch", "-q", "origin")
        git(self.host, "checkout", "-q", "-B", f"feature/{name}", "origin/main")
        subprocess.run(["git", "apply", "--index"], cwd=self.host, input=patch, text=True, timeout=30, check=True)
        git(self.host, "commit", "-qm", f"Task: {name}")
        git(self.host, "checkout", "-q", "-B", "main", "origin/main")
        git(self.host, "merge", "-q", "--no-ff", "-m", f"Merge {name}", f"feature/{name}")
        git(self.host, "push", "-q", "origin", "main")

    def pull_is_a_fast_forward(self) -> bool:
        """What make env pull does to the checkout's main: fetch, then take origin's main in only by fast-forward."""
        git(self.checkout, "fetch", "-q", "origin")
        return subprocess.run(["git", "merge", "--ff-only", "-q", "origin/main"], cwd=self.checkout, capture_output=True, timeout=30).returncode == 0

    def main_is_level_or_behind(self) -> bool:
        git(self.checkout, "fetch", "-q", "origin")
        return is_ancestor(self.checkout, "main", "origin/main")


@pytest.fixture
def carry(connection, bus, scope) -> CarryBranch:
    settings = SettingRows(connection, bus, scope, TimeSource())
    with scope.environment(1):
        settings.set("workers.carry_merges", True, Actor.user(1))
    return CarryBranch(settings)


def test_origins_copy_of_a_branch_outside_the_clones_refspec_is_fetched_fresh(tmp_path, carry):
    """Task 8031 (9 Dec): a clone fetching main alone never moved origin's feature/payroll-framework-v2, and the journal's bases fell 573 commits behind."""
    workspace = Workspace(tmp_path)
    git(workspace.host, "checkout", "-qb", "feature/v2")
    git(workspace.host, "push", "-q", "origin", "feature/v2")
    git(workspace.checkout, "config", "remote.origin.fetch", "+refs/heads/main:refs/remotes/origin/main")
    git(workspace.checkout, "fetch", "-q", "origin", "+refs/heads/feature/v2:refs/remotes/origin/feature/v2")
    git(workspace.checkout, "checkout", "-q", "-b", "feature/v2", "origin/feature/v2")
    (workspace.host / "v2.txt").write_text("v2\n")
    git(workspace.host, "add", "v2.txt")
    git(workspace.host, "commit", "-qm", "v2 moved on")
    git(workspace.host, "push", "-q", "origin", "feature/v2")

    remote = carry.remote(workspace.checkout)

    assert git(workspace.checkout, "rev-parse", remote) == git(workspace.host, "rev-parse", "HEAD"), "origin's copy is its tip now, not the one fetched first"


def test_three_worker_merges_leave_main_level_or_behind_origin_and_every_pull_a_fast_forward(tmp_path, carry):
    workspace = Workspace(tmp_path)
    start = git(workspace.checkout, "rev-parse", "main")

    workspace.worker_merged(carry, "first")
    assert git(workspace.checkout, "rev-parse", "main") == start, "a worker's merge leaves the checkout's main where it was"
    assert workspace.main_is_level_or_behind() and workspace.pull_is_a_fast_forward()
    workspace.worker_merged(carry, "second")
    assert workspace.main_is_level_or_behind() and workspace.pull_is_a_fast_forward(), "two merges waiting on their pull requests leave main level with origin"
    workspace.pull_request_merged()
    assert workspace.main_is_level_or_behind() and workspace.pull_is_a_fast_forward(), "a landed pull request is a fast-forward for main"
    workspace.worker_merged(carry, "third")
    assert workspace.main_is_level_or_behind() and workspace.pull_is_a_fast_forward()
    workspace.pull_request_merged()
    workspace.pull_request_merged()
    assert workspace.main_is_level_or_behind() and workspace.pull_is_a_fast_forward()
    assert git(workspace.checkout, "rev-parse", "main") == git(workspace.checkout, "rev-parse", "origin/main"), "once every pull request landed, main is level with origin"
    assert all((workspace.checkout / f"{name}.txt").is_file() for name in ("first", "second", "third")), "main holds every worker's work, taken in from origin"


def test_the_carry_ref_takes_in_what_origin_merged_and_main_fast_forwards_to_it(tmp_path, carry):
    workspace = Workspace(tmp_path)
    workspace.worker_merged(carry, "first")
    workspace.pull_request_merged()

    carry.refreshed(workspace.checkout)

    ref = carry.ref(workspace.checkout)
    assert is_ancestor(workspace.checkout, "origin/main", ref), "the carry ref holds origin's merge, so the next worker rebases onto it"
    assert git(workspace.checkout, "rev-parse", "main") == git(workspace.checkout, "rev-parse", "origin/main"), "the checkout's main was fast-forwarded to origin's"


def test_a_carry_ref_moved_under_the_workers_branch_is_a_clash(tmp_path, carry):
    workspace = Workspace(tmp_path)
    carry.refreshed(workspace.checkout)
    workspace.worker_merged(carry, "first")

    stale = git(workspace.checkout, "rev-parse", "main")

    assert "moved under its branch" in carry.taken_in(workspace.checkout, stale), "a tip that does not hold the carry ref is refused, never moved backwards"


@pytest.mark.parametrize("delivered_patch", [False, True], ids=["no-worker-commit", "patch-already-upstream"])
def test_a_worker_with_no_changes_left_to_merge_is_taken_in_without_moving_the_carry_ref(
    tmp_path, carry, scope, monkeypatch, delivered_patch,
):
    workspace = Workspace(tmp_path)
    carry.refreshed(workspace.checkout)
    start = git(workspace.checkout, "rev-parse", "main")
    carry_tip = workspace.carried(carry, "another worker's unshipped changes\n")
    upstream = workspace.origin_committed("the delivered text\n")
    worker = Worker(id=1, name="Delivered", worktree=True)
    app = App(Config(workspace.checkout, port=0))
    app.container.instance(SettingRows, carry.settings)
    branch = app.container.get(WorkerBranch)
    worktree = tmp_path / "worker"
    repository = WorkerRepository(workspace.checkout, worktree, Path("."))
    monkeypatch.setattr(branch, "repositories", lambda worker: [repository])
    git(workspace.checkout, "fetch", "-q", "origin")
    git(workspace.checkout, "worktree", "add", "-qb", branch.name(worker), str(worktree), start if delivered_patch else upstream)
    git(workspace.checkout, "update-ref", f"{BASES_REF}/{branch.name(worker)}", start if delivered_patch else upstream)
    if delivered_patch:
        (worktree / "README.md").write_text("the delivered text\n")
        git(worktree, "commit", "-qam", "worker's patch")

    with scope.environment(1):
        # A worker with no commit of its own has nothing to take in: what it sits on is counted from the commit its branch was cut at
        # (task 7035), so only a worker holding a patch of its own is pending.
        assert branch.pending(worker) == ([repository] if delivered_patch else [])
        assert branch.merge_commit(worker) == ""

    assert git(worktree, "rev-parse", "HEAD") == upstream
    assert git(workspace.checkout, "rev-parse", carry.ref(workspace.checkout)) == carry_tip


def test_with_carry_merges_off_the_work_merges_into_the_checkouts_head(connection, bus, scope, tmp_path):
    carry = CarryBranch(SettingRows(connection, bus, scope, TimeSource()))

    assert carry.target(tmp_path) == "HEAD"


def test_a_new_carry_ref_starts_at_origins_branch_not_the_checkouts_head(tmp_path, carry):
    workspace = Workspace(tmp_path)
    (workspace.checkout / "local.txt").write_text("local\n")
    git(workspace.checkout, "add", "local.txt")
    git(workspace.checkout, "commit", "-qm", "local only")

    assert carry.refreshed(workspace.checkout) == ""

    assert git(workspace.checkout, "rev-parse", carry.ref(workspace.checkout)) == git(workspace.checkout, "rev-parse", "origin/main")


def test_the_merge_target_creates_a_missing_carry_ref_so_a_worker_without_commits_lists_none(tmp_path, carry):
    workspace = Workspace(tmp_path)
    ref = carry.ref(workspace.checkout)
    assert subprocess.run(["git", "rev-parse", "--verify", "-q", ref], cwd=workspace.checkout).returncode != 0

    assert carry.target(workspace.checkout) == ref

    assert git(workspace.checkout, "rev-parse", ref) == git(workspace.checkout, "rev-parse", "origin/main")
    assert git(workspace.checkout, "log", "--format=%h", "HEAD", "--not", carry.target(workspace.checkout)) == ""


def test_a_diverged_carry_ref_whose_patches_are_all_on_origin_moves_to_origins_tip_and_its_old_tip_is_saved(tmp_path, carry):
    workspace = Workspace(tmp_path)
    carry.refreshed(workspace.checkout)
    old = workspace.carried(carry, "shipped\n")
    workspace.origin_committed("shipped\n")
    tip = workspace.origin_committed("moved on\n")

    assert carry.refreshed(workspace.checkout) == "", "a carry ref whose content origin holds is no reason to refuse"

    assert git(workspace.checkout, "rev-parse", carry.ref(workspace.checkout)) == tip, "the carry ref moved to origin's tip"
    assert git(workspace.checkout, "rev-parse", f"refs/journal/saved/carry/main/{old}") == old, "its old tip is kept under the saved refs"


def test_a_diverged_carry_ref_with_unshipped_commits_is_refused_and_the_worker_rebases_onto_origin(tmp_path, carry):
    workspace = Workspace(tmp_path)
    carry.refreshed(workspace.checkout)
    unshipped = workspace.carried(carry, "only on the carry ref\n")
    tip = workspace.origin_committed("only on origin\n")

    refused = carry.refreshed(workspace.checkout)

    assert unshipped in refused and "README says only on the carry ref" in refused, "the refusal names the commit origin lacks"
    assert git(workspace.checkout, "rev-parse", carry.ref(workspace.checkout)) == unshipped, "the carry ref is left where it was"
    assert git(workspace.checkout, "rev-parse", carry.origin(workspace.checkout)) == tip, "the refused worker rebases onto origin's tip, which holds origin's line"


def test_a_diverged_carry_ref_whose_work_origin_took_in_by_squash_merge_moves_to_origins_tip(tmp_path, carry):
    """8 Dec: the carry ref's commits were delivered and squash-merged, git cherry matched none of them, and every worker's
    clock-out clashed with the carry ref for hours."""
    workspace = Workspace(tmp_path)
    carry.refreshed(workspace.checkout)
    workspace.carried(carry, "one\n")
    old = workspace.carried(carry, "two\n")
    workspace.origin_committed("two\n")
    tip = workspace.origin_committed("three\n")

    assert carry.refreshed(workspace.checkout) == "", "work origin holds, squashed into one commit, is no reason to refuse"

    assert git(workspace.checkout, "rev-parse", carry.ref(workspace.checkout)) == tip, "the carry ref moved to origin's tip"
    assert git(workspace.checkout, "rev-parse", f"refs/journal/saved/carry/main/{old}") == old, "its old tip is kept under the saved refs"


def test_a_diverged_carry_ref_whose_tasks_origin_names_moves_though_origin_redid_the_work(tmp_path, carry):
    """8 Dec: tasks 4310 and 7567 reached origin redone, so their files differed from the carry ref's and it stayed stuck."""
    workspace = Workspace(tmp_path)
    carry.refreshed(workspace.checkout)
    git(workspace.checkout, "checkout", "-q", "-B", "worker/readme", carry.ref(workspace.checkout))
    (workspace.checkout / "README.md").write_text("first try\n")
    git(workspace.checkout, "commit", "-qam", "Task 4310: README says first try")
    old = git(workspace.checkout, "rev-parse", "HEAD")
    git(workspace.checkout, "checkout", "-q", "main")
    assert carry.taken_in(workspace.checkout, old) == ""
    git(workspace.host, "fetch", "-q", "origin")
    git(workspace.host, "checkout", "-q", "-B", "main", "origin/main")
    (workspace.host / "README.md").write_text("redone\n")
    git(workspace.host, "commit", "-qam", "Task 4310: README says it, redone")
    git(workspace.host, "push", "-q", "origin", "main")
    tip = workspace.origin_committed("moved on\n")

    assert carry.refreshed(workspace.checkout) == "", "work whose task origin names is no reason to refuse"
    assert git(workspace.checkout, "rev-parse", carry.ref(workspace.checkout)) == tip


def test_the_carry_refs_own_merges_of_origin_do_not_count_as_work_without_a_task(tmp_path, carry):
    """14 Dec: Platform's carry ref merged origin over task 9335's commit, the merge changed the same files, and as a commit
    naming no task it kept every such file from counting as landed; the carry ref clashed though origin held the task's work."""
    workspace = Workspace(tmp_path)
    git(workspace.host, "fetch", "-q", "origin")
    git(workspace.host, "checkout", "-q", "-B", "main", "origin/main")
    (workspace.host / "shared.txt").write_text("one\ntwo\nthree\nfour\nfive\n")
    git(workspace.host, "add", "shared.txt")
    git(workspace.host, "commit", "-qm", "Task 5000: shared file")
    git(workspace.host, "push", "-q", "origin", "main")
    carry.refreshed(workspace.checkout)
    git(workspace.checkout, "checkout", "-q", "-B", "worker/shared", carry.ref(workspace.checkout))
    (workspace.checkout / "shared.txt").write_text("ONE\ntwo\nthree\nfour\nfive\n")
    git(workspace.checkout, "commit", "-qam", "Task 9335: shared starts loud")
    work = git(workspace.checkout, "rev-parse", "HEAD")
    git(workspace.checkout, "checkout", "-q", "main")
    assert carry.taken_in(workspace.checkout, work) == ""
    workspace.origin_committed("moved on\n")
    git(workspace.host, "checkout", "-q", "-B", "main", "origin/main")
    (workspace.host / "shared.txt").write_text("one\ntwo\nthree\nfour\nFIVE\n")
    git(workspace.host, "commit", "-qam", "Task 5001: shared ends loud")
    git(workspace.host, "push", "-q", "origin", "main")
    assert carry.refreshed(workspace.checkout) == "", "origin's change beside the carry commit merges in"
    assert git(workspace.checkout, "log", "-1", "--format=%P", carry.ref(workspace.checkout)).count(" ") == 1, "the carry ref took origin in by merge"
    (workspace.host / "shared.txt").write_text("One, redone\ntwo\nthree\nfour\nFIVE\n")
    git(workspace.host, "commit", "-qam", "Task 9335: shared starts loud, redone")
    git(workspace.host, "push", "-q", "origin", "main")
    tip = git(workspace.host, "rev-parse", "HEAD")

    assert carry.refreshed(workspace.checkout) == "", "the carry ref's own merge is no work without a task"
    assert git(workspace.checkout, "rev-parse", carry.ref(workspace.checkout)) == tip


def test_a_carry_commit_without_a_task_origin_names_still_refuses(tmp_path, carry):
    workspace = Workspace(tmp_path)
    carry.refreshed(workspace.checkout)
    git(workspace.checkout, "checkout", "-q", "-B", "worker/readme", carry.ref(workspace.checkout))
    (workspace.checkout / "README.md").write_text("never shipped\n")
    git(workspace.checkout, "commit", "-qam", "Task 9999: README says never shipped")
    unshipped = git(workspace.checkout, "rev-parse", "HEAD")
    git(workspace.checkout, "checkout", "-q", "main")
    assert carry.taken_in(workspace.checkout, unshipped) == ""
    workspace.origin_committed("Task 4310 elsewhere\n")

    assert unshipped in carry.refreshed(workspace.checkout), "a task origin never names keeps the carry ref"


def test_a_diverged_carry_ref_whose_only_carry_commit_is_settled_moves_to_origins_tip_and_keeps_the_reason(tmp_path, carry):
    """Task 8077 (9 Dec): two carry commits of task 7786 undid #564's lane case, origin never named the task, and every merge clashed."""
    workspace = Workspace(tmp_path)
    carry.refreshed(workspace.checkout)
    superseded = workspace.carried(carry, "superseded\n")
    tip = workspace.origin_committed("origin's own case\n")
    assert superseded in carry.refreshed(workspace.checkout), "before it is settled the commit keeps the carry ref"

    assert carry.settle(workspace.checkout, superseded[:10], "superseded by #564") == ""

    assert carry.refreshed(workspace.checkout) == "", "a settled commit is no reason to refuse"
    assert git(workspace.checkout, "rev-parse", carry.ref(workspace.checkout)) == tip, "the carry ref moved to origin's tip"
    assert git(workspace.checkout, "notes", "--ref=refs/notes/journal/settled", "show", superseded) == "superseded by #564", "the reason is kept"


def test_a_settled_commit_the_carry_ref_could_take_in_is_dropped_rather_than_kept(tmp_path, carry):
    workspace = Workspace(tmp_path)
    carry.refreshed(workspace.checkout)
    git(workspace.checkout, "checkout", "-q", "-B", "worker/other", carry.ref(workspace.checkout))
    (workspace.checkout / "other.txt").write_text("never ships\n")
    git(workspace.checkout, "add", "other.txt")
    git(workspace.checkout, "commit", "-qm", "Task 7786: never ships")
    superseded = git(workspace.checkout, "rev-parse", "HEAD")
    git(workspace.checkout, "checkout", "-q", "main")
    assert carry.taken_in(workspace.checkout, superseded) == ""
    tip = workspace.origin_committed("moved on\n")
    carry.settle(workspace.checkout, superseded, "superseded by #564")

    assert carry.refreshed(workspace.checkout) == ""

    assert git(workspace.checkout, "rev-parse", carry.ref(workspace.checkout)) == tip, "origin is not merged over a settled commit, which would keep it"


def test_a_settled_commit_beside_an_unshipped_one_still_refuses_and_names_only_the_unshipped(tmp_path, carry):
    workspace = Workspace(tmp_path)
    carry.refreshed(workspace.checkout)
    superseded = workspace.carried(carry, "superseded\n")
    unshipped = workspace.carried(carry, "never shipped\n")
    workspace.origin_committed("origin's own\n")
    carry.settle(workspace.checkout, superseded, "superseded by #564")

    refused = carry.refreshed(workspace.checkout)

    assert unshipped in refused and superseded not in refused, "only the commit that is not settled keeps the carry ref"


def test_settling_what_is_no_commit_is_refused(tmp_path, carry):
    workspace = Workspace(tmp_path)

    assert "is no commit" in carry.settle(workspace.checkout, "0123456789abcdef", "superseded by #564")


def test_a_commit_origin_merged_lies_on_the_checkouts_line_though_its_head_lags_behind(tmp_path, carry):
    workspace = Workspace(tmp_path)
    head = git(workspace.checkout, "rev-parse", "HEAD")
    merged = workspace.origin_committed("merged on origin\n")
    git(workspace.checkout, "fetch", "-q", "origin")

    assert git(workspace.checkout, "rev-parse", "HEAD") == head
    assert carry.holds(workspace.checkout, merged)


def test_a_commit_of_another_branch_lies_off_the_checkouts_line(tmp_path, carry):
    workspace = Workspace(tmp_path)
    git(workspace.checkout, "checkout", "-q", "-b", "feature/other")
    (workspace.checkout / "other.txt").write_text("other\n")
    git(workspace.checkout, "add", "other.txt")
    git(workspace.checkout, "commit", "-qm", "other")
    other = git(workspace.checkout, "rev-parse", "HEAD")
    git(workspace.checkout, "checkout", "-q", "main")

    assert not carry.holds(workspace.checkout, other)


def test_a_carry_ref_a_worker_merge_moved_during_a_refresh_is_not_overwritten(tmp_path, carry, monkeypatch):
    """The refresh read the carry ref, a worker's merge moved it, and the fast-forward to origin then dropped the merge."""
    workspace = Workspace(tmp_path)
    carry.refreshed(workspace.checkout)
    workspace.origin_committed("on origin\n")
    moved: list[str] = []
    calls = [0]
    real = CarryBranch.rev

    def rev_then_a_merge(self, checkout, ref):
        found = real(self, checkout, ref)
        calls[0] += 1
        if calls[0] == 2:
            moved.append(workspace.carried(self, "a worker's merge\n"))
        return found

    monkeypatch.setattr(CarryBranch, "rev", rev_then_a_merge)

    carry.refreshed(workspace.checkout)

    assert moved and is_ancestor(workspace.checkout, moved[0], carry.ref(workspace.checkout)), "the worker's merge is still on the carry ref"


def test_moving_the_carry_ref_from_a_stale_read_is_refused_and_leaves_it_where_it_is(tmp_path, carry):
    workspace = Workspace(tmp_path)
    carry.refreshed(workspace.checkout)
    stale = carry.rev(workspace.checkout, carry.ref(workspace.checkout))
    tip = workspace.carried(carry, "moved\n")

    refused = carry.moved(workspace.checkout, carry.ref(workspace.checkout), stale, "late", old=stale)

    assert refused.returncode != 0
    assert git(workspace.checkout, "rev-parse", carry.ref(workspace.checkout)) == tip


def test_a_rebase_onto_origin_the_worker_fixed_goes_on_while_the_carry_ref_cannot_take_origin_in(tmp_path, carry, scope, monkeypatch):
    """18 Dec: with the carry ref refused, workers rebased onto origin, fixed the clash, and each clock-out aborted that rebase as
    one onto another branch and started it again, so the same clash came back 37 times."""
    workspace = Workspace(tmp_path)
    carry.refreshed(workspace.checkout)
    start = git(workspace.checkout, "rev-parse", "main")
    workspace.carried(carry, "only on the carry ref\n")
    upstream = workspace.origin_committed("only on origin\n")
    worker = Worker(id=1, name="Fixer", worktree=True)
    app = App(Config(workspace.checkout, port=0))
    app.container.instance(SettingRows, carry.settings)
    branch = app.container.get(WorkerBranch)
    worktree = tmp_path / "worker"
    repository = WorkerRepository(workspace.checkout, worktree, Path("."))
    monkeypatch.setattr(branch, "repositories", lambda worker: [repository])
    monkeypatch.setattr(branch, "folder", lambda worker: worktree)
    git(workspace.checkout, "worktree", "add", "-qb", branch.name(worker), str(worktree), start)
    (worktree / "README.md").write_text("the worker's text\n")
    git(worktree, "commit", "-qam", "worker's change")

    with scope.environment(1):
        assert "conflict in README.md" in branch.rebased_onto_branch(worker), "the worker's change clashes with origin's"
        (worktree / "README.md").write_text("only on origin\nthe worker's text\n")
        branch.rebased_onto_branch(worker)

    assert not branch.is_rebasing(worktree), "the fixed rebase went on to its end"
    assert git(worktree, "rev-parse", "HEAD^") == upstream and (worktree / "README.md").read_text() == "only on origin\nthe worker's text\n", "the worker's fix stands on origin's tip"


def test_a_diverged_carry_ref_gives_a_worker_with_an_unrelated_commit_no_clash_and_rebases_it_onto_origin(tmp_path, carry, scope, monkeypatch):
    """18 Dec: a carry ref holding a commit origin lacks and clashing with origin sent every clock-out back, though the worker's own work clashed with nothing."""
    workspace = Workspace(tmp_path)
    carry.refreshed(workspace.checkout)
    start = git(workspace.checkout, "rev-parse", "main")
    workspace.carried(carry, "only on the carry ref\n")
    upstream = workspace.origin_committed("only on origin\n")
    worker = Worker(id=1, name="Bystander", worktree=True)
    app = App(Config(workspace.checkout, port=0))
    app.container.instance(SettingRows, carry.settings)
    branch = app.container.get(WorkerBranch)
    worktree = tmp_path / "worker"
    repository = WorkerRepository(workspace.checkout, worktree, Path("."))
    monkeypatch.setattr(branch, "repositories", lambda worker: [repository])
    monkeypatch.setattr(branch, "folder", lambda worker: worktree)
    git(workspace.checkout, "worktree", "add", "-qb", branch.name(worker), str(worktree), start)
    (worktree / "other.txt").write_text("unrelated\n")
    git(worktree, "add", "other.txt")
    git(worktree, "commit", "-qm", "worker's unrelated change")

    with scope.environment(1):
        assert branch.rebased_onto_branch(worker) == "", "a diverged carry ref is no refusal of the worker's"

    assert git(worktree, "rev-parse", "HEAD^") == upstream, "the worker stands on origin's tip"


def test_a_worker_that_merged_the_project_branch_into_an_old_branch_replays_only_its_own_commits(tmp_path, carry, scope, monkeypatch):
    """18 Dec: a worker merged main into an old pull request's branch; the rebase ran from the parent of its oldest own commit, so every
    commit the merge brought along was replayed too, 1560 of them, each clash sent back to the worker."""
    workspace = Workspace(tmp_path)
    carry.refreshed(workspace.checkout)
    start = git(workspace.checkout, "rev-parse", "main")
    worker = Worker(id=1, name="Joiner", worktree=True)
    app = App(Config(workspace.checkout, port=0))
    app.container.instance(SettingRows, carry.settings)
    branch = app.container.get(WorkerBranch)
    worktree = tmp_path / "worker"
    repository = WorkerRepository(workspace.checkout, worktree, Path("."))
    monkeypatch.setattr(branch, "repositories", lambda worker: [repository])
    monkeypatch.setattr(branch, "folder", lambda worker: worktree)
    git(workspace.checkout, "worktree", "add", "-qb", branch.name(worker), str(worktree), start)
    (worktree / "own.txt").write_text("the worker's own change\n")
    git(worktree, "add", "own.txt")
    git(worktree, "commit", "-qm", "worker's own change")
    for text in ("one\n", "two\n", "three\n"):
        workspace.origin_committed(text)
    git(worktree, "fetch", "-q", "origin")
    git(worktree, "merge", "-q", "--no-edit", "origin/main")
    workspace.origin_committed("four\n")

    with scope.environment(1):
        assert branch.rebased_onto_branch(worker) == "", "the commits the merge brought along are on the project's branch already and are not replayed"

    assert (worktree / "README.md").read_text() == "four\n" and (worktree / "own.txt").is_file(), "the worker's own change stands on the project's tip"


def test_a_new_worktree_folder_holds_only_plain_characters_and_an_existing_one_keeps_its_name(tmp_path, carry):
    """18 Dec: Next.js wrote the worktree's path unescaped into its generated code, so the apostrophe of Mr. Caslon's failed every website build."""
    app = App(Config(tmp_path, port=0))
    app.container.instance(SettingRows, carry.settings)
    branch = app.container.get(WorkerBranch)
    fresh, kept = Worker(id=1, name="Mr. Caslon's second setter, weigher", worktree=True), Worker(id=2, name="Mrs. Hopper's signwriter", worktree=True)
    old = branch.config.home / "worktrees" / "2-Mrs.-Hopper's-signwriter"
    old.mkdir(parents=True)

    assert branch.folder(fresh).name == "1-Mr.-Caslon-s-second-setter-weigher", "a new folder has no apostrophe, comma or space"
    assert branch.folder(kept) == old, "a worker already in its folder keeps it"


def test_carry_list_names_each_commit_origin_lacks_with_its_files_and_moves_nothing(tmp_path, carry):
    workspace = Workspace(tmp_path)
    carry.refreshed(workspace.checkout)
    held = workspace.carried(carry, "carried\n")
    before = git(workspace.checkout, "rev-parse", carry.ref(workspace.checkout))

    listed = carry.carry_only(workspace.checkout)

    assert listed == [f"{held} README says carried\n    README.md"]
    assert git(workspace.checkout, "rev-parse", carry.ref(workspace.checkout)) == before, "listing is read-only"
    carry.settle(workspace.checkout, held, "superseded")
    assert carry.carry_only(workspace.checkout) == [f"{held} README says carried [settled]\n    README.md"]


def test_a_carry_ref_apart_from_origin_names_the_commits_that_keep_every_merge_from_standing(tmp_path, carry):
    workspace = Workspace(tmp_path)
    carry.refreshed(workspace.checkout)
    held = workspace.carried(carry, "carried\n")
    workspace.origin_committed("origin\n")
    (workspace.checkout / ".workspaces" / "review" / "11111").mkdir(parents=True)
    (workspace.checkout / ".workspaces" / "review" / "11111" / "page.html").write_text("untracked\n")
    carry.refreshed(workspace.checkout)
    onto_origin = git(workspace.checkout, "rev-parse", "origin/main")

    refused = carry.taken_in(workspace.checkout, onto_origin)

    assert held[:7] in refused and "journal carry settle" in refused, "the refusal names the carry-only commits instead of only saying the ref moved"
    assert "moved under its branch" not in refused


def test_a_carry_ref_that_cannot_take_in_origin_names_the_files_both_change_and_the_settle_command(tmp_path, carry):
    """Report 1401: a merge-tree conflict was refused without naming the files, so the orchestrator could not tell why."""
    workspace = Workspace(tmp_path)
    carry.refreshed(workspace.checkout)
    unshipped = workspace.carried(carry, "only on the carry ref\n")
    workspace.origin_committed("only on origin\n")

    refused = carry.refreshed(workspace.checkout)

    assert unshipped in refused and "(both change README.md)" in refused and "journal carry settle" in refused, refused


def test_an_origin_that_cannot_be_fetched_is_a_refusal_not_silence(tmp_path, carry):
    """Report 1401: a failed fetch became an empty answer, read as nothing to report."""
    workspace = Workspace(tmp_path)
    carry.refreshed(workspace.checkout)
    git(workspace.checkout, "remote", "set-url", "origin", str(tmp_path / "gone.git"))

    refused = carry.refreshed(workspace.checkout)

    assert refused.startswith("cannot fetch origin/main: "), refused


class Announced:
    """Keeps what is announced instead of dispatching it."""

    def __init__(self) -> None:
        self.events: list = []

    def announce(self, event) -> list:
        self.events.append(event)
        return []


def test_the_carry_refresh_job_refreshes_the_carry_ref_without_a_worker_and_hands_over_a_refusal(tmp_path, carry, connection, bus, scope):
    """Report 1401: a carry ref was refreshed only while a worker rebased, so a repository nobody rebased on fell behind unseen."""
    from journal.features.workers.jobs.carry_refresh import CarryRefresh
    from journal.features.workers.support.carry_refusals import CarryRefusals
    from journal.repositories.environments import Environments

    workspace = Workspace(tmp_path)
    carry.refreshed(workspace.checkout)
    environments = Environments(connection, bus, TimeSource())
    main = environments.ensure("main")
    with scope.environment(main.row_id):
        carry.settings.set("workers.carry_merges", True, Actor.user(1))
    announced = Announced()
    job = CarryRefresh(Config(workspace.checkout, port=0), CarryRefusals(carry, announced), environments, scope)
    merged = workspace.origin_committed("merged on origin\n")

    job.tick(0.0)

    assert is_ancestor(workspace.checkout, merged, carry.ref(workspace.checkout)) and announced.events == [], "origin's merge is taken in with no worker rebasing"
    unshipped = workspace.carried(carry, "only on the carry ref\n")
    workspace.origin_committed("only on origin\n")

    job.tick(600.0)

    assert len(announced.events) == 1 and unshipped in announced.events[0].refusal and announced.events[0].environment_id == main.row_id
