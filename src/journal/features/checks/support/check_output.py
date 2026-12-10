import re
from collections import deque

from journal.support.check_progress import CheckProgress

OUTPUT_LINES = 40
TAIL_CHARACTERS = 300
PERCENT = re.compile(r"(\d{1,3})%")
COUNTED = re.compile(r"\b(\d+)\s*/\s*(\d+)\b")
ITEMS = re.compile(r"\[(\d+) items?\]|collected (\d+) items?")
STEPS = re.compile(r"^[.FEsxX]+(?=\s*(?:\[\s*\d+%\])?\s*$)", re.M)


class CheckOutput:
    """What a running check has printed so far, read for its progress: a count such as 120/983, test dots against the items collected, or a percent."""

    @staticmethod
    def summary(output: str) -> str:
        text = " ".join(output.split())
        return text if len(text) <= TAIL_CHARACTERS else f"... {text[-TAIL_CHARACTERS:]}"

    @staticmethod
    def tail(output: str) -> str:
        return "\n".join(output.strip().splitlines()[-OUTPUT_LINES:])

    @classmethod
    def progress(cls, output: str, time: float) -> CheckProgress:
        counted = COUNTED.findall(output[-2000:])
        if counted and 0 < int(counted[-1][1]) and int(counted[-1][0]) <= int(counted[-1][1]):
            finished, total = int(counted[-1][0]), int(counted[-1][1])
            return CheckProgress(time, cls.tail(output), finished, total, round(finished / total * 100, 1))
        listed = ITEMS.findall(output)
        total = int(next(filter(None, listed[-1]))) if listed else 0
        finished = sum(len(rows) for rows in STEPS.findall(output))
        if finished and total:
            return CheckProgress(time, cls.tail(output), min(finished, total), total, round(min(finished, total) / total * 100, 1))
        output_text = PERCENT.findall(output[-2000:])
        return CheckProgress(time, cls.tail(output), percent=min(100, int(output_text[-1])) if output_text else None)


class OutputReader:
    """A running check's output read line by line for its progress, as CheckOutput.progress reads the whole of it: the counts are
    kept as lines arrive and only a bounded tail is held, so reading it again each second costs the same however long the run
    has printed. On 10 Dec three long checks re-scanned their whole output every second in the server's own process and every
    page and hook waited on them for seconds."""

    def __init__(self) -> None:
        self.lines: deque[str] = deque(maxlen=OUTPUT_LINES * 5)
        self.recent = ""
        self.items = 0
        self.steps = 0

    def read(self, line: str) -> None:
        self.lines.append(line)
        self.recent = (self.recent + line)[-2000:]
        listed = ITEMS.findall(line)
        if listed:
            self.items = int(next(filter(None, listed[-1])))
        step = STEPS.search(line.rstrip("\n"))
        if step and step.start() == 0:
            self.steps += len(step.group(0))

    def progress(self, time: float) -> CheckProgress:
        counted = COUNTED.findall(self.recent)
        tail = CheckOutput.tail("".join(self.lines))
        if counted and 0 < int(counted[-1][1]) and int(counted[-1][0]) <= int(counted[-1][1]):
            finished, total = int(counted[-1][0]), int(counted[-1][1])
            return CheckProgress(time, tail, finished, total, round(finished / total * 100, 1))
        if self.steps and self.items:
            return CheckProgress(time, tail, min(self.steps, self.items), self.items, round(min(self.steps, self.items) / self.items * 100, 1))
        output_text = PERCENT.findall(self.recent)
        return CheckProgress(time, tail, percent=min(100, int(output_text[-1])) if output_text else None)
