from journal.engine.states.void import Void
from journal.features.workers.states.working_task import WorkingTask
from journal.features.workers.workers_nudges import WorkersNudges
from journal.features.workers.workers_options import BUILDER_MODE
from journal.support.agent_role import AgentRole
from tests.stories.builder.story_marks import story
from tests.stories.fixtures.worker.working_worker import WorkingWorker
from tests.stories.fixtures.worker.worktree_worker import WorktreeWorker


@story(WorkingWorker, mode=BUILDER_MODE, subject=AgentRole.WORKER)
def test_a_worker_without_a_worktree_is_refused_a_write_in_the_main_checkout(story):
    path = str(story.app.config.root / "src" / "parser.py")
    result = story.agent_writes(story.agents.subject, path)
    result.expect_refused(story.agents.subject, WorkersNudges.MAIN_CHECKOUT_WRITE, path=path)
    story.expect_stack(story.agents.subject, Void, WorkingTask)


@story(WorkingWorker, mode=BUILDER_MODE, subject=AgentRole.WORKER)
def test_a_worker_without_a_worktree_may_still_write_in_the_journals_own_folder(story):
    result = story.agent_writes(story.agents.subject, str(story.app.config.home / "files" / "report.md"))
    result.expect_agent_not_told(story.agents.subject, WorkersNudges.MAIN_CHECKOUT_WRITE)
    story.expect_stack(story.agents.subject, Void, WorkingTask)


@story(WorktreeWorker, mode=BUILDER_MODE, subject=AgentRole.WORKER)
def test_a_worker_with_a_worktree_is_not_stopped_by_the_main_checkout_guard(story):
    result = story.agent_writes(story.agents.subject, str(story.app.config.root / "src" / "parser.py"))
    result.expect_agent_not_told(story.agents.subject, WorkersNudges.MAIN_CHECKOUT_WRITE)
    story.expect_stack(story.agents.subject, Void, WorkingTask)
