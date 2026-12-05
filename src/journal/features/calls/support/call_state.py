from enum import StrEnum


class CallState(StrEnum):
    """Where a Journal Voice call stands: its Meet being created or ready, the states the bot reports from the Meet, and a failure to create it."""

    CREATING = "creating"
    READY = "ready"
    FAILED = "failed"
    LOBBY = "lobby"
    ADMITTED = "admitted"
    JOINED = "joined"
    LIVE = "live"
    DENIED = "denied"
    ENDED = "ended"
    LOGIN_EXPIRED = "login_expired"

    @classmethod
    def reported(cls) -> tuple["CallState", ...]:
        return (cls.LOBBY, cls.ADMITTED, cls.JOINED, cls.LIVE, cls.DENIED, cls.ENDED, cls.LOGIN_EXPIRED)

    @classmethod
    def open(cls) -> tuple["CallState", ...]:
        return (cls.CREATING, cls.READY, cls.LOBBY, cls.ADMITTED, cls.JOINED, cls.LIVE)

    def said(self) -> str:
        return {
            CallState.CREATING: "the Meet is being created",
            CallState.READY: "the Meet is ready and the bot is on its way",
            CallState.FAILED: "the Meet could not be created",
            CallState.LOBBY: "the bot is waiting in the lobby for someone to let it in",
            CallState.ADMITTED: "the bot was let in",
            CallState.JOINED: "the bot is in the call",
            CallState.LIVE: "the bot hears and speaks in the call",
            CallState.DENIED: "the bot was refused entry to the call",
            CallState.ENDED: "the bot left the call",
            CallState.LOGIN_EXPIRED: "the Google login has expired, so the call cannot go ahead; log in again on the Secrets page",
        }[self]
