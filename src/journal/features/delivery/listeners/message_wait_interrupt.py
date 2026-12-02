from journal.chat.moment_cards import MomentCards
from journal.chat.turn import Turn
from journal.events.agent.ticked import Ticked
from journal.events.agent_listener import AgentListener
from journal.supervisor_link import JOURNAL_PREFIX, SupervisorLink
from journal.support.card_outcome import CardOutcome
from journal.support.card_type import CardType
from journal.support.typed_lines import TypedLines

WAIT_LIMIT_SECONDS = 120.0
ESCAPE = "\x1b"
MESSAGE_LINE = f"{JOURNAL_PREFIX} new message"


class MessageWaitInterrupt(AgentListener[Ticked]):
    """A message of the user's that waits two minutes for the main agent while it is in a turn, thinking, in a tool call, a
    subagent it waits on or a long command, interrupts it with an Escape, once every two minutes at most, so the agent's turn ends and the
    message reaches it: the lines ride the answers of the hooks, and a call that runs ten minutes gives none (2 Dec: the
    orchestrator waited ten minutes on a subagent, and later thought five minutes without a tool, while the user's messages went unread)."""

    def __init__(self, typed: TypedLines, turn: Turn, supervisor: SupervisorLink, cards: MomentCards) -> None:
        self.typed, self.turn, self.supervisor, self.cards = typed, turn, supervisor, cards
        self.interrupted_at: dict[int, float] = {}

    def handle(self, event: Ticked) -> None:
        if not self.is_due(event):
            return
        self.interrupted_at[event.environment_id] = event.time
        self.supervisor.keys(event.environment_id, ESCAPE)
        self.cards.show(event.environment_id, event.session, "The journal interrupted the agent's long tool call so it reads the user's message", "", shows=CardType.FAULTS, outcome=CardOutcome.WARNED)

    def is_due(self, event: Ticked) -> bool:
        held_at = self.typed.oldest_held_at(event.environment_id, MESSAGE_LINE)
        if held_at is None or event.time - held_at < WAIT_LIMIT_SECONDS:
            return False
        if event.time - self.interrupted_at.get(event.environment_id, 0.0) < WAIT_LIMIT_SECONDS:
            return False
        return event.agent.is_main() and not self.turn.is_finished(event.agent)
