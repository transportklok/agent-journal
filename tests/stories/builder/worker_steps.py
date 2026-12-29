from tests.stories.builder.story_agent import StoryAgent
import json
import re
import shlex
import threading
import time
from collections.abc import Callable

from journal.engine.clock import Clock
from journal.events.blocking import Blocking
from journal.events.bus import Bus
from journal.events.worker_merging import WorkerMerging
from journal.features.workers.jobs.auto_dispatch import AutoDispatch
from journal.features.workers.support.clock_outs_running import ClockOutsRunning
from journal.features.workers.support.worker_branch import WorkerBranch
from journal.features.workers.support.worker_runner import WorkerRunner
from journal.models.command_output import CommandOutput
from journal.models.test_turn import TestTurn
from journal.models.worker_state import WorkerState
from journal.repositories.command_outputs import CommandOutputs
from journal.repositories.test_turns import TestTurns
from journal.repositories.scope import Scope
from journal.repositories.workers import Workers
from journal.support.actor import Actor
from journal.models.support.ref import Ref
from journal.repositories.tasks import WORKERS, Tasks

from journal.repositories.reviewers import Reviewers
from journal.repositories.verifiers import Verifiers
from journal.support.caller import Caller
from journal.support.decision import Decision
from journal.support.foreground_option import FOREGROUND_OPTION
from journal.support.time_source import TimeSource
from tests.agent_hooks import pass_time
from tests.stories.builder.step_result import StepResult

# the longest a run in the background may take to end by itself or at its time limit
BACKGROUND_RUN_SECONDS = 8


