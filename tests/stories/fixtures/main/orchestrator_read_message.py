from journal.features.messages.messages_nudges import MessagesNudges
from journal.features.workers.states.orchestrating import Orchestrating
from journal.features.workers.workers_options import ORCHESTRATOR_MODE, WorkersOptions
from tests.stories.fixtures.main.working_agent import WorkingAgent
from tests.stories.fixtures.state_fixture import StateFixture


class OrchestratorReadMessage(StateFixture):
    """The agent orchestrates, and read the user's question and has not answered yet: story.messages.first."""

    stack = (Orchestrating,)

    parent = WorkingAgent

    settings = ((WorkersOptions.MODE, ORCHESTRATOR_MODE),)

    def steps(self, story) -> None:
        self.messages.first = story.user_sends_message("what do you mean here?")
        story.agent_reads_message(story.agents.main, self.messages.first)

    def expected(self, story) -> None:
        story.last_step.expect_agent_told(story.agents.main, MessagesNudges.MESSAGE_READ, n=self.messages.first)
        story.expect_stack(story.agents.main, Orchestrating)
