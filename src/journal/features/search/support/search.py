from journal.config import Config
from journal.support.search_hit import SearchHit
from journal.models.message import Message
from journal.models.model import Model
from journal.models.support.ref import Ref
from journal.providers.providers import Providers
from journal.repositories.agents import Agents
from journal.repositories.checks import Checks
from journal.repositories.docs import Docs
from journal.repositories.dumps import Dumps
from journal.repositories.memories import Memories
from journal.repositories.messages import Messages
from journal.repositories.notices import Notices
from journal.repositories.phases import Phases
from journal.repositories.plans import Plans
from journal.repositories.questions import Questions
from journal.repositories.reminders import Reminders
from journal.repositories.reports import Reports
from journal.repositories.repository import Repository
from journal.repositories.rules import Rules
from journal.repositories.secrets import Secrets
from journal.repositories.sequences import Sequences
from journal.repositories.task_logs import TaskLogs
from journal.repositories.tasks import Tasks
from journal.repositories.templates import Templates
from journal.repositories.triggers import Triggers
from journal.repositories.workers import Workers

# the most rows one search reads and shows, the kinds asked in turn until they are filled
SHOWN_ROWS = 40
CONVERSATION_COUNT = 5
CONVERSATION = "conversation"


class Search:
    """Searches for words in every model with text of its own here, newest first, or only in the models named, and in the agents' conversations when requested; the command and the viewer both use it, so they find the same results."""

    def __init__(self, tasks: Tasks, plans: Plans, messages: Messages, questions: Questions, memories: Memories, rules: Rules, reminders: Reminders, reports: Reports,
                 docs: Docs, task_logs: TaskLogs, phases: Phases, checks: Checks, sequences: Sequences, workers: Workers, templates: Templates, dumps: Dumps,
                 triggers: Triggers, notices: Notices, secrets: Secrets, agents: Agents, providers: Providers, config: Config) -> None:
        self.kinds: tuple[Repository, ...] = (tasks, plans, phases, task_logs, messages, questions, memories, rules, reminders, reports, docs, checks, sequences,
                                              workers, templates, dumps, triggers, notices, secrets)
        self.agents, self.providers, self.config, self.workers = agents, providers, config, workers

    def models(self) -> list[str]:
        return [self.lookup(type_name) for type_name in self.kinds]

    def hits(self, terms: list[str]) -> list[SearchHit]:
        return self.rows(terms, self.kinds)

    def kind_hits(self, terms: list[str], names: list[str]) -> list[SearchHit]:
        wanted = [type_name for type_name in self.kinds if self.lookup(type_name) in names]
        return self.rows(terms, wanted, by_number=True) + (self.conversation_hits(terms) if CONVERSATION in names else [])

    def rows(self, terms: list[str], kinds, by_number: bool = False) -> list[SearchHit]:
        matches: list[Model] = []
        for type_name in kinds:
            if len(matches) >= SHOWN_ROWS:
                break
            matches += type_name.search(terms, SHOWN_ROWS - len(matches), by_number)
        return [self.hit(row, terms) for row in matches]

    def hit(self, row: Model, terms: list[str]) -> SearchHit:
        if not isinstance(row, Message) or row.is_main_thread() or row.session is None:
            return SearchHit.build(row, terms)
        workers = self.workers.session_worker(row.session)
        chat = f"worker {workers[0].id}, {workers[0].name}" if workers else f"subagent {row.session[:8]}"
        return SearchHit(f"message {row.id} in the chat of {chat}", SearchHit.excerpt(row.mentioning_text(), terms), str(Ref.build(row)))

    @staticmethod
    def lookup(type_name: Repository) -> str:
        return type_name.model.table().removesuffix("s")

    def conversation_hits(self, terms: list[str]) -> list[SearchHit]:
        rows = []
        for agent in reversed(self.agents.conversation_agents(CONVERSATION_COUNT)):
            path = self.providers.lookup(agent.provider).transcript(self.config.root, agent.session)
            if path is None:
                continue
            turns = [turn for turn in self.providers.lookup(agent.provider).turns(path) if all(word.lower() in turn.text.lower() for word in terms)]
            rows += [SearchHit(f"conversation {agent.session[:8]}, line {turn.line}", SearchHit.excerpt(turn.text, terms)) for turn in reversed(turns)]
        return rows
