from collections.abc import Sequence

from journal.db.connection import Connection
from journal.events.bus import Bus
from journal.models.task import Task
from journal.models.worker_todo import WorkerTodo
from journal.repositories.linked_rows import LinkedRows
from journal.repositories.links import Links
from journal.repositories.scope import Scope
from journal.repositories.scoped_repository import ScopedRepository
from journal.support.actor import Actor
from journal.support.time_source import TimeSource

TODO_LINK = "todo"


class WorkerTodos(ScopedRepository[WorkerTodo], LinkedRows):
    link_kind = TODO_LINK
    model = WorkerTodo

    def __init__(self, connection: Connection, bus: Bus, scope: Scope, links: Links, time_source: TimeSource) -> None:
        super().__init__(connection, bus, scope, time_source)
        self.links = links

    def appended(self, task: Task, text: str, actor: Actor) -> WorkerTodo:
        return self.added(WorkerTodo(environment_id=task.environment_id, position=len(self.task_items(task)) + 1, text=text), task, actor)

    def task_items(self, task: Task) -> list[WorkerTodo]:
        return sorted(self.children(task), key=lambda item: item.position)

    def task_lists(self, tasks: Sequence[Task]) -> dict[int, list[WorkerTodo]]:
        return {task: sorted(items, key=lambda item: item.position) for task, items in self.grouped(tasks).items()}
