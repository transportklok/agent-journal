from journal.events.rows.reply_posted import ReplyPosted
from journal.features.calls.listeners.push_call_answer import PushCallAnswer
from journal.features.calls.support.call_question import CallQuestion
from journal.models.message import Message


class Repository:
    def __init__(self, *rows: tuple[int, Message]) -> None:
        self.rows = dict(rows)

    def find(self, id: int) -> Message:
        return self.rows[id]


class Answers:
    def __init__(self) -> None:
        self.put_calls: list[tuple[str, str, str]] = []

    def put(self, container: str, question_id: str, text: str) -> None:
        self.put_calls.append((container, question_id, text))


def listener(question: Message) -> tuple[PushCallAnswer, Answers]:
    answers = Answers()
    return PushCallAnswer(Repository((5, question), (6, Message(text="Yes, it is done."))), answers), answers


def test_a_reply_to_a_bot_question_reaches_the_bots_answer_file():
    pusher, answers = listener(CallQuestion.message("Is it done?", "journal-voice-call-9", "q-1"))
    pusher.handle(ReplyPosted(reply_target=5, row_id=6))
    assert answers.put_calls == [("journal-voice-call-9", "q-1", "Yes, it is done.")]


def test_a_reply_to_any_other_message_is_not_pushed():
    pusher, answers = listener(Message(text="hello"))
    pusher.handle(ReplyPosted(reply_target=5, row_id=6))
    assert answers.put_calls == []


def test_a_question_without_a_container_is_no_bot_question():
    assert not CallQuestion.is_question(CallQuestion.message("Is it done?"))
