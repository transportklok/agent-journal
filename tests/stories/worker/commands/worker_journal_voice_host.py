from journal.engine.states.void import Void
from journal.features.calls.support.call_question import CallQuestion
from journal.features.messages.messages_nudges import MessagesNudges
from journal.features.workers.states.working_task import WorkingTask
from journal.features.workers.workers_options import BUILDER_MODE
from journal.support.agent_role import AgentRole
from tests.stories.builder.story_marks import story
from tests.stories.fixtures.worker.working_worker import WorkingWorker

QUESTION = "What is the newest log line of task 6850?"
ANSWER = "The worker clocked out at ten."


@story(WorkingWorker, mode=BUILDER_MODE, subject=AgentRole.WORKER)
def test_a_worker_running_journal_voice_gets_the_briefing_not_a_refusal(story):
    result = story.agent_runs(story.agents.subject, "call briefing")
    result.expect_command_passed()
    result.expect_command_text("# Journal briefing")
    result.expect_command_text("## Work in hand")
    story.expect_stack(story.agents.subject, Void, WorkingTask)


@story(WorkingWorker, mode=BUILDER_MODE, subject=AgentRole.WORKER)
def test_a_call_question_a_worker_leaves_is_typed_to_the_main_agent_at_once_and_its_reply_is_the_answer(story):
    result = story.agent_runs(story.agents.subject, f"call ask '{QUESTION}'")
    result.expect_command_passed()
    question = story.created_number("message")
    story.expect_typed_nudge(MessagesNudges.NEW_MESSAGE, n=question)
    result = story.agent_reads_message(story.agents.main, question)
    result.expect_command_text(QUESTION)
    result.expect_command_text(CallQuestion.READ_ONLY)
    story.agent_replies(story.agents.main, question, ANSWER)
    result = story.agent_runs(story.agents.subject, f"call answer {question}")
    result.expect_command_text(ANSWER)
    story.expect_stack(story.agents.subject, Void, WorkingTask)


@story(WorkingWorker, mode=BUILDER_MODE, subject=AgentRole.WORKER)
def test_a_worker_still_may_not_start_a_call_or_move_its_state(story):
    result = story.agent_runs(story.agents.subject, "call state 1 joined")
    result.expect_command_text("a worker may not run journal call state")
    story.expect_stack(story.agents.subject, Void, WorkingTask)
