import json
import threading
import time

from journal.http.transcripts.transcript_page import LARGEST_TURNS
from journal.http.transcripts.transcript_read import READ_BYTES
from journal.http.transcripts.transcript_turns import TranscriptTurns
from journal.providers.claude import Claude

POLLS = 12


class CountingClaude(Claude):
    """Claude's transcript parser that counts the rows it parses and the most it parses in one call, the first call held a moment so the polls overlap."""

    def __init__(self) -> None:
        super().__init__()
        self.lock = threading.Lock()
        self.parsed_rows = 0
        self.largest_call_rows = 0
        self.calls = 0

    def turn_rows(self, rows):
        rows = list(rows)
        with self.lock:
            self.calls += 1
            first = self.calls == 1
            self.parsed_rows += len(rows)
            self.largest_call_rows = max(self.largest_call_rows, len(rows))
        if first:
            time.sleep(0.3)
        return super().turn_rows(iter(rows))


def row(n: int, size: int = 2000) -> str:
    return json.dumps({"type": "assistant", "timestamp": "", "message": {"role": "assistant", "content": [{"type": "text", "text": f"said {n} " + "x" * size}]}}) + "\n"


def test_concurrent_polls_of_a_large_transcript_parse_it_once_in_bounded_reads_and_hold_its_newest_turns(tmp_path):
    transcript = tmp_path / "t.jsonl"
    count = 6000
    transcript.write_text("".join(row(n) for n in range(1, count + 1)))
    assert transcript.stat().st_size > 2 * READ_BYTES, "the transcript is larger than one read"
    turns, claude = TranscriptTurns(), CountingClaude()
    answers: list[list] = []
    polls = [threading.Thread(target=lambda: answers.append(turns.build(claude, transcript))) for _ in range(POLLS)]
    for poll in polls:
        poll.start()
    for poll in polls:
        poll.join()
    assert claude.parsed_rows == count, "polls that arrive while one parses wait for it and parse nothing again"
    assert claude.largest_call_rows * len(row(1)) <= READ_BYTES + len(row(1)), "a read parses at most READ_BYTES at once"
    assert all(len(answer) == LARGEST_TURNS and answer[-1].text.startswith(f"said {count} ") for answer in answers), "every poll gets the newest turns, no more than the page can show"
    with transcript.open("a") as file:
        file.write(row(count + 1))
    newest = turns.build(claude, transcript)
    assert claude.parsed_rows == count + 1 and newest[-1].line == count + 1 and len(newest) == LARGEST_TURNS, "a later poll reads only from the last offset"


def test_a_line_longer_than_one_read_is_read_whole(tmp_path):
    transcript = tmp_path / "t.jsonl"
    transcript.write_text(row(1, READ_BYTES + 10) + row(2))
    assert [turn.line for turn in TranscriptTurns().build(Claude(), transcript)] == [1, 2], "a line past READ_BYTES is read in full, the next after it"
