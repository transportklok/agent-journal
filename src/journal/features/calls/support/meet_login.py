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
    """admin@'s OAuth login for the Meet API, kept as the client id, the client secret and Google's token response, whose refresh token is traded for an access token each time it is needed."""

    CLIENT_ID = "MEET_OAUTH_CLIENT_ID_KEY"
    CLIENT_SECRET = "MEET_OAUTH_CLIENT_SECRET_KEY"
    TOKEN_RESPONSE = "MEET_OAUTH_TOKEN_RESPONSE_KEY"

    def __init__(self, values: SecretValues, settings: SettingRows) -> None:
        self.values, self.settings = values, settings

    def refresh_token(self, token_response: str) -> str:
        try:
            return json.loads(token_response)["refresh_token"]
        except (ValueError, KeyError, TypeError) as error:
            raise Rejection(f"the secret {self.TOKEN_RESPONSE} must hold Google's token response JSON with a refresh_token") from error

    def access_token(self) -> str:
        stored = self.values.values()
        missing = [name for name in (self.CLIENT_ID, self.CLIENT_SECRET, self.TOKEN_RESPONSE) if not stored.get(name)]
        if missing:
            raise Rejection(f"no Google login for Meet yet: store the secrets {', '.join(missing)} (admin@, scope meetings.space.created)")
        form = urlencode({"client_id": stored[self.CLIENT_ID], "client_secret": stored[self.CLIENT_SECRET], "refresh_token": self.refresh_token(stored[self.TOKEN_RESPONSE]), "grant_type": "refresh_token"}).encode()
        try:
            with urlopen(Request(str(self.settings.option(CallsOptions.OAUTH_TOKEN_URL)), form), timeout=TIMEOUT_SECONDS) as answer:
                return json.load(answer)["access_token"]
        except HTTPError as error:
            refusal = json.loads(error.read() or b"{}")
            if refusal.get("error") == "invalid_grant":
                raise MeetLoginExpired.told(refusal.get("error_description", "invalid_grant")) from error
            raise Rejection(f"Google refused the Meet login: {error.code} {refusal.get('error', '')}") from error
