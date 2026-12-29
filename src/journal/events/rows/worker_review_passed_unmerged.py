from dataclasses import dataclass

from journal.events.rows.row_resolved import RowResolved
from journal.events.rows.worker_mention import WorkerMention


@dataclass(frozen=True, kw_only=True)
class WorkerReviewPassedUnmerged(RowResolved):
    """The journal's reviewer passed every point of a clocked-out worker's work, but the journal's own merge of it was held, so the work waits for the merge of the agent that sent the worker."""

    feature_name = "workers"

    worker: WorkerMention
    task: int
    reason: str
