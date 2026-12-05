from journal.features.calls.calls_options import CallsOptions
from journal.features.plans.states.following_plan import FollowingPlan
from journal.features.questions.states.waiting import Waiting
from journal.features.tasks.states.ready import Ready
from journal.features.workers.workers_options import BUILDER_MODE
from journal.support.agent_role import AgentRole
from journal.support.secret_values import SecretValues
from tests.stories.builder.story_marks import setting, story
from tests.stories.fixtures.main.started_plan import StartedPlan

SECRET = "sk-voice-0f9e8d7c6b5a4f3e2d1c"
REPOSITORY_LINE = "def payroll_total(rows): return sum(rows)"
SECTIONS = ("# Journal briefing", "## Work in hand", "## Plans", "## Waiting on you", "## Blocked tasks", "## Open tasks", "## Finished recently", "## Recent decisions", "## Rules", "## Releases and environments", "## Incidents today")


@story(StartedPlan, mode=BUILDER_MODE, subject=AgentRole.MAIN)
@setting(CallsOptions.RECENT_DAYS, 2)
def test_the_call_briefing_is_built_from_the_journal_record_without_a_secret_or_repository_content(story):
    story.user_types("rule create 'Customer mail goes out in office hours only' --reason 'the user said so'")
    story.agent_asks(story.agents.subject, "Ship the footer today?", "yes", "no")
    decided = story.agent_asks(story.agents.subject, "Which colour for the header?", "blue", "green")
    story.user_answers(decided, "blue")
    story.agent_runs(story.agents.subject, "task create 'Cut release week 49'")
    story.agent_runs(story.agents.subject, f"task block {story.tasks.second} 'waits on the designer'")
    story.agent_runs(story.agents.subject, "task create 'the about page'")
    story.agent_runs(story.agents.subject, f"task complete {story.created_number('task')} --how 'the about page stands'")
    story.agent_runs(story.agents.subject, "check create 'the staging smoke' --command false --every 5 --brief 'staging answers'")
    story.agent_runs(story.agents.subject, f"check run {story.created_number('check')}")
    story.user_sends_message(f"the voice key is {SECRET}, and this is in the code:\n```python\n{REPOSITORY_LINE}\n```")
    story.app.container.get(SecretValues).put("VOICE_KEY", SECRET)
    result = story.user_types("call briefing")
    result.expect_command_lines_in_order(*SECTIONS)
    result.expect_command_text(f"- task {story.tasks.first} ")
    result.expect_command_text(f"- plan {story.plans.first} ")
    result.expect_command_text("Ship the footer today?")
    result.expect_command_text("Which colour for the header? Answer: blue")
    result.expect_command_text("waits on the designer")
    result.expect_command_text("the about page")
    result.expect_command_text("Customer mail goes out in office hours only")
    result.expect_command_text("Cut release week 49")
    result.expect_command_text("the staging smoke failed")
    result.expect_command_text("the voice key is [secret VOICE_KEY], and this is in the code: [code left out]")
    result.expect_command_text_without(SECRET)
    result.expect_command_text_without(REPOSITORY_LINE)
    story.expect_stack(story.agents.subject, Ready, FollowingPlan, Waiting)
