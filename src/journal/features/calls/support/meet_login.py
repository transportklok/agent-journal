import json
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from journal.features.calls.calls_options import CallsOptions
from journal.features.calls.support.meet_login_expired import MeetLoginExpired
from journal.repositories.setting_rows import SettingRows
from journal.support.rejection import Rejection
from journal.support.secret_values import SecretValues

TIMEOUT_SECONDS = 20


class MeetLogin:
    """admin@'s OAuth login for the Meet API, kept as three secrets: an access token traded for its refresh token each time it is needed."""

    CLIENT_ID = "MEET_OAUTH_CLIENT_ID"
    CLIENT_SECRET = "MEET_OAUTH_CLIENT_SECRET"
    REFRESH_TOKEN = "MEET_OAUTH_REFRESH_TOKEN"

    def __init__(self, values: SecretValues, settings: SettingRows) -> None:
        self.values, self.settings = values, settings

    def access_token(self) -> str:
        stored = self.values.values()
        missing = [name for name in (self.CLIENT_ID, self.CLIENT_SECRET, self.REFRESH_TOKEN) if not stored.get(name)]
        if missing:
            raise Rejection(f"no Google login for Meet yet: store the secrets {', '.join(missing)} (admin@, scope meetings.space.created)")
        form = urlencode({"client_id": stored[self.CLIENT_ID], "client_secret": stored[self.CLIENT_SECRET], "refresh_token": stored[self.REFRESH_TOKEN], "grant_type": "refresh_token"}).encode()
        try:
            with urlopen(Request(str(self.settings.option(CallsOptions.OAUTH_TOKEN_URL)), form), timeout=TIMEOUT_SECONDS) as answer:
                return json.load(answer)["access_token"]
        except HTTPError as error:
            refusal = json.loads(error.read() or b"{}")
            if refusal.get("error") == "invalid_grant":
                raise MeetLoginExpired.told(refusal.get("error_description", "invalid_grant")) from error
            raise Rejection(f"Google refused the Meet login: {error.code} {refusal.get('error', '')}") from error
