from dataclasses import dataclass

from journal.db.condition import Condition


@dataclass(frozen=True)
class OuterRef:
    """A query's condition that its column names a row of another table by ref, "<name>:<id>": the condition, the column, that table and the ref's prefix."""

    condition: Condition
    column: str
    table: str
    prefix: str
