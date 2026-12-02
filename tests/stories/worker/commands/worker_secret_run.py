from journal.engine.states.void import Void
from journal.features.workers.states.working_task import WorkingTask
from journal.features.workers.workers_options import BUILDER_MODE
from journal.support.agent_role import AgentRole
from tests.stories.builder.story_marks import story
from tests.stories.fixtures.worker.working_worker import WorkingWorker

DATABASE = "secret create Database --kind 'api key' --brief 'Run `mysql` with DATABASE_KEY'"


@story(WorkingWorker, mode=BUILDER_MODE, subject=AgentRole.WORKER)
def test_a_worker_reads_a_secrets_fields_and_a_secret_kept_from_helpers_is_refused_to_its_run_by_the_secret_not_the_verb(story):
    """2 Dec: secret 11 was allowed for helpers, yet the worker's file named no secret verb, so no worker could query production with it."""
    story.agent_runs(story.agents.main, DATABASE)
    secret = story.created_number("secret")
    result = story.agent_runs(story.agents.subject, f"secret show {secret}")
    result.expect_command_text("DATABASE_KEY")
    result = story.agent_runs(story.agents.subject, f"secret run {secret} --env -- mysql")
    result.expect_command_text(f"secret {secret} is the main agent's alone: the user lets helpers have it on the Secrets page")
    story.expect_stack(story.agents.subject, Void, WorkingTask)