class WorkerSteps:
    """What a worker does in a story and how the agent sends one: dispatched on a task of its own, its clock-in, a proof of a point and its clock-out, each run as the worker it is, a command it only tries, which may be refused, a test turn it already holds and its end, one of its test turns moved to the background and that run's end, a clock-out left running beside its next steps and its end in the journal after its command answered, a file it commits in its worktree, and the journal's own dispatch of the next tasks."""

    def agent_dispatches_worker(self, agent: StoryAgent, name: str, task: int) -> int:
        self.agent_runs(agent, f"worker dispatch '{name}' --task {task} --changes 'the files of its task' --profile journal-medior --model sonnet --tests 'Scoped tests'")
        return self.created_number("worker")

    def agent_dispatches_worktree_worker(self, agent: StoryAgent, name: str, task: int) -> int:
        self.agent_runs(agent, f"worker dispatch '{name}' --task {task} --changes 'the files of its task' --profile journal-medior --model sonnet --tests 'Scoped tests' --worktree --no-libraries")
        self.last_step.expect_command_passed()
        return self.created_number("worker")

    def agent_dispatches_worker_on_plan(self, agent: StoryAgent, name: str, plan: int) -> int:
        self.agent_runs(agent, f"worker dispatch '{name}' --plan {plan} --changes 'the files of its tasks' --profile journal-medior --model sonnet --tests 'Scoped tests'")
        self.last_step.expect_command_passed()
        return self.newest("workers")

    def journal_dispatches_the_next_tasks(self) -> StepResult:
        self.app.container.get(AutoDispatch).tick(self.app.container.get(Clock).held_at)
        self.app.runtime().deferred.drain()
        return self.observed("the journal dispatches the next tasks", None, None)

    def agent_clocks_in(self, agent: StoryAgent) -> StepResult:
        return self.agent_runs_cleanly(agent, "clock-in")

    def agent_proves(self, agent: StoryAgent, point: int, proof: str) -> StepResult:
        return self.agent_runs_cleanly(agent, f"proof {point} '{proof}'")

    def agent_clocks_out(self, agent: StoryAgent, report: str) -> StepResult:
        return self.agent_runs_cleanly(agent, f"clock-out '{report}'")

    def worker_proves_its_point_again(self, agent: StoryAgent, point: int, proof: str) -> StepResult:
        self.agent_resumes_the_session(agent)
        self.agent_clocks_in(agent)
        self.agent_proves(agent, point, proof)
        self.agent_clocks_out(agent, f"point {point} again: {proof}")
        return self.worker_run_ends_with_its_session(agent, proof)

    def worker_run_ends_with_its_session(self, agent: StoryAgent, report: str) -> StepResult:
        self.agent_has_written(agent, report)
        return self.worker_run_ends_printing(agent, json.dumps({"result": report, "session_id": self.session_of(agent)}))

    def worker_run_ends_printing(self, agent: StoryAgent, printed: str) -> StepResult:
        runner = self.app.container.get(WorkerRunner)
        with self.app.container.get(Scope).environment(1):
            worker = self.app.container.get(Workers).find(agent.number)
            output, _ = runner.outputs(worker)
            output.parent.mkdir(parents=True, exist_ok=True)
            output.write_text(printed)
            runner.finish(worker, 0, Actor.system())
        return self.observed(f"the {agent.role}'s run ends", None, None)

    def worker_run_ends_on_the_row_it_read_before(self, agent: StoryAgent, meanwhile: Callable[[], StepResult]) -> StepResult:
        """The worker's run ends on the row it read before meanwhile ran, as a run that ends while its reviewer reports does."""
        runner = self.app.container.get(WorkerRunner)
        with self.app.container.get(Scope).environment(1):
            read = self.app.container.get(Workers).find(agent.number)
        happened = meanwhile()
        with self.app.container.get(Scope).environment(1):
            runner.close(read, "the parser is done", Actor.system())
        return happened

    def worker_loses_its_task(self, agent: StoryAgent) -> StepResult:
        with self.app.container.get(Scope).environment(1):
            self.app.container.get(Tasks).release(Ref(WORKERS, agent.number), Actor.system())
        return self.observed(f"the {agent.role} holds no task any more", None, None)

    def worker_merges_held_while(self, reason: str, meanwhile: Callable[[], StepResult]) -> StepResult:
        """Each worker merge the journal is about to make while meanwhile runs is refused with the reason, as a plugin that judges the whole tree holds one; the module's journal is shared, so the hold lets go once meanwhile ran."""
        held = HeldMerges(reason)
        self.app.container.get(Bus).add_answer_listener(WorkerMerging, held, Blocking.ANSWER)
        self.observed(f"a plugin holds each worker merge: {reason}", None, None)
        try:
            return meanwhile()
        finally:
            held.holding = False

    def worker_review_settles_meanwhile(self, agent: StoryAgent) -> StepResult:
        with self.app.container.get(Scope).environment(1):
            workers = self.app.container.get(Workers)
            workers.save(workers.find(agent.number).with_(review_pending=False, review_queued_at=0.0), Actor.system())
        return self.observed(f"the {agent.role}'s review is settled meanwhile", None, None)

    def worker_belongs_to_another_session(self, agent: StoryAgent) -> StepResult:
        with self.app.container.get(Scope).environment(1):
            workers = self.app.container.get(Workers)
            workers.save(workers.find(agent.number).dispatched_by("another-session"), Actor.system())
        return self.observed(f"the {agent.role} was sent out by another session", None, None)

    def worker_holds_its_clock_out_token(self, agent: StoryAgent) -> StepResult:
        with self.app.container.get(Scope).environment(1):
            workers = self.app.container.get(Workers)
            workers.save(workers.find(agent.number).with_(token_hash="clock-out"), Actor.system())
        return self.observed(f"the {agent.role} reports only by clocking out", None, None)

    def worker_run_ends_mid_turn(self, agent: StoryAgent, report: str) -> StepResult:
        with self.app.container.get(Scope).environment(1):
            workers = self.app.container.get(Workers)
            workers.save(workers.find(agent.number).with_(token_hash="mid-turn"), Actor.system())
        return self.worker_run_ends_with_its_session(agent, report)

    def worker_has_a_test_turn_running(self, agent: StoryAgent, ids: str) -> StepResult:
        with self.app.container.get(Scope).environment(1):
            worker = self.app.container.get(Workers).find(agent.number)
            folder = str(self.app.container.get(WorkerBranch).place(worker))
            turn = TestTurn(environment_id=1, worker=worker.id, ids=ids, command=f"./run_tests.sh {ids}", folder=folder).started(self.app.container.get(TimeSource).seconds())
            self.app.container.get(TestTurns).save(turn, Actor.worker(worker.id))
        return self.observed(f"the {agent.role} has a test turn running {ids}", None, None)

    def worker_left_clocking_out_by_a_restart(self, agent: StoryAgent) -> StepResult:
        with self.app.container.get(Scope).environment(1):
            workers = self.app.container.get(Workers)
            workers.save(workers.find(agent.number).with_(state=WorkerState.CLOCKING_OUT), Actor.system())
        return self.observed(f"a restart cut off the {agent.role}'s clock-out, which went on in the journal", None, None)

    def test_turn_left_waiting_by_a_gone_caller(self, agent: StoryAgent, ids: str) -> StepResult:
        with self.app.container.get(Scope).environment(1):
            turn = TestTurn(environment_id=1, worker=agent.number + 1000, ids=ids, command=f"./run_tests.sh {ids}", folder=str(self.app.config.home / "elsewhere"))
            self.app.container.get(TestTurns).save(turn, Actor.system())
        return self.observed(f"a test turn for {ids} waits ahead of the {agent.role}'s, its caller gone", None, None)

    def worker_test_run_ends_after(self, agent: StoryAgent, seconds: float) -> StepResult:
        threading.Timer(seconds, self.ended_turns, (agent,)).start()
        return self.observed(f"the {agent.role}'s test run ends after {seconds:g} seconds", None, None)

    def worker_test_run_ends(self, agent: StoryAgent) -> StepResult:
        self.ended_turns(agent)
        return self.observed(f"the {agent.role}'s test run ends", None, None)

    def agent_backgrounds_test_turn(self, agent: StoryAgent, ids: str) -> int:
        outcomes: list = []
        newest = self.newest_output()
        thread = threading.Thread(target=lambda: outcomes.append(self.app.console().run(["tests", "turn", ids], self.caller_of(agent))), daemon=True)
        thread.start()
        self.wait_output(lambda: self.newest_output() > newest and self.output_row(self.newest_output()).moved)
        pass_time(self.app, self.setting(FOREGROUND_OPTION))
        thread.join(BACKGROUND_RUN_SECONDS)
        self.record_command(f"the {agent.role}'s test turn moves to the background", outcomes[0])
        return self.newest_output()

    def test_run_stops(self, output: int) -> StepResult:
        self.wait_output(lambda: self.output_row(output).ended)
        return self.observed("the test run in the background ends", None, None)

    def wait_output(self, test: Callable[[], bool]) -> None:
        deadline = time.time() + BACKGROUND_RUN_SECONDS
        while not test() and time.time() < deadline:
            time.sleep(0.05)

    def output_row(self, output: int) -> CommandOutput:
        with self.app.container.get(Scope).environment(1):
            return self.app.container.get(CommandOutputs).find(output)

    def worker_clock_out_starts(self, agent: StoryAgent, line: str) -> StepResult:
        outcomes: list = []
        thread = threading.Thread(target=lambda: outcomes.append(self.app.console().run(shlex.split(line), self.caller_of(agent))), daemon=True)
        self.clock_outs_going[agent.number] = (thread, outcomes)
        thread.start()
        running, deadline = self.app.container.get(ClockOutsRunning), time.time() + 10
        while thread.is_alive() and not running.is_running(agent.number) and time.time() < deadline:
            time.sleep(0.05)
        return self.observed(f"the {agent.role}'s clock-out starts and keeps running", None, None)

    def worker_clock_out_ends(self, agent: StoryAgent) -> StepResult:
        thread, outcomes = self.clock_outs_going.pop(agent.number)
        thread.join(30)
        return self.record_command(f"the {agent.role}'s first clock-out ends", outcomes[0])

    def worker_clock_out_ends_in_the_journal(self, agent: StoryAgent) -> StepResult:
        running, deadline = self.app.container.get(ClockOutsRunning), time.time() + 30
        while running.is_running(agent.number) and time.time() < deadline:
            time.sleep(0.05)
        assert not running.is_running(agent.number), f"the {agent.role}'s clock-out still runs in the journal"
        return self.observed(f"the {agent.role}'s clock-out ends in the journal", None, None)

    def worker_commits_a_file_in_its_worktree(self, agent: StoryAgent, path: str, text: str) -> StepResult:
        folder = next((self.app.config.home / "worktrees").glob(f"{agent.number}-*"))
        (folder / path).write_text(text)
        self.git_in(folder, "add", path)
        self.git_in(folder, "-c", "user.email=story@example.com", "-c", "user.name=Story", "commit", "-q", "-m", f"add {path}")
        return self.observed(f"the {agent.role} commits {path} in its worktree", None, None)

    def ended_turns(self, agent: StoryAgent) -> None:
        with self.app.container.get(Scope).environment(1):
            rows = self.app.container.get(TestTurns)
            for turn in [turn for turn in rows.running() if turn.worker == agent.number]:
                rows.save(turn.ended(), Actor.system())

    def agent_runs_cleanly(self, agent: StoryAgent, line: str) -> StepResult:
        result = self.agent_runs(agent, line)
        assert result.command.code == 0, f"the {agent.role}'s {line} was refused: {result.command.error or result.command.text}"
        return result

def worker_session(worker: int) -> str:
    return f"w{worker}"


class HeldMerges:
    """A plugin's refusal of each worker merge, with its reason, while it holds; once let go it allows every merge."""

    def __init__(self, reason: str) -> None:
        self.reason, self.holding = reason, True

    def handle(self, event: WorkerMerging) -> Decision:
        return Decision.refuse(self.reason) if self.holding and type(event) is WorkerMerging else Decision()
