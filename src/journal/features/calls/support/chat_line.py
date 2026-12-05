import re

from journal.models.message import Message

FENCED = re.compile(r"^```.*?^```", re.MULTILINE | re.DOTALL)
LONGEST = 300


class ChatLine:
    """One chat message as the call briefing carries it: who wrote it and its words, without the code it quotes, cut short."""

    @staticmethod
    def line(message: Message) -> str:
        words = " ".join(FENCED.sub("[code left out]", message.text).split())
        return f"- message {message.id}, {message.author}: {words[:LONGEST]}"
