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


def test_a_crafted_container_name_or_question_id_is_refused_and_docker_never_runs(monkeypatch):
    import pytest
    from journal.features.calls.support import bot_answers
    from journal.support.rejection import Rejection

    ran = []
    monkeypatch.setattr(bot_answers.subprocess, "run", lambda *args, **kwargs: ran.append(args))
    for container, question_id in (("journal-voice-call-9; rm -rf /", "q-1"), ("other", "q-1"), ("journal-voice-call-9", "q; id"), ("journal-voice-call-9", "")):
        with pytest.raises(Rejection):
            bot_answers.BotAnswers().put(container, question_id, "x")
    assert ran == []


def test_a_valid_push_calls_docker_with_an_argument_list_and_the_text_on_input(monkeypatch):
    from journal.features.calls.support import bot_answers

    seen = {}
    monkeypatch.setattr(bot_answers.subprocess, "run", lambda args, **kwargs: seen.update(args=args, **kwargs))
    bot_answers.BotAnswers().put("journal-voice-call-9", "call_1", "Hi")
    assert isinstance(seen["args"], list) and seen["args"][:5] == ["docker", "exec", "-i", "journal-voice-call-9", "sh"]
    assert seen["args"][-1] == "/gl-io/answers/call_1" and seen["input"] == "Hi\n"


def test_an_answer_for_an_ended_container_is_logged_once_and_not_raised(monkeypatch, caplog):
    import subprocess
    from journal.features.calls.support import bot_answers

    def ended(*args, **kwargs):
        raise subprocess.CalledProcessError(1, "docker")

    monkeypatch.setattr(bot_answers.subprocess, "run", ended)
    bot_answers.BotAnswers().put("journal-voice-call-9", "call_1", "Hi")
    assert [record.levelname for record in caplog.records] == ["WARNING"]


def test_an_agent_reaction_on_a_bot_question_pushes_a_short_acknowledgement_and_a_users_does_not():
    from journal.events.rows.reaction_added import ReactionAdded
    from journal.features.calls.listeners.push_call_acknowledgement import PushCallAcknowledgement

    answers = Answers()
    pusher = PushCallAcknowledgement(Repository((5, CallQuestion.message("Is it done?", "journal-voice-call-9", "q-1"))), answers)
    pusher.handle(ReactionAdded(emoji="👍", message_id=5, user_origin=True))
    assert answers.put_calls == []
    pusher.handle(ReactionAdded(emoji="👍", message_id=5, user_origin=False))
    assert answers.put_calls == [("journal-voice-call-9", "q-1-seen", PushCallAcknowledgement.ACKNOWLEDGEMENT)]
