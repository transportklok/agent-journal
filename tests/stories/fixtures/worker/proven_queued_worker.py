from journal.engine.states.void import Void
from journal.features.workers.states.working_task import WorkingTask
from journal.features.workers.workers_nudges import WorkersNudges
from journal.features.workers.workers_options import WorkersOptions
from tests.stories.fixtures.state_fixture import StateFixture
from tests.stories.fixtures.worker.queued_worker import QueuedWorker

TEST_SCRIPT = "#!/bin/sh\ncase \"$*\" in *passing*) echo '1 passed'; exit 0;; *) echo '1 failed'; exit 1;; esac\n"


class ProvenQueuedWorker(StateFixture):
    """The worker proved both tasks assigned to it and has test results available at clock-out."""

    stack = (Void, WorkingTask)
    parent = QueuedWorker
    settings = ((WorkersOptions.TEST_COMMAND, "./run_tests.sh"),)

    def steps(self, story) -> None:
        worker = story.agents.workers.first()
        story.agent_proves(worker, 1, "parser.py:12, test_reads passes")
        result = story.agent_proves(worker, 2, "parser.py:30, test_names passes")
        result.expect_command_text(f"your next task, {self.tasks.queued}")
        result.expect_agent_not_told(story.agents.main, WorkersNudges.WORK_READY)
        story.agent_proves(worker, 1, "docs.md:4, the docs name the parser")

    def expected(self, story) -> None:
        story.expect_stack(story.agents.workers.first(), Void, WorkingTask)
