from journal.features.reviewing.reviewing_nudges import ReviewingNudges
from journal.features.workers.states.orchestrating import Orchestrating
from journal.features.workers.workers_options import ORCHESTRATOR_MODE, WorkersOptions
from journal.models.worker_state import WorkerState
from journal.support.agent_role import AgentRole
from tests.stories.builder.story_marks import setting, story
from tests.stories.fixtures.reviewer.resting_orchestrator_in_review import RestingOrchestratorInReview

HELD = "tree judge: the suite fails on the merged tree"
PASSED = "review record '1 passed. 2 passed.'"
NEWS_SECONDS = 300


@story(RestingOrchestratorInReview, mode=ORCHESTRATOR_MODE, subject=AgentRole.MAIN)
def test_a_resting_orchestrator_is_typed_a_passed_review_whose_merge_was_held(story):
    """27-29 Dec: on the hosted journal, workers whose review passed but whose merge the journal could not make waited 15-40 minutes on an orchestrator that had ended its turn: only its next stop or the ten-minute tick named them."""
    result = story.worker_merges_held_while(HELD, lambda: story.agent_runs(story.agents.reviewers.first(), PASSED))
    result.expect_command_passed()
    result.expect_agent_told(story.agents.subject, ReviewingNudges.REVIEW_PASSED_UNMERGED)
    story.expect_worker(story.agents.workers.first(), state=WorkerState.DELIVERED, review_pending=False)
    story.expect_stack(story.agents.subject, Orchestrating)


@story(RestingOrchestratorInReview, mode=ORCHESTRATOR_MODE, subject=AgentRole.MAIN)
@setting(WorkersOptions.DIGEST_SECONDS, NEWS_SECONDS)
def test_with_the_news_on_a_passed_review_whose_merge_was_held_waits_for_the_news_line(story):
    result = story.worker_merges_held_while(HELD, lambda: story.agent_runs(story.agents.reviewers.first(), PASSED))
    result.expect_agent_not_told(story.agents.subject, ReviewingNudges.REVIEW_PASSED_UNMERGED)
    story.expect_stack(story.agents.subject, Orchestrating)
