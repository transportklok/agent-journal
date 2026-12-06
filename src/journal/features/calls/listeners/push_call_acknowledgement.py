from journal.events.listener import Listener
from journal.events.rows.reaction_added import ReactionAdded
from journal.features.calls.support.bot_answers import BotAnswers
from journal.features.calls.support.call_question import CallQuestion
from journal.repositories.messages import Messages


class PushCallAcknowledgement(Listener[ReactionAdded]):
    """The agent's reaction on a question Journal Voice asked is put in that bot's container as a short spoken acknowledgement."""

    ACKNOWLEDGEMENT = "The journal has seen your question and is looking into it; its answer follows."

    def __init__(self, messages: Messages, answers: BotAnswers) -> None:
        self.messages, self.answers = messages, answers

    def handle(self, event: ReactionAdded) -> None:
        if event.user_origin:
            return
        question = self.messages.find(event.message_id)
        if CallQuestion.is_question(question):
            self.answers.put(question.data["container"], f"{question.data['question_id']}-seen", self.ACKNOWLEDGEMENT)
