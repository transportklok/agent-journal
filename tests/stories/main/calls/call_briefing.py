from journal.features.calls.calls_options import CallsOptions
from journal.features.plans.states.following_plan import FollowingPlan
from journal.features.tasks.states.ready import Ready
from journal.features.workers.workers_options import BUILDER_MODE
from journal.support.agent_role import AgentRole
from journal.support.secret_values import SecretValues
from tests.stories.builder.story_marks import setting, story
from tests.stories.fixtures.main.started_plan import StartedPlan

SECRET = "sk-voice-0f9e8d7c6b5a4f3e2d1c"
REPOSITORY_LINE = "def payroll_total(rows): return sum(rows)"


@story(StartedPlan, mode=BUILDER_MODE, subject=AgentRole.MAIN)
@setting(CallsOptions.BRIEFING_MESSAGES, 2)
def test_the_call_briefing_names_the_work_and_the_last_chat_messages_without_a_secret_or_repository_content(story):
    story.user_sends_message("the oldest message, beyond the setting")
    story.user_sends_message(f"the voice key is {SECRET}")
    story.user_sends_message(f"this line is in the code:\n```python\n{REPOSITORY_LINE}\n```")
    story.app.container.get(SecretValues).put("VOICE_KEY", SECRET)
    result = story.user_types("call briefing")
    result.expect_command_lines_in_order("# Journal briefing", "## Plans", "## Tasks", "## Projects", "## Codebases", "## Agents", "## Recent changes", "## Chat")
    result.expect_command_text(f"- plan {story.plans.first} ")
    result.expect_command_text(f"- task {story.tasks.first} ")
    result.expect_command_text(f"- task {story.tasks.second} ")
    result.expect_command_text("the voice key is [secret VOICE_KEY]")
    result.expect_command_text("this line is in the code: [code left out]")
    result.expect_command_text_without("the oldest message")
    result.expect_command_text_without(SECRET)
    result.expect_command_text_without(REPOSITORY_LINE)
    story.expect_stack(story.agents.subject, Ready, FollowingPlan)
