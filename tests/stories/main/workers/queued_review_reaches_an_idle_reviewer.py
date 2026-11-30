from journal.engine.clock import Clock
from journal.features.reviewing.jobs.review_backlog import ReviewBacklog
from journal.features.reviewing.reviewing_options import ReviewingOptions
from journal.features.reviewing.support.reviewer_dispatch import ReviewerDispatch
from journal.features.workers.states.orchestrating import Orchestrating
from journal.features.workers.workers_options import ORCHESTRATOR_MODE
from journal.models.reviewer_state import ReviewerState
from journal.repositories.workers import Workers
from journal.support.actor import Actor
from journal.support.agent_role import AgentRole
from tests.stories.builder.story_marks import setting, story
from tests.stories.fixtures.main.orchestrator_worker_delivered import OrchestratorWorkerDelivered

UNCLAIMED, CLAIMED = 1.0, 0.0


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
