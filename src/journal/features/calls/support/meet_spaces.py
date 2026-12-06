import json
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from journal.features.calls.calls_options import CallsOptions
from journal.features.calls.support.meet_login import TIMEOUT_SECONDS, MeetLogin
from journal.features.calls.support.meet_space import MeetSpace
from journal.repositories.setting_rows import SettingRows
from journal.support.rejection import Rejection


class MeetSpaces:
    """The Meet REST API's spaces, created as admin@ (spaces.create)."""

    def __init__(self, login: MeetLogin, settings: SettingRows) -> None:
        self.login, self.settings = login, settings

    def created(self) -> MeetSpace:
        request = Request(f"{self.settings.option(CallsOptions.MEET_API)}/v2/spaces", b"{}", {"Authorization": f"Bearer {self.login.access_token()}", "Content-Type": "application/json"})
        try:
            with urlopen(request, timeout=TIMEOUT_SECONDS) as answer:
                space = json.load(answer)
        except HTTPError as error:
            raise Rejection(f"Google's Meet API refused to create a Meet: {error.code} {error.read()[:300].decode(errors='replace')}") from error
        return MeetSpace(space["name"], space["meetingUri"])
