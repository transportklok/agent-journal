from journal.features.briefing.states.reading_overview import ReadingOverview
from journal.features.workers.states.orchestrating import Orchestrating
from journal.features.workers.workers_nudges import WorkersNudges
from journal.features.workers.workers_options import ORCHESTRATOR_MODE
from journal.support.agent_role import AgentRole
from tests.stories.builder.story_marks import story
from tests.stories.fixtures.main.compaction_skill_reads import ETIQUETTE_SKILL
from tests.stories.fixtures.main.orchestrator_compaction_skills import OrchestratorCompactionSkills

ETIQUETTE_FILE = f".claude/skills/{ETIQUETTE_SKILL}/SKILL.md"


@story(OrchestratorCompactionSkills, mode=ORCHESTRATOR_MODE, subject=AgentRole.MAIN)
def test_after_a_compaction_the_orchestrator_loads_the_etiquette_skill_by_the_skill_tool(story):
    """3 Dec, panic report 779: the gate knew the skill as etiquette and refused the skill tool's journal-etiquette, so the orchestrator held only journal commands."""
    story.agent_uses_the_providers_tool(story.agents.subject, "Skill", skill=ETIQUETTE_SKILL).expect_allowed()
    story.expect_stack(story.agents.subject, Orchestrating, ReadingOverview)


@story(OrchestratorCompactionSkills, mode=ORCHESTRATOR_MODE, subject=AgentRole.MAIN)
def test_after_a_compaction_the_orchestrator_reads_the_skill_file_the_gate_names(story):
    story.agent_reads(story.agents.subject, ETIQUETTE_FILE).expect_allowed()
    story.expect_stack(story.agents.subject, Orchestrating, ReadingOverview)


@story(OrchestratorCompactionSkills, mode=ORCHESTRATOR_MODE, subject=AgentRole.MAIN)
def test_after_a_compaction_the_orchestrator_cats_the_skill_file_the_gate_names(story):
    story.agent_runs_in_the_shell(story.agents.subject, f"cat {ETIQUETTE_FILE}").expect_allowed()
    story.expect_stack(story.agents.subject, Orchestrating, ReadingOverview)


@story(OrchestratorCompactionSkills, mode=ORCHESTRATOR_MODE, subject=AgentRole.MAIN)
def test_a_cat_of_the_skill_file_with_code_beside_it_stays_refused_to_the_orchestrator(story):
    result = story.agent_runs_in_the_shell(story.agents.subject, f"cat {ETIQUETTE_FILE} platform/app/Models/Worker.php")
    result.expect_refused(story.agents.subject, WorkersNudges.ORCHESTRATOR_OWN_WORK_REFUSAL)
    story.expect_stack(story.agents.subject, Orchestrating, ReadingOverview)
