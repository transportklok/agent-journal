import threading
from pathlib import Path

from journal.http.transcripts.transcript_read import TranscriptRead
from journal.providers.provider import Provider
from journal.providers.support.turn import Turn

TURN_COUNT = 8


class TranscriptTurns:
    """The turns of the transcripts the viewer polls, stored between polls, so a poll parses only the lines written since the last; one poll at a time reads a transcript, and the polls waiting on it take up where it ended."""

    def __init__(self) -> None:
        self.reads: dict[Path, TranscriptRead] = {}
        self.readers: dict[Path, threading.Lock] = {}
        self._lock = threading.Lock()

    def build(self, provider: Provider, path: Path) -> list[Turn]:
        with self._lock:
            reader = self.readers.setdefault(path, threading.Lock())
        with reader:
            with self._lock:
                prior = self.reads.get(path, TranscriptRead())
            read = (TranscriptRead() if path.stat().st_size < prior.offset else prior).more(provider, path)
            with self._lock:
                self.reads.pop(path, None)
                self.reads[path] = read
                for stale in list(self.reads)[:-TURN_COUNT]:
                    del self.reads[stale]
                    self.readers.pop(stale, None)
        return list(read.turns)
