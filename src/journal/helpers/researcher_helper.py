from journal.features.checks.commands.check_command import CheckCommand
from journal.features.docs.commands.doc_command import DocCommand
from journal.features.memory.commands.rule_command import RuleCommand
from journal.features.messages.commands.message_command import MessageCommand
from journal.features.plans.commands.plan_command import PlanCommand
from journal.features.plugins.feature import PluginsFeature
from journal.features.questions.commands.question_command import QuestionCommand
from journal.features.reports.commands.report_command import ReportCommand
from journal.features.search.commands.search_command import SearchCommand
from journal.features.shell.commands.output_command import OutputCommand
from journal.features.tasks.commands.task_command import TaskCommand
from journal.features.workers.commands.worker_command import WorkerCommand
from journal.features.workers.listeners.subagent_turn_record import SubagentTurnRecord
from journal.features.workers.states.researching import Researching
from journal.features.helper import Helper
from journal.support.agent_role import AgentRole
from journal.models.alias import Alias

class ResearcherHelper(Helper):
    """A subagent of Claude Code, on its own row from its start, researching over Void: it reads and answers, runs the journal's reading commands but for memories, reads the checks, the questions and the workers, runs a check's gate script,, reads the chat thread without marking a message read, and writes documents, reports and plans of its own, since its command names no row of its own to keep them by, reaches the plugins whose manifests name subagents, and its turns become its messages."""

    role = AgentRole.SUBAGENT
    first_state = Researching
    features = (PluginsFeature,)
    commands = (
        (CheckCommand, ("list",)),
        (DocCommand, ("create", "update", "ready", "show")),
        (MessageCommand, ("list", "recent")),
        (OutputCommand, ("read",)),
        (PlanCommand, ("create", "brief", "phase", "add", "todos", "ready", "show")),
        (QuestionCommand, ("list", "show")),
        (ReportCommand, ("create", "update", "ready", "show")),
        (RuleCommand, ("list", "read")),
        (SearchCommand, ("find",)),
        (TaskCommand, ("list", "show")),
        (WorkerCommand, ("list", "open")),
    )
    listeners = (SubagentTurnRecord,)

    @classmethod
    def runs_alias(cls, alias: Alias) -> bool:
        return False
