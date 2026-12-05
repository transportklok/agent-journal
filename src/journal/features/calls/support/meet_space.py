from dataclasses import dataclass


@dataclass(frozen=True)
class MeetSpace:
    """A Google Meet the journal created: its space name and the link people join by."""

    name: str
    meeting_uri: str
