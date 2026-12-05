from argparse import Namespace

from journal.console.command import Command
from journal.features.calls.support.call_briefing import CallBriefing
from journal.features.calls.support.call_card import CallCard
from journal.features.calls.support.call_question import CallQuestion
from journal.features.calls.support.call_state import CallState
from journal.features.calls.support.meet_spaces import MeetSpaces
from journal.models.message import Message
from journal.repositories.messages import Messages
from journal.support.caller import Caller
from journal.support.rejection import Rejection


class CallCommand(Command):
    """What the phone icon and Journal Voice's host ask of the journal: a Meet for a call request, the bot's states in it, the briefing to answer from, a question for the main agent, and its answer."""

    noun = "call"

    def __init__(self, briefing: CallBriefing, messages: Messages, spaces: MeetSpaces) -> None:
        self.call_briefing, self.messages, self.spaces = briefing, messages, spaces

    def arguments(self, verbs) -> None:
        self.verb(verbs, "start", "the Meet for a call request, created as admin@ the first time and the same Meet each time after").add_argument("--request", required=True, help="the call request's key, the same for each repeat of one request")
        state = self.verb(verbs, "state", "record a state the bot reports from the Meet of a call")
        state.add_argument("call", type=int)
        state.add_argument("state", choices=[s.value for s in CallState.reported()])
        self.verb(verbs, "briefing", "the Markdown briefing Journal Voice answers from, built from the journal record, without secrets or repository content")
        self.verb(verbs, "ask", "leave a question asked in the call for the main agent, as a message it answers by a reply").add_argument("question")
        self.verb(verbs, "answer", "the main agent's reply to a question asked in the call").add_argument("n", type=int)

    def start(self, args: Namespace, caller: Caller) -> int:
        card, is_new = self.messages.reserved(CallCard.requested(args.request), caller.actor)
        if not is_new and CallCard.awaits_creation(card):
            raise Rejection(f"the Meet of call {card.id} is still being created: ask again in a moment")
        if CallCard.meeting_uri(card):
            print(f"call {card.id}: {CallCard.meeting_uri(card)}")
            return 0
        return self.created(card, caller)

    def created(self, card: Message, caller: Caller) -> int:
        try:
            space = self.spaces.created()
        except Rejection as refusal:
            self.messages.save(CallCard.failed(card, str(refusal)), caller.actor)
            raise
        card = self.messages.save(CallCard.created(card, space), caller.actor)
        print(f"call {card.id}: {space.meeting_uri}")
        return 0

    def state(self, args: Namespace, caller: Caller) -> int:
        card = self.messages.find(args.call)
        if not CallCard.is_call(card):
            raise Rejection(f"message {args.call} is no call")
        moved = self.messages.save(CallCard.moved(card, CallState(args.state)), caller.actor)
        print(moved.text)
        return 0

    def briefing(self, args: Namespace, caller: Caller) -> int:
        print(self.call_briefing.text())
        return 0

    def ask(self, args: Namespace, caller: Caller) -> int:
        message = self.messages.posted(CallQuestion.message(args.question), caller.actor)
        print(f"message {message.id}")
        return 0

    def answer(self, args: Namespace, caller: Caller) -> int:
        reply = self.messages.first_reply(self.messages.find(args.n))
        if reply is None:
            raise Rejection(f"no answer yet to message {args.n}")
        print(reply.text)
        return 0
