import shlex
from functools import partial
from argparse import Namespace
from pathlib import Path

from journal.console.command import Command
from journal.engine.command_events import CommandEvents
from journal.events.worker_clocking_out import WorkerClockingOut
from journal.events.worker_delivering import WorkerDelivering
from journal.events.worker_merging import WorkerMerging
from journal.features.plugins.plugins_options import PluginsOptions
from journal.support.time_source import TimeSource
from journal.features.workers.support.worker_branch import REBASE_STEPS, WorkerBranch
from journal.features.workers.support.affected_tests import AffectedTests
from journal.features.workers.support.clock_out_run import ClockOutRun
from journal.features.workers.support.clock_outs_running import ClockOutsRunning
from journal.features.workers.support.worker_actions import WorkerActions
from journal.features.workers.workers_options import WorkersOptions
from journal.features.workers.support.test_selection import TestSelection
from journal.features.workers.support.test_turns import TestTurns
from journal.features.workers.support.worker_reports import WorkerReports
from journal.models.task_log import TaskLog
from journal.models.support.ref import Ref
from journal.models.task import Task
from journal.models.worker import Worker
from journal.features.workers.support.queue_advance import QueueAdvance
from journal.repositories.setting_rows import SettingRows
from journal.repositories.task_logs import TaskLogs
from journal.repositories.tasks import Tasks
from journal.repositories.workers import Workers
from journal.support.actor import Actor
from journal.support.caller import Caller
from journal.support.rejection import Rejection
from journal.features.workers.support.worker_stacks import WorkerStacks


TESTING_REFUSAL = "your clock-out was held by a plugin before the journal rebased your work and ran your tests; fix what it found, then clock out again"
DELIVERY_REFUSAL = "your tests passed, but a plugin held your work before it reaches the agent that sent you; fix what it found, then clock out again, and the journal runs your tests again"
CONTINUES = "your clock-out continues on the journal{turn}: the journal hands your work in when the tests pass and tells you if they fail, so end your turn now; if the journal restarts first, the turn is lost and the journal starts you again to clock out once more, and then you clock out again"
SENT_BACK = "Your clock-out, which went on in the journal after it answered you, did not stand. Fix what it found, then clock out again:"
UNTRACKED_REFUSAL = "your branch adds {files}, which lie untracked in the checkout and differ from your copies, so git cannot take your work in; the route is yours: copy the checkout's copy over yours unchanged (cp {checkout}/<file> <file> in your worktree), and clock out: a checkout copy your branch holds byte for byte blocks nothing, and the merge sets it aside; a change of your own to them comes after, in a job sent to you"
SEND_BACK_LIMIT = 10
SEND_BACK_CAPPED = "its clock-out was sent back {limit} times in a row and is not sent back again; the agent that sent it decides: {refusal}"
UNSENT = "its clock-out did not stand and it could not be sent back ({reason}): {refusal}"

