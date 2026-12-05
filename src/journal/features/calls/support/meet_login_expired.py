from journal.support.rejection import Rejection


class MeetLoginExpired(Rejection):
    """Google refuses the Meet login's refresh token, so no Meet can be created until admin@ signs in again."""

    @classmethod
    def told(cls, description: str) -> "MeetLoginExpired":
        return cls(f"the Google login for Meet has expired ({description}): sign admin@ in again and store the new refresh token as the secret MEET_OAUTH_REFRESH_TOKEN")
