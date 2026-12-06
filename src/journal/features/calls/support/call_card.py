from journal.features.calls.support.call_state import CallState
from journal.features.calls.support.meet_space import MeetSpace
from journal.models.author import Author
from journal.models.message import Message

KIND = "call"
REQUEST_PREFIX = "call:"


class CallCard:
    """A Journal Voice call as its message in the chat: one per call request, saying where the call stands."""

    @staticmethod
    def requested(request: str) -> Message:
        return Message(author=Author.SYSTEM, text=f"Journal Voice call: {CallState.CREATING.said()}", data={"kind": KIND, "state": CallState.CREATING}, idempotency=f"{REQUEST_PREFIX}{request}")

    @staticmethod
    def created(card: Message, space: MeetSpace, bot_configured: bool) -> Message:
        moved = CallCard.moved(card.with_(data={**card.data, "space": space.name, "meeting_uri": space.meeting_uri}), CallState.READY)
        if bot_configured:
            return moved
        return moved.with_(text=f"Journal Voice call {space.meeting_uri}: the Meet is ready, but no bot configured: the setting calls.bot_command is empty, so none will join")

    @staticmethod
    def failed(card: Message, reason: str) -> Message:
        return card.with_(text=f"Journal Voice call: {CallState.FAILED.said()}: {reason}", data={**card.data, "state": CallState.FAILED})

    @staticmethod
    def login_expired(card: Message, reason: str) -> Message:
        return card.with_(text=f"Journal Voice call: {reason}", data={**card.data, "state": CallState.LOGIN_EXPIRED})

    @staticmethod
    def state(card: Message) -> CallState:
        return CallState(card.data.get("state", CallState.CREATING))

    @staticmethod
    def moved(card: Message, state: CallState) -> Message:
        return card.with_(text=f"Journal Voice call {card.data.get('meeting_uri', '')}: {state.said()}", data={**card.data, "state": state, "states": [*card.data.get("states", []), state]})

    @staticmethod
    def meeting_uri(card: Message) -> str:
        return card.data.get("meeting_uri", "")

    @staticmethod
    def is_call(card: Message) -> bool:
        return card.data.get("kind") == KIND

    @staticmethod
    def awaits_bot(card: Message) -> bool:
        return card.data.get("state") == CallState.READY

    @staticmethod
    def awaits_creation(card: Message) -> bool:
        return card.data.get("state") == CallState.CREATING
