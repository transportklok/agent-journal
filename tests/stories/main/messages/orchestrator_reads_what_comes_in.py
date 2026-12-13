from journal.engine.states.demand_block import DemandBlock
from journal.features.messages.messages_nudges import MessagesNudges
from journal.features.messages.messages_options import MessagesOptions
from journal.features.workers.states.orchestrating import Orchestrating
from journal.features.workers.workers_options import ORCHESTRATOR_MODE
from journal.support.agent_role import AgentRole
from tests.stories.builder.story_marks import story
from tests.stories.fixtures.main.orchestrator_at_message_deadline import OrchestratorAtMessageDeadline
from tests.stories.fixtures.main.orchestrator_unread_message import OrchestratorUnreadMessage


@story(OrchestratorAtMessageDeadline, mode=ORCHESTRATOR_MODE, subject=AgentRole.MAIN)
def test_the_orchestrators_journal_commands_wait_once_the_users_message_waits_unread_past_the_deadline(story):
    """2 Dec: the orchestrator was told of the user's message and went on with journal commands for three and a half minutes before it read it."""
    result = story.agent_runs_in_the_shell(story.agents.subject, "journal worker list")
    result.expect_refused(story.agents.subject, MessagesNudges.UNREAD_TOOL_BLOCK, messages=str(story.messages.first))
    story.expect_stack(story.agents.subject, Orchestrating, DemandBlock)


@story(OrchestratorAtMessageDeadline, mode=ORCHESTRATOR_MODE, subject=AgentRole.MAIN)
def test_the_read_of_the_users_message_goes_through_the_hold(story):
    story.agent_runs_in_the_shell(story.agents.subject, f"journal message read {story.messages.first}").expect_allowed()
    story.expect_stack(story.agents.subject, Orchestrating)


@story(OrchestratorUnreadMessage, mode=ORCHESTRATOR_MODE, subject=AgentRole.MAIN)
def test_the_hold_counts_from_the_messages_arrival_not_from_the_orchestrators_next_tool_use(story):
    """3 Dec: the orchestrator thought for over a minute between tool uses, and the user's message waited three minutes unread."""
    story.clock_ticks(story.setting(MessagesOptions.ANSWER_DEADLINE))
    result = story.agent_runs_in_the_shell(story.agents.subject, "journal worker list")
    result.expect_refused(story.agents.subject, MessagesNudges.UNREAD_TOOL_BLOCK, messages=str(story.messages.first))
    story.expect_stack(story.agents.subject, Orchestrating, DemandBlock)
