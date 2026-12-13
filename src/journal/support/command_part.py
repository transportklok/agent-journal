import re
from dataclasses import dataclass

from journal.support.chain import Chain
from journal.support.classification import VERSION_CONTROL, Classification
from journal.support.command_classifier import CommandClassifier


# a check's gate script run by its path with plain arguments, never a chain, a redirect or a substitution
GATE_SCRIPT = re.compile(r"^((ba)?sh )?(\./)?scripts/checks/gates/[A-Za-z0-9_-]+\.sh( [A-Za-z0-9_./:=,@-]+)*$")

# a test of whether a file or folder is there, by its plain relative path
FILE_TEST = re.compile(r"^test !? ?-[efdsrL] [A-Za-z0-9_.:=,@-][A-Za-z0-9_./:=,@-]*$")


@dataclass(frozen=True)
class CommandPart:
    """One command of a shell line as the journal read it before it ran: its text, whether it is a journal command, whether it writes and the files it will write or print, both read from its classification, whether it reads a stored output by hand, with the shape of that read, the output's number removed, so two reads of the same kind look alike, what the command table classifies it as, and its shape, the program and subcommands a run of it is known by. A part met as text alone, from a file or a row, is read the same way, without a read of an output asked."""

    text: str
    is_journal: bool
    writes: bool
    files: tuple[str, ...]
    reads_output: bool
    read_shape: str
    classification: Classification = Classification()
    shape: str = ""

    @classmethod
    def read(cls, text: str, is_journal: bool, reads_output: bool, read_shape: str, classifier: CommandClassifier) -> "CommandPart":
        classification = classifier.classify(text)
        files = classifier.target_paths(text) if classification.is_write else classifier.read_paths(text)
        return cls(text=text, is_journal=is_journal, writes=classification.is_write, files=files, reads_output=reads_output, read_shape=read_shape, classification=classification, shape=classifier.shape(text))

    @classmethod
    def plain(cls, text: str, classifier: CommandClassifier) -> "CommandPart":
        return cls.read(text, Chain.is_journal(text), False, text, classifier)

    @classmethod
    def parsed(cls, data: dict) -> "CommandPart":
        return cls(text=data.get("text", ""), is_journal=bool(data.get("is_journal")), writes=bool(data.get("writes")), files=tuple(data.get("files", ())),
                   reads_output=bool(data.get("reads_output")), read_shape=data.get("read_shape", ""), classification=Classification.parsed(data.get("classification", {})), shape=data.get("shape", ""))

    @property
    def is_check_gate(self) -> bool:
        return bool(GATE_SCRIPT.match(self.text)) and ".." not in self.text

    @property
    def is_file_test(self) -> bool:
        return bool(FILE_TEST.match(self.text)) and ".." not in self.text

    @property
    def is_folder_change(self) -> bool:
        return self.text.split()[:1] == ["cd"]

    @property
    def journal_noun(self) -> str:
        tokens = self.text.split()
        return tokens[1] if self.is_journal and len(tokens) > 1 else ""

    @property
    def is_git(self) -> bool:
        return self.classification.command_type == VERSION_CONTROL
