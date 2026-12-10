import time

from journal.features.reviewing.support.review_brief import ReviewBrief
from journal.features.reviewing.support.review_steps import ReviewSteps
from journal.features.reviewing.support.reviewer_dispatch import ReviewerDispatch
from journal.features.workers.support.worker_reports import WorkerReports
from journal.features.workers.workers_options import WorkersOptions
from journal.models.reviewer import Reviewer
from journal.models.support.ref import Ref
from journal.models.worker import Worker
from journal.repositories.reviewers import Reviewers
from journal.repositories.setting_rows import SettingRows
from journal.repositories.tasks import Tasks
from journal.repositories.workers import Workers
from journal.support.actor import Actor
from journal.support.time_source import TimeSource


class ReviewQueue:
    """The reviews waiting for a reviewer, in the order their workers clocked out, handed out by the journal and never the agent: each idle reviewer takes the next, a queue with no reviewer at all gets its first, and with the journal dispatching the next tasks a queue longer than the idle reviewers gets more, up to the most out; a reviewer that cannot be sent hands its worker's work back to the agent at once."""

    def __init__(self, workers: Workers, reviewers: Reviewers, tasks: Tasks, reports: WorkerReports, brief: ReviewBrief, dispatch: ReviewerDispatch, steps: ReviewSteps, settings: SettingRows, time_source: TimeSource) -> None:
        self.time_source, self.settings = time_source, settings
        self.workers, self.reviewers, self.tasks, self.reports = workers, reviewers, tasks, reports
        self.brief, self.dispatch, self.steps = brief, dispatch, steps

    def assigned(self, environment_id: int) -> None:
        self.taskless_returned()
        for worker, reviewer in zip(self.workers.queued_reviews(), self.free_reviewers(environment_id)):
            self.assign_review(worker, reviewer)

    def taskless_returned(self) -> None:
        """Hand back to the agent each waiting review whose worker no longer holds a task, naming the task it worked last: on 9 Dec
        one such review at the head of the queue failed every hand-out, and seven reviews waited beside seven idle reviewers."""
        for worker in self.workers.queued_reviews():
            if not self.tasks.holder_task_ids(Ref.build(worker)):
                worked = self.tasks.worked_tasks([worker]).get(worker.id, [])
                self.workers.save(worker.review_failed(self.time_source.seconds(), worked[-1].id if worked else 0), Actor.system())

    def free_reviewers(self, environment_id: int) -> list[Reviewer]:
        waiting = len(self.workers.queued_reviews())
        if not waiting:
            return self.reviewers.idle()
        provider = self.dispatch.provider(environment_id)
        limit = self.settings.integer(WorkersOptions.REVIEWER_LIMIT)
        busy = self.reviewers.busy()
        if len(busy) >= limit:
            return []
        active = self.reviewers.active(provider)
        if not active:
            return [self.dispatch.added(environment_id)]
        idle = self.reviewers.idle(provider)[:limit - len(busy)]
        return [*idle, *(self.dispatch.added(environment_id) for _ in range(self.added_count(waiting - len(idle), len(busy), len(idle))))]

    def added_count(self, unserved: int, busy_count: int, idle_count: int) -> int:
        if not self.settings.option(WorkersOptions.AUTO_DISPATCH):
            return 0
        return max(0, min(unserved, self.settings.integer(WorkersOptions.REVIEWER_LIMIT) - busy_count - idle_count))

    def assign_review(self, worker: Worker, reviewer: Reviewer) -> None:
        task = self.tasks.find(self.tasks.holder_task_ids(Ref.build(worker))[0])
        claimed = self.workers.save(worker.review_claimed(), Actor.system())
        try:
            reviewing = self.dispatch.sent(reviewer, claimed, self.brief.text(claimed, task, self.reports.last(claimed)))
        except Exception:
            self.workers.save(self.workers.find(claimed.id).review_failed(self.time_source.seconds(), task.id), Actor.system())
            raise
        self.steps.started(reviewing, claimed.mention())
