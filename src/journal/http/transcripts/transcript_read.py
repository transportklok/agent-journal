from dataclasses import dataclass
from pathlib import Path

from journal.http.transcripts.transcript_page import LARGEST_TURNS
from journal.providers.provider import Provider
from journal.providers.support.turn import Turn

# the most bytes of a transcript read and parsed at once
READ_BYTES = 4 * 1024 * 1024


@dataclass(frozen=True)
class TranscriptRead:
    """How far a transcript was read: the bytes and lines taken, and the newest turns they contained."""

    offset: int = 0
    lines: int = 0
    turns: tuple[Turn, ...] = ()

    def more(self, provider: Provider, path: Path) -> "TranscriptRead":
        read = self
        with path.open("rb") as file:
            file.seek(self.offset)
            while chunk := read.whole_lines(file):
                text = chunk.decode(errors="replace")
                turns = read.turns + tuple(provider.turn_rows(Provider.rows(text, read.lines)))
                read = TranscriptRead(read.offset + len(chunk), read.lines + len(text.splitlines()), turns[-LARGEST_TURNS:])
        return read

    def whole_lines(self, file) -> bytes:
        """The next whole lines from the file's position, about READ_BYTES of them, or all of one longer line; the position is left after them."""
        start, saved = file.tell(), b""
        while block := file.read(READ_BYTES):
            saved += block
            end = saved.rfind(b"\n") + 1
            if end:
                file.seek(start + end)
                return saved[:end]
        return b""
