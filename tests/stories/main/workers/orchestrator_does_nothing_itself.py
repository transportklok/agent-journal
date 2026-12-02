from journal.features.workers.states.orchestrating import Orchestrating
from journal.features.workers.workers_nudges import WorkersNudges
from journal.features.workers.workers_options import ORCHESTRATOR_MODE, WorkersOptions
from journal.support.agent_role import AgentRole
from tests.stories.builder.story_marks import setting, story
from tests.stories.fixtures.main.orchestrator_open_task import OrchestratorOpenTask


@story(OrchestratorOpenTask, mode=ORCHESTRATOR_MODE, subject=AgentRole.MAIN)
def test_the_orchestrators_own_shell_work_is_refused(story):
    """Redmar (2 Dec): every task is picked up by workers, every job which is not a task by subagents, so the orchestrator is not doing anything itself."""
    result = story.agent_runs_in_the_shell(story.agents.subject, "git -C platform log --oneline -5")
    result.expect_refused(story.agents.subject, WorkersNudges.ORCHESTRATOR_OWN_WORK_REFUSAL)
    story.expect_stack(story.agents.subject, Orchestrating)


@story(OrchestratorOpenTask, mode=ORCHESTRATOR_MODE, subject=AgentRole.MAIN)
def test_the_orchestrators_journal_commands_pass(story):
    story.agent_runs_in_the_shell(story.agents.subject, "journal worker list").expect_allowed()
    story.expect_stack(story.agents.subject, Orchestrating)


@story(OrchestratorOpenTask, mode=ORCHESTRATOR_MODE, subject=AgentRole.MAIN)
def test_a_subagent_sent_in_the_foreground_is_refused_as_it_would_hold_the_users_messages(story):
    result = story.agent_sends_subagent_with(story.agents.subject, subagent_type="journal-researcher", model="haiku", description="find the routes", prompt="find the routes")
    result.expect_refused(story.agents.subject, WorkersNudges.ORCHESTRATOR_FOREGROUND_SUBAGENT_REFUSAL)
    story.expect_stack(story.agents.subject, Orchestrating)


@story(OrchestratorOpenTask, mode=ORCHESTRATOR_MODE, subject=AgentRole.MAIN)
def test_a_subagent_sent_in_the_background_passes(story):
    result = story.agent_sends_subagent_with(story.agents.subject, subagent_type="journal-researcher", model="haiku", description="find the routes", prompt="find the routes", run_in_background=True)
    result.expect_allowed()
    story.expect_stack(story.agents.subject, Orchestrating)


@story(OrchestratorOpenTask, mode=ORCHESTRATOR_MODE, subject=AgentRole.MAIN)
def test_a_subagent_passes_when_the_program_sends_every_subagent_to_the_background(story):
    """2 Dec: Claude Code 2.1.326 offers the Agent tool without run_in_background, and every subagent it sends runs in the background."""
    story.agent_is_offered_the_subagent_tool_with(story.agents.subject, "description", "prompt", "subagent_type", "model")
    result = story.agent_sends_subagent_with(story.agents.subject, subagent_type="journal-researcher", model="haiku", description="find the routes", prompt="find the routes")
    result.expect_allowed()
    story.expect_stack(story.agents.subject, Orchestrating)


@story(OrchestratorOpenTask, mode=ORCHESTRATOR_MODE, subject=AgentRole.MAIN)
def test_a_subagent_sent_in_the_foreground_is_refused_where_the_program_offers_the_background(story):
    story.agent_is_offered_the_subagent_tool_with(story.agents.subject, "description", "prompt", "subagent_type", "model", "run_in_background")
    result = story.agent_sends_subagent_with(story.agents.subject, subagent_type="journal-researcher", model="haiku", description="find the routes", prompt="find the routes")
    result.expect_refused(story.agents.subject, WorkersNudges.ORCHESTRATOR_FOREGROUND_SUBAGENT_REFUSAL)
    story.expect_stack(story.agents.subject, Orchestrating)


@story(OrchestratorOpenTask, mode=ORCHESTRATOR_MODE, subject=AgentRole.MAIN)
@setting(WorkersOptions.ORCHESTRATOR_HANDS_OFF, False)
def test_with_the_switch_off_the_orchestrator_may_work_itself(story):
    story.agent_runs_in_the_shell(story.agents.subject, "git -C platform log --oneline -5").expect_allowed()
    story.expect_stack(story.agents.subject, Orchestrating)


@story(OrchestratorOpenTask, mode=ORCHESTRATOR_MODE, subject=AgentRole.MAIN)
def test_the_orchestrators_subagent_may_work_in_the_shell(story):
    story.agent_sends_subagent_in_the_background(story.agents.subject, "journal-researcher", "find the routes", "a1")
    story.subagent_runs_in_the_shell("a1", "git -C platform log --oneline -5").expect_allowed()
    story.expect_stack(story.agents.subject, Orchestrating)
