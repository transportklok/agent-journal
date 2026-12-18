from journal.features.sequences.states.following_sequence import FollowingSequence
from journal.features.tasks.states.ready import Ready
from journal.features.workers.workers_options import BUILDER_MODE
from journal.support.agent_role import AgentRole
from tests.stories.builder.story_marks import story
from tests.stories.fixtures.main.draft_plan import DraftPlan


@story(DraftPlan, mode=BUILDER_MODE, subject=AgentRole.MAIN)
def test_a_command_that_names_the_rows_it_made_adds_no_created_line(story):
    plan = story.plans.first
    result = story.agent_runs(story.agents.subject, f"plan add {plan} 'write the notes'")
    result.expect_command_text(f"added to plan {plan}")
    result.expect_command_text_without("created:")
    story.expect_stack(story.agents.subject, Ready, FollowingSequence)
