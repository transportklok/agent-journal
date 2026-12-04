from journal.engine.states.void import Void
from journal.features.workers.workers_options import BUILDER_MODE
from journal.models.worker_state import WorkerState
from journal.support.agent_role import AgentRole
from tests.stories.builder.story_marks import story
from tests.stories.fixtures.worker.worker_clocking_out_in_the_journal import WorkerClockingOutInTheJournal

PASSING_SCRIPT = "#!/bin/sh\necho '1 passed'\n"


@story(WorkerClockingOutInTheJournal, mode=BUILDER_MODE, subject=AgentRole.WORKER)
def test_a_worker_started_again_after_a_restart_cut_off_its_clock_out_clocks_out_again_and_may_end_its_turn(story):
    story.worker_left_clocking_out_by_a_restart(story.agents.subject)
    story.project_script_holding("run_tests.sh", PASSING_SCRIPT)
    story.worker_test_run_ends_after(story.agents.subject, 1.0)
    result = story.agent_runs(story.agents.subject, "clock-out 'the parser is done' --tests passing_story.py")
    result.expect_command_passed()
    result.expect_command_text("if the journal restarts first, the turn is lost")
    story.expect_worker(story.agents.subject, state=WorkerState.CLOCKING_OUT)
    story.worker_clock_out_ends_in_the_journal(story.agents.subject)
    story.expect_worker(story.agents.subject, state=WorkerState.DELIVERED)
    story.expect_stack(story.agents.subject, Void)
