from datetime import datetime, timezone

from journal.db.query import Query
from journal.features.tasks.active_task import ActiveTask
from journal.features.tasks.support.task_holders import TaskHolders
from journal.features.tasks.support.waits import Waits
from journal.http.controllers.controller import Controller
from journal.http.counts import Counts
from journal.http.support.model_fields import ModelFields
from journal.http.support.request import Request
from journal.support.caller import Caller
from journal.support.response import Response
from journal.models.task import Task
from journal.models.task_log import TaskLog
from journal.models.task_state import TaskState
from journal.repositories.plans import PLAN_LINK
from journal.repositories.task_logs import TaskLogs
from journal.repositories.tasks import CLOSED_STATES, Tasks
from journal.features.workers.support.worker_task_view import WorkerTaskView
from journal.repositories.proofs import Proofs
from journal.repositories.worker_todos import WorkerTodos
from journal.repositories.workers import Workers
from journal.support.time_source import TimeSource


class TaskController(Controller[Task]):
    """Tasks; one read by id carries the plan it is in, the worker it is assigned to, the agent that holds it in hand and what it waits on; started from the viewer, a task is taken up by the current agent."""

    repository: Tasks

    def __init__(self, tasks: Tasks, logs: TaskLogs, workers: Workers, waits: Waits, taking: ActiveTask, task_holders: TaskHolders, todos: WorkerTodos, proofs: Proofs, time_source: TimeSource) -> None:
        self.time_source = time_source
        self.repository, self.task_logs, self.workers, self.waits, self.taking, self.task_holders, self.todos, self.proofs = tasks, logs, workers, waits, taking, task_holders, todos, proofs

    def open_rows(self, query: Query) -> Query:
        return query.filter_unlisted("state", CLOSED_STATES)

    def closed_rows(self, query: Query) -> Query:
        return query.filter_listed("state", CLOSED_STATES)

    def counts(self, query: Query) -> Counts:
        return Counts(all=self.repository.count(), open=self.repository.unfinished_count(), unread=self.repository.unviewed())

    def shown_page(self, rows: list[Task]) -> list[dict]:
        plans, holders, waits = self.repository.linked(PLAN_LINK, [t.row_id for t in rows]), self.workers.containing({t.row_id for t in rows}), self.repository.open_wait_refs(rows)
        task_holders, todos, proofs = self.repository.row_holders(rows), self.todos.task_lists({t.row_id for t in rows}), self.proofs.grouped({t.row_id for t in rows})
        return [{**ModelFields.build(t), "plan_id": plans[t.row_id][0].id if t.row_id in plans else None, "worker_id": holders[t.row_id].id if t.row_id in holders else None,
                 "waits": [str(ref) for ref in waits.get(t.row_id, [])], "held_by": self.task_holders.name(task_holders[t.row_id]) if t.row_id in task_holders else "",
                 "work": WorkerTaskView.built(t, todos.get(t.row_id, []), proofs.get(t.row_id, []))} for t in rows]

    def update(self, request: Request) -> Response:
        row = self.repository.find(request.number("id"))
        changed = row.with_(**{name: value for name, value in self.fields(request.body).items() if name not in ("title", "brief")})
        rewritten = changed.edited(request.body.get("title", row.title), request.body.get("brief", row.brief), self.time().timestamp())
        return Response.json(self.shown(self.repository.save(rewritten, request.actor)))

    def start(self, request: Request) -> Response:
        if self.repository.task_worker_holdings({request.number("id")}):
            return Response.json(self.shown(self.repository.find(request.number("id"))))
        task = self.repository.holder_started(self.repository.find(request.number("id")).started(self.time()), self.taking.holder(Caller.user(request.environment)), request.actor)
        return Response.json(self.shown(task))

    def finish(self, request: Request) -> Response:
        task = self.repository.find(request.number("id"))
        return Response.json(self.shown(self.repository.save(task.completed(self.time(), request.body.get("how", "")), request.actor)))

    def cancel(self, request: Request) -> Response:
        task = self.repository.find(request.number("id"))
        return Response.json(self.shown(self.repository.save(task.cancelled(self.time(), request.body.get("why", "")), request.actor)))

    def reopen(self, request: Request) -> Response:
        task = self.repository.find(request.number("id"))
        return Response.json(self.shown(self.repository.save(task.with_(state=TaskState.OPEN, completed_at=None, outcome=""), request.actor)))

    def block(self, request: Request) -> Response:
        reason, enabled, deadline = request.body.get("why", ""), request.body.get("on", []), request.body.get("until", "")
        self.waits.refuse_unnamed(reason, enabled, deadline)
        self.waits.refuse_closed(enabled)
        task = self.repository.save(self.repository.find(request.number("id")).blocked(reason, self.time()), request.actor)
        self.waits.linked(task, enabled, deadline, request.body.get("every", 2), request.actor)
        return Response.json(self.shown(task))

    def unblock(self, request: Request) -> Response:
        task = self.repository.find(request.number("id"))
        return Response.json(self.shown(self.repository.save(task.unblocked("the user unblocked it", self.time().timestamp()), request.actor)))

    def logs(self, request: Request) -> Response:
        return Response.json(self.task_logs.logs(self.repository.find(request.number("id"))))

    def log(self, request: Request) -> Response:
        task = self.repository.find(request.number("id"))
        return Response.json(self.task_logs.save(TaskLog.build(task, request.body.get("line", ""), self.time().timestamp()), request.actor), 201)

    def time(self) -> datetime:
        return self.time_source.moment()
