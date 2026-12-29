from journal.engine.states.ended import Ended
from journal.engine.states.void import Void
from journal.features.reviewing.reviewing_nudges import ReviewingNudges
from journal.features.reviewing.states.reviewing import Reviewing
from journal.features.workers.workers_nudges import WorkersNudges
from journal.features.workers.workers_options import ORCHESTRATOR_MODE
from journal.models.reviewer_state import ReviewerState
from journal.models.task_state import TaskState
from journal.models.worker_state import WorkerState
from journal.support.agent_role import AgentRole
from tests.stories.builder.story_marks import story
from tests.stories.fixtures.reviewer.reviewer_on_two_tasks import ReviewerOnTwoTasks
from tests.stories.fixtures.reviewer.reviewer_at_work import ReviewerAtWork


@story(ReviewerAtWork, mode=ORCHESTRATOR_MODE, subject=AgentRole.REVIEWER)
def test_a_report_that_passes_every_point_signs_the_work_off_and_ends_the_reviewer(story):
    result = story.agent_runs(story.agents.subject, "review record '1 passed. 2 passed.'")
    result.expect_command_passed()
    result.expect_agent_told(story.agents.main, WorkersNudges.IDLE_WORKER)
    result.expect_agent_not_told(story.agents.main, ReviewingNudges.REVIEW_PASSED_UNMERGED)
    story.expect_stack(story.agents.subject, Void, Reviewing, Ended)


@story(ReviewerAtWork, mode=ORCHESTRATOR_MODE, subject=AgentRole.REVIEWER)
def test_a_report_that_leaves_a_point_undecided_goes_to_the_agent_to_decide_though_the_worker_run_ends_meanwhile(story):
    """21 Dec: workers 10838 and 10941 stayed in review after an undecided report, since their run's end wrote back the row it read before the review ended, and the orchestrator never saw them waiting."""
    result = story.worker_run_ends_on_the_row_it_read_before(story.agents.workers.first(), lambda: story.agent_runs(story.agents.subject, "review record '1 passed. 2 undecided: the grammar file is missing.'"))
    result.expect_command_passed()
    result.expect_agent_told(story.agents.main, ReviewingNudges.REVIEW_UNDECIDED)
    story.expect_worker(story.agents.workers.first(), state=WorkerState.DELIVERED, review_pending=False)
    story.expect_stack(story.agents.subject, Void, Reviewing, Ended)


@story(ReviewerAtWork, mode=ORCHESTRATOR_MODE, subject=AgentRole.REVIEWER)
def test_only_the_reviewer_records_a_review(story):
    result = story.agent_runs(story.agents.main, "review record '1 passed. 2 passed.'")
    result.expect_command_refused()
    story.expect_stack(story.agents.subject, Void, Reviewing)


@story(ReviewerAtWork, mode=ORCHESTRATOR_MODE, subject=AgentRole.REVIEWER)
def test_a_report_with_a_short_point_sends_that_point_back_to_the_worker(story):
    story.worker_run_ends_with_its_session(story.agents.workers.first(), "the parser is done")
    result = story.agent_runs(story.agents.subject, "review record '1 passed. 2 short: the names of the rules are missing.'")
    result.expect_command_passed()
    story.expect_worker(story.agents.workers.first(), state=WorkerState.DISPATCHED)
    story.expect_stack(story.agents.subject, Void, Reviewing, Ended)


@story(ReviewerOnTwoTasks, mode=ORCHESTRATOR_MODE, subject=AgentRole.REVIEWER)
def test_a_report_on_a_worker_with_proofs_on_two_tasks_judges_the_task_it_reviews(story):
    """On the hosted journal a reviewer's report on worker 4865, which held proofs on two tasks, was refused with "name the task", and the work stayed in review for good (1 Dec)."""
    story.worker_run_ends_with_its_session(story.agents.workers.first(), "the docs are done")
    result = story.agent_runs(story.agents.subject, "review record '1 short: name the test.'")
    result.expect_command_passed()
    story.expect_worker(story.agents.workers.first(), state=WorkerState.DISPATCHED)
    story.expect_task(story.tasks.queued, state=TaskState.OPEN)
    story.expect_stack(story.agents.subject, Void, Reviewing, Ended)


@story(ReviewerAtWork, mode=ORCHESTRATOR_MODE, subject=AgentRole.REVIEWER)
def test_a_report_on_a_worker_that_lost_its_task_meanwhile_ends_the_reviewer_unposted(story):
    """26 Dec: worker 12300 lost its task while reviewer 11946 judged it; each report was posted, then refused with "no tasks row 0", and the reviewer posted it 120 times in 15 minutes."""
    story.worker_loses_its_task(story.agents.workers.first())
    result = story.agent_runs(story.agents.subject, "review record '1 short: the verdict is due at 14:00Z.'")
    result.expect_command_passed()
    story.expect_row("reviewers", story.agents.subject.number, {"state": ReviewerState.REVIEWED})
    story.expect_no_message_containing("reports: worker")
    story.expect_stack(story.agents.subject, Void, Reviewing, Ended)


@story(ReviewerAtWork, mode=ORCHESTRATOR_MODE, subject=AgentRole.REVIEWER)
def test_a_report_on_work_whose_review_was_settled_meanwhile_ends_the_reviewer_unposted(story):
    """26 Dec: worker 12356's review was settled while reviewer 12347 judged it; each report was posted, then refused with "worker 12356 has no work in review", 22 times in two minutes."""
    story.worker_review_settles_meanwhile(story.agents.workers.first())
    result = story.agent_runs(story.agents.subject, "review record '1 undecided: the worker cannot run git.'")
    result.expect_command_passed()
    story.expect_no_message_containing("reports: worker")
    story.expect_stack(story.agents.subject, Void, Reviewing, Ended)
