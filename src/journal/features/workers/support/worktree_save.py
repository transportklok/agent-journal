import os
import shutil
import tarfile
import tempfile
from pathlib import Path

from journal.config import Config
from journal.features.workers.support.worker_branch import GIT_TIMEOUT_SECONDS, WorkerBranch
from journal.models.worker import Worker
from journal.support.rejection import Rejection
from journal.support.timed_git import TimedGit
from journal.support.worktree_refs import SAVED_REF

SAVE_SECONDS = 600
SAVER = ("-c", "user.name=journal", "-c", "user.email=journal@localhost")


class WorktreeSave:
    """Preserves local work in Git and archives folders Git cannot read."""

    def __init__(self, branch: WorkerBranch, config: Config) -> None:
        self.branch = branch
        self.archive_root = config.home / "saved-worktrees"

    def ref(self, worker: Worker) -> str:
        return f"{SAVED_REF}/{self.branch.folder(worker).name}"

    def saved(self, worker: Worker) -> str:
        folder = self.branch.folder(worker)
        candidates = [(folder, ".")] if (folder / ".git").exists() else []
        candidates += [(folder / name, name) for name in self.branch.inner_folders() if (folder / name).exists()]
        unreadable, kept = [], []
        for path, name in candidates:
            unsaved = self.branch.unsaved(path, name)
            if unsaved == [f"{name}/"]:
                unreadable.append(path)
            elif unsaved:
                self.kept(path, self.ref(worker))
                kept.append(name)
        reports = []
        if kept:
            reports.append(f"its unsaved work in {', '.join(kept)} is kept as {self.ref(worker)}")
        if unreadable:
            archive = self.archived(worker, unreadable)
            reports.append(f"its unreadable repositories are saved in {archive}")
        return "; ".join(reports)

    def archived(self, worker: Worker, paths: list[Path]) -> Path:
        try:
            self.archive_root.mkdir(mode=0o700, parents=True, exist_ok=True)
            with tempfile.NamedTemporaryFile(dir=self.archive_root, prefix=f"{worker.id}-", suffix=".partial") as staging:
                with tarfile.open(fileobj=staging, mode="w:gz", compresslevel=1) as archive:
                    for path in paths:
                        archive.add(path, arcname=path.name)
                staging.flush()
                os.fsync(staging.fileno())
                destination = Path(staging.name).with_suffix(".tar.gz")
                os.link(staging.name, destination)
        except (OSError, tarfile.TarError) as fault:
            names = ", ".join(path.name for path in paths)
            raise Rejection(f"could not save unreadable repositories {names}: {fault}, so the worktree stays") from fault
        return destination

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
