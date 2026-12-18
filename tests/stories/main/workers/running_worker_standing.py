from journal.features.tasks.states.external_wait import ExternalWait
from journal.features.tasks.states.ready import Ready
from journal.features.workers.workers_options import BUILDER_MODE
from journal.support.agent_role import AgentRole
from tests.stories.builder.story_marks import story
from tests.stories.fixtures.worker.working_worker import WorkingWorker


@story(WorkingWorker, mode=BUILDER_MODE, subject=AgentRole.MAIN)
def test_a_running_worker_is_listed_with_its_tool_uses_never_a_cost_its_run_has_not_recorded_yet(story):
    story.agent_reads(story.agents.workers.first(), "parser.py", count=3)
    result = story.agent_runs(story.agents.subject, "worker list")
    result.expect_command_text("tool uses so far")
    result.expect_command_text_without("$0.00")
    story.expect_stack(story.agents.subject, Ready, ExternalWait)
