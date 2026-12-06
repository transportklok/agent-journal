from journal.events.listener import Listener
from journal.events.rows.reply_posted import ReplyPosted
from journal.features.calls.support.bot_answers import BotAnswers
from journal.features.calls.support.call_question import CallQuestion
from journal.repositories.messages import Messages


class PushCallAnswer(Listener[ReplyPosted]):
    """A reply to a question Journal Voice asked is put in that bot's container at once, so the bot speaks it without polling."""

    def __init__(self, messages: Messages, answers: BotAnswers) -> None:
        self.messages, self.answers = messages, answers

    def handle(self, event: ReplyPosted) -> None:
        question = self.messages.find(event.reply_target)
        if not CallQuestion.is_question(question):
            return
        self.answers.put(question.data["container"], question.data["question_id"], self.messages.find(event.row_id).text)
