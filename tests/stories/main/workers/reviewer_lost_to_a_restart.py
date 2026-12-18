from journal.engine.clock import Clock
from journal.features.reviewing.jobs.review_backlog import ReviewBacklog
from journal.features.reviewing.reviewing_options import ReviewingOptions
from journal.features.reviewing.seeds.lost_reviewers import LostReviewers
from journal.features.reviewing.support.reviewer_dispatch import ReviewerDispatch
from journal.features.workers.states.orchestrating import Orchestrating
from journal.features.workers.workers_options import ORCHESTRATOR_MODE
from journal.models.reviewer_state import ReviewerState
from journal.repositories.reviewers import Reviewers
from journal.repositories.workers import Workers
from journal.support.actor import Actor
from journal.support.agent_role import AgentRole
from tests.stories.builder.story_marks import setting, story
from tests.stories.fixtures.main.orchestrator_worker_delivered import OrchestratorWorkerDelivered

UNCLAIMED, GONE_PID = 1.0, 999_999_999


def a_reviewer_takes_the_work_and_a_restart_kills_its_process(story) -> int:
    workers = story.app.container.get(Workers)
    worker = workers.find(story.agents.workers.first().number)
    reviewer = story.app.container.get(ReviewerDispatch).added(worker.environment_id)
    workers.save(worker.with_(review_pending=True, review_queued_at=UNCLAIMED), Actor.system())
    story.app.container.get(ReviewBacklog).tick(story.app.container.get(Clock).held_at)
    story.app.runtime().deferred.drain()
    reviewers = story.app.container.get(Reviewers)
    reviewers.save(reviewers.find(reviewer.id).running_as(GONE_PID), Actor.system())
    return reviewer.id


def the_journal_starts_again(story) -> None:
    story.app.container.get(LostReviewers).run()
    story.app.runtime().deferred.drain()


@story(OrchestratorWorkerDelivered, mode=ORCHESTRATOR_MODE, subject=AgentRole.MAIN)
@setting(ReviewingOptions.REVIEWER, True)
def test_a_reviewer_whose_process_is_gone_hands_the_work_back_when_the_journal_starts(story):
    """On the hosted journal a restart killed reviewer 4892 forty seconds into its review of worker 5021, and the work showed "review pending" with no reviewer for good (2 Dec)."""
    reviewer = a_reviewer_takes_the_work_and_a_restart_kills_its_process(story)
    story.expect_row("reviewers", reviewer, {"state": ReviewerState.REVIEWING})
    the_journal_starts_again(story)
    story.observed("the journal starts after the reviewer process was lost", None, None)
    story.expect_row("reviewers", reviewer, {"state": ReviewerState.ENDED})
    story.expect_worker(story.agents.workers.first(), review_pending=False)
    story.expect_stack(story.agents.subject, Orchestrating)
