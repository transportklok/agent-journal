from typing import ClassVar

from journal.db.connection import Connection
from journal.db.migration import Migration


class ClosedTaskGatesDrop(Migration):
    """A done or cancelled task waits on nothing: its wait links go, and a check a wait made that nothing links to and no agent's stack names any more is deleted."""

    number: ClassVar[int] = 88
    statements: ClassVar[tuple[str, ...]] = (
        "DELETE FROM links WHERE link_type = 'waits_on' AND source IN (SELECT 'tasks:' || id FROM tasks WHERE state IN ('completed', 'cancelled'))",
        "DELETE FROM checks WHERE wait_target = 1 AND 'checks:' || id NOT IN (SELECT target FROM links WHERE link_type = 'waits_on')"
        " AND NOT EXISTS (SELECT 1 FROM agents WHERE agents.stack LIKE '%checks:' || checks.id || '%')",
    )
