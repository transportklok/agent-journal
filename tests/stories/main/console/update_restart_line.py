from journal.features.tasks.states.ready import Ready
from journal.features.updates.commands.update_command import SUPERVISED_RESTART
from journal.features.updates.support.hosted_follow import BUILD_JOB, FOLLOW_SCRIPT
from journal.features.workers.workers_options import BUILDER_MODE
from journal.support.agent_role import AgentRole
from tests.stories.builder.story_marks import story
from tests.stories.fixtures.main.working_agent import WorkingAgent


@story(WorkingAgent, mode=BUILDER_MODE, subject=AgentRole.MAIN)
def test_an_update_on_a_hosted_journal_says_the_follow_route_restarts_it_and_when(story):
    story.a_newer_journal_release_is_out()
    story.the_journal_is_hosted_in_a_container()
    result = story.user_types("update apply")
    result.expect_command_text("no supervisor restarts it")
    result.expect_command_text(f"until {FOLLOW_SCRIPT.name} restarts the container")
    result.expect_command_text(f"the {BUILD_JOB} CronJob builds every")
    result.expect_command_text("at the first moment no worker is at work, at the latest")
    result.expect_command_text_without(SUPERVISED_RESTART)
    story.expect_stack(story.agents.subject, Ready)


@story(WorkingAgent, mode=BUILDER_MODE, subject=AgentRole.MAIN)
def test_an_update_on_a_journal_a_supervisor_runs_says_it_restarts_within_minutes(story):
    story.a_newer_journal_release_is_out()
    story.the_journal_runs_outside_a_container()
    result = story.user_types("update apply")
    result.expect_command_text(SUPERVISED_RESTART)
    result.expect_command_text_without(FOLLOW_SCRIPT.name)
    story.expect_stack(story.agents.subject, Ready)
