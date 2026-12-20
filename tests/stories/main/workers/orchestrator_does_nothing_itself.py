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
def test_the_orchestrators_run_with_a_secret_passes_and_it_is_told_to_ask_for_helpers_on_it(story):
    """Redmar (2 Dec): only work that needs secret rights stays with the orchestrator, which does it now and asks the user to fix
    the rights so a subagent does it in the future."""
    story.agent_runs_in_the_shell(story.agents.subject, "journal worker list").expect_allowed()
    result = story.agent_runs_in_the_shell(story.agents.subject, "journal secret run 11 --env -- psql -f organisations.sql")
    result.expect_allowed()
    result.expect_agent_told(story.agents.subject, WorkersNudges.ORCHESTRATOR_SECRET_RUN_LINE, secret="11")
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
def test_a_subagent_sent_in_the_foreground_where_the_program_offers_the_background_goes_to_the_background(story):
    """2 Dec: refusing it left the orchestrator sending no subagent at all; nine calls in a row were refused."""
    story.agent_is_offered_the_subagent_tool_with(story.agents.subject, "description", "prompt", "subagent_type", "model", "run_in_background")
    result = story.agent_sends_subagent_with(story.agents.subject, subagent_type="journal-researcher", model="haiku", description="find the routes", prompt="find the routes")
    result.expect_allowed()
    result.expect_tool_input_changed(run_in_background=True)
    result.expect_agent_told(story.agents.subject, WorkersNudges.ORCHESTRATOR_SUBAGENT_BACKGROUNDED)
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


@story(OrchestratorOpenTask, mode=ORCHESTRATOR_MODE, subject=AgentRole.MAIN)
def test_the_orchestrator_publishes_and_pins_a_review_page_with_the_artifact_tool(story):
    """2 Dec: no worker or subagent has the Artifact tool, so refusing it left review pages unpublished (task 6021)."""
    story.agent_uses_the_providers_tool(story.agents.subject, "Artifact", action="publish", path=".workspaces/scratch/5576/index.html").expect_allowed()
    story.expect_stack(story.agents.subject, Orchestrating)


@story(OrchestratorOpenTask, mode=ORCHESTRATOR_MODE, subject=AgentRole.MAIN)
def test_the_orchestrator_reads_the_users_doc_edits_with_the_claude_docs_tools(story):
    story.agent_uses_the_providers_tool(story.agents.subject, "mcp__claude_ai_Claude_Docs__read", container={"kind": "project", "id": "p1"}).expect_allowed()
    story.expect_stack(story.agents.subject, Orchestrating)


@story(OrchestratorOpenTask, mode=ORCHESTRATOR_MODE, subject=AgentRole.MAIN)
def test_the_orchestrator_reads_the_review_page_it_publishes_and_looks_at_its_screenshots(story):
    """20 Dec: the user wants the orchestrator to see screenshots; refusing them kept it from publishing the review pages."""
    story.agent_reads(story.agents.subject, ".workspaces/scratch/5576/index.html").expect_allowed()
    story.agent_reads(story.agents.subject, ".workspaces/review/5576/admin-portal.png").expect_allowed()
    story.expect_stack(story.agents.subject, Orchestrating)


@story(OrchestratorOpenTask, mode=ORCHESTRATOR_MODE, subject=AgentRole.MAIN)
def test_the_orchestrator_reads_the_users_message_attachment(story):
    message = story.user_sends_message("See the attached screenshot.")
    story.user_attaches_file(message, "screenshot.png", b"screenshot")
    attachment = f".journal/files/message/{message}/screenshot.png"
    story.hooked(story.agents.subject, "agent reads the message attachment", "PreToolUse",
                 tool_name=story.tools.read, tool_input={"file_path": attachment},
                 cwd=str(story.app.config.root)).expect_allowed()
    story.expect_stack(story.agents.subject, Orchestrating)


