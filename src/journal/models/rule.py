from dataclasses import dataclass, field
from typing import ClassVar

from journal.events.rows.rule_created import RuleCreated
from journal.models.model import Model
from journal.models.support.commentable import Commentable


RULE_LINE_CHARACTERS = 160

@dataclass(frozen=True)
class Rule(Model, Commentable):
    """Project-wide: binds every environment."""

    text_fields: ClassVar[tuple[str, ...]] = ("text", "reason")

    text: str = ""
    reason: str = ""
    keywords: tuple[str, ...] = ()
    trigger: str = ""
    condition: dict = field(default_factory=dict)
    is_single_use: bool = False
    presence: bool = False

    def agent_created(self) -> "Rule":
        return self.with_event(RuleCreated(agent_origin=True))

    def person_created(self) -> "Rule":
        return self.with_event(RuleCreated(agent_origin=False))

    def summary_line(self) -> str:
        return self.opening_line(self.text)

    def first_sentence(self) -> str:
        line = self.opening_line(self.text)
        end = line.find(". ")
        sentence = line if end < 0 else line[:end + 1]
        return sentence if len(sentence) <= RULE_LINE_CHARACTERS else sentence[:RULE_LINE_CHARACTERS - 1].rstrip() + "…"

    @staticmethod
    def listing(rules: "list[Rule]") -> str:
        """Every rule, newest first, by its own number and its first sentence, so all of them fit where an agent starts, each read whole with `journal rule read <n>` (26 Dec: the full texts of 93 rules ran to 38,000 characters, the start block showed the first 7, and workers were shown none, so the user had to repeat his rulings)."""
        return "; ".join(f"{rule.id}. {rule.first_sentence()}" for rule in sorted(rules, key=lambda rule: rule.id, reverse=True))
