from journal.engine.clock import Clock
from journal.features.reviewing.jobs.review_backlog import ReviewBacklog
from journal.features.reviewing.reviewing_options import ReviewingOptions
from journal.features.reviewing.support.reviewer_dispatch import ReviewerDispatch
from journal.features.workers.states.orchestrating import Orchestrating
from journal.features.workers.workers_options import ORCHESTRATOR_MODE, WorkersOptions
from journal.models.reviewer_state import ReviewerState
from journal.models.support.ref import Ref
from journal.models.worker_state import WorkerState
from journal.repositories.scope import Scope
from journal.repositories.tasks import Tasks
from journal.repositories.workers import Workers
from journal.support.actor import Actor
from journal.support.agent_role import AgentRole
from tests.stories.builder.story_marks import setting, story
from tests.stories.fixtures.main.orchestrator_two_workers import OrchestratorTwoWorkers
from tests.stories.fixtures.main.orchestrator_worker_delivered import OrchestratorWorkerDelivered

UNCLAIMED, CLAIMED = 1.0, 0.0
FIRST_QUEUED, SECOND_QUEUED = 1.0, 2.0


def a_reviewer_waits_idle_while_the_work_waits_in_the_queue(story) -> int:
    workers = story.app.container.get(Workers)
    worker = workers.find(story.agents.workers.first().number)
    reviewer = story.app.container.get(ReviewerDispatch).added(worker.environment_id)
    workers.save(worker.with_(review_pending=True, review_queued_at=UNCLAIMED), Actor.system())
    return reviewer.id


def the_journal_ticks(story) -> None:
    story.app.container.get(ReviewBacklog).tick(story.app.container.get(Clock).held_at)
    story.app.runtime().deferred.drain()


@story(OrchestratorWorkerDelivered, mode=ORCHESTRATOR_MODE, subject=AgentRole.MAIN)
@setting(ReviewingOptions.REVIEWER, True)
def test_work_queued_for_review_goes_to_an_idle_reviewer_at_the_next_tick(story):
    """On the hosted journal three reviews waited in the queue for eight minutes while three reviewers sat idle (30 Nov)."""
    reviewer = a_reviewer_waits_idle_while_the_work_waits_in_the_queue(story)
    story.agent_runs(story.agents.main, "reviewer list")
    the_journal_ticks(story)
    story.expect_worker(story.agents.workers.first(), review_pending=True, review_queued_at=CLAIMED)
    story.expect_row("reviewers", reviewer, {"state": ReviewerState.REVIEWING})
    story.expect_stack(story.agents.subject, Orchestrating)


def the_first_workers_task_is_taken_from_it_while_both_reviews_wait(story) -> None:
    story.agent_proves(story.agents.workers.second(), 1, "printer.py:8, test_prints passes")
    workers, tasks = story.app.container.get(Workers), story.app.container.get(Tasks)
    first, second = (workers.find(agent.number) for agent in (story.agents.workers.first(), story.agents.workers.second()))
    for worker, queued_at in ((first, FIRST_QUEUED), (second, SECOND_QUEUED)):
        workers.save(worker.with_(state=WorkerState.DELIVERED, review_pending=True, review_queued_at=queued_at), Actor.system())
    with story.app.container.get(Scope).environment(first.environment_id):
        tasks.release(Ref.build(first), Actor.system())


@story(OrchestratorTwoWorkers, mode=ORCHESTRATOR_MODE, subject=AgentRole.MAIN)
@setting(ReviewingOptions.REVIEWER, True)
@setting(WorkersOptions.AUTO_DISPATCH, True)
def test_a_waiting_review_whose_worker_holds_no_task_goes_back_to_the_agent_and_the_idle_reviewer_takes_the_next(story):
    """9 Dec: a review at the head of the queue whose worker held no task failed every hand-out with an IndexError, and seven
    reviews waited beside seven idle reviewers."""
    story.agent_runs(story.agents.main, "reviewer list")
    the_first_workers_task_is_taken_from_it_while_both_reviews_wait(story)
    reviewer = story.app.container.get(ReviewerDispatch).added(story.app.container.get(Workers).find(story.agents.workers.first().number).environment_id).id
    the_journal_ticks(story)
    story.expect_worker(story.agents.workers.first(), review_pending=False, review_queued_at=CLAIMED)
    story.expect_worker(story.agents.workers.second(), review_pending=True, review_queued_at=CLAIMED)
    story.expect_row("reviewers", reviewer, {"state": ReviewerState.REVIEWING})
    story.expect_stack(story.agents.subject, Orchestrating)


@story(OrchestratorTwoWorkers, mode=ORCHESTRATOR_MODE, subject=AgentRole.MAIN)
@setting(ReviewingOptions.REVIEWER, True)
@setting(WorkersOptions.AUTO_DISPATCH, True)
def test_reviewer_add_with_a_taskless_review_at_the_head_of_the_queue_answers_cleanly_and_the_reviewer_takes_the_next(story):
    the_first_workers_task_is_taken_from_it_while_both_reviews_wait(story)
    result = story.agent_runs(story.agents.main, "reviewer add")
    result.expect_command_passed()
    result.expect_command_text("reviewers: 1, reviews waiting: 0")
    story.expect_worker(story.agents.workers.first(), review_pending=False, review_queued_at=CLAIMED)
    story.expect_worker(story.agents.workers.second(), review_pending=True, review_queued_at=CLAIMED)
    story.expect_stack(story.agents.subject, Orchestrating)
