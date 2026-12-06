import time
from pathlib import Path

from journal.features.calls.calls_options import CallsOptions
from journal.features.tasks.states.ready import Ready
from journal.features.workers.workers_options import BUILDER_MODE
from journal.support.agent_role import AgentRole
from tests.stories.builder.meet_stand_in import VALID_REFRESH
from tests.stories.builder.story_marks import setting, story
from tests.stories.fixtures.main.working_agent import WorkingAgent


@story(WorkingAgent, mode=BUILDER_MODE, subject=AgentRole.MAIN)
def test_a_call_request_made_twice_creates_one_meet_and_the_next_request_after_it_ended_a_new_one(story):
    stand_in = story.google_meet_answers(VALID_REFRESH)
    first = story.user_types("call start --request phone-1")
    first.expect_command_text("https://meet.google.com/abc-defg-000")
    again = story.user_types("call start --request phone-1")
    again.expect_command_text("https://meet.google.com/abc-defg-000")
    story.user_types(f"call state {story.created_number('call')} ended")
    other = story.user_types("call start --request phone-2")
    other.expect_command_text("https://meet.google.com/abc-defg-001")
    story.expect_meets_created(stand_in, ["abc-defg-000", "abc-defg-001"])
    story.expect_stack(story.agents.subject, Ready)


@story(WorkingAgent, mode=BUILDER_MODE, subject=AgentRole.MAIN)
def test_an_expired_google_login_creates_no_meet_and_says_the_login_expired(story):
    stand_in = story.google_meet_answers("refresh-revoked")
    result = story.user_types("call start --request phone-1")
    result.expect_command_refused()
    result.expect_command_text("the Google login for Meet has expired")
    story.expect_meets_created(stand_in, [])
    story.expect_stack(story.agents.subject, Ready)


@story(WorkingAgent, mode=BUILDER_MODE, subject=AgentRole.MAIN)
def test_the_bot_reports_waiting_in_the_lobby_and_an_expired_login_to_the_call(story):
    story.google_meet_answers(VALID_REFRESH)
    story.user_types("call start --request phone-1")
    call = story.created_number("call")
    result = story.user_types(f"call state {call} lobby")
    result.expect_command_text("waiting in the lobby")
    story.expect_message(call, text="Journal Voice call https://meet.google.com/abc-defg-000: the bot is waiting in the lobby for someone to let it in")
    story.user_types(f"call state {call} login_expired")
    story.expect_message(call, text="Journal Voice call https://meet.google.com/abc-defg-000: the Google login has expired, so the call cannot go ahead; log in again on the Secrets page")
    story.expect_stack(story.agents.subject, Ready)


@story(WorkingAgent, mode=BUILDER_MODE, subject=AgentRole.MAIN)
@setting(CallsOptions.BOT_COMMAND, "sh -c 'echo {call} {meet} $CALL_OPENED_AT > bot-launched.txt'")
def test_a_call_start_launches_the_bot_for_that_call_and_meet_with_the_moment_the_call_opened(story):
    story.google_meet_answers(VALID_REFRESH)
    story.user_types("call start --request phone-1").expect_command_text("https://meet.google.com/abc-defg-000")
    call = story.created_number("call")
    launched = Path(story.project_root()) / "bot-launched.txt"
    deadline = time.monotonic() + 10
    while not launched.exists() or not launched.read_text().strip():
        assert time.monotonic() < deadline, "call start launched no bot"
        time.sleep(0.05)
    number, meet, opened = launched.read_text().split()
    assert (int(number), meet) == (call, "https://meet.google.com/abc-defg-000")
    assert float(opened) > 0
    story.expect_stack(story.agents.subject, Ready)


@story(WorkingAgent, mode=BUILDER_MODE, subject=AgentRole.MAIN)
@setting(CallsOptions.BOT_SIGN_SECONDS, 120)
def test_a_call_whose_bot_never_reported_is_no_longer_going_on_so_the_next_request_gets_a_new_meet(story):
    stand_in = story.google_meet_answers(VALID_REFRESH)
    story.user_types("call start --request phone-1").expect_command_text("https://meet.google.com/abc-defg-000")
    stale = story.created_number("call")
    story.time_travel(seconds=121)
    story.user_types("call start --request phone-2").expect_command_text("https://meet.google.com/abc-defg-001")
    story.expect_message(stale, text="Journal Voice call https://meet.google.com/abc-defg-000: the bot left the call")
    story.expect_meets_created(stand_in, ["abc-defg-000", "abc-defg-001"])
    story.expect_stack(story.agents.subject, Ready)
