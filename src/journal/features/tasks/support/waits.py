from argparse import ArgumentParser

from journal.support.actor import Actor
from journal.models.check import Check
from journal.models.link import Link
from journal.models.model import Model
from journal.models.support.ref import Ref
from journal.support.rejection import Rejection
from journal.repositories.checks import Checks
from journal.features.tasks.support.wait_checks import WaitChecks
from journal.repositories.links import Links
from journal.repositories.questions import Questions
from journal.repositories.plans import Plans
from journal.repositories.tasks import Tasks, WAIT_LINK

# minutes between two runs of a wait's --until command when --every names none
GATE_MINUTES = 10
CLOSED_TARGET = "{target} is already done, so a wait on it would never end and nothing would open this again: wait on something still open, or leave it open"


class Waits:
    """What a blocked task or plan waits on, as the command line names it: a question, task or plan by --on, a command by --until; each a row the wait links to, and opens it once resolved; once it is open, its waits are released and the checks its block made deleted."""

    def __init__(self, tasks: Tasks, questions: Questions, checks: Checks, links: Links, wait_checks: WaitChecks, plans: Plans) -> None:
        self.plans = plans
        self.tasks, self.questions, self.checks, self.links, self.wait_checks = tasks, questions, checks, links, wait_checks

    @staticmethod
    def arguments(parser: ArgumentParser, subject: str) -> None:
        parser.add_argument("--on", action="append", default=[], metavar="question:N|task:N|plan:N", help=f"a question, task or plan it waits on; the {subject} is open again when that is answered or closed; to wait on the user, ask a question and name it here")
        parser.add_argument("--until", default="", metavar="COMMAND", help=f"a shell command that passes once the wait is over, such as a check that a pull request is merged; run every --every minutes, it opens the {subject} when it passes")
        parser.add_argument("--every", type=int, default=GATE_MINUTES, help="minutes between two runs of the --until command")

    @staticmethod
    def refuse_unnamed(reason: str, enabled: list[str], deadline: str) -> None:
        if not reason and not enabled and not deadline:
            raise Rejection("say what it waits on: --on question:N, --on task:N or --on plan:N, --until \"<command>\", or a reason in words")

    def refuse_closed(self, enabled: list[str]) -> None:
        for text in enabled:
            self.wait_targets(text)

    def created(self, enabled: list[str], deadline: str, all_items: int, topic: str, actor: Actor) -> list[Ref]:
        refs = [self.wait_targets(text) for text in enabled]
        if deadline:
            refs.append(Ref.build(self.checks.save(Check(title=f"{topic} waits until this passes", command=deadline, interval=all_items, wait_target=True), actor)))
        return refs

    def linked(self, row: Model, enabled: list[str], deadline: str, interval: int, actor: Actor) -> None:
        for ref in self.created(enabled, deadline, interval, f"{row.table()[:-1]} {row.id}", actor):
            self.links.save(Link(source=Ref.build(row), target=ref, link_type=WAIT_LINK), actor)

    def wait_targets(self, text: str) -> Ref:
        type_name, _, number = text.partition(":")
        targets = {"question": self.questions, "task": self.tasks, "plan": self.plans}
        if type_name not in targets or not number.isdigit():
            raise Rejection(f"--on takes question:N, task:N or plan:N, not {text}")
        ref = Ref(f"{type_name}s", int(number))
        targets[type_name].find(ref.id)
        if self.tasks.is_wait_resolved(ref):
            raise Rejection(CLOSED_TARGET.format(target=text))
        return ref

    def released(self, row: Model, actor: Actor) -> None:
        for link in self.links.source_links(row, WAIT_LINK):
            self.links.delete(link, actor)
            if link.target.type == Check.table():
                self.wait_checks.deleted([link.target.id], actor)
