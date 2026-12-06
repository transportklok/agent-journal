import json

import pytest

from journal.features.calls.support.meet_login import MeetLogin
from journal.support.rejection import Rejection


def login(stored: dict[str, str]) -> MeetLogin:
    return MeetLogin(type("Values", (), {"values": lambda self: stored})(), None)


def test_the_refresh_token_is_read_from_the_stored_token_response():
    response = json.dumps({"access_token": "a", "refresh_token": "r-1", "scope": "meetings.space.created"})
    assert login({}).refresh_token(response) == "r-1"


def test_a_token_response_without_a_refresh_token_is_rejected_by_name():
    with pytest.raises(Rejection, match="MEET_OAUTH_TOKEN_RESPONSE_KEY"):
        login({}).refresh_token(json.dumps({"access_token": "a"}))
    with pytest.raises(Rejection, match="MEET_OAUTH_TOKEN_RESPONSE_KEY"):
        login({}).refresh_token("not json")


def test_missing_secrets_are_named():
    with pytest.raises(Rejection, match="MEET_OAUTH_CLIENT_ID_KEY"):
        login({"MEET_OAUTH_CLIENT_SECRET_KEY": "s", "MEET_OAUTH_TOKEN_RESPONSE_KEY": "{}"}).access_token()
