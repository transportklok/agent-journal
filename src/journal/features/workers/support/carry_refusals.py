from pathlib import Path

from journal.events.announcer import Announcer
from journal.events.moments.carry_take_in_refused import CarryTakeInRefused
from journal.features.workers.support.carry_branch import CarryBranch


class CarryRefusals:
    """Brings a checkout's carry ref up to origin's branch and hands a refused take-in to the orchestrator, named by the carry and origin tips it was refused at."""

    def __init__(self, carry: CarryBranch, announcer: Announcer) -> None:
        self.carry, self.announcer = carry, announcer

    def refreshed(self, checkout: Path, environment_id: int, dispatcher: str | None) -> str:
        """The carry ref refreshed, or why it could not take origin in, which is announced as well."""
        refused = self.carry.refreshed(checkout)
        if refused:
            tips = f"{self.carry.rev(checkout, self.carry.ref(checkout))}..{self.carry.rev(checkout, self.carry.origin(checkout))}"
            self.announcer.announce(CarryTakeInRefused(environment_id=environment_id, dispatcher=dispatcher, checkout=str(checkout), tips=tips, refusal=refused))
        return refused
