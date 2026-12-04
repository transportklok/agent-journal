from journal.engine.states.void import Void
from journal.features.workers.states.working_task import WorkingTask
from journal.features.workers.workers_options import BUILDER_MODE, WorkersOptions
from journal.support.agent_role import AgentRole
from tests.stories.builder.story_marks import setting, story
from tests.stories.fixtures.worker.worker_holding_a_test_turn import WorkerHoldingATestTurn


@story(WorkerHoldingATestTurn, mode=BUILDER_MODE, subject=AgentRole.WORKER)
@setting(WorkersOptions.TEST_COMMAND, "false")
def test_a_clock_out_naming_no_tests_with_a_reason_hands_the_work_in_without_waiting_on_a_test_turn(story):
    result = story.agent_runs(story.agents.subject, "clock-out 'only a setting changed' --tests 'none: only a setting changed'")
    result.expect_command_passed()
    result.expect_command_text("the journal runs no tests for your clock-out: only a setting changed")
    story.expect_task_logged(story.tasks.briefed, "no tests at clock-out: only a setting changed")
    story.expect_stack(story.agents.subject, Void)


@story(WorkerHoldingATestTurn, mode=BUILDER_MODE, subject=AgentRole.WORKER)
@setting(WorkersOptions.TEST_COMMAND, "false")
def test_a_clock_out_naming_no_tests_without_a_reason_is_refused_at_once_with_the_line_to_give_one(story):
    result = story.agent_runs(story.agents.subject, "clock-out 'only a setting changed' --tests none")
    result.expect_command_refused()
    result.expect_command_text("--tests \"none: <why>\"")
    story.expect_stack(story.agents.subject, Void, WorkingTask)
