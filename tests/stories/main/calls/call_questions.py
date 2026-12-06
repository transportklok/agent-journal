from journal.features.calls.support.call_question import CallQuestion
from journal.features.messages.messages_nudges import MessagesNudges
from journal.features.tasks.states.ready import Ready
from journal.features.workers.workers_options import BUILDER_MODE
from journal.support.agent_role import AgentRole
from tests.stories.builder.story_marks import story
from tests.stories.fixtures.main.working_agent import WorkingAgent

QUESTION = "Is release week 48 on staging?"
ANSWER = "Yes, since this morning."


@story(WorkingAgent, mode=BUILDER_MODE, subject=AgentRole.MAIN)
def test_a_question_from_the_call_reaches_the_main_agent_as_a_message_and_its_reply_is_the_spoken_answer(story):
    story.user_types(f"call ask '{QUESTION}'")
    question = story.created_number("message")
    story.expect_typed_nudge(MessagesNudges.NEW_MESSAGE, n=question)
    result = story.agent_reads_message(story.agents.subject, question)
    result.expect_command_text(QUESTION)
    result.expect_command_text(CallQuestion.READ_ONLY)
    story.agent_replies(story.agents.subject, question, ANSWER)
    result = story.user_types(f"call answer {question}")
    result.expect_command_text(ANSWER)
    story.expect_stack(story.agents.subject, Ready)


@story(WorkingAgent, mode=BUILDER_MODE, subject=AgentRole.MAIN)
def test_a_call_question_the_main_agent_has_not_answered_yet_has_no_answer(story):
    story.user_types(f"call ask '{QUESTION}'")
    question = story.created_number("message")
    result = story.user_types(f"call answer {question}")
    result.expect_command_refused()
    result.expect_command_text("no answer yet")
    story.expect_stack(story.agents.subject, Ready)
