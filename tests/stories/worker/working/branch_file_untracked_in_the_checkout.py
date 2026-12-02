from journal.engine.states.void import Void
from journal.features.workers.states.working_task import WorkingTask
from journal.features.workers.workers_options import BUILDER_MODE
from journal.support.agent_role import AgentRole
from tests.stories.builder.story_marks import story
from tests.stories.fixtures.worker.worktree_worker import WorktreeWorker

GIT_STEP = "--cached"


@story(WorktreeWorker, mode=BUILDER_MODE, subject=AgentRole.WORKER)
def test_a_clock_out_over_a_file_lying_untracked_in_the_checkout_sends_the_worker_to_say_it_is_stuck_not_to_run_git(story):
    """On the hosted journal three workers on task 5875 were told to untrack two files with git, which they may not run, and stayed stuck (2 Dec)."""
    story.project_file_holding("notes.md", "a copy someone left in the checkout")
    story.worker_commits_a_file_in_its_worktree(story.agents.subject, "notes.md", "the worker's notes")
    story.agent_proves(story.agents.subject, 1, "notes.md:1, the notes say it")
    story.agent_proves(story.agents.subject, 2, "notes.md:1, the notes say it")
    result = story.agent_runs(story.agents.subject, "clock-out 'the notes are done'")
    result.expect_command_refused()
    result.expect_command_text("journal stuck")
    result.expect_command_text_without(GIT_STEP)
    story.expect_stack(story.agents.subject, Void, WorkingTask)
