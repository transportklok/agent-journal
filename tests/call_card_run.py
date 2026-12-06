from journal.features.calls.support.call_card import CallCard
from journal.features.calls.support.call_state import CallState
from journal.features.calls.support.meet_space import MeetSpace
from journal.models.message import Message


def card() -> Message:
    return CallCard.requested("r-1")


def space() -> MeetSpace:
    return MeetSpace("spaces/a", "https://meet.google.com/abc-defg-hij")


def test_a_created_call_with_a_bot_says_the_bot_is_on_its_way():
    assert "bot is on its way" in CallCard.created(card(), space(), True).text


def test_a_created_call_without_a_configured_bot_says_none_is_configured():
    ready = CallCard.created(card(), space(), False)
    assert "no bot is configured" in ready.text and "on its way" not in ready.text
    assert CallCard.state(ready) == CallState.READY
