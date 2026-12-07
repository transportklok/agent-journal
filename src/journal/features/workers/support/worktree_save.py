import shutil
import tempfile
from pathlib import Path

from journal.features.workers.support.worker_branch import GIT_TIMEOUT_SECONDS, WorkerBranch
from journal.models.worker import Worker
from journal.support.rejection import Rejection
from journal.support.timed_git import TimedGit
from journal.support.worktree_refs import SAVED_REF

SAVE_SECONDS = 600
SAVER = ("-c", "user.name=journal", "-c", "user.email=journal@localhost")


class WorktreeSave:
    """Keeps a worker worktree's uncommitted and untracked files and unpushed commits as one commit per repository on top of its HEAD, under refs/journal/saved/<worktree folder> in that repository, without touching the worktree."""

    def __init__(self, branch: WorkerBranch) -> None:
        self.branch = branch

    def ref(self, worker: Worker) -> str:
        return f"{SAVED_REF}/{self.branch.folder(worker).name}"

    def saved(self, worker: Worker) -> tuple[str, ...]:
        """The repository folders whose unsaved work is now kept; refused, with nothing removed, when one cannot be read as a repository."""
        folder = self.branch.folder(worker)
        candidates = [(folder, ".")] if (folder / ".git").exists() else []
        candidates += [(folder / name, name) for name in self.branch.inner_folders() if (folder / name).exists()]
        holding = [(path, name, self.branch.unsaved(path, name)) for path, name in candidates]
        unreadable = [name for _, name, unsaved in holding if unsaved == [f"{name}/"]]
        if unreadable:
            raise Rejection(f"git cannot read {', '.join(unreadable)} in {folder} as a repository, so its work cannot be kept and the worktree stays")
        kept = [(path, name) for path, name, unsaved in holding if unsaved]
        for path, _ in kept:
            self.kept(path, self.ref(worker))
        return tuple(name for _, name in kept)

    def kept(self, path: Path, ref: str) -> None:
        with tempfile.TemporaryDirectory() as scratch:
            index = Path(scratch) / "index"
            shutil.copyfile(self.answer(path, "rev-parse", "--path-format=absolute", "--git-path", "index"), index)
            self.indexed(path, index, "add", "-A")
            tree = self.indexed(path, index, "write-tree")
        commit = self.answer(path, *SAVER, "commit-tree", tree, "-p", "HEAD", "-m", f"the unsaved work of {path}, kept before its worktree was removed")
        self.answer(path, "update-ref", ref, commit)
        if self.answer(path, "rev-parse", "--verify", f"{ref}^{{commit}}") != commit:
            raise Rejection(f"{ref} in {path} does not hold the saved commit {commit}, so the worktree stays")

    def answer(self, path: Path, *argv: str) -> str:
        return self.answered(["git", *argv], path, GIT_TIMEOUT_SECONDS)

    def indexed(self, path: Path, index: Path, *argv: str) -> str:
        return self.answered(["env", f"GIT_INDEX_FILE={index}", "git", *argv], path, SAVE_SECONDS)

    @staticmethod
    def answered(argv: list[str], path: Path, seconds: float) -> str:
        outcome = TimedGit().run(argv, path, seconds)
        if outcome.returncode != 0:
            raise Rejection(f"git failed in {path} ({outcome.stderr.strip()}), so the worktree stays")
        return outcome.stdout.strip()
