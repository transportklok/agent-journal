from journal.features.shell.commands.output_command import OutputCommand
from journal.features.shell.support.output_process_card import OutputProcessCard
from journal.features.shell.support.readers import Readers
from journal.features.tasks.support.task_test_runs import TaskTestRuns
from journal.models.command_output import CommandOutput
from journal.repositories.command_outputs import CommandOutputs
from journal.repositories.tasks import Tasks
from journal.support.time_source import TimeSource
from journal.repositories.test_turns import TestTurns
from journal.support.caller import Caller
from journal.support.missing_row import MissingRow
from journal.support.rejection import Rejection


class WorkerOutputCommand(OutputCommand):
    """journal output as a worker runs it: it reads and lists only the outputs of its own commands, and is told plainly when the output it names belongs to a test turn still queued."""

    def __init__(self, outputs: CommandOutputs, readers: Readers, card: OutputProcessCard, tasks: Tasks, test_runs: TaskTestRuns, time_source: TimeSource, turns: TestTurns) -> None:
        super().__init__(outputs, readers, card, tasks, test_runs, time_source)
        self.turns = turns

    def owned(self, n: int, caller: Caller) -> CommandOutput:
        try:
            output = self.outputs.find(n)
        except MissingRow:
            raise Rejection(self.absent(n, caller)) from None
        if output.creator != caller.actor:
            raise Rejection(f"output {n} is not worker {caller.worker_number}'s: a worker reads only the outputs of its own commands")
        return output

    def absent(self, n: int, caller: Caller) -> str:
        waiting = [turn.worker for turn in self.turns.waiting()]
        if caller.worker_number in waiting:
            return f"output {n} does not exist yet: your test turn is queued, place {waiting.index(caller.worker_number) + 1} of {len(waiting)}; its output appears when it runs"
        return f"output {n} is gone: the journal keeps the outputs of its last commands, and a finished one past them is removed"

    def page(self, last: int, caller: Caller) -> list[CommandOutput]:
        return self.outputs.page(last, creator=caller.actor)
