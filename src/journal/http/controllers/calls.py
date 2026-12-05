from journal.features.calls.support.call_card import CallCard
from journal.features.calls.support.call_starter import CallStarter
from journal.features.calls.support.call_state import CallState
from journal.http.agents.agent_activity import STATUS, AgentActivity
from journal.http.support.request import Request
from journal.models.message import Message
from journal.repositories.agents import Agents
from journal.repositories.entries import Entries
from journal.repositories.messages import Messages
from journal.support.rejection import Rejection
from journal.support.response import Response

BUSY_WORDS = ("busy", "compacting")
BUSY_NOTE = "The main agent is busy right now: Journal Voice answers from its briefing at once, and a deeper question waits until the main agent is free."
SECRETS_PAGE = "#/secrets"


class CallController:
    """The call button's side of a Journal Voice call: a click starts the call or joins the one going on, and the waiting tab reads where it stands until the bot hears and speaks."""

    def __init__(self, starter: CallStarter, messages: Messages, agents: Agents, entries: Entries) -> None:
        self.starter, self.messages, self.agents, self.entries = starter, messages, agents, entries

    def store(self, request: Request) -> Response:
        if not request.body.get("request"):
            raise Rejection("a call is started with the click's request key")
        return Response.json(self.shown(self.starter.started(str(request.body["request"]), request.actor)), 201)

    def show(self, request: Request) -> Response:
        card = self.messages.find(request.number("id"))
        if not CallCard.is_call(card):
            raise Rejection(f"message {card.id} is no call")
        return Response.json(self.shown(card))

    def shown(self, card: Message) -> dict:
        state = CallCard.state(card)
        return {"call": card.id, "state": state, "said": card.text, "meeting_uri": CallCard.meeting_uri(card), "waiting": f"#/call/{card.id}",
                "login": SECRETS_PAGE if state == CallState.LOGIN_EXPIRED else "", "busy": BUSY_NOTE if self.main_agent_busy() else ""}

    def main_agent_busy(self) -> bool:
        agent = self.agents.current()
        newest = self.entries.agent_kinds_newest(agent.session, list(STATUS), 1) if agent else []
        return AgentActivity.reported(newest[0] if newest else None) in BUSY_WORDS
