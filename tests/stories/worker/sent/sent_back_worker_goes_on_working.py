from journal.engine.states.void import Void
from journal.features.workers.states.working_task import WorkingTask
from journal.features.workers.workers_options import BUILDER_MODE
from journal.models.task_state import TaskState
from journal.models.worker_state import WorkerState
from journal.support.agent_role import AgentRole
from tests.stories.builder.story_marks import story
from tests.stories.fixtures.worker.worker_run_ended import WorkerRunEnded


@story(WorkerRunEnded, mode=BUILDER_MODE, subject=AgentRole.WORKER)
def test_a_worker_sent_back_after_its_clock_out_runs_a_shell_command_at_once(story):
    result = story.agent_runs(story.agents.main, f"worker check {story.agents.subject} 1 --short 'name the test'")
    result.expect_command_passed()
    story.agent_resumes_the_session(story.agents.subject)
    result = story.agent_runs_in_the_shell(story.agents.subject, "docker ps")
    result.expect_allowed()
    # task 12508 (#220): a worker sent back on the task its clock-in started is shown as clocked in once its session starts
    story.expect_worker(story.agents.workers.first(), state=WorkerState.READY)
    story.expect_task(story.tasks.briefed, state=TaskState.STARTED)
    story.expect_stack(story.agents.subject, Void, WorkingTask)


@story(WorkerRunEnded, mode=BUILDER_MODE, subject=AgentRole.WORKER)
def test_a_worker_sent_a_job_on_the_task_it_started_runs_a_shell_command_at_once(story):
    result = story.agent_runs(story.agents.main, f"worker send {story.agents.subject} 'add a test for the empty grammar'")
    result.expect_command_passed()
    story.agent_resumes_the_session(story.agents.subject)
    result = story.agent_runs_in_the_shell(story.agents.subject, "docker ps")
    result.expect_allowed()
    story.expect_stack(story.agents.subject, Void, WorkingTask)

