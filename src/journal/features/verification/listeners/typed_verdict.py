import re

from journal.console.console import Console
from journal.events.listener import Listener
from journal.events.models.model_event import ModelEvent
from journal.events.models.updated import Updated
from journal.features.verification.commands.verdict_command import REFUTED_VERDICT, SOUND_VERDICT
from journal.features.verification.support.model_fit_evidence import MODEL_VERDICTS
from journal.models.verifier import Verifier
from journal.repositories.entries import Entries
from journal.repositories.environments import Environments
from journal.support.caller import Caller

VERDICT_LINE = re.compile(rf"""journal verdict (?:(model) ({"|".join(MODEL_VERDICTS)})|({SOUND_VERDICT}|{REFUTED_VERDICT})) (?:"([^"\n]+)"|'([^'\n]+)')""")
VERDICT_NOTE = " (the verifier typed this verdict instead of running it)"


class TypedVerdict(Listener[ModelEvent]):
    """A verifier whose session ended with no verdict, its last words exactly one journal verdict yes or no line, or one journal verdict model line, has that verdict recorded as if it had run it, through the verdict command, its reason saying it was typed."""

    def __init__(self, entries: Entries, environments: Environments, console: Console) -> None:
        self.entries, self.environments, self.console = entries, environments, console

    def handle(self, event: ModelEvent) -> None:
        if not isinstance(event, Updated) or not isinstance(event.model, Verifier) or not event.model.has_ended():
            return
        verifier = event.model
        line = VERDICT_LINE.fullmatch(self.entries.final_message(verifier.session).strip())
        if line:
            caller = Caller.verifier(self.environments.find(verifier.environment_id).name, verifier.id, verifier.session, verifier.provider)
            words = [word for word in line.group(1, 2, 3) if word]
            self.console.run(["verdict", *words, (line.group(4) or line.group(5)) + VERDICT_NOTE], caller)
