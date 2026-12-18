from journal.features.sequences.states.following_sequence import FollowingSequence
from journal.features.tasks.states.ready import Ready
from journal.models.plan_state import PlanState
from tests.stories.fixtures.state_fixture import StateFixture
from tests.stories.fixtures.main.working_agent import WorkingAgent


class DraftPlan(StateFixture):
    """The agent drafted a plan, which starts the plan building sequence: story.plans.first, a draft with no phase."""

    stack = (Ready, FollowingSequence)

    parent = WorkingAgent

    def steps(self, story) -> None:
        self.plans.first = story.agent_creates_plan(story.agents.main, "the site", "the site is built")

    def expected(self, story) -> None:
        story.last_step.expect_command_text_without("created:")
        story.expect_plan(self.plans.first, state=PlanState.DRAFT)
        story.expect_stack(story.agents.main, Ready, FollowingSequence)
