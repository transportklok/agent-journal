from journal.engine.states.demand_block import DemandBlock
from journal.features.messages.messages_nudges import MessagesNudges
from journal.features.messages.messages_options import MessagesOptions
from journal.features.workers.states.orchestrating import Orchestrating
from journal.features.workers.workers_options import ORCHESTRATOR_MODE, WorkersOptions
from journal.support.agent_role import AgentRole
from tests.stories.builder.story_marks import setting, story
from tests.stories.fixtures.main.orchestrator_read_message import OrchestratorReadMessage


@story(OrchestratorReadMessage, mode=ORCHESTRATOR_MODE, subject=AgentRole.MAIN)
@setting(MessagesOptions.TOOL_BLOCK_LIMIT, 2)
@setting(WorkersOptions.ORCHESTRATOR_HANDS_OFF, False)
def test_the_orchestrators_tools_wait_after_the_set_uses_until_it_answers_the_user(story):
    """On the hosted journal the orchestrator read the user's message and made 23 tool uses over four minutes before it answered (1 Dec)."""
    message = story.messages.first
    story.agent_consumes(story.agents.subject, MessagesOptions.TOOL_BLOCK_LIMIT)
    result = story.agent_reads(story.agents.subject)
    result.expect_refused(story.agents.subject, MessagesNudges.UNANSWERED_TOOL_BLOCK, messages=message)
    story.expect_stack(story.agents.subject, Orchestrating, DemandBlock)


@story(OrchestratorReadMessage, mode=ORCHESTRATOR_MODE, subject=AgentRole.MAIN)
@setting(MessagesOptions.TOOL_BLOCK_LIMIT, 0)
def test_the_orchestrators_journal_commands_wait_too_until_it_answers_the_user(story):
    """The orchestrator's work is journal commands, which the hold let through: it merged and dispatched for minutes before it answered (1 Dec)."""
    message = story.messages.first
    result = story.agent_runs_in_the_shell(story.agents.subject, "journal worker list")
    result.expect_refused(story.agents.subject, MessagesNudges.UNANSWERED_TOOL_BLOCK, messages=message)
    story.expect_stack(story.agents.subject, Orchestrating, DemandBlock)


@story(OrchestratorReadMessage, mode=ORCHESTRATOR_MODE, subject=AgentRole.MAIN)
@setting(MessagesOptions.ANSWER_DEADLINE, 60)
def test_the_orchestrators_tools_wait_once_a_minute_has_passed_since_it_read_the_users_message(story):
    """Twenty-three steps of up to nine seconds each kept the user waiting three and a half minutes (1 Dec)."""
    message = story.messages.first
    story.agent_runs_in_the_shell(story.agents.subject, "journal worker list").expect_allowed()
    story.clock_ticks(story.setting(MessagesOptions.ANSWER_DEADLINE))
    result = story.agent_reads(story.agents.subject)
    result.expect_refused(story.agents.subject, MessagesNudges.UNANSWERED_TOOL_BLOCK, messages=message)
    story.expect_stack(story.agents.subject, Orchestrating, DemandBlock)


@story(OrchestratorReadMessage, mode=ORCHESTRATOR_MODE, subject=AgentRole.MAIN)
def test_the_orchestrators_reply_goes_through_the_hold_and_lifts_it(story):
    message = story.messages.first
    story.agent_replies(story.agents.subject, message, "the test calls made it")
    story.agent_runs_in_the_shell(story.agents.subject, "journal worker list").expect_allowed()
    story.expect_stack(story.agents.subject, Orchestrating)

