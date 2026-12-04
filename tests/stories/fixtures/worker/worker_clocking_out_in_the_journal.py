from journal.engine.states.void import Void
from journal.features.tasks.states.external_wait import ExternalWait
from journal.features.tasks.states.ready import Ready
from journal.features.workers.states.working_task import WorkingTask
from journal.features.workers.workers_options import WorkersOptions
from tests.stories.fixtures.state_fixture import StateFixture
from tests.stories.fixtures.worker.worker_holding_a_test_turn import WorkerHoldingATestTurn


class WorkerClockingOutInTheJournal(StateFixture):
    """The worker holding a test turn, in a project whose test command is a script and whose clock-outs answer at once and go on in the journal."""

    stack = (Ready, ExternalWait)

    parent = WorkerHoldingATestTurn

    def steps(self, story) -> None:
        story.user_sets(WorkersOptions.CLOCK_OUT_FOREGROUND_SECONDS, 0)
        story.user_sets(WorkersOptions.TEST_COMMAND, "./run_tests.sh")

    def expected(self, story) -> None:
        story.expect_test_turn_running_for(story.agents.workers.first())
        story.expect_stack(story.agents.workers.first(), Void, WorkingTask)