@story(OrchestratorOpenTask, mode=ORCHESTRATOR_MODE, subject=AgentRole.MAIN)
def test_the_orchestrator_reads_only_its_own_persisted_tool_result(story):
    transcript = story.transcript_of(story.agents.subject)
    own_result = transcript.with_suffix("") / "tool-results" / "result.txt"
    story.hooked(story.agents.subject, "agent reads its persisted result", "PreToolUse",
                 tool_name=story.tools.read, tool_input={"file_path": str(own_result)},
                 transcript_path=str(transcript)).expect_allowed()
    other_result = transcript.parent / "other-session" / "tool-results" / "result.txt"
    result = story.hooked(story.agents.subject, "agent reads another session's persisted result", "PreToolUse",
                          tool_name=story.tools.read, tool_input={"file_path": str(other_result)},
                          transcript_path=str(transcript))
    result.expect_refused(story.agents.subject, WorkersNudges.ORCHESTRATOR_OWN_WORK_REFUSAL)
    story.expect_stack(story.agents.subject, Orchestrating)


@story(OrchestratorOpenTask, mode=ORCHESTRATOR_MODE, subject=AgentRole.MAIN)
def test_the_orchestrators_read_of_code_is_refused(story):
    result = story.agent_reads(story.agents.subject, "platform/app/Models/Worker.php")
    result.expect_refused(story.agents.subject, WorkersNudges.ORCHESTRATOR_OWN_WORK_REFUSAL)
    story.expect_stack(story.agents.subject, Orchestrating)


@story(OrchestratorOpenTask, mode=ORCHESTRATOR_MODE, subject=AgentRole.MAIN)
def test_the_orchestrators_edit_of_a_review_page_is_refused(story):
    result = story.agent_writes(story.agents.subject, ".workspaces/scratch/5576/index.html")
    result.expect_refused(story.agents.subject, WorkersNudges.ORCHESTRATOR_OWN_WORK_REFUSAL)
    story.expect_stack(story.agents.subject, Orchestrating)


@story(OrchestratorOpenTask, mode=ORCHESTRATOR_MODE, subject=AgentRole.MAIN)
def test_the_disk_rounds_measuring_commands_pass(story):
    """Trigger 3's disk round orders these every 15 minutes; subagents are refused them too."""
    story.agent_runs_in_the_shell(story.agents.subject, "df -h /data && docker system df && ls .journal/worktrees | wc -l").expect_allowed()
    story.agent_runs_in_the_shell(story.agents.subject, "docker stats --no-stream --format '{{.Name}} {{.MemUsage}}' | sort -k2 -h | tail -15").expect_allowed()
    story.expect_stack(story.agents.subject, Orchestrating)


@story(OrchestratorOpenTask, mode=ORCHESTRATOR_MODE, subject=AgentRole.MAIN)
def test_the_disk_rounds_removals_stay_refused(story):
    result = story.agent_runs_in_the_shell(story.agents.subject, "df -h /data && docker ps -aq --filter label=com.docker.compose.project=p | xargs -r docker rm -f -v")
    result.expect_refused(story.agents.subject, WorkersNudges.ORCHESTRATOR_OWN_WORK_REFUSAL)
    story.expect_stack(story.agents.subject, Orchestrating)


@story(OrchestratorOpenTask, mode=ORCHESTRATOR_MODE, subject=AgentRole.MAIN)
def test_the_audit_round_marks_its_run(story):
    """Trigger 782 ends its round with this touch (check 4337)."""
    story.agent_runs_in_the_shell(story.agents.subject, "touch .workspaces/scratch/audit-last-run").expect_allowed()
    story.expect_stack(story.agents.subject, Orchestrating)


@story(OrchestratorOpenTask, mode=ORCHESTRATOR_MODE, subject=AgentRole.MAIN)
def test_a_touch_of_any_other_file_is_refused(story):
    result = story.agent_runs_in_the_shell(story.agents.subject, "touch platform/app/Models/Worker.php")
    result.expect_refused(story.agents.subject, WorkersNudges.ORCHESTRATOR_OWN_WORK_REFUSAL)
    story.expect_stack(story.agents.subject, Orchestrating)
