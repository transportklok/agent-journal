from journal.features.reviewing.reviewing_options import ReviewingOptions
from journal.features.workers.states.orchestrating import Orchestrating
from tests.stories.fixtures.main.orchestrator_worker import OrchestratorWorker
from tests.stories.fixtures.state_fixture import StateFixture


class ReviewerOnTwoTasks(StateFixture):
    """With a reviewer on in orchestrator mode, the working worker proved both points of its task and the first of the docs queued behind it, and clocked out with proofs on the two tasks, so the journal sent a reviewer on its work, whose session started: story.tasks.queued, story.agents.reviewers.first()."""

    stack = (Orchestrating,)

    parent = OrchestratorWorker

    settings = ((ReviewingOptions.REVIEWER, True),)

    def steps(self, story) -> None:
        worker = story.agents.workers.first()
        self.tasks.queued = story.agent_creates_task(story.agents.main, "the docs")
        story.agent_runs(story.agents.main, f"worker queue {worker} {self.tasks.queued}")
        story.agent_proves(worker, 1, "parser.py:12, test_reads passes")
        story.agent_proves(worker, 2, "parser.py:30, test_names passes")
        story.agent_proves(worker, 1, "docs.md:4, the docs name the parser")
        story.agent_clocks_out(worker, "the docs are done")
        self.reviewers.first = story.newest("reviewers")
        story.agent_starts_a_session(story.agents.reviewers.first())

    def expected(self, story) -> None:
        story.expect_stack(story.agents.main, Orchestrating)
