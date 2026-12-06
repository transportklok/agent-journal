from dataclasses import dataclass
from journal.events.rows.worker_mention import WorkerMention

from journal.events.rows.row_event import RowEvent


@dataclass(frozen=True, kw_only=True)
class WorkerStatusSent(RowEvent):
    """A worker still on its task sent its dispatcher a short status, as a message in the chat."""

    feature_name = "workers"

    worker: WorkerMention
    message: int
