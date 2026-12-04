from argparse import Namespace
from datetime import datetime, timedelta, timezone

from journal.config import Config
from journal.console.command import Command
from journal.features.workers.support.machine_load import MachineLoad
from journal.features.workers.support.test_turns import TestTurns
from journal.features.workers.workers_options import WorkersOptions
from journal.models.test_outcome import TestOutcome
from journal.models.test_turn import TestTurn
from journal.repositories.scope import Scope
from journal.repositories.setting_rows import SettingRows
from journal.repositories.test_turns import TestTurns as TurnRows
from journal.repositories.workers import Workers
from journal.support.caller import Caller
from journal.support.rejection import Rejection
from journal.support.time_source import TimeSource

# how far back the counts of passed and failed runs reach
COUNTED_HOURS = 1


class TestsCommand(Command):
    """The project's test command, set only once a run of it with the arguments of one test passes; the machine's load with the turns going and waiting, for the orchestrator to judge the budget by; and the budget set, written as the Settings page writes it, the next turns following it and runs already going left to end."""

    noun = "tests"

    __test__ = False

    def __init__(self, turns: TestTurns, rows: TurnRows, workers: Workers, settings: SettingRows, config: Config, scope: Scope, time_source: TimeSource) -> None:
        self.time_source = time_source
        self.turns, self.rows, self.workers, self.settings, self.config, self.scope = turns, rows, workers, settings, config, scope

    def arguments(self, verbs) -> None:
        command = self.verb(verbs, "command", "set the project's test command, which the journal runs each worker's tests with: it is set only once it passes with the arguments of one test")
        command.add_argument("line", help="the command without the tests, such as journal suite or vendor/bin/phpunit")
        command.add_argument("--proof", required=True, help="the arguments that run one test that passes, such as tests/test_cli.py -k version")
        self.verb(verbs, "load", "the machine's load and free memory, the load beyond what the test runs going explain, the turns going and waiting, and the runs passed and failed in the last hour")
        budget = self.verb(verbs, "budget", "set the test budget: the test runs at once, and the test ids one run may name; the next turns follow it, runs already going end as they are")
        budget.add_argument("runs", type=int, help="the test runs at once")
        budget.add_argument("per_run", type=int, nargs="?", help="the test ids one run may name")

    def command(self, args: Namespace, caller: Caller) -> int:
        line = args.line.strip()
        code, tail = self.turns.proved(f"{line} {args.proof}", str(self.config.root), caller, self.scope.id)
        if code != 0:
            raise Rejection(f"the test command is not set: {line} {args.proof} failed with code {code}\n{tail}")
        self.settings.set(WorkersOptions.TEST_COMMAND.key, line, caller.actor)
        self.settings.set(WorkersOptions.TEST_COMMAND_PROOF.key, args.proof, caller.actor)
        print(f"test command set: {line}, proved with {args.proof}; each worker's tests now run with it when it clocks out")
        return 0

    def load(self, args: Namespace, caller: Caller) -> int:
        started_turns, waiting = self.turns.running(), self.rows.waiting()
        machine = MachineLoad.read()
        excess = machine.beyond(len(started_turns))
        excess_note = f"; {excess} beyond what {len(started_turns)} test runs going explain" if excess else ""
        print(f"load {' '.join(map(str, machine.averages))} on {machine.cores} cores, {machine.free_megabytes:,} MB free{excess_note}")
        names = {worker.row_id: worker.name for worker in self.workers.selected_globally(self.workers.query().filter_listed("id", sorted({turn.worker for turn in [*started_turns, *waiting]})))}
        for state, turns in (("going", started_turns), ("waiting", waiting)):
            for turn in turns:
                print(f"{state}: {self.turn_line(turn, names)}")
        if not started_turns and not waiting:
            print("no turn going or waiting")
        counts = self.rows.outcome_counts(self.time_source.moment() - timedelta(hours=COUNTED_HOURS))
        print(f"last hour: {counts.get(TestOutcome.PASSED, 0)} passed, {counts.get(TestOutcome.FAILED, 0)} failed")
        return 0

    @staticmethod
    def turn_line(turn: TestTurn, names: dict[int, str]) -> str:
        worker = f"worker {turn.worker}, {names[turn.worker]}" if turn.worker in names else f"worker {turn.worker}"
        return f"turn {turn.id}, {worker}: {turn.ids}"

    def budget(self, args: Namespace, caller: Caller) -> int:
        if args.runs < 1 or (args.per_run is not None and args.per_run < 1):
            raise Rejection("a test budget is at least 1 run at once and 1 test id a run")
        self.settings.set(WorkersOptions.TEST_RUNS.key, args.runs, caller.actor)
        if args.per_run is not None:
            self.settings.set(WorkersOptions.TEST_ID_LIMIT.key, args.per_run, caller.actor)
        test_id_limit = self.settings.integer(WorkersOptions.TEST_ID_LIMIT)
        print(f"test budget: {args.runs} runs at once, {test_id_limit} test ids a run; the next turns follow it, runs already going end as they are")
        return 0
