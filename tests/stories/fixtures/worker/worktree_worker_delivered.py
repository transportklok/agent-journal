from journal.engine.states.void import Void
from journal.features.tasks.states.ready import Ready
from journal.models.worker_state import WorkerState
from tests.stories.fixtures.state_fixture import StateFixture
from tests.stories.fixtures.worker.worktree_worker import WorktreeWorker


class WorktreeWorkerDelivered(StateFixture):
    """The worktree worker committed repair.sh, proved both points and clocked out, and the agent checked both points; the project has a git identity for the merge: story.agents.workers.first()."""

    stack = (Ready,)

    parent = WorktreeWorker

    def steps(self, story) -> None:
        story.project_has_a_git_identity()
        story.worker_commits_a_file_in_its_worktree(story.agents.workers.first(), "repair.sh", "echo repair")
        story.agent_proves(story.agents.workers.first(), 1, "repair.sh:1, the script is committed")
        story.agent_proves(story.agents.workers.first(), 2, "repair.sh:1, the script is committed")
        story.agent_clocks_out(story.agents.workers.first(), "the script is committed")
        story.agent_runs(story.agents.main, f"worker check {self.workers.first} 1")
        story.agent_runs(story.agents.main, f"worker check {self.workers.first} 2")

    def expected(self, story) -> None:
        story.expect_worker(self.workers.first, state=WorkerState.DELIVERED)
        story.expect_stack(story.agents.workers.first(), Void)
