from journal.features.briefing.states.reading_overview import ReadingOverview
from journal.features.skills.feature import Skills
from journal.features.skills.skills_options import SkillsOptions
from journal.features.workers.states.orchestrating import Orchestrating
from tests.stories.fixtures.main.compaction_skill_reads import ETIQUETTE_SKILL
from tests.stories.fixtures.main.orchestrator_open_task import OrchestratorOpenTask
from tests.stories.fixtures.state_fixture import StateFixture


class OrchestratorCompactionSkills(StateFixture):
    """The orchestrator loaded the etiquette skill earlier in its session, then its context was compacted, the compaction skills the journal ships owed again and the overview not run."""

    stack = (Orchestrating, ReadingOverview)

    parent = OrchestratorOpenTask

    settings = ((SkillsOptions.COMPACTION_SKILLS, SkillsOptions.COMPACTION_SKILLS.default),)

    def steps(self, story) -> None:
        story.user_switches_on(Skills)
        story.agent_loads_a_skill(story.agents.main, ETIQUETTE_SKILL)
        story.context_is_compacted()

    def expected(self, story) -> None:
        story.expect_stack(story.agents.main, Orchestrating, ReadingOverview)
