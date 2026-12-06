from journal.models.author import Author
from journal.models.message import Message


class CallQuestion:
    """A question someone asked Journal Voice in a call, left for the main agent as the user's message, to be answered in words alone."""

    READ_ONLY = "Answer it in words by a reply to this message; change nothing for it, and file any change it asks for as a task."

    @classmethod
    def message(cls, question: str, container: str = "", question_id: str = "") -> Message:
        data = {"kind": "call_question", "container": container, "question_id": question_id} if container and question_id else {}
        return Message(author=Author.USER, text=f"Journal Voice asks in a call: {question}\n\n{cls.READ_ONLY}", data=data)

    @staticmethod
    def is_question(message: Message) -> bool:
        return message.data.get("kind") == "call_question"
