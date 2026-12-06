from journal.repositories.tasks import Tasks
from datetime import datetime, timezone

from journal.features.reviewing.support.review_routing import ReviewRouting
from journal.support.actor import Actor
from journal.models.author import Author
from journal.models.link import Link
from journal.models.message import Message
from journal.models.support.ref import Ref
from journal.models.worker import Worker
from journal.repositories.links import Links
from journal.repositories.messages import Messages
from journal.repositories.workers import Workers
from journal.support.time_source import TimeSource


REPORTED = "reported"


class WorkerReports:
    """A worker's report, filed the one way: as a message in the chat in the worker's name, linked from the worker, and the worker marked reported, or, for a clock-out, marked clocked out and its work sent to the journal's reviewer when the review routing is on. The moved task is the one a worker moved on to inside its queue and has not clocked out of, or 0 when it made no move; the queue line says where every task of its queue stands when its run ends without a clock-out: finished and waiting, cut short, still queued; the last report of each of several workers is read with one query for their links and one for the messages."""

    def __init__(self, workers: Workers, messages: Messages, links: Links, routing: ReviewRouting, tasks: Tasks, time_source: TimeSource) -> None:
        self.time_source = time_source
        self.workers, self.messages, self.links, self.routing, self.tasks = workers, messages, links, routing, tasks

    def file(self, worker: Worker, text: str, actor: Actor) -> Message:
        message = self.posted(worker, text, actor)
        self.workers.save(worker.reported(self.time_source.moment().timestamp(), message.row_id), actor)
        return message

    def status(self, worker: Worker, text: str, actor: Actor) -> Message:
        message = self.messages.save(Message(environment_id=worker.environment_id, author=Author.AGENT, text=f"{worker.name}, still on its task: {text}", data={"kind": Message.REPORT, "worker": worker.name, "worker_id": worker.id, "task": next(iter(self.tasks.holder_task_ids(Ref.build(worker))), 0)}), actor)
        self.workers.save(worker.status_sent(self.time_source.moment().timestamp(), message.row_id), actor)
        return message

    def delivered(self, worker: Worker, text: str, actor: Actor) -> None:
        self.posted(worker, text, actor)
        current, time = self.workers.find(worker.row_id), self.time_source.moment().timestamp()
        self.workers.save(current.review_requested(time, text) if self.routing.is_enabled() else current.delivered(time), actor)

    def moved_task(self, worker: Worker) -> int:
        return next(iter(self.tasks.holder_task_ids(Ref.build(worker))), 0) if worker.is_queue_advanced() else 0

    def queue_line(self, worker: Worker) -> str:
        holder = Ref.build(worker)
        parts = (("finished, waiting for the merge", self.tasks.finished_task_ids(holder)), ("cut short", self.tasks.holder_task_ids(holder)), ("still queued", tuple(task.id for task in self.tasks.queue(holder))))
        standings = [f"{label}: {', '.join(f'task {task_id}' for task_id in task_ids)}" for label, task_ids in parts if task_ids]
        return "; ".join(standings) if self.tasks.finished_task_ids(holder) or self.tasks.queue(holder) else ""

    def posted(self, worker: Worker, text: str, actor: Actor) -> Message:
        message = self.messages.save(Message(environment_id=worker.environment_id, author=Author.AGENT, text=f"{self.lead(worker)}{text}", data={"kind": Message.REPORT, "worker": worker.name, "worker_id": worker.id, "task": next(iter(self.tasks.holder_task_ids(Ref.build(worker))), 0)}), actor)
        self.links.save(Link(source=Ref.build(worker), target=Ref.build(message), link_type=REPORTED), actor)
        return message

    def lasts(self, workers: list[Worker]) -> dict[int, str]:
        latest = {link.source.id: link.target.id for link in self.links.model_links("source", workers, REPORTED)}
        texts = {message.row_id: message.text for message in self.messages.numbered(latest.values())}
        return {worker.row_id: texts.get(latest.get(worker.row_id, 0), "").removeprefix(self.lead(worker)) if not worker.is_dispatched() else "" for worker in workers}

    def last(self, worker: Worker) -> str:
        reports = self.links.targets(worker, REPORTED)
        if worker.is_dispatched() or not reports:
            return ""
        return self.messages.find(reports[-1].id).text.removeprefix(self.lead(worker))

    @staticmethod
    def lead(worker: Worker) -> str:
        return f"{worker.name} reports: "
