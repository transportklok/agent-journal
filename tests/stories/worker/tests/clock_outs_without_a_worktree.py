from journal.engine.states.void import Void
from journal.features.workers.states.working_task import WorkingTask
from journal.features.workers.workers_options import ORCHESTRATOR_MODE, WorkersOptions
from journal.support.agent_role import AgentRole
from tests.stories.builder.story_marks import setting, story
from tests.stories.fixtures.worker.working_worker import WorkingWorker


@story(WorkingWorker, mode=ORCHESTRATOR_MODE, subject=AgentRole.WORKER)
@setting(WorkersOptions.TEST_COMMAND, "false")
def test_a_worker_without_a_worktree_that_names_no_test_is_shown_how_to_say_it_changed_nothing(story):
    """7 Dec: two investigation workers without a worktree were refused 'name the tests for your changes' and declared
    themselves stuck, since they had changed no file; the way out, --tests "none: <why>", was nowhere in the refusal."""
    story.agent_proves(story.agents.subject, 1, "the report names the rules of the parser")
    story.agent_proves(story.agents.subject, 2, "the report names the names of the parser")
    result = story.agent_runs(story.agents.subject, "clock-out 'the tracker is dead, not online' --tests=-q")
    result.expect_command_refused()
    result.expect_command_text('--tests "none: <why>"')
    story.expect_stack(story.agents.subject, Void, WorkingTask)
    result = story.agent_runs(story.agents.subject, "clock-out 'the tracker is dead, not online' --tests 'none: a read-only investigation, no file changed'")
    result.expect_command_passed()
    story.expect_stack(story.agents.subject, Void)
