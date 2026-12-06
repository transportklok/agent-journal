from journal.engine.states.void import Void
from journal.features.workers.states.working_task import WorkingTask
from journal.features.workers.workers_options import BUILDER_MODE
from journal.models.worker_state import WorkerState
from journal.support.agent_role import AgentRole
from tests.stories.builder.story_marks import story
from tests.stories.fixtures.worker.worktree_worker import WorktreeWorker
from tests.stories.fixtures.worker.worktree_worker_delivered import WorktreeWorkerDelivered

GIT_STEP = "--cached"
AGENT_ONLY = "only the agent"
WORKER_ROUTE = "cp "


@story(WorktreeWorker, mode=BUILDER_MODE, subject=AgentRole.WORKER)
def test_a_clock_out_over_a_differing_file_lying_untracked_in_the_checkout_names_the_workers_own_route_not_the_agent_nor_git(story):
    """On the hosted journal the clock-out sent the checkout's untracked files to the agent, whose orchestrator mode refused it every command, so nobody could clear them (6 Dec)."""
    story.project_file_holding("notes.md", "a copy someone left in the checkout")
    story.worker_commits_a_file_in_its_worktree(story.agents.subject, "notes.md", "the worker's notes")
    story.agent_proves(story.agents.subject, 1, "notes.md:1, the notes say it")
    story.agent_proves(story.agents.subject, 2, "notes.md:1, the notes say it")
    result = story.agent_runs(story.agents.subject, "clock-out 'the notes are done'")
    result.expect_command_refused()
    result.expect_command_text(WORKER_ROUTE)
    result.expect_command_text_without(AGENT_ONLY)
    result.expect_command_text_without(GIT_STEP)
    story.expect_project_file_is("notes.md", "a copy someone left in the checkout")
    story.expect_stack(story.agents.subject, Void, WorkingTask)


@story(WorktreeWorker, mode=BUILDER_MODE, subject=AgentRole.WORKER)
def test_a_worker_committing_the_checkouts_untracked_files_unchanged_clocks_out_without_the_agent(story):
    """The deadlock of 6 Dec: a worker sent to commit two scripts the agent left untracked in the checkout could not clock out, and the agent could not clear them."""
    story.project_file_holding("repair.sh", "echo repair")
    story.project_has_a_git_identity()
    story.worker_commits_a_file_in_its_worktree(story.agents.subject, "repair.sh", "echo repair")
    story.agent_proves(story.agents.subject, 1, "repair.sh:1, the script is committed")
    story.agent_proves(story.agents.subject, 2, "repair.sh:1, the script is committed")
    result = story.agent_runs(story.agents.subject, "clock-out 'the script is committed'")
    result.expect_command_passed()
    story.expect_project_file_is("repair.sh", "echo repair")
    story.expect_worker(story.agents.workers.first(), state=WorkerState.DELIVERED)
    story.agent_runs(story.agents.main, f"worker check {story.agents.workers.first()} 1")
    story.agent_runs(story.agents.main, f"worker check {story.agents.workers.first()} 2")
    merged = story.agent_runs(story.agents.main, f"worker merge {story.agents.workers.first()}")
    merged.expect_command_passed()
    story.expect_project_file_is("repair.sh", "echo repair")
    story.expect_project_file_tracked("repair.sh")
    story.expect_stack(story.agents.subject, Void)


@story(WorktreeWorkerDelivered, mode=BUILDER_MODE, subject=AgentRole.WORKER)
def test_a_held_copy_set_aside_for_a_merge_that_fails_is_put_back(story):
    story.project_file_holding("repair.sh", "echo repair")
    story.project_index_is_locked()
    merged = story.agent_runs(story.agents.main, f"worker merge {story.agents.workers.first()}")
    merged.expect_command_refused()
    story.expect_project_file_is("repair.sh", "echo repair")
    story.expect_project_file_untracked("repair.sh")
    story.expect_stack(story.agents.subject, Void)


@story(WorktreeWorkerDelivered, mode=BUILDER_MODE, subject=AgentRole.WORKER)
def test_a_differing_copy_left_in_the_checkout_holds_the_merge_and_stays_untouched(story):
    story.project_file_holding("repair.sh", "echo a different repair")
    merged = story.agent_runs(story.agents.main, f"worker merge {story.agents.workers.first()}")
    merged.expect_command_refused()
    story.expect_project_file_is("repair.sh", "echo a different repair")
    story.expect_project_file_untracked("repair.sh")
    story.expect_stack(story.agents.subject, Void)
