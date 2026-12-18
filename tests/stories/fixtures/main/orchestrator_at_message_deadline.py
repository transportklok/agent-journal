from journal.features.messages.messages_options import MessagesOptions
from journal.features.workers.states.orchestrating import Orchestrating
from tests.stories.fixtures.main.orchestrator_unread_message import OrchestratorUnreadMessage
from tests.stories.fixtures.state_fixture import StateFixture


class OrchestratorAtMessageDeadline(StateFixture):
    """The orchestrator could list its workers while the message was new, and has since reached its reading deadline."""

    stack = (Orchestrating,)
    parent = OrchestratorUnreadMessage

    def steps(self, story) -> None:
        story.agent_runs_in_the_shell(story.agents.main, "journal worker list").expect_allowed()
        story.expect_stack(story.agents.main, Orchestrating)
        story.clock_ticks(story.setting(MessagesOptions.ANSWER_DEADLINE))

    def expected(self, story) -> None:
        story.expect_stack(story.agents.main, Orchestrating)
