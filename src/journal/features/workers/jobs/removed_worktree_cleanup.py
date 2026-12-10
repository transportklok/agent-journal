import stat

from journal.engine.job import Job
from journal.features.workers.support.worker_branch import WorkerBranch, idly_removed
from journal.support.fault_log import FaultLog

GRACE_SECONDS = 300


class RemovedWorktreeCleanup(Job):
    """Delete retired worktree folders once their grace period has elapsed."""

    interval_seconds = 60.0

    def __init__(self, branch: WorkerBranch, faults: FaultLog) -> None:
        self.branch, self.faults = branch, faults

    def tick(self, time: float) -> None:
        root = self.branch.removed_root
        if not root.is_dir():
            return
        for folder in root.iterdir():
            try:
                status = folder.lstat()
                if stat.S_ISDIR(status.st_mode) and status.st_mtime <= time - GRACE_SECONDS:
                    idly_removed(folder)
            except FileNotFoundError:
                continue
            except OSError as fault:
                self.faults.reported(f"removed worktree {folder.name}", fault)
