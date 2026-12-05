from journal.features.calls.support.call_state import CallState
from journal.features.tasks.states.ready import Ready
from journal.features.workers.workers_options import BUILDER_MODE
from journal.http.controllers.calls import BUSY_NOTE, SECRETS_PAGE
from journal.support.agent_role import AgentRole
from tests.stories.builder.meet_stand_in import VALID_REFRESH
from tests.stories.builder.story_marks import story
from tests.stories.fixtures.main.working_agent import WorkingAgent

MEET = "https://meet.google.com/abc-defg-000"


@story(WorkingAgent, mode=BUILDER_MODE, subject=AgentRole.MAIN)
def test_a_double_click_on_the_call_button_starts_one_call_with_one_meet_and_a_link_to_its_waiting_tab(story):
    stand_in = story.google_meet_answers(VALID_REFRESH)
    first = story.user_clicks_the_call_button("click-1")
    first.expect_viewer_shows("meeting_uri", MEET)
    call = story.viewer_answer["call"]
    second = story.user_clicks_the_call_button("click-2")
    second.expect_viewer_shows("call", call)
    second.expect_viewer_shows("waiting", f"#/call/{call}")
    story.expect_meets_created(stand_in, ["abc-defg-000"])
    story.expect_stack(story.agents.subject, Ready)


@story(WorkingAgent, mode=BUILDER_MODE, subject=AgentRole.MAIN)
def test_the_waiting_tab_reads_the_call_as_live_once_the_bot_hears_and_speaks(story):
    story.google_meet_answers(VALID_REFRESH)
    story.user_clicks_the_call_button("click-1")
    call = story.viewer_answer["call"]
    waiting = story.user_opens(f"/journal/calls/{call}")
    waiting.expect_viewer_shows("state", CallState.READY)
    story.user_types(f"call state {call} live")
    live = story.user_opens(f"/journal/calls/{call}")
    live.expect_viewer_shows("state", CallState.LIVE)
    live.expect_viewer_shows("meeting_uri", MEET)
    story.expect_stack(story.agents.subject, Ready)


@story(WorkingAgent, mode=BUILDER_MODE, subject=AgentRole.MAIN)
def test_a_call_while_the_main_agent_is_busy_says_so_plainly(story):
    story.google_meet_answers(VALID_REFRESH)
    story.agent_is_prompted(story.agents.subject, "refactor the footer")
    result = story.user_clicks_the_call_button("click-1")
    result.expect_viewer_shows("busy", BUSY_NOTE)
    result.expect_viewer_shows("meeting_uri", MEET)
    story.agent_stops(story.agents.subject)
    story.expect_stack(story.agents.subject, Ready)


@story(WorkingAgent, mode=BUILDER_MODE, subject=AgentRole.MAIN)
def test_a_call_with_an_expired_google_login_asks_for_the_login_on_the_secrets_page(story):
    stand_in = story.google_meet_answers("refresh-revoked")
    result = story.user_clicks_the_call_button("click-1")
    result.expect_viewer_shows("state", CallState.LOGIN_EXPIRED)
    result.expect_viewer_shows("login", SECRETS_PAGE)
    result.expect_viewer_text("log in again")
    story.expect_meets_created(stand_in, [])
    story.expect_stack(story.agents.subject, Ready)
