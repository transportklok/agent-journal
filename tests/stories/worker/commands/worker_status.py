from journal.engine.states.void import Void
from journal.features.tasks.states.external_wait import ExternalWait
from journal.features.tasks.states.ready import Ready
from journal.features.workers.states.working_task import WorkingTask
from journal.features.workers.workers_nudges import WorkersNudges
from journal.features.workers.workers_options import BUILDER_MODE
from journal.models.worker_state import WorkerState
from journal.support.agent_role import AgentRole
from tests.stories.builder.story_marks import story
from tests.stories.fixtures.worker.working_worker import WorkingWorker

STATUS = "13375 is merged, both trackers are online; the firmware waits on a power cycle"


@story(WorkingWorker, mode=BUILDER_MODE, subject=AgentRole.WORKER)
def test_a_worker_sends_its_dispatcher_a_status_whole_even_when_it_starts_with_a_worker_number(story):
    result = story.agent_runs(story.agents.subject, f"worker status '{STATUS}'")
    result.expect_command_passed()
    result.expect_command_text("go on with your task")
    status = story.created_number("message")
    assert story.api_row("messages", status)["text"].endswith(f": {STATUS}")
    result.expect_agent_told(story.agents.main, WorkersNudges.WORKER_STATUS, n=story.agents.workers.first(), message=status)
    story.expect_worker(story.agents.workers.first(), state=WorkerState.READY)
    story.expect_stack(story.agents.main, Ready, ExternalWait)
    story.expect_stack(story.agents.subject, Void, WorkingTask)



@story(WorkingWorker, mode=BUILDER_MODE, subject=AgentRole.WORKER)
def test_a_worker_that_reports_by_clocking_out_is_refused_a_report_and_shown_the_status_verb(story):
    story.worker_holds_its_clock_out_token(story.agents.subject)
    result = story.agent_runs(story.agents.subject, f"worker report {story.agents.workers.first()} '{STATUS}'")
    result.expect_command_refused()
    result.expect_command_text("journal worker status")
    story.expect_worker(story.agents.workers.first(), state=WorkerState.READY)
    story.expect_stack(story.agents.subject, Void, WorkingTask)


@story(WorkingWorker, mode=BUILDER_MODE, subject=AgentRole.WORKER)
def test_a_status_that_is_only_a_worker_number_is_refused_and_not_sent(story):
    result = story.agent_runs(story.agents.subject, "worker status 13375")
    result.expect_command_refused()
    result.expect_command_text("worker 13375")
    result.expect_command_text("journal worker peers")
    story.expect_stack(story.agents.subject, Void, WorkingTask)



@story(WorkingWorker, mode=BUILDER_MODE, subject=AgentRole.WORKER)
def test_a_worker_that_reports_by_clocking_out_is_refused_a_report_and_shown_the_status_verb(story):
    story.worker_holds_its_clock_out_token(story.agents.subject)
    result = story.agent_runs(story.agents.subject, f"worker report {story.agents.workers.first()} '{STATUS}'")
    result.expect_command_refused()
    result.expect_command_text("journal worker status")
    story.expect_worker(story.agents.workers.first(), state=WorkerState.READY)
    story.expect_stack(story.agents.subject, Void, WorkingTask)


@story(WorkingWorker, mode=BUILDER_MODE, subject=AgentRole.WORKER)
def test_a_status_that_is_only_a_worker_number_is_refused_and_not_sent(story):
    result = story.agent_runs(story.agents.subject, "worker status 13375")
    result.expect_command_refused()
    result.expect_command_text("worker 13375")
    result.expect_command_text("journal worker peers")
    story.expect_stack(story.agents.subject, Void, WorkingTask)
