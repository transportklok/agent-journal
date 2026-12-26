from dataclasses import dataclass, replace

from journal.support.actor import Actor
from journal.support.agent_role import AgentRole
from journal.support.rejection import Rejection
from journal.models.agent import Agent
from journal.repositories.origin import Origin
from journal.models.support.ref import Ref
from journal.models.worker import Worker

LOCAL_USER = 1

AGENT_SHELL = "JOURNAL_AGENT_SHELL"
# who runs a shell: agent, sub-agent, or a sent agent as its actor stamp, worker:12, verifier:3 or reviewer:4, which proves itself with the token beside it
ACTOR = "JOURNAL_ACTOR"
ACTOR_TOKEN = "JOURNAL_ACTOR_TOKEN"

AGENT_REQUIRED = "no agent runs this: only an agent's own session can"


@dataclass(frozen=True)
class Caller:
    """Where a command runs and who runs it: the user, an agent by its session and provider, an agent's shell that names no session, a plugin by its name, a worker, a verifier or a reviewer by its number, its session when its program names one, and its provider, or a subagent of any of these, each with the folder its shell stands in; its role says which helper runs it, the main agent's role standing for the main agent, the user and a plugin alike, and its session role the role of the agent whose session it runs in, a subagent's being its parent's."""

    environment: str
    session: str | None = None
    provider: str | None = None
    plugin_name: str | None = None
    worker_number: int | None = None
    verifier_number: int | None = None
    reviewer_number: int | None = None
    subagent: bool = False
    subagent_session: str = ""
    agent_row: Agent | None = None
    folder: str = ""

    def holder_ref(self) -> Ref | None:
        if self.is_worker():
            return Ref(Worker.table(), self.worker_number)
        return Ref.build(self.agent_row) if self.agent_row is not None else None

    def has_agent_row(self) -> bool:
        return self.agent_row is not None

    def origin(self, environment_id: int) -> Origin:
        return Origin(lambda: environment_id, self.actor, self.role, self.session, self.agent_row)

    @classmethod
    def user(cls, environment: str) -> "Caller":
        return cls(environment)

    @classmethod
    def agent(cls, environment: str, session: str, provider: str) -> "Caller":
        return cls(environment, session, provider)

    @classmethod
    def shell(cls, environment: str, provider: str) -> "Caller":
        return cls(environment, provider=provider)

    @classmethod
    def plugin(cls, environment: str, name: str) -> "Caller":
        return cls(environment, plugin_name=name)

    @classmethod
    def worker(cls, environment: str, number: int, session: str | None, provider: str) -> "Caller":
        return cls(environment, session, provider, worker_number=number)

    @classmethod
    def verifier(cls, environment: str, number: int, session: str | None, provider: str) -> "Caller":
        return cls(environment, session, provider, verifier_number=number)

    @classmethod
    def reviewer(cls, environment: str, number: int, session: str | None, provider: str) -> "Caller":
        return cls(environment, session, provider, reviewer_number=number)

    def subagent_caller(self, subagent_session: str = "") -> "Caller":
        return replace(self, subagent=True, subagent_session=subagent_session)

    @property
    def role(self) -> AgentRole:
        if self.is_plugin():
            return AgentRole.PLUGIN
        return AgentRole.SUBAGENT if self.subagent else self.session_role

    @property
    def session_role(self) -> AgentRole:
        if self.is_worker():
            return AgentRole.WORKER
        if self.is_verifier():
            return AgentRole.VERIFIER
        if self.is_reviewer():
            return AgentRole.REVIEWER
        return AgentRole.MAIN

    def is_main_agent(self) -> bool:
        return self.role == AgentRole.MAIN and not self.is_plugin() and (self.session is not None or self.provider is not None)

    @property
    def actor(self) -> Actor:
        if self.is_plugin():
            return Actor.plugin(self.plugin_name)
        if self.is_worker():
            return Actor.worker(self.worker_number)
        if self.is_verifier():
            return Actor.verifier(self.verifier_number)
        if self.is_reviewer():
            return Actor.reviewer(self.reviewer_number)
        if self.session is None:
            return Actor.user(LOCAL_USER)
        return Actor.subagent(self.session, self.subagent_session) if self.subagent else Actor.agent(self.session)

    @property
    def agent_session(self) -> str:
        if self.session is None:
            raise Rejection(AGENT_REQUIRED)
        return self.session

    @property
    def agent_provider(self) -> str:
        if self.provider is None:
            raise Rejection(AGENT_REQUIRED)
        return self.provider

    def is_unnamed_agent(self) -> bool:
        return self.provider is not None and self.session is None and not self.is_worker() and not self.is_verifier() and not self.is_reviewer()

    def is_worker(self) -> bool:
        return self.worker_number is not None

    def is_verifier(self) -> bool:
        return self.verifier_number is not None

    def is_reviewer(self) -> bool:
        return self.reviewer_number is not None

    def is_plugin(self) -> bool:
        return self.plugin_name is not None
