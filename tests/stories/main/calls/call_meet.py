from journal.features.calls.calls_options import CallsOptions
from journal.features.calls.support.meet_login import MeetLogin
from journal.features.tasks.states.ready import Ready
from journal.features.workers.workers_options import BUILDER_MODE
from journal.support.agent_role import AgentRole
from journal.support.secret_values import SecretValues
from tests.stories.builder.meet_stand_in import VALID_REFRESH
from tests.stories.builder.story_marks import story
from tests.stories.fixtures.main.working_agent import WorkingAgent


def google_login(story, refresh: str):
    stand_in = story.google_meet_answers()
    story.user_sets(CallsOptions.MEET_API, stand_in.address)
    story.user_sets(CallsOptions.OAUTH_TOKEN_URL, f"{stand_in.address}/token")
    values = story.app.container.get(SecretValues)
    values.put(MeetLogin.CLIENT_ID, "client-id-0f9e8d7c6b5a")
    values.put(MeetLogin.CLIENT_SECRET, "client-secret-4f3e2d1c0b9a")
    values.put(MeetLogin.REFRESH_TOKEN, refresh)
    return stand_in


@story(WorkingAgent, mode=BUILDER_MODE, subject=AgentRole.MAIN)
def test_a_call_request_made_twice_creates_one_meet_and_answers_both_times_with_it(story):
    stand_in = google_login(story, VALID_REFRESH)
    first = story.user_types("call start --request phone-1")
    first.expect_command_text("https://meet.google.com/abc-defg-000")
    again = story.user_types("call start --request phone-1")
    again.expect_command_text("https://meet.google.com/abc-defg-000")
    other = story.user_types("call start --request phone-2")
    other.expect_command_text("https://meet.google.com/abc-defg-001")
    story.expect_meets_created(stand_in, ["abc-defg-000", "abc-defg-001"])
    story.expect_stack(story.agents.subject, Ready)


@story(WorkingAgent, mode=BUILDER_MODE, subject=AgentRole.MAIN)
def test_an_expired_google_login_creates_no_meet_and_says_the_login_expired(story):
    stand_in = google_login(story, "refresh-revoked")
    result = story.user_types("call start --request phone-1")
    result.expect_command_refused()
    result.expect_command_text("the Google login for Meet has expired")
    story.expect_meets_created(stand_in, [])
    story.expect_stack(story.agents.subject, Ready)


@story(WorkingAgent, mode=BUILDER_MODE, subject=AgentRole.MAIN)
def test_the_bot_reports_waiting_in_the_lobby_and_an_expired_login_to_the_call(story):
    google_login(story, VALID_REFRESH)
    story.user_types("call start --request phone-1")
    call = story.created_number("call")
    result = story.user_types(f"call state {call} lobby")
    result.expect_command_text("waiting in the lobby")
    story.expect_message(call, text="Journal Voice call https://meet.google.com/abc-defg-000: the bot is waiting in the lobby for someone to let it in")
    story.user_types(f"call state {call} login_expired")
    story.expect_message(call, text="Journal Voice call https://meet.google.com/abc-defg-000: the bot's Google login has expired, so it cannot join; sign it in again")
    story.expect_stack(story.agents.subject, Ready)
