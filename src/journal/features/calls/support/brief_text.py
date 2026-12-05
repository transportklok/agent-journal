import re

FENCED = re.compile(r"^```.*?^```", re.MULTILINE | re.DOTALL)
LONG_CODE = re.compile(r"`[^`\n]{40,}`")
LEFT_OUT = "[code left out]"


class BriefText:
    """A text from the record as the call briefing carries it: on one line, without the code it quotes, cut to a length."""

    @staticmethod
    def cut(text: str, longest: int) -> str:
        words = " ".join(LONG_CODE.sub(LEFT_OUT, FENCED.sub(LEFT_OUT, text)).split())
        return words if len(words) <= longest else f"{words[:longest - 1]}…"
