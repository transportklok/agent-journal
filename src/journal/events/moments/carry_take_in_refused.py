from dataclasses import dataclass

from journal.events.event import Event


@dataclass(frozen=True, kw_only=True)
class CarryTakeInRefused(Event):
    """A checkout's carry ref could not take in origin's branch: refusal names why and the commits that keep it apart, and tips the carry and origin commits it was refused at."""

    environment_id: int
    dispatcher: str | None
    checkout: str
    tips: str
    refusal: str
