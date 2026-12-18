from dataclasses import dataclass

from tests.shared_journal import SharedJournal
from tests.stories.fixtures.state_fixture import StateFixture


@dataclass(frozen=True)
class FixtureCopy:
    """A state fixture as its seeder left the journal: the journal's rows, files and services, the fixture with the rows it named, and the lines its seeding made the journal say and the tokens of the helpers it launched, put back for every later story that starts from it."""

    journal: SharedJournal
    fixture: StateFixture
    line_keys: frozenset[str]
    last_entry_id: int
    helper_launches: tuple[dict[str, str], ...]

    @staticmethod
    def journal_copy(story, fixture: StateFixture) -> "FixtureCopy":
        return FixtureCopy(
            SharedJournal(story.app), fixture, frozenset(story.line_keys),
            story.log.last_read_id, tuple(story.app.helper_launches),
        )

    def restore(self, story) -> StateFixture:
        self.journal.put_back()
        story.log.last_read_id = self.last_entry_id
        story.app.helper_launches[:] = self.helper_launches
        story.team_servers_restarted()
        story.line_keys |= self.line_keys
        return self.fixture.copied()
