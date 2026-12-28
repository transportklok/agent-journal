from pathlib import Path

from journal.chat.card_detail import CardDetail
from journal.chat.moment_cards import MomentCards
from journal.events.listener import Listener
from journal.events.moments.carry_take_in_refused import CarryTakeInRefused
from journal.support.actor import Actor
from journal.support.card_outcome import CardOutcome
from journal.support.card_type import CardType

CARRY_REFUSED = "carry-refused"


class CarryRefusalCard(Listener[CarryTakeInRefused]):
    """A carry ref that cannot take origin in is one mark in the chat of the agent that sent the worker, or the environment's, once for each pair of carry and origin tips, its detail the commits to deliver or settle."""

    def __init__(self, cards: MomentCards) -> None:
        self.cards = cards

    def handle(self, event: CarryTakeInRefused) -> None:
        key = f"{CARRY_REFUSED}:{event.checkout}:{event.tips}"
        if self.cards.is_key_shown(key):
            return
        actor = Actor.agent(event.dispatcher) if event.dispatcher else Actor.system()
        data = {"kind": "card", "outcome": str(CardOutcome.FAILED), "command": ""}
        label = CardDetail.shortened(f"The carry ref of {Path(event.checkout).name} cannot take in origin; deliver or settle its commits")
        self.cards.show_fields(event.environment_id, event.dispatcher, label, data, actor, CardType.WORKERS, detail=f"{event.checkout}\n{event.refusal}", key=key)
