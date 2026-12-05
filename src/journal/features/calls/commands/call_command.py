from argparse import Namespace

from journal.console.command import Command
from journal.features.calls.support.call_briefing import CallBriefing
from journal.features.calls.support.call_question import CallQuestion
from journal.repositories.messages import Messages
from journal.support.caller import Caller
from journal.support.rejection import Rejection


class CallCommand(Command):
    """What Journal Voice's host asks of the journal in a call: the briefing to answer from, a question left for the main agent, and its answer."""

    noun = "call"

    def __init__(self, briefing: CallBriefing, messages: Messages) -> None:
        self.call_briefing, self.messages = briefing, messages

    def arguments(self, verbs) -> None:
        self.verb(verbs, "briefing", "the Markdown briefing Journal Voice answers from, built from the journal record, without secrets or repository content")
        self.verb(verbs, "ask", "leave a question asked in the call for the main agent, as a message it answers by a reply").add_argument("question")
        self.verb(verbs, "answer", "the main agent's reply to a question asked in the call").add_argument("n", type=int)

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