class DepartureCommand(Command):
    """journal clock-out "<report>": a worker's one report, accepted only once every point of its task's brief has a valid proof, its worktree has no uncommitted file and its branch has been moved up to the branch its work merges into, a clash there sent back to it at once with the files that clash, and, while the journal runs the tests, the tests it names have passed in its worktree, a failing run sent back to it at once with its failing lines. A worker with a task still queued may not clock out: the journal hands it the next as it proves the last point of this one, and it clocks out once, when its queue is done, a blocked task next in the queue or a point proved not done ending the queue there. A worktree whose branch adds no commit and changes no file is handed in without a test run. A clock-out still waiting for or running its tests when the setting's seconds have passed answers the worker that it goes on in the journal by itself, and the worker may end its turn: the work is handed in once the tests pass, and a refusal sends the worker back in its last session with it, or, where it cannot be sent back, ends the worker unfinished, which tells the agent that sent it. A second clock-out of a worker whose clock-out still runs is refused at once."""

    noun = "clock-out"
    default_verb = "record"

    def __init__(self, workers: Workers, tasks: Tasks, reports: WorkerReports, branch: WorkerBranch, turns: TestTurns, settings: SettingRows, logs: TaskLogs, events: CommandEvents, time_source: TimeSource, affected: AffectedTests, advance: QueueAdvance, stacks: WorkerStacks, running: ClockOutsRunning, actions: WorkerActions) -> None:
        self.advance, self.stacks, self.running, self.actions = advance, stacks, running, actions
        self.workers, self.tasks, self.reports, self.branch = workers, tasks, reports, branch
        self.turns, self.settings, self.logs, self.events, self.time_source, self.affected = turns, settings, logs, events, time_source, affected

    def arguments(self, verbs) -> None:
        record = self.verb(verbs, "record", "hand in your work with your report, once each point of your brief has a proof")
        record.add_argument("report")
        record.add_argument("--tests", default="", help="the arguments the project's test command takes to run the tests that cover the files you changed and the tests you wrote, never the whole suite; the journal runs them before your clock-out stands")

    def record(self, args: Namespace, caller: Caller) -> int:
        worker = self.workers.find(caller.worker_number)
        run = ClockOutRun(partial(self.recorded, args, caller, worker), partial(self.continued, worker, caller), partial(self.sent_back, worker.id))
        code = self.running.answered(worker.id, partial(self.continues, worker), run, self.settings.integer(WorkersOptions.CLOCK_OUT_FOREGROUND_SECONDS))
        if code is None:
            print(self.continues(worker))
            return 0
        return code

    def continued(self, worker: Worker, caller: Caller) -> None:
        self.workers.clock_out_continued(worker.id, self.time_source.seconds(), caller.actor)

    def continues(self, worker: Worker) -> str:
        turn = self.turns.held_turn(worker)
        return CONTINUES.format(turn=f": its test turn {turn.id} is {turn.state.value}" if turn is not None else "")

    def sent_back(self, worker: int, refusal: str) -> None:
        if not self.tasks.holder_task_ids(Ref(Worker.table(), worker)):
            return
        held = self.workers.find(worker)
        if held.is_retired_or_stopped():
            return
        if held.send_backs() >= SEND_BACK_LIMIT:
            self.workers.save(held.unfinished(self.time_source.seconds(), SEND_BACK_CAPPED.format(limit=SEND_BACK_LIMIT, refusal=refusal)), Actor.system())
            return
        try:
            self.actions.redo(worker, f"{SENT_BACK}\n{refusal}", Actor.system())
        except Rejection as unsent:
            self.workers.save(self.workers.find(worker).unfinished(self.time_source.seconds(), UNSENT.format(reason=unsent, refusal=refusal)), Actor.system())

    def recorded(self, args: Namespace, caller: Caller, worker: Worker) -> int:
        holdings = self.tasks.holder_task_ids(Ref(Worker.table(), worker.id))
        if not holdings:
            raise Rejection(f"worker {worker.id} has no task: a worker clocks out of the task it was sent on")
        task = self.tasks.find(holdings[0])
        following = self.advance.next_task(worker, task)
        if following is not None:
            raise Rejection(f"you clock out once your queue is done: prove task {task.id}, and its last proof hands you task {following.id}")
        missing = self.advance.unproved(task)
        if missing:
            raise Rejection(f"point {', '.join(map(str, missing))} of task {task.id} has no proof: `journal proof <point> \"<file:line and test>\"`")
        start_heads = self.branch.worktree_heads(worker)
        committed = self.branch.commit_changes(worker, f"Task {task.id}: {task.title}")
        self.plugin_check(WorkerClockingOut, worker, task, TESTING_REFUSAL)
        clashing = self.clashing(worker)
        if clashing:
            raise Rejection(f"your work, rebased onto {self.branch.project_heads(worker)}, clashes: {clashing}; {REBASE_STEPS}, then clock out")
        lost = self.branch.lost_commits(committed)
        if lost:
            raise Rejection(f"your work reaches no commit: {', '.join(lost)} was committed, but the rebase onto the project's branch left it out of your branch; ask the agent that sent you to look, and clock out again")
        uncommitted = self.branch.uncommitted_files(worker) if worker.worktree else []
        if uncommitted:
            raise Rejection(f"still not committed after the journal's commit: {', '.join(uncommitted)}; check git status, fix it and clock out")
        strays = self.branch.other_repository_work(worker) if worker.worktree else []
        if strays:
            raise Rejection(f"your worktree folders outside your task's repositories hold work to lose: {', '.join(strays)}; move or remove them")
        lying = self.branch.branch_untracked_files(worker) if worker.worktree else []
        if lying:
            raise Rejection(UNTRACKED_REFUSAL.format(files=", ".join(lying), checkout=self.branch.config.root))
        if self.branch.worktree_heads(worker) != start_heads:
            print(f"the journal committed your work and rebased it onto the project's branch, at {self.branch.project_heads(worker)}; your clock-out has not stood yet, it goes on and stands only when a line says you clocked out; if a refusal follows, fix what it names and run journal clock-out again")
        if worker.rebase_due:
            self.workers.save(self.workers.find(worker.id).rebased(f"its worktree rebased onto the project's branch at its clock-out, at {self.branch.project_heads(worker)}", self.time_source.moment().timestamp()), caller.actor)
        left = self.stacks.running(self.branch.place(worker)) if worker.worktree else []
        if left:
            raise Rejection(f"your Docker stacks still run: {', '.join(left)}; take them down first: {self.stacks.command(left)}")
        if self.turns.has_command(str(self.branch.place(worker))):
            self.tested_if_changed(worker, task, args.tests, caller)
        self.plugin_check(WorkerDelivering, worker, task, DELIVERY_REFUSAL)
        self.branch.delivered_recorded(worker)
        self.reports.delivered(worker, args.report, caller.actor)
        print(f"worker {worker.id} clocked out of task {task.id}; the agent that sent you checks each proof")
        started = self.stacks.running(self.branch.place(worker)) if worker.worktree else []
        if started:
            print(f"the journal took down the Docker stacks its test run started: {', '.join(self.stacks.taken_down(started))}")
        return 0

    def plugin_check(self, event_class: type[WorkerMerging], worker: Worker, task: Task, refusal_heading: str) -> None:
        if not worker.worktree:
            return
        refusals = self.events.worker_merging(self.branch.merging_event(event_class, worker, task.id, self.settings.integer(PluginsOptions.CLOCK_OUT_WINDOW_SECONDS) * 1000))
        if refusals:
            raise Rejection(refusal_heading + "\n" + "\n".join(refusals))

    def tested_if_changed(self, worker: Worker, task: Task, tests: str, caller: Caller) -> None:
        if not self.is_unchanged(worker):
            self.tested(worker, task, tests, caller)
            return
        self.logs.save(TaskLog.build(task, "no changes, no tests at clock-out", self.time_source.moment().timestamp()), caller.actor)
        print("your branch changes no file, so the journal runs no tests for it")

    def tested(self, worker: Worker, task: Task, tests: str, caller: Caller) -> None:
        if TestSelection.parsed(tests).is_none():
            self.untested(worker, task, TestSelection.parsed(tests), caller)
            return
        folder = self.branch.place(worker)
        if not TestSelection.parsed(tests).names_tests(folder):
            touched = self.branch.touched(worker) or ()
            if touched:
                raise Rejection(f"name the tests for {', '.join(touched)}: journal clock-out \"<report>\" --tests \"<args>\"")
            raise Rejection('name the tests: journal clock-out "<report>" --tests "<args>"; '
                            'for no changed files, use --tests "none: <why>"')
        turn, run_lines = self.turns.checked(worker, self.with_affected(worker, tests.strip(), folder), caller)
        if not turn.has_passed():
            raise Rejection(f"your tests did not pass, so your clock-out does not stand: fix them and clock out again\n{run_lines}")
        self.logs.save(TaskLog.build(task, f"tests passed at clock-out: {turn.command}", self.time_source.moment().timestamp()), caller.actor)

    def untested(self, worker: Worker, task: Task, selection: TestSelection, caller: Caller) -> None:
        """A clock-out whose worker says no test covers its change takes no test turn, unless the project's affected-tests command names some."""
        if not selection.none_reason():
            raise Rejection('say why no test covers your change: journal clock-out "<report>" --tests "none: <why>"')
        covering = self.affected.selection(worker).arguments
        if covering:
            self.tested(worker, task, shlex.join(covering), caller)
            return
        self.logs.save(TaskLog.build(task, f"no tests at clock-out: {selection.none_reason()}", self.time_source.moment().timestamp()), caller.actor)
        print(f"the journal runs no tests for your clock-out: {selection.none_reason()}")

    def with_affected(self, worker: Worker, tests: str, folder: Path) -> str:
        missing = TestSelection.parsed(tests).missing(self.affected.selection(worker))
        if not missing:
            return tests
        print(f"the journal runs the tests that cover your changes and that you did not name too: {' '.join(missing)}")
        return f"{tests} && {self.turns.command(str(folder))} {shlex.join(missing)}"

    def is_unchanged(self, worker: Worker) -> bool:
        return worker.worktree and self.branch.touched(worker) == () and self.branch.unmerged_count(worker) == 0

    def clashing(self, worker: Worker) -> str:
        return self.branch.rebased_onto_branch(worker)

