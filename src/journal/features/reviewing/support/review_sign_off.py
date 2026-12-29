from journal.features.reviewing.support.point_verdict import PointVerdict
from journal.features.workers.support.merge_clash import MergeClash
from journal.features.workers.support.merge_steps import MergeSteps
from journal.features.reviewing.support.review_report import ReviewReport
from journal.features.workers.support.worker_actions import WorkerActions
from journal.repositories.workers import Workers
from journal.support.actor import Actor
from journal.support.rejection import Rejection
from journal.support.time_source import TimeSource


class ReviewSignOff:
    """What a reviewer's decided report does to the work it judged, as the agent's checks would, on the task it reviewed: each point passed is checked, the short ones are checked short together, which sends the worker back with the reasons, and with every point passed the work is signed off, merged as journal worker merge does, and the worker goes on to its next queued task. A merge the journal could not make, held by a plugin or by the checkout, leaves the passed work clocked out for the agent that sent the worker to merge, and that agent is told at once, resting or not (27-29 Dec: passed workers waited 15-40 minutes on an orchestrator that had ended its turn); a branch that clashes goes back to its worker to rebase, as a merge does."""

    def __init__(self, actions: WorkerActions, workers: Workers, time_source: TimeSource) -> None:
        self.actions, self.workers, self.time_source = actions, workers, time_source

    def applied(self, worker: int, task: int, report: ReviewReport, actor: Actor) -> str:
        for point in report.judged(PointVerdict.PASSED):
            self.actions.check(worker, point.number, actor, task)
        shorts = report.judged(PointVerdict.SHORT)
        if shorts:
            self.actions.short_checks(worker, [(point.number, point.reason) for point in shorts], actor, task)
            return f"points {', '.join(str(point.number) for point in shorts)} went back to worker {worker} with your reasons"
        return self.merged(worker, task, actor)

    def merged(self, worker: int, task: int, actor: Actor) -> str:
        try:
            outcome = self.actions.merge(worker, actor, MergeSteps.silent())
        except MergeClash:
            raise
        except Rejection as held:
            reason = "; ".join(line.strip() for line in str(held).removeprefix(f"worker {worker}'s work was not merged: ").splitlines() if line.strip())
            self.workers.save(self.workers.find(worker).review_passed_unmerged(self.time_source.moment().timestamp(), task, reason), actor)
            return f"signed off, but not merged: {reason}; the agent that sent the worker merges it"
        return "; ".join(part for part in (f"signed off: task {outcome.task.id} closed", outcome.worktree, outcome.next_task) if part)
