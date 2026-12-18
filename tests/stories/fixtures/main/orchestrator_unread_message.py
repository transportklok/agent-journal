from journal.features.messages.messages_options import MessagesOptions
from journal.features.workers.states.orchestrating import Orchestrating
from tests.stories.fixtures.main.orchestrator_open_task import OrchestratorOpenTask
from tests.stories.fixtures.state_fixture import StateFixture


class OrchestratorUnreadMessage(StateFixture):
    """The user sent a message to the orchestrator and its reading deadline has not passed."""

    stack = (Orchestrating,)
    parent = OrchestratorOpenTask
    settings = ((MessagesOptions.ANSWER_DEADLINE, 60),)

    def steps(self, story) -> None:
        self.messages.first = story.user_sends_message("the tabs should be horizontal")

    def expected(self, story) -> None:
        story.expect_stack(story.agents.main, Orchestrating)
