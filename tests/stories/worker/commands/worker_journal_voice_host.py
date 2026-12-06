from journal.engine.states.void import Void
from journal.features.workers.states.working_task import WorkingTask
from journal.features.workers.workers_options import BUILDER_MODE
from journal.support.agent_role import AgentRole
from tests.stories.builder.story_marks import story
from tests.stories.fixtures.worker.working_worker import WorkingWorker

QUESTION = "What is the newest log line of task 6850?"


@story(WorkingWorker, mode=BUILDER_MODE, subject=AgentRole.WORKER)
def test_a_worker_running_journal_voice_gets_the_briefing_not_a_refusal(story):
    result = story.agent_runs(story.agents.subject, "call briefing")
    result.expect_command_passed()
    result.expect_command_text("# Journal briefing")
    result.expect_command_text("## Work in hand")
    story.expect_stack(story.agents.subject, Void, WorkingTask)


@story(WorkingWorker, mode=BUILDER_MODE, subject=AgentRole.WORKER)
def test_a_worker_may_not_ask_in_a_call_so_no_question_reaches_the_main_agent_as_journal_voice(story):
    result = story.agent_runs(story.agents.subject, f"call ask '{QUESTION}'")
    result.expect_command_refused()
    result.expect_command_text("a worker may not run journal call ask")
    result.expect_command_text("journal worker status")
    story.expect_stack(story.agents.subject, Void, WorkingTask)


@story(WorkingWorker, mode=BUILDER_MODE, subject=AgentRole.WORKER)
def test_a_worker_still_may_not_start_a_call_or_move_its_state(story):
    result = story.agent_runs(story.agents.subject, "call start --request 1")
    result.expect_command_text("a worker may not run journal call start")
    result = story.agent_runs(story.agents.subject, "call state 1 joined")
    result.expect_command_text("a worker may not run journal call state")
    story.expect_stack(story.agents.subject, Void, WorkingTask)
