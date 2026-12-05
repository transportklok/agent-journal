from datetime import timedelta

from journal.features.calls.calls_options import CallsOptions
from journal.features.calls.support.chat_line import ChatLine
from journal.features.calls.support.codebases import Codebases
from journal.repositories.agents import Agents
from journal.repositories.environments import Environments
from journal.repositories.messages import Messages
from journal.repositories.plans import Plans
from journal.repositories.setting_rows import SettingRows
from journal.repositories.tasks import Tasks
from journal.repositories.workers import Workers
from journal.support.agent_role import AgentRole
from journal.support.masks import Masks
from journal.support.time_source import TimeSource

CHANGES_SPAN = timedelta(days=7)
CHANGES_MOST = 20
NONE = "- none"

BRIEFING = """# Journal briefing

What the journal knows now, for Journal Voice to answer from. It carries no secret and no repository content.

## Plans
{plans}

## Tasks
{tasks}

## Projects
{projects}

## Codebases
{codebases}

## Agents
{agents}

## Recent changes
{changes}

## Chat
{chat}
"""


class CallBriefing:
    """The Markdown briefing Journal Voice answers from: plans, tasks, projects, codebases, agents, recent changes and the latest chat messages, every secret value masked."""

    def __init__(self, plans: Plans, tasks: Tasks, environments: Environments, codebases: Codebases, agents: Agents, workers: Workers, messages: Messages, settings: SettingRows, masks: Masks, time_source: TimeSource) -> None:
        self.plans, self.tasks, self.environments, self.codebases, self.agents, self.workers = plans, tasks, environments, codebases, agents, workers
        self.messages, self.settings, self.masks, self.time_source = messages, settings, masks, time_source

    def text(self) -> str:
        briefing = BRIEFING.format(plans=self.listed([f"- plan {p.id} {p.title} ({p.state})" for p in self.plans.unclosed_plans()]), tasks=self.listed(self.task_lines()), projects=self.listed([f"- environment {e.name}" + (f" on {e.branch}" if e.branch else "") for e in self.environments.all()]), codebases=self.listed(self.codebases.lines()), agents=self.listed(self.agent_lines()), changes=self.listed(self.change_lines()), chat=self.listed([ChatLine.line(m) for m in self.messages.recent_words(self.settings.integer(CallsOptions.BRIEFING_MESSAGES))]))
        return self.masks.masked((briefing,))[0]

    def task_lines(self) -> list[str]:
        started = [f"- task {t.id} {t.title} (started)" for t in self.tasks.agent_started()]
        blocked = [f"- task {t.id} {t.title} (blocked: {self.tasks.reason(t)})" for t in self.tasks.blocked_tasks()]
        return [*started, *[f"- task {t.id} {t.title} (open)" for t in self.tasks.open_tasks()], *blocked]

    def agent_lines(self) -> list[str]:
        mains = [(e, sorted(self.agents.global_matching(environment_id=e.row_id, role=AgentRole.MAIN), key=lambda a: a.update_time)) for e in self.environments.all()]
        lines = [f"- main agent in {e.name}: {found[-1].provider}, last active {found[-1].update_time:%Y-%m-%d %H:%M}" for e, found in mains if found]
        return [*lines, *[f"- worker {w.id} {w.name}" for w in self.workers.active()]]

    def change_lines(self) -> list[str]:
        now = self.time_source.moment()
        return [f"- {c.text.splitlines()[0] if c.text else ''}" for c in self.messages.recent_commits(now - CHANGES_SPAN, now, CHANGES_MOST)]

    @staticmethod
    def listed(lines: list[str]) -> str:
        return "\n".join(lines) if lines else NONE
