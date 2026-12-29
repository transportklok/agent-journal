from journal.features.workers.states.orchestrating import Orchestrating
from tests.stories.fixtures.reviewer.reviewer_at_work import ReviewerAtWork
from tests.stories.fixtures.state_fixture import StateFixture


class RestingOrchestratorInReview(StateFixture):
    """While the reviewer judges the clocked-out worker's work, the orchestrator ended its turn, let through, and rests: story.agents.reviewers.first()."""

    stack = (Orchestrating,)

    parent = ReviewerAtWork

    def steps(self, story) -> None:
        story.agent_stops(story.agents.main).expect_allowed()

    def expected(self, story) -> None:
        story.expect_stack(story.agents.main, Orchestrating)
