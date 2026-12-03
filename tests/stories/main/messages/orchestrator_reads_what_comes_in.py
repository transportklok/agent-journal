from journal.engine.states.demand_block import DemandBlock
from journal.features.messages.messages_nudges import MessagesNudges
from journal.features.messages.messages_options import MessagesOptions
from journal.features.workers.states.orchestrating import Orchestrating
from journal.features.workers.workers_options import ORCHESTRATOR_MODE
from journal.support.agent_role import AgentRole
from tests.stories.builder.story_marks import setting, story
from tests.stories.fixtures.main.orchestrator_open_task import OrchestratorOpenTask


@story(OrchestratorOpenTask, mode=ORCHESTRATOR_MODE, subject=AgentRole.MAIN)
@setting(MessagesOptions.ANSWER_DEADLINE, 60)
def test_the_orchestrators_journal_commands_wait_once_the_users_message_waits_unread_past_the_deadline(story):
    """2 Dec: the orchestrator was told of the user's message and went on with journal commands for three and a half minutes before it read it."""
    message = story.user_sends_message("the tabs should be horizontal")
    story.agent_runs_in_the_shell(story.agents.subject, "journal worker list").expect_allowed()
    story.clock_ticks(story.setting(MessagesOptions.ANSWER_DEADLINE))
    result = story.agent_runs_in_the_shell(story.agents.subject, "journal worker list")
    result.expect_refused(story.agents.subject, MessagesNudges.UNREAD_TOOL_BLOCK, messages=str(message))
    story.expect_stack(story.agents.subject, Orchestrating, DemandBlock)


@story(OrchestratorOpenTask, mode=ORCHESTRATOR_MODE, subject=AgentRole.MAIN)
@setting(MessagesOptions.ANSWER_DEADLINE, 60)
def test_the_orchestrators_journal_commands_go_on_while_the_users_message_is_new(story):
    story.user_sends_message("the tabs should be horizontal")
    story.agent_runs_in_the_shell(story.agents.subject, "journal worker list").expect_allowed()
    story.expect_stack(story.agents.subject, Orchestrating)


@story(OrchestratorOpenTask, mode=ORCHESTRATOR_MODE, subject=AgentRole.MAIN)
@setting(MessagesOptions.ANSWER_DEADLINE, 60)
def test_the_read_of_the_users_message_goes_through_the_hold(story):
    message = story.user_sends_message("the tabs should be horizontal")
    story.agent_runs_in_the_shell(story.agents.subject, "journal worker list").expect_allowed()
    story.clock_ticks(story.setting(MessagesOptions.ANSWER_DEADLINE))
    story.agent_runs_in_the_shell(story.agents.subject, f"journal message read {message}").expect_allowed()
    story.expect_stack(story.agents.subject, Orchestrating)


@story(OrchestratorOpenTask, mode=ORCHESTRATOR_MODE, subject=AgentRole.MAIN)
@setting(MessagesOptions.ANSWER_DEADLINE, 60)
def test_the_hold_counts_from_the_messages_arrival_not_from_the_orchestrators_next_tool_use(story):
    """3 Dec: the orchestrator thought for over a minute between tool uses, and the user's message waited three minutes unread."""
    message = story.user_sends_message("where is the week 48 test list")
    story.clock_ticks(story.setting(MessagesOptions.ANSWER_DEADLINE))
    result = story.agent_runs_in_the_shell(story.agents.subject, "journal worker list")
    result.expect_refused(story.agents.subject, MessagesNudges.UNREAD_TOOL_BLOCK, messages=str(message))
    story.expect_stack(story.agents.subject, Orchestrating, DemandBlock)

