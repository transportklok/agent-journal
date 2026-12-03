from journal.features.briefing.briefing_nudges import BriefingNudges
from journal.features.briefing.states.reading_overview import ReadingOverview
from journal.features.skills.skills_nudges import SkillsNudges
from journal.features.skills.skills_options import SkillsOptions
from journal.features.tasks.states.ready import Ready
from journal.features.tasks.states.working import Working
from journal.models.task_state import TaskState
from journal.features.workers.workers_options import BUILDER_MODE
from journal.support.agent_role import AgentRole
from tests.stories.builder.story_marks import setting, story
from tests.stories.fixtures.main.compacting_task import CompactingTask
from tests.stories.fixtures.main.compaction_skills import CompactionSkills
from tests.stories.fixtures.main.compaction_skill_reads import CompactionSkillReads


@story(CompactionSkills, mode=BUILDER_MODE, subject=AgentRole.MAIN)
def test_a_write_after_a_compaction_is_told_every_skill_owed_and_the_overview(story):
    result = story.agent_writes(story.agents.subject, "footer.py")
    result.expect_refused(story.agents.subject, BriefingNudges.SKILLS_AND_OVERVIEW_REQUEST)
    for name in ("journal", "etiquette", "messages"):
        result.expect_agent_told_words(story.agents.subject, BriefingNudges.SKILLS_AND_OVERVIEW_REQUEST, f"the {name} skill")
    story.expect_task(story.tasks.started, state=TaskState.STARTED)
    story.expect_stack(story.agents.subject, Ready, Working, ReadingOverview)


@story(CompactionSkills, mode=BUILDER_MODE, subject=AgentRole.MAIN)
def test_the_overview_alone_leaves_the_skills_owed(story):
    story.agent_looks_at_the_overview(story.agents.subject)
    result = story.agent_writes(story.agents.subject, "footer.py")
    result.expect_refused(story.agents.subject, SkillsNudges.SKILL_READ_REQUEST)
    story.expect_stack(story.agents.subject, Ready, Working)


@story(CompactionSkillReads, mode=BUILDER_MODE, subject=AgentRole.MAIN)
def test_the_skills_and_then_the_overview_free_every_tool(story):
    story.agent_looks_at_the_overview(story.agents.subject)
    result = story.agent_writes(story.agents.subject, "footer.py")
    result.expect_allowed()
    story.expect_stack(story.agents.subject, Ready, Working)


@story(CompactionSkillReads, mode=BUILDER_MODE, subject=AgentRole.MAIN)
def test_with_the_skills_read_a_write_is_told_only_the_overview(story):
    result = story.agent_writes(story.agents.subject, "footer.py")
    result.expect_refused(story.agents.subject, BriefingNudges.OVERVIEW_FIRST)
    story.expect_stack(story.agents.subject, Ready, Working, ReadingOverview)


@story(CompactingTask, mode=BUILDER_MODE, subject=AgentRole.MAIN)
@setting(SkillsOptions.COMPACTION_SKILLS, [])
def test_with_no_compaction_skills_set_a_write_is_told_only_the_overview(story):
    story.compacted_session_starts()
    result = story.agent_writes(story.agents.subject, "footer.py")
    result.expect_refused(story.agents.subject, BriefingNudges.OVERVIEW_FIRST)
    result.expect_agent_not_told(story.agents.subject, SkillsNudges.SKILL_READ_REQUEST)
    story.expect_stack(story.agents.subject, Ready, Working, ReadingOverview)


@story(CompactionSkills, mode=BUILDER_MODE, subject=AgentRole.MAIN)
def test_a_task_finished_while_the_skills_are_owed_leaves_them_owed_until_they_are_read(story):
    story.agent_looks_at_the_overview(story.agents.subject)
    result = story.agent_runs(story.agents.subject, f"task complete {story.tasks.started} --how 'quick'")
    result.expect_command_passed()
    result = story.agent_writes(story.agents.subject, "footer.py")
    result.expect_refused(story.agents.subject, SkillsNudges.SKILL_READ_REQUEST)
    story.expect_stack(story.agents.subject, Ready)


@story(CompactionSkills, mode=BUILDER_MODE, subject=AgentRole.MAIN)
def test_the_skill_tool_loads_a_skill_the_gate_owes_by_its_folders_name(story):
    """The gate names the etiquette skill etiquette; the skill tool loads it as journal-etiquette, its folder."""
    story.agent_uses_the_providers_tool(story.agents.subject, "Skill", skill="journal-etiquette").expect_allowed()
    story.expect_stack(story.agents.subject, Ready, Working, ReadingOverview)
