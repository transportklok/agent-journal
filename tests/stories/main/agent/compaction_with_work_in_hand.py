from journal.features.briefing.states.reading_overview import ReadingOverview
from journal.features.plans.states.following_plan import FollowingPlan
from journal.features.tasks.states.external_wait import ExternalWait
from journal.features.tasks.states.ready import Ready
from journal.features.tasks.states.working import Working
from journal.models.plan_state import PlanState
from journal.models.task_state import TaskState
from journal.features.workers.workers_options import BUILDER_MODE
from journal.support.agent_role import AgentRole
from tests.stories.builder.story_marks import story
from tests.stories.fixtures.main.build_wait import BuildWait
from tests.stories.fixtures.main.compacted_task import CompactedTask
from tests.stories.fixtures.main.started_plan import StartedPlan


@story(StartedPlan, mode=BUILDER_MODE, subject=AgentRole.MAIN)
def test_a_followed_plan_survives_a_compaction(story):
    story.context_is_compacted()
    story.expect_stack(story.agents.subject, Ready, FollowingPlan, ReadingOverview)
    story.agent_looks_at_the_overview(story.agents.subject)
    result = story.agent_writes(story.agents.subject, "footer.py")
    result.expect_allowed()
    story.expect_plan(story.plans.first, state=PlanState.STARTED)
    story.expect_task(story.tasks.first, state=TaskState.STARTED)
    story.expect_stack(story.agents.subject, Ready, FollowingPlan)


@story(CompactedTask, mode=BUILDER_MODE, subject=AgentRole.MAIN)
def test_a_second_compaction_before_the_overview_asks_for_it_once(story):
    story.context_is_compacted()
    story.expect_stack(story.agents.subject, Ready, Working, ReadingOverview)
    story.agent_looks_at_the_overview(story.agents.subject)
    story.expect_task(story.tasks.started, state=TaskState.STARTED)
    story.expect_stack(story.agents.subject, Ready, Working)


@story(BuildWait, mode=BUILDER_MODE, subject=AgentRole.MAIN)
def test_a_waiting_agent_that_is_compacted_goes_back_to_its_wait_after_the_overview(story):
    story.context_is_compacted()
    story.agent_looks_at_the_overview(story.agents.subject)
    result = story.agent_stops(story.agents.subject)
    result.expect_allowed()
    story.expect_task(story.tasks.started, state=TaskState.STARTED)
    story.expect_stack(story.agents.subject, Ready, Working, ExternalWait)
