from journal.engine.states.void import Void
from journal.features.workers.workers_options import BUILDER_MODE, WorkersOptions
from journal.models.worker_state import WorkerState
from journal.support.agent_role import AgentRole
from tests.stories.builder.story_marks import setting, story
from tests.stories.fixtures.worker.worker_holding_a_test_turn import WorkerHoldingATestTurn

FAILING_SCRIPT = "#!/bin/sh\necho 'FAILED test_parser.py::test_reads - assert 1 == 2'\necho '1 failed'\nexit 1\n"


@story(WorkerHoldingATestTurn, mode=BUILDER_MODE, subject=AgentRole.WORKER)
@setting(WorkersOptions.TEST_COMMAND, "./run_tests.sh")
@setting(WorkersOptions.CLOCK_OUT_FOREGROUND_SECONDS, 0)
def test_a_clock_out_that_fails_in_the_journal_after_its_worker_was_released_leaves_it_released_and_sends_nothing_back(story):
    story.agent_runs(story.agents.subject, "clock-out 'the parser is done' --tests passing_story.py")
    story.agent_runs(story.agents.main, f"worker stop {story.agents.subject.number} --why 'the orchestrator takes this work itself'")
    story.agent_runs(story.agents.main, f"worker release {story.agents.subject.number} --drop")
    story.project_script_holding("run_tests.sh", FAILING_SCRIPT)
    story.worker_clock_out_ends_in_the_journal(story.agents.subject)
    story.expect_worker(story.agents.subject, state=WorkerState.RELEASED)
    story.expect_stack(story.agents.subject, Void)
